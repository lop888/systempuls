"""Zwillingslauf: Datenträger und Netzwerk gegen Fassung 0.3.9.

Beide lesen denselben nachgestellten Rechner, dem ständig etwas zustößt: Zähler laufen
weiter oder springen zurück, Laufwerke und Anschlüsse kommen und gehen, Dateien fehlen,
Zeilen sind defekt. Nach jedem Schritt müssen Messwerte, Auswahl, wählbare Werte und
Meldungen gleich sein. Mit derselben Startzahl läuft es immer gleich ab.

    python tests_extern/zwilling_laufwerke_netz.py <Projektordner von 0.3.9>
        [--schritte 3000] [--startzahl 1]

Laufwerke, die gar nicht mehr antworten, kommen hier nicht vor. Die prüfen die Tests.
"""

from __future__ import annotations

import argparse
import errno
import importlib
import json
import logging
import os
import random
import shutil
import sys
import tempfile
import time
import types
from collections import Counter
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True  # der Ordner von 0.3.9 bleibt, wie er ist
BAUM = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BAUM), str(BAUM / "tests")]

from conftest import Rechner

from custom_components.systempuls.gemeinsam import MESSFEHLER, Modul, linux
from custom_components.systempuls.gemeinsam.frist import zugleich
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.datentraeger import modul as datentraeger
from custom_components.systempuls.module.netzwerk import modul as netzwerk

MODULE = {"datentraeger": datentraeger.MODUL, "netzwerk": netzwerk.MODUL}

# Name in /proc/diskstats -> (Gerätenummer, wie es in /proc/self/mounts heißt)
PLATTEN = {
    "sda8": ((8, 8), "/dev/sda8"),
    "sdb1": ((8, 17), "/dev/sdb1"),
    "sdc": ((8, 32), "/dev/sdc"),
    "nvme0n1p2": ((259, 2), "/dev/nvme0n1p2"),
    "dm-3": ((253, 3), "/dev/mapper/vg-daten"),
}
# Dazu ein Name, der nicht in /proc/diskstats steht, und ZFS, das dort nie vorkommt
NUMMERN = {geraet: nummer for nummer, geraet in PLATTEN.values()}
NUMMERN |= {"/dev/root": (8, 32), "tank/daten": (0, 45)}
ARTEN = ("ext4", "ext4", "xfs", "btrfs", "vfat", "squashfs")
KEINE_PLATTE = (("//nas/x", "cifs"), ("systemd-1", "autofs"), ("overlay", "overlay"))
PFADE = (
    *("/", "/config", "/ssl", "/media", "/media/usb", "/media/nas/a", "/etc/hosts"),
    *("/media/Müllers Platte", "/media/a\\b", "/media/c\u2028d", "/media/e\x85f"),
    *("/media/usb2", "/media/nas", "/share", "/media/g\u00a0h"),
)
NETZE = ("end0", "wlan0", "tun0", "lo", "veth1", "docker0", "enx00e04c680001")
ANGEDOCKT = {
    "datentraeger": (*PFADE[:9], "/gibt/es/nicht"),
    "netzwerk": (*NETZE[:5], "abgezogen0"),
}

TABELLEN = ("proc/self/mounts", "proc/diskstats", "proc/net/dev", "proc/net/route")
SCHAEDEN = ("fehlt", "Ordner", "leer", "abgeschnitten", *("Zeichen", "Zeilen") * 2)
ZEICHEN = (b"\xff", b"\xc2\xb2", b"x", b"-", b" ", b"\n", b"")
ZEILEN = (
    *("", "x", "8 2", "Name:", "nas  cifs rw 0 0", "a /b", "8 8 sda8", "end0:", "\t"),
    *("8 8 sda8 1 0 -5 5 1 0 9 5 0 9 10", "8 8 sda8 1 0 1 5 1 0 ² 5 0 9 10"),
    *("end0: 5 1 0 0", "end0: 5 1 0 0 0 0 0 0 -5 1", "end0 00000000", "\udcff 1 2"),
    *("wlan0\t00000000\t0\t0003\t0\t0\tx\t00000000", "/dev/sdz /config"),
)
# Was in kleinen Dateien aus /sys stehen kann. None: Es gibt sie nicht
TEMPO = ("1000", "1000", "100", "2500", "-1", "0", "", "?", "²", "\udcff", None)
LAUFNUMMER = ("7", "7", "8", "", None)
# Spalten einer Route. Meist geht es um denselben Weg, damit sich oft zwei streiten
ROUTEN = (
    (*NETZE[:3] * 3, "veth1", "*", "ppp0"),
    (*("0.0.0.0/0",) * 4, "0.0.0.0/1", "10.0.0.0/8"),
    ("0", "50", "100", "100", "600", "x"),
    (*("0003",) * 4, "0001", "0002", "0201"),
)
FEHLER = (errno.EIO, errno.ESTALE, errno.EACCES, errno.ENODEV)
PAUSEN = (0, 0.1, 0.3, 0.49, 0.5, 0.51, 1, 5, 10, 30, 30, 30, 3600)


