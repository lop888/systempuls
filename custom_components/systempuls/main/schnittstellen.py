"""Der Main aus Sicht eines laufenden Moduls: die Schnittstellen aus gemeinsam/, ausgeführt."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from datetime import datetime
from inspect import isawaitable
from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant.core import HassJob, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from ..gemeinsam import MESSFEHLER, Haengt, NichtErreichbar, Umgebung
from .ressourcen import im_faden

if TYPE_CHECKING:
    from .platz import Platz
    from .verwaltung import Verwaltung

_LOGGER = logging.getLogger(__name__.rpartition(".main")[0])

# Damit scheitert auch ein fehlerfreies Modul: Datei weg, Gerät aus, Netz gestört
ERWARTBAR = (*MESSFEHLER, Haengt, NichtErreichbar, aiohttp.ClientError)
SCHLUSS = 5  # Sekunden; so lange darf beim Schließen noch etwas zu Ende gehen
TAKTSCHLUSS = 0.5  # dasselbe beim Entladen für das, was regelmäßig läuft


class Zugang(Umgebung):
    """Eins je Start. Ist das Modul gestoppt, ist er zu, und Verspätetes zählt nicht mehr."""

    def __init__(self, main: Verwaltung, platz: Platz) -> None:
        self._main, self._platz, self._hass = main, platz, main.hass
        self.modul = platz.art.id
        # Bleibt, auch wenn der Nutzer inzwischen ein anderes Ziel gewählt hat
        self.ziel = platz.wunsch.ziel
        self.sprache = main.hass.config.language
        self.intervall = main.intervall
        self.angehakt = frozenset(platz.wunsch.angehakt)
        self.gespeichert = main.gedaechtnis.fach(platz.manifest, self.ziel)
        self._offen = True
        self._ende: list[Callable[[], None]] = []
        self._aufgaben: set[asyncio.Task[Any]] = set()
        self._takte: set[asyncio.Task[Any]] = set()  # davon aus regelmaessig()

    def __pruefen(self) -> None:
        self._hass.verify_event_loop_thread(f"Modul {self.modul}")
        if not self._offen:
            raise NichtErreichbar(f"{self.modul} ist gestoppt")

    # --- für den Main

    def aufgabe[T](self, tun: Coroutine[Any, Any, T]) -> asyncio.Task[T]:
        """Etwas für dieses Modul ausführen, das spätestens mit ihm endet."""

        async def lauf() -> T:
            try:
                return await tun
            except SystemExit as fehler:  # beendete sonst ganz Home Assistant
                raise RuntimeError("sys.exit() im Modul") from fehler

        name = f"{DOMAIN} {self.modul}"
        aufgabe = self._hass.async_create_background_task(
            lauf(), name, eager_start=True
        )
        if not aufgabe.done():
            self._aufgaben.add(aufgabe)
            aufgabe.add_done_callback(self._aufgaben.discard)
        return aufgabe

    async def auslaufen(
        self, ausser: asyncio.Task[Any] | None, eilig: bool = False
    ) -> None:
        """Nichts Neues mehr annehmen und Angefangenes zu Ende bringen lassen.

        eilig: Der ganze Eintrag wird entladen. Dann lohnt es nicht, auf etwas lange zu
        warten, das nur regelmäßig läuft und gerade hängt.
        """
        while self._ende:
            self._ende.pop()()
        if eilig and (takte := set(self._takte)):
            await asyncio.wait(takte, timeout=TAKTSCHLUSS)
        if offen := self._aufgaben - (self._takte if eilig else set()) - {ausser}:
            await asyncio.wait(offen, timeout=SCHLUSS)

    async def schliessen(self) -> None:
        self._offen = False
        await_ = set(self._aufgaben)
        for aufgabe in await_:
            aufgabe.cancel()
        while self._ende:
            self._ende.pop()()
        if await_:
            _, haengt = await asyncio.wait(await_, timeout=1)
            for aufgabe in haengt:
                self._main.uebrig(self._platz, aufgabe)

    # --- Arbeiten

    async def im_faden[T](self, lies: Callable[..., T], *args: Any) -> T:
        self.__pruefen()
        was = getattr(lies, "__qualname__", type(lies).__name__)
        ort = (self.modul, self.ziel, was, *(repr(a)[:100] for a in args))
        return await im_faden(self._hass, ort, lies, *args)

    async def _ausfuehren(self, tun: Callable[[], Awaitable[None] | None]) -> None:
        try:
            if isawaitable(ergebnis := tun()):
                await ergebnis
        except ERWARTBAR as fehler:
            _LOGGER.debug("%s: %s", self.modul, fehler)  # meldet die nächste Abfrage
        except Exception as fehler:  # noqa: BLE001
            self._main.nebenbei(self._platz, fehler)

    def regelmaessig(
        self, sekunden: float, tun: Callable[[], Awaitable[None] | None]
    ) -> None:
        self.__pruefen()
        if self._main.entry.pref_disable_polling:
            return  # Der Nutzer will gar keine Abfragen
        laufend: asyncio.Task[None] | None = None

        def schlag() -> None:
            nonlocal laufend
            if laufend is None or laufend.done():
                laufend = self.aufgabe(self._ausfuehren(tun))
                if not laufend.done():
                    self._takte.add(laufend)
                    laufend.add_done_callback(self._takte.discard)

        self._ende.append(self._main.takte.anmelden(sekunden, schlag))

    def spaeter(
        self, sekunden: float, tun: Callable[[], Awaitable[None] | None]
    ) -> None:
        self.__pruefen()

        @callback
        def jetzt(_: datetime) -> None:
            self._ende.remove(aus)
            self.aufgabe(self._ausfuehren(tun))

        aus = async_call_later(
            self._hass, sekunden, HassJob(jetzt, cancel_on_shutdown=True)
        )
        self._ende.append(aus)

    def sitzung(self) -> aiohttp.ClientSession:
        self.__pruefen()
        return async_get_clientsession(self._hass)

    # --- Merken

    def sichern(self, inhalt: Callable[[], dict[str, Any]], nach: float = 300) -> None:
        self.__pruefen()
        manifest = self._platz.manifest
        self._main.gedaechtnis.sichern(manifest, self.ziel, inhalt, nach)

    async def sofort_sichern(self, inhalt: dict[str, Any]) -> None:
        self.__pruefen()
        manifest = self._platz.manifest
        await self._main.gedaechtnis.sofort(manifest, self.ziel, inhalt)

    def unbrauchbar(self) -> None:
        self.__pruefen()
        self._hass.async_create_task(self._main.gedaechtnis.aufheben())

    # --- Melden

    def stoerung(self, was: str, grund: Exception | str | None) -> None:
        # Kommt auch aus lesen(), also aus einem anderen Faden
        if not self._offen:
            return
        gestoert = self._platz.stoerungen
        if grund:
            text = str(getattr(grund, "strerror", None) or grund)
            if was not in gestoert:
                _LOGGER.warning(
                    "%s nicht lesbar, die Werte fehlen so lange: %s", was, text
                )
            gestoert[was] = text
        elif gestoert.pop(was, None) is not None:
            _LOGGER.info("%s wieder lesbar", was)

    def ereignis_melden(self, name: str, **daten: Any) -> None:
        self.__pruefen()
        self._main.ereignis(self._platz, name, daten)

    # --- Andere Module

    def dienst_anbieten(self, name: str, tun: Callable[..., Awaitable[Any]]) -> None:
        self.__pruefen()
        self._ende.append(self._main.post.anbieten(self._platz, self.ziel, name, tun))

    async def dienst_rufen(
        self, modul: str, name: str, *, ziel: str | None = None, **angaben: Any
    ) -> Any:
        self.__pruefen()
        return await self._main.post.dienst(self._platz, modul, name, ziel, angaben)

    # --- Texte, Zeit und Oberfläche

    def text(self, schluessel: str, **werte: Any) -> str:
        texte = self._platz.art.text(self.sprache).get("texte", {})
        return str(texte.get(schluessel, schluessel)).format(**werte)

    def ortszeit(self, zeitstempel: float) -> datetime:
        return dt_util.as_local(dt_util.utc_from_timestamp(zeitstempel))

    async def dateien_ausliefern(self) -> str:
        self.__pruefen()
        return await self._main.oberflaeche.ausliefern(self._platz.art)

    def skript_laden(self, adresse: str) -> None:
        self.__pruefen()
        self._main.oberflaeche.skript(self._platz, adresse)

    def seite_anmelden(
        self,
        pfad: str,
        element: str,
        adresse: str,
        *,
        titel: str | None = None,
        symbol: str | None = None,
        angaben: Mapping[str, Any] | None = None,
    ) -> None:
        self.__pruefen()
        self._main.oberflaeche.seite(
            self._platz, pfad, element, adresse, titel, symbol, angaben or {}
        )
