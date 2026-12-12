"""Corrections automatiques de la lecture IA et relecture automatique, sur de vraies erreurs constatées."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from custom_components.suivi_conso_eau.ws_api import _reading_problems
from custom_components.suivi_conso_eau.autofix import repair_data
from custom_components.suivi_conso_eau.csv_import import parse_csv
from custom_components.suivi_conso_eau.reader import HEADER_COLUMNS, LINE_COLUMNS, to_csv

FIXTURE = Path(__file__).parent / "fixtures" / "factures_fictives.csv"


def _rows(numero):
    lines = FIXTURE.read_text(encoding="utf-8").splitlines()
    return [c.split(";") for c in lines[1:] if c.startswith(numero + ";")]


def _data(numero):
    """Réponse « parfaite » de l'IA pour une facture de référence."""
    rows = _rows(numero)
    head = dict(zip(HEADER_COLUMNS, rows[0][: len(HEADER_COLUMNS)], strict=True))
    n = len(HEADER_COLUMNS)
    head["lignes"] = "\n".join(";".join(r[n : n + len(LINE_COLUMNS)]) for r in rows)
    return head


def _problems(data, existing=()):
    parsed = parse_csv(to_csv(data))
    return parsed.errors + [i for v in parsed.issues.values() for i in v], parsed


def _existing(*numeros):
    text = FIXTURE.read_text(encoding="utf-8")
    return [i for i in parse_csv(text).invoices if i.numero in numeros]


def test_perfect_reading_is_untouched():
    data = _data("2013/10707 F")
    fixed, notes = repair_data(data, [])
    assert fixed == data and notes == []
    assert _problems(fixed)[0] == []


def test_screenshot_misreads_are_repaired_automatically():
    """Lecture type obtenue sur la facture fictive 2013/10707 F : numéro espacé, type « reel »,
    quantités 1,1151 lues 1,151, remplace vide."""
    good = _data("2013/10707 F")
    bad = dict(good, facture="2013 / 10707 F", type="reel", remplace="")
    bad["lignes"] = good["lignes"].replace("1,1151", "1,151")
    assert _problems(bad)[0]  # avant : incohérences
    fixed, notes = repair_data(bad, _existing("2013/10606 W"))
    problems, parsed = _problems(fixed)
    assert problems == []
    inv = parsed.invoices[0]
    assert inv.numero == "2013/10707 F" and inv.type == "regularisation"
    assert inv.remplace == "2013/10606 W" and str(inv.net.ttc) == "172.73"
    assert len(notes) == 5  # numéro, 2 quantités, type, remplace


def test_amount_copied_into_unit_price_is_cleared_not_invented():
    good = _data("2600000000002")
    bad = dict(good)
    bad["lignes"] = good["lignes"].replace("0,42;an;39,44;16,56", "0,42;an;16,56;16,56")
    assert any("recalculé" in p for p in _problems(bad)[0])
    fixed, notes = repair_data(bad, [])
    assert not any("recalculé" in p for p in _problems(fixed)[0])
    assert "0,42;an;;16,56" in fixed["lignes"] and len(notes) == 1


def test_ambiguous_or_unreadable_values_are_left_alone():
    data = _data("2013/10707 F")
    data["lignes"] = data["lignes"].replace("1,1151;an;30", "abc;an;30", 1)
    fixed, notes = repair_data(data, [])
    assert fixed["lignes"] == data["lignes"] and notes == []
    # Remplacement : deux acomptes possibles -> aucun choix arbitraire.
    bad = dict(_data("2013/10707 F"), remplace="")
    twin = _existing("2013/10606 W")[0]
    import copy

    other = copy.deepcopy(twin)
    other.numero = "2021/22239 X"
    fixed, _ = repair_data(bad, [twin, other])
    assert fixed["remplace"] == ""


