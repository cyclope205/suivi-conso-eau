from datetime import date
from decimal import Decimal as D

import pytest

from custom_components.suivi_conso_eau.csv_import import CsvImportError, parse_csv

HEAD = "facture;date_emission;type;periode_debut;periode_fin;rubrique;montant_ht;taux_tva\n"


def test_fixture_is_imported_without_error(preview):
    assert preview.ok
    assert len(preview.invoices) == 9


def test_header_is_carried_by_first_row_only(invoices):
    inv = invoices["2013/10707 F"]
    assert inv.date_emission == date(2013, 11, 16)
    assert inv.remplace == "2013/10606 W"
    assert len(inv.lines) == 12


def test_negative_acompte_and_french_decimals(invoices):
    acompte = [ln for ln in invoices["2013/10707 F"].lines if ln.rubrique == "acompte"]
    assert [ln.montant_ht for ln in acompte] == [D("-98.21"), D("-86.70")]
    assert invoices["2600000000001"].lines[0].prix_unitaire_ht == D("34.21")


def test_line_periods_are_kept(invoices):
    first = invoices["2600000000001"].lines[0]
    assert (first.debut, first.fin) == (date(2016, 10, 22), date(2016, 12, 31))
    assert first.is_fixed


def test_missing_column_raises():
    with pytest.raises(CsvImportError, match="colonnes manquantes"):
        parse_csv("facture;rubrique\nA;eau_potable\n")


def test_bad_number_excludes_the_invoice():
    text = HEAD + "A;01/01/2026;reel;01/01/2025;30/06/2025;eau_potable;abc;5,5\n"
    result = parse_csv(text)
    assert not result.invoices
    assert "valeur numérique invalide" in result.errors[0]


def test_inconsistent_header_is_reported():
    text = (
        HEAD
        + "A;01/01/2026;reel;01/01/2025;30/06/2025;eau_potable;10,00;5,5\n"
        + "A;02/01/2026;;;;eau_potable;10,00;5,5\n"
    )
    result = parse_csv(text)
    assert not result.invoices
    assert "date_emission incohérent" in result.errors[0]


def test_missing_header_fields_are_reported():
    result = parse_csv(HEAD + "A;;reel;01/01/2025;30/06/2025;eau_potable;10,00;5,5\n")
    assert "date_emission" in result.errors[0]


def test_comma_delimiter_bom_and_iso_dates():
    text = (
        "﻿"
        + HEAD.replace(";", ",")
        + "A,2026-01-01,reel,2025-01-01,2025-06-30,eau_potable,10.50,5.5\n"
    )
    result = parse_csv(text)
    assert result.invoices[0].lines[0].montant_ht == D("10.50")
    assert result.invoices[0].periode_fin == date(2025, 6, 30)


def test_issues_are_surfaced_in_preview():
    text = HEAD.replace("rubrique", "total_ttc;rubrique") + (
        "A;01/01/2026;reel;01/01/2025;30/06/2025;999,00;eau_potable;10,00;5,5\n"
    )
    result = parse_csv(text)
    assert not result.ok
    assert any("total TTC" in i for i in result.issues["A"])
