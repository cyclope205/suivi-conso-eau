from custom_components.suivi_conso_eau.summary import build_summary


def test_summary_totals_and_superseded(invoices):
    s = build_summary(list(invoices.values()))
    assert s["total"]["factures"] == 8
    assert s["total"]["volume"] == 477.0
    assert s["total"]["ttc"] == 2314.49
    by = {f["numero"]: f for f in s["factures"]}
    assert by["2013/10606 W"]["remplacee_par"] == "2013/10707 F"
    assert by["2013/10707 F"]["remplacee_par"] is None
    assert by["2600000000001"]["prix_m3"] == 7.01
    assert [f["fin"] for f in s["factures"]] == sorted(f["fin"] for f in s["factures"])
    assert all(isinstance(a["annee"], int) for a in s["annuel"])
    by_year = {a["annee"]: a for a in s["annuel"]}
    assert by_year[2010]["complet"] and not by_year[2013]["complet"]


def test_summary_empty():
    s = build_summary([])
    assert s["factures"] == [] and s["total"]["prix_moyen"] is None


def test_summary_has_monthly_series(invoices):
    s = build_summary(list(invoices.values()))
    assert round(sum(m["volume"] for m in s["mensuel"]), 3) == 477.0
    assert [m["mois"] for m in s["mensuel"]] == sorted(m["mois"] for m in s["mensuel"])
