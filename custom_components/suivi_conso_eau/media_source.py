"""Source média de l'intégration : permet à la Tâche IA de lire les photos de factures.

Les photos ne sont pas dans les dossiers « media » : cette source les résout vers leur fichier privé.
Elle n'expose aucune navigation, et l'affichage passe par une vue réservée aux administrateurs.
"""

from __future__ import annotations

from homeassistant.components.media_player import BrowseError
from homeassistant.components.media_source import (
    MediaSource,
    MediaSourceItem,
    PlayMedia,
    Unresolvable,
)
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .photos import MIME_TYPES, name_to_media_id, photo_file


async def async_get_media_source(hass: HomeAssistant) -> InvoicePhotoSource:
    return InvoicePhotoSource(hass)


class InvoicePhotoSource(MediaSource):
    """Résout `media-source://suivi_conso_eau/<fichier>` vers la photo correspondante."""

    name = "Suivi Conso Eau"

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(DOMAIN)
        self.hass = hass

    async def async_resolve_media(self, item: MediaSourceItem) -> PlayMedia:
        path = photo_file(self.hass, name_to_media_id(item.identifier))
        if path is None or not await self.hass.async_add_executor_job(path.is_file):
            raise Unresolvable("Photo introuvable")
        return PlayMedia(
            f"/api/{DOMAIN}/photo/{path.name}", MIME_TYPES[path.suffix.lower()], path=path
        )

    async def async_browse_media(self, item: MediaSourceItem):
        raise BrowseError("Navigation non disponible : les photos de factures sont privées")
