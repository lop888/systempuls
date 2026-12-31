"""Startet, stoppt und überwacht die angedockten Module.

Es gibt eine Verwaltung je Eintrag, vom Laden bis zum Entladen. Ändert sich der Eintrag,
wird nur angefasst, was sich geändert hat. Alle anderen Module laufen weiter.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import HassJob, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from ..const import (
    CONF_DEAKTIVIERT,
    CONF_FREIGABEN,
    CONF_INTERVALL,
    CONF_WERTE,
    DOMAIN,
    INTERVALL_STANDARD,
)
from ..gemeinsam import Modul, NichtErreichbar, Pruefpunkt
from .abfrage import Abfrage, misst, programmgrund
from .entitaeten import Entitaeten
from .gedaechtnis import Gedaechtnis
from .kommunikation import Post, Zeitlimit
from .oberflaeche import Oberflaeche
from .platz import LEER, Platz, Wunsch, Zeile
from .ressourcen import Takte
from .schnittstellen import ERWARTBAR, Zugang
from .ueberwachung import ERLAUBT, LAEUFT, Grund, Zustand
from .verzeichnis import Art, ModulFehler, Verzeichnis, platzhalter

_LOGGER = logging.getLogger(__name__.rpartition(".main")[0])

# Alles in Sekunden
START_HOECHSTENS = 60  # mehr bekommt kein Modul, auch wenn es sich mehr wünscht
START_WARTEN = 10  # so lange hält ein langsames Modul den Start von Home Assistant auf
STOPPEN = 10
SELBSTTEST = 30

VERZEICHNIS: HassKey[Verzeichnis] = HassKey(f"{DOMAIN}_verzeichnis")
RESTE: HassKey[dict[str, set[asyncio.Task[Any]]]] = HassKey(f"{DOMAIN}_reste")
_SPERRE: HassKey[asyncio.Lock] = HassKey(f"{DOMAIN}_verzeichnis_sperre")

GEAENDERT = f"{DOMAIN}_geaendert"

type SystempulsEntry = ConfigEntry[Verwaltung]


async def verzeichnis(hass: HomeAssistant) -> Verzeichnis:
    """Das Verzeichnis aller Module. Auch der Dialog der Einrichtung braucht es schon."""
    async with hass.data.setdefault(_SPERRE, asyncio.Lock()):
        if VERZEICHNIS not in hass.data:
            hass.data[VERZEICHNIS] = await Verzeichnis.anlegen(hass)
    return hass.data[VERZEICHNIS]


class Verwaltung:
    """Der Main zur Laufzeit."""

    def __init__(
        self, hass: HomeAssistant, entry: SystempulsEntry, verzeichnis: Verzeichnis
    ) -> None:
        self.hass, self.entry, self.verzeichnis = hass, entry, verzeichnis
        self.titel = entry.title
        self.plaetze: dict[str, Platz] = {}
        self.gedaechtnis = Gedaechtnis(hass, entry.entry_id)
        self.takte = Takte(hass)
        self.post = Post(self)
        self.oberflaeche = Oberflaeche(hass)
        self.abfrage = Abfrage(self)
        self.entitaeten = Entitaeten(self)
        self._abgleich = asyncio.Lock()
        self._begonnen = False
        self._schluss = False

    @property
    def intervall(self) -> int:
        return self.entry.options.get(CONF_INTERVALL, INTERVALL_STANDARD)

    @property
    def freigaben(self) -> Mapping[str, str]:
        return self.entry.options.get(CONF_FREIGABEN, {})

    # --- Was im Eintrag steht ------------------------------------------------

    def _soll(self) -> dict[str, Platz]:
        """Alles, was es nach dem Eintrag geben soll. Neu angelegt, noch nichts gestartet."""
        aus = self.entry.options.get(CONF_DEAKTIVIERT, ())
        arten = self.verzeichnis.arten
        soll = {}
        for sub in self.entry.subentries.values():
            art = arten.get(sub.subentry_type) or platzhalter(sub.subentry_type)
            wunsch = self._wunsch(art, sub.title, sub.data, sub.subentry_id not in aus)
            soll[sub.subentry_id] = Platz(sub.subentry_id, art, wunsch, sub.subentry_id)
        for art in arten.values():
            if art.manifest and art.manifest.einbindung == "einstellung":
                titel = art.name(self.hass.config.language)
                wunsch = self._wunsch(art, titel, self.entry.options, art.id not in aus)
                soll[art.id] = Platz(art.id, art, wunsch)
        for key, platz in soll.items():
            # Was sich nicht abbrechen ließ, zählt auch nach dem Neuladen noch
            platz.reste = self.hass.data.setdefault(RESTE, {}).setdefault(key, set())
        return soll

    @staticmethod
    def _wunsch(art: Art, titel: str, roh: Mapping[str, Any], an: bool) -> Wunsch:
        manifest = art.manifest
        werte = roh.get(CONF_WERTE, ())
        angehakt = tuple(werte) if isinstance(werte, list | tuple) else ()
        if not manifest:
            return Wunsch(titel, None, angehakt, an=an)
        fehlt, ziel, einstellungen = None, None, {}
        if manifest.ziel and not isinstance(ziel := roh.get(manifest.ziel.feld), str):
            fehlt = Grund("einstellung", (manifest.ziel.feld,))
        for angabe in manifest.einstellungen:
            wert = roh.get(angabe.key, angabe.vorgabe)
            try:
                einstellungen[angabe.key] = angabe.pruefen(wert)
            except ValueError as fehler:
                fehlt = Grund("einstellung", (str(fehler),))
                continue
            if wert == angabe.aus:
                fehlt = Grund("aus")
        return Wunsch(titel, ziel, angehakt, einstellungen, an, fehlt)

    # --- Anfang und Ende -----------------------------------------------------

    async def beginnen(self) -> None:
        """Alle Module starten. Ein langsames holt den Rest seines Starts später nach."""
        await self.gedaechtnis.laden()
        await self._ziele_umziehen()
        self.entitaeten.hauptgeraet()
        async with self._abgleich:
            # Was bis hier geändert wurde, steht schon im Eintrag. Ändert jemand danach
            # etwas, während das hier noch läuft, wird anschließend abgeglichen
            self.entry.async_on_unload(self.entry.add_update_listener(self._geaendert))
            self.plaetze = self._soll()
            self._vergessenes_loeschen()
            ende = time.monotonic() + START_WARTEN
            for stufe in sorted({p.stufe for p in self.plaetze.values()}):
                for platz in self.plaetze.values():
                    if platz.stufe == stufe:
                        await self._einpendeln(platz)
                await self._abwarten(ende - time.monotonic())
            await self.entitaeten.aufraeumen_beim_start(ende - time.monotonic())
        self.entry.async_on_unload(
            self.abfrage.async_add_listener(self.entitaeten.nachsehen)
        )
        self._begonnen = True
        self._nach_aenderung()

    async def _geaendert(self, hass: HomeAssistant, entry: SystempulsEntry) -> None:
        if entry.title != self.titel:  # Er steckt in den Namen aller Geräte
            await hass.config_entries.async_reload(entry.entry_id)
        else:
            await self.abgleichen()

    async def _ziele_umziehen(self) -> None:
        """Baut ein Modul seine Kennungen anders auf als früher, ziehen alle mit um."""
        config = self.hass.config_entries
        for art in self.verzeichnis.arten.values():
            feld = art.manifest and art.manifest.ziel and art.manifest.ziel.feld
            unter = [
                s for s in self.entry.subentries.values() if s.subentry_type == art.id
            ]
            if not feld or not unter:
                continue
            try:
                klasse = await self.verzeichnis.klasse(art, self.freigaben)
                if klasse.ziele_umziehen.__func__ is Modul.ziele_umziehen.__func__:
                    continue
                alte = {s.data.get(feld) for s in unter}
                alte |= self.gedaechtnis.ziele(art.manifest)
                alte = {z for z in alte if isinstance(z, str)}
                neu = await self.verzeichnis.fragen(
                    art, self.freigaben, "ziele_umziehen", alte
                )
                neu = {k: z for k, z in neu.items() if isinstance(z, str)}
            except (ModulFehler, *ERWARTBAR):
                continue  # Dann beim nächsten Start
            except Exception:
                _LOGGER.exception("Programmfehler im Modul %s", art.id)
                continue
            vergeben = {s.unique_id for s in self.entry.subentries.values()}
            for sub in unter:
                ziel = neu.get(sub.data.get(feld))
                kennung = ziel and art.manifest.kennung(ziel)
                if kennung and kennung not in vergeben:
                    daten = {**sub.data, feld: ziel}
                    config.async_update_subentry(
                        self.entry, sub, data=daten, unique_id=kennung
                    )
                    vergeben.add(kennung)  # zwei alte können heute dasselbe sein
            await self.gedaechtnis.umziehen(art.manifest, neu)

    async def abgleichen(self) -> None:
        """Der Eintrag wurde geändert. Nur anfassen, was davon betroffen ist."""
        async with self._abgleich:
            if self._schluss:
                return
            soll = self._soll()
            weg = [p for key, p in self.plaetze.items() if key not in soll]
            for platz in weg:
                del self.plaetze[platz.key]
            await asyncio.gather(*(self._abdocken(p) for p in weg))
            anders = []
            for key, neu in soll.items():
                if (platz := self.plaetze.get(key)) is None:
                    self.plaetze[key] = platz = neu
                    anders.append(self._einpendeln(platz))
                    self.entitaeten.abgleichen(platz)
                    continue
                if not platz.block and platz.art is not neu.art:
                    platz.art = neu.art
                    await self.entitaeten.ersetzen(platz)
                if platz.wunsch != neu.wunsch:
                    anders.append(self._anpassen(platz, neu.wunsch))
                else:
                    anders.append(self._einpendeln(platz))
            await asyncio.gather(*anders)
            for platz in self.plaetze.values():
                if platz.zugang:
                    platz.zugang.intervall = self.intervall
            self._vergessenes_loeschen()
        self._nach_aenderung()
        # Erst hier, ohne die Sperre: Ein Modul, das lange startet, muss sich auch dabei
        # noch abschalten lassen
        await self._abwarten(START_WARTEN)

    async def _abwarten(self, sekunden: float) -> None:
        """Laufende Starts zu Ende bringen lassen, aber nicht beliebig lange."""
        starts = {p.start for p in self.plaetze.values() if p.start}
        if starts := {s for s in starts if not s.done()}:
            await asyncio.wait(starts, timeout=max(0, sekunden))

    async def _anpassen(self, platz: Platz, neu: Wunsch) -> None:
        """Neue Einstellungen übernehmen, wenn es geht ohne Neustart des Moduls."""
        alt, platz.wunsch = platz.wunsch, neu
        block, zugang = platz.block, platz.zugang
        if block and zugang and alt.angehakt != neu.angehakt:
            zugang.angehakt, platz.luecken = frozenset(neu.angehakt), {}
        if alt.ziel != neu.ziel or alt.einstellungen != neu.einstellungen:
            uebernommen = False
            if platz.laeuft and alt.ziel == neu.ziel and neu.an and not neu.fehlt:
                try:
                    uebernommen = await self.rufen(
                        platz, STOPPEN, block.konfigurieren, dict(neu.einstellungen)
                    )
                except Exception as fehler:  # noqa: BLE001 - dann eben mit Neustart
                    _LOGGER.debug("%s: %s", neu.titel, fehler)
            if uebernommen is True:
                block.einstellungen = dict(neu.einstellungen)
            else:
                await self._stoppen(platz)
                platz.neustarts.von_hand()
                if alt.ziel != neu.ziel:
                    self._bleibt_aus(platz)
        self.entitaeten.abgleichen(platz)
        await self._einpendeln(platz)

    async def _abdocken(self, platz: Platz) -> None:
        """Ein Modul wurde entfernt. Es bleibt nichts von ihm übrig."""
        await self._stoppen(platz, entfernen=True)
        self._bleibt_aus(platz)
        self._reparatur(platz, None)
        self.entitaeten.vergessen(platz)
        if platz.art.manifest:
            await self.gedaechtnis.vergessen(platz.art.manifest, platz.wunsch.ziel)

    def _vergessenes_loeschen(self) -> None:
        """Gespeichertes und Schalter von Modulen, die es nicht mehr gibt."""
        for art in self.verzeichnis.arten.values():
            if art.manifest and not art.problem:
                ziele = {
                    p.wunsch.ziel for p in self.plaetze.values() if p.art.id == art.id
                }
                self.gedaechtnis.behalten(art.manifest, ziele)
        aus = self.entry.options.get(CONF_DEAKTIVIERT, ())
        if set(aus) - self.plaetze.keys():
            self._option(CONF_DEAKTIVIERT, [k for k in aus if k in self.plaetze])

    def _nach_aenderung(self) -> None:
        # Vorher steht noch nicht fest, wer läuft. Beim Neuladen verschwände sonst kurz
        # die Seite eines Moduls, das nur noch nicht an der Reihe war
        if not self._begonnen:
            return
        self.abfrage.takt()
        self.oberflaeche.aufraeumen(self.plaetze)
        self.melden()

    async def beenden(self) -> None:
        """Home Assistant hört auf, oder der Eintrag wird entladen."""
        self._schluss = True
        for platz in self.plaetze.values():
            if platz.start:
                platz.start.cancel()  # Der Abgleich wartet vielleicht gerade darauf
        async with self._abgleich:
            await asyncio.gather(*(self._stoppen(p) for p in self.plaetze.values()))
            await self.gedaechtnis.abschliessen()
        self.abfrage.schluss()
        for platz in self.plaetze.values():
            self._reparatur(platz, None)

    # --- Lebenslauf eines Moduls ---------------------------------------------

    def im_hintergrund(self, tun: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        async def lauf() -> None:
            try:
                await tun
            except Exception:
                _LOGGER.exception("Fehler im Main von Systempuls")

        return self.hass.async_create_background_task(lauf(), DOMAIN, eager_start=True)

    @callback
    def setzen(
        self, platz: Platz, zustand: Zustand, grund: Grund | None = None
    ) -> None:
        """Die einzige Stelle, an der sich der Zustand eines Moduls ändert."""
        if (platz.zustand, platz.grund) == (zustand, grund):
            return
        if zustand not in ERLAUBT[platz.zustand]:
            _LOGGER.error(
                "%s: Von %s nach %s darf es nicht gehen",
                platz.wunsch.titel,
                platz.zustand,
                zustand,
            )
        if platz.zustand is not zustand:
            platz.seit = dt_util.utcnow()
        platz.zustand, platz.grund = zustand, grund
        platz.protokoll.append(Zeile(dt_util.utcnow(), zustand, grund))
        self._reparatur(platz, grund)
        self.melden()
        if not platz.laeuft and zustand not in (Zustand.STARTET, Zustand.ENDET):
            self._nachziehen(platz)  # nur unterwegs zu einem Neustart merkt es niemand

    def _hindernis(self, platz: Platz) -> tuple[Zustand, Grund | None] | None:
        """Warum ein Modul jetzt nicht laufen soll oder kann. None: Es darf."""
        art, wunsch = platz.art, platz.wunsch
        if not wunsch.an:
            return Zustand.DEAKTIVIERT, None
        if art.problem:
            weg = art.problem.code == "fehlt"
            return Zustand.WARTET if weg else Zustand.INKOMPATIBEL, art.problem
        if wunsch.fehlt:
            gewollt = wunsch.fehlt.code == "aus"
            return Zustand.NICHT_EINGERICHTET, None if gewollt else wunsch.fehlt
        if art.erweiterung and self.freigaben.get(art.id) != art.pruefsumme:
            return Zustand.WARTET, Grund("freigabe", (art.herkunft, art.pruefsumme))
        for name, braucht in platz.manifest.abhaengigkeiten.items():
            andere = [p for p in self.plaetze.values() if p.art.id == name]
            if braucht.pflicht and not any(map(self._laeuft, andere)):
                code = "abhaengigkeit_wartet" if andere else "abhaengigkeit_fehlt"
                return Zustand.WARTET, Grund(code, (name,))
        return None

    @staticmethod
    def _laeuft(platz: Platz) -> bool:
        return platz.laeuft and platz.zustand in LAEUFT

    async def _einpendeln(self, platz: Platz) -> None:
        """Ein Modul dorthin bringen, wo es sein soll. Stimmt es schon, geschieht nichts.

        Der Start wird nur angestoßen. Wer darauf warten will, ruft danach _abwarten().
        """
        if self._hindernis(platz):
            await self._stoppen(platz)
        # Das kann gedauert haben. Vielleicht steht inzwischen nichts mehr im Weg
        if hindernis := self._hindernis(platz):
            self.setzen(platz, *hindernis)
            if platz.zustand is Zustand.DEAKTIVIERT:
                platz.fach.ereignisse.clear()
                platz.fach.lieferungen.clear()
                platz.neustarts.von_hand()
        elif platz.neustarts.aufgegeben:
            self.setzen(platz, Zustand.GESTOERT, platz.neustarts.aufgegeben)
        elif not platz.block and not platz.wecker:
            self._anstossen(platz)

    def _nachziehen(self, wegen: Platz) -> None:
        """Ein Modul läuft jetzt oder nicht mehr. Wer es braucht, zieht nach."""
        if self._schluss:
            return
        for platz in self.plaetze.values():
            wege = platz.art.manifest.abhaengigkeiten if platz.art.manifest else {}
            if wegen.art.id in wege and wege[wegen.art.id].pflicht:
                self.im_hintergrund(self._einpendeln(platz))
        self._bleibt_aus(wegen)

    def _bleibt_aus(self, platz: Platz) -> None:
        """Den Abnehmern sagen, wovon nichts mehr kommt. Neu rechnen sie
        erst bei der nächsten Abfrage: Eine außer der Reihe zählte als weitere Messung."""
        if abnehmer := self.post.abmelden(platz):
            self.im_hintergrund(self.post.zustellen(abnehmer))

    def _anstossen(self, platz: Platz) -> asyncio.Task[None]:
        """Den Start in einer eigenen Aufgabe laufen lassen. So lässt er sich abbrechen."""
        if platz.start is None or platz.start.done():
            platz.start = self.im_hintergrund(self._starten(platz))
        return platz.start

    async def _starten(self, platz: Platz) -> None:
        async with platz.sperre:
            platz.wecker_aus()
            if self.plaetze.get(platz.key) is not platz:
                return  # inzwischen abgedockt
            if self._schluss or platz.block or self._hindernis(platz):
                return
            if platz.reste:
                self.setzen(platz, Zustand.GESTOERT, Grund("blockiert"))
                self.im_hintergrund(self._nach_den_resten(platz))
                return
            self.setzen(platz, Zustand.STARTET)
            try:
                await self._block_starten(platz)
                platz.laeuft = True
            except asyncio.CancelledError:
                await self._freigeben(platz)
                self.setzen(platz, Zustand.ENDET)
                raise
            except ModulFehler as fehler:
                await self._freigeben(platz)
                if fehler.grund.code in ("neustart_noetig", "geaendert", "freigabe"):
                    self.setzen(platz, Zustand.WARTET, fehler.grund)
                else:
                    self._gescheitert(platz, fehler.grund, programmfehler=True)
                return
            except ERWARTBAR as fehler:
                await self._freigeben(platz)
                text = str(getattr(fehler, "strerror", None) or fehler)
                self._gescheitert(platz, Grund("start", (text[:200],)))
                return
            except (Exception, SystemExit) as fehler:
                _LOGGER.exception("Programmfehler im Modul %s", platz.art.id)
                await self._freigeben(platz)
                self._gescheitert(platz, programmgrund(fehler), programmfehler=True)
                return
        self.post.nachholen(platz)
        await self.post.zustellen([platz])
        await self.abfrage.einzeln(platz)
        self._nachziehen(platz)
        self._nach_aenderung()

    async def _nach_den_resten(self, platz: Platz) -> None:
        await asyncio.wait(set(platz.reste))
        await self._einpendeln(platz)

    async def _block_starten(self, platz: Platz) -> None:
        klasse = await self.verzeichnis.klasse(platz.art, self.freigaben)
        platz.zugang = Zugang(self, platz)
        platz.block = klasse(
            platz.zugang, platz.wunsch.ziel, dict(platz.wunsch.einstellungen)
        )
        frist = min(klasse.ZEITLIMIT_START, START_HOECHSTENS)
        await self.rufen(platz, frist, platz.block.starten)

    @callback
    def _gescheitert(
        self, platz: Platz, grund: Grund, programmfehler: bool = False
    ) -> None:
        """Später noch einmal versuchen, bei einem Programmfehler nur ein paar Mal."""
        pause = platz.neustarts.gescheitert(programmfehler)
        if pause is None:
            _LOGGER.error("%s wurde aufgegeben: %s", platz.wunsch.titel, grund.werte)
            platz.neustarts.aufgegeben = Grund("aufgegeben", grund.werte)
            self.setzen(platz, Zustand.GESTOERT, platz.neustarts.aufgegeben)
            self._nach_aenderung()
            return
        _LOGGER.warning(
            "%s läuft nicht, nächster Versuch in %s s: %s",
            platz.wunsch.titel,
            pause,
            " ".join(grund.werte) or grund.code,
        )
        platz.naechster = dt_util.utcnow() + timedelta(seconds=pause)

        @callback
        def noch_einmal(_: Any) -> None:
            platz.wecker = platz.naechster = None
            platz.neustarts.anzahl += 1
            self._anstossen(platz)

        platz.wecker = async_call_later(
            self.hass, pause, HassJob(noch_einmal, cancel_on_shutdown=True)
        )
        self.setzen(platz, Zustand.GESTOERT, grund)

    @callback
    def nach_fehlern_neu(self, platz: Platz, grund: Grund) -> None:
        """Mehrere Abfragen hintereinander sind an einem Programmfehler gescheitert."""
        block = platz.block

        async def neu() -> None:
            async with platz.sperre:
                if platz.block is not block or block is None:
                    return
                await self._beenden(platz)
                self._gescheitert(platz, grund, programmfehler=True)
            self._nach_aenderung()

        self.im_hintergrund(neu())

    async def _stoppen(self, platz: Platz, entfernen: bool = False) -> None:
        """Ein Modul stoppen, auch mitten im Start. Läuft es nicht, geschieht nichts."""
        if platz.start and not platz.start.done():
            platz.start.cancel()
            await asyncio.wait({platz.start})
        async with platz.sperre:
            platz.wecker_aus()
            await self._beenden(platz, entfernen)

    async def _beenden(self, platz: Platz, entfernen: bool = False) -> None:
        """Angefangenes zu Ende bringen lassen, stoppen, dann alles freigeben."""
        block, zugang = platz.block, platz.zugang
        if not block or not zugang:
            return
        platz.laeuft = False
        self.setzen(platz, Zustand.ENDET)
        stumm = platz.auftrag if platz.stumm else None
        await zugang.auslaufen(stumm, eilig=self._schluss)
        for tun in (block.stoppen, block.entfernen) if entfernen else (block.stoppen,):
            try:
                await self.rufen(platz, STOPPEN, tun)
            except Exception as fehler:  # noqa: BLE001 - beendet wird es trotzdem
                _LOGGER.warning(
                    "%s ließ sich nicht sauber beenden: %s", platz.wunsch.titel, fehler
                )
        await self._freigeben(platz)

    async def _freigeben(self, platz: Platz) -> None:
        """Danach hält nichts mehr an diesem Objekt fest."""
        platz.laeuft = False
        if zugang := platz.zugang:
            await zugang.schliessen()
            self.gedaechtnis.abmelden(platz.manifest, zugang.ziel)
        platz.block = platz.zugang = platz.auftrag = platz.dran = None
        platz.stumm, platz.fehler, platz.nebenbei, platz.luecken = False, 0, None, {}
        platz.stoerungen.clear()
        self.abfrage.vergessen(platz)
        # Sonst stünde vor jedem Neustart überall „nicht verfügbar“
        if not self._schluss:
            platz.daten = LEER
            self.abfrage.async_update_listeners()

    # --- Aufrufe in ein Modul ------------------------------------------------

    async def rufen(
        self,
        platz: Platz,
        frist: float,
        tun: Callable[..., Awaitable[Any]],
        /,
        *args: Any,
        **angaben: Any,
    ) -> Any:
        """Etwas in einem Modul ausführen, höchstens so lange. Zeitlimit, wenn es hängt."""

        async def lauf() -> Any:
            return await tun(*args, **angaben)

        if not platz.zugang:
            raise NichtErreichbar(platz.wunsch.titel)
        aufgabe = platz.zugang.aufgabe(lauf())
        try:
            await asyncio.wait({aufgabe}, timeout=frist)
        finally:
            if not aufgabe.done():
                aufgabe.cancel()
                self.uebrig(platz, aufgabe)
        if not aufgabe.done():
            raise Zeitlimit(f"{tun.__name__} braucht länger als {frist:.0f} s")
        if aufgabe.cancelled():
            raise NichtErreichbar(f"{platz.wunsch.titel} wurde gestoppt")
        return aufgabe.result()

    def uebrig(self, platz: Platz, aufgabe: asyncio.Task[Any]) -> None:
        """Abgebrochen, aber vielleicht nicht zu Ende. Bis dahin startet kein zweites."""
        platz.reste.add(aufgabe)
        aufgabe.add_done_callback(platz.reste.discard)

    @callback
    def nebenbei(self, platz: Platz, fehler: Exception) -> None:
        """Ein Fehler außerhalb der Abfrage. Die nächste nimmt ihn in den Zustand auf."""
        if not platz.block:
            return
        if not platz.nebenbei and not platz.fehler:
            _LOGGER.error("Programmfehler im Modul %s", platz.art.id, exc_info=fehler)
        platz.nebenbei = programmgrund(fehler)
        if platz.zustand in LAEUFT and not misst(type(platz.block)):
            self.setzen(platz, Zustand.EINGESCHRAENKT, platz.nebenbei)

    @callback
    def ereignis(self, platz: Platz, name: str, daten: dict[str, Any]) -> None:
        platz.protokoll.append(Zeile(dt_util.utcnow(), ereignis=name))
        self.im_hintergrund(self.post.zustellen(self.post.ereignis(platz, name, daten)))
        self.melden()

    # --- Was der Nutzer tun kann ---------------------------------------------

    @callback
    def _option(self, key: str, wert: Any) -> None:
        optionen = {k: v for k, v in self.entry.options.items() if k != key}
        if wert:  # Leer steht es nicht da, so wie vor dem ersten Mal
            optionen[key] = wert
        self.hass.config_entries.async_update_entry(self.entry, options=optionen)

    async def schalten(self, platz: Platz, an: bool) -> None:
        """Ein Modul aktivieren oder deaktivieren. Seine Entitäten und Daten bleiben."""
        aus = [
            k for k in self.entry.options.get(CONF_DEAKTIVIERT, ()) if k != platz.key
        ]
        self._option(CONF_DEAKTIVIERT, aus if an else [*aus, platz.key])
        await self.abgleichen()

    async def neustarten(self, platz: Platz) -> None:
        """Nur dieses Modul, die anderen merken davon nichts."""
        # Bricht der ab, der darauf wartet, geht der Neustart trotzdem zu Ende
        await asyncio.shield(self.im_hintergrund(self._neustarten(platz)))

    async def _neustarten(self, platz: Platz) -> None:
        await self._stoppen(platz)
        platz.neustarts.von_hand()
        platz.neustarts.anzahl += 1
        await self._einpendeln(platz)
        await self._abwarten(START_WARTEN)
        self._nach_aenderung()

    async def freigeben(self, name: str, pruefsumme: str) -> None:
        """Eine Erweiterung in genau dieser Fassung zulassen. Läuft schon eine, tauschen."""
        neu = self.verzeichnis.arten.get(name)
        if neu is None or neu.pruefsumme != pruefsumme:
            raise ModulFehler("geaendert")  # nicht mehr das, was der Nutzer gesehen hat
        async with self._abgleich:
            plaetze = [p for p in self.plaetze.values() if p.art.id == name]
            for platz in plaetze:
                await self._stoppen(platz)
            try:
                await self.verzeichnis.ersetzen(neu)
            finally:  # Geht die neue nicht, läuft die alte weiter
                if neu.klasse:
                    self._option(
                        CONF_FREIGABEN, {**self.freigaben, name: neu.pruefsumme}
                    )
                    for platz in plaetze:
                        platz.art = neu
                        platz.neustarts.von_hand()
                        await self.entitaeten.ersetzen(platz)
                await asyncio.gather(*map(self._einpendeln, plaetze))
        await self.abgleichen()

    async def nachsehen(self) -> None:
        """Ist eine Erweiterung dazugekommen, neu oder weg?"""
        await self.verzeichnis.nachsehen()
        await self.abgleichen()

    async def pruefen(self, platz: Platz) -> list[Pruefpunkt]:
        """Selbsttest: zuerst, was der Main weiß, dann, was das Modul selbst prüft."""
        punkte = [
            Pruefpunkt("laeuft", self._laeuft(platz)),
            Pruefpunkt("antwortet", platz.laeuft and not platz.stumm),
        ]
        if platz.block and platz.laeuft:
            eigene = await self.rufen(platz, SELBSTTEST, platz.block.selbsttest)
            if not all(isinstance(p, Pruefpunkt) for p in eigene):
                raise TypeError("selbsttest() muss Pruefpunkte liefern")
            punkte += eigene
        return punkte

    async def diagnose(self, platz: Platz) -> dict[str, Any]:
        """Was das Modul selbst für die Fehlersuche weiß. Darf lesen, also ein eigener Faden."""
        if not platz.block or not platz.zugang or not platz.laeuft:
            return {}
        block, zugang = platz.block, platz.zugang

        async def lesen() -> Any:
            return await zugang.im_faden(block.diagnose)

        return dict(await self.rufen(platz, SELBSTTEST, lesen))

    async def aktion(self, platz: Platz, name: str) -> str | None:
        """Ein Knopf des Moduls."""
        if not platz.laeuft or name not in platz.manifest.aktionen:
            raise NichtErreichbar(name)
        antwort = await self.rufen(platz, SELBSTTEST, platz.block.aktion, name)
        return None if antwort is None else str(antwort)[:500]

    # --- Bescheid sagen ------------------------------------------------------

    @callback
    def melden(self) -> None:
        """Offenen Verwaltungsseiten sagen, dass es etwas Neues gibt."""
        async_dispatcher_send(self.hass, GEAENDERT)

    @callback
    def _reparatur(self, platz: Platz, grund: Grund | None) -> None:
        """Nur was der Nutzer selbst lösen muss, steht unter „Reparaturen“."""
        for code in ("aufgegeben", "freigabe"):
            nummer = f"{code}_{platz.key}"
            if not grund or grund.code != code:
                ir.async_delete_issue(self.hass, DOMAIN, nummer)
                continue
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                nummer,
                data={
                    "platz": platz.key,
                    "code": code,
                    "pruefsumme": platz.art.pruefsumme,
                },
                is_fixable=True,
                severity=ir.IssueSeverity.ERROR
                if code == "aufgegeben"
                else ir.IssueSeverity.WARNING,
                translation_key=f"modul_{code}",
                translation_placeholders={
                    "modul": platz.wunsch.titel,
                    "grund": grund.werte[0] if grund.werte else "",
                },
            )


def untereintrag(entry: ConfigEntry, platz: Platz) -> ConfigSubentry | None:
    return entry.subentries.get(platz.untereintrag or "")
