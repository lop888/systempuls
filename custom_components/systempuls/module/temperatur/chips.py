"""Temperaturfühler in /sys/class finden und ablesen.

Merkt sich nichts, das tut die Klasse in modul.py. Alles hier blockiert und gehört in
einen eigenen Faden.
"""

from __future__ import annotations

import os
import re
from functools import partial
from pathlib import Path
from typing import NamedTuple

from ...gemeinsam import linux
from ...gemeinsam.frist import mit_frist, zugleich

# °C; was ein Fühler außerhalb davon meldet, zählt nicht. Im Verlauf können die Grenzen
# selbst stehen, denn 199,96 wird auf 200,0 gerundet
GRAD_MIN = -60
GRAD_MAX = 200

# Damit melden grad() und ablesen(), dass es gerade keinen Messwert gibt
KEIN_MESSWERT = (OSError, ValueError)

# Pfade in /sys/devices. Bei NVMe steht der Controller vor "nvme", bei SATA vor "ata"
NVME = re.compile(r"/([^/]+)/nvme/nvme\d+$")
SATA = re.compile(r"(.*/([^/]+)/(ata\d+))/host\d+/target[\d:]+/\d+:([\d:]+)$")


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


def fuehlername(kurz: str, geraet: str = "") -> str:
    """So heißt ein Fühler in der Oberfläche, etwa "nvme · Composite (01:00.0)"."""
    name = kurz.partition(":")[2].replace(":", " · ", 1)
    # Das vordere 0000 steht bei fast jedem PCI-Gerät, auch lspci lässt es weg
    return f"{name} ({geraet.removeprefix('0000:')})" if geraet else name


# --- Finden


def alle_chips() -> list[Chip]:
    """Alle Chips und Thermalzonen. Das hängt nie, es fragt noch keinen Treiber.

    Die Nummern hwmon0, hwmon1 ... können nach einem Neustart wechseln,
    deshalb besteht die Kennung aus dem Namen des Fühlers.
    """
    chips = []
    for muster, kennung in (
        ("hwmon/hwmon*", "hwmon:{}:"),
        ("thermal/thermal_zone*", "thermal:{}"),
    ):
        for ordner in sorted(linux.pfad("sys/class").glob(muster)):
            name, geraet = _name_und_geraet(ordner)
            chips.append(Chip(ordner, name, geraet, kennung.format(name)))
    return chips


def fuehler_an(chip: Chip) -> list[Fuehler]:
    """Die Fühler eines Chips, ohne sie zu messen.

    Hängt einer davon, hängt ab Linux 6.18 auch das: Der Kernel gibt dann nicht
    einmal mehr die Namen her.
    """
    ordner, chipname, geraet, anfang = chip
    if ordner.name.startswith("thermal_zone"):
        datei = ordner / "temp"
        wer = (chipname, geraet, datei.name)
        return [Fuehler(anfang, f"{anfang}@{geraet}", geraet, datei, wer)]
    liste = []
    dateien = sorted(ordner.glob("temp*_input"))
    kanaele = [kanal(datei) for datei in dateien]
    for datei, label in zip(dateien, kanaele, strict=True):
        kurz, wer = f"{anfang}{label}", (chipname, geraet, label)
        if kanaele.count(label) > 1:  # manche Chips nennen zwei "Other"
            kurz += f" {datei.name.removesuffix('_input')}"
        liste.append(Fuehler(kurz, f"{kurz}@{geraet}", geraet, datei, wer))
    return liste


def suchen(kennung: str) -> list[Fuehler]:
    """Fühler, auf die diese Kennung passt.

    Fremde Chips bleiben dabei unberührt. Sonst hielte einer, der hängt, alle auf.
    """
    chips = [chip for chip in alle_chips() if kennung.startswith(chip.kennung)]
    genau = [chip for chip in chips if kennung.endswith(f"@{chip.geraet}")]
    return [
        f
        for chip in genau or chips
        for f in fuehler_an(chip)
        if kennung in (f.kurz, f.genau)
    ]


