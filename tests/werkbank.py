"""Eine Werkbank für Testmodule.

Sie schreibt Module als echte Dateien, so wie es ein fremder Entwickler täte. Der Main findet,
prüft und lädt sie auf demselben Weg wie jedes andere. Gesteuert und belauscht werden sie über
S, ein Objekt, das Test und Modul gemeinsam haben.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
from datetime import timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util

import custom_components
from custom_components.systempuls.const import CONF_FREIGABEN, DOMAIN

# dialoge liest beim Laden, welche Module es gibt. Das muss vor dem ersten Umbau geschehen
from custom_components.systempuls.main import dialoge, verzeichnis  # noqa: F401
from custom_components.systempuls.main.platz import Platz
from custom_components.systempuls.main.verwaltung import Verwaltung

try:
    from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
except ImportError:  # Home Assistant vor 2026.12
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_fire_time_changed,
    )

KOPF = """
import asyncio
import sys
import time
from custom_components.systempuls.gemeinsam import *

S = sys.modules["systempuls_steuerung"]
"""
EINFACH = """
class Test(Modul):
    async def starten(self):
        S.log.append(f"{self.main.modul} startet")

    async def stoppen(self):
        S.log.append(f"{self.main.modul} stoppt")

    def lesen(self):
        S.log.append(f"{self.main.modul} liest")
        return {"a": 1, "b": 2}

