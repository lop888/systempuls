"""Systempuls: Lebenszeichen und Hardwarewerte über andockbare Module.

Hier steht nur, was Home Assistant aufruft. Verwaltet wird in main/, gemessen in module/.
"""

from __future__ import annotations

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant

from .main import fenster, gedaechtnis, oberflaeche
from .main.verwaltung import SystempulsEntry, Verwaltung, verzeichnis

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: SystempulsEntry) -> bool:
    main = entry.runtime_data = Verwaltung(hass, entry, await verzeichnis(hass))
    await fenster.anmelden(hass)

    async def stoppen(_: Event) -> None:
        await main.beenden()

    try:
        await main.beginnen()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await main.beenden()  # Sonst liefen die Module ohne Eintrag weiter
        raise
    entry.async_on_unload(hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, stoppen))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SystempulsEntry) -> bool:
    if ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.beenden()
        # Beim Neuladen bleibt alles stehen, sonst springt eine offene Seite weg
        if entry.disabled_by:
            _abmelden(hass)
    return ok


def _abmelden(hass: HomeAssistant) -> None:
    oberflaeche.abmelden(hass)
    fenster.abmelden(hass)


async def async_remove_entry(hass: HomeAssistant, entry: SystempulsEntry) -> None:
    _abmelden(hass)
    await gedaechtnis.loeschen(hass, entry.entry_id)
