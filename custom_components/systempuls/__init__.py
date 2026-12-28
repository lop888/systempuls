"""Systempuls: Lebenszeichen und Hardwarewerte über andockbare Module."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from . import board
from .const import BOARD_AUS, CONF_BOARD, CONF_WERTE, DOMAIN
from .coordinator import SystempulsCoordinator, SystempulsEntry, beiseite, speicher

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: SystempulsEntry) -> bool:
    # Vor allem anderen: Ändert jemand etwas, während das hier noch läuft, wird danach
    # noch einmal neu geladen. Sonst bekäme etwa ein neues Modul keine Messwerte
    entry.async_on_unload(entry.add_update_listener(_neu_laden))
    coordinator = SystempulsCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Systempuls",
    )
    coordinator.geraet_id = geraet.id
    _abgewaehlte_entfernen(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.zweite_messung()
    await board.async_zeigen(hass, entry.options.get(CONF_BOARD, BOARD_AUS))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SystempulsEntry) -> bool:
    if ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.abschliessen()
        # Beim Neuladen bleibt das Board stehen, sonst springt eine offene Seite weg
        if entry.disabled_by:
            board.async_entfernen(hass)
    return ok


async def async_remove_entry(hass: HomeAssistant, entry: SystempulsEntry) -> None:
    board.async_entfernen(hass)
    await speicher(hass, entry.entry_id).async_remove()
    await beiseite(hass, entry.entry_id).async_remove()


async def _neu_laden(hass: HomeAssistant, entry: SystempulsEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def _abgewaehlte_entfernen(hass: HomeAssistant, entry: SystempulsEntry) -> None:
    """Entitäten löschen, deren Haken im Modul entfernt wurde."""
    registry = er.async_get(hass)
    for eintrag in er.async_entries_for_config_entry(registry, entry.entry_id):
        sub_id, _, key = eintrag.unique_id.partition("-")
        sub = entry.subentries.get(sub_id)
        # "auslastung_kern-3" gehört zum Wert "auslastung_kern"
        if sub is None or key.partition("-")[0] not in sub.data[CONF_WERTE]:
            registry.async_remove(eintrag.entity_id)
