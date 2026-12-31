"""Min und Max der letzten 7 Tage aus Stundenwerten, ohne Datenbankabfrage."""

from __future__ import annotations

from bisect import bisect_right
from math import inf, isfinite
from typing import Any

from .chips import GRAD_MAX, GRAD_MIN

FENSTER_STUNDEN = 168  # 7 Tage
# So viele Stunden seit 1970 sind es im Jahr 9000
STUNDEN_MAX = 61_600_000
GENAUE_STUNDEN = 2  # die laufende und die davor

type Stunden = dict[str, list[float]]  # Stunde seit 1970 -> [min, Zeit, max, Zeit]
type Treppe = list[tuple[float, float]]  # [(Zeit, Wert), ...]


def _einreihen(treppe: Treppe, zeit: float, wert: float) -> None:
    """Neue Stufe, wenn der Wert höher ist als alles bis dahin.

    So steht in der Treppe zu jeder Zeit, was bis dahin der höchste Wert war.
    """
    ab = bisect_right(treppe, zeit, key=lambda stufe: stufe[0])
    if ab and treppe[ab - 1][1] >= wert:
        return
    bis = ab
    while bis < len(treppe) and treppe[bis][1] <= wert:
        bis += 1  # spätere, die nicht höher sind, fallen weg
    treppe[ab:bis] = [(zeit, wert)]


def _zahl(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool) and isfinite(x)


def _stunde_gut(nummer: Any, eintrag: Any) -> bool:
    return (
        isinstance(nummer, str)
        and nummer.isascii()
        and nummer.isdecimal()
        and len(nummer) < 9
        and nummer == str(int(nummer))  # "01" fände die Auswertung nicht wieder
        and int(nummer) < STUNDEN_MAX
        and isinstance(eintrag, list)
        and len(eintrag) == 4
        and all(map(_zahl, eintrag))
        and GRAD_MIN <= eintrag[0] <= eintrag[2] <= GRAD_MAX
        and all(zeit // 3600 == int(nummer) for zeit in eintrag[1::2])
    )


def brauchbares(roh: Any) -> Stunden:
    """Der gespeicherte Verlauf ohne das, womit sich nicht rechnen lässt.

    Kaputt geht die Datei selten, etwa durch eine volle Platte oder eine Änderung von
    Hand. Deshalb soll aber nicht das ganze Modul ausfallen.
    """
    if not isinstance(roh, dict):
        return {}
    return {nummer: e for nummer, e in roh.items() if _stunde_gut(nummer, e)}


class Stunde:
    """Wie Min und Max einer Stunde zustande kamen. Wird nicht gespeichert."""

    def __init__(self, eintrag: list[float]) -> None:
        self._tief: Treppe = []  # mit umgekehrtem Vorzeichen
        self._hoch: Treppe = []
        self.neu(eintrag[0], eintrag[1])
        self.neu(eintrag[2], eintrag[3])

    def neu(self, wert: float, zeit: float) -> None:
        _einreihen(self._tief, zeit, -wert)
        _einreihen(self._hoch, zeit, wert)

    def stand(self, zeit: float = inf) -> list[float] | None:
        """[min, Zeit, max, Zeit] aus dem, was bis dahin gemessen war."""
        tief = [stufe for stufe in self._tief if stufe[0] <= zeit]
        hoch = [stufe for stufe in self._hoch if stufe[0] <= zeit]
        if not tief or not hoch:
            return None
        return [-tief[-1][1], tief[-1][0], hoch[-1][1], hoch[-1][0]]


class Verlauf:
    """Je Stunde [min, Zeit, max, Zeit]. Höchstens 168 Einträge.

    Wird die Uhr zurückgestellt, liegen die letzten Messungen auf einmal in der
    Zukunft. Sie zählen dann nicht mit, bis die Uhr wieder dort ankommt. Gelöscht
    werden sie nicht: Vielleicht geht nur gerade nach dem Start die Uhr nach. Bis zu
    168 davon bleiben neben den 168 Stunden stehen, die zählen.
    """

    def __init__(self, stunden: Stunden | None = None) -> None:
        self.stunden = stunden or {}
        # Die zuletzt gebrauchten Stunden, die letzte hinten
        self._genau: dict[str, Stunde] = {}

    def _stunde(self, nummer: str) -> Stunde:
        """Auch die vorige bleibt, falls die Uhr dorthin zurückgestellt wird."""
        stunde = self._genau.pop(nummer, None) or Stunde(self.stunden[nummer])
        self._genau[nummer] = stunde
        if len(self._genau) > GENAUE_STUNDEN:
            del self._genau[next(iter(self._genau))]
        return stunde

    def neu(self, wert: float, zeit: float) -> bool:
        """Messwert aufnehmen. True, wenn sich etwas geändert hat."""
        nummer = str(int(zeit // 3600))
        eintrag = self.stunden.get(nummer)
        if eintrag is None:
            self.stunden[nummer] = [wert, zeit, wert, zeit]
            # Nach Anzahl statt nach Alter: Geht die Uhr einmal kurz vor (leere
            # BIOS-Batterie), wäre sonst der ganze Verlauf weg. Ging sie lange vor,
            # dürfen die Stunden aus der Zukunft die neuen nicht verdrängen
            alle = sorted(self.stunden, key=int)
            jetzt = alle.index(nummer) + 1
            for teil in (alle[:jetzt], alle[jetzt:]):
                for alt in teil[:-FENSTER_STUNDEN]:
                    del self.stunden[alt]
                    self._genau.pop(alt, None)
            return True
        stunde = self._stunde(nummer)
        stunde.neu(wert, zeit)
        self.stunden[nummer] = stunde.stand()
        return self.stunden[nummer] != eintrag

    def fenster(self, zeit: float) -> dict[int, list[float]]:
        """Die Stunden der letzten 7 Tage, die Daten haben."""
        jetzt = int(zeit // 3600)
        fenster = {
            int(s): e
            for s, e in self.stunden.items()
            if jetzt - FENSTER_STUNDEN < int(s) <= jetzt
        }
        if (e := fenster.get(jetzt)) and max(e[1], e[3]) > zeit:
            # Uhr zurückgestellt; frühere Stunden sind immer schon vorbei
            stand = self._stunde(str(jetzt)).stand(zeit)
            if stand:
                fenster[jetzt] = stand
            else:
                del fenster[jetzt]
        return fenster

    def auswerten(self, zeit: float) -> dict[str, Any] | None:
        """Min und Max im Fenster, dazu wie viele Stunden wirklich Daten haben."""
        fenster = self.fenster(zeit)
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
