"""Die Abfrage: in jedem Intervall einmal durch alle laufenden Module.

Sie ist zugleich das Lebenszeichen. Wer nicht antwortet, sich verrechnet oder etwas liefert,
das nicht zu seinem Steckbrief passt, fällt hier auf. Eine eigene Überwachungsschleife gibt
es deshalb nicht.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from itertools import groupby
from math import isfinite
from typing import TYPE_CHECKING, Any

from homeassistant.core import CALLBACK_TYPE, HassJob, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from ..gemeinsam import Daten, Haengt, Modul
from .platz import LEER, Platz
from .schnittstellen import ERWARTBAR
from .ueberwachung import GESCHEITERT, LUECKEN, Grund, Zustand
from .verzeichnis import Manifest, Wert

if TYPE_CHECKING:
    from .schnittstellen import Zugang
    from .verwaltung import Verwaltung

_LOGGER = logging.getLogger(__name__.rpartition(".main")[0])

# CPU-Last und Raten brauchen zwei Messungen. Die zweite kommt bald nach dem Start,
# sonst fehlten sie ein ganzes Intervall lang, im Extremfall eine Stunde.
ZWEITE_MESSUNG = 5
FRIST_HOECHSTENS = 15  # Sekunden; so lange darf ein Modul die anderen aufhalten


def misst(klasse: type[Modul]) -> bool:
    """Ob ein Modul selbst etwas abfragt."""
    return (
        klasse.lesen is not Modul.lesen
        or klasse.daten_abfragen is not Modul.daten_abfragen
    )


def braucht_takt(klasse: type[Modul]) -> bool:
    """Auch wer nur rechnet, muss regelmäßig drankommen. Für die anderen läuft nichts."""
    rechnet = klasse.daten_bereitstellen is not Modul.daten_bereitstellen
    return rechnet or misst(klasse)


class Abfrage(DataUpdateCoordinator[None]):
    """Fragt die Module ab und sagt danach allen Entitäten Bescheid."""

    def __init__(self, main: Verwaltung) -> None:
        super().__init__(
            main.hass,
            _LOGGER,
            config_entry=main.entry,
            name=main.entry.title,
        )
        self._main = main
        self._unlesbar: dict[str, set[str]] = {}  # Modul -> Plätze, steht schon im Log
        self._frisch: set[Platz] = set()  # brauchen bald eine zweite Messung
        self._zweite: CALLBACK_TYPE | None = None

    @callback
    def takt(self) -> None:
        """Das Intervall gilt nur, solange ein Modul läuft, das etwas misst."""
        laufend = (p.block for p in self._main.plaetze.values() if p.laeuft)
        gebraucht = any(braucht_takt(type(block)) for block in laufend)
        neu = timedelta(seconds=self._main.intervall) if gebraucht else None
        if neu != self.update_interval:
            self.update_interval = neu
            self.async_set_updated_data(None)  # stellt nur den Wecker neu

    async def _async_update_data(self) -> None:
        await self.runde(self._main.plaetze.values())
        self._main.melden()

    async def runde(self, plaetze: Iterable[Platz]) -> None:
        """Zuerst die Module, die niemanden brauchen, dann die, die auf deren Werte warten."""
        laufend = sorted((p for p in plaetze if p.laeuft), key=lambda p: p.stufe)
        for _, gruppe in groupby(laufend, key=lambda p: p.stufe):
            stufe = list(gruppe)
            await asyncio.gather(*(self._abfragen(p) for p in stufe))
            post = self._main.post
            empfaenger = {id(e): e for p in stufe if p.laeuft for e in post.liefern(p)}
            await post.zustellen(empfaenger.values())

    async def einzeln(self, platz: Platz) -> None:
        """Ein Modul abfragen, das gerade gestartet ist, ohne auf das Intervall zu warten."""
        await self.runde([platz])
        self.async_update_listeners()
        if platz.manifest.zwei_messungen and not self._main.entry.pref_disable_polling:
            self._frisch.add(platz)
            if not self._zweite:
                job = HassJob(self._nachmessen, cancel_on_shutdown=True)
                self._zweite = async_call_later(self.hass, ZWEITE_MESSUNG, job)

    async def _nachmessen(self, _: datetime) -> None:
        frisch, self._frisch, self._zweite = self._frisch, set(), None
        await self.runde(frisch)
        self.async_update_listeners()

    @callback
    def vergessen(self, platz: Platz) -> None:
        """Ein Modul läuft nicht mehr."""
        self._frisch.discard(platz)
        self._unlesbar.get(platz.art.id, set()).discard(platz.key)

    @callback
    def schluss(self) -> None:
        if self._zweite:
            self._zweite()
        self._zweite = None

    # --- Ein Modul

    async def _abfragen(self, platz: Platz) -> None:
        block, zugang = platz.block, platz.zugang
        if not block or not zugang or platz.dran is block:
            return
        platz.dran = block
        try:
            await self._messen(platz, block, zugang)
        except (Exception, SystemExit) as fehler:  # noqa: BLE001 - trifft nur dieses Modul
            if platz.laeuft and platz.block is block:
                platz.daten = LEER
                self._programmfehler(platz, fehler)
        finally:
            if platz.dran is block:
                platz.dran = None

    async def _messen(self, platz: Platz, block: Modul, zugang: Zugang) -> None:
        begonnen = time.monotonic()
        if platz.auftrag is None or platz.auftrag.done():
            platz.auftrag = zugang.aufgabe(self._lesen(block))
            frist = min(block.ZEITLIMIT_ABFRAGE, FRIST_HOECHSTENS)
        else:  # hängt schon länger: weder verdoppeln noch abwarten
            frist = 0
        auftrag = platz.auftrag
        await asyncio.wait({auftrag}, timeout=frist)
        if platz.block is not block or not platz.laeuft:
            return  # inzwischen gestoppt
        if auftrag.done() and auftrag.cancelled():
            raise RuntimeError("daten_abfragen() hat sich selbst abgebrochen")

        gemessen: Mapping[str, Any] | None = None
        grund = None
        if not auftrag.done():
            grund = Grund("haengt")
        else:
            fehler = auftrag.exception()
            if fehler is None:
                gemessen = auftrag.result()
                platz.dauer = time.monotonic() - begonnen
                platz.abgefragt = dt_util.utcnow()
            elif isinstance(fehler, Haengt):
                grund = Grund("haengt")
            elif isinstance(fehler, ERWARTBAR):
                grund = Grund("nicht_lesbar", (str(fehler)[:200],))
            else:
                raise fehler
            if not isinstance(fehler, Haengt):
                self._ins_log(platz, fehler)
        self._stumm(platz, bool(grund) and grund.code == "haengt")

        daten = block.daten_bereitstellen(None if gemessen is None else dict(gemessen))
        platz.daten, falsch = geprueft(platz.manifest, daten)
        self._bewerten(platz, grund, falsch, block.status_abfragen())

    @staticmethod
    async def _lesen(block: Modul) -> Mapping[str, Any]:
        if not misst(type(block)):
            return {}
        gemessen = await block.daten_abfragen()
        if not isinstance(gemessen, Mapping):
            raise TypeError(f"daten_abfragen() liefert {type(gemessen).__name__}")
        return gemessen

    # --- Was daraus folgt

    def _bewerten(
        self, platz: Platz, grund: Grund | None, falsch: list[str], hinweis: str | None
    ) -> None:
        werte = platz.daten.werte
        angehakt = [k for k in platz.wunsch.angehakt if platz.manifest.wert(k)]
        fehlt = [k for k in angehakt if _leer(werte.get(k))]
        platz.luecken = {k: platz.luecken.get(k, 0) + 1 for k in fehlt}
        lange = [k for k in fehlt if platz.luecken[k] >= LUECKEN]
        zustand = Zustand.EINGESCHRAENKT
        if grund:
            zustand = Zustand.GESTOERT
        elif platz.nebenbei:
            grund = platz.nebenbei
        elif falsch:
            grund = Grund("ungueltig", (", ".join(falsch),))
        elif lange and len(lange) == len(angehakt):
            zustand, grund = Zustand.GESTOERT, Grund("keine_werte")
        elif lange:
            grund = Grund("werte_fehlen", tuple(lange))
        elif hinweis:
            grund = Grund("hinweis", (str(hinweis)[:200],))
        else:
            zustand = Zustand.BEREIT
        fehler, platz.nebenbei = platz.nebenbei, None
        self._main.setzen(platz, zustand, grund)
        if fehler:
            self._zaehlen(platz, fehler)
        else:
            platz.fehler = 0
            platz.neustarts.laeuft_gut(time.monotonic())

    def _programmfehler(self, platz: Platz, fehler: BaseException) -> None:
        grund = programmgrund(fehler)
        if not platz.fehler:
            _LOGGER.error("Programmfehler im Modul %s", platz.art.id, exc_info=fehler)
        platz.nebenbei = None
        self._main.setzen(platz, Zustand.GESTOERT, grund)
        self._zaehlen(platz, grund)

    def _zaehlen(self, platz: Platz, grund: Grund) -> None:
        """Von allein wird ein Programmfehler selten wieder gut. Ein Neustart hilft eher."""
        platz.fehler += 1
        platz.neustarts.gut_seit = None
        if platz.fehler >= GESCHEITERT:
            self._main.nach_fehlern_neu(platz, grund)

    def _stumm(self, platz: Platz, haengt: bool) -> None:
        if haengt == platz.stumm:
            return
        platz.stumm = haengt
        if haengt:
            _LOGGER.warning(
                "%s antwortet nicht, die Werte fehlen so lange", platz.wunsch.titel
            )
        else:
            _LOGGER.info("%s antwortet wieder", platz.wunsch.titel)

    def _ins_log(self, platz: Platz, fehler: BaseException | None) -> None:
        """Je Modul einmal, auch wenn es mehrfach angedockt ist."""
        wer = self._unlesbar.setdefault(platz.art.id, set())
        if fehler:
            if not wer:
                _LOGGER.warning("Modul %s nicht lesbar: %s", platz.art.id, fehler)
            wer.add(platz.key)
        elif platz.key in wer:
            wer.discard(platz.key)
            if not wer:
                _LOGGER.info("Modul %s wieder lesbar", platz.art.id)


def programmgrund(fehler: BaseException) -> Grund:
    return Grund("programmfehler", (f"{type(fehler).__name__}: {fehler}"[:200],))


# --- Passt das zum Steckbrief? -----------------------------------------------


def geprueft(manifest: Manifest, daten: Any) -> tuple[Daten, list[str]]:
    """Nur durchlassen, was angekündigt war und die richtige Art hat. Dazu der Rest.

    Eine Entität, die Text statt einer Zahl bekommt, wirft in Home Assistant bei jeder
    Abfrage einen Fehler. Hier fehlt stattdessen nur dieser eine Wert.
    """
    if not isinstance(daten, Daten):
        raise TypeError(f"daten_bereitstellen() liefert {type(daten).__name__}")
    werte: dict[str, Any] = {}
    attribute: dict[str, dict[str, Any]] = {}
    falsch = []
    for key, wert in daten.werte.items():
        angabe = manifest.wert(key)
        if wert is None:
            continue
        if angabe and angabe.je and isinstance(wert, Mapping):
            # Ein Teil ohne Wert zählt mit: Es gibt ihn, er ist nur noch nicht gemessen
            teile = {str(t): x for t, x in wert.items()}
            if all(x is None or _passt(angabe, x) for x in teile.values()):
                werte[key] = teile
                continue
        elif angabe and not angabe.je and _passt(angabe, wert):
            werte[key] = wert
            continue
        falsch.append(str(key))
    for key, eigene in daten.attribute.items():
        angabe = manifest.wert(key)
        for name, wert in eigene.items():
            if angabe and name in angabe.attribute and _einfach(wert):
                attribute.setdefault(key, {})[name] = wert
            else:
                falsch.append(f"{key}.{name}")
    return Daten(werte, attribute), falsch


def _leer(wert: Any) -> bool:
    if isinstance(wert, Mapping):
        return all(x is None for x in wert.values())
    return wert is None


def _zahl(wert: Any) -> bool:
    return (
        isinstance(wert, int | float) and not isinstance(wert, bool) and isfinite(wert)
    )


def _passt(angabe: Wert, wert: Any) -> bool:
    if angabe.binaer:
        return isinstance(wert, bool)
    if angabe.klasse == "timestamp":
        return isinstance(wert, datetime) and wert.tzinfo is not None
    if angabe.ist_zahl:
        return _zahl(wert)
    return _zahl(wert) or isinstance(wert, str) and len(wert) <= 255


def _einfach(wert: Any) -> bool:
    if isinstance(wert, list | tuple):
        return all(map(_einfach, wert))
    return wert is None or isinstance(wert, str | bool | datetime) or _zahl(wert)