def _ws_read(responses, existing=()):
    """Exécute la vraie commande read_invoice avec une IA simulée qui répond `responses` dans l'ordre."""
    from homeassistant.components.websocket_api.const import DOMAIN as WS

    from custom_components.suivi_conso_eau import ws_api

    async def main():
        hass = MagicMock()
        hass.data = {}
        tasks = []
        hass.async_create_background_task = lambda coro, *a, **k: tasks.append(
            asyncio.ensure_future(coro)
        )
        hass.services.async_call = AsyncMock(side_effect=[{"data": r} for r in responses])
        manager = MagicMock()
        manager.invoices = {i.numero: i for i in existing}
        hass.data["suivi_conso_eau"] = manager
        ws_api.async_register(hass)
        handler, schema = hass.data[WS]["suivi_conso_eau/read_invoice"]
        conn = MagicMock()
        conn.user.is_admin = True
        media = "media-source://media_source/local/suivi_conso_eau/p.jpg"
        handler(
            hass,
            conn,
            schema(
                {
                    "type": "suivi_conso_eau/read_invoice",
                    "id": 1,
                    "media_content_id": media,
                    "media_content_id_verso": media,
                }
            ),
        )
        await asyncio.gather(*tasks)
        return hass, conn

    return asyncio.run(main())


def test_ai_is_asked_again_with_the_errors_until_the_reading_is_consistent():
    good = _data("2013/10707 F")
    bad = dict(good, remplace="")
    bad["lignes"] = good["lignes"].replace("-98,21;5,5", "-98,21;")  # taux de TVA manquant
    hass, conn = _ws_read([bad, good], existing=_existing("2013/10606 W"))
    assert hass.services.async_call.await_count == 2
    second = hass.services.async_call.await_args_list[1].args[2]["instructions"]
    assert "CONTRÔLE AUTOMATIQUE" in second and "taux_tva" in second
    result = conn.send_result.call_args.args[1]
    assert result["apercu"]["ok"] is True  # la relecture a corrigé le taux de TVA manquant
    assert parse_csv(result["csv"]).ok


def test_rereading_is_limited_and_best_reading_is_returned():
    good = _data("2013/10707 F")
    bad = dict(good)
    bad["lignes"] = good["lignes"].replace("-98,21;5,5", "-98,21;")
    hass, conn = _ws_read([bad, bad, bad, good])  # la 4e réponse ne doit jamais être demandée
    assert hass.services.async_call.await_count == 3  # 1 lecture + 2 relectures au plus
    result = conn.send_result.call_args.args[1]
    assert not parse_csv(result["csv"]).ok  # toujours incohérente : elle reste bloquée


def test_most_complete_reading_wins_over_the_one_with_fewer_problems():
    good = _data("2010/10101 A")
    rows = good["lignes"].split("\n")
    incomplete = dict(
        good, lignes="\n".join(rows[:-2])
    )  # 1 seule incohérence : le total, très loin
    cells = rows[0].split(";")
    cells[5] = str(float(cells[5].replace(",", ".")) + 0.06).replace(".", ",")
    near = dict(
        good, lignes="\n".join([";".join(cells), *rows[1:]])
    )  # complète, 2 incohérences, total proche
    assert len(_reading_problems(to_csv(incomplete))) == 1
    assert len(_reading_problems(to_csv(near))) == 2
    hass, conn = _ws_read([incomplete, near, near])
    kept = conn.send_result.call_args.args[1]["csv"]
    assert kept.count("\n") == to_csv(near).count(
        "\n"
    )  # toutes les lignes de la facture conservées


def test_consistent_first_reading_costs_a_single_call():
    hass, conn = _ws_read([_data("2013/10707 F")])
    assert hass.services.async_call.await_count == 1
    assert conn.send_result.call_args.args[1]["apercu"]["corrections"] == []


def test_negative_amount_outside_acompte_does_not_turn_invoice_into_regularisation():
    data = _data("2010/10101 A")  # facture sans acompte
    rows = data["lignes"].split("\n")
    rows[0] = rows[0].replace(rows[0].split(";")[5], "-" + rows[0].split(";")[5])  # remise négative
    data["lignes"] = "\n".join(rows)
    fixed, notes = repair_data(data, [])
    assert fixed["type"] == data["type"] and not any("regularisation" in n for n in notes)


def test_replaced_acompte_is_not_guessed_without_a_known_meter():
    import copy

    bad = dict(_data("2013/10707 F"), remplace="")
    acompte = _existing("2013/10606 W")[0]
    fixed, _ = repair_data(dict(bad, compteur=""), [acompte])  # compteur de la facture illisible
    assert fixed["remplace"] == ""
    sans_compteur = copy.deepcopy(acompte)
    sans_compteur.compteur = ""
    fixed, _ = repair_data(bad, [sans_compteur])  # compteur de l'acompte inconnu
    assert fixed["remplace"] == ""
    autre = copy.deepcopy(acompte)
    autre.compteur = "AUTRE"
    fixed, _ = repair_data(bad, [autre])  # autre compteur
    assert fixed["remplace"] == ""
    fixed, _ = repair_data(bad, [acompte])  # même compteur : association faite
    assert fixed["remplace"] == acompte.numero


