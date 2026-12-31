"""Auslastung, Load, Kerne und Takt des Prozessors."""

from __future__ import annotations

import re
import time
from typing import Any

from ...gemeinsam import Modul, linux, raten

KERNE = "/sys/devices/system/cpu"  # darin je eingebautem Kern ein Ordner cpu0, cpu1 ...
TAKT = "cpufreq/scaling_cur_freq"  # in kHz; virtuelle Maschinen haben das meist nicht

type Zaehler = dict[str, tuple[int, int]]  # „cpu“, „cpu0“ ... -> (gesamt, untätig)


class Cpu(Modul):
    """Der Prozessor im Ganzen und jeder Kern für sich.

    Die Auslastung folgt aus dem Zuwachs der Zähler seit der Messung davor. Beim ersten
    Lesen fehlt sie deshalb noch.
    """

    def __init__(self, *args: Any, **mehr: Any) -> None:
        super().__init__(*args, **mehr)
        self._vorher: Zaehler = {}
        self._zeit = 0.0  # wann die Zähler von vorher abgelesen wurden
        self._last: dict[str, float | None] = {}  # daraus berechnet
        self._gefunden: dict[str, Any] = {}  # für die Fehlersuche

    # --- Einrichten

    @classmethod
    def kann(cls, ziel: str | None = None) -> set[str]:
        kann = super().kann(ziel)
        if "kerne" in kann:
            # brauchen zwei Messungen, sind beim ersten Lesen noch leer
            kann |= {"auslastung", "auslastung_kern"}
        return kann

    @classmethod
    def teile(cls, wert: str) -> set[int]:
        """Nummern aller CPU-Kerne, auch der gerade abgeschalteten.

        Für die ist der Ordner noch da, für einen weggenommenen nicht mehr. Leer, wenn
        sich das nicht sagen lässt.
        """
        if wert != "auslastung_kern":
            return set()
        eingebaut = {o.name for o in linux.pfad(KERNE).glob("cpu[0-9]*")}
        try:
            laufend = {z.partition(" ")[0] for z in linux.zeilen("/proc/stat")}
        except OSError:
            return set()
        namen = eingebaut | laufend if eingebaut else set()
        return {int(n[3:]) for n in namen if re.fullmatch(r"cpu\d+", n)}

    # --- Daten

    def lesen(self) -> dict[str, Any]:
        jetzt, zeit = _ablesen(), time.monotonic()
        # Bei einer Doppelabfrage gilt die letzte Auslastung weiter, statt zu fehlen
        if not self._vorher or zeit - self._zeit >= raten.MINDESTABSTAND:
            self._last = {name: self._auslastung(name, jetzt) for name in jetzt}
            self._vorher, self._zeit = jetzt, zeit
        kerne = {int(n[3:]): self._last.get(n) for n in jetzt if n != "cpu"}
        l1, l5, l15 = self._load() or (None, None, None)
        dateien = list(linux.pfad(KERNE).glob(f"cpu[0-9]*/{TAKT}"))
        takte = [
            int(text) / 1000
            for datei in dateien
            # Manche Treiber melden statt des Takts nur Text
            if (text := linux.text(datei)) and text.isdigit()
        ]
        self._gefunden = {
            "kerne": len(kerne),
            "takt_aus": f"{KERNE}/cpu*/{TAKT}" if dateien else None,
            "takt_von_kernen": len(takte),
        }
        return {
            "auslastung": self._last.get("cpu"),
            "auslastung_kern": kerne,
            "load_1": l1,
            "load_5": l5,
            "load_15": l15,
            "load_prozent": None if l1 is None else linux.anteil(l1, len(kerne)),
            "kerne": len(kerne),
            "takt": round(sum(takte) / len(takte)) if takte else None,
        }

    def _auslastung(self, name: str, jetzt: Zaehler) -> float | None:
        if name not in self._vorher:
            return None
        gesamt = jetzt[name][0] - self._vorher[name][0]
        leer = jetzt[name][1] - self._vorher[name][1]
        if gesamt <= 0:
            return None
        return round(min(100.0, max(0.0, (gesamt - leer) / gesamt * 100)), 1)

    def _load(self) -> tuple[float, float, float] | None:
        """Load der letzten 1, 5 und 15 Minuten.

        Fehlt einer, fehlen alle drei, aber nur sie und nicht das ganze Modul.
        """
        try:
            felder = linux.pfad("/proc/loadavg").read_text().split()
            l1, l5, l15 = map(float, felder[:3])
        except (OSError, ValueError) as fehler:
            self.main.stoerung("Load", fehler)
            return None
        self.main.stoerung("Load", None)
        return l1, l5, l15

    # --- Auskunft

    def diagnose(self) -> dict[str, Any]:
        """Aus der letzten Messung. Ohne „takt_aus“ nennt Linux hier keinen Takt."""
        return dict(self._gefunden)


def _ablesen() -> Zaehler:
    """Zeit seit dem Start in Ticks, für die ganze CPU und je Kern.

    Eine defekte Zeile lässt die Messung scheitern. Sonst fehlte unbemerkt ein Kern.
    """
    zaehler = {}
    for zeile in linux.zeilen("/proc/stat"):
        if not zeile.startswith("cpu"):
            continue
        name, *zahlen = zeile.split()
        # user nice system idle iowait irq softirq steal; guest steckt in user
        z = [int(x) for x in zahlen[:8]]
        zaehler[name] = (sum(z), z[3] + z[4])
    return zaehler


MODUL = Cpu