def feste_kennungen(kennungen: set[str]) -> dict[str, str]:
    """Kennungen von früher -> die von heute, soweit das Gerät da ist.

    Bis 0.3.8 stand dort, wie Linux das Gerät seit dem letzten Start nennt.
    """
    neu = {}
    for chip in alle_chips():
        damals = f"@{os.path.basename(os.path.realpath(chip.ordner / 'device'))}"
        for kennung in kennungen:
            if kennung.startswith(chip.kennung) and kennung.endswith(damals):
                fest = f"{kennung.removesuffix(damals)}@{chip.geraet}"
                if fest != kennung:
                    neu[kennung] = fest
    return neu


def _name_und_geraet(ordner: Path) -> tuple[str, str]:
    """Von einem Chip oder einer Thermalzone."""
    if ordner.name.startswith("thermal_zone"):
        return linux.text(ordner / "type") or ordner.name, ordner.name
    link = ordner / "device"
    geraet = _platz(os.path.realpath(link)) if link.exists() else ""
    return linux.text(ordner / "name") or ordner.name, geraet or ordner.name


def _platz(geraet: str) -> str:
    """Woran ein Gerät steckt, etwa "0000:01:00.0" statt "nvme0".

    Linux nummeriert NVMe bei jedem Start danach, welche zuerst fertig ist, und bei
    SATA zählt ein USB-Stick mit. Dieselbe Nummer kann also danach eine andere Platte
    sein. Fest ist die Adresse des Controllers, bei SATA dazu dessen Anschluss.
    """
    if nvme := NVME.search(geraet):
        return nvme[1]
    if sata := SATA.search(geraet):
        ordner, controller, ata, lun = sata.groups()
        if port := linux.text(Path(ordner, "ata_port", ata, "port_no")):
            platz = f"{controller}-ata-{port}"
            return platz if lun == "0:0:0" else f"{platz}-{lun}"
    return os.path.basename(geraet)


def kanal(datei: Path) -> str:
    nr = datei.name.removesuffix("_input")
    return linux.text(datei.with_name(f"{nr}_label")) or nr


def ausweis(datei: Path) -> tuple[str, str, str]:
    """Welcher Fühler jetzt hinter dieser Datei steckt, ohne ihn abzulesen."""
    return (*_name_und_geraet(datei.parent), kanal(datei))


# --- Ablesen


def grad(datei: Path) -> float:
    """Messwert in °C. Gibt es keinen, sagt der Fehler, woran es liegt."""
    text = datei.read_text("utf-8", "replace").strip()
    try:
        wert = int(text) / 1000
    except (ValueError, OverflowError):
        wert = None
    # abgeklemmte Fühler melden gern -273 oder über 200
    if wert is None or not GRAD_MIN < wert < GRAD_MAX:
        raise ValueError(f"kein brauchbarer Messwert, dort steht {text[:20]!r}")
    return round(wert, 1)


def ablesen(f: Fuehler) -> float:
    """Messwert dieses Fühlers, wenn nicht inzwischen ein anderer dort steckt."""
    wert = grad(f.datei)
    if ausweis(f.datei) != f.ausweis:
        raise ValueError("kein Messwert")
    return wert


def durchmessen(chip: Chip) -> list[tuple[Fuehler, bool, float | None]] | None:
    """Für Dialoge: je Fühler eines Chips, ob er hängt und was er misst.

    None, wenn schon die Namen hängen.
    """

    def lies(datei: Path) -> tuple[bool, float | None]:
        try:
            return False, grad(datei)
        except KEIN_MESSWERT:
            return False, None

    def messen(f: Fuehler) -> tuple[bool, float | None]:
        return mit_frist(f.datei, partial(lies, f.datei), (True, None))

    liste = mit_frist(chip.ordner, partial(fuehler_an, chip), None)
    if liste is None:
        return None
    return [(f, *ergebnis) for f, ergebnis in zugleich(messen, liste).items()]
