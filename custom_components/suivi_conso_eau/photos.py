"""Photos de factures : stockage privé, vues réservées aux administrateurs, source média de l'intégration.

Les photos contiennent des données personnelles (nom, adresse, IBAN, identifiants). Elles sont donc
rangées dans le dossier de configuration de l'intégration, hors des dossiers « media » que tout
utilisateur de Home Assistant peut parcourir.
"""

from __future__ import annotations

import logging
import re
import shutil
import uuid
from pathlib import Path

from aiohttp import BodyPartReader, web

from homeassistant.components.http import KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import (
    DOMAIN,
    MAX_PHOTO_BYTES,
    MEDIA_FOLDER_URI,
    OLD_MEDIA_DIR_ID,
    OLD_MEDIA_FOLDER_NAME,
    OLD_MEDIA_FOLDER_URI,
    PHOTO_DIR_NAME,
)

_LOGGER = logging.getLogger(__name__)

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".heif": "image/heif",
}
UPLOAD_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}


def photo_dir(hass: HomeAssistant) -> Path:
    """Dossier des photos : `<config>/suivi_conso_eau/photos` (ne pas y accéder dans la boucle d'événements)."""
    return Path(hass.config.path(DOMAIN, PHOTO_DIR_NAME))


def media_id_to_name(media_id: str | None) -> str | None:
    """Nom de fichier d'un identifiant de l'intégration, ou None s'il n'est pas valable."""
    prefix = MEDIA_FOLDER_URI + "/"
    if not media_id or not media_id.startswith(prefix):
        return None
    name = media_id[len(prefix) :]
    if not _NAME_RE.match(name) or ".." in name or Path(name).suffix.lower() not in MIME_TYPES:
        return None
    return name


def name_to_media_id(name: str) -> str:
    return f"{MEDIA_FOLDER_URI}/{name}"


def photo_file(hass: HomeAssistant, media_id: str | None) -> Path | None:
    """Chemin du fichier d'une photo de l'intégration (valide, mais pas forcément présent)."""
    name = media_id_to_name(media_id)
    return photo_dir(hass) / name if name else None


def _is_admin(request: web.Request) -> bool:
    user = request.get(KEY_HASS_USER)
    return user is not None and user.is_admin


def _write(folder: Path, name: str, data: bytes) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)


class PhotoUploadView(HomeAssistantView):
    """POST /api/suivi_conso_eau/photo : envoi d'une photo (champ « file »), administrateurs seulement."""

    url = "/api/suivi_conso_eau/photo"
    name = "api:suivi_conso_eau:photo_upload"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        if not _is_admin(request):
            return self.json_message("Réservé aux administrateurs", 403)
        reader = await request.multipart()
        field = await reader.next()
        if not isinstance(field, BodyPartReader) or field.name != "file":
            return self.json_message("Champ « file » manquant", 400)
        extension = UPLOAD_TYPES.get(field.headers.get("Content-Type", "").split(";")[0].strip())
        if extension is None:
            return self.json_message("Seules les images sont acceptées", 400)
        data = bytearray()
        while chunk := await field.read_chunk(64 * 1024):
            data += chunk
            if len(data) > MAX_PHOTO_BYTES:
                return self.json_message("Photo trop volumineuse", 413)
        if not data:
            return self.json_message("Fichier vide", 400)
        name = f"facture-{uuid.uuid4().hex}{extension}"
        await self.hass.async_add_executor_job(_write, photo_dir(self.hass), name, bytes(data))
        return self.json({"media_content_id": name_to_media_id(name)})


class PhotoView(HomeAssistantView):
    """GET /api/suivi_conso_eau/photo/{name} : lecture d'une photo, administrateurs seulement."""

    url = "/api/suivi_conso_eau/photo/{name}"
    name = "api:suivi_conso_eau:photo"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, name: str) -> web.StreamResponse:
        if not _is_admin(request):
            return web.Response(status=403, text="Réservé aux administrateurs")
        path = photo_file(self.hass, name_to_media_id(name))
        if path is None or not await self.hass.async_add_executor_job(path.is_file):
            return web.Response(status=404, text="Photo introuvable")
        return web.FileResponse(
            path,
            headers={
                "Content-Type": MIME_TYPES[path.suffix.lower()],
                "Cache-Control": "no-store",
            },
        )


def _move_one(source: Path, folder: Path) -> str | None:
    """Déplace un fichier de l'ancien dossier media vers le nouveau ; renvoie son nom, ou None."""
    if not source.is_file():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / source.name
    if target.exists() and target.stat().st_size == source.stat().st_size:
        source.unlink()  # déjà présente dans le nouveau dossier : on retire la copie du dossier media
    else:
        # « media » et la configuration sont des montages distincts sur HA OS : un renommage y échoue,
        # shutil.move copie puis supprime. Une copie partielle (taille différente) est recommencée.
        shutil.move(source, target)
    return target.name


def migrate_media_photos(hass: HomeAssistant, old_ids: list[str]) -> dict[str, str]:
    """Déplace les photos de l'ancien dossier `media/suivi_conso_eau` ; renvoie ancien id -> nouvel id.

    Bloquant : à appeler dans un exécuteur. Une photo introuvable garde son ancien identifiant.
    """
    base = hass.config.media_dirs.get(OLD_MEDIA_DIR_ID)
    if base is None:
        return {}
    old_folder = Path(base) / OLD_MEDIA_FOLDER_NAME
    prefix = OLD_MEDIA_FOLDER_URI + "/"
    moved: dict[str, str] = {}
    for old_id in old_ids:
        name = old_id[len(prefix) :] if old_id.startswith(prefix) else ""
        if not _NAME_RE.match(name) or Path(name).suffix.lower() not in MIME_TYPES:
            continue
        try:
            new_name = _move_one(old_folder / name, photo_dir(hass))
        except OSError as err:
            _LOGGER.warning("Photo %s non déplacée : %s", name, err)
            continue
        if new_name:
            moved[old_id] = name_to_media_id(new_name)
    return moved