def test_each_inconsistent_reading_is_logged_with_what_the_ai_returned(caplog):
    import logging

    good = _data("2013/10707 F")
    short = dict(good, lignes=good["lignes"].splitlines()[0])  # l'IA ne rend qu'une ligne
    with caplog.at_level(logging.WARNING, logger="custom_components.suivi_conso_eau.ws_api"):
        _ws_read([short, short, short])
    msgs = [r.getMessage() for r in caplog.records if "essai" in r.getMessage()]
    assert len(msgs) == 3
    assert "essai 1/3" in msgs[0] and "1 ligne(s) reçue(s)" in msgs[0] and "total TTC" in msgs[0]
    assert "Part fixe eau compteur 15mm" in msgs[0]


def test_consistent_reading_writes_no_warning(caplog):
    import logging

    with caplog.at_level(logging.WARNING, logger="custom_components.suivi_conso_eau.ws_api"):
        _ws_read([_data("2013/10707 F")])
    assert not [r for r in caplog.records if "essai" in r.getMessage()]


# Exemple de réponse de l'IA (facture fictive 2012/10505 E) : les 10 lignes sont enchaînées
# par « ; » au lieu d'être séparées par des retours à la ligne.
LIGNES_ENCHAINEES = (
    "eau_potable;Part fixe eau compteur 15mm;0,5519;an;27,60000;15,23;5,5;;;"
    "eau_potable;Part variable eau < 200 m3;6;m3;1,36000;8,16;5,5;;;"
    "eau_potable;Part variable eau < 200 m3;44;m3;1,37000;60,28;5,5;;;"
    "eau_potable;Préservation ressource eau (Agence de l'Eau);6;m3;0,07070;0,42;5,5;;;"
    "eau_potable;Préservation ressource eau (Agence de l'Eau);44;m3;0,05810;2,56;5,5;;;"
    "organismes_publics;Lutte contre la Pollution (Agence de l'Eau);50;m3;0,25000;12,50;5,5;;;"
    "organismes_publics;Modernisation des Réseaux (Agence de l'Eau);50;m3;0,14000;7,00;10,0;;;"
    "assainissement;Part fixe assainissement;0,5519;an;18,40000;10,15;10,0;;;"
    "assainissement;Part variable assainissement;6;m3;1,37000;8,22;10,0;;;"
    "assainissement;Part variable assainissement;44;m3;1,41000;62,04;10,0;;"
)  # fmt: skip


def test_lines_chained_with_semicolons_are_split_into_all_their_lines():
    from custom_components.suivi_conso_eau.reader import split_lines

    rows = split_lines(LIGNES_ENCHAINEES)
    assert len(rows) == 10 and all(len(r) == len(LINE_COLUMNS) for r in rows)
    assert rows[0][:2] == ["eau_potable", "Part fixe eau compteur 15mm"]
    assert rows[-1][:6] == [
        "assainissement",
        "Part variable assainissement",
        "44",
        "m3",
        "1,41000",
        "62,04",
    ]
    # Le format normal (retours à la ligne) donne exactement le même découpage.
    assert split_lines(LIGNES_ENCHAINEES.replace(";;;", ";;\n")) == rows
    assert split_lines("a;b;c") == [
        ["a", "b", "c", "", "", "", "", "", ""]
    ]  # ligne isolée inchangée
    assert split_lines("") == [] and split_lines(None) == []


def test_invoice_read_with_chained_lines_now_matches_the_printed_total():
    data = dict(
        facture="2012/10505 E", date_emission="23/11/2012", type="reel",
        periode_debut="19/12/2011", periode_fin="07/07/2012", compteur="TEST0001",
        index_ancien="1205", index_nouveau="1255", volume_m3="50", total_ttc="200,75",
        remplace="", date_paiement="08/01/2013", lignes=LIGNES_ENCHAINEES,
    )  # fmt: skip
    fixed, _ = repair_data(data, [])
    problems, parsed = _problems(fixed)
    assert len(parsed.invoices[0].lines) == 10
    assert problems == [], problems
    assert str(parsed.invoices[0].net.ttc) == "200.75"


