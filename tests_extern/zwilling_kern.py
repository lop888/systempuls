"""Zwillingslauf: RAM, CPU, Laufzeit und Board gegen Fassung 0.3.9.

Beide lesen denselben nachgestellten Rechner und dieselbe Uhr. Nach jeder zufälligen
Veränderung muss alles gleich sein: die Werte samt Rundung und Reihenfolge, die Auswahl
in den Dialogen, die Nummern der Kerne und was im Log steht. Zwischendurch wird neu
geladen, neu gestartet und abgestürzt, das prüft „Unsauber beendet“.

    python tests_extern/zwilling_kern.py                  <Projektordner von 0.3.9>
    python tests_extern/zwilling_kern.py /anderer/ordner --schritte 9000 --samen 7
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import logging
import os
import random
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

sys.dont_write_bytecode = True  # die alte Fassung soll bleiben, wie sie ist
PROJEKT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(PROJEKT), str(PROJEKT / "tests")]

from conftest import Rechner

from custom_components.systempuls.gemeinsam import MESSFEHLER, linux
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.board import modul as board
from custom_components.systempuls.module.cpu import modul as cpu
from custom_components.systempuls.module.laufzeit import modul as laufzeit
from custom_components.systempuls.module.ram import modul as ram

NEU = {"ram": ram, "cpu": cpu, "laufzeit": laufzeit}
GIB = 1024 * 1024  # in KiB, wie /proc/meminfo
TICKS = os.sysconf("SC_CLK_TCK")
KEIN_UTF8 = "\udcff"


# --- Beide Fassungen ------------------------------------------------------------------


def lade_039(ordner: Path) -> SimpleNamespace:
    """0.3.9 unter eigenem Namen laden, sonst hießen beide Fassungen gleich."""
    paket = ModuleType("systempuls039")
    paket.__path__ = [str(ordner / "custom_components/systempuls")]
    sys.modules[paket.__name__] = paket
    teile = ("quelle", "coordinator", "board")
    return SimpleNamespace(
        **{t: importlib.import_module(f"{paket.__name__}.{t}") for t in teile}
    )


class Uhr:
    """Eine Uhr für beide. Sie steht, bis der Zwillingslauf sie weiterstellt."""

    CLOCK_BOOTTIME = 7

    def __init__(self) -> None:
        self.jetzt = datetime(2026, 12, 24, 12, tzinfo=UTC)
        self.seit_boot = 400_000.0

    def monotonic(self) -> float:
        return self.seit_boot

    def clock_gettime(self, _: int) -> float:
        return self.seit_boot

    def now(self, _: Any) -> datetime:
        return self.jetzt

    def weiter(self, sekunden: float) -> None:
        self.seit_boot += sekunden
        self.stellen(sekunden)

    def stellen(self, sekunden: float) -> None:
        self.jetzt += timedelta(seconds=sekunden)


class Mitschrift(logging.Handler):
    """Was 0.3.9 ins Log schreibt."""

    def __init__(self) -> None:
        super().__init__()
        self.zeilen: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.zeilen.append(f"{record.levelname} {record.getMessage()}")

    def abholen(self) -> list[str]:
        zeilen, self.zeilen = self.zeilen, []
        return zeilen


class Main(Pruefstand):
    """Schreibt aus dem, was ein Modul meldet, dieselben Sätze wie 0.3.9."""

    def __init__(self, *args: Any, **mehr: Any) -> None:
        super().__init__(*args, **mehr)
        self.log: list[str] = []
        self._kaputt = False

    def stoerung(self, was: str, grund: Exception | str | None) -> None:
        bisher = len(self.stoerungen)
        super().stoerung(was, grund)
        for teil, text in self.stoerungen[bisher:]:
            self.log.append(
                f"WARNING {teil} nicht lesbar, die Werte fehlen so lange: {text}"
                if text
                else f"INFO {teil} wieder lesbar"
            )

    async def messen(self) -> dict[str, Any]:
        try:
            gemessen = await self.block.daten_abfragen()
        except MESSFEHLER as fehler:
            gemessen = None
            if not self._kaputt:
                self.log.append(f"WARNING Modul {self.modul} nicht lesbar: {fehler}")
            self._kaputt = True
        else:
            if self._kaputt:
                self.log.append(f"INFO Modul {self.modul} wieder lesbar")
            self._kaputt = False
        return dict(self.block.daten_bereitstellen(gemessen).werte)

    def abholen(self) -> list[str]:
        zeilen, self.log = self.log, []
        return zeilen

    # Für das Board, in derselben Form wie bei Oberflaeche

    def skript_laden(self, adresse: str) -> None:
        self.anmeldungen.append(("skript", _datei(adresse)))

    def seite_anmelden(
        self, pfad: str, element: str, adresse: str, **mehr: Any
    ) -> None:
        schild = (mehr["titel"], mehr["symbol"], mehr["angaben"]["design"])
        self.anmeldungen.append(("seite", pfad, element, _datei(adresse), *schild))


class Ablage:
    """Eine Speicherdatei von Home Assistant, ohne Platte."""

    def __init__(self, inhalt: Any = None) -> None:
        self.inhalt = inhalt

    async def async_load(self) -> Any:
        return self.inhalt

    async def async_save(self, inhalt: Any) -> None:
        self.inhalt = json.loads(json.dumps(inhalt))


def koordinator_039(alt: SimpleNamespace, gespeichert: Any) -> Any:
    """Der echte Koordinator, nur mit dem, was „Unsauber beendet“ von ihm braucht."""
    niemand = SimpleNamespace(async_on_unload=lambda _: None, entry_id="x")
    k = object.__new__(alt.coordinator.SystempulsCoordinator)
    k.hass = SimpleNamespace(bus=SimpleNamespace(async_listen=lambda *_: None))
    k.config_entry, k.fuehler, k.schnelle = niemand, set(), set()
    k._store, k._rest = Ablage(gespeichert), Ablage()
    k._store.key = k._rest.key = "x"
    k._sauber = k._geplant = k.unsauber = False
    alt.coordinator.beiseite = lambda *_: k._rest
    return k


# --- Der Rechner, der sich verändert --------------------------------------------------


class Welt:
    """Verändert den nachgestellten Rechner. Jede öffentliche Methode ist eine Art."""

    def __init__(self, rechner: Rechner, zufall: random.Random, uhr: Uhr) -> None:
        self.r, self.z, self.uhr = rechner, zufall, uhr
        self.kerne = {nr: [100_000, *([0] * 9)] for nr in range(2)}
        self.ha_start = 3600.0
        self.versatz = 0.0  # so viel jünger als der Rechner ist der Container
        self.speicher = {
            "MemTotal": 8 * GIB,
            "MemFree": GIB,
            "MemAvailable": 6 * GIB,
            "SwapTotal": 0,
            "SwapFree": 0,
        }
        for datei in (self._stat, self._meminfo, self._uptime, self._prozess):
            datei()

    def _schreiben(self, datei: str, text: str) -> None:
        pfad = self.r.datei(datei, "")
        pfad.write_bytes(text.encode("utf-8", "surrogateescape"))

    def _weg(self, datei: str) -> None:
        (self.r.wurzel / datei).unlink(missing_ok=True)

    def _stat(self, defekt: Callable[[list[str]], list[str]] = list) -> None:
        summe = [sum(spalte) for spalte in zip(*self.kerne.values(), strict=True)]
        zeilen = [f"cpu  {' '.join(map(str, summe))}"] if summe else []
        zeilen += [f"cpu{nr} {' '.join(map(str, x))}" for nr, x in self.kerne.items()]
        zeilen += ["intr 5 0 0", "ctxt 99", "btime 1", "procs_running 1"]
        self._schreiben("proc/stat", "\n".join(defekt(zeilen)) + "\n")

    def _meminfo(self, defekt: Callable[[list[str]], list[str]] = list) -> None:
        zeilen = [f"{name}:   {wert} kB" for name, wert in self.speicher.items()]
        zeilen += ["Buffers:  5 kB", "HugePages_Total: 0"]
        self._schreiben("proc/meminfo", "\n".join(defekt(zeilen)) + "\n")

    def _uptime(self) -> None:
        text = f"{self.uhr.seit_boot - self.versatz:.2f} 1.0\n"
        self._schreiben("proc/uptime", text)

    def _prozess(self, name: str = "(python3)") -> None:
        felder = ["S", *["0"] * 18, str(int(self.ha_start * TICKS)), *["0"] * 10]
        self._schreiben("proc/self/stat", f"4711 {name} {' '.join(felder)}\n")

    # Zeit

    def zeit_vergeht(self) -> None:
        self.uhr.weiter(self.z.choice((0, 0.2, 0.49, 0.5, 2, 30, 30, 60, 3600, 90_000)))
        if self.z.random() < 0.9:  # sonst steht die Datei still
            self._uptime()

    def uhr_wird_gestellt(self) -> None:
        self.uhr.stellen(self.z.choice((-3600, -31, -30, -5, 0.7, 5, 30, 31, 86_400)))

    def container(self) -> None:
        self.versatz = self.z.choice((0, 0, 0.5, 0.99, 1, 1.01, 7200))
        self._uptime()

    # CPU

    def cpu_arbeitet(self) -> None:
        for zaehler in self.kerne.values():
            for spalte in self.z.sample(range(10), self.z.randint(0, 5)):
                zaehler[spalte] += self.z.choice((0, 1, 7, 50, 1000, 30_000))
        self._stat()

    def cpu_zaehler_springen(self) -> None:
        wie_viele = self.z.choice((1, len(self.kerne)))
        for zaehler in self.z.sample([*self.kerne.values()], wie_viele):
            zaehler[:] = [self.z.randint(0, 500) for _ in zaehler]
        self._stat()

    def kern_kommt_oder_geht(self) -> None:
        nr = self.z.randint(0, 11)
        if self.kerne.pop(nr, None) is None or not self.kerne:
            self.kerne[nr] = [self.z.randint(0, 9000) for _ in range(10)]
        self.kerne = dict(sorted(self.kerne.items()))
        self._stat()

    def kerne_eingebaut(self) -> None:
        self.r.eingebaut(self.z.choice((0, 1, 2, 4, 12)))
        if self.z.random() < 0.5:
            self._schreiben("sys/devices/system/cpu/cpuidle/current_driver", "x")

    def stat_defekt(self) -> None:
        zeile = self.z.choice(
            (
                "cpu1",
                "cpu1 1 2 3",
                "cpu1 1 2 3 4",
                "cpu1 1 2 3 4 5",
                "cpu1 1 0 0 x 0",
                "cpu1 1 0 0 -7 0 1 1 1",
                "cpux 1 0 0 1 0",
                "cpu01 5 0 0 5 0",
                "cpu 5 5 5 5 5 5 5 5",
                f"cpu3 1 2 3 4 5 6 {KEIN_UTF8}",
                f"x {KEIN_UTF8}",
                "Name:",
                "",
            )
        )
        self._stat(lambda zeilen: self._einbauen(zeilen, zeile))

    def _einbauen(self, zeilen: list[str], neu: str) -> list[str]:
        """Eine Zeile irgendwo einschieben, ersetzen oder nur eine weglassen."""
        stelle, art = self.z.randrange(len(zeilen)), self.z.random()
        ende = stelle + (art < 0.6)
        return [*zeilen[:stelle], *([neu] if art < 0.8 else []), *zeilen[ende:]]

    def stat_fehlt(self) -> None:
        self._weg("proc/stat")

    def load(self) -> None:
        werte = [f"{self.z.uniform(0, 9):.2f}" for _ in range(3)]
        self._schreiben("proc/loadavg", f"{' '.join(werte)} 1/200 999\n")

    def load_defekt(self) -> None:
        texte = ("", "0.5 0.4", "a b c", f"0.5 0.4 {KEIN_UTF8}", "nan inf 1", "0 0 0")
        self._schreiben("proc/loadavg", self.z.choice(texte))
        if self.z.random() < 0.3:
            self._weg("proc/loadavg")

    def takt(self) -> None:
        datei = "sys/devices/system/cpu/cpu{}/cpufreq/scaling_cur_freq"
        for nr in range(self.z.randint(0, 4)):
            zahl = str(self.z.randint(400_000, 5_000_000))
            texte = (zahl, zahl, zahl, "<unknown>", "", "-5", "1.5", KEIN_UTF8, "²")
            self._schreiben(datei.format(nr), f"{self.z.choice(texte)}\n")
        if self.z.random() < 0.3:
            self._weg(datei.format(self.z.randint(0, 3)))

    # RAM

    def ram(self) -> None:
        krumm = self.z.randint(1, 64 * GIB)
        gesamt = self.z.choice((8 * GIB, krumm, krumm, self.z.randint(1, 4000), 0))
        frei = self.z.randint(0, gesamt)
        swap = self.z.choice((0, 0, 2 * GIB, krumm, self.z.randint(1, 4000)))
        self.speicher |= {
            "MemTotal": gesamt,
            "MemFree": frei,
            "MemAvailable": self.z.randint(frei, gesamt + self.z.choice((0, 0, 99))),
            "SwapTotal": swap,
            "SwapFree": self.z.randint(0, swap),
        }
        self._meminfo()

    def ram_defekt(self) -> None:
        name = self.z.choice([*self.speicher])
        zeilen = (
            "{}: ? kB",
            "{}:",
            "{} 5 kB",
            "{}: -5 kB",
            "{}: 5",
            "{}: ² kB",
            "Name:",
        )
        zeile = self.z.choice((*zeilen, "", f"x {KEIN_UTF8}", f"{{}}: 7 {KEIN_UTF8}"))
        self._meminfo(lambda alle: self._einbauen(alle, zeile.format(name)))

    def ram_fehlt(self) -> None:
        self._weg("proc/meminfo")

    # Laufzeit

    def laufzeit_heil(self) -> None:
        self._uptime()
        self._prozess()

    def uptime_defekt(self) -> None:
        texte = (
            "",
            "unlesbar 1 2",
            "nan 1",
            "inf 1",
            "1e300 1",
            "-5 1",
            KEIN_UTF8,
            "0 0",
        )
        self._schreiben("proc/uptime", self.z.choice(texte))
        if self.z.random() < 0.3:
            self._weg("proc/uptime")

    def prozess_defekt(self) -> None:
        texte = ("", "unlesbar 1 2", "1 (x) S 0", f"1 (x) S {'0 ' * 18}x", KEIN_UTF8)
        self._schreiben("proc/self/stat", self.z.choice(texte))
        if self.z.random() < 0.3:
            self._weg("proc/self/stat")

    def prozess_neu(self) -> None:
        self.ha_start = self.uhr.seit_boot - self.z.choice((0, 5, 3600, 90_000))
        self._prozess()

    def prozess_heisst_anders(self) -> None:
        self._prozess(self.z.choice(("(python3 -m hass)", "(a) b (c)", "()", "((")))

    def heil(self) -> None:
        """Damit nicht irgendwann alles auf Dauer defekt ist."""
        self._stat()
        self._meminfo()
        self.laufzeit_heil()
        self.load()

    def arten(self) -> list[Callable[[], None]]:
        namen = [n for n in vars(Welt) if not n.startswith("_") and n != "arten"]
        haeufig = ["cpu_arbeitet", "zeit_vergeht", "ram", "heil"]
        return [getattr(self, name) for name in [*namen, *haeufig * 3]]


# --- Vergleichen ----------------------------------------------------------------------


class Zwilling:
    """Beide Fassungen nebeneinander und alles, worin sie sich unterscheiden."""

    def __init__(self, alt: SimpleNamespace, welt: Welt) -> None:
        self.alt, self.welt, self.z = alt, welt, welt.z
        self.abweichungen: list[str] = []
        self.gesehen: Counter[str] = Counter()
        self.schritt = 0
        self.mitschrift = Mitschrift()
        logger = logging.getLogger(alt.quelle.__name__)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.addHandler(self.mitschrift)
        logging.getLogger(alt.coordinator.__name__).disabled = True
        self.prozess = 0

    def gleich(self, was: str, alt: Any, neu: Any) -> None:
        # repr statt ==, damit auch 25 und 25.0 und die Reihenfolge zählen
        if repr(alt) != repr(neu):
            self.abweichungen.append(
                f"Schritt {self.schritt}, {was}:\n  0.3.9 {alt!r}\n  neu   {neu!r}"
            )

    async def starten(self, inhalt: Any = None) -> None:
        """Beide neu anlegen, mit demselben Gespeicherten."""
        self.quelle = self.alt.quelle.LokaleQuelle(str(self.welt.r.wurzel))
        self.k = koordinator_039(self.alt, inhalt)
        await self.k._async_setup()
        self.neu = {
            name: Main(modul.MODUL, gespeichert=inhalt if name == "laufzeit" else None)
            for name, modul in NEU.items()
        }
        for main in self.neu.values():
            await main.starten()
        stand = self.neu["laufzeit"]
        self.gleich("Unsauber beendet", self.k.unsauber, stand.block._unsauber)
        self.gleich("beiseitegelegt", self.k._rest.inhalt is not None, stand.aufgehoben)
        erster = (inhalt or {}).get("prozess") != laufzeit.PROZESS
        ereignis = [("unsauber_beendet", {})] if self.k.unsauber and erster else []
        self.gleich("Ereignis", ereignis, stand.ereignisse)
        self.speicher_vergleichen()

    def speicher_vergleichen(self) -> None:
        alt = {k: v for k, v in self.k._store.inhalt.items() if k != "verlauf"}
        neu = {k: self.neu["laufzeit"].gespeichert.get(k) for k in alt}
        self.gleich("Gespeichertes", alt, neu)

    async def stoppen(self) -> None:
        await self.k.abschliessen()
        for main in self.neu.values():
            await main.stoppen()
        self.speicher_vergleichen()

    async def neustart(self) -> None:
        """Neu geladen, neu gestartet oder abgestürzt, auch mit beschädigter Datei."""
        art = self.z.choice(("neu geladen", "neu gestartet", "abgestürzt"))
        if art != "abgestürzt":
            await self.stoppen()
        inhalt = dict(self.k._store.inhalt)
        if self.z.random() < 0.5:
            key = self.z.choice(("prozess", "sauber", "unsauber"))
            inhalt[key] = self.z.choice((0, 1, "ja", None, [], True, False))
            if self.z.random() < 0.3:
                del inhalt[key]
            self.gesehen["Speicherdatei verändert"] += 1
        if art != "neu geladen":
            self.prozess += 1
            kennung = f"prozess {self.prozess}"
            self.alt.coordinator.PROZESS = laufzeit.PROZESS = kennung
        self.gesehen[art] += 1
        await self.starten(inhalt)

    async def vergleichen(self) -> None:
        self.mitschrift.abholen()
        for name, modul in NEU.items():
            alt = self.quelle.lesen({name})[name]
            if name == "laufzeit":
                alt["unsauber_beendet"] = self.k.unsauber
            neu = await self.neu[name].messen()
            self.gleich(f"Werte von {name}", alt, neu)
            log = self.mitschrift.abholen()
            self.gleich(f"Log von {name}", log, self.neu[name].abholen())
            kann = self.quelle.kann((name,))[name]
            self.gleich(f"Auswahl von {name}", sorted(kann), sorted(modul.MODUL.kann()))
            self._merken(name, alt, log)
            # Dabei schweigt die neue Fassung, siehe Probe.stoerung
            nur_039 = self.mitschrift.abholen()
            self.gesehen["Zeilen im Log von 0.3.9 durch Dialoge"] += len(nur_039)
        kerne = cpu.Cpu.teile("auslastung_kern")
        self.gleich("Kerne", sorted(self.quelle.kerne()), sorted(kerne))

    def _merken(self, name: str, werte: dict[str, Any], log: list[str]) -> None:
        """Damit am Ende zu sehen ist, dass die Fälle auch wirklich vorkamen."""
        self.gesehen["Zeilen im Log"] += len(log)
        self.gesehen[f"{name} fehlt ganz"] += len(werte) < 2
        if name == "cpu" and werte:
            self.gesehen["ohne Load"] += werte["load_1"] is None
            self.gesehen["mit Takt"] += werte["takt"] is not None
            self.gesehen["mit Auslastung"] += werte["auslastung"] is not None
        if name == "ram" and werte:
            self.gesehen["mit Swap"] += werte["swap_gesamt"] is not None
        if name == "laufzeit":
            self.gesehen["Laufzeit nur halb"] += len(werte) == 3
            self.gesehen["unsauber beendet"] += werte["unsauber_beendet"]


class Oberflaeche:
    """So viel von Home Assistant, wie 0.3.9 zum Anmelden des Boards braucht."""

    def __init__(self) -> None:
        self.angemeldet: list[tuple[str, ...]] = []
        self.config = SimpleNamespace(components={"frontend"})
        self.data: dict[Any, Any] = {}
        self.http = self

    async def async_register_static_paths(self, _: Any) -> None:
        pass

    def add_extra_js_url(self, _: Any, url: str) -> None:
        self.angemeldet.append(("skript", _datei(url)))

    def async_register_built_in_panel(self, _: Any, art: str, **mehr: Any) -> None:
        eigen = mehr["config"]["_panel_custom"]
        ort = (mehr["frontend_url_path"], eigen["name"], _datei(eigen["module_url"]))
        schild = (mehr["sidebar_title"], mehr["sidebar_icon"], mehr["config"]["design"])
        self.angemeldet.append(("seite", *ort, *schild))


def _datei(adresse: str) -> str:
    """Ohne Ordner und Versionsangabe, beides ist jetzt Sache des Main."""
    return adresse.partition("?")[0].rpartition("/")[2]


async def board_vergleichen(alt: SimpleNamespace, zwilling: Zwilling) -> None:
    """Je Einstellung: was 0.3.9 bei Home Assistant anmeldet und das Modul beim Main."""

    async def integration(*_: Any) -> SimpleNamespace:
        return SimpleNamespace(version="0.3.9")

    alt.board.async_get_integration = integration
    datei = Path(board.__file__).with_name("modul.json")
    (einstellung,) = json.loads(datei.read_text("utf-8"))["einstellungen"]
    for wahl in (*einstellung["optionen"], "gibt es nicht"):
        alt.board.frontend = hass = Oberflaeche()
        await alt.board.async_zeigen(hass, wahl)
        stand = Main(board.Board, einstellungen={"board": wahl})
        await stand.starten()
        zwilling.gleich(f"Board auf „{wahl}“", hass.angemeldet, stand.anmeldungen)
        zwilling.gesehen["Einstellungen des Boards"] += 1


async def laufen(alt: SimpleNamespace, schritte: int, samen: int) -> Zwilling:
    zufall, uhr = random.Random(samen), Uhr()
    alt.quelle.time = cpu.time = laufzeit.time = uhr
    alt.quelle.datetime = laufzeit.datetime = uhr
    alt.coordinator.PROZESS = laufzeit.PROZESS
    with tempfile.TemporaryDirectory() as ordner:
        rechner = Rechner(Path(ordner) / "rechner")
        linux.WURZEL = rechner.wurzel
        zwilling = Zwilling(alt, Welt(rechner, zufall, uhr))
        arten = zwilling.welt.arten()
        await zwilling.starten()
        await zwilling.vergleichen()
        for zwilling.schritt in range(1, schritte + 1):
            for aendern in zufall.choices(arten, k=zufall.choice((1, 1, 2, 4))):
                aendern()
                zwilling.gesehen["Veränderungen"] += 1
            if zufall.random() < 0.1:
                await zwilling.neustart()
            await zwilling.vergleichen()
            if len(zwilling.abweichungen) > 9:
                break
        await board_vergleichen(alt, zwilling)
    return zwilling


def main() -> int:
    frage = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    frage.add_argument("basis", type=Path)
    frage.add_argument("--schritte", default=3000, type=int)
    frage.add_argument("--samen", default=39, type=int, help="Startzahl des Zufalls")
    wahl = frage.parse_args()
    zwilling = asyncio.run(laufen(lade_039(wahl.basis), wahl.schritte, wahl.samen))
    for text in zwilling.abweichungen:
        print(text)
    for was, anzahl in sorted(zwilling.gesehen.items()):
        print(f"  {anzahl:6} {was}")
    print(f"{zwilling.schritt} Schritte, {len(zwilling.abweichungen)} Abweichungen")
    return bool(zwilling.abweichungen)


if __name__ == "__main__":
    sys.exit(main())
