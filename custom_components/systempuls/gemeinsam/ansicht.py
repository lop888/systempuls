"""Bausteine, aus denen ein Modul seine Ansicht auf der Verwaltungsseite zusammensetzt.

Wie sie aussehen, entscheidet der Main. Ein Modul schickt nur Daten, kein HTML.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

type Stufe = Literal["gut", "warnung", "fehler"]
type Zelle = str | float | int | None


@dataclass(frozen=True)
class Status:
    """Eine Zeile „Name: Wert“, auf Wunsch mit Farbe."""

    name: str
    wert: Zelle
    stufe: Stufe | None = None


@dataclass(frozen=True)
class Hinweis:
    """Ein Satz, der auffallen soll."""

    text: str
    stufe: Stufe = "warnung"


@dataclass(frozen=True)
class Tabelle:
    """Höchstens 200 Zeilen."""

    spalten: Sequence[str]
    zeilen: Sequence[Sequence[Zelle]]
    titel: str = ""


@dataclass(frozen=True)
class Diagramm:
    """Eine Kurve aus höchstens 1000 Punkten (Zeitstempel, Wert). None ist eine Lücke."""

    punkte: Sequence[tuple[float, float | None]]
    einheit: str = ""
    titel: str = ""


type Element = Status | Hinweis | Tabelle | Diagramm
