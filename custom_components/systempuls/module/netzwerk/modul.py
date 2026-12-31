"""Modul Netzwerk: was über einen Anschluss läuft, in Mbit/s und in Prozent.

Angedockt wird es an den Namen des Anschlusses, etwa „end0“.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ...gemeinsam import MESSFEHLER, Modul, Umgebung, Ziel, linux
from ...gemeinsam.linux import MIB_BYTE
from ...gemeinsam.raten import Raten

_LOGGER = logging.getLogger(__name__)

# Spalten in /proc/net/route: Anschluss, Ziel, Gateway, Flags, RefCnt, Use, Metrik,
# Maske. Fehlen hinten welche, gelten diese Werte
ROUTE = ("", "", "00000000", "0001", "0", "0", "0", "00000000")


def _netzdaten() -> dict[str, tuple[int, ...]]:
    """Anschluss -> (empfangen, gesendet) in Byte."""
    erg = {}
    for zeile in linux.zeilen("proc/net/dev")[2:]:
        name, _, rest = zeile.partition(":")
        if zahlen := linux.zahlen(rest.split(), 0, 8):
            erg[name.strip()] = zahlen
    return erg


def _ordner(name: str) -> Path:
    return linux.pfad("sys/class/net") / name


def _namen() -> set[str]:
    """Anschlüsse, die zur Auswahl stehen."""
    return {n for n in _netzdaten() if n != "lo" and not n.startswith("veth")}


def _standardwege(namen: set[str]) -> set[str]:
    """Anschlüsse mit Standardroute. Bei mehreren die, die der Kernel vorzieht."""
    wege: dict[str, int] = {}
    try:
        zeilen = linux.zeilen("proc/net/route")[1:]
    except OSError:
        return set()
    for zeile in zeilen:
        f = zeile.split()
        name, ziel, _, flags, _, _, metrik, maske = (*f[:8], *ROUTE[len(f) :])
        # Ein VPN legt gern 0.0.0.0/1 darüber. Das fängt genauso an wie die
        # Standardroute, erst die Maske unterscheidet beide
        standard = ziel == maske == "00000000" and name in namen
        aktiv = flags[-1] in "13579BDF"  # unterstes Bit
        if standard and aktiv and metrik.isdecimal():
            wege[name] = min(int(metrik), wege.get(name, int(metrik)))
    return {name for name, m in wege.items() if m == min(wege.values())}


def _anschluesse() -> dict[str, Ziel]:
    """Was sich andocken lässt, der Weg ins Internet zuerst."""
    namen = _namen()
    internet = _standardwege(namen)

    def echt(n: str) -> bool:
        return (_ordner(n) / "device").exists()

    reihe = sorted(namen, key=lambda n: (n not in internet, not echt(n), n))
    # Führen zwei gleich gut dorthin, wäre die Angabe geraten
    return {
        n: Ziel(name=n, anzeige=f"{n} (Internet)" if internet == {n} else n)
        for n in reihe
    }


class Netzwerk(Modul):
    """Ein Anschluss."""

    def __init__(
        self,
        main: Umgebung,
        ziel: str | None = None,
        einstellungen: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(main, ziel, einstellungen)
        self._raten = Raten()
        self._gefunden: dict[str, str | None] = {}  # zuletzt, für diagnose()

    @classmethod
    def ziele(cls) -> dict[str, Ziel]:
        try:
            return _anschluesse()
        except (OSError, ValueError, IndexError) as fehler:
            _LOGGER.warning("Ziele für netzwerk nicht lesbar: %s", fehler)
            return {}

    @classmethod
    def kann(cls, ziel: str | None = None) -> set[str]:
        kann = super().kann(ziel)
        # Raten brauchen zwei Messungen, sind beim ersten Lesen noch leer
        if "empfangen_gesamt" in kann:
            kann = kann | {"empfangen", "senden"}
        if "link" in kann:
            kann = kann | {"empfangen_prozent", "senden_prozent"}
        return kann

    def lesen(self) -> dict[str, Any]:
        # Bricht die Abfrage ab, ist der alte Stand damit weg und die nächste Rate fehlt
        vorher, self._gefunden = self._raten.abholen(), {}
        stand = _netzdaten().get(self.ziel)
        zeit = time.monotonic()
        if stand is None:
            return {}
        empfangen, gesendet = stand
        ordner = _ordner(self.ziel)
        # virtuelle Karten und getrennte Kabel melden nichts oder -1
        tempo = linux.text(ordner / "speed")
        link = int(tempo) if tempo and tempo.isdigit() and int(tempo) > 0 else None
        # Neu angelegte Anschlüsse (VPN, USB-Adapter) bekommen eine neue Nummer
        nummer = linux.text(ordner / "ifindex")
        self._gefunden = {"nummer": nummer, "tempo": tempo}
        werte: dict[str, Any] = {
            "empfangen_gesamt": round(empfangen / MIB_BYTE),
            "gesendet_gesamt": round(gesendet / MIB_BYTE),
            "link": link,
        }
        if raten := self._raten.rechnen(vorher, (nummer,), zeit, stand):
            for key, rate in zip(("empfangen", "senden"), raten, strict=True):
                mbit = rate * 8 / 1_000_000
                werte[key] = round(mbit, 3)
                # Zwei Stellen, denn 1 Mbit/s sind am Gigabit-Anschluss 0,1 %
                werte[f"{key}_prozent"] = linux.anteil(mbit, link, 2) if link else None
        return werte

    def diagnose(self) -> dict[str, Any]:
        """Was die letzte Abfrage vorfand, dazu der Weg ins Internet von jetzt.

        Dafür liest es zwei Dateien aus /proc. Die hängen nie, und jede Abfrage damit zu
        belasten lohnt nicht.
        """
        try:
            internet = _standardwege(_namen()) == {self.ziel}
        except MESSFEHLER:
            internet = None  # unbekannt
        return {**self._gefunden, "internet": internet}


MODUL = Netzwerk
