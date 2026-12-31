"""Systempuls: Lebenszeichen und Hardwarewerte über andockbare Module."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from . import board
from .const import BOARD_AUS, CONF_BOARD, CONF_FUEHLER, CONF_WERTE, DOMAIN
from .coordinator import SystempulsCoordinator, SystempulsEntry, beiseite, speicher
from .quelle import LokaleQuelle

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: SystempulsEntry) -> bool:
    await _kennungen_festlegen(hass, entry)
    # Was bis hier geändert wurde, sieht der Koordinator gleich selbst. Ändert jemand
    # danach etwas, während das hier noch läuft, wird anschließend noch einmal neu
    # geladen. Sonst bekäme etwa ein neues Modul keine Messwerte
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
    kerne = await hass.async_add_executor_job(coordinator.quelle.kerne)
    _ueberzaehlige_entfernen(hass, entry, kerne)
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


async def _kennungen_festlegen(hass: HomeAssistant, entry: SystempulsEntry) -> None:
    """Gleiche Platten an ihrem Anschluss festmachen statt an ihrer Nummer.

    Bis 0.3.8 stand „nvme0“ in der Kennung. Nach dem nächsten Start des Rechners kann
    das eine andere sein. Es gilt, wer jetzt so heißt.
    """
    alte = {s.data.get(CONF_FUEHLER, "") for s in entry.subentries.values()}
    if not any("@" in kennung for kennung in alte):
        return
    neu = await hass.async_add_executor_job(LokaleQuelle().feste_kennungen, alte)
    vergeben = {s.unique_id for s in entry.subentries.values()}
    for sub in list(entry.subentries.values()):
        kennung = neu.get(sub.data.get(CONF_FUEHLER, ""))
        if kennung and kennung not in vergeben:
            hass.config_entries.async_update_subentry(
                entry, sub, data={**sub.data, CONF_FUEHLER: kennung}, unique_id=kennung
            )


def _ueberzaehlige_entfernen(
    hass: HomeAssistant, entry: SystempulsEntry, kerne: set[int]
) -> None:
    """Entitäten löschen, deren Haken im Modul entfernt wurde oder deren Kern fehlt.

    Einer virtuellen Maschine lassen sich Kerne wegnehmen. Kommt einer zurück, gibt ihm
    Home Assistant seine alte Entität wieder, auch mit eigenem Namen.
    """
    registry = er.async_get(hass)
    for eintrag in er.async_entries_for_config_entry(registry, entry.entry_id):
        sub_id, _, key = eintrag.unique_id.partition("-")
        sub = entry.subentries.get(sub_id)
        # "auslastung_kern-3" gehört zum Wert "auslastung_kern"
        wert, _, kern = key.partition("-")
        abgewaehlt = sub is None or wert not in sub.data[CONF_WERTE]
        if abgewaehlt or (kern and kerne and int(kern) not in kerne):
            registry.async_remove(eintrag.entity_id)
