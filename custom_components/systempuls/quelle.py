"""Lokale Quelle: liest die Werte direkt aus /proc und /sys.

Nur lesend, ohne Zusatzpakete. Eine spätere Quelle übers Netz (ein zweiter
Server) muss nur dieselben Methoden anbieten: lesen(), nachmessen(), fuehler(),
feste_kennungen(), kann(), ziele(), kann_ziele() und kann_ziel().
Alle Methoden blockieren und gehören in einen eigenen Faden.
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections import Counter
from collections.abc import Callable, Hashable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import partial
from itertools import accumulate
from pathlib import Path
from threading import Lock, Thread
from typing import Any, NamedTuple

from .const import GRAD_MAX, GRAD_MIN

_LOGGER = logging.getLogger(__name__)

MIB = 1024  # /proc/meminfo liefert KiB
MIB_BYTE = 1024 * 1024
SEKTOR = 512  # /proc/diskstats zählt immer in 512 Byte
MINDESTABSTAND = 0.5  # Sekunden; darunter gilt die letzte Rate weiter
FRIST = 10  # Sekunden; so lange wartet ein Dialog auf ein Laufwerk oder einen Fühler
ERNEUT = 300  # Sekunden; hängt es so lange, darf der nächste Dialog es neu versuchen
HELFER = 16  # so viele davon prüft ein Dialog zugleich

# Netzlaufwerke fehlen bewusst: hängt der Server, hinge die Abfrage mit.
DATEISYSTEME = {"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "zfs", "vfat", "exfat"}
DATEISYSTEME |= {"ntfs3", "fuseblk", "bcachefs"}

MODULE = ("ram", "cpu", "temperatur", "datentraeger", "netzwerk", "laufzeit")
MIT_ZIEL = ("temperatur", "datentraeger", "netzwerk")  # lesen nur Angedocktes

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

# Pfade in /sys/devices. Bei NVMe steht der Controller vor "nvme", bei SATA vor "ata"
NVME = re.compile(r"/([^/]+)/nvme/nvme\d+$")
SATA = re.compile(r"(.*/([^/]+)/(ata\d+))/host\d+/target[\d:]+/\d+:([\d:]+)$")

# Spalten in /proc/net/route: Anschluss, Ziel, Gateway, Flags, RefCnt, Use, Metrik,
# Maske. Fehlen hinten welche, gelten diese Werte
ROUTE = ("", "", "00000000", "0001", "0", "0", "0", "00000000")


class Chip(NamedTuple):
    """Ein Ordner mit Temperaturfühlern: ein Chip oder eine Thermalzone."""

    ordner: Path
    name: str
    geraet: str
    kennung: str  # so beginnt sie bei jedem seiner Fühler


class Fuehler(NamedTuple):
    """Ein Temperaturfühler, noch ohne Messwert."""

    kurz: str  # Kennung, solange sie eindeutig ist
    genau: str  # Kennung mit Gerät, z. B. "...@0000:01:00.0"
    geraet: str
    datei: Path
    ausweis: tuple[str, str, str]  # Chip, Gerät, Messkanal: daran erkennt man ihn


class Messung(NamedTuple):
    """Zählerstände eines Laufwerks oder Anschlusses, Grundlage der nächsten Rate."""

    zeit: float
    stand: tuple[int, ...]
    raten: list[float] | None  # daraus berechnet
    geraet: tuple[str | None, ...]  # nur gegen dasselbe Gerät darf man rechnen


def fuehlername(kurz: str, geraet: str = "") -> str:
    """So heißt ein Fühler in der Oberfläche, etwa "nvme · Composite (01:00.0)"."""
    name = kurz.partition(":")[2].replace(":", " · ", 1)
    # Das vordere 0000 steht bei fast jedem PCI-Gerät, auch lspci lässt es weg
    return f"{name} ({geraet.removeprefix('0000:')})" if geraet else name


def _anteil(teil: float, ganzes: float, stellen: int = 1) -> float | None:
    return round(teil / ganzes * 100, stellen) if ganzes else None


def _zahlen(felder: list[str], *stellen: int) -> tuple[int, ...] | None:
    """Die Zahlen an diesen Stellen einer Zeile, None bei einer defekten Zeile.

    So kostet sie nur das, was in ihr steht, und nicht das ganze Modul.
    """
    werte = [felder[i] for i in stellen if i < len(felder)]
    if len(werte) < len(stellen) or not all(w.isdecimal() for w in werte):
        return None
    return tuple(int(w) for w in werte)


# Der letzte Zugriff eines Dialogs je Ort: (Ende seiner Frist, Faden, Ergebnis)
_zugriffe: dict[Hashable, tuple[float, Thread, list[Any]]] = {}
_sperre = Lock()


def _mit_frist[T](ort: Hashable, aufgabe: Callable[[], T], sonst: T) -> T:
    """Ergebnis der Aufgabe oder der Ersatz, wenn sie hängt.

    So geht ein Dialog auch dann auf, wenn ein Laufwerk oder Fühler nie antwortet, etwa
    eine sterbende Platte oder ein Ordner eines Netzlaufwerks, dessen Server weg ist.
    Abbrechen lässt sich so ein Zugriff nicht, er endet erst mit der Störung. Damit sich
    keine ansammeln, wartet der nächste Dialog auf denselben, und das nur, bis dessen
    Frist um ist.
    """
    with _sperre:
        jetzt = time.monotonic()
        ende, faden, ergebnis = _zugriffe.get(ort, (0.0, None, []))
        if faden is None or not faden.is_alive() or jetzt > ende + ERNEUT:
            ende, ergebnis = jetzt + FRIST, []
            faden = Thread(target=lambda: ergebnis.append(aufgabe()), daemon=True)
            faden.start()
            _zugriffe[ort] = (ende, faden, ergebnis)
    faden.join(max(0.0, ende - time.monotonic()))
    return ergebnis[0] if ergebnis else sonst


def _zugleich[K: Hashable, T](
    aufgabe: Callable[[K], T], ziele: Iterable[K]
) -> dict[K, T]:
    """Ergebnis je Ziel. Hängen mehrere, dauert es nicht länger als bei einem."""
    ziele = list(ziele)
    if len(ziele) < 2:
        return {ziel: aufgabe(ziel) for ziel in ziele}  # lohnt keinen eigenen Faden
    with ThreadPoolExecutor(HELFER) as helfer:
        return dict(zip(ziele, helfer.map(aufgabe, ziele), strict=True))


class LokaleQuelle:
    """Der Rechner, auf dem Home Assistant selbst läuft."""

    def __init__(self, wurzel: str = "/") -> None:
        self._w = Path(wurzel)
        self._cpu_vorher: dict[str, tuple[int, int]] = {}
        self._cpu_zeit = 0.0
        self._cpu_last: dict[str, float | None] = {}
        self._zaehler: dict[str, Messung] = {}  # Laufwerk oder Anschluss
        self._start: dict[str, datetime] = {}
        self._gefunden: dict[str, Fuehler] = {}  # zuletzt gelesene Fühler
        self._warum: dict[Path, str] = {}  # Fühler ohne Messwert: woran es liegt
        self._gemeldet: set[tuple[str, ...]] = set()

    # --- öffentliche Schnittstelle -------------------------------------

    def lesen(
        self, module: set[str], ziele: dict[str, set[str]] | None = None
    ) -> dict[str, dict[str, Any]]:
        """Nur die angedockten Module lesen. Ein Fehler trifft nur sein Modul."""
        ergebnis: dict[str, dict[str, Any]] = {}
        for modul in module:
            teil = (modul, *sorted((ziele or {}).get(modul, ())))
            try:
                lies = getattr(self, f"_{modul}")
                if modul in MIT_ZIEL:
                    ergebnis[modul] = lies(set(teil[1:]))
                else:
                    ergebnis[modul] = lies()
            except (OSError, ValueError, LookupError, ArithmeticError) as fehler:
                ergebnis[modul] = {}
                if teil not in self._gemeldet:
                    self._gemeldet.add(teil)
                    _LOGGER.warning("Modul %s nicht lesbar: %s", modul, fehler)
            else:
                if teil in self._gemeldet:
                    self._gemeldet.discard(teil)
                    _LOGGER.info("Modul %s wieder lesbar", modul)
        return ergebnis

    def kann(self, module: Iterable[str] = MODULE) -> dict[str, set[str]]:
        """Welche Werte diese Hardware überhaupt liefert."""
        return _zugleich(self._kann_modul, module)

    def _kann_modul(self, modul: str) -> set[str]:
        if modul == "temperatur":
            return {"aktuell", "max_7_tage", "min_7_tage"} if self.fuehler() else set()
        if modul in MIT_ZIEL:
            return set().union(*self.kann_ziele(modul).values())
        werte = LokaleQuelle(str(self._w)).lesen({modul})[modul]
        kann = {k for k, v in werte.items() if v is not None}
        if "kerne" in kann:
            # brauchen zwei Messungen, sind beim ersten Lesen noch leer
            kann |= {"auslastung", "auslastung_kern"}
        if modul == "laufzeit" and kann:
            kann.add("unsauber_beendet")
        return kann

    def kann_ziele(self, modul: str) -> dict[str, set[str]]:
        """Ziel -> Werte, die es gerade liefert, in der Reihenfolge von ziele()."""
        return _zugleich(partial(self.kann_ziel, modul), self.ziele(modul))

    def kann_ziel(self, modul: str, ziel: str) -> set[str]:
        """Welche Werte genau dieses Laufwerk oder dieser Anschluss liefert."""
        probe = partial(LokaleQuelle(str(self._w)).lesen, {modul}, {modul: {ziel}})
        werte = _mit_frist((self._w, modul, ziel), probe, {modul: {}})[modul]
        kann = {k for k, v in werte.get(ziel, {}).items() if v is not None}
        # Raten brauchen zwei Messungen, sind beim ersten Lesen noch leer
        if "gelesen_gesamt" in kann:
            kann |= {"lesen", "schreiben", "auslastung"}
        if "empfangen_gesamt" in kann:
            kann |= {"empfangen", "senden"}
        if "link" in kann:
            kann |= {"empfangen_prozent", "senden_prozent"}
        return kann

    def ziele(self, modul: str) -> dict[str, str]:
        """Auswählbare Ziele: Kennung -> Name. Das wichtigste steht vorn."""
        try:
            if modul == "datentraeger":
                return self._laufwerke()
            if modul == "netzwerk":
                return self._anschluesse()
        except (OSError, ValueError, IndexError) as fehler:
            _LOGGER.warning("Ziele für %s nicht lesbar: %s", modul, fehler)
        return {}

    def fuehler(self) -> dict[str, dict[str, Any]]:
        """Alle Temperaturfühler mit Messwert: Kennung -> Name und Wert.

        Nur für die Auswahl gedacht, denn das liest jeden Fühler einmal. Wer nicht
        antwortet, fehlt darin und hält die anderen nicht auf.
        """
        chips = _zugleich(self._durchmessen, self._chips())
        alle = [messung for messungen in chips.values() for messung in messungen or ()]
        roh = [(f, grad) for f, _, grad in alle if grad is not None]
        # Wer hängt, zählt hier mit. Sonst bekäme ein gleicher Fühler die kurze Kennung,
        # und die wäre nicht mehr eindeutig, sobald der andere wieder misst
        anzahl = Counter(
            f.kurz for f, haengt, grad in alle if haengt or grad is not None
        )
        stumm = {chip.name for chip, messungen in chips.items() if messungen is None}
        # Der Kernel zeigt jede thermal_zone noch einmal unter hwmon, und
        # x86_pkg_temp ist derselbe Fühler wie "Package" bei coretemp.
        zonen = {f.geraet for f, _ in roh if f.kurz.startswith("thermal:")}
        package = any(f.kurz.startswith("hwmon:coretemp:Package") for f, _ in roh)
        ergebnis = {}
        for f, grad in roh:
            kennung, name, modell = f.kurz, fuehlername(f.kurz), None
            if anzahl[f.kurz] > 1 or f.ausweis[0] in stumm:
                kennung, name = f.genau, fuehlername(f.kurz, f.geraet)
                # Sagt den meisten mehr als die Adresse
                modell = self._text(f.datei.parent / "device/model")
            ergebnis[kennung] = {
                "name": name,
                "modell": modell,
                "wert": grad,
                "genau": f.genau,
                "doppelt": (f.kurz.startswith("hwmon:") and f.geraet in zonen)
                or (package and f.kurz == "thermal:x86_pkg_temp"),
            }
        return ergebnis

    def nachmessen(self, kennungen: Iterable[str]) -> dict[str, float]:
        """Fühler noch einmal ablesen, jeden für sich und ohne sie neu zu suchen.

        Wird ein Treiber entladen, geht seine Nummer an den nächsten, der sich meldet.
        Ein fremder Fühler wird hier nicht angefasst. Wo der eigene jetzt ist, findet
        lesen() heraus. Nur das merkt sich Fühler, so kommen sich beide nicht in die
        Quere, wenn sie gleichzeitig laufen.
        """

        def messen(kennung: str) -> float | None:
            f = self._gefunden.get(kennung)
            if f is None or self._ausweis(f.datei) != f.ausweis:
                return None
            return self._ablesen(f)

        werte = _zugleich(messen, kennungen)
        return {kennung: grad for kennung, grad in werte.items() if grad is not None}

    def kerne(self) -> set[int]:
        """Nummern aller CPU-Kerne, auch der gerade abgeschalteten.

        Leer, wenn sich das nicht sagen lässt.
        """
        ordner = (self._w / "sys/devices/system/cpu").glob("cpu[0-9]*")
        eingebaut = {o.name for o in ordner}
        try:
            laufend = {zeile.partition(" ")[0] for zeile in self._zeilen("proc/stat")}
        except OSError:
            return set()
        namen = eingebaut | laufend if eingebaut else set()
        return {int(n[3:]) for n in namen if re.fullmatch(r"cpu\d+", n)}

    def feste_kennungen(self, kennungen: set[str]) -> dict[str, str]:
        """Kennungen von früher -> die von heute, soweit das Gerät da ist.

        Bis 0.3.8 stand dort, wie Linux das Gerät seit dem letzten Start nennt.
        """
        neu = {}
        for chip in self._chips():
            damals = f"@{os.path.basename(os.path.realpath(chip.ordner / 'device'))}"
            for kennung in kennungen:
                if kennung.startswith(chip.kennung) and kennung.endswith(damals):
                    fest = f"{kennung.removesuffix(damals)}@{chip.geraet}"
                    if fest != kennung:
                        neu[kennung] = fest
        return neu

    # --- Module ---------------------------------------------------------

    def _ram(self) -> dict[str, Any]:
        m: dict[str, int] = {}
        for zeile in self._zeilen("proc/meminfo"):
            name, _, rest = zeile.partition(":")
            if zahlen := _zahlen(rest.split(), 0):
                m[name] = zahlen[0]
        gesamt, frei = m["MemTotal"], m["MemFree"]
        verfuegbar = m["MemAvailable"]
        belegt = gesamt - verfuegbar
        swap, swap_belegt = m.get("SwapTotal", 0), 0
        if swap:
            swap_belegt = swap - m["SwapFree"]
        return {
            "gesamt": round(gesamt / MIB),
            "belegt": round(belegt / MIB),
            "belegt_prozent": _anteil(belegt, gesamt),
            "verfuegbar": round(verfuegbar / MIB),
            "verfuegbar_prozent": _anteil(verfuegbar, gesamt),
            "frei": round(frei / MIB),
            "frei_prozent": _anteil(frei, gesamt),
            "swap_gesamt": round(swap / MIB) if swap else None,
            "swap_belegt": round(swap_belegt / MIB) if swap else None,
            "swap_belegt_prozent": _anteil(swap_belegt, swap),
        }

    def _cpu(self) -> dict[str, Any]:
        jetzt: dict[str, tuple[int, int]] = {}
        for zeile in self._zeilen("proc/stat"):
            if not zeile.startswith("cpu"):
                continue
            name, *zahlen = zeile.split()
            # user nice system idle iowait irq softirq steal; guest steckt in user
            z = [int(x) for x in zahlen[:8]]
            jetzt[name] = (sum(z), z[3] + z[4])

        def last(name: str) -> float | None:
            if name not in self._cpu_vorher or name not in jetzt:
                return None
            gesamt = jetzt[name][0] - self._cpu_vorher[name][0]
            leer = jetzt[name][1] - self._cpu_vorher[name][1]
            if gesamt <= 0:
                return None
            return round(min(100.0, max(0.0, (gesamt - leer) / gesamt * 100)), 1)

        zeit = time.monotonic()
        if not self._cpu_vorher or zeit - self._cpu_zeit >= MINDESTABSTAND:
            self._cpu_last = {n: last(n) for n in jetzt}
            self._cpu_vorher, self._cpu_zeit = jetzt, zeit
        kerne = {int(n[3:]): self._cpu_last.get(n) for n in jetzt if n != "cpu"}
        l1, l5, l15 = self._einzeln("Load", self._load) or (None, None, None)
        takte = [
            int(text) / 1000
            for datei in (self._w / "sys/devices/system/cpu").glob(
                "cpu[0-9]*/cpufreq/scaling_cur_freq"
            )
            if (text := self._text(datei)) and text.isdigit()
        ]
        return {
            "auslastung": self._cpu_last.get("cpu"),
            "auslastung_kern": kerne,
            "load_1": l1,
            "load_5": l5,
            "load_15": l15,
            "load_prozent": None if l1 is None else _anteil(l1, len(kerne)),
            "kerne": len(kerne),
            "takt": round(sum(takte) / len(takte)) if takte else None,
        }

    def _load(self) -> tuple[float, float, float]:
        """Load der letzten 1, 5 und 15 Minuten."""
        l1, l5, l15 = map(float, (self._w / "proc/loadavg").read_text().split()[:3])
        return l1, l5, l15

    def _chips(self) -> list[Chip]:
        """Alle Chips und Thermalzonen. Das hängt nie, es fragt noch keinen Treiber.

        Die Nummern hwmon0, hwmon1 ... können nach einem Neustart wechseln,
        deshalb besteht die Kennung aus dem Namen des Fühlers.
        """
        chips = []
        for muster, kennung in (
            ("hwmon/hwmon*", "hwmon:{}:"),
            ("thermal/thermal_zone*", "thermal:{}"),
        ):
            for ordner in sorted((self._w / "sys/class").glob(muster)):
                name, geraet = self._chip(ordner)
                chips.append(Chip(ordner, name, geraet, kennung.format(name)))
        return chips

    def _fuehler_an(self, chip: Chip) -> list[Fuehler]:
        """Die Fühler eines Chips, ohne sie zu messen.

        Hängt einer davon, hängt ab Linux 6.18 auch das: Der Kernel gibt dann nicht
        einmal mehr die Namen her.
        """
        ordner, chipname, geraet, anfang = chip
        if ordner.name.startswith("thermal_zone"):
            datei = ordner / "temp"
            genau, ausweis = f"{anfang}@{geraet}", (chipname, geraet, datei.name)
            return [Fuehler(anfang, genau, geraet, datei, ausweis)]
        liste = []
        dateien = sorted(ordner.glob("temp*_input"))
        kanaele = [self._kanal(datei) for datei in dateien]
        for datei, kanal in zip(dateien, kanaele, strict=True):
            label = kanal
            if kanaele.count(kanal) > 1:  # manche Chips nennen zwei "Other"
                label = f"{kanal} {datei.name.removesuffix('_input')}"
            kurz, ausweis = f"{anfang}{label}", (chipname, geraet, kanal)
            liste.append(Fuehler(kurz, f"{kurz}@{geraet}", geraet, datei, ausweis))
        return liste

    def _durchmessen(
        self, chip: Chip
    ) -> list[tuple[Fuehler, bool, float | None]] | None:
        """Für Dialoge: je Fühler eines Chips, ob er hängt und was er misst.

        None, wenn schon die Namen hängen.
        """

        def messen(f: Fuehler) -> tuple[bool, float | None]:
            return _mit_frist(
                f.datei, lambda: (False, self._grad(f.datei)), (True, None)
            )

        liste = _mit_frist(chip.ordner, partial(self._fuehler_an, chip), None)
        if liste is None:
            return None
        return [(f, *ergebnis) for f, ergebnis in _zugleich(messen, liste).items()]

    def _suche(self, kennung: str, chips: list[Chip]) -> list[Fuehler]:
        """Fühler, auf die diese Kennung passt.

        Fremde Chips bleiben dabei unberührt. Sonst hielte einer, der hängt, alle auf.
        """
        chips = [chip for chip in chips if kennung.startswith(chip.kennung)]
        genau = [chip for chip in chips if kennung.endswith(f"@{chip.geraet}")]
        return [
            f
            for chip in genau or chips
            for f in self._fuehler_an(chip)
            if kennung in (f.kurz, f.genau)
        ]

    def _chip(self, ordner: Path) -> tuple[str, str]:
        """Name und Gerät eines Chips oder einer Thermalzone."""
        if ordner.name.startswith("thermal_zone"):
            return self._text(ordner / "type") or ordner.name, ordner.name
        link = ordner / "device"
        geraet = self._platz(os.path.realpath(link)) if link.exists() else ""
        return self._text(ordner / "name") or ordner.name, geraet or ordner.name

    def _platz(self, geraet: str) -> str:
        """Woran ein Gerät steckt, etwa "0000:01:00.0" statt "nvme0".

        Linux nummeriert NVMe bei jedem Start danach, welche zuerst fertig ist, und bei
        SATA zählt ein USB-Stick mit. Dieselbe Nummer kann also danach eine andere Platte
        sein. Fest ist die Adresse des Controllers, bei SATA dazu dessen Anschluss.
        """
        if nvme := NVME.search(geraet):
            return nvme[1]
        if sata := SATA.search(geraet):
            ordner, controller, ata, lun = sata.groups()
            if port := self._text(Path(ordner, "ata_port", ata, "port_no")):
                platz = f"{controller}-ata-{port}"
                return platz if lun == "0:0:0" else f"{platz}-{lun}"
        return os.path.basename(geraet)

    def _kanal(self, datei: Path) -> str:
        nr = datei.name.removesuffix("_input")
        return self._text(datei.with_name(f"{nr}_label")) or nr

    def _ausweis(self, datei: Path) -> tuple[str, str, str]:
        """Welcher Fühler jetzt hinter dieser Datei steckt, ohne ihn abzulesen."""
        return (*self._chip(datei.parent), self._kanal(datei))

    def _ablesen(self, f: Fuehler) -> float | None:
        """Messwert. None auch dann, wenn währenddessen ein anderer dorthin kam."""
        grad = self._grad(f.datei)
        return grad if self._ausweis(f.datei) == f.ausweis else None

    def _temperatur(self, ziele: set[str]) -> dict[str, float]:
        """Nur die angedockten Fühler messen.

        Schon das Ablesen kann eine Festplatte am Einschlafen hindern. Passt eine
        kurze Kennung auf mehrere Fühler, zählt sie nur, wenn genau einer misst.
        """
        chips, erg = self._chips(), {}
        for kennung in ziele:
            gefunden = self._suche(kennung, chips)
            werte = [
                (f, grad) for f in gefunden if (grad := self._ablesen(f)) is not None
            ]
            fehler = None
            if len(werte) == 1:
                self._gefunden[kennung], erg[kennung] = werte[0]
            else:
                self._gefunden.pop(kennung, None)
                if werte:
                    fehler = "davon gibt es jetzt mehrere, bitte im Modul neu auswählen"
                elif gefunden:
                    fehler = self._warum.get(gefunden[0].datei, "kein Messwert")
                else:
                    fehler = "nicht gefunden"
            self._gestoert(f"Fühler {fuehlername(*kennung.split('@', 1))}", fehler)
        return erg

    def _einhaengepunkte(self) -> dict[str, tuple[str, str]]:
        """Pfad -> (Gerät, Dateisystem), nur lokale Datenträger, die man dort sieht."""
        punkte: dict[str, tuple[str, str]] = {}
        darueber: set[str] = set()
        text = (self._w / "proc/self/mounts").read_text("utf-8", "replace")
        # Von hinten gelesen, denn spätere Zeilen liegen obenauf
        for zeile in reversed(text.split("\n")):
            felder = zeile.split(" ")
            if len(felder) < 3 or not felder[1].startswith("/"):
                continue  # leer oder defekt
            geraet, pfad, art = felder[:3]
            # Leerzeichen und Ähnliches stehen dort oktal, z. B. \040
            pfad = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), pfad)
            # /a/b ist verdeckt, wenn danach etwas auf /a/b oder /a kam. Ein Zugriff
            # träfe dann das Laufwerk darüber. Die Wurzel zählt nicht dazu, ihre Zeile
            # steht oft erst hinter anderen
            kette = accumulate(pfad.split("/"), "{}/{}".format)
            if art in DATEISYSTEME and darueber.isdisjoint(kette):
                punkte[pfad] = (geraet, art)
            darueber.add(pfad)
        return punkte

    def _laufwerke(self) -> dict[str, str]:
        punkte = self._einhaengepunkte()
        pfade = sorted(punkte, key=lambda p: (p != "/config", p != "/", len(p), p))
        orte: dict[str, list[str]] = {}
        for pfad in pfade:
            orte.setdefault(punkte[pfad][0], []).append(pfad)

        def erster_ordner(geraet: str) -> str | None:
            # Im Container ist dieselbe Platte oft vielfach eingehängt: einmal zeigen
            for pfad in orte[geraet]:
                ordner = self._w / pfad.lstrip("/")
                if _mit_frist(ordner, ordner.is_dir, False):
                    return pfad
            return None

        gezeigt = set(_zugleich(erster_ordner, orte).values())
        return {
            pfad: f"{pfad} ({punkte[pfad][0].removeprefix('/dev/')}, {punkte[pfad][1]})"
            for pfad in pfade
            if pfad in gezeigt
        }

    def _datentraeger(self, ziele: set[str]) -> dict[str, dict[str, Any]]:
        vorher = {pfad: self._zaehler.pop(f"d:{pfad}", None) for pfad in ziele}
        punkte = self._einhaengepunkte()
        platten: dict[str, tuple[int, ...]] = {}
        nummern: dict[str, str] = {}
        # Gehört zu den Zählern: Hängt unten ein Laufwerk, vergehen bis dahin Minuten
        zeit = time.monotonic()
        try:
            for zeile in self._zeilen("proc/diskstats"):
                f = zeile.split()
                if zahlen := _zahlen(f, 5, 9, 12):
                    platten[f[2]] = zahlen
                    nummern[f"{f[0]}:{f[1]}"] = f[2]
        except OSError:
            pass  # Belegung geht auch ohne Durchsatz
        erg = {}
        for pfad in ziele:
            if pfad not in punkte:
                continue  # ausgehängt: Lücke statt Werte des Ordners darunter
            ort = self._w / pfad.lstrip("/")
            try:
                s = os.statvfs(ort)
                nr = os.stat(ort).st_dev
            except OSError as fehler:
                self._gestoert(f"Laufwerk {pfad}", fehler)
                continue
            self._gestoert(f"Laufwerk {pfad}", None)
            belegt = (s.f_blocks - s.f_bfree) * s.f_frsize
            frei = s.f_bavail * s.f_frsize
            anteil = _anteil(belegt, belegt + frei)  # wie df
            w: dict[str, Any] = {
                "gesamt": round(s.f_blocks * s.f_frsize / MIB_BYTE),
                "belegt": round(belegt / MIB_BYTE),
                "belegt_prozent": anteil,
                "frei": round(frei / MIB_BYTE),
                "frei_prozent": None if anteil is None else round(100 - anteil, 1),
            }
            name = os.path.basename(punkte[pfad][0])
            if name not in platten:  # z. B. /dev/mapper/...
                name = nummern.get(f"{os.major(nr)}:{os.minor(nr)}", "")
            if zahlen := platten.get(name):
                gelesen, geschrieben = zahlen[0] * SEKTOR, zahlen[1] * SEKTOR
                stand = (gelesen, geschrieben, zahlen[2])
                geraet = (name, self._laufnummer(name))
                raten = self._rate(f"d:{pfad}", vorher[pfad], geraet, zeit, stand)
                w["gelesen_gesamt"] = round(gelesen / MIB_BYTE)
                w["geschrieben_gesamt"] = round(geschrieben / MIB_BYTE)
                if raten:
                    w["lesen"] = round(raten[0] / MIB_BYTE, 3)
                    w["schreiben"] = round(raten[1] / MIB_BYTE, 3)
                    w["auslastung"] = round(min(100.0, raten[2] / 10), 1)
            erg[pfad] = w
        return erg

    def _laufnummer(self, name: str) -> str | None:
        """Nummer, die jedes Laufwerk beim Anstecken neu bekommt (ab Linux 5.15).

        Ein zweiter USB-Stick heißt oft genauso wie der erste.
        """
        ordner = Path(os.path.realpath(self._w / "sys/class/block" / name))
        return self._text(ordner / "diskseq") or self._text(ordner.parent / "diskseq")

    def _netzdaten(self) -> dict[str, tuple[int, ...]]:
        """Anschluss -> (empfangen, gesendet) in Byte."""
        erg = {}
        for zeile in self._zeilen("proc/net/dev")[2:]:
            name, _, rest = zeile.partition(":")
            if zahlen := _zahlen(rest.split(), 0, 8):
                erg[name.strip()] = zahlen
        return erg

    def _anschluesse(self) -> dict[str, str]:
        namen = {n for n in self._netzdaten() if n != "lo" and not n.startswith("veth")}
        internet = self._standardwege(namen)

        def echt(n: str) -> bool:
            return (self._w / "sys/class/net" / n / "device").exists()

        reihe = sorted(namen, key=lambda n: (n not in internet, not echt(n), n))
        # Führen zwei gleich gut dorthin, wäre die Angabe geraten
        return {n: f"{n} (Internet)" if internet == {n} else n for n in reihe}

    def _standardwege(self, namen: set[str]) -> set[str]:
        """Anschlüsse mit Standardroute. Bei mehreren die, die der Kernel vorzieht."""
        wege: dict[str, int] = {}
        try:
            zeilen = self._zeilen("proc/net/route")[1:]
        except OSError:
            return set()
        for zeile in zeilen:
            f = zeile.split()
            name, ziel, _, flags, _, _, metrik, maske = (*f[:8], *ROUTE[len(f) :])
            # Ein VPN legt gern 0.0.0.0/1 darüber. Das fängt genauso an wie die
            # Standardroute, erst die Maske unterscheidet beide
            standard = ziel == maske == "00000000" and name in namen
            aktiv = flags[-1] in "13579BDF"  # unterstes Bit
            if standard and aktiv and metrik.isdecimal():
                wege[name] = min(int(metrik), wege.get(name, int(metrik)))
        return {name for name, m in wege.items() if m == min(wege.values())}

    def _netzwerk(self, ziele: set[str]) -> dict[str, dict[str, Any]]:
        vorher = {name: self._zaehler.pop(f"n:{name}", None) for name in ziele}
        daten = self._netzdaten()
        zeit = time.monotonic()
        erg = {}
        for name in ziele & set(daten):
            empfangen, gesendet = stand = daten[name]
            w: dict[str, Any] = {
                "empfangen_gesamt": round(empfangen / MIB_BYTE),
                "gesendet_gesamt": round(gesendet / MIB_BYTE),
            }
            ordner = self._w / "sys/class/net" / name
            # virtuelle Karten und getrennte Kabel melden nichts oder -1
            text = self._text(ordner / "speed")
            link = int(text) if text and text.isdigit() and int(text) > 0 else None
            w["link"] = link
            # Neu angelegte Anschlüsse (VPN, USB-Adapter) bekommen eine neue Nummer
            geraet = (self._text(ordner / "ifindex"),)
            if raten := self._rate(f"n:{name}", vorher[name], geraet, zeit, stand):
                for key, rate in zip(("empfangen", "senden"), raten, strict=True):
                    mbit = rate * 8 / 1_000_000
                    w[key] = round(mbit, 3)
                    # Zwei Stellen, denn 1 Mbit/s sind am Gigabit-Anschluss 0,1 %
                    w[f"{key}_prozent"] = _anteil(mbit, link, 2) if link else None
            erg[name] = w
        return erg

    def _laufzeit(self) -> dict[str, Any]:
        rechner = self._einzeln("Laufzeit Rechner", self._uptime)
        ha_start = self._einzeln("Laufzeit HA", self._prozessstart)
        # Beide Uhren direkt nacheinander ablesen. Schon ein paar Millisekunden
        # Unterschied können die Startzeit beim nächsten Neuladen um 1 s verschieben
        seit_boot = time.clock_gettime(time.CLOCK_BOOTTIME)
        boot = datetime.now(UTC) - timedelta(seconds=seit_boot)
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

    def _uptime(self) -> float:
        """So viele Sekunden läuft der Rechner."""
        return float((self._w / "proc/uptime").read_text().split()[0])

    def _prozessstart(self) -> float:
        """So viele Sekunden nach dem Rechner ist Home Assistant gestartet."""
        # Feld 22 (Startzeit in Ticks seit Boot); der Name in () darf Leerzeichen haben
        stat = (self._w / "proc/self/stat").read_text().rpartition(")")[2].split()
        return int(stat[19]) / os.sysconf("SC_CLK_TCK")

    # --- Helfer ---------------------------------------------------------

    def _rate(
        self,
        name: str,
        alt: Messung | None,
        geraet: tuple[str | None, ...],
        zeit: float,
        stand: tuple[int, ...],
    ) -> list[float] | None:
        """Zuwachs je Sekunde seit der Messung davor.

        None beim ersten Mal, nach einer Lücke, nach einem Zählerreset und wenn
        inzwischen ein anderes Gerät dort steckt.
        """
        raten = None
        if alt and alt[-1] == geraet:
            alt_zeit, alt_stand, alt_raten, _ = alt
            zuwachs = [n - a for n, a in zip(stand, alt_stand, strict=True)]
            # Zuerst der Reset: Danach gilt die Rate von davor nicht mehr, auch nicht
            # für eine Doppelabfrage
            if min(zuwachs) >= 0:
                dauer = zeit - alt_zeit
                if dauer < MINDESTABSTAND:
                    self._zaehler[name] = alt  # Doppelabfrage: zu kurz zum Messen
                    return alt_raten
                raten = [z / dauer for z in zuwachs]
        self._zaehler[name] = Messung(zeit, stand, raten, geraet)
        return raten

    def _startzeit(self, name: str, neu: datetime) -> datetime:
        """Startzeit ohne Sekundenzittern; springt nur, wenn die Uhr gestellt wird."""
        neu = neu.replace(microsecond=0)
        alt = self._start.get(name)
        if alt is None or abs(neu - alt) > timedelta(seconds=30):
            self._start[name] = neu
        return self._start[name]

    def _einzeln[T](self, was: str, lies: Callable[[], T]) -> T | None:
        """Ergebnis oder None. So fehlt nur dieser Teil und nicht das ganze Modul."""
        try:
            ergebnis = lies()
        except (OSError, ValueError, LookupError) as fehler:
            self._gestoert(was, fehler)
            return None
        self._gestoert(was, None)
        return ergebnis

    def _gestoert(self, was: str, fehler: Exception | str | None) -> None:
        """Beginn und Ende eines Lesefehlers je einmal ins Log."""
        teil = ("gestoert", was)
        if fehler and teil not in self._gemeldet:
            self._gemeldet.add(teil)
            _LOGGER.warning(
                "%s nicht lesbar, die Werte fehlen so lange: %s",
                was,
                getattr(fehler, "strerror", None) or fehler,
            )
        elif not fehler and teil in self._gemeldet:
            self._gemeldet.discard(teil)
            _LOGGER.info("%s wieder lesbar", was)

    def _zeilen(self, datei: str) -> list[str]:
        """Zeilen einer Tabelle aus /proc. Ungültige Zeichen stören nur ihre Zeile."""
        return (self._w / datei).read_text("utf-8", "replace").splitlines()

    @staticmethod
    def _text(datei: Path) -> str | None:
        try:
            return datei.read_text("utf-8").strip() or None
        except (OSError, UnicodeDecodeError):
            return None

    def _grad(self, datei: Path) -> float | None:
        """Messwert in °C. Gibt es keinen, steht in _warum, woran es liegt."""
        try:
            text = datei.read_text("utf-8", "replace").strip()
        except OSError as fehler:
            self._warum[datei] = fehler.strerror or str(fehler)
            return None
        try:
            grad = int(text) / 1000
        except ValueError:
            grad = None
        # abgeklemmte Fühler melden gern -273 oder über 200
        if grad is None or not GRAD_MIN < grad < GRAD_MAX:
            self._warum[datei] = f"kein brauchbarer Messwert, dort steht {text[:20]!r}"
            return None
        self._warum.pop(datei, None)
        return round(grad, 1)
