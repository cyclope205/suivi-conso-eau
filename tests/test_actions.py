"""Suppression d'une année, photos des factures, lecture par l'IA et postes TTC."""

import asyncio
import importlib
import importlib.util
from pathlib import Path

import pytest
from decimal import Decimal as D
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.components import ai_task

from homeassistant.helpers import selector

import custom_components.suivi_conso_eau as integ
from custom_components.suivi_conso_eau import Manager
from custom_components.suivi_conso_eau.const import MEDIA_FOLDER_URI
from custom_components.suivi_conso_eau.csv_import import parse_csv
from custom_components.suivi_conso_eau.invoice import find_duplicate
from custom_components.suivi_conso_eau.reader import CSV_COLUMNS, build_structure, to_csv
from custom_components.suivi_conso_eau.serialize import invoice_from_dict, invoice_to_dict
from custom_components.suivi_conso_eau.summary import build_preview, build_summary

PHOTO = f"{MEDIA_FOLDER_URI}/facture-20261212-000000-recto.jpg"
VERSO = f"{MEDIA_FOLDER_URI}/facture-20261212-000000-verso.jpg"


def _manager(invoices):
    manager = Manager.__new__(Manager)
    manager.hass = MagicMock()
    # Copies : la fixture est partagée entre les tests, on n'en modifie jamais les factures.
    manager.invoices = {k: invoice_from_dict(invoice_to_dict(v)) for k, v in invoices.items()}
    manager._save = AsyncMock()
    return manager


def test_image_is_stored_and_exposed(invoices):
    inv = invoice_from_dict(invoice_to_dict(invoices["2600000000002"]))
    inv.image, inv.image_verso = PHOTO, VERSO
    back = invoice_from_dict(invoice_to_dict(inv))
    assert (back.image, back.image_verso) == (PHOTO, VERSO)
    items = {f["numero"]: f for f in build_summary([inv, invoices["2010/10101 A"]])["factures"]}
    assert items["2600000000002"]["image"] == PHOTO and items["2010/10101 A"]["image"] is None


def test_delete_year_removes_invoices_images_and_republishes_statistics(invoices):
    manager = _manager(invoices)
    manager.invoices["2010/10101 A"].image = PHOTO
    manager.invoices["2010/10101 A"].image_verso = VERSO
    manager.async_delete_image = AsyncMock()
    with (
        patch.object(integ, "async_reset") as reset,
        patch.object(integ, "async_dispatcher_send") as send,
    ):
        removed = asyncio.run(manager.async_delete_year(2010))
    # Une facture est rattachée à l'année où sa période se termine.
    assert sorted(removed) == ["2010/10101 A", "2011/10202 B"]
    assert "2010/10101 A" not in manager.invoices and len(manager.invoices) == 7
    manager._save.assert_awaited_once()
    reset.assert_called_once()
    assert len(reset.call_args.args[1]) == 7
    send.assert_called_once()
    assert [c.args[0] for c in manager.async_delete_image.await_args_list] == [PHOTO, VERSO]


def test_delete_year_without_invoice_changes_nothing(invoices):
    manager = _manager(invoices)
    with patch.object(integ, "async_reset") as reset:
        assert asyncio.run(manager.async_delete_year(2023)) == []
    manager._save.assert_not_awaited()
    reset.assert_not_called()
    assert len(manager.invoices) == 9


def _real_manager(invoices, tmp_path):
    """Manager dont les photos vivent dans un vrai dossier temporaire."""
    manager = _manager(invoices)
    manager.hass.config.path = lambda *parts: str(tmp_path.joinpath(*parts))
    manager.hass.config.media_dirs = {"local": str(tmp_path / "media")}

    async def run(fn, *args):
        return fn(*args)

    manager.hass.async_add_executor_job = run
    return manager


def _put(tmp_path, name, data=b"x"):
    folder = tmp_path / "suivi_conso_eau" / "photos"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return folder / name


def test_delete_image_only_inside_integration_folder(invoices, tmp_path):
    manager = _real_manager(invoices, tmp_path)
    (tmp_path / "secret.jpg").write_bytes(b"S")
    for outside in (
        "media-source://media_source/local/autre/photo.jpg",
        f"{MEDIA_FOLDER_URI}/../secret.jpg",
        f"{MEDIA_FOLDER_URI}/sous/dossier.jpg",
        "media-source://suivi_conso_eau_bis/x.jpg",
    ):
        assert asyncio.run(manager.async_delete_image(outside)) is False
    assert (tmp_path / "secret.jpg").exists()
    photo = _put(tmp_path, "facture-20261212-000000-recto.jpg")
    assert asyncio.run(manager.async_delete_image(PHOTO)) is True
    assert not photo.exists()


