"""Ein Temperaturfühler: was er gerade misst, dazu Min und Max der letzten 7 Tage."""

from __future__ import annotations

import time
from collections import Counter, deque
from collections.abc import Mapping
from typing import Any

from ...gemeinsam import Daten, Diagramm, Element, Haengt, Modul, Umgebung, Ziel, linux
from ...gemeinsam.frist import zugleich
from . import chips
from .verlauf import FENSTER_STUNDEN, Verlauf, brauchbares

WERTE = frozenset({"aktuell", "max_7_tage", "min_7_tage"})

# CPU-Fühler, die besten zuerst: Intel, AMD, Raspberry Pi/ARM
CPU_FUEHLER = (
    "hwmon:coretemp:Package",
    "hwmon:k10temp:Tdie",  # gibt es nur, wenn Tctl absichtlich zu viel anzeigt
    "hwmon:k10temp:Tctl",
    "hwmon:k10temp:",
    "hwmon:zenpower:",
    "thermal:x86_pkg_temp",
    "thermal:cpu",
    "thermal:package",  # RK3588
    "hwmon:cpu_thermal",
    "thermal:soc",
    "hwmon:coretemp:",
)

SPEICHERN_NACH = 300
# Eine CPU springt in Sekunden um 15 Grad. Nur einmal je Abfrage gemessen, träfe das
# Lastspitzen je nach Zeitpunkt immer oder nie. Andere Fühler sind träge, und
# Festplatten hielte häufiges Ablesen wach.
MESSTAKT = 2
MITTEL_HOECHSTENS = 60  # Sekunden, "Aktuell" soll auch bei langem Abstand aktuell sein


def _rang(kennung: str) -> int:
    """Platz unter den CPU-Fühlern. Alle anderen kommen dahinter."""
    passt = (nr for nr, anfang in enumerate(CPU_FUEHLER) if kennung.startswith(anfang))
    return next(passt, len(CPU_FUEHLER))


