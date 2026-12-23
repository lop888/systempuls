"""Min/Max der letzten 7 Tage aus Stundenwerten, ohne Datenbankabfrage."""

from __future__ import annotations

from typing import Any

from .const import FENSTER_STUNDEN


class Verlauf:
    """Je Fühler und Stunde: [min, Zeit, max, Zeit]. Höchstens 168 Einträge."""

    def __init__(self, daten: dict[str, dict[str, list[float]]] | None = None) -> None:
        self.daten = daten or {}

    def neu(self, kennung: str, wert: float, zeit: float) -> bool:
        """Messwert aufnehmen. True, wenn sich etwas geändert hat."""
        stunden = self.daten.setdefault(kennung, {})
        stunde = int(zeit // 3600)
        eintrag = stunden.get(str(stunde))
        if eintrag is None:
            stunden[str(stunde)] = [wert, zeit, wert, zeit]
            # Nach Anzahl statt nach Alter: Geht die Uhr einmal kurz vor (leere
            # BIOS-Batterie), wäre sonst der ganze Verlauf weg
            for alt in sorted(stunden, key=int)[:-FENSTER_STUNDEN]:
                del stunden[alt]
            return True
        geaendert = False
        if wert < eintrag[0]:
            eintrag[0:2] = [wert, zeit]
            geaendert = True
        if wert > eintrag[2]:
            eintrag[2:4] = [wert, zeit]
            geaendert = True
        return geaendert

    def auswerten(self, kennung: str, zeit: float) -> dict[str, Any] | None:
        """Min und Max im Fenster, dazu wie viele Stunden wirklich Daten haben."""
        jetzt = int(zeit // 3600)
        fenster = {
            int(s): e
            for s, e in self.daten.get(kennung, {}).items()
            if jetzt - FENSTER_STUNDEN < int(s) <= jetzt
        }
        if not fenster:
            return None
        tief = min(fenster.values(), key=lambda e: e[0])
        hoch = max(fenster.values(), key=lambda e: e[2])
        return {
            "min": tief[0],
            "min_zeit": tief[1],
            "max": hoch[2],
            "max_zeit": hoch[3],
            "stunden": len(fenster),
        }

    def behalten(self, kennungen: set[str]) -> None:
        """Verlauf von Fühlern verwerfen, die kein Modul mehr nutzt."""
        for weg in set(self.daten) - kennungen:
            del self.daten[weg]
