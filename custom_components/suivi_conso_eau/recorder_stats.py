"""Statistiques externes (recorder) : cumuls de volume et de coût, une valeur par facture."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from homeassistant.components.recorder.models import StatisticData, StatisticMeanType
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.const import UnitOfVolume
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .invoice import Invoice
from .stats import effective

VOLUME_ID = f"{DOMAIN}:volume"
COST_ID = f"{DOMAIN}:cout_ttc"


def build_series(invoices: list[Invoice]) -> dict[str, list[tuple[datetime, Decimal]]]:
    """Cumuls au début de la journée de fin de période (heure locale), triés dans le temps,
    précédés d'un point à zéro au début de la première période.

    Une seule valeur par heure est permise : si deux factures finissent le même jour,
    la seconde remplace la première avec le cumul complet.
    """
    volume = cost = Decimal(0)
    vol_pts: dict[datetime, Decimal] = {}
    cost_pts: dict[datetime, Decimal] = {}
    ordered = sorted(effective(invoices), key=lambda i: (i.periode_fin, i.date_emission))
    if ordered:
        # Point de départ à zéro : sans lui, la première facture n'a pas de valeur
        # précédente et son volume n'apparaît pas dans les graphiques par période.
        base = dt_util.start_of_local_day(ordered[0].periode_debut)
        if base >= dt_util.start_of_local_day(ordered[0].periode_fin):
            # Période d'un seul jour : le zéro ne doit pas être écrasé par le cumul de la première facture.
            base = dt_util.start_of_local_day(ordered[0].periode_debut - timedelta(days=1))
        vol_pts[base] = cost_pts[base] = Decimal(0)
    for inv in ordered:
        volume += inv.volume_m3 or Decimal(0)
        cost += inv.gross.ttc
        start = dt_util.start_of_local_day(inv.periode_fin)
        vol_pts[start] = volume
        cost_pts[start] = cost
    return {VOLUME_ID: sorted(vol_pts.items()), COST_ID: sorted(cost_pts.items())}


def _rows(points: list[tuple[datetime, Decimal]]) -> list[StatisticData]:
    return [StatisticData(start=s, state=float(v), sum=float(v)) for s, v in points]


@callback
def async_publish(hass: HomeAssistant, invoices: list[Invoice]) -> None:
    """Envoie les cumuls au recorder ; remplace les valeurs déjà importées aux mêmes heures."""
    series = build_series(invoices)
    meta = (
        (VOLUME_ID, "Eau - volume cumulé", UnitOfVolume.CUBIC_METERS, "volume"),
        (COST_ID, "Eau - coût TTC cumulé", "EUR", None),
    )
    for statistic_id, name, unit, unit_class in meta:
        if not series[statistic_id]:
            continue
        async_add_external_statistics(
            hass,
            {
                "mean_type": StatisticMeanType.NONE,
                "has_sum": True,
                "name": name,
                "source": DOMAIN,
                "statistic_id": statistic_id,
                "unit_class": unit_class,
                "unit_of_measurement": unit,
            },
            _rows(series[statistic_id]),
        )


@callback
def async_reset(hass: HomeAssistant, invoices: list[Invoice]) -> None:
    """Efface les cumuls déjà importés puis republie ceux des factures restantes.

    Nécessaire après une suppression : `async_publish` seul ne retire pas les anciens points.
    Les deux opérations passent par la même file du recorder, dans cet ordre.
    """
    get_instance(hass).async_clear_statistics([VOLUME_ID, COST_ID])
    async_publish(hass, invoices)
