"""Sensoren von Systempuls."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_FUEHLER, CONF_WERTE, FENSTER_STUNDEN
from .coordinator import SystempulsEntry
from .entity import SystempulsEntity
from .werte import MODULE, Wert


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SystempulsEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    for sub in entry.subentries.values():
        neu: list[SystempulsSensor] = []
        for wert in MODULE[sub.subentry_type].werte:
            if wert.binaer or wert.key not in sub.data[CONF_WERTE]:
                continue
            if wert.je_kern:
                _kerne_anlegen(entry, sub, wert, async_add_entities)
            elif sub.subentry_type == "temperatur":
                neu.append(SystempulsTemperatur(coordinator, sub, wert))
            else:
                neu.append(SystempulsSensor(coordinator, sub, wert))
        async_add_entities(neu, config_subentry_id=sub.subentry_id)


def _kerne_anlegen(
    entry: SystempulsEntry,
    sub: ConfigSubentry,
    wert: Wert,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Je Kern eine Entität, auch wenn ein Kern erst später Werte liefert.

    Welche Kerne es gibt, zeigt erst die Messung. War sie beim Start nicht möglich,
    blieben sonst alle bis zum nächsten Neuladen „nicht verfügbar“.
    """
    coordinator = entry.runtime_data
    angelegt: set[int] = set()

    @callback
    def nachsehen() -> None:
        kerne = coordinator.data.get(sub.subentry_type, {}).get(wert.key) or {}
        if neu := [k for k in kerne if k not in angelegt]:
            angelegt.update(neu)
            async_add_entities(
                [SystempulsSensor(coordinator, sub, wert, k) for k in neu],
                config_subentry_id=sub.subentry_id,
            )

    nachsehen()
    entry.async_on_unload(coordinator.async_add_listener(nachsehen))


class SystempulsSensor(SystempulsEntity, SensorEntity):
    """Ein Messwert."""

    # Nicht in die Datenbank: Dafür gibt es den Anteil auch als eigenen Wert
    _unrecorded_attributes = frozenset({"belegt_prozent"})

    def __init__(self, coordinator, sub, wert, kern=None) -> None:
        super().__init__(coordinator, sub, wert, kern)
        self._attr_device_class = wert.klasse
        self._attr_native_unit_of_measurement = wert.einheit
        self._attr_suggested_unit_of_measurement = wert.anzeige_einheit
        self._attr_suggested_display_precision = wert.stellen
        if wert.zaehler:
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        elif wert.verlauf:
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> Any:
        return self._roh

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Den Anteil braucht das Board auch dann, wenn nur Mengen angehakt sind.

        Nachrechnen kann es ihn nicht: Laufwerke halten einen Teil zurück.
        """
        if not self._wert.anteil:
            return None
        return {"belegt_prozent": self._messwerte.get("belegt_prozent")}


class SystempulsTemperatur(SystempulsSensor):
    """Aktueller Wert oder Min/Max der letzten 7 Tage eines Fühlers."""

    @property
    def _auswertung(self) -> dict[str, Any] | None:
        return self.coordinator.verlauf.auswerten(
            self._sub.data[CONF_FUEHLER], dt_util.utcnow().timestamp()
        )

    @property
    def _roh(self) -> Any:
        if self._wert.key == "aktuell":
            return self.coordinator.data.get("temperatur", {}).get(
                self._sub.data[CONF_FUEHLER]
            )
        werte = self._auswertung
        return werte[self._wert.key[:3]] if werte else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self._wert.key == "aktuell" or not (werte := self._auswertung):
            return None
        return {
            "zeitpunkt": dt_util.as_local(
                dt_util.utc_from_timestamp(werte[f"{self._wert.key[:3]}_zeit"])
            ).replace(microsecond=0),
            "stunden_mit_daten": werte["stunden"],
            "stunden_gesamt": FENSTER_STUNDEN,
        }
