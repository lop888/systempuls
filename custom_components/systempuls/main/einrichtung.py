"""Was beim Andocken eines Moduls zur Wahl steht.

Hier wird nur gefragt und gerechnet. Wie das aussieht, entscheiden die Dialoge von Home
Assistant (dialoge.py) und die Verwaltungsseite (fenster.py).
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Collection, Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_conversion import TemperatureConverter

from ..const import CONF_WERTE
from ..gemeinsam import Ziel
from .schnittstellen import ERWARTBAR
from .verzeichnis import Art, ModulFehler, Verzeichnis

_LOGGER = logging.getLogger(__name__.rpartition(".main")[0])


def standard(art: Art, kann: Collection[str]) -> list[str]:
    """Voreingestellte Werte, soweit es sie hier gibt."""
    assert art.manifest
    return [w.key for w in art.manifest.werte if w.standard and w.key in kann]


def bestes(ziele: Mapping[str, Ziel]) -> str | None:
    """Das Ziel, das vorgeschlagen wird: das wichtigste, bei gleichen das erste."""
    sichtbar = {k: z for k, z in ziele.items() if not z.versteckt}
    return min(sichtbar, key=lambda k: sichtbar[k].rang, default=None)


def beschriftung(hass: HomeAssistant, ziel: Ziel) -> str:
    """Name in der Auswahl, dazu der Messwert in der Einheit der Anlage.

    Ganze Zahlen reichen, um etwa einen Fühler zu erkennen. Ob Komma oder Punkt, steht im
    Benutzerprofil, und das kennt der Dialog nicht.
    """
    name = ziel.anzeige or ziel.name
    if ziel.messwert is None:
        return name
    wert, einheit = ziel.messwert, ziel.einheit or ""
    if einheit in set(UnitOfTemperature):
        einheit = hass.config.units.temperature_unit
        wert = TemperatureConverter.convert(wert, ziel.einheit, einheit)
    return f"{name} ({round(wert)} {einheit})"


def selbst_benannt(titel: str, name: str) -> bool:
    """Ein automatischer Titel endet in jeder Sprache mit dem Namen des Ziels.

    Dahinter steht höchstens noch das Gerät. So unterscheidet das auch das Board.
    """
    name = re.escape(re.sub(r" \(.*\)$", "", name))
    return not re.search(rf" {name}( \(.*\))?$", titel)


def eigene(entry: ConfigEntry, art: Art) -> list[ConfigSubentry]:
    return [s for s in entry.subentries.values() if s.subentry_type == art.id]


class Frage:
    """Fragt ein Modul, was es hier kann."""

    def __init__(
        self,
        hass: HomeAssistant,
        verzeichnis: Verzeichnis,
        art: Art,
        freigaben: Mapping[str, str] | None = None,
    ) -> None:
        self._hass, self._verzeichnis = hass, verzeichnis
        self.art, self._freigaben = art, freigaben
        self._ziele: dict[str, Ziel] | None = None

    async def _frage(self, was: str, *angaben: Any) -> Any:
        return await self._verzeichnis.fragen(self.art, self._freigaben, was, *angaben)

    async def ziele(self) -> dict[str, Ziel]:
        """Kennung -> Ziel, alle, die es gerade gibt. Nachgesehen wird nur einmal."""
        if self._ziele is None:
            self._ziele = dict(await self._frage("ziele"))
        return self._ziele

    async def frei(
        self, entry: ConfigEntry, eigener: ConfigSubentry | None = None
    ) -> dict[str, Ziel]:
        """Woran es sich noch andocken lässt, dazu das eigene Ziel."""
        assert self.art.manifest and self.art.manifest.ziel
        feld = self.art.manifest.ziel.feld
        alt = eigener.data.get(feld) if eigener else None
        vergeben = {
            s.data.get(feld) for s in eigene(entry, self.art) if s is not eigener
        }
        frei = {}
        for kennung, ziel in (await self.ziele()).items():
            if alt is not None and (alt == kennung or alt in ziel.auch):
                frei[alt] = ziel  # auch wenn es jetzt anders heißt
            elif not ziel.versteckt and not ({kennung} | ziel.auch) & vergeben:
                frei[kennung] = ziel
        if alt is not None and alt not in frei:  # ist gerade nicht da
            frei[alt] = Ziel(name=await self.zielname(alt))
        return frei

    async def titel_danach(
        self, eigener: ConfigSubentry | None, ziel: str | None, name: str | None
    ) -> str:
        """Titel nach dem Speichern. Einen eigenen Namen des Nutzers nicht überschreiben."""
        if not eigener or not self.art.manifest or not self.art.manifest.ziel:
            return eigener.title if eigener else self.titel(name)
        alt = eigener.data.get(self.art.manifest.ziel.feld)
        if alt in (None, ziel) or selbst_benannt(
            eigener.title, await self.zielname(alt)
        ):
            return eigener.title
        return self.titel(name)

    async def zielname(self, ziel: str) -> str:
        return str(await self._frage("zielname", ziel))

    async def kann(self, ziel: str | None = None) -> set[str]:
        return set(await self._frage("kann", ziel))

    async def kann_ziele(self, ziele: Mapping[str, Ziel]) -> dict[str, set[str]]:
        """Je Ziel seine Werte. Alle zugleich: Hängen mehrere, dauert es nicht länger."""

        async def eins(ziel: str) -> set[str]:
            bekannt = ziele[ziel].werte
            return await self.kann(ziel) if bekannt is None else set(bekannt)

        return dict(zip(ziele, await asyncio.gather(*map(eins, ziele)), strict=True))

    def titel(self, name: str | None = None) -> str:
        """In der Sprache der Anlage; er steckt auch in den Entitäts-IDs."""
        titel = self.art.name(self._hass.config.language)
        return f"{titel} {name}" if name else titel

    async def vorschlag(self) -> dict[str, Any] | None:
        """Ein Untereintrag mit dem ersten brauchbaren Ziel und den voreingestellten Werten.

        None, wenn das Modul gerade nichts liefert. Leer angelegt hätte es keine einzige
        Entität. Ein Fehler in einem Modul soll die Einrichtung der anderen nicht verhindern.
        """
        try:
            return await self._vorschlag()
        except (ModulFehler, *ERWARTBAR):
            return None
        except Exception:
            _LOGGER.exception("Programmfehler im Modul %s", self.art.id)
            return None

    async def _vorschlag(self) -> dict[str, Any] | None:
        manifest = self.art.manifest
        assert manifest
        ziel = name = None
        if manifest.ziel:
            alle = {k: z for k, z in (await self.ziele()).items() if not z.versteckt}
            alle = dict(sorted(alle.items(), key=lambda x: x[1].rang))
            kann = await self.kann_ziele(alle)
            gut = ((z, w) for z in alle if (w := standard(self.art, kann[z])))
            ziel, werte = next(gut, (None, []))
            name = ziel and alle[ziel].name
        else:
            werte = standard(self.art, await self.kann())
        if not werte:
            return None
        daten = {manifest.ziel.feld: ziel} if manifest.ziel else {}
        return {
            "data": {**daten, CONF_WERTE: werte},
            "subentry_type": self.art.id,
            "title": self.titel(name),
            "unique_id": manifest.kennung(ziel),
        }