class Welt:
    """Der nachgestellte Rechner und was ihm zustößt."""

    def __init__(self, wurzel: Path, zufall: random.Random) -> None:
        self.wurzel, self.zufall, self.rechner = wurzel, zufall, Rechner(wurzel)
        self.uhr = 1000.0
        self.platten = {name: [2048, 4096, 1000] for name in PLATTEN}
        self.laufnummern: dict[str, str | None] = dict.fromkeys(PLATTEN, "7")
        self.netze: dict[str, dict[str, Any]] = {}
        self.routen = ["end0 0.0.0.0/0 100", "end0 10.0.0.0/8 100"]
        self.voll = {pfad: self._belegung() for pfad in PFADE}
        self.passiert: Counter[str] = Counter()
        for pfad in PFADE[1:]:
            (wurzel / pfad[1:]).mkdir(parents=True, exist_ok=True)
        (wurzel / "etc/hosts").rmdir()
        self.rechner.datei("etc/hosts", "So hängt Docker einzelne Dateien ein.\n")
        self.aufraeumen()
        # Belegung, Gerätenummern und Uhrzeit kommen für beide Fassungen von hier
        self._stat = os.stat
        os.stat, os.statvfs, time.monotonic = self.stat, self.statvfs, lambda: self.uhr

    # --- Was der Kernel antwortet

    def _pfad(self, ort: Any) -> str | None:
        """Pfad auf dem nachgestellten Rechner, None außerhalb."""
        if not isinstance(ort, Path) or not ort.is_relative_to(self.wurzel):
            return None
        return f"/{ort.relative_to(self.wurzel).as_posix()}".removesuffix(".")

    def statvfs(self, ort: Any) -> os.statvfs_result:
        pfad = self._pfad(ort)
        self.uhr += self.langsam.get(pfad, 0)
        if nummer := self.fehler.get(pfad):
            raise OSError(nummer, os.strerror(nummer))
        bloecke, frei, zu_haben, groesse = self.voll[pfad]
        werte = (groesse, groesse, bloecke, frei, zu_haben, 0, 0, 0, 0, 255)
        return os.statvfs_result(werte)

    def stat(self, ort: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        echt, pfad = self._stat(ort, *args, **kwargs), self._pfad(ort)
        if pfad not in PFADE:
            return echt
        if pfad in self.weg:
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT))
        geraet, _, art = next((m for m in self.mounts[::-1] if m[1] == pfad), [""] * 3)
        # btrfs vergibt eigene Nummern, die in keiner Tabelle stehen
        nummer = (0, 46) if art == "btrfs" else NUMMERN.get(geraet, (0, 47))
        return os.stat_result([*echt[:2], os.makedev(*nummer), *echt[3:10]])

    # --- Was in den Dateien steht

    def schreiben(self) -> None:
        for tabelle in TABELLEN:
            shutil.rmtree(self.wurzel / tabelle, ignore_errors=True)
        oktal = str.maketrans({" ": "\\040", "\\": "\\134"})
        mounts = [f"{g} {p.translate(oktal)} {a} rw 0 0\n" for g, p, a in self.mounts]
        self.rechner.datei("proc/self/mounts", "".join(mounts))
        diskstats = [
            "{:4} {:3} {} 1 0 {} 5 1 0 {} 5 0 {} 10 0 0\n".format(
                *PLATTEN[name][0], name, *zaehler
            )
            for name, zaehler in self.platten.items()
        ]
        self.rechner.datei("proc/diskstats", "".join(diskstats))
        anschluesse = [
            f"{name:>6}: {n['rx']} 1 0 0 0 0 0 0 {n['tx']} 1 0 0 0 0 0 0\n"
            for name, n in self.netze.items()
        ]
        kopf = "Inter-|   Receive | Transmit\n face |bytes\n"
        self.rechner.datei("proc/net/dev", kopf + "".join(anschluesse))
        self.rechner.routen(*self.routen)
        for tabelle, schaden in self.kaputt.items():
            self._beschaedigen(self.wurzel / tabelle, schaden)
        self._sys()

    def _sys(self) -> None:
        shutil.rmtree(self.wurzel / "sys", ignore_errors=True)
        for name, n in self.netze.items():
            self._klein(f"sys/class/net/{name}/speed", n["tempo"])
            self._klein(f"sys/class/net/{name}/ifindex", n["nummer"])
            if n["echt"]:
                (self.wurzel / f"sys/class/net/{name}/device").mkdir(parents=True)
        (self.wurzel / "sys/class/block").mkdir(parents=True)
        for name, nummer in self.laufnummern.items():
            # Bei einer Partition steht sie nur eine Ebene höher, beim ganzen Laufwerk
            laufwerk = self.wurzel / f"sys/devices/{name[:3]}"
            innen = laufwerk if name in ("sdc", "dm-3") else laufwerk / name
            innen.mkdir(parents=True)
            self._klein(f"sys/devices/{name[:3]}/diskseq", nummer)
            (self.wurzel / "sys/class/block" / name).symlink_to(innen)

    def _klein(self, datei: str, text: str | None) -> None:
        if text is not None:
            inhalt = f"{text}\n".encode("utf-8", "surrogateescape")
            self.rechner.datei(datei, "").write_bytes(inhalt)

    def _beschaedigen(self, tabelle: Path, schaden: str) -> None:
        z, inhalt = self.zufall, tabelle.read_bytes()
        if schaden in ("fehlt", "Ordner"):
            tabelle.unlink()
            if schaden == "Ordner":  # gibt beim Lesen einen anderen Fehler
                tabelle.mkdir()
            return
        stelle = z.randrange(len(inhalt) + 1)
        if schaden == "leer":
            inhalt = b""
        elif schaden == "abgeschnitten":
            inhalt = inhalt[:stelle]
        elif schaden == "Zeichen":
            inhalt = inhalt[:stelle] + z.choice(ZEICHEN) + inhalt[stelle + 1 :]
        else:  # Zeilen einschieben oder ersetzen
            zeilen = inhalt.split(b"\n")
            for _ in range(z.randint(1, 3)):
                stelle = z.randrange(len(zeilen) + 1)
                zeile = z.choice(ZEILEN).encode("utf-8", "surrogateescape")
                zeilen[stelle : stelle + z.randint(0, 1)] = [zeile]
            inhalt = b"\n".join(zeilen)
        tabelle.write_bytes(inhalt)

    # --- Was passieren kann

    def _belegung(self) -> tuple[int, int, int, int]:
        """Blöcke, davon frei, davon zu haben, Blockgröße. Manchmal ist alles 0."""
        z = self.zufall
        bloecke = z.choice((0, 100, z.randrange(10**9), z.randrange(10**9)))
        frei = z.randint(0, bloecke)
        return bloecke, frei, z.randint(0, frei), z.choice((512, 4096))

    def _anschluss(self) -> dict[str, Any]:
        z = self.zufall
        return {
            "rx": z.randrange(10**11),
            "tx": z.randrange(10**11),
            "tempo": z.choice(TEMPO),
            "nummer": z.choice((None, *map(str, range(1, 20)))),
            "echt": z.random() < 0.5,
        }

    def _eingehaengt(self, pfad: str) -> tuple[str, str, str]:
        geraet, art = self.zufall.choice(list(NUMMERN)), self.zufall.choice(ARTEN)
        return geraet, pfad, "zfs" if geraet == "tank/daten" else art

    def aufraeumen(self) -> None:
        """Wieder ein gewöhnlicher Rechner, sonst läge bald alles übereinander."""
        self.kaputt: dict[str, str] = {}  # Tabelle -> was gerade nicht stimmt
        self.laufwerke_gesund()
        wahl = [pfad for pfad in PFADE if self.zufall.random() < 0.7]
        self.mounts = [self._eingehaengt(pfad) for pfad in wahl]
        for name in NETZE[:4]:
            self.netze.setdefault(name, self._anschluss())

    def laufwerke_gesund(self) -> None:
        self.fehler: dict[str | None, int] = {}  # Pfad -> Fehlernummer beim Messen
        self.langsam: dict[str | None, float] = {}  # Pfad -> Sekunden bis zur Antwort
        self.weg: set[str] = set()  # Pfade, deren Ordner es nicht gibt

    def laufwerk_antwortet_mit_fehler(self) -> None:
        self.fehler[self.zufall.choice(PFADE)] = self.zufall.choice(FEHLER)

    def laufwerk_ist_langsam(self) -> None:
        self.langsam[self.zufall.choice(PFADE)] = 600

    def ordner_fehlt(self) -> None:
        self.weg.add(self.zufall.choice(PFADE))

    def einhaengen(self) -> None:
        pfad = self.zufall.choice((*PFADE[:9], *PFADE))  # meist auf ein angedocktes
        self.mounts.append(self._eingehaengt(pfad))
        if self.zufall.random() < 0.3:
            geraet, art = self.zufall.choice(KEINE_PLATTE)
            self.mounts[-1] = (geraet, pfad, art)

    def aushaengen(self) -> None:
        if self.mounts:
            self.mounts.pop(self.zufall.randrange(len(self.mounts)))

    def belegung_aendert_sich(self) -> None:
        self.voll[self.zufall.choice(PFADE)] = self._belegung()

    def zaehler_laufen(self) -> None:
        z = self.zufall
        for zaehler in self.platten.values():
            for i, hoechstens in enumerate((10**6, 10**6, 30_000)):
                zaehler[i] += z.choice((0, z.randrange(hoechstens)))
        for n in self.netze.values():
            for richtung in ("rx", "tx"):
                n[richtung] += z.choice((0, z.randrange(10**9)))

    def zaehler_springt_zurueck(self) -> None:
        for zaehler in self.platten.values():
            zaehler[self.zufall.randrange(3)] = self.zufall.randrange(100)
        for n in self.netze.values():
            n[self.zufall.choice(("rx", "tx"))] = 0

    def anderes_laufwerk_mit_gleichem_namen(self) -> None:
        name = self.zufall.choice(list(PLATTEN))
        self.laufnummern[name] = self.zufall.choice(LAUFNUMMER)

    def zaehler_eines_laufwerks_kommt_oder_geht(self) -> None:
        name = self.zufall.choice(list(PLATTEN))
        if not self.platten.pop(name, None):
            self.platten[name] = [self.zufall.randrange(10**9) for _ in range(3)]

    def anschluss_kommt_oder_geht(self) -> None:
        name = self.zufall.choice(NETZE)
        if not self.netze.pop(name, None) or self.zufall.random() < 0.3:
            self.netze[name] = self._anschluss()

    def anschluss_aendert_sich(self) -> None:
        for n in self.netze.values():
            n["tempo"] = self.zufall.choice(TEMPO)
            n["echt"] = self.zufall.random() < 0.5

    def andere_routen(self) -> None:
        self.routen = [
            " ".join(self.zufall.choice(spalte) for spalte in ROUTEN)
            for _ in range(self.zufall.randint(0, 6))
        ]

    def tabelle_geht_kaputt(self) -> None:
        self.kaputt[self.zufall.choice(TABELLEN)] = self.zufall.choice(SCHAEDEN)

    def tabellen_wieder_heil(self) -> None:
        self.kaputt = {}

    EREIGNISSE = (
        *(zaehler_laufen,) * 30,
        *(tabellen_wieder_heil, laufwerke_gesund) * 5,
        *(tabelle_geht_kaputt, einhaengen, andere_routen) * 4,
        *(aushaengen, laufwerk_ist_langsam, laufwerk_antwortet_mit_fehler) * 2,
        *(anderes_laufwerk_mit_gleichem_namen, belegung_aendert_sich) * 2,
        *(anschluss_kommt_oder_geht, anschluss_aendert_sich) * 2,
        *(zaehler_springt_zurueck, zaehler_eines_laufwerks_kommt_oder_geht),
        *(ordner_fehlt, aufraeumen),
    )

    def schritt(self) -> None:
        self.uhr += self.zufall.choice(PAUSEN)
        anzahl = self.zufall.randint(1, 4)
        for ereignis in self.zufall.choices(self.EREIGNISSE, k=anzahl):
            ereignis(self)
            self.passiert[f"passiert: {ereignis.__name__}"] += 1
        self.schreiben()


