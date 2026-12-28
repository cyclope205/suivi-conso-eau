"""Photos de factures : stockage privé, vues réservées aux administrateurs, source média."""

import asyncio
import errno
import os
from unittest.mock import MagicMock

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.components.media_source import Unresolvable

from custom_components.suivi_conso_eau.const import MEDIA_FOLDER_URI, OLD_MEDIA_FOLDER_URI
from custom_components.suivi_conso_eau.media_source import InvoicePhotoSource
from custom_components.suivi_conso_eau.photos import (
    PhotoUploadView,
    PhotoView,
    media_id_to_name,
    migrate_media_photos,
    photo_dir,
)


def _hass(tmp_path):
    hass = MagicMock()
    hass.config.path = lambda *parts: str(tmp_path.joinpath(*parts))

    async def run(fn, *args):
        return fn(*args)

    hass.async_add_executor_job = run
    return hass


def _client(hass, admin):
    @web.middleware
    async def user(request, handler):
        request[KEY_HASS_USER] = MagicMock(is_admin=admin)
        return await handler(request)

    app = web.Application(middlewares=[user])
    app.router.add_post(PhotoUploadView.url, PhotoUploadView(hass).post)
    view = PhotoView(hass)

    async def get(request):  # comme HA : les segments de l'adresse deviennent des arguments
        return await view.get(request, **request.match_info)

    app.router.add_get(PhotoView.url, get)
    return TestClient(TestServer(app))


def _form(data=b"JPEG", content_type="image/jpeg"):
    form = aiohttp.FormData()
    form.add_field("file", data, filename="x.jpg", content_type=content_type)
    return form


def test_private_folder_is_not_in_a_media_directory(tmp_path):
    folder = photo_dir(_hass(tmp_path))
    assert folder == tmp_path / "suivi_conso_eau" / "photos"


def test_only_valid_photo_ids_are_accepted():
    ok = f"{MEDIA_FOLDER_URI}/facture-abc.jpg"
    assert media_id_to_name(ok) == "facture-abc.jpg"
    for bad in (
        None,
        "",
        f"{MEDIA_FOLDER_URI}/../secret.jpg",
        f"{MEDIA_FOLDER_URI}/a/b.jpg",
        f"{MEDIA_FOLDER_URI}/.cache.jpg",
        f"{MEDIA_FOLDER_URI}/script.py",
        "media-source://media_source/local/suivi_conso_eau/x.jpg",
    ):
        assert media_id_to_name(bad) is None


def test_upload_and_read_back_by_an_administrator(tmp_path):
    async def main():
        async with _client(_hass(tmp_path), admin=True) as client:
            resp = await client.post(PhotoUploadView.url, data=_form(b"RECTO"))
            assert resp.status == 200
            media_id = (await resp.json())["media_content_id"]
            assert media_id.startswith(MEDIA_FOLDER_URI + "/facture-")
            name = media_id_to_name(media_id)
            got = await client.get(f"/api/suivi_conso_eau/photo/{name}")
            assert got.status == 200 and await got.read() == b"RECTO"
            assert got.headers["Content-Type"] == "image/jpeg"
            assert (await client.get("/api/suivi_conso_eau/photo/absente.jpg")).status == 404
            assert (await client.get("/api/suivi_conso_eau/photo/..secret.jpg")).status == 404

    asyncio.run(main())
    assert len(list((tmp_path / "suivi_conso_eau" / "photos").iterdir())) == 1


def test_upload_and_read_refused_to_non_administrators(tmp_path):
    (tmp_path / "suivi_conso_eau" / "photos").mkdir(parents=True)
    (tmp_path / "suivi_conso_eau" / "photos" / "p.jpg").write_bytes(b"P")

    async def main():
        async with _client(_hass(tmp_path), admin=False) as client:
            assert (await client.post(PhotoUploadView.url, data=_form())).status == 403
            assert (await client.get("/api/suivi_conso_eau/photo/p.jpg")).status == 403

    asyncio.run(main())
    assert [p.name for p in (tmp_path / "suivi_conso_eau" / "photos").iterdir()] == ["p.jpg"]


def test_upload_refuses_non_images_and_oversized_files(tmp_path, monkeypatch):
    import custom_components.suivi_conso_eau.photos as photos

    monkeypatch.setattr(photos, "MAX_PHOTO_BYTES", 10)

    async def main():
        async with _client(_hass(tmp_path), admin=True) as client:
            bad = await client.post(PhotoUploadView.url, data=_form(content_type="text/html"))
            assert bad.status == 400
            big = await client.post(PhotoUploadView.url, data=_form(b"x" * 11))
            assert big.status == 413

    asyncio.run(main())
    assert not (tmp_path / "suivi_conso_eau" / "photos").exists()


def test_media_source_resolves_to_the_private_file(tmp_path):
    folder = tmp_path / "suivi_conso_eau" / "photos"
    folder.mkdir(parents=True)
    (folder / "p.png").write_bytes(b"P")
    source = InvoicePhotoSource(_hass(tmp_path))
    item = MagicMock(identifier="p.png")
    media = asyncio.run(source.async_resolve_media(item))
    assert media.path == folder / "p.png" and media.mime_type == "image/png"
    assert media.url == "/api/suivi_conso_eau/photo/p.png"
    for bad in ("absente.png", "../p.png"):
        try:
            asyncio.run(source.async_resolve_media(MagicMock(identifier=bad)))
        except Unresolvable:
            pass
        else:
            raise AssertionError(bad)


def _cross_device(monkeypatch):
    """Comme sur HA OS : tout renommage entre « media » et la configuration échoue (EXDEV)."""

    def refuse(*args, **kwargs):
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    monkeypatch.setattr(os, "rename", refuse)
    monkeypatch.setattr(os, "replace", refuse)


def _media(tmp_path, data=b"PHOTO"):
    hass = _hass(tmp_path)
    hass.config.media_dirs = {"local": str(tmp_path / "media")}
    source = tmp_path / "media" / "suivi_conso_eau" / "p.jpg"
    source.parent.mkdir(parents=True)
    source.write_bytes(data)
    return hass, source


def test_migration_moves_photos_across_mounts(tmp_path, monkeypatch):
    hass, source = _media(tmp_path)
    _cross_device(monkeypatch)
    old = f"{OLD_MEDIA_FOLDER_URI}/p.jpg"
    assert migrate_media_photos(hass, [old]) == {old: f"{MEDIA_FOLDER_URI}/p.jpg"}
    assert not source.exists()
    assert (photo_dir(hass) / "p.jpg").read_bytes() == b"PHOTO"


def test_migration_redoes_a_partial_copy_without_losing_the_original(tmp_path, monkeypatch):
    hass, source = _media(tmp_path)
    photo_dir(hass).mkdir(parents=True)
    (photo_dir(hass) / "p.jpg").write_bytes(b"PH")
    _cross_device(monkeypatch)
    migrate_media_photos(hass, [f"{OLD_MEDIA_FOLDER_URI}/p.jpg"])
    assert not source.exists()
    assert (photo_dir(hass) / "p.jpg").read_bytes() == b"PHOTO"
