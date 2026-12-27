"""Sensoren: ungelesene Vorschläge (zählt im Menü) und Zeit der letzten Prüfung."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SIGNAL_NEU
from .kern import Kern


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
                            ) -> None:
    async_add_entities([Ungelesen(entry.runtime_data), LetztePruefung(entry.runtime_data)])


class _Basis(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    kennung = ""

    def __init__(self, k: Kern) -> None:
        self.k = k
        self._attr_unique_id = f"{DOMAIN}_{self.kennung}"
        self._attr_translation_key = self.kennung
        self.entity_id = f"sensor.{DOMAIN}_{self.kennung}"
        self._attr_device_info = k.geraet_info()

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NEU, self._neu))

    @callback
    def _neu(self) -> None:
        self.async_write_ha_state()


class Ungelesen(_Basis):
    kennung = "ungelesen"
    _attr_icon = "mdi:update"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int:
        return self.k.zahlen()["ungelesen"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {k: v for k, v in self.k.zahlen().items() if k != "ungelesen"}


class LetztePruefung(_Basis):
    kennung = "letzte_pruefung"
    _attr_icon = "mdi:clipboard-text-clock-outline"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> Any:
        laeufe = self.k.daten["laeufe"]
        return dt_util.parse_datetime(laeufe[0]["zeit"]) if laeufe else None
