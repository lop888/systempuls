"""Zentrale Abfrage: ein Durchlauf je Intervall für alle Module."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future
from datetime import datetime, timedelta
from functools import partial
from threading import Thread
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HassJob, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import CONF_FUEHLER, CONF_INTERVALL, CONF_ZIEL, DOMAIN, INTERVALL_STANDARD
from .quelle import CPU_FUEHLER, LokaleQuelle
from .speicher import Verlauf, brauchbares

_LOGGER = logging.getLogger(__name__)

# Bleibt bei einem Neuladen gleich und ist nach jedem HA-Start neu.
PROZESS = uuid4().hex
SPEICHERN_NACH = 300
# So lange darf ein Laufwerk oder Fühler brauchen, normal sind Millisekunden.
ZEITLIMIT = 5
# Eine CPU springt in Sekunden um 15 Grad. Nur einmal je Abfrage gemessen, träfe das
# Lastspitzen je nach Zeitpunkt immer oder nie. Andere Fühler sind träge, und
# Festplatten hielte häufiges Ablesen wach.
MESSTAKT = 2
# CPU-Last und Raten brauchen zwei Messungen. Die zweite kommt bald nach dem Start,
# sonst fehlten sie ein ganzes Intervall lang, im Extremfall eine Stunde.
ZWEITE_MESSUNG = 5
ZWEI_MESSUNGEN = {"cpu", "datentraeger", "netzwerk"}
MITTEL_HOECHSTENS = 60  # Sekunden, "Aktuell" soll auch bei langem Abstand aktuell sein

type SystempulsEntry = ConfigEntry[SystempulsCoordinator]
type Teil = tuple[str, str | None]


def speicher(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


def beiseite(hass: HomeAssistant, entry_id: str) -> Store[Any]:
    """Hier liegt der alte Inhalt, wenn etwas davon unbrauchbar war."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.unlesbar")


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
        # (Modul, Laufwerk/Anschluss/Fühler oder None) -> Titel fürs Log
        self.teile: dict[Teil, str] = {
            (s.subentry_type, s.data.get(CONF_ZIEL, s.data.get(CONF_FUEHLER))): s.title
            for s in entry.subentries.values()
        }
        self.fuehler = {ziel for modul, ziel in self.teile if modul == "temperatur"}
        self.schnelle = {k for k in self.fuehler if k.startswith(CPU_FUEHLER)}
        self._proben: dict[str, deque[tuple[float, float]]] = {
            k: deque(maxlen=MITTEL_HOECHSTENS // MESSTAKT + 1) for k in self.schnelle
        }
        # Je CPU-Fühler die Messung zwischen zwei Abfragen
        self._messungen: dict[str, asyncio.Future[dict[str, float]]] = {}
        # Wann zuletzt abgefragt wurde. Anders als die Uhrzeit springt diese Uhr nie
        self._abgefragt = 0.0
        self._auftraege: dict[Teil, asyncio.Future[dict[str, dict[str, Any]]]] = {}
        self._stumm: set[Teil] = set()

    async def _async_setup(self) -> None:
        roh = await self._store.async_load()
        daten = brauchbares(roh)
        if roh is not None and daten != roh:
            rest = beiseite(self.hass, self.config_entry.entry_id)
            _LOGGER.warning(
                "Ein Teil von .storage/%s ist unbrauchbar und wird übergangen. "
                "Der alte Inhalt liegt in .storage/%s",
                self._store.key,
                rest.key,
            )
            await rest.async_save(roh)
        verlauf = daten.get("verlauf", {})
        if fremd := verlauf.keys() - self.fuehler:
            # Seit 0.3.9 heißen manche Fühler anders, ihr Verlauf zieht mit um
            umzug = await self.hass.async_add_executor_job(
                self.quelle.feste_kennungen, fremd
            )
            verlauf = {umzug[k]: verlauf[k] for k in umzug} | verlauf
        self.verlauf = Verlauf(verlauf)
        self.verlauf.behalten(self.fuehler)
        if daten.get("prozess") == PROZESS:
            self.unsauber = daten.get("unsauber", False)  # nur neu geladen
        else:
            self.unsauber = daten.get("sauber") is False
        await self._store.async_save(self._inhalt())
        self.config_entry.async_on_unload(
            self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self._stop)
        )
        if self.schnelle and not self.config_entry.pref_disable_polling:
            self.config_entry.async_on_unload(
                async_track_time_interval(
                    self.hass,
                    self._zwischenmessen,
                    timedelta(seconds=MESSTAKT),
                    name=f"{DOMAIN} CPU-Temperatur",
                    cancel_on_shutdown=True,
                )
            )

    def zweite_messung(self) -> None:
        """Nach dem Start nicht erst das ganze Intervall abwarten."""
        braucht = any(modul in ZWEI_MESSUNGEN for modul, _ in self.teile)
        if not braucht or self.config_entry.pref_disable_polling:
            return
        self.config_entry.async_on_unload(
            async_call_later(
                self.hass,
                ZWEITE_MESSUNG,
                HassJob(self._zweite, cancel_on_shutdown=True),
            )
        )

    async def _zweite(self, _: datetime) -> None:
        await self.async_refresh()

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        daten = await self._lesen()
        gemessen = daten.get("temperatur", {})
        self._aufnehmen(gemessen)
        zeit = time.monotonic()
        for kennung in self.schnelle:
            mittel = self._mittel(kennung, zeit)
            self._proben[kennung].clear()
            if kennung in gemessen and mittel is not None:
                gemessen[kennung] = mittel
        # Für die nächste Abfrage zählt nur, was von jetzt an beginnt, auch wenn diese
        # hier von Hand kam. Eine Messung, die gerade noch läuft, gehört nicht dazu
        self._abgefragt = zeit
        if "laufzeit" in daten:
            daten["laufzeit"]["unsauber_beendet"] = self.unsauber
        return daten

    @callback
    def _zwischenmessen(self, _: datetime) -> None:
        """CPU-Fühler auch zwischen zwei Abfragen messen, jeden für sich."""
        for kennung in self.schnelle:
            messung = self._messungen.get(kennung)
            if messung is not None and not messung.done():
                continue  # hängt: nicht verdoppeln, die Abfrage meldet das
            messung = self._im_faden(self.quelle.nachmessen, {kennung})
            messung.add_done_callback(partial(self._zwischenwert, time.monotonic()))
            self._messungen[kennung] = messung

    @callback
    def _zwischenwert(
        self, begonnen: float, messung: asyncio.Future[dict[str, float]]
    ) -> None:
        if not messung.cancelled():
            self._aufnehmen(messung.result(), begonnen)

    def _aufnehmen(
        self, gemessen: dict[str, float], begonnen: float | None = None
    ) -> None:
        """Messwerte in Verlauf und Mittelwert übernehmen."""
        if self._sauber:
            return  # schon abgelöst: überschriebe sonst den Stand des Nachfolgers
        zeit = dt_util.utcnow().timestamp()
        begonnen = time.monotonic() if begonnen is None else begonnen
        geaendert = False
        for kennung, wert in gemessen.items():
            geaendert |= self.verlauf.neu(kennung, wert, zeit)
            if kennung in self.schnelle and begonnen > self._abgefragt:
                self._proben[kennung].append((begonnen, wert))
        if geaendert and not self._geplant:
            # Ein laufender Auftrag wird nicht verschoben, sonst käme er evtl. nie dran
            self._geplant = True
            self._store.async_delay_save(self._inhalt, SPEICHERN_NACH)

    def _mittel(self, kennung: str, zeit: float) -> float | None:
        """Mittelwert seit der letzten Abfrage, höchstens über eine Minute."""
        fenster = min(self.update_interval.total_seconds(), MITTEL_HOECHSTENS)
        werte = [wert for t, wert in self._proben[kennung] if t > zeit - fenster]
        return round(sum(werte) / len(werte), 1) if werte else None

    async def _lesen(self) -> dict[str, dict[str, Any]]:
        """Jedes Laufwerk und jeden Fühler für sich lesen.

        Antwortet eines nicht mehr (sterbende Platte), fehlen nur dessen Werte.
        Sonst bliebe alles unbemerkt auf dem letzten Stand stehen.
        """
        warten = []
        for teil in self.teile:
            auftrag = self._auftraege.get(teil)
            if auftrag is None or auftrag.done():
                modul, ziel = teil
                ziele = {modul: {ziel}} if ziel else {}
                auftrag = self._im_faden(self.quelle.lesen, {modul}, ziele)
                self._auftraege[teil] = auftrag
            elif teil in self._stumm:
                continue  # hängt schon länger: weder verdoppeln noch abwarten
            warten.append(auftrag)
        if warten:
            await asyncio.wait(warten, timeout=ZEITLIMIT)

        daten: dict[str, dict[str, Any]] = {}
        for teil, auftrag in self._auftraege.items():
            modul = teil[0]
            daten.setdefault(modul, {})
            if auftrag.done():
                daten[modul].update(auftrag.result()[modul])
                if teil in self._stumm:
                    self._stumm.discard(teil)
                    _LOGGER.info("%s antwortet wieder", self.teile[teil])
            elif teil not in self._stumm:
                self._stumm.add(teil)
                _LOGGER.warning(
                    "%s antwortet nicht, die Werte fehlen so lange", self.teile[teil]
                )
        return daten

    def _im_faden[T](self, lies: Callable[..., T], *args: Any) -> asyncio.Future[T]:
        """Lesen in einem eigenen Faden, nicht in einem von Home Assistant.

        Dort gibt es nur 64 für alles zusammen. Was hängt, gibt seinen nicht mehr her,
        und mit jedem Neuladen käme einer dazu, bis ganz Home Assistant stillsteht.
        Außerdem würde es beim Beenden darauf warten.
        """
        ergebnis: Future[T] = Future()
        ergebnis.set_running_or_notify_cancel()  # läuft und lässt sich nicht abbrechen

        def lauf() -> None:
            try:
                ergebnis.set_result(lies(*args))
            except BaseException as fehler:  # noqa: BLE001 - meldet die Abfrage
                ergebnis.set_exception(fehler)

        Thread(target=lauf, name=DOMAIN, daemon=True).start()
        return asyncio.wrap_future(ergebnis, loop=self.hass.loop)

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
