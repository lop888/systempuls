"""Modul CPU für sich allein, am nachgestellten Rechner."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.systempuls.gemeinsam import linux, raten
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.cpu import modul
from custom_components.systempuls.module.cpu.modul import Cpu

MANIFEST = json.loads(Path(modul.__file__).with_name("modul.json").read_text("utf-8"))
WERTE = [wert["key"] for wert in MANIFEST["werte"]]
LOAD = {"load_1", "load_5", "load_15", "load_prozent"}
TAKT = "sys/devices/system/cpu/cpu{}/cpufreq/scaling_cur_freq"


@pytest.fixture
def ohne_pause(monkeypatch) -> None:
    """Zwei Messungen direkt nacheinander gelten als zwei Messungen."""
    monkeypatch.setattr(raten, "MINDESTABSTAND", 0)


@pytest.fixture
def uhr(monkeypatch) -> list[float]:
    """Steht still, bis der Test sie weiterstellt."""
    stand = [100.0]
    monkeypatch.setattr(modul, "time", SimpleNamespace(monotonic=lambda: stand[0]))
    return stand


async def lesen(stand: Pruefstand | None = None) -> dict[str, Any]:
    """Eine Abfrage, auf Wunsch mit einem Modul, das schon gemessen hat."""
    return (await (stand or Pruefstand(Cpu)).abfragen()).werte


def fehlend(werte: dict[str, Any]) -> set[str]:
    return {key for key, wert in werte.items() if wert is None}


# --- Messen ---------------------------------------------------------------------------


async def test_cpu_braucht_zwei_messungen(rechner, ohne_pause) -> None:
    stand = Pruefstand(Cpu)
    assert (await lesen(stand))["auslastung"] is None
    rechner.cpu(belegt=1300, leer=9700)
    cpu = await lesen(stand)
    assert cpu["auslastung"] == 30.0
    assert cpu["auslastung_kern"] == {0: 30.0, 1: 30.0}


async def test_was_als_arbeit_zaehlt(rechner, ohne_pause) -> None:
    """Warten auf die Platte zählt nicht. Gäste stecken schon in „user“ und „nice“."""
    # user nice system idle iowait irq softirq steal guest guest_nice
    zuwachs = (10, 10, 10, 30, 20, 10, 5, 5, 10, 10)
    stand, last = Pruefstand(Cpu), []
    for nr in range(2):
        spalten = " ".join(str(1000 + nr * x) for x in zuwachs)
        rechner.datei("proc/stat", f"cpu  {spalten}\ncpu0 {spalten}\n")
        last.append((await lesen(stand))["auslastung"])
    assert last == [None, 50]


async def test_takt_ohne_zahl_stoert_die_cpu_nicht(rechner) -> None:
    """Manche Treiber melden statt des Takts nur Text."""
    rechner.datei(TAKT.format(0), "<unknown>\n")
    cpu = await lesen()
    assert cpu["takt"] is None
    assert cpu["kerne"] == 2
    rechner.datei(TAKT.format(1), "1800000\n")
    assert (await lesen())["takt"] == 1800


@pytest.mark.parametrize("load", [None, "", "0.5 0.4", "a b c", "0.5 0.4 \udcff"])
async def test_cpu_ohne_load(rechner, uhr, load) -> None:
    """Hier fielen mit dem Load auch Auslastung, Kerne und Takt aus."""
    rechner.datei(TAKT.format(0), "1800000\n")
    datei, stand, verlauf = rechner.wurzel / "proc/loadavg", Pruefstand(Cpu), []
    for nr in range(5):
        if nr == 1 and load is None:
            datei.unlink()
        elif nr == 1:
            datei.write_bytes(load.encode("utf-8", "surrogateescape"))
        elif nr == 4:
            datei.write_text("0.50 0.40 0.30 1/200 999\n")
        rechner.cpu(belegt=1000 + nr * 300, leer=9000 + nr * 700)
        cpu = await lesen(stand)
        assert (cpu["kerne"], cpu["takt"]) == (2, 1800)
        assert cpu["auslastung"] == cpu["auslastung_kern"][1] == (30 if nr else None)
        verlauf.append([cpu[f"load_{x}"] for x in (1, 5, 15, "prozent")])
        uhr[0] += 10
    da, fehlt = [0.5, 0.4, 0.3, 25], [None] * 4
    assert verlauf == [da, fehlt, fehlt, fehlt, da]
    # Beginn und Ende stehen je einmal im Log
    assert [was for was, _ in stand.stoerungen] == ["Load", "Load"]
    assert [bool(grund) for _, grund in stand.stoerungen] == [True, False]


async def test_load_nicht_lesbar(rechner, uhr) -> None:
    """Er fehlt allein, die Auslastung läuft weiter, und er kommt von selbst wieder."""
    rechner.datei(TAKT.format(0), "1800000\n")
    stand = Pruefstand(Cpu)
    await lesen(stand)
    for nr, load in enumerate(("", "0.50 0.40 0.30 1/200 999\n"), 1):
        rechner.datei("proc/loadavg", load)
        rechner.cpu(belegt=1000 + nr * 300, leer=9000 + nr * 700)
        uhr[0] += 31
        cpu = await lesen(stand)
        assert fehlend(cpu) == (set() if load else LOAD)
        assert cpu["auslastung"] == cpu["auslastung_kern"][1] == 30


async def test_schnelle_doppelabfrage(rechner, uhr) -> None:
    """Kurz nacheinander gemessen gilt die letzte Rate weiter, statt zu fehlen."""
    stand = Pruefstand(Cpu)
    assert (await lesen(stand))["auslastung"] is None
    uhr[0] += 10
    rechner.cpu(belegt=1300, leer=9700)
    assert (await lesen(stand))["auslastung"] == 30
    uhr[0] += 0.2
    rechner.cpu(belegt=1310, leer=9700)
    assert (await lesen(stand))["auslastung"] == 30
    # Die nächste gilt für die ganze Zeit seit der letzten echten Messung
    uhr[0] += 9.8
    rechner.cpu(belegt=1900, leer=10100)
    assert (await lesen(stand))["auslastung"] == 60
    # Eine halbe Sekunde reicht zum Messen
    uhr[0] += raten.MINDESTABSTAND
    rechner.cpu(belegt=2000, leer=10100)
    assert (await lesen(stand))["auslastung"] == 100


async def test_kerne_kommen_und_gehen(rechner, ohne_pause) -> None:
    """Einer virtuellen Maschine lassen sich Kerne im Betrieb zuteilen und wegnehmen."""
    stand, je_kern = Pruefstand(Cpu), []
    for nr, kerne in enumerate((2, 3, 3, 2)):
        rechner.cpu(belegt=1000 + nr * 100, leer=9000, kerne=kerne)
        cpu = await lesen(stand)
        assert cpu["kerne"] == kerne
        je_kern.append(cpu["auslastung_kern"])
    assert je_kern == [
        {0: None, 1: None},
        {0: 100, 1: 100, 2: None},
        {0: 100, 1: 100, 2: 100},
        {0: 100, 1: 100},
    ]


async def test_zaehler_springt_zurueck_oder_steht(rechner, ohne_pause) -> None:
    """Dann fehlt eine Messung, eine negative Auslastung gibt es nicht."""
    stand, last = Pruefstand(Cpu), []
    for belegt, leer in (
        (1000, 9000),
        (1300, 9700),
        (100, 900),
        (200, 900),
        (200, 900),
    ):
        rechner.cpu(belegt=belegt, leer=leer)
        last.append((await lesen(stand))["auslastung"])
    assert last == [None, 30, None, 100, None]


@pytest.mark.parametrize(
    ("belegt", "leer", "last"), [(2000, 8500, 100), (800, 9700, 0)]
)
async def test_nur_ein_zaehler_sinkt(rechner, ohne_pause, belegt, leer, last) -> None:
    """Bei iowait kommt das laut Kernel vor. Es bleibt trotzdem bei 0 bis 100 %."""
    stand = Pruefstand(Cpu)
    await lesen(stand)
    rechner.cpu(belegt=belegt, leer=leer)
    assert (await lesen(stand))["auslastung"] == last


@pytest.mark.parametrize("zeile", ["Name:", "x \udcff", "", "nas  cifs rw 0 0"])
@pytest.mark.parametrize("datei", ["proc/meminfo", "proc/stat"])
async def test_fremde_defekte_zeile_aendert_nichts(rechner, datei, zeile) -> None:
    """Weder an den Werten noch an der Auswahl."""
    vorher, auswahl = await lesen(), Cpu.kann()
    assert vorher and auswahl
    pfad = rechner.wurzel / datei
    text = f"{zeile}\n{pfad.read_text()}{zeile}"
    pfad.write_bytes(text.encode("utf-8", "surrogateescape"))
    stand = Pruefstand(Cpu)
    assert await lesen(stand) == vorher
    assert Cpu.kann() == auswahl
    assert stand.stoerungen == []


@pytest.mark.parametrize(
    "zeile", ["cpu1", "cpu1 1 2 3 4", "cpu1 1 0 0 x 0", "cpux 1 0 0 1 0"]
)
async def test_eigene_defekte_zeile_kostet_diese_messung(
    rechner, ohne_pause, zeile
) -> None:
    """Sonst stünde dort etwas Falsches, etwa ein Kern zu wenig."""
    stand, last = Pruefstand(Cpu), []
    for nr in range(5):
        rechner.cpu(belegt=1000 + nr * 300, leer=9000 + nr * 700)
        if nr == 2:
            pfad = rechner.wurzel / "proc/stat"
            pfad.write_text(pfad.read_text().replace("cpu1", f"{zeile}\ncpu9"))
        last.append((await lesen(stand)).get("auslastung"))
    assert last == [None, 30, None, 30, 30]


async def test_ein_defektes_modul_trifft_nur_sich(rechner) -> None:
    """Hier das fremde: Der Arbeitsspeicher lässt sich nicht lesen, die CPU schon."""
    (rechner.wurzel / "proc/meminfo").unlink()
    assert (await lesen())["kerne"] == 2
    (rechner.wurzel / "proc/stat").unlink()
    assert await lesen() == {}


async def test_liest_nur_was_im_manifest_steht(rechner) -> None:
    rechner.datei(TAKT.format(0), "1800000\n")
    vorher, kerne = await lesen(), Cpu.teile("auslastung_kern")
    neu = rechner.wurzel.with_name("neu")
    for ort in MANIFEST["ressourcen"]:
        alt, ziel = rechner.wurzel / ort[1:], neu / ort[1:]
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(alt, ziel)
    shutil.rmtree(rechner.wurzel)
    neu.rename(rechner.wurzel)
    assert await lesen() == vorher
    assert Cpu.teile("auslastung_kern") == kerne == {0, 1}


async def test_echter_rechner() -> None:
    """Auf dem Rechner, auf dem die Tests laufen, kommen sinnvolle Werte heraus."""
    assert (await lesen())["kerne"] > 0


# --- Vertrag --------------------------------------------------------------------------


async def test_werte_wie_im_manifest(rechner) -> None:
    """Was dort steht, wird geliefert, und umgekehrt."""
    assert set(await lesen()) == set(WERTE)


def test_auswahl(rechner) -> None:
    """Auslastung gibt es erst ab der zweiten Messung, wählen kann man sie gleich."""
    assert Cpu.kann() == set(WERTE) - {"takt"}
    (rechner.wurzel / "proc/loadavg").unlink()
    assert Cpu.kann() == set(WERTE) - {"takt"} - LOAD
    (rechner.wurzel / "proc/stat").unlink()
    assert Cpu.kann() == set()


def test_raspberry_pi(rechner) -> None:
    """SD-Karte, ein Fühler unter zwei Namen und Takt, aber kein Swap."""
    rechner.datei(TAKT.format(0), "1500000\n")
    assert "takt" in Cpu.kann()


def test_auswahl_haengt_nicht(rechner, haengt) -> None:
    haengt(linux, "text", "scaling_cur_freq")
    rechner.datei(TAKT.format(0), "1500000\n")
    assert Cpu.kann() == set()
    haengt.loesen()
    assert Cpu.kann() == set(WERTE)


def test_nummern_der_eingebauten_kerne(rechner) -> None:
    """Ein abgeschalteter hat noch seinen Ordner, ein weggenommener nicht."""

    def kerne(laufend: int, eingebaut: int) -> set[int]:
        rechner.cpu(belegt=1000, leer=9000, kerne=laufend)
        rechner.eingebaut(eingebaut)
        return Cpu.teile("auslastung_kern")

    assert kerne(4, 4) == {0, 1, 2, 3}
    assert kerne(3, 4) == {0, 1, 2, 3}  # nur abgeschaltet, etwa um Strom zu sparen
    assert kerne(2, 2) == {0, 1}
    # Welche es gibt, lässt sich nicht sagen
    assert kerne(2, 0) == set()
    rechner.eingebaut(2)
    (rechner.wurzel / "proc/stat").unlink()
    assert Cpu.teile("auslastung_kern") == set()


def test_ohne_ziel(rechner) -> None:
    """Die CPU gibt es einmal, und nur die Auslastung je Kern hat Teile."""
    rechner.eingebaut(2)
    assert (Cpu.ziele(), Cpu.ziele_umziehen({"x"})) == ({}, {})
    assert [w for w in WERTE if Cpu.teile(w)] == ["auslastung_kern"]


async def test_starten_und_stoppen(rechner, ohne_pause) -> None:
    """Zu tun ist dabei nichts, also darf auch nichts liegen bleiben."""
    stand = Pruefstand(Cpu, gespeichert={"fremd": 1})
    await stand.starten()
    await lesen(stand)
    for _ in range(2):  # auch zweimal
        await stand.stoppen()
    assert (stand.takte, stand.stoerungen, stand.ereignisse) == ([], [], [])
    assert stand.speicherstand() == {"fremd": 1}


async def test_neues_modul_weiss_nichts_vom_alten(rechner, ohne_pause) -> None:
    """Sonst gälte die erste Auslastung nach einer Pause für die ganze Pause."""
    alt = Pruefstand(Cpu)
    for belegt in (1000, 1300):
        rechner.cpu(belegt=belegt, leer=9000)
        await lesen(alt)
    neu = Pruefstand(Cpu)
    assert neu.block.diagnose() == {}
    rechner.cpu(belegt=1400, leer=9000)
    cpu = await lesen(neu)
    assert (cpu["auslastung"], cpu["auslastung_kern"]) == (None, {0: None, 1: None})
    assert (await lesen(alt))["auslastung"] == 100


async def test_diagnose(rechner) -> None:
    """Zeigt, warum der Takt fehlt: keine Dateien, oder es steht keine Zahl darin."""
    stand = Pruefstand(Cpu)
    await lesen(stand)
    ohne = {"kerne": 2, "takt_aus": None, "takt_von_kernen": 0}
    assert stand.block.diagnose() == ohne
    dateien = "/sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq"
    for nr, text in enumerate(("<unknown>\n", "1800000\n")):
        rechner.datei(TAKT.format(nr), text)
        await lesen(stand)
        mit = {**ohne, "takt_aus": dateien, "takt_von_kernen": nr}
        assert stand.block.diagnose() == mit
