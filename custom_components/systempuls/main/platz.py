"""Ein angedocktes Modul: was der Nutzer will und wie es gerade dasteht."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from ..gemeinsam import Daten, Lieferung, Modul
from .ueberwachung import Grund, Neustarts, Zustand
from .verzeichnis import Art, Manifest

if TYPE_CHECKING:
    from .schnittstellen import Zugang

LEER = Daten({})
EREIGNISSE = 100  # so viele warten höchstens auf ein Modul, das gerade nicht läuft
PROTOKOLL = 30  # Zeilen


@dataclass(frozen=True)
class Wunsch:
    """Was im Eintrag steht. Ändert sich daran etwas, passt der Main das Modul an."""

    titel: str
    ziel: str | None = None
    angehakt: tuple[str, ...] = ()
    einstellungen: Mapping[str, Any] = field(default_factory=dict)
    an: bool = True  # False: vom Nutzer deaktiviert
    fehlt: Grund | None = None  # was für einen Start noch nicht stimmt


@dataclass
class Fach:
    """Post für ein Modul."""

    lieferungen: dict[tuple[str, str | None], Lieferung] = field(default_factory=dict)
    ereignisse: deque[tuple[str, str, dict[str, Any]]] = field(
        default_factory=lambda: deque(maxlen=EREIGNISSE)
    )
    wird_geleert: bool = False


@dataclass(frozen=True)
class Zeile:
    """Ein Eintrag im Protokoll: ein neuer Zustand oder ein Ereignis."""

    zeit: datetime
    zustand: Zustand | None = None
    grund: Grund | None = None
    ereignis: str | None = None


@dataclass(eq=False)
class Platz:
    """Ein angedocktes Modul. Bleibt bestehen, auch wenn das Modul gerade nicht läuft."""

    key: str  # Nummer des Untereintrags, bei einer Einstellung die ID des Moduls
    art: Art
    wunsch: Wunsch
    untereintrag: str | None = None

    zustand: Zustand = Zustand.NICHT_EINGERICHTET
    grund: Grund | None = None
    seit: datetime = field(default_factory=dt_util.utcnow)
    protokoll: deque[Zeile] = field(default_factory=lambda: deque(maxlen=PROTOKOLL))
    stoerungen: dict[str, str] = field(default_factory=dict)  # was gerade nicht geht

    # Nur solange es läuft
    block: Modul | None = None
    zugang: Zugang | None = None
    laeuft: bool = False  # starten() ist durch, und stoppen() hat noch nicht begonnen
    # Ein Start oder ein Ende zur selben Zeit, nie zwei
    sperre: asyncio.Lock = field(default_factory=asyncio.Lock)
    start: asyncio.Task[None] | None = None
    # Trotz Abbruch nicht zu Ende gegangen. Solange das so ist, startet kein zweites
    reste: set[asyncio.Task[Any]] = field(default_factory=set)
    neustarts: Neustarts = field(default_factory=Neustarts)
    wecker: Callable[[], None] | None = None  # nächster Startversuch, zum Abstellen
    naechster: datetime | None = None

    daten: Daten = LEER
    auftrag: asyncio.Task[Any] | None = None  # die laufende Messung
    dran: Modul | None = None  # wird gerade abgefragt
    stumm: bool = False  # antwortet nicht, das steht schon im Log
    fehler: int = 0  # Abfragen hintereinander, die an einem Programmfehler scheiterten
    nebenbei: Grund | None = None  # Fehler außerhalb der Abfrage, gilt bis zur nächsten
    luecken: dict[str, int] = field(default_factory=dict)  # Wert -> fehlt so oft schon
    abgefragt: datetime | None = None
    dauer: float | None = None  # Sekunden, so lange brauchte die letzte Abfrage
    fach: Fach = field(default_factory=Fach)

    @property
    def manifest(self) -> Manifest:
        """Nur für Module, deren Steckbrief sich lesen lässt."""
        assert self.art.manifest
        return self.art.manifest

    @property
    def stufe(self) -> int:
        return self.art.stufe

    def wecker_aus(self) -> None:
        if self.wecker:
            self.wecker()
        self.wecker = self.naechster = None
