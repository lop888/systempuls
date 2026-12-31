"""Hier holt Home Assistant die Binärsensoren ab. Angelegt werden sie in main/entitaeten.py."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .main.verwaltung import SystempulsEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SystempulsEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    entry.runtime_data.entitaeten.anmelden(True, async_add_entities)
