"""Prüfstand: ein Modul allein laufen lassen, ohne Main und ohne Home Assistant.

Nur für Tests, im Betrieb lädt ihn niemand. Beispiel:

    stand = Pruefstand(Ram)
    await stand.starten()
    daten = await stand.abfragen()
    assert daten.werte["belegt_prozent"] == 25
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Awaitable, Callable, Iterable, Mapping
from datetime import UTC, datetime
from inspect import isawaitable
from pathlib import Path
from typing import Any

from .modul import MESSFEHLER, Daten, Modul, NichtErreichbar, Umgebung


class Pruefstand(Umgebung):
    """Spielt den Main und merkt sich, was das Modul von ihm wollte."""

    def __init__(
        self,
        klasse: type[Modul],
        ziel: str | None = None,
        einstellungen: Mapping[str, Any] | None = None,
        *,
        angehakt: Iterable[str] = (),
        gespeichert: Mapping[str, Any] | None = None,
        intervall: float = 30,
    ) -> None:
        self.angehakt = frozenset(angehakt)
        self.gespeichert = dict(gespeichert or {})
        self.intervall = intervall
        self.sprache = "de"
        self.stoerungen: list[tuple[str, str | None]] = []  # Beginn und Ende je einmal
        self.ereignisse: list[tuple[str, dict[str, Any]]] = []
        self.takte: list[tuple[float, Callable[[], Any]]] = []
        self.dienste: dict[str, Callable[..., Awaitable[Any]]] = {}
        self.fremde_dienste: dict[tuple[str, str], Callable[..., Awaitable[Any]]] = {}
        self.anmeldungen: list[tuple[Any, ...]] = []  # Seiten und Skripte
        self.aufgehoben = False  # unbrauchbar() wurde gerufen
        self._gestoert: set[str] = set()
        self._offen: Callable[[], dict[str, Any]] | None = None
        ordner = Path(sys.modules[klasse.__module__].__file__ or "").parent
        manifest = self._json(ordner / "modul.json")
        self._texte = self._json(ordner / "texte.json").get(self.sprache, {})
        self.modul = manifest.get("id", ordner.name)
        vorgaben = {e["key"]: e["vorgabe"] for e in manifest.get("einstellungen", ())}
        self.block = klasse(self, ziel, vorgaben | dict(einstellungen or {}))

    @staticmethod
    def _json(datei: Path) -> dict[str, Any]:
        return json.loads(datei.read_text("utf-8")) if datei.exists() else {}

    # --- wie der Main

    async def starten(self) -> None:
        await self.block.starten()

    async def stoppen(self) -> None:
        await self.block.stoppen()
        self.takte.clear()

    async def abfragen(self) -> Daten:
        """Eine Runde: messen und bereitstellen. Ein Lesefehler heißt: nichts gemessen."""
        try:
            gemessen = await self.block.daten_abfragen()
        except MESSFEHLER:
            gemessen = None
        return self.block.daten_bereitstellen(gemessen)

    async def takt(self) -> None:
        """Alles einmal ausführen, was das Modul regelmäßig oder später tun wollte."""
        for _, tun in list(self.takte):
            if isawaitable(ergebnis := tun()):
                await ergebnis

    def speicherstand(self) -> dict[str, Any]:
        """Was nach einem Neustart da wäre, auch wenn das Sichern noch aussteht."""
        if self._offen:
            self.gespeichert, self._offen = {**self.gespeichert, **self._offen()}, None
        return self.gespeichert

    # --- Umgebung

    async def im_faden[T](self, lies: Callable[..., T], *args: Any) -> T:
        return await asyncio.to_thread(lies, *args)

    def regelmaessig(self, sekunden: float, tun: Callable[[], Any]) -> None:
        self.takte.append((sekunden, tun))

    spaeter = regelmaessig

    def sichern(self, inhalt: Callable[[], dict[str, Any]], nach: float = 300) -> None:
        self._offen = inhalt

    async def sofort_sichern(self, inhalt: dict[str, Any]) -> None:
        self.gespeichert, self._offen = {**self.gespeichert, **inhalt}, None

    def unbrauchbar(self) -> None:
        self.aufgehoben = True

    def stoerung(self, was: str, grund: Exception | str | None) -> None:
        if grund and was not in self._gestoert:
            self._gestoert.add(was)
            self.stoerungen.append(
                (was, str(getattr(grund, "strerror", None) or grund))
            )
        elif not grund and was in self._gestoert:
            self._gestoert.discard(was)
            self.stoerungen.append((was, None))

    def ereignis_melden(self, name: str, **daten: Any) -> None:
        self.ereignisse.append((name, daten))

    def dienst_anbieten(self, name: str, tun: Callable[..., Awaitable[Any]]) -> None:
        self.dienste[name] = tun

    async def dienst_rufen(
        self, modul: str, name: str, *, ziel: str | None = None, **angaben: Any
    ) -> Any:
        if (modul, name) not in self.fremde_dienste:
            raise NichtErreichbar(f"{modul}.{name}")
        return await self.fremde_dienste[modul, name](**angaben)

    def text(self, schluessel: str, **werte: Any) -> str:
        """Aus texte.json. KeyError, wenn er dort fehlt."""
        return self._texte["texte"][schluessel].format(**werte)

    def ortszeit(self, zeitstempel: float) -> datetime:
        return datetime.fromtimestamp(zeitstempel, UTC).astimezone()

    async def dateien_ausliefern(self) -> str:
        return "/dateien"

    def skript_laden(self, adresse: str) -> None:
        self.anmeldungen.append(("skript", adresse))

    def seite_anmelden(
        self, pfad: str, element: str, adresse: str, **mehr: Any
    ) -> None:
        self.anmeldungen.append(("seite", pfad, element, adresse, mehr))
