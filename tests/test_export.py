"""Export CSV : réimportable tel quel, toutes les années ou une seule."""

from pathlib import Path
from unittest.mock import MagicMock

from custom_components.suivi_conso_eau.csv_import import parse_csv
from custom_components.suivi_conso_eau.export import invoices_to_csv
from custom_components.suivi_conso_eau.serialize import invoice_to_dict

FIXTURE = Path(__file__).parent / "fixtures" / "factures_fictives.csv"


def _real():
    return parse_csv(FIXTURE.read_text(encoding="utf-8")).invoices


def test_export_then_import_gives_back_the_same_invoices():
    before = _real()
    text = invoices_to_csv(before)
    parsed = parse_csv(text)
    assert parsed.errors == [] and not any(parsed.issues.values())
    key = lambda d: d["numero"]  # noqa: E731
    assert sorted(map(invoice_to_dict, parsed.invoices), key=key) == sorted(
        map(invoice_to_dict, before), key=key
    )


def test_export_with_a_byte_order_mark_is_still_importable():
    assert len(parse_csv("﻿" + invoices_to_csv(_real())).invoices) == len(_real())


def test_header_of_each_invoice_is_only_on_its_first_line():
    lines = invoices_to_csv(_real()).splitlines()
    first = {}
    for ln in lines[1:]:
        cells = ln.split(";")
        first.setdefault(cells[0], cells)
    assert all(c[1] for c in first.values())  # date d'émission sur la 1re ligne
    seconds = [ln.split(";") for ln in lines[1:] if ln.split(";")[1] == ""]
    assert seconds and all(not any(c[1:12]) for c in seconds)


def _export(invoices, **msg):
    from homeassistant.components.websocket_api.const import DOMAIN as WS

    from custom_components.suivi_conso_eau import ws_api

    hass = MagicMock()
    hass.data = {}
    manager = MagicMock()
    manager.invoices = {i.numero: i for i in invoices}
    hass.data["suivi_conso_eau"] = manager
    ws_api.async_register(hass)
    handler, schema = hass.data[WS]["suivi_conso_eau/export_csv"]
    conn = MagicMock()
    handler(hass, conn, schema({"type": "suivi_conso_eau/export_csv", "id": 1, **msg}))
    return conn


def test_ws_export_all_and_one_year():
    invoices = _real()
    conn = _export(invoices)
    out = conn.send_result.call_args.args[1]
    assert out["nombre"] == len(invoices) and out["nom"] == "suivi_conso_eau_toutes_les_annees.csv"
    annee = max(i.periode_fin.year for i in invoices)
    conn = _export(invoices, annee=annee)
    out = conn.send_result.call_args.args[1]
    voulues = [i for i in invoices if i.periode_fin.year == annee]
    assert out["nombre"] == len(voulues) and out["nom"] == f"suivi_conso_eau_{annee}.csv"
    assert {i.numero for i in parse_csv(out["csv"]).invoices} == {i.numero for i in voulues}


def test_ws_export_of_an_empty_year_is_an_error():
    conn = _export(_real(), annee=1999)
    assert conn.send_error.call_args.args[1] == "not_found"


# --- ZIP avec photos ---

import asyncio  # noqa: E402
import io  # noqa: E402
import zipfile  # noqa: E402
from dataclasses import replace  # noqa: E402

from custom_components.suivi_conso_eau.const import MEDIA_FOLDER_URI  # noqa: E402
from custom_components.suivi_conso_eau.export import build_zip  # noqa: E402


def _with_photos(tmp_path):
    (tmp_path / "recto.jpg").write_bytes(b"RECTO")
    (tmp_path / "verso.jpg").write_bytes(b"VERSO")
    inv = _real()
    a = replace(
        inv[0],
        image=f"{MEDIA_FOLDER_URI}/recto.jpg",
        image_verso=f"{MEDIA_FOLDER_URI}/verso.jpg",
    )
    return [a, *inv[1:]]


def test_zip_contains_the_csv_and_the_photos(tmp_path):
    invoices = _with_photos(tmp_path)
    data, added, missing = build_zip(invoices, tmp_path)
    assert (added, missing) == (2, 0)
    z = zipfile.ZipFile(io.BytesIO(data))
    assert sorted(z.namelist()) == ["factures.csv", "photos/recto.jpg", "photos/verso.jpg"]
    assert z.read("photos/recto.jpg") == b"RECTO" and z.read("photos/verso.jpg") == b"VERSO"
    text = z.read("factures.csv").decode("utf-8")
    assert "photos/recto.jpg;photos/verso.jpg" in text
    # Le CSV du ZIP reste réimportable : les colonnes de photos sont ignorées.
    parsed = parse_csv(text)
    assert parsed.errors == [] and len(parsed.invoices) == len(invoices)


def test_zip_counts_missing_photos_and_ignores_unsafe_names(tmp_path):
    invoices = _with_photos(tmp_path)
    (tmp_path.parent / "secret.jpg").write_bytes(b"SECRET")
    bad = [
        replace(
            invoices[1],
            image=f"{MEDIA_FOLDER_URI}/../secret.jpg",
            image_verso="media-source://media_source/local/ailleurs/x.jpg",
        ),
        replace(invoices[2], image=f"{MEDIA_FOLDER_URI}/absente.jpg"),
    ]
    data, added, missing = build_zip([invoices[0], *bad], tmp_path)
    assert (added, missing) == (2, 3)
    z = zipfile.ZipFile(io.BytesIO(data))
    assert not any("secret" in n or "ailleurs" in n for n in z.namelist())


def _view_get(tmp_path, invoices, admin=True, query=None):
    from custom_components.suivi_conso_eau.export_view import ExportZipView

    hass = MagicMock()
    hass.config.path = lambda *parts: str(tmp_path)
    manager = MagicMock()
    manager.invoices = {i.numero: i for i in invoices}
    hass.data = {"suivi_conso_eau": manager}

    async def run_in_executor(fn, *args):
        return fn(*args)

    hass.async_add_executor_job = run_in_executor
    request = MagicMock()
    request.get = lambda key, default=None: (
        MagicMock(is_admin=admin) if key == "hass_user" else default
    )
    request.query = query or {}
    return asyncio.run(ExportZipView(hass).get(request))


def test_zip_download_is_for_administrators_only(tmp_path):
    folder = tmp_path / "suivi_conso_eau" / "photos"
    folder.mkdir(parents=True)
    invoices = _with_photos(folder)
    assert _view_get(folder, invoices, admin=False).status == 403
    resp = _view_get(folder, invoices)
    assert resp.status == 200 and resp.content_type == "application/zip"
    assert resp.headers["X-Photos-Ajoutees"] == "2"
    assert _view_get(folder, invoices, query={"annee": "1999"}).status == 404
    assert _view_get(folder, invoices, query={"annee": "abc"}).status == 400