class Mitschrift(logging.Handler):
    """Hebt auf, was ein Logger schreibt."""

    def __init__(self, *logger: str) -> None:
        super().__init__()
        self.zeilen: list[str] = []
        for einer in map(logging.getLogger, logger):
            einer.setLevel(logging.INFO)
            einer.propagate = False
            einer.addHandler(self)

    def emit(self, record: logging.LogRecord) -> None:
        self.zeilen.append(f"{record.levelname} {record.getMessage()}")

    def abholen(self) -> list[str]:
        zeilen, self.zeilen = self.zeilen, []
        return zeilen


class Neu:
    """Ein angedocktes Modul, dazu was der Main darüber ins Log schriebe."""

    def __init__(self, modul: str, ziel: str) -> None:
        self.modul, self.stand = modul, Pruefstand(MODULE[modul], ziel)
        self.defekt = False

    def lesen(self) -> tuple[dict[str, Any], list[str]]:
        werte, ausfall = {}, None
        try:
            werte = self.stand.block.lesen()
        except MESSFEHLER as fehler:
            ausfall = fehler
        log = [
            f"WARNING {was} nicht lesbar, die Werte fehlen so lange: {grund}"
            if grund
            else f"INFO {was} wieder lesbar"
            for was, grund in self.stand.stoerungen
        ]
        self.stand.stoerungen.clear()
        if ausfall and not self.defekt:
            log.append(f"WARNING Modul {self.modul} nicht lesbar: {ausfall}")
        elif self.defekt and not ausfall:
            log.append(f"INFO Modul {self.modul} wieder lesbar")
        self.defekt = ausfall is not None
        return werte, log


