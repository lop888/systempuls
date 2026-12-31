"""Was sich Module über einen Neustart hinweg merken.

Alles liegt in einer Datei je Eintrag, in demselben Format wie bis 0.3.9. Jedes Modul nennt
in modul.json seine Schlüssel darin und kommt nur an diese heran. Kann es mehrfach angedockt
sein, liegt unter dem Schlüssel je Ziel ein eigener Teil.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from copy import deepcopy
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from ..const import DOMAIN
from .verzeichnis import Manifest

_LOGGER = logging.getLogger(__name__)

type Inhalt = Callable[[], dict[str, Any]]


def speicher(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


def beiseite(hass: HomeAssistant, entry_id: str) -> Store[Any]:
    """Hier liegt der alte Inhalt, wenn etwas davon unbrauchbar war."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.unlesbar")


async def loeschen(hass: HomeAssistant, entry_id: str) -> None:
    await speicher(hass, entry_id).async_remove()
    await beiseite(hass, entry_id).async_remove()


class Gedaechtnis:
    """Die Speicherdatei und wer darin was ablegt."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._hass = hass
        self._store = speicher(hass, entry_id)
        self._beiseite = beiseite(hass, entry_id)
        self._roh: Any = None  # wie es in der Datei stand, solange noch nichts neu ist
        self._daten: dict[str, Any] = {}
        # Wer beim nächsten Speichern nach seinem Stand gefragt wird, je Modul und Ziel
        self._quellen: dict[tuple[str, str | None], tuple[Manifest, Inhalt]] = {}
        self._geplant = False
        self._schreibt: asyncio.Task[None] | None = None

    async def laden(self) -> None:
        self._roh = await self._store.async_load()
        if isinstance(self._roh, dict):
            self._daten = deepcopy(self._roh)
        elif self._roh is not None:
            await self.aufheben()

    async def aufheben(self) -> None:
        """Den alten Inhalt sichern, bevor ein Modul ihn überschreibt. Einmal reicht."""
        roh, self._roh = self._roh, None
        if roh is None:
            return
        _LOGGER.warning(
            "Ein Teil von .storage/%s ist unbrauchbar und wird übergangen. "
            "Der alte Inhalt liegt in .storage/%s",
            self._store.key,
            self._beiseite.key,
        )
        await self._beiseite.async_save(roh)

    def fach(self, manifest: Manifest, ziel: str | None) -> dict[str, Any]:
        """Was dieses Modul zuletzt gespeichert hat."""
        inhalt = {}
        for key in manifest.speicher:
            if key not in self._daten:
                continue
            wert = self._daten[key]
            if manifest.mehrfach and isinstance(wert, dict):
                if ziel not in wert:
                    continue
                wert = wert[ziel]
            inhalt[key] = deepcopy(wert)
        return inhalt

    def _ablegen(
        self, manifest: Manifest, ziel: str | None, inhalt: dict[str, Any]
    ) -> None:
        """TypeError oder ValueError, wenn sich das nicht speichern lässt."""
        # Hin und zurück: So bleibt nichts liegen, woran das Schreiben der Datei für alle
        # scheitert, und was das Modul danach daran ändert, zählt erst beim nächsten Mal
        inhalt = json.loads(json.dumps(inhalt))
        if not isinstance(inhalt, dict):
            raise TypeError(f"gespeichert wird ein dict, nicht {type(inhalt).__name__}")
        for key in manifest.speicher:
            if key not in inhalt:
                continue
            if not manifest.mehrfach:
                self._daten[key] = inhalt[key]
                continue
            if not isinstance(self._daten.get(key), dict):
                self._daten[key] = {}
            self._daten[key][ziel] = inhalt[key]

    def _abholen(self, manifest: Manifest, ziel: str | None, inhalt: Inhalt) -> None:
        """Ein Modul nach seinem Stand fragen. Klappt das nicht, bleibt sein letzter."""
        try:
            self._ablegen(manifest, ziel, inhalt())
        except Exception:
            _LOGGER.exception(
                "Modul %s: Sein Stand ist nicht zu speichern", manifest.id
            )

    @callback
    def _stand(self) -> dict[str, Any]:
        self._geplant = False
        for (_, ziel), (manifest, inhalt) in self._quellen.items():
            self._abholen(manifest, ziel, inhalt)
        self._quellen.clear()
        return self._daten

    def sichern(
        self, manifest: Manifest, ziel: str | None, inhalt: Inhalt, nach: float
    ) -> None:
        """Bald speichern. Ein laufender Auftrag wird nicht verschoben, sonst käme er
        vielleicht nie dran."""
        self._quellen[manifest.id, ziel] = manifest, inhalt
        if not self._geplant:
            self._geplant = True
            self._store.async_delay_save(self._stand, nach)

    async def sofort(
        self, manifest: Manifest, ziel: str | None, inhalt: dict[str, Any]
    ) -> None:
        self._quellen.pop((manifest.id, ziel), None)
        self._ablegen(manifest, ziel, inhalt)
        await self._schreiben()

    async def _schreiben(self) -> None:
        """Wird abgebrochen, wer darauf wartet, geht das Schreiben trotzdem zu Ende. Es ist
        der Stand aller Module."""
        self._schreibt = self._hass.async_create_task(
            self._store.async_save(self._stand()), f"{DOMAIN} speichert"
        )
        await asyncio.shield(self._schreibt)

    def abmelden(self, manifest: Manifest, ziel: str | None) -> None:
        """Ein beendetes Modul wird nicht mehr gefragt, sonst überschriebe sein alter Stand
        den seines Nachfolgers. Was es noch sichern wollte, zählt aber."""
        _, inhalt = self._quellen.pop((manifest.id, ziel), (None, None))
        if inhalt:
            self._abholen(manifest, ziel, inhalt)

    async def abschliessen(self) -> None:
        """Vor dem Entladen. Ein Auftrag, der noch wartet, käme sonst erst danach dran und
        überschriebe, was inzwischen neu ist."""
        if self._geplant:
            await self._schreiben()
        elif self._schreibt:
            await self._schreibt

    def ziele(self, manifest: Manifest) -> set[str]:
        """Zu welchen Zielen etwas gespeichert ist."""
        alle = (self._daten.get(key) for key in manifest.speicher)
        return {ziel for teil in alle if isinstance(teil, dict) for ziel in teil}

    async def umziehen(self, manifest: Manifest, neu: dict[str, str]) -> None:
        """Ziele heißen anders als früher. Steht unter dem neuen Namen schon etwas, gilt das.

        Gespeichert wird sofort. Im Eintrag stehen die neuen Namen schon, nach einem Absturz
        passte sonst beides nicht mehr zusammen.
        """
        vorher = dict(self._daten)
        neu = {alt: z for alt, z in neu.items() if alt != z}
        for key in manifest.speicher:
            if isinstance(alt := self._daten.get(key), dict):
                umgezogen = {neu[z]: x for z, x in alt.items() if z in neu}
                bleibt = {z: x for z, x in alt.items() if z not in neu}
                self._daten[key] = umgezogen | bleibt
        if self._daten != vorher:
            await self._schreiben()

    def behalten(self, manifest: Manifest, ziele: set[str | None]) -> None:
        """Vergessen, was zu Zielen gehört, die niemand mehr angedockt hat.

        Ist das Modul gar nicht angedockt, hat es nichts gespeichert. Steht trotzdem etwas
        da, stammt es aus 0.3.9 und ist inzwischen veraltet.
        """
        for key in manifest.speicher:
            if not ziele:
                self._daten.pop(key, None)
            elif manifest.mehrfach and isinstance(alt := self._daten.get(key), dict):
                self._daten[key] = {z: x for z, x in alt.items() if z in ziele}

    async def vergessen(self, manifest: Manifest, ziel: str | None) -> None:
        """Ein Modul wurde abgedockt."""
        self.abmelden(manifest, ziel)
        weg = False
        for key in manifest.speicher:
            if not manifest.mehrfach:
                weg |= self._daten.pop(key, None) is not None
            elif isinstance(alt := self._daten.get(key), dict):
                weg |= alt.pop(ziel, None) is not None
        if weg:
            await self._schreiben()
