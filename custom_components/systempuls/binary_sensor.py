"""Binärsensoren von Systempuls."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_WERTE
from .coordinator import SystempulsEntry
from .entity import SystempulsEntity
from .werte import MODULE


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SystempulsEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    for sub in entry.subentries.values():
        async_add_entities(
            [
                SystempulsProblem(entry.runtime_data, sub, wert)
                for wert in MODULE[sub.subentry_type].werte
                if wert.binaer and wert.key in sub.data[CONF_WERTE]
            ],
            config_subentry_id=sub.subentry_id,
        )


class SystempulsProblem(SystempulsEntity, BinarySensorEntity):
    """An, wenn HA vor dem letzten Start nicht geordnet beendet wurde."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool:
        return self._roh
