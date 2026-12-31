"""Modul RAM für sich allein, am nachgestellten Rechner."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from custom_components.systempuls.gemeinsam import linux
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.ram import modul
from custom_components.systempuls.module.ram.modul import Ram

GIB = 1024 * 1024  # in KiB, wie /proc/meminfo
MANIFEST = json.loads(Path(modul.__file__).with_name("modul.json").read_text("utf-8"))
WERTE = [wert["key"] for wert in MANIFEST["werte"]]
SWAP = {"swap_gesamt", "swap_belegt", "swap_belegt_prozent"}


async def messen() -> dict[str, Any]:
    """Eine Abfrage mit einem neuen Modul."""
    return (await Pruefstand(Ram).abfragen()).werte


def speicher(rechner, swap: int, swap_frei: int) -> None:
    rechner.datei(
        "proc/meminfo",
        f"MemTotal: {8 * GIB} kB\nMemFree: {GIB} kB\nMemAvailable: {6 * GIB} kB\n"
        f"SwapTotal: {swap} kB\nSwapFree: {swap_frei} kB\n",
    )


def stoeren(rechner, datei: str, zeile: str, statt: str | None = None) -> None:
    """Eine Zeile gegen eine defekte tauschen oder vorn und hinten eine einschieben."""
    pfad = rechner.wurzel / datei
    zeilen = pfad.read_text("utf-8").splitlines()
    if statt:
        zeilen = [zeile if z.startswith(statt) else z for z in zeilen]
    else:
        zeilen = [zeile, *zeilen, zeile]
    pfad.write_bytes("\n".join(zeilen).encode("utf-8", "surrogateescape"))


# --- Messen ---------------------------------------------------------------------------


async def test_ram(rechner) -> None:
    ram = await messen()
    assert (ram["gesamt"], ram["belegt"], ram["verfuegbar"]) == (8192, 2048, 6144)
    assert (ram["belegt_prozent"], ram["frei_prozent"]) == (25.0, 12.5)
    assert ram["swap_gesamt"] is None  # kein Swap eingerichtet


async def test_gerundet_wird_erst_am_ende(rechner) -> None:
    """Zahlen eines echten Rechners. Die Prozente folgen aus den KiB, nicht den MiB."""
    rechner.datei(
        "proc/meminfo",
        "MemTotal: 8216156 kB\nMemFree: 6454540 kB\nMemAvailable: 7511880 kB\n"
        "SwapTotal: 1535 kB\nSwapFree: 1024 kB\n",
    )
    assert await messen() == {
        "gesamt": 8024,
        "belegt": 688,
        "belegt_prozent": 8.6,
        "verfuegbar": 7336,
        "verfuegbar_prozent": 91.4,
        "frei": 6303,
        "frei_prozent": 78.6,
        "swap_gesamt": 1,
        "swap_belegt": 0,
        "swap_belegt_prozent": 33.3,
    }


async def test_swap_kommt_und_geht(rechner) -> None:
    stand = Pruefstand(Ram)
    for gesamt, frei, erwartet in (
        (2 * GIB, GIB // 2, [2048, 1536, 75]),
        (2 * GIB, 2 * GIB, [2048, 0, 0]),
        (0, 0, [None] * 3),  # swapoff
    ):
        speicher(rechner, gesamt, frei)
        werte = (await stand.abfragen()).werte
        assert [werte[k] for k in WERTE if k in SWAP] == erwartet
        assert werte["belegt"] == 2048


@pytest.mark.parametrize("name", ["MemTotal", "MemFree", "MemAvailable", "SwapFree"])
async def test_ram_luecke_statt_falscher_werte(rechner, name) -> None:
    """Ohne „SwapFree“ stünde dort sonst, der Swap sei voll."""
    rechner.datei(
        "proc/meminfo",
        "MemTotal: 8000 kB\nMemFree: 1000 kB\nMemAvailable: 6000 kB\n"
        "SwapTotal: 4000 kB\nSwapFree: 3000 kB\n",
    )
    assert (await messen())["swap_belegt_prozent"] == 25
    stoeren(rechner, "proc/meminfo", f"{name}: ? kB", statt=name)
    assert await messen() == {}


@pytest.mark.parametrize("zeile", ["Name:", "x \udcff", "", "nas  cifs rw 0 0"])
@pytest.mark.parametrize("datei", ["proc/meminfo", "proc/stat"])
async def test_fremde_defekte_zeile_aendert_nichts(rechner, datei, zeile) -> None:
    """Weder an den Werten noch an der Auswahl."""
    vorher, auswahl = await messen(), Ram.kann()
    assert vorher and auswahl
    stoeren(rechner, datei, zeile)
    stand = Pruefstand(Ram)
    assert (await stand.abfragen()).werte == vorher
    assert Ram.kann() == auswahl
    assert stand.stoerungen == []


async def test_ein_defektes_modul_trifft_nur_sich(rechner) -> None:
    """Hier das eigene: Ohne /proc/meminfo fehlt alles, mit ihr kommt es wieder."""
    stand, datei = Pruefstand(Ram), rechner.wurzel / "proc/meminfo"
    vorher, text = (await stand.abfragen()).werte, datei.read_text()
    (rechner.wurzel / "proc/stat").unlink()  # gehört der CPU
    assert (await stand.abfragen()).werte == vorher
    datei.unlink()
    assert (await stand.abfragen()).werte == {}
    datei.write_text(text)
    assert (await stand.abfragen()).werte == vorher


async def test_liest_nur_was_im_manifest_steht(rechner) -> None:
    vorher = await messen()
    texte = {d: (rechner.wurzel / d[1:]).read_text() for d in MANIFEST["ressourcen"]}
    shutil.rmtree(rechner.wurzel)
    for datei, text in texte.items():
        rechner.datei(datei[1:], text)
    assert await messen() == vorher


async def test_echter_rechner() -> None:
    """Auf dem Rechner, auf dem die Tests laufen, kommen sinnvolle Werte heraus."""
    assert 0 < (await messen())["belegt_prozent"] < 100


# --- Vertrag --------------------------------------------------------------------------


async def test_werte_wie_im_manifest(rechner) -> None:
    """Was dort steht, wird geliefert, und umgekehrt."""
    assert set(await messen()) == set(WERTE)


def test_auswahl(rechner) -> None:
    assert Ram.kann() == set(WERTE) - SWAP
    speicher(rechner, 2 * GIB, GIB)
    assert Ram.kann() == set(WERTE)
    (rechner.wurzel / "proc/meminfo").unlink()
    assert Ram.kann() == set()


def test_raspberry_pi(rechner) -> None:
    """SD-Karte, ein Fühler unter zwei Namen und Takt, aber kein Swap."""
    assert "swap_gesamt" not in Ram.kann()


def test_auswahl_haengt_nicht(rechner, haengt) -> None:
    haengt(linux, "zeilen", "/proc/meminfo")
    assert Ram.kann() == set()
    haengt.loesen()
    assert "belegt" in Ram.kann()


def test_ohne_ziel(rechner) -> None:
    """RAM gibt es einmal je Rechner, da ist nichts auszuwählen."""
    assert (Ram.ziele(), Ram.ziele_umziehen({"x"})) == ({}, {})
    assert Ram.teile("belegt") == set()


async def test_starten_und_stoppen(rechner) -> None:
    """Zu tun ist dabei nichts, also darf auch nichts liegen bleiben."""
    stand = Pruefstand(Ram, gespeichert={"fremd": 1})
    await stand.starten()
    vorher = await stand.abfragen()
    for _ in range(2):  # auch zweimal
        await stand.stoppen()
    assert (stand.takte, stand.stoerungen, stand.ereignisse) == ([], [], [])
    assert stand.speicherstand() == {"fremd": 1}
    neu = Pruefstand(Ram)
    await neu.starten()
    assert await neu.abfragen() == vorher


async def test_selbsttest(rechner) -> None:
    stand = Pruefstand(Ram, angehakt=["belegt", "swap_belegt"])
    (punkt,) = await stand.block.selbsttest()
    assert (punkt.gut, punkt.text) == (False, "swap_belegt")
    speicher(rechner, 2 * GIB, GIB)
    (punkt,) = await stand.block.selbsttest()
    assert punkt.gut


async def test_diagnose(rechner) -> None:
    """Zeigt, welche Zeile fehlt. Ein neues Modul weiß davon noch nichts."""
    stand = Pruefstand(Ram)
    await stand.abfragen()
    erwartet = {
        "MemTotal": 8 * GIB,
        "MemFree": GIB,
        "MemAvailable": 6 * GIB,
        "SwapTotal": 0,
        "SwapFree": 0,
    }
    assert stand.block.diagnose() == erwartet
    stoeren(rechner, "proc/meminfo", "MemFree: ? kB", statt="MemFree")
    await stand.abfragen()
    assert stand.block.diagnose() == {**erwartet, "MemFree": None}
    assert Pruefstand(Ram).block.diagnose() == dict.fromkeys(erwartet)
