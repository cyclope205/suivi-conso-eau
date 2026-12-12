"""Non-régression des anomalies relevées à l'audit du 12/12/2026."""

from datetime import date
from decimal import Decimal as D

from custom_components.suivi_conso_eau.invoice import Invoice, Line, replacement_problems
from custom_components.suivi_conso_eau.stats import annual_summary, effective, effective_periods
from custom_components.suivi_conso_eau.summary import build_summary


def _inv(numero, debut, fin, compteur="A", remplace=None, type_="releve", volume=10, lines=None):
    return Invoice(
        numero=numero, date_emission=fin, type=type_, periode_debut=debut, periode_fin=fin,
        compteur=compteur, volume_m3=D(volume), total_ttc=None, remplace=remplace,
        lines=lines or [],
    )  # fmt: skip


def test_replacement_matches_despite_spaces_and_case():
    old = _inv("2013/10606 W", date(2013, 1, 1), date(2013, 6, 30), type_="acompte")
    new = _inv("2013/20000 W", date(2013, 1, 1), date(2013, 12, 31),
               remplace="2013 / 10606 w", type_="regularisation")  # fmt: skip
    assert replacement_problems([new], [old]) == []
    assert [i.numero for i in effective([old, new])] == ["2013/20000 W"]


def test_summary_links_replaced_invoice_with_normalised_number():
    old = _inv("2013/10606 W", date(2013, 1, 1), date(2013, 6, 30), type_="acompte")
    new = _inv("2013/20000 W", date(2013, 1, 1), date(2013, 12, 31),
               remplace="2013 / 10606 W", type_="regularisation")  # fmt: skip
    items = {i["numero"]: i for i in build_summary([old, new])["factures"]}
    assert items["2013/10606 W"]["remplacee_par"] == "2013/20000 W"


def test_two_meters_may_share_the_same_period():
    a = _inv("X1", date(2024, 1, 1), date(2024, 6, 30), compteur="A")
    b = _inv("X2", date(2024, 1, 1), date(2024, 6, 30), compteur="B")
    assert replacement_problems([b], [a]) == []


def test_same_meter_overlap_is_still_refused():
    a = _inv("X1", date(2024, 1, 1), date(2024, 6, 30), compteur="A")
    b = _inv("X2", date(2024, 3, 1), date(2024, 9, 30), compteur="a ")
    assert any("se chevauchent" in p for p in replacement_problems([b], [a]))


def test_periods_are_computed_per_meter_and_totals_add_up():
    a = _inv("X1", date(2024, 1, 1), date(2024, 6, 30), compteur="A", volume=10)
    b = _inv("X2", date(2024, 3, 1), date(2024, 9, 30), compteur="B", volume=20)
    periods = effective_periods([a, b])
    assert periods["X2"] == (date(2024, 3, 1), date(2024, 9, 30))  # non tronquée par le compteur A
    assert annual_summary([a, b])[2024].volume == D(30)


def test_line_outside_invoice_period_is_flagged():
    line = Line(libelle="Eau", rubrique="eau_potable", montant_ht=D(10), taux_tva=D(5.5),
                debut=date(2025, 1, 1), fin=date(2025, 3, 31))  # fmt: skip
    inv = _inv("Y1", date(2024, 1, 1), date(2024, 6, 30), lines=[line])
    assert any("hors de celle de la facture" in i for i in inv.check())


def test_line_inside_or_overlapping_period_is_accepted():
    inside = Line(libelle="Eau", rubrique="eau_potable", montant_ht=D(10), taux_tva=D(5.5),
                  debut=date(2024, 2, 1), fin=date(2024, 3, 31))  # fmt: skip
    overhang = Line(libelle="Abo", rubrique="eau_potable", montant_ht=D(10), taux_tva=D(5.5),
                    debut=date(2024, 5, 1), fin=date(2024, 8, 31))  # fmt: skip
    inv = _inv("Y2", date(2024, 1, 1), date(2024, 6, 30), lines=[inside, overhang])
    assert not any("hors de celle" in i for i in inv.check())
