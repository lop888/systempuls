"""Wer was von wem bekommt. Module reden nie direkt miteinander, alles läuft hier durch.

Drei Wege gibt es: Messwerte gehen nach jeder Abfrage an alle, die sie laut modul.json
brauchen. Ereignisse ebenso, sobald sie eintreten. Und ein Modul kann den Dienst eines
anderen rufen, wenn es unter „abhaengigkeiten“ steht.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Any

from ..gemeinsam import Lieferung, NichtErreichbar
from .schnittstellen import ERWARTBAR
from .verzeichnis import Abhaengigkeit, nummer

if TYPE_CHECKING:
    from .platz import Platz
    from .verwaltung import Verwaltung

_LOGGER = logging.getLogger(__name__.rpartition(".main")[0])

ZEITLIMIT = 10  # Sekunden für einen Dienst und für das Annehmen einer Lieferung

type Dienst = tuple[Platz, Callable[..., Awaitable[Any]]]


class Zeitlimit(TimeoutError):
    """Ein Modul hat zu lange gebraucht."""


class Post:
    """Verteilt Messwerte und Ereignisse und vermittelt Dienste."""

    def __init__(self, main: Verwaltung) -> None:
        self._main = main
        # (Modul, Name) -> Ziel -> wer ihn anbietet
        self._dienste: dict[tuple[str, str], dict[str | None, Dienst]] = {}
        self._liefert: dict[tuple[str, str | None], Platz] = {}  # (Modul, Ziel) -> wer

    @staticmethod
    def _braucht(platz: Platz, von: Platz) -> Abhaengigkeit | None:
        """Was dieses Modul von dem anderen will. Zu alte zählen, als wären sie nicht da."""
        if not platz.art.manifest or not von.art.manifest:
            return None
        braucht = platz.art.manifest.abhaengigkeiten.get(von.art.id)
        if braucht and nummer(von.art.manifest.version) >= nummer(braucht.ab):
            return braucht
        return None

    # --- Messwerte und Ereignisse

    def liefern(self, von: Platz) -> list[Platz]:
        """Neue Messwerte in die Fächer legen. Es zählt immer nur die letzte Lieferung."""
        assert von.zugang
        ziel = von.zugang.ziel
        self._liefert[von.art.id, ziel] = von
        return self._verteilen(von, ziel, von.daten.werte)

    def abmelden(self, von: Platz) -> list[Platz]:
        """Wo dieses Modul nichts mehr liefert, eine leere Lieferung in die Fächer legen.

        So rechnet niemand mit Altem weiter. Hat inzwischen ein anderes das Ziel
        übernommen, geht es dort weiter.
        """

        def noch(ziel: str | None) -> bool:
            return von.laeuft and von.zugang is not None and von.zugang.ziel == ziel

        alle = self._liefert.items()
        weg = [key for key, wer in alle if wer is von and not noch(key[1])]
        empfaenger = []
        for key in weg:
            del self._liefert[key]
            empfaenger += self._verteilen(von, key[1], {})
        return empfaenger

    def nachholen(self, platz: Platz) -> None:
        """Einem Modul, das gerade startet, geben, was die anderen zuletzt gemessen haben."""
        for von in self._main.plaetze.values():
            if von.laeuft and von.zugang:
                self._einlegen(platz, von, von.zugang.ziel, von.daten.werte)

    def _verteilen(
        self, von: Platz, ziel: str | None, gemessen: Mapping[str, Any]
    ) -> list[Platz]:
        alle = self._main.plaetze.values()
        return [p for p in alle if self._einlegen(p, von, ziel, gemessen)]

    def _einlegen(
        self, platz: Platz, von: Platz, ziel: str | None, gemessen: Mapping[str, Any]
    ) -> bool:
        braucht = self._braucht(platz, von)
        if not platz.wunsch.an or not braucht or not braucht.werte:
            return False
        werte = {k: gemessen[k] for k in braucht.werte if k in gemessen}
        lieferung = Lieferung(von.art.id, ziel, werte)
        platz.fach.lieferungen[von.art.id, ziel] = lieferung
        return True

    def ereignis(self, von: Platz, name: str, daten: dict[str, Any]) -> list[Platz]:
        """Ein Ereignis in die Fächer legen. Dort wartet es, bis das Modul wieder läuft."""
        empfaenger = []
        for platz in self._main.plaetze.values():
            braucht = self._braucht(platz, von)
            if not platz.wunsch.an or not braucht or name not in braucht.ereignisse:
                continue
            platz.fach.ereignisse.append((von.art.id, name, daten))
            empfaenger.append(platz)
        return empfaenger

    async def zustellen(self, plaetze: Iterable[Platz]) -> None:
        """Abgeben, was bereitliegt, an alle zugleich."""
        await asyncio.gather(*map(self._leeren, plaetze))

    async def _leeren(self, platz: Platz) -> None:
        """Läuft ein Modul nicht oder nimmt es nichts an, bleibt der Rest liegen."""
        fach = platz.fach
        if fach.wird_geleert:
            return
        fach.wird_geleert = True
        try:
            geht = True
            while geht and platz.laeuft and (block := platz.block):
                if fach.lieferungen:
                    was = fach.lieferungen.pop(next(iter(fach.lieferungen)))
                    geht = await self._abgeben(platz, block.daten_empfangen, was)
                elif fach.ereignisse:
                    was = fach.ereignisse.popleft()
                    geht = await self._abgeben(platz, block.ereignis_empfangen, *was)
                else:
                    break
        finally:
            fach.wird_geleert = False

    async def _abgeben(
        self, platz: Platz, annehmen: Callable[..., Awaitable[None]], *was: Any
    ) -> bool:
        """False: Das Modul hängt, mehr braucht es jetzt nicht."""
        try:
            await self._main.rufen(platz, ZEITLIMIT, annehmen, *was)
        except Zeitlimit as fehler:
            self._main.nebenbei(platz, fehler)
            return False
        except ERWARTBAR as fehler:
            _LOGGER.debug("%s nimmt nichts an: %s", platz.art.id, fehler)
        except Exception as fehler:  # noqa: BLE001
            self._main.nebenbei(platz, fehler)
        return True

    # --- Dienste

    def anbieten(
        self,
        platz: Platz,
        ziel: str | None,
        name: str,
        tun: Callable[..., Awaitable[Any]],
    ) -> Callable[[], None]:
        """Gibt zurück, womit man den Dienst wieder abmeldet."""
        anbieter = self._dienste.setdefault((platz.art.id, name), {})
        eintrag = anbieter[ziel] = (platz, tun)

        def abmelden() -> None:
            if anbieter.get(ziel) is eintrag:
                del anbieter[ziel]

        return abmelden

    async def dienst(
        self,
        wer: Platz,
        modul: str,
        name: str,
        ziel: str | None,
        angaben: Mapping[str, Any],
    ) -> Any:
        if modul not in wer.manifest.abhaengigkeiten:
            raise RuntimeError(f"{modul} fehlt in modul.json unter abhaengigkeiten")
        anbieter = self._dienste.get((modul, name), {})
        if ziel is None and len(anbieter) == 1:
            ziel = next(iter(anbieter))
        platz, tun = anbieter.get(ziel, (None, None))
        if not platz or not tun or not self._braucht(wer, platz):
            raise NichtErreichbar(f"{modul}.{name}")
        try:
            return await self._main.rufen(platz, ZEITLIMIT, tun, **angaben)
        except Zeitlimit as fehler:
            raise NichtErreichbar(f"{modul}.{name}: {fehler}") from fehler
        except ERWARTBAR:
            raise  # Damit muss rechnen, wer fragt
        except Exception as fehler:
            self._main.nebenbei(platz, fehler)
            raise NichtErreichbar(f"{modul}.{name}: {fehler}") from fehler
