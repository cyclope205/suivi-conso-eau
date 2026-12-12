from pathlib import Path
from datetime import date
from decimal import Decimal as D

from custom_components.suivi_conso_eau.invoice import Invoice, Line
from custom_components.suivi_conso_eau.stats import (
    annual_summary,
    effective,
    prix_m3,
    prorata_by_year,
)


def test_replaced_acompte_is_dropped(invoices):
    numeros = {i.numero for i in effective(list(invoices.values()))}
    assert numeros == {
        "2010/10101 A", "2011/10202 B", "2012/10303 C", "2012/10404 D",
        "2012/10505 E", "2013/10707 F", "2600000000001", "2600000000002",
    }  # fmt: skip
    assert "2013/10606 W" not in numeros


def test_price_per_m3(invoices):
    assert prix_m3(invoices["2010/10101 A"]) == D("3.81")
    assert prix_m3(invoices["2013/10707 F"]) == D("4.13")
    assert prix_m3(invoices["2600000000001"]) == D("7.01")


def test_prorata_preserves_totals_across_years(invoices):
    inv = invoices["2013/10707 F"]
    shares = prorata_by_year(inv)
    assert sorted(shares) == [2012, 2013]
    assert sum(v for v, _ in shares.values()) == D("90")
    assert sum(c for _, c in shares.values()) == inv.gross.ttc
    # 177 jours en 2012 sur 407 au total.
    assert shares[2012][0] == (D("90") * 177 / 407).quantize(D("0.001"))


def test_annual_summary_flags_incomplete_years(invoices):
    summary = annual_summary(list(invoices.values()))
    assert summary[2009].days_covered == 31 and not summary[2009].complete(2009)
    assert summary[2010].complete(2010) and summary[2012].complete(2012)
    assert summary[2013].days_covered == 230 and not summary[2013].complete(2013)
    assert 2014 not in summary and 2015 not in summary
    assert not summary[2012].estimated  # l'acompte est remplacé par la régularisation


def test_complete_year_and_estimated_flag():
    line = Line("eau_potable", "Eau", D("100.00"), D("5.5"))
    inv = Invoice(
        "E1", date(2020, 1, 15), "estime", date(2019, 1, 1), date(2019, 12, 31),
        volume_m3=D("50"), lines=[line],
    )  # fmt: skip
    year = annual_summary([inv])[2019]
    assert year.complete(2019)
    assert year.estimated
    assert year.volume == D("50")
    assert year.prix_m3 == D("2.11")


def test_monthly_prorata_preserves_totals(invoices):
    from custom_components.suivi_conso_eau.stats import monthly_summary, prorata_by_month

    inv = invoices["2600000000001"]
    months = prorata_by_month(inv)
    assert sorted(months)[0] == (2016, 10) and sorted(months)[-1] == (2017, 7)
    assert sum(v for v, _ in months.values()) == D("68")
    assert sum(c for _, c in months.values()) == inv.gross.ttc
    total = monthly_summary(list(invoices.values()))
    assert sum(v for v, _ in total.values()) == D("477")
    assert (2012, 12) in total  # l'acompte remplacé est écarté, la régularisation couvre 2012-2013


def test_components_sum_to_gross_and_to_annual(invoices):
    from custom_components.suivi_conso_eau.stats import components_by_year

    for inv in invoices.values():
        c = inv.components
        ht = c["eau_potable"] + c["assainissement"] + c["organismes_publics"]
        assert ht == inv.gross.ht and ht + c["tva"] == inv.gross.ttc
        assert 0 <= c["fixe"] <= ht
        per_year = components_by_year(inv)
        for key, value in c.items():
            assert sum(y[key] for y in per_year.values()) == value
    last = invoices["2600000000001"].components
    assert last["fixe"] == D("48.96")


def test_annual_components_sum_exactly_to_total(invoices):
    for year, item in annual_summary(list(invoices.values())).items():
        c = item.composantes
        assert (
            c["eau_potable"] + c["assainissement"] + c["organismes_publics"] + c["tva"] == item.ttc
        ), year


def test_days_covered_counts_each_calendar_day_once():
    """Périodes imbriquées, identiques, consécutives, disjointes, bissextile : jamais de jour compté deux fois."""
    import dataclasses
    from datetime import date

    from custom_components.suivi_conso_eau.csv_import import parse_csv
    from custom_components.suivi_conso_eau.stats import annual_summary

    text = (Path(__file__).parent / "fixtures" / "factures_fictives.csv").read_text(
        encoding="utf-8"
    )
    base = parse_csv(text).invoices[0]

    def inv(numero, debut, fin):
        return dataclasses.replace(
            base, numero=numero, periode_debut=debut, periode_fin=fin, remplace="", lines=base.lines
        )

    def days(*invoices):
        return {y: t.days_covered for y, t in annual_summary(list(invoices)).items()}

    d = date
    assert days(
        inv("A", d(2030, 1, 1), d(2030, 6, 30)), inv("B", d(2030, 2, 1), d(2030, 3, 31))
    ) == {2030: 181}
    assert days(
        inv("A", d(2030, 1, 1), d(2030, 6, 30)), inv("B", d(2030, 1, 1), d(2030, 6, 30))
    ) == {2030: 181}
    assert days(
        inv("A", d(2030, 1, 1), d(2030, 6, 30)), inv("B", d(2030, 7, 1), d(2030, 12, 31))
    ) == {2030: 365}
    assert days(
        inv("A", d(2030, 1, 1), d(2030, 3, 10)), inv("B", d(2030, 5, 1), d(2030, 5, 10))
    ) == {2030: 69 + 10}
    assert days(inv("A", d(2028, 1, 1), d(2028, 12, 31))) == {2028: 366}
    assert days(inv("A", d(2029, 10, 1), d(2030, 3, 31))) == {2029: 92, 2030: 90}
