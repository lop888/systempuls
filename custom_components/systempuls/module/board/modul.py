"""Board: eine Seite in der Seitenleiste und eine Karte für eigene Dashboards.

Das Board läuft ganz im Browser und zeigt nur, was als Entität da ist. Hier steht nur,
was davon angemeldet wird. Steht es auf „aus“, lädt der Browser nichts davon.
"""

from __future__ import annotations

from typing import Any

from ...gemeinsam import Modul

AUS = "aus"
# Reihenfolge wie in www/systempuls-board.js. Was sonst noch in der Einstellung stehen
# kann, ist „karte“: nur als Karte, ohne Seite in der Seitenleiste
DESIGNS = (
    "klar",
    "vital",
    "armaturen",
    "tafel",
    "plan",
    "zeitung",
    "terminal",
    "aquarium",
)


class Board(Modul):
    """Misst nichts und hat keine Werte, meldet nur an."""

    async def starten(self) -> None:
        if (wahl := self._wahl) == AUS:
            return
        skript = f"{await self.main.dateien_ausliefern()}/systempuls-board.js"
        self.main.skript_laden(skript)
        if wahl in DESIGNS:
            self.main.seite_anmelden(
                "systempuls",
                "systempuls-seite",
                skript,
                titel="Systempuls",
                symbol="mdi:heart-pulse",
                angaben={"design": wahl},
            )

    def diagnose(self) -> dict[str, Any]:
        return {"design": self._wahl}

    @property
    def _wahl(self) -> str:
        """Was eingestellt ist. Einträge aus Version 0.2 kennen das Board noch nicht."""
        return self.einstellungen.get("board", AUS)


MODUL = Board