class Zwilling:
    """Stellt beiden Fassungen dieselben Fragen und vergleicht die Antworten."""

    def __init__(self, welt: Welt, alt: types.ModuleType) -> None:
        self.welt, self.alt = welt, alt
        self.log_alt = Mitschrift(alt.__name__)
        self.log_neu = Mitschrift(datentraeger.__name__, netzwerk.__name__)
        self.gezaehlt: Counter[str] = Counter()
        self.abweichungen: list[str] = []
        self.neu_laden()

    def neu_laden(self) -> None:
        """Danach wissen beide nichts mehr von vorher."""
        self.quelle = self.alt.LokaleQuelle(str(self.welt.wurzel))
        self.neu = {
            (modul, ziel): Neu(modul, ziel)
            for modul, ziele in ANGEDOCKT.items()
            for ziel in ziele
        }

    def gleich(self, was: str, alt: Any, neu: Any) -> None:
        self.gezaehlt["Vergleiche"] += 1
        # repr, damit auch die Reihenfolge zählt und 1 nicht dasselbe ist wie 1.0
        if repr(alt) != repr(neu):
            self.abweichungen.append(f"{was}\n    0.3.9: {alt!r}\n    neu:   {neu!r}")

    def abfragen(self) -> None:
        """Alles Angedockte lesen, jedes für sich wie im Betrieb."""
        beginn = ende = self.welt.uhr
        for (modul, ziel), neu in self.neu.items():
            self.welt.uhr = beginn
            alt = self.quelle.lesen({modul}, {modul: {ziel}})[modul].get(ziel, {})
            zeilen = self.log_alt.abholen()
            self.welt.uhr = beginn
            werte, log = neu.lesen()
            ende = max(ende, self.welt.uhr)
            self.gleich(f"{modul} {ziel}", (alt, zeilen), (werte, log))
            self.gezaehlt[f"{modul}: {'gemessen' if alt else 'keine Werte'}"] += 1
            self.gezaehlt[f"{modul}: mit Raten"] += "lesen" in alt or "senden" in alt
            self.gezaehlt[f"{modul}: Meldungen"] += len(zeilen)
        self.welt.uhr = ende

    def dialoge(self) -> None:
        """Die Auswahl, und was sich bei jedem Ziel anhaken lässt."""
        # Hier steht die Uhr. Sie gilt für alle Fäden, und ein langsames Laufwerk ließe
        # sonst auch die Frist der anderen ablaufen
        langsam, self.welt.langsam = self.welt.langsam, {}
        for modul, klasse in MODULE.items():
            alt, zeilen = self.quelle.ziele(modul), self.log_alt.abholen()
            neu, log = klasse.ziele(), self.log_neu.abholen()
            anzeigen = {kennung: ziel.anzeige for kennung, ziel in neu.items()}
            self.gleich(f"Auswahl {modul}", (alt, zeilen), (anzeigen, log))
            self.gleich(f"Namen {modul}", list(alt), [z.name for z in neu.values()])
            self.gezaehlt[f"{modul}: Ziele zur Auswahl"] += len(alt)
            self._waehlbar(modul, klasse)
        self._diagnose()
        self.welt.langsam = langsam

    def _waehlbar(self, modul: str, klasse: type[Modul]) -> None:
        alt = self.quelle.kann_ziele(modul)
        neu = zugleich(klasse.kann, klasse.ziele())
        for ziel in ANGEDOCKT[modul]:  # nachsehen geht auch, wenn es gerade fehlt
            if ziel not in alt:
                alt[ziel] = self.quelle.kann_ziel(modul, ziel)
                neu[ziel] = klasse.kann(ziel)
        self.gleich(
            f"Wählbare Werte {modul}",
            {ziel: sorted(werte) for ziel, werte in alt.items()},
            {ziel: sorted(werte) for ziel, werte in neu.items()},
        )
        # Beim Nachsehen für einen Dialog schrieb 0.3.9 jeden Lesefehler noch einmal ins
        # Log. Die Probe aus dem Vertrag schweigt, gemeldet wird er nur im Betrieb
        nur_alt = [z for z in self.log_alt.abholen() if "Ziele für" not in z]
        nur_neu = [z for z in self.log_neu.abholen() if "Ziele für" not in z]
        self.gezaehlt["Dialoge: Meldungen, die es nur in 0.3.9 gab"] += len(nur_alt)
        self.gleich(f"Meldungen nur in der neuen {modul}", [], nur_neu)

    def _diagnose(self) -> None:
        """Sie nennt denselben Weg ins Internet wie die Auswahl."""
        auswahl = self.quelle.ziele("netzwerk")
        lesbar = not self.log_alt.abholen()
        for (modul, ziel), neu in self.neu.items():
            auskunft = json.loads(json.dumps(neu.stand.block.diagnose()))
            if modul == "netzwerk":
                alt = auswahl.get(ziel, "").endswith(" (Internet)") if lesbar else None
                self.gleich(f"Weg ins Internet {ziel}", alt, auskunft["internet"])
                self.gezaehlt["Diagnose: Weg ins Internet"] += bool(alt)


