"""Service et enregistrement de la carte Lovelace, depuis le dossier `www`."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_call_later

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
CARD_URL_PATH = "/suivi_conso_eau/suivi-conso-eau-card.js"
CARD_VERSION = json.loads((Path(__file__).parent / "manifest.json").read_text())["version"]


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve the Lovelace card from this integration and auto-register it.

    This avoids asking the user to manually add a Lovelace resource: the
    card is served locally by Home Assistant and injected on every
    dashboard load, the same way built-in frontend assets are.
    """
    flag = f"{DOMAIN}_card_registered"
    if not hass.data.get(flag):
        hass.data[flag] = True
        card_path = Path(__file__).parent / "www" / "suivi-conso-eau-card.js"
        # cache_headers=True: the URL already carries a cache-buster
        # (?v={CARD_VERSION}), so a version bump changes the URL and is
        # never served stale. Letting the browser cache the file makes
        # subsequent page loads near-instant, shrinking the window in
        # which the custom element registration can lose the race
        # against Lovelace's view construction (see
        # _async_sync_lovelace_resource docstring below).
        await hass.http.async_register_static_paths(
            [StaticPathConfig(CARD_URL_PATH, str(card_path), cache_headers=True)]
        )

    await _async_sync_lovelace_resource(hass)


async def _async_sync_lovelace_resource(hass: HomeAssistant, _now=None) -> None:
    """Register the card as a real Lovelace resource (the normal way).

    This is deliberately the ONLY loading path used when it succeeds.
    Every other well-behaved custom card (installed via HACS) is loaded
    exactly this way: as a plain Lovelace resource that the frontend's
    dashboard bootstrap explicitly awaits before constructing any view.
    That await is what protects those cards from ever showing "Custom
    element doesn't exist".

    add_extra_js_url() instead injects a raw <script type="module"> tag
    into index.html, which is NOT part of that awaited resource list -
    the dashboard can start building cards before it resolves. Calling
    both for the same URL (as earlier versions of this integration did)
    let the browser register the module via this unawaited path,
    silently opting this card out of the same protection every other
    custom card gets - hence the seemingly random "Custom element
    doesn't exist" errors some users saw, even though the file itself
    loaded fine (no 404, no console error). add_extra_js_url is now
    used ONLY as a fallback below, when the proper resource can't be
    registered at all (YAML-mode dashboards).

    If Lovelace itself isn't ready yet (hass.data["lovelace"] not
    populated - a startup race), this retries every 5 seconds
    indefinitely, since Lovelace always eventually loads. YAML-mode
    dashboards (no `resources.async_create_item`) are a permanent
    state, not a race, so that case falls back to add_extra_js_url
    once instead of retrying forever.
    """
    lovelace_data = hass.data.get("lovelace")
    resources = getattr(lovelace_data, "resources", None)
    if resources is None:
        _LOGGER.debug("Lovelace not ready yet, retrying resource sync in 5s")
        async_call_later(hass, 5, _async_sync_lovelace_resource)
        return

    if not hasattr(resources, "async_create_item"):
        _LOGGER.warning(
            "Lovelace resources are in YAML mode; the card cannot be "
            "auto-registered as a proper resource. Falling back to "
            "add_extra_js_url (works, but loses the load-order "
            "protection other custom cards get - consider adding the "
            "resource by hand in your YAML dashboard config instead)."
        )
        add_extra_js_url(hass, f"{CARD_URL_PATH}?v={CARD_VERSION}")
        return

    target_url = f"{CARD_URL_PATH}?v={CARD_VERSION}"
    try:
        if not getattr(resources, "loaded", False):
            await resources.async_load()

        existing = next(
            (
                item
                for item in resources.async_items()
                if str(item.get("url", "")).split("?", 1)[0] == CARD_URL_PATH
            ),
            None,
        )
        if existing is None:
            await resources.async_create_item({"res_type": "module", "url": target_url})
        elif existing.get("url") != target_url:
            await resources.async_update_item(existing["id"], {"url": target_url})
    except Exception:  # noqa: BLE001
        _LOGGER.warning(
            "Could not auto-register the Lovelace resource for the card; "
            "falling back to add_extra_js_url (works, but loses the "
            "load-order protection other custom cards get).",
            exc_info=True,
        )
        add_extra_js_url(hass, f"{CARD_URL_PATH}?v={CARD_VERSION}")