# --- Régularisation déjà enregistrée sans lien « remplace » : l'import de son acompte la rattache ---


def _csv_of(numero):
    lines = FIXTURE.read_text(encoding="utf-8").splitlines()
    return "\n".join([lines[0]] + [ln for ln in lines[1:] if ln.startswith(numero + ";")])


def _stored_f_without_link():
    from dataclasses import replace

    (f,) = _existing("2013/10707 F")
    return replace(f, remplace="")


def test_stored_regularisation_without_link_is_attached_to_the_imported_acompte():
    from custom_components.suivi_conso_eau.invoice import (
        pending_links,
        replacement_problems,
        with_links,
    )

    f = _stored_f_without_link()
    (w,) = _existing("2013/10606 W")
    assert "se chevauchent" in replacement_problems([w], [f])[0]  # le message vu à l'écran
    links = pending_links([w], [f])
    assert [(a.numero, b.numero) for a, b in links] == [("2013/10707 F", "2013/10606 W")]
    assert replacement_problems([w], with_links([f], links)) == []
    assert f.remplace == ""  # la facture enregistrée n'est pas modifiée sur place


def test_no_link_when_meter_unknown_different_or_acompte_already_replaced():
    from dataclasses import replace

    from custom_components.suivi_conso_eau.invoice import pending_links

    f = _stored_f_without_link()
    (w,) = _existing("2013/10606 W")
    assert pending_links([w], [replace(f, compteur="")]) == []
    assert pending_links([w], [replace(f, compteur="AUTRE")]) == []
    assert pending_links([replace(w, compteur="")], [f]) == []
    deja = replace(f, numero="2021/99999 X", remplace=w.numero)
    assert pending_links([w], [f, deja]) == []  # l'acompte a déjà sa régularisation
    double = replace(f, numero="2021/88888 Y")
    assert (
        pending_links([w], [f, double]) == []
    )  # deux régularisations possibles : rien n'est deviné


def test_preview_of_the_acompte_is_ok_and_announces_the_link():
    from custom_components.suivi_conso_eau.summary import build_preview

    apercu = build_preview(parse_csv(_csv_of("2013/10606 W")), [_stored_f_without_link()])
    assert apercu["ok"] is True and apercu["erreurs"] == []
    assert apercu["liens"] == ["2013/10707 F remplace désormais 2013/10606 W."]


def test_saving_the_acompte_also_saves_the_link_on_the_stored_regularisation():
    from homeassistant.components.websocket_api.const import DOMAIN as WS

    from custom_components.suivi_conso_eau import ws_api

    f = _stored_f_without_link()

    async def main():
        hass = MagicMock()
        hass.data = {}
        tasks = []
        hass.async_create_background_task = lambda coro, *a, **k: tasks.append(
            asyncio.ensure_future(coro)
        )
        manager = MagicMock()
        manager.invoices = {f.numero: f}
        manager.async_add = AsyncMock()
        hass.data["suivi_conso_eau"] = manager
        ws_api.async_register(hass)
        handler, schema = hass.data[WS]["suivi_conso_eau/save_invoice"]
        conn = MagicMock()
        conn.user.is_admin = True
        handler(
            hass,
            conn,
            schema(
                {"type": "suivi_conso_eau/save_invoice", "id": 1, "csv": _csv_of("2013/10606 W")}
            ),
        )
        await asyncio.gather(*tasks)
        return manager, conn

    manager, conn = asyncio.run(main())
    conn.send_error.assert_not_called()
    saved = {i.numero: i for i in manager.async_add.await_args.args[0]}
    assert set(saved) == {"2013/10606 W", "2013/10707 F"}
    assert saved["2013/10707 F"].remplace == "2013/10606 W"
    assert f.remplace == ""


def test_rereading_an_already_saved_invoice_only_reports_the_duplicate():
    """Facture déjà enregistrée (et reliée) relue sans « remplace » : un seul message, le doublon."""
    from custom_components.suivi_conso_eau.summary import build_preview

    (w,) = _existing("2013/10606 W")
    (f,) = _existing("2013/10707 F")
    relue = _csv_of("2013/10707 F").replace(";2013/10606 W;", ";;")
    apercu = build_preview(parse_csv(relue), [w, f])
    assert len(apercu["erreurs"]) == 1 and "doublon" in apercu["erreurs"][0]
    assert apercu["ok"] is False
