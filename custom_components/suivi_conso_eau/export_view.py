"""Téléchargement de l'export ZIP (CSV + photos), réservé aux administrateurs."""

from __future__ import annotations

from pathlib import Path

from aiohttp import web

from homeassistant.components.http import KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DOMAIN, MEDIA_DIR_ID, MEDIA_FOLDER_NAME
from .export import build_zip


class ExportZipView(HomeAssistantView):
    """GET /api/suivi_conso_eau/export?annee=2020 (sans « annee » : toutes les factures)."""

    url = "/api/suivi_conso_eau/export"
    name = "api:suivi_conso_eau:export"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        user = request.get(KEY_HASS_USER)
        if user is None or not user.is_admin:
            return web.Response(status=403, text="Réservé aux administrateurs")
        manager = self.hass.data.get(DOMAIN)
        if manager is None:
            return web.Response(status=404, text="Intégration non configurée")
        invoices = list(manager.invoices.values())
        raw = request.query.get("annee")
        if raw is not None:
            try:
                year = int(raw)
            except ValueError:
                return web.Response(status=400, text="Année invalide")
            invoices = [i for i in invoices if i.periode_fin.year == year]
        if not invoices:
            return web.Response(status=404, text="Aucune facture à exporter")
        base = self.hass.config.media_dirs.get(MEDIA_DIR_ID)
        if base is None:
            return web.Response(status=404, text="Dossier media introuvable")
        folder = Path(base) / MEDIA_FOLDER_NAME
        data, added, missing = await self.hass.async_add_executor_job(build_zip, invoices, folder)
        return web.Response(
            body=data,
            content_type="application/zip",
            headers={
                "X-Photos-Ajoutees": str(added),
                "X-Photos-Introuvables": str(missing),
                "Cache-Control": "no-store",
            },
        )
