"""Fixtures communes : factures fictives (format ancien, acompte, régularisation, nouveau).

Les factures sont inventées (aucune donnée réelle). La période de l'acompte 2013/10606 W n'est pas
imprimée sur la facture : elle est déduite de la date du dernier relevé (07/07/2012) et de la date
d'estimation (31/12/2012).
"""

from pathlib import Path

import pytest

from custom_components.suivi_conso_eau.csv_import import parse_csv

FIXTURE = Path(__file__).parent / "fixtures" / "factures_fictives.csv"


@pytest.fixture(scope="session")
def preview():
    return parse_csv(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def invoices(preview):
    return {i.numero: i for i in preview.invoices}
