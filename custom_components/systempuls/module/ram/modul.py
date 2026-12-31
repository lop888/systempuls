"""Arbeitsspeicher und Swap, aus /proc/meminfo."""

from __future__ import annotations

from typing import Any

from ...gemeinsam import Modul, linux

MIB = 1024  # /proc/meminfo liefert KiB
ZEILEN = ("MemTotal", "MemFree", "MemAvailable", "SwapTotal", "SwapFree")


class Ram(Modul):
    """Wie viel Speicher der Rechner hat, wie viel belegt und wie viel zu haben ist."""

    def __init__(self, *args: Any, **mehr: Any) -> None:
        super().__init__(*args, **mehr)
        self._gelesen: dict[str, int] = {}  # Zeilen der letzten Messung, in KiB

    def lesen(self) -> dict[str, Any]:
        """Fehlt eine gebrauchte Zeile oder ist sie defekt, scheitert die ganze Messung.

        Sonst stünde dort etwas Falsches: Ohne „SwapFree“ sähe der Swap voll aus.
        """
        m = self._gelesen = {}
        for zeile in linux.zeilen("/proc/meminfo"):
            name, _, rest = zeile.partition(":")
            if zahlen := linux.zahlen(rest.split(), 0):
                m[name] = zahlen[0]
        gesamt, frei = m["MemTotal"], m["MemFree"]
        verfuegbar = m["MemAvailable"]
        belegt = gesamt - verfuegbar
        swap, swap_belegt = m.get("SwapTotal", 0), 0
        if swap:
            swap_belegt = swap - m["SwapFree"]
        return {
            "gesamt": round(gesamt / MIB),
            "belegt": round(belegt / MIB),
            "belegt_prozent": linux.anteil(belegt, gesamt),
            "verfuegbar": round(verfuegbar / MIB),
            "verfuegbar_prozent": linux.anteil(verfuegbar, gesamt),
            "frei": round(frei / MIB),
            "frei_prozent": linux.anteil(frei, gesamt),
            "swap_gesamt": round(swap / MIB) if swap else None,
            "swap_belegt": round(swap_belegt / MIB) if swap else None,
            "swap_belegt_prozent": linux.anteil(swap_belegt, swap),
        }

    def diagnose(self) -> dict[str, Any]:
        """Woraus zuletzt gerechnet wurde. None: Die Zeile fehlt oder ist defekt."""
        return {name: self._gelesen.get(name) for name in ZEILEN}


MODUL = Ram
