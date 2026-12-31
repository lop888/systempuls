"""Lesen aus /proc und /sys, nur mit der Standardbibliothek.

Alles hier blockiert und gehört deshalb in Modul.lesen(), das in einem eigenen Faden läuft.
"""

from __future__ import annotations

from pathlib import Path

# Die Tests setzen hier einen nachgestellten Rechner ein
WURZEL = Path("/")

MIB_BYTE = 1024 * 1024


def pfad(ort: str) -> Path:
    return WURZEL / ort.lstrip("/")


def zeilen(datei: str) -> list[str]:
    """Zeilen einer Tabelle aus /proc. Ungültige Zeichen stören nur ihre Zeile."""
    return pfad(datei).read_text("utf-8", "replace").splitlines()


def text(datei: Path) -> str | None:
    """Inhalt einer kleinen Datei aus /sys. None, wenn sie fehlt oder leer ist."""
    try:
        return datei.read_text("utf-8").strip() or None
    except (OSError, UnicodeDecodeError):
        return None


def zahlen(felder: list[str], *stellen: int) -> tuple[int, ...] | None:
    """Die Zahlen an diesen Stellen einer Zeile, None bei einer defekten Zeile.

    So kostet sie nur das, was in ihr steht, und nicht das ganze Modul.
    """
    werte = [felder[i] for i in stellen if i < len(felder)]
    if len(werte) < len(stellen) or not all(w.isdecimal() for w in werte):
        return None
    return tuple(int(w) for w in werte)


def anteil(teil: float, ganzes: float, stellen: int = 1) -> float | None:
    """Prozent. None, wenn es kein Ganzes gibt."""
    return round(teil / ganzes * 100, stellen) if ganzes else None
