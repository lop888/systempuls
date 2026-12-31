"""Seit wann Rechner und Home Assistant laufen und ob es davor geordnet zu Ende ging."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from ...gemeinsam import Daten, Modul, linux

# Bleibt bei einem Neuladen gleich und ist nach jedem HA-Start neu
PROZESS = uuid4().hex


class Laufzeit(Modul):
    """Startzeiten aus /proc, dazu „Unsauber beendet“ aus dem Gespeicherten.

    Solange das Modul läuft, steht dort „sauber: False“, erst beim Stoppen „True“. Wer
    beim nächsten Start noch „False“ vorfindet, weiß: Home Assistant ist abgestürzt,
    oder der Strom war weg.
    """

    def __init__(self, *args: Any, **mehr: Any) -> None:
        super().__init__(*args, **mehr)
        self._start: dict[str, datetime] = {}  # was schon einmal angezeigt wurde
        self._boot: datetime | None = None  # für die Fehlersuche
        self._unsauber = False
        self._neu_geladen = False
        self._eingetragen = False  # im Gespeicherten steht, dass dieses Modul läuft

    @classmethod
    def kann(cls, ziel: str | None = None) -> set[str]:
        kann = super().kann(ziel)
        # Gemerkt statt gemessen. Allein lohnt es das Modul nicht
        return kann | {"unsauber_beendet"} if kann else kann

    # --- Lebenslauf

    async def starten(self) -> None:
        alt = self.main.gespeichert
        merker = [alt[key] for key in ("sauber", "unsauber") if key in alt]
        if not all(isinstance(wert, bool) for wert in merker):
            self.main.unbrauchbar()  # vor dem Sichern, denn das überschreibt es
        self._neu_geladen = alt.get("prozess") == PROZESS
        if self._neu_geladen:
            self._unsauber = alt.get("unsauber") is True  # bleibt bis zum HA-Neustart
        else:
            self._unsauber = alt.get("sauber") is False
        await self._eintragen(sauber=False)
        self._eingetragen = True
        if self._unsauber and not self._neu_geladen:
            self.main.ereignis_melden("unsauber_beendet")

    async def stoppen(self) -> None:
        # Ist schon das Starten gescheitert, bleibt der Befund für den nächsten Versuch
        if self._eingetragen:
            await self._eintragen(sauber=True)
            self._eingetragen = False

    async def _eintragen(self, sauber: bool) -> None:
        await self.main.sofort_sichern(
            {"prozess": PROZESS, "sauber": sauber, "unsauber": self._unsauber}
        )

    # --- Daten

    def lesen(self) -> dict[str, Any]:
        rechner = self._einzeln("Laufzeit Rechner", _uptime)
        ha_start = self._einzeln("Laufzeit HA", _prozessstart)
        # Beide Uhren direkt nacheinander ablesen. Schon ein paar Millisekunden
        # Unterschied können die Startzeit beim nächsten Neuladen um 1 s verschieben
        seit_boot = time.clock_gettime(time.CLOCK_BOOTTIME)
        boot = self._boot = datetime.now(UTC) - timedelta(seconds=seit_boot)
        erg: dict[str, Any] = {}
        if rechner is not None:
            if abs(seit_boot - rechner) < 1:
                rechner = seit_boot  # /proc/uptime rundet auf 10 ms; anders nur in LXC
            start = boot + timedelta(seconds=seit_boot - rechner)
            erg["rechner_start"] = self._startzeit("rechner", start)
            erg["rechner_laufzeit"] = round(rechner / 3600, 1)
        if ha_start is not None:
            start = boot + timedelta(seconds=ha_start)
            erg["ha_start"] = self._startzeit("ha", start)
            erg["ha_laufzeit"] = round((seit_boot - ha_start) / 3600, 1)
        return erg

    def daten_bereitstellen(self, gemessen: dict[str, Any] | None) -> Daten:
        """„Unsauber beendet“ steht auch dann da, wenn gerade nichts zu messen ist."""
        return Daten({**(gemessen or {}), "unsauber_beendet": self._unsauber})

    def _startzeit(self, name: str, neu: datetime) -> datetime:
        """Startzeit ohne Sekundenzittern; springt nur, wenn die Uhr gestellt wird."""
        neu = neu.replace(microsecond=0)
        alt = self._start.get(name)
        if alt is None or abs(neu - alt) > timedelta(seconds=30):
            self._start[name] = neu
        return self._start[name]

    def _einzeln(self, was: str, lies: Callable[[], float]) -> float | None:
        """Ergebnis oder None. So fehlt nur diese Hälfte und nicht das ganze Modul."""
        try:
            ergebnis = lies()
        except (OSError, ValueError, LookupError) as fehler:
            self.main.stoerung(was, fehler)
            return None
        self.main.stoerung(was, None)
        return ergebnis

    # --- Auskunft

    def diagnose(self) -> dict[str, Any]:
        """„boot“ gilt laut Kernel. In LXC ist das der Wirt und nicht der Container."""
        return {
            "boot": self._boot and self._boot.isoformat(timespec="seconds"),
            "nur_neu_geladen": self._neu_geladen,
        }


def _uptime() -> float:
    """So viele Sekunden läuft der Rechner."""
    return float(linux.pfad("/proc/uptime").read_text().split()[0])


def _prozessstart() -> float:
    """So viele Sekunden nach dem Rechner ist Home Assistant gestartet."""
    # Feld 22 (Startzeit in Ticks seit Boot); der Name in () darf Leerzeichen haben
    stat = linux.pfad("/proc/self/stat").read_text().rpartition(")")[2].split()
    return int(stat[19]) / os.sysconf("SC_CLK_TCK")


MODUL = Laufzeit