MODUL = Test
"""


class Werkbank:
    """Baut Module und räumt sie danach wieder weg."""

    def __init__(self, ordner: Path, monkeypatch) -> None:
        self.fremde = ordner / "custom_components"
        self.eigene = ordner / "module"
        for ort in (self.fremde, self.eigene):
            ort.mkdir(parents=True)
        self._monkeypatch = monkeypatch
        self._namen: set[str] = set()
        self.echte = verzeichnis.MITGELIEFERT
        monkeypatch.setattr(verzeichnis, "ERWEITERUNGEN", self.fremde)
        pfade = [*custom_components.__path__, str(self.fremde)]
        monkeypatch.setattr(custom_components, "__path__", pfade)
        self.S = ModuleType("systempuls_steuerung")
        self.S.log = []
        monkeypatch.setitem(sys.modules, self.S.__name__, self.S)
        self._stellen(self.eigene)

    def _stellen(self, ordner: Path) -> None:
        self._monkeypatch.setattr(verzeichnis, "MITGELIEFERT", ordner)
        name = f"{verzeichnis.PAKET}.module"
        for geladen in [n for n in sys.modules if n.startswith(f"{name}.")]:
            self._monkeypatch.delitem(sys.modules, geladen)  # etwa aus tests/module
        paket = ModuleType(name)
        paket.__path__ = [str(ordner)]
        self._monkeypatch.setitem(sys.modules, name, paket)

    def mit_den_echten(self) -> None:
        """Die sieben mitgelieferten Module dazu. Sonst gibt es nur, was hier gebaut wird."""
        self._stellen(self.echte)

    def modul(
        self,
        name: str,
        code: str = EINFACH,
        *,
        traeger: str | None = None,
        mitgeliefert: bool = False,
        texte: dict[str, Any] | None = None,
        dateien: dict[str, str] | None = None,
        **manifest: Any,
    ) -> Path:
        """Ein Modul schreiben oder ein vorhandenes überschreiben. Gibt seinen Ordner zurück."""
        traeger = traeger or f"traeger_{name}"
        ordner = self.fremde / traeger / "systempuls"
        paket = f"{verzeichnis.ERWEITERUNGSPAKET}.{traeger}"
        if mitgeliefert:
            ordner = self.eigene / name
            paket = f"{verzeichnis.PAKET}.module.{name}"
        self._namen.add(paket)
        ordner.mkdir(parents=True, exist_ok=True)
        angaben = {
            "id": name,
            "version": "1.0.0",
            "datum": "2026-12-31",
            "schnittstelle": "1.0",
            "werte": [{"key": "a"}, {"key": "b"}],
            **manifest,
        }
        werte = {w["key"]: w["key"].upper() for w in angaben["werte"]}
        eigene = {"name": name.capitalize(), "werte": werte}
        self.schreiben(ordner / "modul.json", json.dumps(angaben))
        self.schreiben(
            ordner / "texte.json", json.dumps(texte or {"de": eigene, "en": eigene})
        )
        self.schreiben(ordner / "modul.py", KOPF + code)
        for datei, text in (dateien or {}).items():
            self.schreiben(ordner / datei, text)
        return ordner

    def uebernehmen(self, ordner: Path) -> Path:
        """Eine fertige Erweiterung, also den Ordner ihrer Integration, dazulegen."""
        self._namen.add(f"{verzeichnis.ERWEITERUNGSPAKET}.{ordner.name}")
        muster = shutil.ignore_patterns("__pycache__")
        ziel = self.fremde / ordner.name
        shutil.copytree(ordner, ziel, ignore=muster, dirs_exist_ok=True)
        return ziel / "systempuls"

    @staticmethod
    def schreiben(datei: Path, text: str) -> None:
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_text(text, "utf-8")

    def freigaben(self) -> dict[str, str]:
        """Alles freigeben, was gerade auf der Werkbank liegt."""
        erg = {}
        for datei in self.fremde.glob("*/systempuls/modul.json"):
            try:
                nr = json.loads(datei.read_text("utf-8"))["id"]
            except (ValueError, KeyError, TypeError):
                continue
            erg[nr] = verzeichnis.pruefsumme(datei.parent)
        return erg

    def aufraeumen(self) -> None:
        for name in list(sys.modules):
            if any(name == n or name.startswith(f"{n}.") for n in self._namen):
                del sys.modules[name]

    # --- in Home Assistant

    async def laden(self, hass, *module, optionen=None, freigeben=True, **mehr) -> Main:
        """Systempuls mit diesen Modulen einrichten: Name oder (Name, Daten)."""
        unter = []
        for nr, angabe in enumerate(module):
            name, daten = angabe if isinstance(angabe, tuple) else (angabe, {})
            ziel = daten.get("ziel")
            unter.append(
                {
                    "data": {"werte": ["a", "b"], **daten},
                    "subentry_id": f"unter{nr}{name}",
                    "subentry_type": name,
                    "title": f"{name.capitalize()} {ziel}"
                    if ziel
                    else name.capitalize(),
                    "unique_id": f"{name}:{ziel}" if ziel else name,
                }
            )
        optionen = {"intervall": 30, **(optionen or {})}
        if freigeben:
            optionen.setdefault(CONF_FREIGABEN, self.freigaben())
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="Rechner",
            options=optionen,
            subentries_data=unter,
            unique_id="lokal",
            **mehr,
        )
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        return Main(hass, entry, self)


class Main:
    """Der laufende Main, mit ein paar Abkürzungen für die Tests."""

    def __init__(self, hass, entry, werkbank) -> None:
        self.hass, self.entry, self.werkbank = hass, entry, werkbank

    @property
    def main(self) -> Verwaltung:
        return self.entry.runtime_data

    def platz(self, name: str, ziel: str | None = None) -> Platz:
        return next(
            p
            for p in self.main.plaetze.values()
            if p.art.id == name and (ziel is None or p.wunsch.ziel == ziel)
        )

    def zustand(self, name: str) -> str:
        platz = self.platz(name)
        return f"{platz.zustand} {platz.grund.code}" if platz.grund else platz.zustand

    def wert(self, name: str, key: str = "a") -> str:
        """Zustand der Entität in Home Assistant."""
        return self.hass.states.get(f"sensor.rechner_{name}_{key}").state

    async def warten(self) -> None:
        await self.hass.async_block_till_done(wait_background_tasks=True)

    async def runde(self) -> None:
        """Eine Abfrage von Hand."""
        await self.main.abfrage.async_refresh()
        await self.warten()

    async def weiter(self, freezer, sekunden: float) -> None:
        """Uhr vorstellen. Zeitlimits von asyncio laufen dabei nicht ab, die Uhr steht ja."""
        freezer.tick(sekunden)
        async_fire_time_changed(self.hass)
        await self.warten()

    async def wecker(self, sekunden: float) -> None:
        """Alles auslösen, was in dieser Zeit fällig wäre. Die Uhr läuft normal weiter."""
        async_fire_time_changed(
            self.hass, dt_util.utcnow() + timedelta(seconds=sekunden)
        )
        await asyncio.sleep(0.01)
