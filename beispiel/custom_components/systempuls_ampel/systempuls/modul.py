"""Belastungsampel: Wie sehr ist der Rechner gefordert?

Sie misst nichts selbst. Systempuls bringt ihr die Werte der Module ram und cpu, der höhere
von beiden entscheidet.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Mapping
from typing import Any

from custom_components.systempuls.gemeinsam import (
    Diagramm,
    Element,
    Hinweis,
    Lieferung,
    Modul,
    Pruefpunkt,
    Status,
    Tabelle,
)

QUELLEN = {"ram": "belegt_prozent", "cpu": "auslastung"}  # Modul -> sein Wert
WERTE = ("belastung", "stufe", "rot", "rot_heute")
IN_FOLGE = {"streng": 1, "normal": 2}  # so viele Messungen über der Schwelle sind rot
FARBEN = {"gruen": "gut", "gelb": "warnung", "rot": "fehler"}
STUNDE = 3600


class Ampel(Modul):
    @classmethod
    def kann(cls, ziel: str | None = None) -> set[str]:
        # Die Vorgabe misst einmal. Hier gäbe es dabei nichts, die Werte kommen von anderen
        return set(WERTE)

    # --- Lebenslauf

    def __init__(self, main, ziel=None, einstellungen=None) -> None:
        super().__init__(main, ziel, einstellungen)
        self._quellen: dict[str, float | None] = dict.fromkeys(QUELLEN)
        self._werte: dict[str, Any] = dict.fromkeys(WERTE)
        self._ueber = 0  # Messungen in Folge über der Schwelle für Rot
        self._verlauf: deque[tuple[float, float | None]] = deque(maxlen=1000)
        # Das hier übersteht einen Neustart
        self._tag = ""
        self._rot_heute = 0
        self._zuletzt_rot = 0.0

    async def starten(self) -> None:
        self.main.dienst_anbieten("stand", self._stand)
        if (alt := self.main.gespeichert.get("ampel")) is None:
            return
        try:
            self._tag, self._rot_heute, self._zuletzt_rot = (
                str(alt["tag"]),
                int(alt["rot_heute"]),
                float(alt["zuletzt_rot"]),
            )
        except (TypeError, ValueError, LookupError):
            self.main.unbrauchbar()

    async def stoppen(self) -> None:
        await self.main.sofort_sichern(self._merken())

    async def konfigurieren(self, einstellungen: Mapping[str, Any]) -> bool:
        self.einstellungen = einstellungen
        return True  # gilt ab der nächsten Abfrage, ein Neustart ist nicht nötig

    def _merken(self) -> dict[str, Any]:
        return {
            "ampel": {
                "tag": self._tag,
                "rot_heute": self._rot_heute,
                "zuletzt_rot": self._zuletzt_rot,
            }
        }

    # --- Daten

    async def daten_empfangen(self, lieferung: Lieferung) -> None:
        # Misst das andere Modul gerade nichts oder läuft es nicht mehr, steht hier None
        self._quellen[lieferung.von] = lieferung.werte.get(QUELLEN[lieferung.von])

    async def daten_abfragen(self) -> dict[str, Any]:
        """Hier rechnet die Ampel. Was die anderen gemessen haben, ist dann schon da."""
        jetzt = time.time()
        self._neuer_tag(jetzt)
        belastung = max(
            (wert for wert in self._quellen.values() if wert is not None), default=None
        )
        self._aufschreiben(jetzt, belastung)
        if belastung is None:
            self._ueber = 0
            self._werte = dict.fromkeys(WERTE)
        else:
            stufe = self._bewerten(belastung)
            if stufe == "rot":
                self._ist_rot(jetzt, belastung)
            self._werte = {
                "belastung": belastung,
                "stufe": stufe,
                "rot": stufe == "rot",
                "rot_heute": self._rot_heute,
            }
        return self._werte

    def _neuer_tag(self, jetzt: float) -> None:
        heute = self.main.ortszeit(jetzt).date().isoformat()
        if heute != self._tag:
            self._tag, self._rot_heute = heute, 0

    def _aufschreiben(self, jetzt: float, belastung: float | None) -> None:
        """Für das Diagramm. Wo nichts gemessen wurde, bleibt eine Lücke."""
        if self._verlauf and jetzt - self._verlauf[-1][0] > 3 * self.main.intervall:
            self._verlauf.append((jetzt, None))  # der Rechner hat geschlafen
        self._verlauf.append((jetzt, belastung))
        while self._verlauf[0][0] < jetzt - STUNDE:
            self._verlauf.popleft()

    def _bewerten(self, belastung: float) -> str:
        gelb = self.einstellungen["schwelle_gelb"]
        rot = self.einstellungen["schwelle_rot"]
        self._ueber = self._ueber + 1 if belastung >= rot else 0
        if self._ueber >= IN_FOLGE[self.einstellungen["bewertung"]]:
            return "rot"
        return "gelb" if belastung >= min(gelb, rot) else "gruen"

    def _ist_rot(self, jetzt: float, belastung: float) -> None:
        ruht = 0 <= jetzt - self._zuletzt_rot < self.einstellungen["ruhe"]
        self._zuletzt_rot = jetzt
        if self._werte["rot"] or ruht:
            return  # nicht neu, nur immer noch oder schon wieder
        self._rot_heute += 1
        self.main.sichern(self._merken, 10)
        if self.einstellungen["melden"]:
            self.main.ereignis_melden("rot", belastung=belastung)

    async def _stand(self) -> dict[str, Any]:
        """Dienst für andere Module."""
        return dict(self._werte)

    # --- Auskunft

    def _fehlt(self) -> str:
        return ", ".join(q.upper() for q, wert in self._quellen.items() if wert is None)

    def _schwellen_gut(self) -> bool:
        return self.einstellungen["schwelle_gelb"] < self.einstellungen["schwelle_rot"]

    def status_abfragen(self) -> str | None:
        fehlt = self._fehlt()
        return self.main.text("fehlt", quellen=fehlt) if fehlt else None

    async def selbsttest(self) -> list[Pruefpunkt]:
        punkte = [
            Pruefpunkt(quelle, wert is not None, "" if wert is None else f"{wert:g} %")
            for quelle, wert in self._quellen.items()
        ]
        gut = self._schwellen_gut()
        text = "" if gut else self.main.text("schwellen")
        return [*punkte, Pruefpunkt("schwellen", gut, text)]

    def diagnose(self) -> dict[str, Any]:
        return {
            "quellen": dict(self._quellen),
            "werte": dict(self._werte),
            "messungen_ueber_rot": self._ueber,
            "zuletzt_rot": self._zuletzt_rot,
            "punkte_im_verlauf": len(self._verlauf),
        }

    def ansicht(self) -> list[Element]:
        text = self.main.text
        stufe = self._werte["stufe"]
        teile: list[Element] = [
            Status(text("ampel"), stufe and text(stufe), FARBEN.get(stufe))
        ]
        if fehlt := self._fehlt():
            teile.append(Hinweis(text("fehlt", quellen=fehlt)))
        if not self._schwellen_gut():
            teile.append(Hinweis(text("schwellen")))
        zeilen = [(quelle.upper(), wert) for quelle, wert in self._quellen.items()]
        teile.append(Tabelle((text("quelle"), text("wert")), zeilen, text("quellen")))
        teile.append(Diagramm(list(self._verlauf), "%", text("verlauf")))
        return teile

    async def aktion(self, name: str) -> str | None:
        self._rot_heute = 0
        await self.main.sofort_sichern(self._merken())
        return self.main.text("zurueckgesetzt")


MODUL = Ampel
