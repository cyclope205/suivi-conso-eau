"""Suivi Conso Eau : suivi de la consommation d'eau et de son coût à partir des factures."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.storage import Store

from .const import DOMAIN, OLD_MEDIA_FOLDER_URI, SIGNAL_UPDATED
from . import ws_api
from .card_register import async_register_card
from .csv_import import CsvImportError, parse_csv
from .export_view import ExportZipView
from .invoice import Invoice, replacement_problems
from .photos import PhotoUploadView, PhotoView, migrate_media_photos, photo_file
from .recorder_stats import async_publish, async_reset
from .serialize import invoice_from_dict, invoice_to_dict

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor"]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
STORE_VERSION = 1

IMPORT_SCHEMA = vol.Schema(
    {vol.Required("csv"): str, vol.Optional("enregistrer", default=False): bool}
)


def _photos(inv: Invoice) -> list[str]:
    """Photos (recto, verso) rattachées à une facture."""
    return [m for m in (inv.image, inv.image_verso) if m]


class Manager:
    """Journal des factures, stocké dans `.storage`."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.invoices")
        self.invoices: dict[str, Invoice] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.invoices = {d["numero"]: invoice_from_dict(d) for d in data.get("invoices", [])}
        await self._migrate_photos()

    async def _migrate_photos(self) -> None:
        """Déplace les photos de l'ancien dossier `media` vers le dossier privé de l'intégration."""
        old_ids = sorted(
            {
                m
                for i in self.invoices.values()
                for m in _photos(i)
                if m.startswith(OLD_MEDIA_FOLDER_URI + "/")
            }
        )
        if not old_ids:
            return
        moved = await self.hass.async_add_executor_job(migrate_media_photos, self.hass, old_ids)
        if not moved:
            return
        for inv in self.invoices.values():
            inv.image = moved.get(inv.image, inv.image) if inv.image else inv.image
            inv.image_verso = (
                moved.get(inv.image_verso, inv.image_verso) if inv.image_verso else inv.image_verso
            )
        await self._save()
        _LOGGER.info("%d photo(s) de factures déplacée(s) hors du dossier media", len(moved))

    async def _save(self) -> None:
        await self._store.async_save(
            {"invoices": [invoice_to_dict(i) for i in self.invoices.values()]}
        )

    async def async_add(self, invoices: list[Invoice]) -> None:
        replaced_images = []
        for inv in invoices:
            old = self.invoices.get(inv.numero)
            if old:
                replaced_images += [m for m in _photos(old) if m not in _photos(inv)]
            self.invoices[inv.numero] = inv
        await self._save()
        async_publish(self.hass, list(self.invoices.values()))
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        self.hass.bus.async_fire(
            f"{DOMAIN}_updated"
        )  # la carte se rafraîchit sans dépendre du nom des capteurs
        for image in replaced_images:
            await self.async_delete_image(image)

    def invoices_of_year(self, year: int) -> list[Invoice]:
        """Factures rattachées à une année : celles dont la période se termine cette année-là."""
        return [i for i in self.invoices.values() if i.periode_fin.year == year]

    async def async_delete_year(self, year: int) -> list[str]:
        """Supprime les factures de l'année et leurs photos ; renvoie les numéros supprimés."""
        doomed = self.invoices_of_year(year)
        if not doomed:
            return []
        images = [m for i in doomed for m in _photos(i)]
        for inv in doomed:
            del self.invoices[inv.numero]
        await self._save()
        async_reset(self.hass, list(self.invoices.values()))
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        self.hass.bus.async_fire(f"{DOMAIN}_updated")
        for image in images:
            await self.async_delete_image(image)
        return [i.numero for i in doomed]

    async def async_delete_image(self, media_id: str) -> bool:
        """Supprime une photo de l'intégration, sauf si une autre facture l'utilise.

        Refuse tout identifiant situé hors du dossier privé : l'intégration ne touche à aucun autre fichier.
        """
        path = photo_file(self.hass, media_id)
        if path is None:
            _LOGGER.warning("Photo ignorée (hors du dossier de l'intégration) : %s", media_id)
            return False
        if any(media_id in _photos(i) for i in self.invoices.values()):
            return False
        try:
            await self.hass.async_add_executor_job(path.unlink, True)
        except OSError as err:
            _LOGGER.warning("Impossible de supprimer la photo %s : %s", media_id, err)
            return False
        return True


def _manager(hass: HomeAssistant) -> Manager:
    manager = hass.data.get(DOMAIN)
    if manager is None:
        raise ServiceValidationError("L'intégration Suivi Conso Eau n'est pas configurée")
    return manager


async def _handle_import(call: ServiceCall) -> dict[str, Any]:
    manager = _manager(call.hass)
    try:
        preview = parse_csv(call.data["csv"])
    except CsvImportError as err:
        raise ServiceValidationError(str(err)) from err
    problems = replacement_problems(preview.invoices, list(manager.invoices.values()))
    saved = False
    if call.data["enregistrer"] and preview.ok and not problems:
        await manager.async_add(preview.invoices)
        saved = True
    return {
        "enregistre": saved,
        "factures": [i.numero for i in preview.invoices],
        "erreurs": preview.errors + problems,
        "incoherences": {k: v for k, v in preview.issues.items() if v},
    }


DELETE_YEAR_SCHEMA = vol.Schema(
    {vol.Required("annee"): vol.All(int, vol.Range(min=1900, max=2200))}
)


async def _handle_delete_year(call: ServiceCall) -> dict[str, Any]:
    manager = _manager(call.hass)
    removed = await manager.async_delete_year(call.data["annee"])
    if not removed:
        raise ServiceValidationError(f"Aucune facture rattachée à l'année {call.data['annee']}")
    return {"supprimees": removed}


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    async_register_admin_service(
        hass,
        DOMAIN,
        "delete_year",
        _handle_delete_year,
        schema=DELETE_YEAR_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        "import_csv",
        _handle_import,
        schema=IMPORT_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    # Une seule fois par démarrage de Home Assistant ; toutes ces vues sont réservées aux administrateurs.
    hass.http.register_view(ExportZipView(hass))
    hass.http.register_view(PhotoUploadView(hass))
    hass.http.register_view(PhotoView(hass))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    manager = Manager(hass)
    await manager.async_load()
    hass.data[DOMAIN] = manager
    ws_api.async_register(hass)
    await async_register_card(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if manager.invoices:
        async_publish(hass, list(manager.invoices.values()))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data.pop(DOMAIN, None)
    return unloaded
