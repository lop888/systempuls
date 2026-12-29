"""Min/Max der letzten 7 Tage aus Stundenwerten, ohne Datenbankabfrage."""

from __future__ import annotations

from bisect import bisect_right
from math import inf, isfinite
from typing import Any

from .const import FENSTER_STUNDEN

# So viele Stunden seit 1970 sind es im Jahr 9000
STUNDEN_MAX = 61_600_000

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
        and eintrag[0] <= eintrag[2]
        and all(zeit // 3600 == int(nummer) for zeit in eintrag[1::2])
    )


def brauchbares(roh: Any) -> dict[str, Any]:
    """Der gespeicherte Stand ohne das, womit sich nicht rechnen lässt.

    Kaputt geht die Datei selten, etwa durch eine volle Platte oder eine Änderung von
    Hand. Deshalb soll aber nicht die ganze Integration ausfallen.
    """
    if not isinstance(roh, dict):
        return {}
    daten = {
        k: v
        for k, v in roh.items()
        if k not in ("sauber", "unsauber") or isinstance(v, bool)
    }
    if "verlauf" in daten:
        alle = daten.pop("verlauf")
        daten["verlauf"] = {
            kennung: {n: e for n, e in stunden.items() if _stunde_gut(n, e)}
            for kennung, stunden in (alle.items() if isinstance(alle, dict) else ())
            if isinstance(stunden, dict)
        }
    return daten


class Stunde:
    """Wie Min und Max der laufenden Stunde zustande kamen. Wird nicht gespeichert."""

    def __init__(self, nummer: str, eintrag: list[float]) -> None:
        self.nummer = nummer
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
    """Je Fühler und Stunde: [min, Zeit, max, Zeit]. Höchstens 168 Einträge.

    Wird die Uhr zurückgestellt, liegen die letzten Messungen auf einmal in der
    Zukunft. Sie zählen dann nicht mit, bis die Uhr wieder dort ankommt. Gelöscht
    werden sie nicht: Vielleicht geht nur gerade nach dem Start die Uhr nach. Bis zu
    168 davon bleiben neben den 168 Stunden stehen, die zählen.
    """

    def __init__(self, daten: dict[str, dict[str, list[float]]] | None = None) -> None:
        self.daten = daten or {}
        self._stunden: dict[str, Stunde] = {}  # je Fühler die gerade laufende

    def _stunde(self, kennung: str, nummer: str) -> Stunde:
        stunde = self._stunden.get(kennung)
        if stunde is None or stunde.nummer != nummer:
            stunde = Stunde(nummer, self.daten[kennung][nummer])
            self._stunden[kennung] = stunde
        return stunde

    def neu(self, kennung: str, wert: float, zeit: float) -> bool:
        """Messwert aufnehmen. True, wenn sich etwas geändert hat."""
        stunden = self.daten.setdefault(kennung, {})
        nummer = str(int(zeit // 3600))
        eintrag = stunden.get(nummer)
        if eintrag is None:
            stunden[nummer] = [wert, zeit, wert, zeit]
            # Nach Anzahl statt nach Alter: Geht die Uhr einmal kurz vor (leere
            # BIOS-Batterie), wäre sonst der ganze Verlauf weg. Ging sie lange vor,
            # dürfen die Stunden aus der Zukunft die neuen nicht verdrängen
            alle = sorted(stunden, key=int)
            jetzt = alle.index(nummer) + 1
            for teil in (alle[:jetzt], alle[jetzt:]):
                for alt in teil[:-FENSTER_STUNDEN]:
                    del stunden[alt]
            return True
        stunde = self._stunde(kennung, nummer)
        stunde.neu(wert, zeit)
        stunden[nummer] = stunde.stand()
        return stunden[nummer] != eintrag

    def auswerten(self, kennung: str, zeit: float) -> dict[str, Any] | None:
        """Min und Max im Fenster, dazu wie viele Stunden wirklich Daten haben."""
        jetzt = int(zeit // 3600)
        fenster = {
            int(s): e
            for s, e in self.daten.get(kennung, {}).items()
            if jetzt - FENSTER_STUNDEN < int(s) <= jetzt
        }
        if (e := fenster.get(jetzt)) and max(e[1], e[3]) > zeit:
            # Uhr zurückgestellt; frühere Stunden sind immer schon vorbei
            stand = self._stunde(kennung, str(jetzt)).stand(zeit)
            if stand:
                fenster[jetzt] = stand
            else:
                del fenster[jetzt]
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
