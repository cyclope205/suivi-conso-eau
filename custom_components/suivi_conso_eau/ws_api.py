"""Commandes websocket utilisées par la carte."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .autofix import repair_data
from .const import DOMAIN
from .csv_import import CsvImportError, parse_csv
from .export import invoices_to_csv
from .invoice import (
    completions,
    find_duplicate,
    pending_links,
    replacement_problems,
    with_links,
)
from .photos import media_id_to_name
from .reader import INSTRUCTIONS, build_structure, to_csv
from .summary import build_preview, build_summary, split_duplicates


@callback
def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_summary)
    websocket_api.async_register_command(hass, ws_read_invoice)
    websocket_api.async_register_command(hass, ws_preview)
    websocket_api.async_register_command(hass, ws_save_invoice)
    websocket_api.async_register_command(hass, ws_delete_year)
    websocket_api.async_register_command(hass, ws_export_csv)
    websocket_api.async_register_command(hass, ws_remove_photo)


_LOGGER = logging.getLogger(__name__)

MAX_REREADS = 2  # relectures automatiques par l'IA quand le contrôle trouve des incohérences


def _reading_problems(csv_text: str) -> list[str]:
    """Incohérences de la lecture elle-même, celles qu'une relecture de la photo peut corriger.

    Les liens avec les factures déjà enregistrées (doublon, facture remplacée absente) n'en font pas partie :
    ils ne dépendent pas de la photo et restent signalés dans l'aperçu.
    """
    try:
        parsed = parse_csv(csv_text)
    except CsvImportError as err:
        return [str(err)]
    out = list(parsed.errors)
    for issues in parsed.issues.values():
        out.extend(issues)
    return out


def _reading_gap(csv_text: str) -> float:
    """Écart total entre le TTC imprimé et le TTC recalculé : plus il est petit, plus la lecture est complète."""
    try:
        invoices = parse_csv(csv_text).invoices
    except CsvImportError:
        return float("inf")
    gap = 0.0
    for inv in invoices:
        if inv.total_ttc is not None:
            gap += abs(float(inv.net.ttc - inv.total_ttc))
    return gap


def _existing(hass: HomeAssistant) -> list:
    manager = hass.data.get(DOMAIN)
    return list(manager.invoices.values()) if manager else []


def _is_own_media(media_id: str) -> bool:
    return media_id_to_name(media_id) is not None


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/summary"})
@callback
def ws_summary(hass: HomeAssistant, connection, msg) -> None:
    manager = hass.data.get(DOMAIN)
    invoices = list(manager.invoices.values()) if manager else []
    connection.send_result(msg["id"], build_summary(invoices, photo_ids=connection.user.is_admin))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/read_invoice",
        vol.Required("media_content_id"): str,
        vol.Required("media_content_id_verso"): str,
        vol.Optional("entity_id"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_read_invoice(hass: HomeAssistant, connection, msg) -> None:
    """Fait lire la photo par l'entité Tâche IA et renvoie le CSV proposé avec son aperçu."""
    photos = [msg["media_content_id"], msg["media_content_id_verso"]]
    if not all(_is_own_media(m) for m in photos):
        connection.send_error(msg["id"], "invalid_media", "Photo hors du dossier de l'intégration")
        return
    existing = _existing(hass)
    best: tuple[tuple[float, int], str, list[str], list[str]] | None = (
        None  # ((écart au total imprimé, nb problèmes), csv, corrections, problèmes)
    )
    feedback = ""
    for attempt in range(1 + MAX_REREADS):
        call: dict[str, Any] = {
            "task_name": "Lecture facture d'eau",
            "instructions": INSTRUCTIONS + feedback,
            "structure": build_structure(),
            "attachments": [
                {"media_content_id": m, "media_content_type": "image/jpeg"} for m in photos
            ],
        }
        if msg.get("entity_id"):
            call["entity_id"] = msg["entity_id"]
        try:
            result = await hass.services.async_call(
                "ai_task",
                "generate_data",
                call,
                blocking=True,
                return_response=True,
                context=connection.context(msg),
            )
        except Exception as err:  # noqa: BLE001 - toute erreur de la Tâche IA est renvoyée à la carte
            if best is None:
                connection.send_error(msg["id"], "ai_task_failed", str(err))
                return
            break  # une relecture a échoué : on garde la meilleure lecture déjà obtenue
        data = (result or {}).get("data")
        if not isinstance(data, dict):
            if best is None:
                connection.send_error(msg["id"], "ai_task_failed", "Réponse de l'IA inattendue")
                return
            break
        fixed, notes = repair_data(data, existing)
        csv_text = to_csv(fixed)
        problems = _reading_problems(csv_text)
        n_lines = len([ln for ln in str(fixed.get("lignes") or "").splitlines() if ln.strip()])
        if problems:  # visible dans les journaux de HA : ce que l'IA a réellement renvoyé
            _LOGGER.warning(
                "Lecture de facture %s, essai %d/%d : %d ligne(s) reçue(s), %d incohérence(s) : %s | lignes lues : %s",
                fixed.get("facture") or "?",
                attempt + 1,
                1 + MAX_REREADS,
                n_lines,
                len(problems),
                "; ".join(problems)[:600],
                str(fixed.get("lignes") or "").replace("\n", " / ")[:1500],
            )
        else:
            _LOGGER.debug(
                "Lecture de facture, essai %d : %d ligne(s), cohérente", attempt + 1, n_lines
            )
        score = (round(_reading_gap(csv_text), 2), len(problems))
        if best is None or score < best[0]:  # la plus complète d'abord (écart au total imprimé)
            best = (score, csv_text, notes, problems)
        if not problems:
            break
        feedback = (
            "\n\nCONTRÔLE AUTOMATIQUE de ta lecture précédente : elle contient ces incohérences.\n- "
            + "\n- ".join(problems)
            + "\nRelis attentivement les deux photos et renvoie la facture complète, corrigée."
            " Ne change que ce que la photo contredit ; ne devine rien, laisse vide ce qui est illisible."
            "\nTa lecture précédente (lignes) :\n" + str(fixed.get("lignes") or "")
        )
    assert best is not None
    _, csv_text, notes, _problems = best
    try:
        preview = build_preview(parse_csv(csv_text), existing)
    except CsvImportError as err:
        preview = {"ok": False, "erreurs": [str(err)], "factures": []}
    preview["corrections"] = notes + list(preview.get("liens") or [])
    connection.send_result(msg["id"], {"csv": csv_text, "apercu": preview})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/preview",
        vol.Required("csv"): str,
        vol.Optional("ignorer_doublons"): bool,
    }
)
@websocket_api.require_admin
@callback
def ws_preview(hass: HomeAssistant, connection, msg) -> None:
    try:
        preview = build_preview(
            parse_csv(msg["csv"]), _existing(hass), bool(msg.get("ignorer_doublons"))
        )
    except CsvImportError as err:
        preview = {"ok": False, "erreurs": [str(err)], "factures": [], "doublons": []}
    if preview.get("liens"):
        preview["corrections"] = list(preview["liens"])
    connection.send_result(msg["id"], preview)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_invoice",
        vol.Required("csv"): str,
        vol.Optional("media_content_id"): vol.Any(str, None),
        vol.Optional("media_content_id_verso"): vol.Any(str, None),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_invoice(hass: HomeAssistant, connection, msg) -> None:
    """Enregistre une facture validée, seulement si son contrôle est entièrement cohérent."""
    manager = hass.data.get(DOMAIN)
    if manager is None:
        connection.send_error(msg["id"], "not_configured", "Intégration non configurée")
        return
    media_id = msg.get("media_content_id")
    verso_id = msg.get("media_content_id_verso")
    if bool(media_id) != bool(verso_id):
        connection.send_error(
            msg["id"], "photos_required", "Le recto et le verso sont tous deux obligatoires"
        )
        return
    if media_id and not (_is_own_media(media_id) and _is_own_media(verso_id)):
        connection.send_error(msg["id"], "invalid_media", "Photo hors du dossier de l'intégration")
        return
    try:
        preview = parse_csv(msg["csv"])
    except CsvImportError as err:
        connection.send_error(msg["id"], "invalid_csv", str(err))
        return
    with_photos = bool(media_id)
    if with_photos:
        if not preview.ok or len(preview.invoices) != 1:
            connection.send_error(
                msg["id"], "not_valid", "Une seule facture cohérente est attendue avec des photos"
            )
            return
        invoice = preview.invoices[0]
        if why := find_duplicate(_existing(hass), invoice):
            connection.send_error(msg["id"], "duplicate", f"Facture refusée, {why}")
            return
        links = pending_links([invoice], _existing(hass))
        if problems := replacement_problems([invoice], with_links(_existing(hass), links)):
            connection.send_error(msg["id"], "not_valid", problems[0])
            return
        invoice.image = media_id
        invoice.image_verso = verso_id
        fresh, ignored, to_complete = [invoice], [], []
    else:
        # Import d'un fichier : les factures déjà présentes sont ignorées, les autres sont enregistrées.
        fresh, dups = split_duplicates(preview.invoices, _existing(hass))
        to_complete = completions(_existing(hass), [i for i, _ in dups])
        done = {new.numero for _, new in to_complete}
        ignored = [i.numero for i, _ in dups if i.numero not in done]
        # Seules les factures réellement enregistrées sont contrôlées : un doublon ignoré ne compte pas.
        links = pending_links(fresh, _existing(hass))
        if problems := replacement_problems(fresh, with_links(_existing(hass), links)):
            connection.send_error(msg["id"], "not_valid", problems[0])
            return
        if preview.errors or any(preview.issues.get(i.numero) for i in fresh):
            connection.send_error(
                msg["id"], "not_valid", "Corrigez d'abord les erreurs du contrôle"
            )
            return
        if not fresh and not to_complete:
            connection.send_error(
                msg["id"], "nothing_new", "Aucune nouvelle facture : toutes existent déjà"
            )
            return
    completed = []
    for old, new in to_complete:
        old.date_paiement = new.date_paiement
        completed.append(old)
    # Régularisations déjà enregistrées sans lien : rattachées à l'acompte qu'on vient d'ajouter.
    known = with_links(_existing(hass), links)
    relinked = [inv for inv, old in zip(known, _existing(hass), strict=True) if inv is not old]
    await manager.async_add(fresh + completed + relinked)
    first = (fresh or completed)[0]
    connection.send_result(
        msg["id"],
        {
            "numero": first.numero,
            "numeros": [i.numero for i in fresh],
            "ignorees": ignored,
            "completees": [i.numero for i in completed],
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/delete_year", vol.Required("annee"): int}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_year(hass: HomeAssistant, connection, msg) -> None:
    manager = hass.data.get(DOMAIN)
    removed = await manager.async_delete_year(msg["annee"]) if manager else []
    if not removed:
        connection.send_error(msg["id"], "not_found", f"Aucune facture rattachée à {msg['annee']}")
        return
    connection.send_result(msg["id"], {"supprimees": removed})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/export_csv", vol.Optional("annee"): vol.Any(int, None)}
)
@callback
def ws_export_csv(hass: HomeAssistant, connection, msg) -> None:
    """CSV des factures enregistrées : toutes, ou celles dont la période se termine l'année demandée."""
    invoices = _existing(hass)
    year = msg.get("annee")
    if year is not None:
        invoices = [i for i in invoices if i.periode_fin.year == year]
    if not invoices:
        connection.send_error(msg["id"], "not_found", "Aucune facture à exporter")
        return
    nom = "suivi_conso_eau_" + (str(year) if year is not None else "toutes_les_annees") + ".csv"
    connection.send_result(
        msg["id"], {"csv": invoices_to_csv(invoices), "nom": nom, "nombre": len(invoices)}
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/remove_photo", vol.Required("media_content_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_remove_photo(hass: HomeAssistant, connection, msg) -> None:
    """Supprime une photo envoyée mais pas encore rattachée à une facture (essai annulé)."""
    manager = hass.data.get(DOMAIN)
    if manager is None or not _is_own_media(msg["media_content_id"]):
        connection.send_error(msg["id"], "invalid_media", "Photo hors du dossier de l'intégration")
        return
    connection.send_result(
        msg["id"], {"supprimee": await manager.async_delete_image(msg["media_content_id"])}
    )
