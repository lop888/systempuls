"""Modul Datenträger: wie voll ein Laufwerk ist und was es gerade liest und schreibt.

Angedockt wird es an den Ort, an dem es eingehängt ist, etwa „/config“.
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Mapping
from itertools import accumulate
from pathlib import Path
from typing import Any

from ...gemeinsam import Modul, Umgebung, Ziel, linux
from ...gemeinsam.frist import mit_frist, zugleich
from ...gemeinsam.linux import MIB_BYTE
from ...gemeinsam.raten import Raten, Stand

_LOGGER = logging.getLogger(__name__)

SEKTOR = 512  # /proc/diskstats zählt immer in 512 Byte

# Netzlaufwerke fehlen bewusst: hängt der Server, hinge die Abfrage mit.
DATEISYSTEME = frozenset(
    {"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "zfs", "vfat", "exfat"}
    | {"ntfs3", "fuseblk", "bcachefs"}
)


def _einhaengepunkte() -> dict[str, tuple[str, str]]:
    """Pfad -> (Gerät, Dateisystem), nur lokale Datenträger, die man dort sieht."""
    punkte: dict[str, tuple[str, str]] = {}
    darueber: set[str] = set()
    # Nicht linux.zeilen(): Das trennt auch an seltenen Zeichen wie U+2028, und die
    # stehen in einem Pfad so da, wie sie sind
    text = linux.pfad("proc/self/mounts").read_text("utf-8", "replace")
    # Von hinten gelesen, denn spätere Zeilen liegen obenauf
    for zeile in reversed(text.split("\n")):
        felder = zeile.split(" ")
        if len(felder) < 3 or not felder[1].startswith("/"):
            continue  # leer oder defekt
        geraet, pfad, art = felder[:3]
        # Leerzeichen und Ähnliches stehen dort oktal, z. B. \040
        pfad = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), pfad)
        # /a/b ist verdeckt, wenn danach etwas auf /a/b oder /a kam. Ein Zugriff
        # träfe dann das Laufwerk darüber. Die Wurzel zählt nicht dazu, ihre Zeile
        # steht oft erst hinter anderen
        kette = accumulate(pfad.split("/"), "{}/{}".format)
        if art in DATEISYSTEME and darueber.isdisjoint(kette):
            punkte[pfad] = (geraet, art)
        darueber.add(pfad)
    return punkte


def _laufwerke() -> dict[str, Ziel]:
    """Was sich andocken lässt, das Laufwerk von Home Assistant zuerst."""
    punkte = _einhaengepunkte()
    pfade = sorted(punkte, key=lambda p: (p != "/config", p != "/", len(p), p))
    orte: dict[str, list[str]] = {}
    for pfad in pfade:
        orte.setdefault(punkte[pfad][0], []).append(pfad)

    def erster_ordner(geraet: str) -> str | None:
        # Im Container ist dieselbe Platte oft vielfach eingehängt: einmal zeigen
        for pfad in orte[geraet]:
            ordner = linux.pfad(pfad)
            if mit_frist(ordner, ordner.is_dir, False):
                return pfad
        return None

    gezeigt = set(zugleich(erster_ordner, orte).values())
    ziele = {}
    for pfad in pfade:
        if pfad in gezeigt:
            geraet, art = punkte[pfad]
            text = f"{pfad} ({geraet.removeprefix('/dev/')}, {art})"
            ziele[pfad] = Ziel(name=pfad, anzeige=text)
    return ziele


def _diskstats() -> tuple[dict[str, tuple[int, ...]], dict[str, str]]:
    """Name -> (gelesen, geschrieben, beschäftigt), dazu Gerätenummer -> Name."""
    platten: dict[str, tuple[int, ...]] = {}
    nummern: dict[str, str] = {}
    try:
        for zeile in linux.zeilen("proc/diskstats"):
            f = zeile.split()
            if zahlen := linux.zahlen(f, 5, 9, 12):
                platten[f[2]] = zahlen
                nummern[f"{f[0]}:{f[1]}"] = f[2]
    except OSError:
        pass  # Belegung geht auch ohne Durchsatz
    return platten, nummern


def _laufnummer(name: str) -> str | None:
    """Nummer, die jedes Laufwerk beim Anstecken neu bekommt (ab Linux 5.15).

    Ein zweiter USB-Stick heißt oft genauso wie der erste.
    """
    ordner = Path(os.path.realpath(linux.pfad("sys/class/block") / name))
    return linux.text(ordner / "diskseq") or linux.text(ordner.parent / "diskseq")


def _belegung(s: os.statvfs_result) -> dict[str, Any]:
    belegt = (s.f_blocks - s.f_bfree) * s.f_frsize
    frei = s.f_bavail * s.f_frsize
    anteil = linux.anteil(belegt, belegt + frei)  # wie df
    return {
        "gesamt": round(s.f_blocks * s.f_frsize / MIB_BYTE),
        "belegt": round(belegt / MIB_BYTE),
        "belegt_prozent": anteil,
        "frei": round(frei / MIB_BYTE),
        "frei_prozent": None if anteil is None else round(100 - anteil, 1),
    }


class Datentraeger(Modul):
    """Ein Laufwerk. Andere fasst es nicht an, so stört eins, das hängt, nur sich."""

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
            return _laufwerke()
        except (OSError, ValueError, IndexError) as fehler:
            _LOGGER.warning("Ziele für datentraeger nicht lesbar: %s", fehler)
            return {}

    @classmethod
    def kann(cls, ziel: str | None = None) -> set[str]:
        kann = super().kann(ziel)
        # Raten brauchen zwei Messungen, sind beim ersten Lesen noch leer
        if "gelesen_gesamt" in kann:
            return kann | {"lesen", "schreiben", "auslastung"}
        return kann

    def lesen(self) -> dict[str, Any]:
        # Bricht die Abfrage ab, ist der alte Stand damit weg und die nächste Rate fehlt
        vorher, self._gefunden = self._raten.abholen(), {}
        punkt = _einhaengepunkte().get(self.ziel)
        if punkt is None:
            return {}  # ausgehängt: Lücke statt Werte des Ordners darunter
        geraet, art = punkt
        self._gefunden = {"geraet": geraet, "dateisystem": art, "diskstats": None}
        # Gehört zu den Zählern: Hängt unten das Laufwerk, vergehen bis dahin Minuten
        zeit = time.monotonic()
        platten, nummern = _diskstats()
        ort = linux.pfad(self.ziel)
        try:
            s = os.statvfs(ort)
            nr = os.stat(ort).st_dev
        except OSError as fehler:
            self.main.stoerung(f"Laufwerk {self.ziel}", fehler)
            return {}
        self.main.stoerung(f"Laufwerk {self.ziel}", None)
        name = os.path.basename(geraet)
        if name not in platten:  # z. B. /dev/mapper/...
            name = nummern.get(f"{os.major(nr)}:{os.minor(nr)}")
        self._gefunden["diskstats"] = name
        werte = _belegung(s)
        if zahlen := platten.get(name):
            werte |= self._durchsatz(name, zahlen, zeit, vorher)
        return werte

    def _durchsatz(
        self, name: str, zahlen: tuple[int, ...], zeit: float, vorher: Stand | None
    ) -> dict[str, Any]:
        gelesen, geschrieben = zahlen[0] * SEKTOR, zahlen[1] * SEKTOR
        stand = (gelesen, geschrieben, zahlen[2])
        geraet = (name, _laufnummer(name))
        werte = {
            "gelesen_gesamt": round(gelesen / MIB_BYTE),
            "geschrieben_gesamt": round(geschrieben / MIB_BYTE),
        }
        if raten := self._raten.rechnen(vorher, geraet, zeit, stand):
            werte["lesen"] = round(raten[0] / MIB_BYTE, 3)
            werte["schreiben"] = round(raten[1] / MIB_BYTE, 3)
            werte["auslastung"] = round(min(100.0, raten[2] / 10), 1)
        return werte

    def diagnose(self) -> dict[str, Any]:
        """Was die letzte Abfrage vorfand. Das Laufwerk selbst bleibt dabei in Ruhe."""
        return dict(self._gefunden)


MODUL = Datentraeger
