"""Tests des modules Home Assistant avec un `hass` simulé (pas de démarrage réel de HA)."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.recorder.statistics import valid_statistic_id
from homeassistant.exceptions import ServiceValidationError

from custom_components.suivi_conso_eau import Manager, _handle_import
from custom_components.suivi_conso_eau import recorder_stats as rs
from custom_components.suivi_conso_eau.const import DOMAIN
from custom_components.suivi_conso_eau.sensor import CostTotal, LastPrice, VolumeTotal

CSV = __import__("pathlib").Path(__file__).parent / "fixtures" / "factures_fictives.csv"


def _manager(invoices):
    manager = Manager.__new__(Manager)
    manager.hass = MagicMock()
    manager.invoices = dict(invoices)
    return manager


def test_statistic_ids_and_metadata_are_accepted_by_ha_validation(invoices):
    assert valid_statistic_id(rs.VOLUME_ID) and valid_statistic_id(rs.COST_ID)
    captured = []
    with patch.object(
        rs, "async_add_external_statistics", lambda h, m, s: captured.append((m, list(s)))
    ):
        rs.async_publish(MagicMock(), list(invoices.values()))
    assert [m["statistic_id"] for m, _ in captured] == [rs.VOLUME_ID, rs.COST_ID]
    for meta, rows in captured:
        assert {
            "mean_type",
            "unit_class",
            "unit_of_measurement",
            "statistic_id",
            "source",
            "name",
        } <= set(meta)
        assert meta["source"] == DOMAIN and meta["has_sum"] is True
        assert [r["sum"] for r in rows] == sorted(r["sum"] for r in rows)
    assert captured[0][0]["unit_class"] == "volume"
    assert captured[0][0]["unit_of_measurement"] == "m³"
    assert captured[1][0]["unit_of_measurement"] == "EUR"


def test_sensors_values(invoices):
    manager = _manager(invoices)
    entry = MagicMock(entry_id="e1")
    assert VolumeTotal(manager, entry, "v", "V").native_value == 477.0
    assert CostTotal(manager, entry, "c", "C").native_value == pytest.approx(2314.49)
    assert LastPrice(manager, entry, "p", "P").native_value == 7.38


def test_sensors_empty():
    manager = _manager({})
    entry = MagicMock(entry_id="e1")
    for cls in (VolumeTotal, CostTotal, LastPrice):
        assert cls(manager, entry, "k", "n").native_value is None


def test_import_service_preview_then_save(invoices):
    manager = _manager({})
    manager.async_add = AsyncMock()
    hass = MagicMock()
    hass.data = {DOMAIN: manager}
    call = MagicMock(hass=hass, data={"csv": CSV.read_text(encoding="utf-8"), "enregistrer": False})
    out = asyncio.run(_handle_import(call))
    assert out["enregistre"] is False and len(out["factures"]) == 9 and not out["erreurs"]
    manager.async_add.assert_not_awaited()
    call.data["enregistrer"] = True
    assert asyncio.run(_handle_import(call))["enregistre"] is True
    manager.async_add.assert_awaited_once()


def test_import_service_never_saves_on_error():
    manager = _manager({})
    manager.async_add = AsyncMock()
    hass = MagicMock()
    hass.data = {DOMAIN: manager}
    bad = "facture;rubrique;montant_ht;taux_tva\nA;eau_potable;abc;5,5\n"
    out = asyncio.run(_handle_import(MagicMock(hass=hass, data={"csv": bad, "enregistrer": True})))
    assert out["enregistre"] is False and out["erreurs"]
    manager.async_add.assert_not_awaited()


def test_import_service_requires_setup_and_valid_header():
    hass = MagicMock()
    hass.data = {}
    with pytest.raises(ServiceValidationError):
        asyncio.run(
            _handle_import(MagicMock(hass=hass, data={"csv": "a;b\n", "enregistrer": False}))
        )
    hass.data = {DOMAIN: _manager({})}
    with pytest.raises(ServiceValidationError):
        asyncio.run(
            _handle_import(MagicMock(hass=hass, data={"csv": "a;b\n", "enregistrer": False}))
        )


def test_series_edge_cases(invoices):
    import copy
    from datetime import date
    from decimal import Decimal

    # Facture d'un seul jour : le point à zéro et le point final ont des horodatages différents.
    one_day = copy.deepcopy(invoices["2010/10101 A"])
    one_day.periode_debut = one_day.periode_fin = date(2010, 5, 29)
    series = rs.build_series([one_day])[rs.VOLUME_ID]
    assert len(series) == 2 and series[0][1] == 0 and series[1][1] == one_day.volume_m3
    assert series[0][0] < series[1][0]

    # Deux factures (compteurs différents) qui finissent le même jour : un seul point, avec le cumul des deux.
    first = copy.deepcopy(invoices["2010/10101 A"])
    second = copy.deepcopy(invoices["2011/10202 B"])
    second.periode_fin, second.compteur = first.periode_fin, "AUTRE"
    series = rs.build_series([first, second])[rs.VOLUME_ID]
    assert series[-1][1] == first.volume_m3 + second.volume_m3
    assert len({t for t, _ in series}) == len(series)
    assert [v for _, v in series] == sorted(v for _, v in series) and isinstance(
        series[-1][1], Decimal
    )


def test_unload_then_reload_lifecycle(invoices):
    from custom_components.suivi_conso_eau import async_setup_entry, async_unload_entry

    hass = MagicMock()
    hass.data = {}
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    hass.config_entries.async_forward_entry_setups = AsyncMock(return_value=None)
    entry = MagicMock()

    async def run():
        with (
            patch.object(Manager, "async_load", AsyncMock(return_value=None)),
            patch("custom_components.suivi_conso_eau.ws_api.async_register") as ws_reg,
            patch(
                "custom_components.suivi_conso_eau.async_register_card",
                AsyncMock(return_value=None),
            ) as card_reg,
        ):
            assert await async_setup_entry(hass, entry) is True
            assert isinstance(hass.data[DOMAIN], Manager)
            assert await async_unload_entry(hass, entry) is True
            assert DOMAIN not in hass.data
            # Déchargée : le service répond par une erreur claire, sans exception inattendue.
            call = MagicMock()
            call.hass, call.data = hass, {"csv": "x", "enregistrer": False}
            with pytest.raises(ServiceValidationError):
                await _handle_import(call)
            # Rechargée : tout est de nouveau en place.
            assert await async_setup_entry(hass, entry) is True
            assert isinstance(hass.data[DOMAIN], Manager)
            assert ws_reg.call_count == 2 and card_reg.await_count == 2

    asyncio.run(run())


def test_manager_fires_update_event_after_changes(invoices):
    manager = _manager({})
    manager._save = AsyncMock()
    manager.async_delete_image = AsyncMock()
    with (
        patch("custom_components.suivi_conso_eau.async_publish"),
        patch("custom_components.suivi_conso_eau.async_reset"),
        patch("custom_components.suivi_conso_eau.async_dispatcher_send"),
    ):
        asyncio.run(manager.async_add([invoices["2010/10101 A"]]))
        manager.hass.bus.async_fire.assert_called_with("suivi_conso_eau_updated")
        manager.hass.bus.async_fire.reset_mock()
        asyncio.run(manager.async_delete_year(2010))
        manager.hass.bus.async_fire.assert_called_with("suivi_conso_eau_updated")
