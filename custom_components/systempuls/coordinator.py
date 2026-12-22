"""Zentrale Abfrage: ein Durchlauf je Intervall für alle Module."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import CONF_FUEHLER, CONF_INTERVALL, CONF_ZIEL, DOMAIN, INTERVALL_STANDARD
from .quelle import LokaleQuelle
from .speicher import Verlauf

_LOGGER = logging.getLogger(__name__)

# Bleibt bei einem Neuladen gleich und ist nach jedem HA-Start neu.
PROZESS = uuid4().hex
SPEICHERN_NACH = 300

type SystempulsEntry = ConfigEntry[SystempulsCoordinator]


def speicher(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


class SystempulsCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Liest die Quelle und führt den 7-Tage-Verlauf."""

    config_entry: SystempulsEntry

    def __init__(self, hass: HomeAssistant, entry: SystempulsEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_INTERVALL, INTERVALL_STANDARD)
            ),
        )
        self.quelle = LokaleQuelle()
        self.verlauf = Verlauf()
        self.unsauber = False
        self.geraet_id: str | None = None  # Hauptgerät, setzt __init__.py
        self._store = speicher(hass, entry.entry_id)
        self._sauber = False
        self._geplant = False
        self.module = {s.subentry_type for s in entry.subentries.values()}
        self.fuehler = {
            s.data[CONF_FUEHLER]
            for s in entry.subentries.values()
            if CONF_FUEHLER in s.data
        }
        self.ziele: dict[str, set[str]] = {}
        for s in entry.subentries.values():
            if CONF_ZIEL in s.data:
                self.ziele.setdefault(s.subentry_type, set()).add(s.data[CONF_ZIEL])

    async def _async_setup(self) -> None:
        daten = await self._store.async_load() or {}
        self.verlauf = Verlauf(daten.get("verlauf"))
        self.verlauf.behalten(self.fuehler)
        if daten.get("prozess") == PROZESS:
            self.unsauber = daten.get("unsauber", False)  # nur neu geladen
        else:
            self.unsauber = daten.get("sauber") is False
        await self._store.async_save(self._inhalt())
        self.config_entry.async_on_unload(
            self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self._stop)
        )

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        daten = await self.hass.async_add_executor_job(
            self.quelle.lesen, self.module, self.ziele
        )
        zeit = dt_util.utcnow().timestamp()
        geaendert = False
        for kennung in self.fuehler:
            wert = daten.get("temperatur", {}).get(kennung)
            if wert is not None:
                geaendert |= self.verlauf.neu(kennung, wert, zeit)
        if geaendert and not self._geplant:
            # Ein laufender Auftrag wird nicht verschoben, sonst käme er evtl. nie dran
            self._geplant = True
            self._store.async_delay_save(self._inhalt, SPEICHERN_NACH)
        if "laufzeit" in daten:
            daten["laufzeit"]["unsauber_beendet"] = self.unsauber
        return daten

    def _inhalt(self) -> dict[str, Any]:
        self._geplant = False
        return {
            "prozess": PROZESS,
            "sauber": self._sauber,
            "unsauber": self.unsauber,
            "verlauf": self.verlauf.daten,
        }

    async def _stop(self, _: Event) -> None:
        await self.abschliessen()

    async def abschliessen(self) -> None:
        """Geordnetes Ende merken und Verlauf sichern."""
        self._sauber = True
        await self._store.async_save(self._inhalt())