def test_delete_image_kept_while_another_invoice_uses_it(invoices, tmp_path):
    manager = _real_manager(invoices, tmp_path)
    photo = _put(tmp_path, "facture-20261212-000000-recto.jpg")
    manager.invoices["2010/10101 A"].image = PHOTO
    assert asyncio.run(manager.async_delete_image(PHOTO)) is False
    assert photo.exists()


def test_missing_file_is_not_an_error(invoices, tmp_path):
    manager = _real_manager(invoices, tmp_path)
    assert asyncio.run(manager.async_delete_image(PHOTO)) is True


def test_old_media_photos_are_moved_out_of_the_media_folder(invoices, tmp_path):
    manager = _real_manager(invoices, tmp_path)
    media = tmp_path / "media" / "suivi_conso_eau"
    media.mkdir(parents=True)
    (media / "ancienne-recto.jpg").write_bytes(b"R")
    (media / "ancienne-verso.jpg").write_bytes(b"V")
    old = "media-source://media_source/local/suivi_conso_eau"
    inv = manager.invoices["2010/10101 A"]
    inv.image, inv.image_verso = f"{old}/ancienne-recto.jpg", f"{old}/ancienne-verso.jpg"
    asyncio.run(manager._migrate_photos())
    assert (inv.image, inv.image_verso) == (
        f"{MEDIA_FOLDER_URI}/ancienne-recto.jpg",
        f"{MEDIA_FOLDER_URI}/ancienne-verso.jpg",
    )
    assert not list(media.iterdir())
    folder = tmp_path / "suivi_conso_eau" / "photos"
    assert (folder / "ancienne-recto.jpg").read_bytes() == b"R"
    manager._save.assert_awaited_once()


def test_services_are_admin_only(invoices):
    from homeassistant.exceptions import Unauthorized

    hass = MagicMock()
    hass.services.async_register = MagicMock()
    asyncio.run(integ.async_setup(hass, {}))
    registered = {c.args[1]: c.args[2] for c in hass.services.async_register.call_args_list}
    assert set(registered) == {"delete_year", "import_csv"}
    for handler in registered.values():
        user = MagicMock(is_admin=False)
        hass.auth.async_get_user = AsyncMock(return_value=user)
        call = MagicMock(context=MagicMock(user_id="u1"), data={"annee": 2010})
        with pytest.raises(Unauthorized):
            asyncio.run(handler(call))


def test_replacing_an_invoice_removes_its_old_photo(invoices):
    manager = _manager(invoices)
    manager.invoices["2010/10101 A"].image = PHOTO
    new = invoice_from_dict(invoice_to_dict(invoices["2010/10101 A"]))
    new.image = f"{MEDIA_FOLDER_URI}/nouvelle.jpg"
    manager.invoices["2010/10101 A"].image_verso = VERSO
    manager.async_delete_image = AsyncMock()
    with patch.object(integ, "async_publish"), patch.object(integ, "async_dispatcher_send"):
        asyncio.run(manager.async_add([new]))
    assert sorted(c.args[0] for c in manager.async_delete_image.await_args_list) == sorted(
        [PHOTO, VERSO]
    )


def _ai_validators():
    """Schéma de structure de ai_task : il vit dans le paquet (HA 2026.2) ou dans `services` (HA plus récent)."""
    for mod in (
        importlib.import_module("homeassistant.components.ai_task.services")
        if importlib.util.find_spec("homeassistant.components.ai_task.services")
        else None,
        ai_task,
    ):
        if mod is not None and hasattr(mod, "STRUCTURE_FIELD_SCHEMA"):
            return mod.STRUCTURE_FIELD_SCHEMA, mod._validate_structure_fields
    raise AssertionError("schéma de structure introuvable dans ai_task : la version de HA a changé")


