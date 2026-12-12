"""Capteurs : volume cumulé, coût TTC cumulé et dernier prix au m³."""

from __future__ import annotations

from decimal import Decimal

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfVolume
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, SIGNAL_UPDATED
from .stats import effective, prix_m3


class _Base(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager, entry: ConfigEntry, key: str, name: str) -> None:
        self._manager = manager
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_name = name

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATED, self._refresh))

    @callback
    def _refresh(self) -> None:
        self.async_write_ha_state()

    def _effective(self):
        return sorted(effective(list(self._manager.invoices.values())), key=lambda i: i.periode_fin)


class VolumeTotal(_Base):
    _attr_device_class = SensorDeviceClass.WATER
    _attr_native_unit_of_measurement = UnitOfVolume.CUBIC_METERS
    _attr_state_class = SensorStateClass.TOTAL

    @property
    def native_value(self) -> float | None:
        inv = self._effective()
        return float(sum((i.volume_m3 or Decimal(0) for i in inv), Decimal(0))) if inv else None


class CostTotal(_Base):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "EUR"
    _attr_state_class = SensorStateClass.TOTAL

    @property
    def native_value(self) -> float | None:
        inv = self._effective()
        return float(sum((i.gross.ttc for i in inv), Decimal(0))) if inv else None


class LastPrice(_Base):
    _attr_native_unit_of_measurement = "EUR/m³"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        for inv in reversed(self._effective()):
            price = prix_m3(inv)
            if price is not None:
                return float(price)
        return None


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    manager = hass.data[DOMAIN]
    async_add_entities(
        [
            VolumeTotal(manager, entry, "volume_total", "Volume cumulé"),
            CostTotal(manager, entry, "cout_total", "Coût TTC cumulé"),
            LastPrice(manager, entry, "prix_m3", "Dernier prix au m³"),
        ]
    )
