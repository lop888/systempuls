"""Zugriffe, die hängen können, für Dialoge und Prüfungen begrenzen."""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable, Iterable
from concurrent.futures import ThreadPoolExecutor
from threading import Lock, Thread
from typing import Any

FRIST = 10  # Sekunden; so lange wartet ein Dialog auf ein Laufwerk oder einen Fühler
ERNEUT = 300  # Sekunden; hängt es so lange, darf der nächste Dialog es neu versuchen
HELFER = 16  # so viele davon prüft ein Dialog zugleich

# Der letzte Zugriff eines Dialogs je Ort: (Ende seiner Frist, Faden, Ergebnis)
_zugriffe: dict[Hashable, tuple[float, Thread, list[Any]]] = {}
_sperre = Lock()


def mit_frist[T](ort: Hashable, aufgabe: Callable[[], T], sonst: T) -> T:
    """Ergebnis der Aufgabe oder der Ersatz, wenn sie hängt.

    So geht ein Dialog auch dann auf, wenn ein Laufwerk oder Fühler nie antwortet, etwa
    eine sterbende Platte oder ein Ordner eines Netzlaufwerks, dessen Server weg ist.
    Abbrechen lässt sich so ein Zugriff nicht, er endet erst mit der Störung. Damit sich
    keine ansammeln, wartet der nächste Dialog auf denselben, und das nur, bis dessen
    Frist um ist.
    """
    with _sperre:
        jetzt = time.monotonic()
        ende, faden, ergebnis = _zugriffe.get(ort, (0.0, None, []))
        if faden is None or not faden.is_alive() or jetzt > ende + ERNEUT:
            ende, ergebnis = jetzt + FRIST, []
            faden = Thread(target=lambda: ergebnis.append(aufgabe()), daemon=True)
            faden.start()
            _zugriffe[ort] = (ende, faden, ergebnis)
    faden.join(max(0.0, ende - time.monotonic()))
    return ergebnis[0] if ergebnis else sonst


def zugleich[K: Hashable, T](
    aufgabe: Callable[[K], T], ziele: Iterable[K]
) -> dict[K, T]:
    """Ergebnis je Ziel. Hängen mehrere, dauert es nicht länger als bei einem."""
    ziele = list(ziele)
    if len(ziele) < 2:
        return {ziel: aufgabe(ziel) for ziel in ziele}  # lohnt keinen eigenen Faden
    with ThreadPoolExecutor(HELFER) as helfer:
        return dict(zip(ziele, helfer.map(aufgabe, ziele), strict=True))