def test_ai_structure_and_attachment_are_accepted_by_ha_ai_task():
    field_schema, validate_fields = _ai_validators()
    fields = {k: field_schema(v) for k, v in build_structure().items()}
    schema = validate_fields(fields)
    sample = {
        c: "x"
        for c in ("facture", "date_emission", "type", "periode_debut", "periode_fin", "lignes")
    }
    assert schema(sample)["facture"] == "x"
    for missing in ("periode_debut", "periode_fin", "type", "lignes"):  # champs exigés de l'IA
        with pytest.raises(Exception, match="required key"):
            schema({k: v for k, v in sample.items() if k != missing})
    attach = selector.MediaSelector({"accept": ["*/*"], "multiple": True})
    attach([{"media_content_id": PHOTO, "media_content_type": "image/jpeg"}])
    assert ai_task.DOMAIN == "ai_task"


FAKE_AI = {
    "facture": "2026/1", "date_emission": "01/12/2027", "type": "reel",
    "periode_debut": "01/01/2027", "periode_fin": "30/06/2027", "compteur": "X1",
    "index_ancien": "100", "index_nouveau": "110", "volume_m3": "10", "total_ttc": "", "remplace": "",
    "lignes": "eau_potable;Part fixe;0,5;an;30;15,00;5,5;;\neau_potable;Conso;10;m3;1,5;15,00;5,5;;\nassainissement;Assain;10;m3;1,0;10,00;10;;",
}  # fmt: skip


def test_ai_answer_becomes_a_checked_csv_preview():
    csv_text = to_csv(FAKE_AI)
    assert csv_text.splitlines()[0].split(";") == list(CSV_COLUMNS)
    preview = parse_csv(csv_text)
    assert preview.ok and len(preview.invoices) == 1
    inv = preview.invoices[0]
    assert inv.numero == "2026/1" and len(inv.lines) == 3 and inv.gross.ttc == D("42.65")
    info = build_preview(preview)
    assert info["ok"] and info["factures"][0]["ttc_calcule"] == 42.65


def test_ai_mistake_is_caught_by_the_checks():
    wrong = dict(
        FAKE_AI,
        lignes=FAKE_AI["lignes"].replace(
            "15,00;5,5;;\neau_potable;Conso", "51,00;5,5;;\neau_potable;Conso"
        ),
        total_ttc="42,65",
    )
    info = build_preview(parse_csv(to_csv(wrong)))
    assert not info["ok"] and info["factures"][0]["incoherences"]


def test_ai_garbage_never_validates():
    preview = parse_csv(to_csv({"facture": "A", "lignes": "n'importe quoi"}))
    assert not preview.ok


def test_ai_separator_inside_a_value_cannot_shift_columns():
    data = dict(FAKE_AI, compteur="X;1")
    assert parse_csv(to_csv(data)).invoices[0].compteur == "X,1"


def test_ttc_postes_sum_to_invoice_total(invoices):
    for inv in invoices.values():
        c = inv.components
        total = sum(
            c[k]
            for k in ("eau_potable_ttc", "assainissement_ttc", "organismes_publics_ttc", "fixe_ttc")
        )
        assert total == inv.gross.ttc, inv.numero


def test_ttc_postes_sum_to_annual_total(invoices):
    from custom_components.suivi_conso_eau.stats import annual_summary

    for year, a in annual_summary(list(invoices.values())).items():
        c = a.composantes
        total = sum(
            c[k]
            for k in ("eau_potable_ttc", "assainissement_ttc", "organismes_publics_ttc", "fixe_ttc")
        )
        assert total == a.ttc, year


def test_statistics_reset_clears_then_republishes(invoices):
    from custom_components.suivi_conso_eau import recorder_stats as rs

    order = []
    instance = MagicMock()
    instance.async_clear_statistics.side_effect = lambda ids: order.append(("clear", list(ids)))
    with (
        patch.object(rs, "get_instance", return_value=instance),
        patch.object(rs, "async_publish", lambda h, inv: order.append(("publish", len(inv)))),
    ):
        rs.async_reset(MagicMock(), list(invoices.values())[:2])
    assert order == [("clear", [rs.VOLUME_ID, rs.COST_ID]), ("publish", 2)]