class Temperatur(Modul):
    """Misst den Fühler, dessen Kennung als Ziel angegeben ist."""

    def __init__(
        self,
        main: Umgebung,
        ziel: str | None = None,
        einstellungen: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(main, ziel, einstellungen)
        self._fuehler: chips.Fuehler | None = None  # zuletzt gelesen
        self._verlauf = Verlauf()
        # Messungen seit der letzten Abfrage: (Beginn, Grad)
        self._proben: deque[tuple[float, float]] = deque(
            maxlen=MITTEL_HOECHSTENS // MESSTAKT + 1
        )
        # Wann zuletzt abgefragt wurde. Anders als die Uhrzeit springt diese Uhr nie
        self._abgefragt = 0.0
        self._laeuft = False

    # --- Einrichten

    @classmethod
    def ziele(cls) -> dict[str, Ziel]:
        """Alle Temperaturfühler mit Messwert.

        Das liest jeden Fühler einmal. Wer nicht antwortet, fehlt darin und hält die
        anderen nicht auf.
        """
        je_chip = zugleich(chips.durchmessen, chips.alle_chips())
        alle = [
            messung for messungen in je_chip.values() for messung in messungen or ()
        ]
        roh = [(f, grad) for f, _, grad in alle if grad is not None]
        # Wer hängt, zählt hier mit. Sonst bekäme ein gleicher Fühler die kurze Kennung,
        # und die wäre nicht mehr eindeutig, sobald der andere wieder misst
        anzahl = Counter(
            f.kurz for f, haengt, grad in alle if haengt or grad is not None
        )
        stumm = {chip.name for chip, messungen in je_chip.items() if messungen is None}
        # Der Kernel zeigt jede thermal_zone noch einmal unter hwmon, und
        # x86_pkg_temp ist derselbe Fühler wie "Package" bei coretemp.
        zonen = {f.geraet for f, _ in roh if f.kurz.startswith("thermal:")}
        package = any(f.kurz.startswith("hwmon:coretemp:Package") for f, _ in roh)
        ergebnis = {}
        for f, grad in roh:
            kennung, name, modell = f.kurz, chips.fuehlername(f.kurz), None
            if anzahl[f.kurz] > 1 or f.ausweis[0] in stumm:
                kennung, name = f.genau, chips.fuehlername(f.kurz, f.geraet)
                # Sagt den meisten mehr als die Adresse
                modell = linux.text(f.datei.parent / "device/model")
            ergebnis[kennung] = Ziel(
                name=name,
                anzeige=f"{name} · {modell}" if modell else None,
                messwert=grad,
                einheit="°C",
                rang=_rang(kennung),
                auch=frozenset({f.genau}),
                versteckt=(f.kurz.startswith("hwmon:") and f.geraet in zonen)
                or (package and f.kurz == "thermal:x86_pkg_temp"),
                werte=WERTE,
            )
        return ergebnis

    @classmethod
    def zielname(cls, ziel: str) -> str:
        return chips.fuehlername(*ziel.split("@", 1))

    @classmethod
    def kann(cls, ziel: str | None = None) -> set[str]:
        """Misst der Fühler, gibt es auch Min und Max."""
        misst = super().kann(ziel) if ziel else cls.ziele()
        return set(WERTE) if misst else set()

    @classmethod
    def ziele_umziehen(cls, ziele: set[str]) -> dict[str, str]:
        """Gleiche Platten an ihrem Anschluss festmachen statt an ihrer Nummer.

        Bis 0.3.8 stand „nvme0“ in der Kennung. Nach dem nächsten Start des Rechners
        kann das eine andere sein. Es gilt, wer jetzt so heißt.
        """
        if not any("@" in ziel for ziel in ziele):
            return {}
        return chips.feste_kennungen(ziele)

    # --- Lebenslauf

    async def starten(self) -> None:
        roh = self.main.gespeichert.get("verlauf", {})
        stunden = brauchbares(roh)
        self._verlauf = Verlauf(stunden)
        if stunden != roh:
            self.main.unbrauchbar()
            # Sonst fiele es nach einem Absturz beim nächsten Start noch einmal auf
            self.main.sichern(self._inhalt, SPEICHERN_NACH)
        self._laeuft = True
        if self.ziel.startswith(CPU_FUEHLER):
            self.main.regelmaessig(MESSTAKT, self._zwischenmessen)

    async def stoppen(self) -> None:
        if not self._laeuft:
            return  # nie gestartet oder schon gesichert
        self._laeuft = False
        await self.main.sofort_sichern(self._inhalt())

    def _inhalt(self) -> dict[str, Any]:
        return {"verlauf": dict(self._verlauf.stunden)}

    # --- Messen

    def lesen(self) -> dict[str, Any]:
        """Nur den eigenen Fühler messen.

        Schon das Ablesen kann eine Festplatte am Einschlafen hindern. Passt eine
        kurze Kennung auf mehrere Fühler, zählt sie nur, wenn genau einer misst.
        """
        was = f"Fühler {self.zielname(self.ziel)}"
        werte, gruende = [], []
        for f in chips.suchen(self.ziel):
            try:
                werte.append((f, chips.ablesen(f)))
            except chips.KEIN_MESSWERT as fehler:
                gruende.append(fehler)
        if len(werte) == 1:
            self._fuehler, grad = werte[0]
            self.main.stoerung(was, None)
            return {"aktuell": grad}
        self._fuehler = None
        if werte:
            grund = "davon gibt es jetzt mehrere, bitte im Modul neu auswählen"
        else:
            grund = gruende[0] if gruende else "nicht gefunden"
        self.main.stoerung(was, grund)
        return {}

    def nachmessen(self) -> float | None:
        """Den Fühler noch einmal ablesen, ohne ihn neu zu suchen.

        Wird ein Treiber entladen, geht seine Nummer an den nächsten, der sich meldet.
        Ein fremder Fühler wird hier nicht angefasst. Wo der eigene jetzt ist, findet
        lesen() heraus. Nur das merkt sich den Fühler, so kommen sich beide nicht in
        die Quere, wenn sie gleichzeitig laufen.
        """
        f = self._fuehler
        if f is None or chips.ausweis(f.datei) != f.ausweis:
            return None
        try:
            return chips.ablesen(f)
        except chips.KEIN_MESSWERT:
            return None  # das meldet lesen()

    async def _zwischenmessen(self) -> None:
        """CPU-Fühler auch zwischen zwei Abfragen messen."""
        begonnen = time.monotonic()
        try:
            grad = await self.main.im_faden(self.nachmessen)
        except Haengt:
            return  # nicht verdoppeln, die Abfrage meldet das
        if grad is not None:
            self._aufnehmen(grad, begonnen)

    # --- Auswerten

    def daten_bereitstellen(self, gemessen: dict[str, Any] | None) -> Daten:
        """Ohne Messwert fehlt nur „Aktuell“, Min und Max stehen weiter da."""
        grad, zeit = (gemessen or {}).get("aktuell"), time.monotonic()
        if grad is not None:
            self._aufnehmen(grad, zeit)
        mittel = self._mittel(zeit)
        self._proben.clear()
        # Für die nächste Abfrage zählt nur, was von jetzt an beginnt, auch wenn diese
        # hier von Hand kam. Eine Messung, die gerade noch läuft, gehört nicht dazu
        self._abgefragt = zeit

        werte: dict[str, Any] = {}
        attribute: dict[str, dict[str, Any]] = {}
        if grad is not None:
            werte["aktuell"] = grad if mittel is None else mittel
        if tage := self._verlauf.auswerten(time.time()):
            for art in ("max", "min"):
                werte[f"{art}_7_tage"] = tage[art]
                zeitpunkt = self.main.ortszeit(tage[f"{art}_zeit"])
                attribute[f"{art}_7_tage"] = {
                    "zeitpunkt": zeitpunkt.replace(microsecond=0),
                    "stunden_mit_daten": tage["stunden"],
                    "stunden_gesamt": FENSTER_STUNDEN,
                }
        return Daten(werte, attribute)

    def _aufnehmen(self, grad: float, begonnen: float) -> None:
        """Messwert in Verlauf und Mittelwert übernehmen."""
        if not self._laeuft:
            return  # schon abgelöst: überschriebe sonst den Stand des Nachfolgers
        if begonnen > self._abgefragt:
            self._proben.append((begonnen, grad))
        if self._verlauf.neu(grad, time.time()):
            self.main.sichern(self._inhalt, SPEICHERN_NACH)

    def _mittel(self, zeit: float) -> float | None:
        """Mittelwert seit der letzten Abfrage, höchstens über eine Minute.

        Nur CPU-Fühler haben mehr als eine Probe, bei allen anderen ist es der Messwert.
        """
        fenster = min(self.main.intervall, MITTEL_HOECHSTENS)
        werte = [grad for t, grad in self._proben if t > zeit - fenster]
        return round(sum(werte) / len(werte), 1) if werte else None

    # --- Auskunft

    def diagnose(self) -> dict[str, Any]:
        f = self._fuehler
        return {
            "ort": str(f.datei) if f else None,
            "stunden_mit_daten": len(self._verlauf.fenster(time.time())),
            "proben": len(self._proben),
        }

    def ansicht(self) -> list[Element]:
        """Der höchste Wert jeder Stunde. Stunden ohne Daten sind eine Lücke."""
        zeit = time.time()
        jetzt, fenster = int(zeit // 3600), self._verlauf.fenster(zeit)
        punkte = [
            (stunde * 3600, fenster[stunde][2] if stunde in fenster else None)
            for stunde in range(jetzt - FENSTER_STUNDEN + 1, jetzt + 1)
        ]
        return [Diagramm(punkte, "°C", self.main.text("verlauf"))]


MODUL = Temperatur