def alte_fassung(ordner: Path) -> types.ModuleType:
    """quelle.py von 0.3.9 unter eigenem Namen, damit sie der neuen nicht im Weg ist."""
    paket = types.ModuleType("alt039")
    paket.__path__ = [str(ordner / "custom_components/systempuls")]
    sys.modules["alt039"] = paket
    return importlib.import_module("alt039.quelle")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument(
        "ordner",
    )
    parser.add_argument("--schritte", type=int, default=3000)
    parser.add_argument("--startzahl", type=int, default=1)
    wahl = parser.parse_args()

    beginn, zufall = time.perf_counter(), random.Random(wahl.startzahl)
    with tempfile.TemporaryDirectory(prefix="zwilling_") as tmp:
        welt = Welt(Path(tmp).resolve() / "rechner", zufall)
        linux.WURZEL = welt.wurzel
        zwilling = Zwilling(welt, alte_fassung(Path(wahl.ordner)))
        for nr in range(1, wahl.schritte + 1):
            bisher = len(zwilling.abweichungen)
            welt.schritt()
            if zufall.random() < 0.01:
                zwilling.neu_laden()
            zwilling.abfragen()
            zwilling.dialoge()
            for abweichung in zwilling.abweichungen[bisher:]:
                print(f"Schritt {nr}: {abweichung}")
            if len(zwilling.abweichungen) >= 20:
                print("Abgebrochen, das reicht zum Suchen.")
                break

    for was, anzahl in sorted((zwilling.gezaehlt + welt.passiert).items()):
        print(f"{anzahl:8}  {was}")
    # Kam etwas davon nie vor, beweist der Lauf darüber nichts
    nie = {f"passiert: {e.__name__}" for e in Welt.EREIGNISSE} - set(welt.passiert)
    nie |= {was for was, anzahl in zwilling.gezaehlt.items() if not anzahl}
    if nie:
        print("Nicht vorgekommen, bitte mehr Schritte:", ", ".join(sorted(nie)))
    dauer = time.perf_counter() - beginn
    print(f"{nr} Schritte, {len(zwilling.abweichungen)} Abweichungen, {dauer:.0f} s")
    return 1 if zwilling.abweichungen or nie else 0


if __name__ == "__main__":
    sys.exit(main())
