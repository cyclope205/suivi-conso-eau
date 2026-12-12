from decimal import Decimal as D

from custom_components.suivi_conso_eau.recorder_stats import (
    COST_ID,
    VOLUME_ID,
    build_series,
)
from custom_components.suivi_conso_eau.serialize import (
    invoice_from_dict,
    invoice_to_dict,
)


def test_roundtrip_is_lossless_and_json_safe(invoices):
    import json

    for inv in invoices.values():
        data = json.loads(json.dumps(invoice_to_dict(inv)))
        assert invoice_from_dict(data) == inv


def test_series_are_cumulative_hourly_and_skip_replaced(invoices):
    series = build_series(list(invoices.values()))
    vol = series[VOLUME_ID]
    # 8 factures effectives (l'acompte remplacé est écarté), triées dans le temps.
    assert [v for _, v in vol] == [
        D(x) for x in ("0", "52", "110", "155", "205", "255", "345", "413", "477")
    ]
    assert all(s.minute == s.second == s.microsecond == 0 for s, _ in vol)
    assert all(s.tzinfo is not None for s, _ in vol)
    assert vol == sorted(vol)
    costs = [c for _, c in series[COST_ID]]
    assert costs == sorted(costs)
    assert costs[0] == D("0") and costs[1] == D("198.07")


def test_same_day_invoices_keep_one_point(invoices):
    inv = invoices["2010/10101 A"]
    twin = invoice_from_dict(invoice_to_dict(inv))
    twin.numero = "TWIN"
    series = build_series([inv, twin])
    assert len(series[VOLUME_ID]) == 2  # point de départ + un seul point de fin
    assert series[VOLUME_ID][-1][1] == D("104")
