from datetime import date
from decimal import Decimal as D

import pytest

from custom_components.suivi_conso_eau.invoice import Invoice, Line

ALL = ["2010/10101 A", "2013/10606 W", "2013/10707 F", "2600000000001"]


@pytest.mark.parametrize("numero", ALL)
def test_real_invoices_are_consistent(invoices, numero):
    assert invoices[numero].check() == []


@pytest.mark.parametrize(
    ("numero", "ttc"),
    [("2010/10101 A", "198.07"), ("2013/10606 W", "198.98"), ("2600000000001", "476.65")],
)
def test_net_total_matches_printed(invoices, numero, ttc):
    assert invoices[numero].net.ttc == D(ttc)


def test_regularisation_deducts_acompte_by_vat_rate(invoices):
    inv = invoices["2013/10707 F"]
    assert inv.net.ttc == D("172.73")
    # Coût réel de la période = reste à payer + acompte déjà réglé (TTC de l'acompte).
    assert inv.gross.ttc == D("371.71")
    assert inv.gross.ttc - inv.net.ttc == D("198.98")


def test_ht_by_rubrique_ignores_acompte(invoices):
    assert invoices["2600000000001"].ht_by_rubrique() == {
        "eau_potable": D("173.72"),
        "assainissement": D("228.66"),
        "organismes_publics": D("39.57"),
    }
    assert "acompte" not in invoices["2013/10707 F"].ht_by_rubrique()


def _invoice(**kw):
    base = {
        "numero": "T1", "date_emission": date(2026, 1, 1), "type": "reel",
        "periode_debut": date(2025, 1, 1), "periode_fin": date(2025, 6, 30),
    }  # fmt: skip
    return Invoice(**{**base, **kw})


def test_wrong_total_is_reported():
    line = Line("eau_potable", "Eau", D("100.00"), D("5.5"))
    inv = _invoice(lines=[line], total_ttc=D("120.00"))
    assert any("total TTC" in issue for issue in inv.check())


def test_index_mismatch_is_reported():
    inv = _invoice(index_ancien=D("10"), index_nouveau=D("20"), volume_m3=D("9"))
    assert any("index" in issue for issue in inv.check())


def test_line_amount_mismatch_is_reported():
    line = Line("eau_potable", "Eau", D("50.00"), D("5.5"), D("10"), "m3", D("1.44"))
    assert any("Eau" in issue for issue in _invoice(lines=[line]).check())


def test_unknown_type_and_reversed_period_are_reported():
    inv = _invoice(type="autre", periode_debut=date(2025, 2, 1), periode_fin=date(2025, 1, 1))
    issues = inv.check()
    assert any("type inconnu" in i for i in issues)
    assert any("période" in i for i in issues)
