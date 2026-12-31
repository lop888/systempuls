"""Zwillingslauf: das Modul Temperatur und 0.3.9 messen denselben Rechner.

    python tests_extern/zwilling_temperatur.py <Projektordner von 0.3.9> [--schritte 3000]

Bei jedem Schritt ändert sich zufällig etwas: Werte laufen weiter, Dateien fehlen oder
sind defekt, Chips kommen, gehen und bekommen andere Nummern, Fühler hängen, die Uhr
springt, Module werden an- und abgedockt, die Speicherdatei geht kaputt. Danach müssen
beide dasselbe sagen: Auswahl der Dialoge, Werte mit Attributen, Meldungen im Log und
der Inhalt der Speicherdatei. Auch gemessen haben müssen sie dieselben Fühler, und jeden
gleich oft, denn schon das kann eine Festplatte wach halten.

Von 0.3.9 läuft der echte Code, auch Koordinator und Sensoren. Nur die Uhr, der Takt und
das Schreiben der Datei sind nachgestellt. Der Zufall hat eine feste Startzahl.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import logging
import os
import random
import shutil
import sys
import tempfile
import time
from collections import Counter
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

sys.dont_write_bytecode = True  # der Ordner von 0.3.9 bleibt, wie er ist
HIER = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HIER), str(HIER / "tests")]

from conftest import Rechner
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.systempuls.gemeinsam import frist, linux
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.temperatur import modul

CPU = "hwmon:coretemp:Package id 0"
WERTE = ("aktuell", "max_7_tage", "min_7_tage")
SCHRITTE_JE_RECHNER = 60
FRIST_WENN_ES_HAENGT = 0.3


class Uhr:
    """Zwei Uhren wie im Rechner: eine lässt sich stellen, die andere läuft nur vor."""

    def __init__(self) -> None:
        self.wand, self.lauf = 1.798e9, 1000.0

    def vor(self, sekunden: float) -> None:
        self.wand = round(self.wand + sekunden, 6)
        self.lauf += sekunden

    def zeit(self) -> float:
        return self.utc().timestamp()

    def utc(self) -> datetime:
        return datetime.fromtimestamp(self.wand, UTC)


# --- 0.3.9


def alte_fassung(basis: Path) -> SimpleNamespace:
    """Die Dateien von 0.3.9 unter eigenem Namen, neben denen von heute."""
    paket = ModuleType("systempuls039")
    paket.__path__ = [str(basis / "custom_components/systempuls")]
    sys.modules[paket.__name__] = paket
    teile = ("quelle", "coordinator", "sensor", "config_flow", "werte", "const")
    return SimpleNamespace(
        **{t: importlib.import_module(f"{paket.__name__}.{t}") for t in teile}
    )


class Ablage:
    """Steht für die Datei in .storage."""

    def __init__(self, uhr: Uhr, inhalt: Any = None) -> None:
        self.uhr, self.inhalt, self.key = uhr, inhalt, "systempuls.x"
        self._spaeter: tuple[float, Any] | None = None

    async def async_load(self) -> Any:
        return json.loads(json.dumps(self.inhalt))

    async def async_save(self, inhalt: Any) -> None:
        self.inhalt, self._spaeter = json.loads(json.dumps(inhalt)), None

    def async_delay_save(self, inhalt: Any, nach: float) -> None:
        self._spaeter = (self.uhr.lauf + nach, inhalt)

    def nachsehen(self) -> None:
        if self._spaeter and self._spaeter[0] <= self.uhr.lauf:
            inhalt, self._spaeter = self._spaeter[1](), None
            self.inhalt = json.loads(json.dumps(inhalt))


class Mitschrift(logging.Handler):
    """Was die alte Quelle ins Log schreibt: (was, Grund), am Ende ohne Grund."""

    def __init__(self) -> None:
        super().__init__()
        self.zeilen: list[tuple[str, str | None]] = []
        self.unbrauchbar = 0
        self.anderes: list[str] = []

    def emit(self, eintrag: logging.LogRecord) -> None:
        text = eintrag.getMessage()
        if "ist unbrauchbar" in text:
            self.unbrauchbar += 1
        elif " nicht lesbar, die Werte fehlen so lange: " in text:
            was, grund = eintrag.args
            self.zeilen.append((was, str(grund)))
        elif text.endswith(" wieder lesbar"):
            self.zeilen.append((eintrag.args[0], None))
        else:
            self.anderes.append(text)


class Alt:
    """0.3.9 mit diesen angedockten Fühlern."""

    def __init__(self, alt, hass, uhr: Uhr, kennungen, inhalt, intervall) -> None:
        self.alt, self.uhr = alt, uhr
        self.ablage, self.log = Ablage(uhr, inhalt), Mitschrift()
        subs = {
            k: SimpleNamespace(
                subentry_id=k,
                subentry_type="temperatur",
                title=k,
                data={"fuehler": k, "werte": list(WERTE)},
            )
            for k in kennungen
        }
        entry = SimpleNamespace(
            entry_id="x",
            title="HA-Server",
            options={"intervall": intervall},
            subentries=subs,
            async_on_unload=lambda _: None,
            pref_disable_polling=True,  # den Takt gibt der Zwillingslauf vor
        )
        alt.coordinator.speicher = lambda *_: self.ablage
        alt.coordinator.beiseite = lambda *_: Ablage(uhr)
        self.k = alt.coordinator.SystempulsCoordinator(hass, entry)
        katalog = alt.werte.MODULE["temperatur"].werte
        self.sensoren = {
            k: {w.key: alt.sensor.SystempulsTemperatur(self.k, sub, w) for w in katalog}
            for k, sub in subs.items()
        }

    def mitschreiben(self, an: bool) -> None:
        for name in ("quelle", "coordinator"):
            logger = logging.getLogger(f"systempuls039.{name}")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            logger.handlers = [self.log] if an else [logging.NullHandler()]

    async def starten(self) -> None:
        self.mitschreiben(True)
        await self.k._async_setup()

    async def takt(self) -> None:
        self.k._zwischenmessen(None)
        for messung in self.k._messungen.values():
            await messung
        await asyncio.sleep(0)

    async def abfragen(self) -> dict[str, Any]:
        self.k.data = await self.k._async_update_data()
        return {
            k: {
                key: (s.native_value, s.extra_state_attributes or {})
                for key, s in sensoren.items()
                if s.available
            }
            for k, sensoren in self.sensoren.items()
        }

    async def stoppen(self) -> None:
        await self.k.abschliessen()
        self.mitschreiben(False)

    def auswahl(self, vergeben: set[str], eigener: str | None) -> dict[str, tuple]:
        """Wie ModulFlow._formular in config_flow.py."""
        alle, fuehler = self.alt.quelle.LokaleQuelle().fuehler(), {}
        for k, v in alle.items():
            if eigener in (k, v["genau"]):
                fuehler[eigener] = v
            elif not v["doppelt"] and not {k, v["genau"]} & vergeben:
                fuehler[k] = v
        bester = self.alt.config_flow._bester_fuehler(fuehler)
        if eigener and eigener not in fuehler:
            name = self.alt.quelle.fuehlername(*eigener.split("@", 1))
            fuehler[eigener] = {"name": name, "modell": None, "wert": None}
        hass = SimpleNamespace(
            config=SimpleNamespace(units=SimpleNamespace(temperature_unit="°C"))
        )
        namen = self.alt.config_flow._beschriftung
        return {
            "alle": [
                (k, v["name"], v["wert"], v["genau"], v["doppelt"])
                for k, v in alle.items()
            ],
            "liste": [(k, namen(hass, v)) for k, v in fuehler.items()],
            "bester": bester,
            "erster": self.alt.config_flow._bester_fuehler(alle),
            "werte": [set(WERTE)] * len(alle),
        }


# --- heute


class Stand(Pruefstand):
    """Ein angedockter Fühler, mit der Uhr und der Datei, die er mit anderen teilt."""

    def __init__(self, main: Neu, kennung: str, gespeichert, intervall: float) -> None:
        super().__init__(
            modul.MODUL, kennung, gespeichert=gespeichert, intervall=intervall
        )
        self.main = main

    def ortszeit(self, zeitstempel: float) -> datetime:
        return dt_util.as_local(dt_util.utc_from_timestamp(zeitstempel))

    def sichern(self, inhalt, nach: float = 300) -> None:
        super().sichern(inhalt, nach)
        self.main.bald_sichern(nach)


class Neu:
    """So viel vom Main, wie es braucht: je Fühler ein Objekt, eine Datei für alle."""

    def __init__(self, uhr: Uhr, kennungen, verlauf: Any, intervall: float) -> None:
        self.uhr, self._faellig = uhr, None
        self.staende = {
            k: Stand(
                self, k, {"verlauf": verlauf[k]} if k in verlauf else {}, intervall
            )
            for k in kennungen
        }

    async def starten(self) -> None:
        for stand in self.staende.values():
            await stand.starten()
        self.sichern()  # 0.3.9 schreibt bei jedem Start einmal

    def bald_sichern(self, nach: float) -> None:
        """Ein schon laufender Auftrag wird nicht verschoben."""
        self._faellig = self._faellig or self.uhr.lauf + nach

    def sichern(self) -> None:
        self._faellig = None
        for stand in self.staende.values():
            stand.speicherstand()

    async def takt(self) -> None:
        for stand in self.staende.values():
            await stand.takt()

    async def abfragen(self) -> dict[str, Any]:
        daten = {k: await stand.abfragen() for k, stand in self.staende.items()}
        return {
            k: {key: (w, dict(d.attribute.get(key, {}))) for key, w in d.werte.items()}
            for k, d in daten.items()
        }

    async def stoppen(self) -> None:
        for stand in self.staende.values():
            await stand.stoppen()

    def nachsehen(self) -> None:
        if self._faellig and self._faellig <= self.uhr.lauf:
            self.sichern()

    def verlauf(self) -> dict[str, Any]:
        """Was von der Datei ihnen gehört. 0.3.9 lässt Fühler ohne Daten weg."""
        alle = {k: s.gespeichert.get("verlauf") for k, s in self.staende.items()}
        return json.loads(json.dumps({k: v for k, v in alle.items() if v}))

    def meldungen(self) -> list[tuple[str, str | None]]:
        zeilen = [zeile for s in self.staende.values() for zeile in s.stoerungen]
        for stand in self.staende.values():
            stand.stoerungen.clear()
        return zeilen

    def auswahl(self, vergeben: set[str], eigener: str | None) -> dict[str, tuple]:
        """So baut der Main die Liste aus dem, was im Vertrag steht."""
        alle, fuehler = modul.MODUL.ziele(), {}
        for k, z in alle.items():
            if eigener in {k, *z.auch}:
                fuehler[eigener] = z
            elif not z.versteckt and not {k, *z.auch} & vergeben:
                fuehler[k] = z

        def bester(ziele) -> str | None:
            offen = [k for k, z in ziele.items() if not z.versteckt]
            return min(offen, key=lambda k: ziele[k].rang, default=None)

        liste = [
            (k, f"{z.anzeige or z.name} ({round(z.messwert)} {z.einheit})")
            for k, z in fuehler.items()
        ]
        if eigener and eigener not in fuehler:
            liste.append((eigener, modul.MODUL.zielname(eigener)))
        return {
            "alle": [
                (k, z.name, z.messwert, *z.auch, z.versteckt) for k, z in alle.items()
            ],
            "liste": liste,
            "bester": bester(fuehler),
            "erster": bester(alle),
            "werte": [z.werte for z in alle.values()],
        }


# --- der Rechner

CHIPS = {
    "coretemp": ("Package id 0", "Core 0", "Core 1"),
    "k10temp": ("Tctl", "Tdie", "Tccd1"),
    "zenpower": ("Tdie",),
    "nvme": ("Composite", "Sensor 1", "Sensor 2"),
    "drivetemp": (None,),
    "acpitz": (None, None),
    "dell_smm": ("CPU", "Other", "Other"),
    "amdgpu": ("edge", "junction"),
    "cpu_thermal": (None,),
    "a:b": ("x:y", "z@1"),
}
ZONEN = ("x86_pkg_temp", "acpitz", "cpu-thermal", "cpu-thermal-2", "gpu-thermal")
ZONEN += ("package-thermal", "soc-thermal", "")
PCI = "sys/devices/pci0000:00/0000:00"
DEFEKT = ("", "\n", "n/a", "-273000", "200000", "199999", "-60000", "-59999", "4.5e4")
DEFEKT += ("45_000", " 45000 ", "+45000", "45000\n46000", "NaN", "0x10", "²", "٤٥٠٠٠")
DEFEKT += ("9" * 25, "9" * 5000, "-", "\udcff\udcfe", "45000\udcff", "00045000")
FALSCHE_LABEL = ("Other", "", "  ", "a:b", "x@y", "\udcff", "Package id 0", "Composite")
KAPUTT = (
    "Text",
    None,
    [1],
    {"abc": [1, 2, 3, 4]},
    {"1": [40.0, 3600.0]},
    {"01": [40.0, 3600.0, 41.0, 3601.0]},
    {"1": [40.0, 3600.0, 999.0, 3700.0]},
    {"1": [40.0, 3600.0, 71.0, 9999.0]},
    {"1": [40.0, 3600.0, 71.0, 3700.0]},  # die ist gut, nur sehr alt
)


class Welt:
    """Der nachgestellte Rechner und alles, was ihm zustoßen kann."""

    def __init__(self, wurzel: Path, zufall: random.Random) -> None:
        self.r, self.z, self.w = Rechner(wurzel), zufall, wurzel
        self.offen: list[Path] = []  # hängende Fühler
        for _ in range(zufall.randint(1, 6)):
            self.chip_kommt()

    def _dateien(self, muster: str) -> list[Path]:
        return sorted((self.w / "sys/class").glob(muster))

    def _einer(self, *muster: str) -> Path | None:
        alle = [d for m in muster for d in self._dateien(m)]
        return self.z.choice(alle) if alle else None

    def _messdatei(self) -> Path | None:
        return self._einer("hwmon/*/temp*_input", "thermal/*/temp")

    @staticmethod
    def _weg(ort: Path) -> None:
        if ort.is_dir() and not ort.is_symlink():
            shutil.rmtree(ort)
        else:
            ort.unlink(missing_ok=True)

    def _schreiben(self, datei: Path, text: str) -> None:
        self._weg(datei)
        datei.write_bytes(text.encode("utf-8", "surrogateescape"))

    def _freie_nummer(self, art: str) -> int:
        belegt = {o.name for o in self._dateien(f"{art}*")}
        name = art.rpartition("/")[2]
        frei = [nr for nr in range(14) if f"{name}{nr}" not in belegt]
        return self.z.choice(frei or [99])

    def werte(self) -> str:
        for datei in self._dateien("hwmon/*/temp*_input"):
            if datei.is_file() and self.z.random() < 0.7:
                self._schreiben(datei, f"{self.z.randint(18, 105) * 1000}\n")
        for datei in self._dateien("thermal/*/temp"):
            if datei.is_file() and self.z.random() < 0.7:
                self._schreiben(datei, f"{self.z.randint(18000, 99999)}\n")
        return "Werte laufen weiter"

    def spitze(self) -> str | None:
        if datei := self._messdatei():
            self._schreiben(datei, f"{self.z.randint(-59999, 199999)}\n")
            return f"Spitze an {datei.parent.name}"
        return None

    def defekt(self) -> str | None:
        if datei := self._messdatei():
            text = self.z.choice(DEFEKT)
            self._schreiben(datei, text)
            return f"{datei.parent.name}/{datei.name} zeigt {text[:20]!r}"
        return None

    def fehlt(self) -> str | None:
        muster = ("hwmon/*/temp*_*", "hwmon/*/name", "hwmon/*/device")
        if datei := self._einer(*muster, "thermal/*/t*"):
            self._weg(datei)
            return f"{datei.parent.name}/{datei.name} fehlt"
        return None

    def lesefehler(self) -> str | None:
        """Ein Ordner statt einer Datei oder ein Link auf sich selbst."""
        if datei := self._messdatei():
            self._weg(datei)
            if self.z.random() < 0.5:
                datei.mkdir()
            else:
                datei.symlink_to(datei)
            return f"{datei.parent.name}/{datei.name} mit Lesefehler"
        return None

    def anderer_name(self) -> str | None:
        muster = ("hwmon/*/temp*_label", "hwmon/*/name", "thermal/*/type")
        if datei := self._einer(*muster):
            text = self.z.choice(FALSCHE_LABEL + tuple(CHIPS))
            self._schreiben(datei, text)
            return f"{datei.parent.name}/{datei.name} heißt {text!r}"
        return None

    def _geraet(self, chip: str) -> str | None:
        z, nr = self.z, self.z.randint(0, 5)
        if chip == "nvme":
            ordner = f"{PCI}:1d.0/0000:0{nr}:00.0/nvme/nvme{z.randint(0, 3)}"
            if z.random() < 0.7:
                self.r.datei(f"{ordner}/model", f"Modell {nr}\n")
            return ordner
        if chip == "drivetemp":
            ata, host = f"ata{nr + 1}", z.randint(0, 6)
            if z.random() < 0.7:
                port = f"{PCI}:17.0/{ata}/ata_port/{ata}/port_no"
                self.r.datei(port, f"{z.randint(1, 3)}\n")
            lun = z.choice(("0:0:0", "0:0:0", "0:1:0"))
            return f"{PCI}:17.0/{ata}/host{host}/target{host}:0:0/{host}:{lun}"
        return z.choice((None, f"sys/devices/platform/{chip}.{nr % 2}", f"{PCI}:18.3"))

    def chip_kommt(self) -> str:
        chip = self.z.choice(tuple(CHIPS))
        nr = self._freie_nummer("hwmon/hwmon")
        ordner = self.w / f"sys/class/hwmon/hwmon{nr}"
        self._weg(ordner)
        geraet = self._geraet(chip)
        for temp, label in enumerate(CHIPS[chip], 1):
            if label == "Package id 0" and self.z.random() < 0.3:
                label = "Package id 1"
            grad = self.z.randint(20, 90) * 1000
            self.r.fuehler(nr, chip, grad, label=label, geraet=geraet, temp=temp)
            geraet = None  # der Link besteht jetzt
        return f"{chip} kommt als hwmon{nr}"

    def zone_kommt(self) -> str:
        nr = self._freie_nummer("thermal/thermal_zone")
        self._weg(self.w / f"sys/class/thermal/thermal_zone{nr}")
        hwmon = self._freie_nummer("hwmon/hwmon") if self.z.random() < 0.5 else None
        if hwmon is not None:
            self._weg(self.w / f"sys/class/hwmon/hwmon{hwmon}")
        art = self.z.choice(ZONEN)
        self.r.zone(nr, art, self.z.randint(20000, 90000), hwmon=hwmon)
        return f"Zone {art!r} kommt als {nr}, unter hwmon {hwmon}"

    def chip_geht(self) -> str | None:
        if ordner := self._einer("hwmon/hwmon*", "thermal/thermal_zone*"):
            shutil.rmtree(ordner)
            return f"{ordner.name} geht"
        return None

    def neue_nummer(self) -> str | None:
        """Ein Treiber wird neu geladen, oder zwei Chips tauschen ihre Plätze."""
        ordner = self._einer("hwmon/hwmon*", "thermal/thermal_zone*")
        if ordner is None:
            return None
        art = ordner.name.rstrip("0123456789")
        ziel = ordner.with_name(f"{art}{self.z.randint(0, 13)}")
        if ziel == ordner:
            return None
        zwischen = ordner.with_name("zwischen")
        ordner.rename(zwischen)
        if ziel.exists():
            ziel.rename(ordner)
        zwischen.rename(ziel)
        return f"{ordner.name} heißt jetzt {ziel.name}"

    def platten(self) -> str:
        """Zwei NVMe und zwei SATA, neu nummeriert wie nach einem Neustart."""
        nvme, vorher = self.z.choice(("34", "43", "3", "")), self.z.randint(0, 2)
        for nr in range(4):
            self._weg(self.w / f"sys/class/hwmon/hwmon{nr}")
        behalten = self.w / "sys/class/hwmon"
        beiseite = self.w / "beiseite"
        if behalten.exists():
            behalten.rename(beiseite)
        self.r.platten(nvme, vorher)
        behalten.mkdir(parents=True, exist_ok=True)
        if beiseite.exists():
            for ordner in beiseite.iterdir():
                if not (behalten / ordner.name).exists():
                    ordner.rename(behalten / ordner.name)
            shutil.rmtree(beiseite)
        return f"Platten {nvme!r}, {vorher} davor"

    def doppelt(self) -> str | None:
        """Von einem Chip gibt es auf einmal zwei. Mal misst der eine, mal beide."""
        ordner = self._einer("hwmon/hwmon*")
        if ordner is None:
            return None
        zweiter = ordner.with_name(f"hwmon{self._freie_nummer('hwmon/hwmon')}")
        self._weg(zweiter)
        shutil.copytree(ordner, zweiter, symlinks=True)
        (zweiter / "device").unlink(missing_ok=True)
        for datei in (*ordner.glob("temp*_input"), *zweiter.glob("temp*_input")):
            if self.z.random() < 0.4:
                self._schreiben(datei, self.z.choice(DEFEKT))
        return f"{ordner.name} gibt es noch einmal als {zweiter.name}"

    def haengt(self) -> str | None:
        """Lesen wartet dort, bis jemand schreibt. Am liebsten bei einem von zweien."""
        self.doppelt()
        muster = ("hwmon/*/temp*_input", "hwmon/*/temp*_label", "thermal/*/temp")
        dateien = {
            d: linux.text(d.parent / "name") for m in muster for d in self._dateien(m)
        }
        namen = Counter(linux.text(o / "name") for o in {d.parent for d in dateien})
        gleiche = [d for d, name in dateien.items() if name and namen[name] > 1]
        if not dateien:
            return None
        datei = self.z.choice(gleiche or list(dateien))
        self._weg(datei)
        os.mkfifo(datei)
        self.offen.append(datei)
        return f"{datei.parent.name}/{datei.name} hängt"

    def loesen(self) -> None:
        for datei in self.offen:
            for _ in range(200):
                try:
                    os.close(os.open(datei, os.O_WRONLY | os.O_NONBLOCK))
                except OSError:
                    break  # es wartet keiner mehr
                time.sleep(0.001)
            self._schreiben(datei, "Other\n" if "label" in datei.name else "45000\n")
        self.offen.clear()


# --- der Lauf


class Zwilling:
    """Lässt beide nebeneinander laufen und vergleicht nach jedem Schritt."""

    def __init__(self, alt, hass, samen: int) -> None:
        self.alt, self.hass = alt, hass
        self.zufall, self.uhr = random.Random(samen), Uhr()
        self.zaehler: Counter[str] = Counter()
        self.verglichen = 0
        self.abweichungen: list[str] = []
        self.schritt, self.was = 0, "Anfang"
        self.welt: Welt | None = None
        self._echt = alt.quelle.LokaleQuelle.__init__
        self._gelesen: list[str] = []
        zeit = SimpleNamespace(time=self.uhr.zeit, monotonic=lambda: self.uhr.lauf)
        dt = SimpleNamespace(**{**vars(dt_util), "utcnow": self.uhr.utc})
        alt.coordinator.time, alt.coordinator.dt_util = zeit, dt
        alt.sensor.dt_util = dt
        modul.time = zeit
        lesen = Path.read_text

        def merken(datei: Path, *args: Any, **kwargs: Any) -> str:
            self._gelesen.append(str(datei).partition("/sys/")[2])
            return lesen(datei, *args, **kwargs)

        Path.read_text = merken

    def zugriffe(self) -> tuple[set[str], list[str]]:
        """Seit dem letzten Mal: gelesene Dateien und jede einzelne Messung."""
        gelesen, self._gelesen[:] = sorted(self._gelesen), []
        return set(gelesen), [d for d in gelesen if d.endswith(("_input", "/temp"))]

    def zugriffe_vergleichen(self, name: str, alt: tuple[set[str], list[str]]) -> None:
        """Namen darf das Modul seltener lesen als 0.3.9, nur keine anderen.

        Ohne Messwert sieht es nicht mehr nach, ob es noch derselbe Fühler ist.
        """
        neu = self.zugriffe()
        self.gleich(f"Messungen ({name})", alt[1], neu[1])
        self.gleich(f"zusätzlich gelesen ({name})", set(), neu[0] - alt[0])

    async def beide(self, name: str, tun: str) -> tuple[Any, Any]:
        """Dasselbe erst bei 0.3.9 und dann heute."""
        self.zugriffe()
        alt = await getattr(self.a, tun)()
        gelesen = self.zugriffe()
        neu = await getattr(self.b, tun)()
        self.zugriffe_vergleichen(name, gelesen)
        self.zaehler["Messungen"] += len(gelesen[1])
        return alt, neu

    def gleich(self, name: str, alt: Any, neu: Any) -> None:
        self.verglichen += 1
        if alt != neu:
            self.abweichungen.append(
                f"Schritt {self.schritt} ({self.was}), {name}\n"
                f"    0.3.9: {alt}\n    heute: {neu}"
            )

    async def laufen(self, schritte: int, ordner: Path) -> None:
        self.neuer_rechner(ordner)
        await self.neu_starten({CPU}, "neu")
        for self.schritt in range(1, schritte + 1):
            if self.schritt % SCHRITTE_JE_RECHNER == 0:
                self.neuer_rechner(ordner)
                await self.andocken()
            await self.aendern()
            if not self.welt.offen:  # hängt einer, lässt der Main den Takt ausfallen
                await self.messen(self.zufall.choice((0, 1, 1, 2, 2, 5, 5, 5, 5, 40)))
            await self.vergleichen()
        await self.a.stoppen()
        await self.b.stoppen()
        self.speicher_vergleichen()

    async def messen(self, takte: int) -> None:
        """Bis zur nächsten Abfrage. Manchmal kommt ein Takt später als sonst."""
        for _ in range(takte):
            self.uhr.vor(
                self.alt.coordinator.MESSTAKT * self.zufall.choice((1, 1, 1, 9))
            )
            self.nachsehen()
            await self.beide("Takt", "takt")
            if self.zufall.random() < 0.3:
                self.welt.spitze()

    def neuer_rechner(self, ordner: Path) -> None:
        if self.welt:
            shutil.rmtree(self.welt.w)
        wurzel = ordner / f"rechner{self.schritt}"
        self.welt = Welt(wurzel, self.zufall)
        linux.WURZEL = wurzel
        klasse, ort = self.alt.quelle.LokaleQuelle, str(wurzel)
        klasse.__init__ = lambda quelle: self._echt(quelle, ort)
        self.zaehler["neuer Rechner"] += 1

    async def aendern(self) -> None:
        z, welt = self.zufall, self.welt
        self.uhr.vor(z.choice((0, 1, 5, 30, 30, 30, 60, 300, 3600)) * z.random())
        moeglich = [
            (25, welt.werte),
            (8, welt.spitze),
            (10, welt.defekt),
            (6, welt.fehlt),
            (4, welt.lesefehler),
            (5, welt.anderer_name),
            (8, welt.chip_kommt),
            (5, welt.zone_kommt),
            (5, welt.chip_geht),
            (8, welt.neue_nummer),
            (3, welt.platten),
            (4, welt.doppelt),
            (2, welt.haengt),
            (8, self.uhr_springt),
            (3, self.lange_pause),
            (1, self.woche),
            (8, self.andocken),
            (4, partial(self.neu_starten, None, "Neuladen")),
            (3, partial(self.neu_starten, None, "Absturz")),
            (4, partial(self.neu_starten, None, "Datei kaputt")),
        ]
        while True:
            gewichte = [gewicht for gewicht, _ in moeglich]
            ((_, tun),) = z.choices(moeglich, gewichte)
            was = tun()
            if asyncio.iscoroutine(was):
                was = await was
            if was:
                break
        self.was = was
        name = tun.args[1] if isinstance(tun, partial) else tun.__name__
        self.zaehler[name] += 1
        self.nachsehen()

    def nachsehen(self) -> None:
        self.a.ablage.nachsehen()
        self.b.nachsehen()

    def uhr_springt(self) -> str:
        um = self.zufall.choice((60, 600, 1800, 3600, 7200, 86400, 9 * 86400))
        um *= self.zufall.uniform(-1, 0.7)
        self.uhr.wand = round(self.uhr.wand + um, 6)
        return f"Uhr um {um:.0f} s gestellt"

    def lange_pause(self) -> str:
        tage = self.zufall.choice((0.5, 1, 3, 8))
        self.uhr.vor(tage * 86400)
        return f"{tage} Tage später"

    async def woche(self) -> str:
        """So viele Stunden, dass die ersten wieder herausfallen."""
        stunden = self.zufall.choice((30, 170, 200))
        for _ in range(stunden):
            self.uhr.vor(self.zufall.uniform(3000, 4200))
            self.welt.spitze()
            self.nachsehen()
            self.gleich("Werte", *await self.beide("Abfrage", "abfragen"))
        return f"{stunden} Stunden später"

    async def andocken(self) -> str:
        """Meist aus der Auswahl, dazu manchmal Kennungen, die es so nicht gibt."""
        z, alle = self.zufall, self.alt.quelle.LokaleQuelle().fuehler()
        neu = set(z.sample(sorted(alle), min(len(alle), z.randint(1, 3))))
        if z.random() < 0.7 and (cpu := self.alt.config_flow._bester_fuehler(alle)):
            neu.add(cpu)
        if z.random() < 0.3:
            fremd = {v["genau"] for v in alle.values()}
            fremd |= {k.partition("@")[0] for k in fremd}
            fremd |= {"hwmon:nvme:Composite@nvme0", "thermal:cpu", "hwmon:nvme:"}
            neu.add(z.choice(sorted(fremd)))
        if z.random() < 0.5 or not neu:
            neu.add(z.choice(sorted(self.a.sensoren)))
        await self.neu_starten(neu, "Andocken")
        return f"angedockt sind {sorted(neu)}"

    async def neu_starten(self, kennungen: set[str] | None, art: str) -> str:
        inhalt = None
        if art != "neu":
            if art != "Absturz":
                await self.a.stoppen()
                await self.b.stoppen()
                self.speicher_vergleichen()
            self.a.mitschreiben(False)
            inhalt = self.a.ablage.inhalt
            kennungen = set(self.a.sensoren) if kennungen is None else kennungen
        if art == "Datei kaputt" and inhalt["verlauf"]:
            inhalt = json.loads(json.dumps(inhalt))
            opfer = self.zufall.choice(sorted(inhalt["verlauf"]))
            kaputt = self.zufall.choice(KAPUTT)
            if isinstance(kaputt, dict):
                kaputt = {**inhalt["verlauf"][opfer], **kaputt}
            inhalt["verlauf"][opfer] = kaputt
        intervall = self.zufall.choice((10, 30, 30, 60, 3600))
        verlauf = inhalt["verlauf"] if inhalt else {}
        self.a = Alt(
            self.alt, self.hass, self.uhr, sorted(kennungen), inhalt, intervall
        )
        self.b = Neu(self.uhr, sorted(kennungen), verlauf, intervall)
        await self.a.starten()
        await self.b.starten()
        aufgehoben = any(s.aufgehoben for s in self.b.staende.values())
        self.gleich("unbrauchbar gemeldet", self.a.log.unbrauchbar > 0, aufgehoben)
        self.zaehler["unbrauchbar gemeldet"] += aufgehoben
        self.speicher_vergleichen()
        return art

    def speicher_vergleichen(self) -> None:
        verlauf = self.a.ablage.inhalt["verlauf"]
        self.gleich("Datei", {k: v for k, v in verlauf.items() if v}, self.b.verlauf())

    async def vergleichen(self) -> None:
        eigener = self.zufall.choice([None, *sorted(self.a.sensoren)])
        vergeben = set(self.a.sensoren) - {eigener}
        haengt = bool(self.welt.offen)
        frist.FRIST = self.alt.quelle.FRIST = FRIST_WENN_ES_HAENGT if haengt else 10
        self.zugriffe()
        auswahl_a = self.a.auswahl(vergeben, eigener)
        gelesen = self.zugriffe()
        auswahl_b = self.b.auswahl(vergeben, eigener)
        self.zugriffe_vergleichen("Auswahl", gelesen)
        for name, alt in auswahl_a.items():
            self.gleich(f"Auswahl: {name}", alt, auswahl_b[name])
        kann = self.alt.quelle.LokaleQuelle()._kann_modul("temperatur")
        self.gleich("kann", kann, modul.MODUL.kann())
        self.zaehler["Fühler in der Auswahl"] += len(auswahl_a["alle"])
        if haengt:  # wie lange eine Abfrage wartet, entscheidet der Main
            self.welt.loesen()
            for quelle in (frist, self.alt.quelle):
                for _, faden, _ in quelle._zugriffe.values():
                    faden.join(5)

        alte = {k for k, *_ in auswahl_a["alle"]} | set(self.a.sensoren)
        alte |= {f"{k.partition('@')[0]}@nvme{nr}" for k in alte for nr in range(3)}
        alte |= {f"hwmon:drivetemp:temp1@{nr}:0:0:0" for nr in range(4)}
        umzug = self.alt.quelle.LokaleQuelle().feste_kennungen(alte)
        self.gleich("Umzug", umzug, modul.MODUL.ziele_umziehen(alte))
        self.zaehler["umgezogene Kennungen"] += len(umzug)

        alt, neu = await self.beide("Abfrage", "abfragen")
        for kennung in alt:
            self.gleich(f"Werte von {kennung}", alt[kennung], neu[kennung])
            self.zaehler["Werte"] += len(alt[kennung])
            self.zaehler["ohne Aktuell"] += "aktuell" not in alt[kennung]
            misst = modul.MODUL.kann(kennung)
            self.gleich("kann (Ziel)", "aktuell" in alt[kennung], misst == set(WERTE))
        # 0.3.9 liest die Fühler gleichzeitig, die Reihenfolge im Log ist Zufall
        zeilen = sorted(self.a.log.zeilen, key=str), sorted(self.b.meldungen(), key=str)
        self.gleich("Störungen", *zeilen)
        self.gleich("anderes im Log", self.a.log.anderes, [])
        self.zaehler["Zeilen im Log"] += len(self.a.log.zeilen)
        self.a.log.zeilen.clear()
        self.gleich("Sichern geplant", self.a.k._geplant, bool(self.b._faellig))
        self.speicher_vergleichen()


async def main() -> int:
    argumente = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    argumente.add_argument("basis", type=Path)
    argumente.add_argument("--schritte", type=int, default=3000)
    argumente.add_argument("--samen", type=int, default=39)
    a = argumente.parse_args()
    alt, beginn = alte_fassung(a.basis), time.monotonic()
    with tempfile.TemporaryDirectory() as ordner:
        hass = HomeAssistant(ordner)
        zwilling = Zwilling(alt, hass, a.samen)
        await zwilling.laufen(a.schritte, Path(ordner))
    print(f"Zwillingslauf Temperatur, Startzahl {a.samen}")
    for name, anzahl in zwilling.zaehler.most_common():
        print(f"  {anzahl:7} {name}")
    print(
        f"{a.schritte} Schritte, {len(zwilling.abweichungen)} Abweichungen, "
        f"{zwilling.verglichen} Vergleiche in {time.monotonic() - beginn:.0f} s"
    )
    for text in zwilling.abweichungen[:10]:
        print(text)
    return bool(zwilling.abweichungen)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
