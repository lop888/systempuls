"""Betriebszustände der Module und die Regeln für Neustarts."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

# Sekunden bis zum nächsten Startversuch. Die letzte Pause gilt weiter: Ein Gerät im Netz
# kommt vielleicht erst nach Tagen wieder, und einmal je Stunde nachsehen schadet nicht
PAUSEN = (10, 60, 300, 1800, 3600)
# Ein Programmfehler verschwindet nicht von allein. Nach so vielen Versuchen ist Schluss,
# bis jemand das Modul von Hand neu startet
VERSUCHE = 3
STABIL = 600  # Sekunden ohne Störung, danach zählt alles wieder von vorn
GESCHEITERT = (
    3  # so viele Abfragen mit Programmfehler hintereinander, dann ein Neustart
)
LUECKEN = 2  # so oft hintereinander muss ein Wert fehlen, bis er gemeldet wird


class Zustand(StrEnum):
    """In welchem Zustand ein Modul gerade ist."""

    NICHT_EINGERICHTET = "nicht_eingerichtet"
    DEAKTIVIERT = "deaktiviert"  # vom Nutzer abgeschaltet, bleibt es auch
    WARTET = "wartet"  # auf ein anderes Modul oder auf eine Freigabe
    STARTET = "startet"
    BEREIT = "bereit"
    EINGESCHRAENKT = "eingeschraenkt"  # läuft, aber es fehlt etwas
    GESTOERT = "gestoert"
    ENDET = "endet"
    INKOMPATIBEL = "inkompatibel"


_Z = Zustand
RUHT = {_Z.NICHT_EINGERICHTET, _Z.DEAKTIVIERT, _Z.WARTET, _Z.INKOMPATIBEL}
LAEUFT = {_Z.BEREIT, _Z.EINGESCHRAENKT, _Z.GESTOERT}
# Was aufeinander folgen darf. Alles andere wäre ein Fehler im Main, und der soll auffallen:
# Ein abgeschaltetes Modul wird nie von selbst bereit, ein laufendes startet nicht noch einmal
ERLAUBT: dict[Zustand, set[Zustand]] = {
    _Z.NICHT_EINGERICHTET: RUHT | {_Z.STARTET},
    _Z.DEAKTIVIERT: RUHT | {_Z.STARTET},
    _Z.WARTET: RUHT | {_Z.STARTET, _Z.GESTOERT},
    _Z.INKOMPATIBEL: RUHT | {_Z.STARTET},
    _Z.STARTET: LAEUFT | {_Z.WARTET, _Z.ENDET},
    _Z.BEREIT: LAEUFT | {_Z.ENDET},
    _Z.EINGESCHRAENKT: LAEUFT | {_Z.ENDET},
    _Z.GESTOERT: LAEUFT | RUHT | {_Z.STARTET, _Z.ENDET},
    _Z.ENDET: RUHT | {_Z.STARTET, _Z.GESTOERT},
}


@dataclass(frozen=True)
class Grund:
    """Warum ein Modul so dasteht. Den Satz dazu hat texte.json unter „gruende“."""

    code: str
    werte: tuple[str, ...] = ()


@dataclass
class Neustarts:
    """Wie oft es ein Modul schon versucht hat und wann es wieder darf."""

    anzahl: int = 0  # seit dem Start von Home Assistant, nur zum Anzeigen
    versuche: int = 0  # hintereinander gescheitert
    aufgegeben: Grund | None = None
    gut_seit: float | None = None

    def gescheitert(self, programmfehler: bool) -> float | None:
        """Sekunden bis zum nächsten Versuch. None: Es gibt keinen mehr."""
        self.gut_seit = None
        self.versuche += 1
        if programmfehler and self.versuche > VERSUCHE:
            return None
        return PAUSEN[min(self.versuche, len(PAUSEN)) - 1]

    def laeuft_gut(self, zeit: float) -> None:
        """Nach jeder guten Abfrage. Hält das lange genug an, sind alte Fehler vergessen."""
        if self.gut_seit is None:
            self.gut_seit = zeit
        elif zeit - self.gut_seit >= STABIL:
            self.versuche = 0

    def von_hand(self) -> None:
        """Der Nutzer will es noch einmal wissen."""
        self.versuche, self.aufgegeben, self.gut_seit = 0, None, None