def test_websocket_commands_are_admin_only_and_guarded(invoices):
    """Exécute les vraies commandes websocket avec une connexion simulée."""
    from homeassistant.components.websocket_api.const import DOMAIN as WS
    from homeassistant.exceptions import Unauthorized

    from custom_components.suivi_conso_eau import ws_api

    csv = (
        (__import__("pathlib").Path(__file__).parent / "fixtures" / "factures_fictives.csv")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    one = "\n".join([csv[0]] + [ln for ln in csv if ln.startswith("2010/10101 A")])

    async def main():
        hass, tasks = MagicMock(), []
        hass.data = {}
        hass.async_create_background_task = lambda coro, *a, **k: tasks.append(
            asyncio.ensure_future(coro)
        )
        ws_api.async_register(hass)
        manager = _manager({k: v for k, v in invoices.items() if k != "2010/10101 A"})
        manager.async_add = AsyncMock()
        manager.async_delete_year = AsyncMock(return_value=["A"])
        hass.data["suivi_conso_eau"] = manager

        async def call(cmd, msg, admin=True):
            handler, schema = hass.data[WS][cmd]
            conn = MagicMock()
            conn.user.is_admin = admin
            handler(hass, conn, schema(dict(msg, type=cmd, id=1)))
            await asyncio.gather(*tasks)
            tasks.clear()
            return conn

        # Réservé aux administrateurs.
        for cmd, msg in (
            ("suivi_conso_eau/save_invoice", {"csv": one}),
            ("suivi_conso_eau/delete_year", {"annee": 2013}),
            (
                "suivi_conso_eau/read_invoice",
                {"media_content_id": PHOTO, "media_content_id_verso": VERSO},
            ),
        ):
            with pytest.raises(Unauthorized):
                await call(cmd, msg, admin=False)
        manager.async_add.assert_not_awaited()
        manager.async_delete_year.assert_not_awaited()

        conn = await call(
            "suivi_conso_eau/save_invoice",
            {"csv": one, "media_content_id": PHOTO, "media_content_id_verso": VERSO},
        )
        assert conn.send_result.call_args.args[1] == {
            "numero": "2010/10101 A",
            "numeros": ["2010/10101 A"],
            "ignorees": [],
            "completees": [],
        }
        saved = manager.async_add.await_args.args[0][0]
        assert (saved.image, saved.image_verso) == (PHOTO, VERSO)
        # Le recto et le verso vont ensemble : une seule photo est refusée.
        conn = await call("suivi_conso_eau/save_invoice", {"csv": one, "media_content_id": PHOTO})
        assert conn.send_error.call_args.args[1] == "photos_required"
        # Doublon : la même facture, ou le même numéro écrit autrement, est refusée.
        manager.invoices["2010/10101 A"] = invoices["2010/10101 A"]
        conn = await call(
            "suivi_conso_eau/save_invoice",
            {"csv": one, "media_content_id": PHOTO, "media_content_id_verso": VERSO},
        )
        assert conn.send_error.call_args.args[1] == "duplicate"
        conn = await call("suivi_conso_eau/preview", {"csv": one})
        assert conn.send_result.call_args.args[1]["ok"] is False
        assert any("doublon" in e for e in conn.send_result.call_args.args[1]["erreurs"])
        assert manager.async_add.await_count == 1
        # Photo hors du dossier de l'intégration, plusieurs factures, ou contrôle en échec : refus.
        conn = await call(
            "suivi_conso_eau/save_invoice",
            {
                "csv": one,
                "media_content_id": "media-source://media_source/local/ailleurs/f.jpg",
                "media_content_id_verso": VERSO,
            },
        )
        assert conn.send_error.call_args.args[1] == "invalid_media"
        # Plusieurs factures avec photos : refus. Sans photo : le fichier complet est accepté s'il n'y a aucun doublon.
        conn = await call(
            "suivi_conso_eau/save_invoice",
            {"csv": "\n".join(csv), "media_content_id": PHOTO, "media_content_id_verso": VERSO},
        )
        assert conn.send_error.call_args.args[1] == "not_valid"
        manager.invoices.pop("2010/10101 A", None)
        # Fichier de 9 factures alors que 8 existent déjà : seule la nouvelle est enregistrée, les 8 autres sont ignorées.
        conn = await call("suivi_conso_eau/save_invoice", {"csv": "\n".join(csv)})
        res = conn.send_result.call_args.args[1]
        assert res["numeros"] == ["2010/10101 A"] and len(res["ignorees"]) == 8
        assert manager.async_add.await_count == 2 and len(manager.async_add.await_args.args[0]) == 1
        conn = await call(
            "suivi_conso_eau/preview", {"csv": "\n".join(csv), "ignorer_doublons": True}
        )
        pv = conn.send_result.call_args.args[1]
        assert pv["ok"] and len(pv["factures"]) == 1 and len(pv["doublons"]) == 8
        # Toutes déjà présentes : rien à enregistrer.
        manager.invoices["2010/10101 A"] = invoices["2010/10101 A"]
        conn = await call("suivi_conso_eau/save_invoice", {"csv": "\n".join(csv)})
        assert conn.send_error.call_args.args[1] == "nothing_new"
        assert manager.async_add.await_count == 2
        # Fichier vide de doublons : les 9 factures sont enregistrées (photos nulles = « sans photo »).
        manager.invoices.clear()
        conn = await call(
            "suivi_conso_eau/save_invoice",
            {"csv": "\n".join(csv), "media_content_id": None, "media_content_id_verso": None},
        )
        assert (
            len(conn.send_result.call_args.args[1]["numeros"]) == 9
            and conn.send_result.call_args.args[1]["ignorees"] == []
        )
        assert len(manager.async_add.await_args.args[0]) == 9 and manager.async_add.await_count == 3
        # Même facture recopiée sous un autre numéro dans le même fichier : la seconde est ignorée.
        rows = [ln for ln in csv[1:] if ln.startswith("2010/10101 A")]
        twice = "\n".join(
            [csv[0]] + rows + [r.replace("2010/10101 A", "2018/99999 Z") for r in rows]
        )
        manager.invoices.clear()
        conn = await call("suivi_conso_eau/preview", {"csv": twice, "ignorer_doublons": True})
        pv = conn.send_result.call_args.args[1]
        assert pv["ok"] and len(pv["factures"]) == 1 and len(pv["doublons"]) == 1
        # Factures déjà enregistrées sans date de paiement : l'import la complète, sans dupliquer ni écraser.
        manager.invoices.clear()
        for numero, inv in invoices.items():
            inv.date_paiement = None
            manager.invoices[numero] = inv
        before = manager.async_add.await_count
        conn = await call(
            "suivi_conso_eau/preview", {"csv": "\n".join(csv), "ignorer_doublons": True}
        )
        pv = conn.send_result.call_args.args[1]
        assert pv["ok"] and pv["factures"] == [] and len(pv["a_completer"]) == 9
        conn = await call("suivi_conso_eau/save_invoice", {"csv": "\n".join(csv)})
        res = conn.send_result.call_args.args[1]
        assert res["numeros"] == [] and len(res["completees"]) == 9 and res["ignorees"] == []
        assert (
            manager.async_add.await_count == before + 1
            and len(manager.async_add.await_args.args[0]) == 9
        )
        assert all(i.date_paiement is not None for i in manager.invoices.values())
        # Une fois la date présente, un nouvel import ne change plus rien.
        conn = await call("suivi_conso_eau/save_invoice", {"csv": "\n".join(csv)})
        assert conn.send_error.call_args.args[1] == "nothing_new"
        # Avec photos, un doublon reste refusé.
        manager.invoices["2010/10101 A"] = invoices["2010/10101 A"]
        conn = await call(
            "suivi_conso_eau/save_invoice",
            {"csv": one, "media_content_id": PHOTO, "media_content_id_verso": VERSO},
        )
        assert conn.send_error.call_args.args[1] == "duplicate"

        # Lecture IA : le service ai_task reçoit la photo et la structure, le résultat est contrôlé.
        hass.services.async_call = AsyncMock(return_value={"data": FAKE_AI, "conversation_id": "c"})
        conn = await call(
            "suivi_conso_eau/read_invoice",
            {"media_content_id": PHOTO, "media_content_id_verso": VERSO},
        )
        assert conn.send_result.call_args.args[1]["apercu"]["ok"]
        args = hass.services.async_call.await_args
        assert args.args[:2] == ("ai_task", "generate_data")
        assert [x["media_content_id"] for x in args.args[2]["attachments"]] == [PHOTO, VERSO]
        hass.services.async_call = AsyncMock(side_effect=Exception("Entité introuvable"))
        conn = await call(
            "suivi_conso_eau/read_invoice",
            {"media_content_id": PHOTO, "media_content_id_verso": VERSO},
        )
        assert conn.send_error.call_args.args[1:] == ("ai_task_failed", "Entité introuvable")

    asyncio.run(main())


def test_duplicate_detection(invoices):
    existing = list(invoices.values())
    first = invoices["2010/10101 A"]
    same = invoice_from_dict(invoice_to_dict(first))
    assert "déjà enregistrée" in find_duplicate(existing, same)
    same.numero = " 2010/10101a "  # casse et espaces ignorés
    assert find_duplicate(existing, same) is not None
    retyped = invoice_from_dict(invoice_to_dict(first))
    retyped.numero = "2018/99999 Z"  # numéro mal lu : mêmes dates et même total
    assert "mêmes dates" in find_duplicate(existing, retyped)
    other = invoice_from_dict(invoice_to_dict(first))
    other.numero = "NOUVELLE"
    other.periode_fin = other.periode_fin.replace(year=2030)
    assert find_duplicate(existing, other) is None


def test_preview_flags_duplicates_only_when_existing_given(invoices):
    preview = parse_csv(to_csv(FAKE_AI))
    assert build_preview(preview)["ok"]
    assert build_preview(preview, [])["ok"]
    twin = invoice_from_dict(invoice_to_dict(preview.invoices[0]))
    info = build_preview(preview, [twin])
    assert not info["ok"] and "n'est pas ajoutée" in info["erreurs"][0]


def test_ai_lines_separated_by_pipes_are_split():
    """Régression : un modèle a écrit « | » entre les lignes au lieu d'un retour à la ligne."""
    data = dict(FAKE_AI, lignes=FAKE_AI["lignes"].replace("\n", "|"))
    preview = parse_csv(to_csv(data))
    assert preview.ok and len(preview.invoices[0].lines) == 3
    data = dict(FAKE_AI, lignes=FAKE_AI["lignes"].replace("\n", " | \n"))
    assert len(parse_csv(to_csv(data)).invoices[0].lines) == 3


def test_shared_boundary_day_is_not_counted_twice(invoices):
    """Le jour du relevé (fin d'une facture = début de la suivante) n'est compté qu'une fois."""
    from datetime import date

    from custom_components.suivi_conso_eau.stats import annual_summary, effective_periods

    all_inv = list(invoices.values())
    periods = effective_periods(all_inv)
    assert periods["2600000000001"] == (date(2016, 10, 22), date(2017, 7, 9))
    assert periods["2600000000002"] == (
        date(2017, 7, 10),
        date(2018, 4, 14),
    )  # commençait le 09/07, jour déjà compté
    annual = annual_summary(all_inv)
    assert annual[2017].days_covered == 365 and annual[2017].complete(2017)
    assert sum(a.ttc for a in annual.values()) == sum(
        i.gross.ttc
        for i in __import__(
            "custom_components.suivi_conso_eau.stats", fromlist=["effective"]
        ).effective(all_inv)
    )
    parts = annual[2017].parts
    assert [(p["jours_annee"], p["jours_facture"]) for p in parts] == [(190, 261), (175, 279)]
    assert sum(p["ttc_annee"] for p in parts) == annual[2017].ttc


def test_paid_by_year_uses_payment_date(invoices):
    from custom_components.suivi_conso_eau.summary import build_summary

    s = build_summary(list(invoices.values()))
    paid = {e["annee"]: e["ttc"] for e in s["paye_par_annee"]}
    assert paid == {
        2010: 198.07,
        2011: 215.31,
        2012: 379.52,
        2013: 572.46,
        2018: 476.65,
        2019: 472.48,
    }
    assert s["sans_date_paiement"] == 0


def test_csv_import_completes_missing_payment_date_without_duplicating(hass_like=None):
    from datetime import date

    from custom_components.suivi_conso_eau.invoice import completions

    old = type("I", (), {"numero": "2010/10101 A", "date_paiement": None})()
    new = type("I", (), {"numero": "2010/10101a", "date_paiement": date(2010, 11, 30)})()
    other = type("I", (), {"numero": "X", "date_paiement": date(2010, 11, 30)})()
    assert completions([old], [new, other]) == [(old, new)]
    old.date_paiement = date(2010, 11, 29)
    assert completions([old], [new]) == []  # une date déjà présente n'est jamais écrasée


def test_nan_infinity_refused_and_unknown_replacement_flagged(invoices):
    import copy

    from custom_components.suivi_conso_eau.csv_import import CsvImportError, _num
    from custom_components.suivi_conso_eau.invoice import replacement_problems

    for bad in ("NaN", "Infinity", "-Infinity"):
        with pytest.raises(CsvImportError):
            _num(bad)
    assert _num("12,5") == 12.5
    known = list(invoices.values())
    assert replacement_problems(known, known) == []
    typo = copy.deepcopy(invoices["2013/10707 F"])
    typo.remplace = "2021/22239 W"
    assert len(replacement_problems([typo], [i for i in known if i.numero != typo.numero])) == 1
    # Une régularisation importée seule est acceptée si l'acompte est déjà enregistré.
    assert replacement_problems([invoices["2013/10707 F"]], [invoices["2013/10606 W"]]) == []


def test_replacement_links_are_validated_globally(invoices):
    import copy

    from custom_components.suivi_conso_eau.invoice import replacement_problems

    base = list(invoices.values())
    assert replacement_problems(base, []) == []  # les 9 factures de test sont cohérentes
    w, f = invoices["2013/10606 W"], invoices["2013/10707 F"]

    twin = copy.deepcopy(f)
    twin.numero, twin.date_emission = "2021/99999 Z", f.date_emission
    assert any("plusieurs factures" in m for m in replacement_problems([twin], base))

    mutual = copy.deepcopy(w)
    mutual.remplace = f.numero
    assert any(
        "boucle" in m
        for m in replacement_problems([mutual], [i for i in base if i.numero != w.numero])
    )

    selfie = copy.deepcopy(f)
    selfie.remplace = f.numero
    assert any("elle-même" in m for m in replacement_problems([selfie], base))

    other_meter = copy.deepcopy(f)
    other_meter.compteur = "AUTRE-COMPTEUR"
    assert any("compteurs diffèrent" in m for m in replacement_problems([other_meter], base))

    far = copy.deepcopy(f)
    far.periode_debut, far.periode_fin = (
        invoices["2600000000001"].periode_debut,
        invoices["2600000000001"].periode_fin,
    )
    assert any("aucun jour en commun" in m for m in replacement_problems([far], base))

    # Les données déjà enregistrées ne sont pas re-jugées : un lien douteux ancien n'empêche pas un import sans rapport.
    old_bad = copy.deepcopy(f)
    old_bad.remplace = "INCONNUE"
    unrelated = invoices["2010/10101 A"]
    assert (
        replacement_problems(
            [unrelated],
            [old_bad] + [i for i in base if i.numero not in (f.numero, unrelated.numero)],
        )
        == []
    )


def test_input_checks_flag_bad_values(invoices):
    import copy
    from decimal import Decimal

    from custom_components.suivi_conso_eau.csv_import import (
        CsvImportError,
        MAX_CSV_CHARS,
        parse_csv,
    )

    assert all(
        inv.check() == [] or inv.numero in {"2011/10202 B", "2012/10303 C", "2600000000002"}
        for inv in invoices.values()
    )
    base = invoices["2010/10101 A"]

    def issues_after(**changes):
        inv = copy.deepcopy(base)
        for k, v in changes.items():
            setattr(inv, k, v)
        return inv.check()

    assert any("volume est négatif" in m for m in issues_after(volume_m3=Decimal(-1)))
    assert any("index" in m and "inférieur" in m for m in issues_after(index_nouveau=Decimal(10)))
    assert any("négatif" in m for m in issues_after(index_ancien=Decimal(-3)))
    import dataclasses

    bad_tva = copy.deepcopy(base)
    bad_tva.lines[0] = dataclasses.replace(bad_tva.lines[0], taux_tva=Decimal(550))
    assert any("TVA hors plage" in m for m in bad_tva.check())
    neg = copy.deepcopy(base)
    neg.lines[0] = dataclasses.replace(neg.lines[0], montant_ht=Decimal(-5))
    assert any("montant HT négatif" in m for m in neg.check())
    neg.type = "regularisation"  # une régularisation peut avoir des lignes en moins
    assert not any("montant HT négatif" in m for m in neg.check())
    swapped = copy.deepcopy(base)
    swapped.lines[0] = dataclasses.replace(
        swapped.lines[0], debut=base.periode_fin, fin=base.periode_debut
    )
    assert any("période de la ligne" in m for m in swapped.check())
    with pytest.raises(CsvImportError):
        parse_csv("x" * (MAX_CSV_CHARS + 1))


def test_cost_follows_line_dates_when_invoice_has_them(invoices):
    from decimal import Decimal

    from custom_components.suivi_conso_eau.stats import (
        annual_summary,
        has_line_dates,
        monthly_summary,
        prorata_by_year,
    )

    dated = invoices["2600000000001"]
    assert has_line_dates(dated) and not has_line_dates(invoices["2010/10101 A"])
    shares = prorata_by_year(dated)
    assert sum(c for _, c in shares.values()) == dated.gross.ttc  # la somme reste exacte
    assert abs(shares[2016][1] - Decimal("108.39")) <= Decimal("0.02")
    years = annual_summary(list(invoices.values()))
    assert float(years[2017].ttc) == 664.63 and float(years[2016].ttc) == 108.38
    assert (
        float(years[2010].ttc) == 421.23
    )  # facture sans dates de ligne : prorata des jours inchangé
    total = sum(y.ttc for y in years.values())
    assert total == sum(
        c for _, c in (v for m in [monthly_summary(list(invoices.values()))] for v in m.values())
    )
    # Le volume reste réparti au prorata des jours.
    assert round(float(years[2017].volume), 3) == 89.645


def _periode(inv, debut, fin, numero):
    import copy

    out = copy.deepcopy(inv)
    out.numero, out.remplace = numero, ""
    out.periode_debut, out.periode_fin = debut, fin
    return out


def test_overlapping_effective_invoices_are_refused(invoices):
    from datetime import date as d

    from custom_components.suivi_conso_eau.invoice import replacement_problems

    base = list(invoices.values())
    assert replacement_problems(base, []) == []  # le jour du relevé partagé (1 jour) reste permis
    modele = invoices["2600000000001"]
    # Périodes situées après toutes les factures de test, pour isoler le scénario.
    a = _periode(modele, d(2031, 1, 1), d(2031, 6, 30), "T/A")
    cas = {
        "partiel": _periode(modele, d(2031, 6, 1), d(2031, 9, 30), "T/B"),
        "imbriqué": _periode(modele, d(2031, 2, 1), d(2031, 3, 31), "T/B"),
        "identique": _periode(modele, d(2031, 1, 1), d(2031, 6, 30), "T/B"),
    }
    for nom, b in cas.items():
        msgs = replacement_problems([b], base + [a])
        assert len(msgs) == 1 and "T/A" in msgs[0] and "T/B" in msgs[0], nom
        assert "se chevauchent" in msgs[0], nom
    assert (
        replacement_problems([_periode(modele, d(2031, 6, 30), d(2031, 9, 30), "T/B")], base + [a])
        == []
    )
    assert (
        replacement_problems([_periode(modele, d(2031, 7, 1), d(2031, 9, 30), "T/B")], base + [a])
        == []
    )
    # Une facture remplacée n'est plus effective : son chevauchement avec la régularisation est normal.
    regul = _periode(modele, d(2031, 1, 1), d(2031, 6, 30), "T/B")
    regul.remplace = "T/A"
    assert replacement_problems([regul], base + [a]) == []
    # Les chevauchements déjà enregistrés ne sont pas re-jugés : un import sans rapport passe.
    b = cas["partiel"]
    autre = _periode(modele, d(2035, 1, 1), d(2035, 6, 30), "T/Z")
    assert replacement_problems([autre], base + [a, b]) == []


def test_refused_overlap_import_saves_nothing(invoices):
    """Service import_csv : une facture qui chevauche une facture enregistrée est refusée, rien n'est enregistré."""
    manager = _manager(invoices)
    manager.hass.data = {integ.DOMAIN: manager}
    manager.async_add = AsyncMock()
    avant = dict(manager.invoices)
    texte = (Path(__file__).parent / "fixtures" / "factures_fictives.csv").read_text(
        encoding="utf-8"
    )
    lignes = texte.splitlines()
    voulues = [lignes[0]] + [
        ln.replace("2600000000001", "T/B") for ln in lignes[1:] if ln.startswith("2600000000001")
    ]
    assert len(voulues) > 1
    call = MagicMock(hass=manager.hass, data={"csv": "\n".join(voulues), "enregistrer": True})
    result = asyncio.run(integ._handle_import(call))
    assert result["enregistre"] is False
    assert any("se chevauchent" in e and "T/B" in e for e in result["erreurs"])
    manager.async_add.assert_not_awaited()
    assert manager.invoices == avant


def test_ai_instructions_cover_known_misreadings():
    """Erreurs de lecture constatées sur de vraies photos : chaque consigne correspondante doit rester présente."""
    from custom_components.suivi_conso_eau.reader import INSTRUCTIONS

    for fragment in (
        "toutes ses décimales",  # 1,1151 lu 1,151
        "jamais le montant de la ligne",  # montant recopié dans le prix unitaire
        "obligatoire sur chaque ligne",  # taux_tva vide sur les acomptes
        "« regularisation »",  # type reel au lieu de regularisation
        "ne le devine pas",  # remplace inventé
    ):
        assert fragment in INSTRUCTIONS, fragment
