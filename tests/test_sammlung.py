"""Fälle aus der Testideen-Sammlung, die es hier noch nicht gab."""

from __future__ import annotations

import asyncio
import copy
import errno
import logging
import os
import re
import threading
import time
from datetime import timedelta
from pathlib import Path

import pytest
import yaml
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import CoreState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from test_integration import (
    DOMAIN,
    MODULE,
    async_fire_time_changed,
    auswaehlen,
    einrichten,
    ids,
    klasse,
    modul,
    weiter,
)

GIB = 1024 * 1024
KENNUNG = "hwmon:coretemp:Package id 0"
README = Path(__file__).parent.parent / "README.md"

# --- Speicherdatei ---------------------------------------------------------------------

GUT = {"1": [40.0, 3600.0, 71.0, 3700.0]}
JETZT = int(time.time() // 3600)
UNSINN = {
    "gar kein Verzeichnis": lambda d: ["kaputt"],
    "Verlauf ist ein Text": lambda d: d | {"verlauf": "kaputt"},
    "Verlauf ist eine Liste": lambda d: d | {"verlauf": [1, 2]},
    "Fühler ohne Stunden": lambda d: d | {"verlauf": {KENNUNG: None}},
    "Stunde ist keine Zahl": lambda d: d | {"verlauf": {KENNUNG: {"abc": GUT["1"]}}},
    "Stunde mit Sonderziffer": lambda d: d | {"verlauf": {KENNUNG: {"²": GUT["1"]}}},
    "Stunde weit hinter allem": lambda d: (
        d | {"verlauf": {KENNUNG: {"9" * 5000: GUT["1"]}}}
    ),
    "zu wenig Zahlen": lambda d: d | {"verlauf": {KENNUNG: {"1": [40.0, 3600.0]}}},
    "Text statt Zahl": lambda d: (
        d | {"verlauf": {KENNUNG: {"1": ["40", 3600.0, 71.0, 3700.0]}}}
    ),
    "leere Zahl": lambda d: (
        d | {"verlauf": {KENNUNG: {"1": [None, 3600.0, 71.0, 3700.0]}}}
    ),
    "keine Zahl (NaN)": lambda d: (
        d | {"verlauf": {KENNUNG: {"1": [float("nan"), 3600.0, 71.0, 3700.0]}}}
    ),
    "Zeit im Jahr 300000": lambda d: (
        d | {"verlauf": {KENNUNG: {"1": [40.0, 1e13, 71.0, 1e13]}}}
    ),
    "Stunde im Jahr 13000": lambda d: (
        d | {"verlauf": {KENNUNG: {"99999999": [40.0, 99999999 * 3600.0] * 2}}}
    ),
    "führende Null": lambda d: (
        d | {"verlauf": {KENNUNG: {f"0{JETZT}": _stunde(JETZT, JETZT)}}}
    ),
    "Höchstwert aus der Zukunft": lambda d: (
        d | {"verlauf": {KENNUNG: {f"{JETZT - 1}": _stunde(JETZT - 1, JETZT + 5)}}}
    ),
    "Tiefstwert aus der Stunde davor": lambda d: (
        d | {"verlauf": {KENNUNG: {f"{JETZT - 1}": _stunde(JETZT - 2, JETZT - 1)}}}
    ),
    "heißer als möglich": lambda d: (
        d | {"verlauf": {KENNUNG: {f"{JETZT - 1}": _stunde(JETZT - 1, max_grad=999)}}}
    ),
    "kälter als möglich": lambda d: (
        d | {"verlauf": {KENNUNG: {f"{JETZT - 1}": _stunde(JETZT - 1, min_grad=-273)}}}
    ),
    "sauber ist eine Zahl": lambda d: d | {"sauber": 0},
}


def _stunde(
    tief: int, hoch: int | None = None, min_grad: float = 20, max_grad: float = 90
) -> list[float]:
    """Min am Ende der einen Stunde, Max am Ende der anderen."""
    hoch = tief if hoch is None else hoch
    return [min_grad, tief * 3600 + 3599.0, max_grad, hoch * 3600 + 3599.0]


@pytest.mark.parametrize("art", UNSINN)
async def test_unsinn_in_der_speicherdatei(
    hass, rechner, freezer, hass_storage, caplog, art
) -> None:
    entry = await einrichten(hass, ["temperatur", "ram", "laufzeit"])
    speicher = f"{DOMAIN}.{entry.entry_id}"
    await hass.config_entries.async_unload(entry.entry_id)
    kaputt = UNSINN[art](copy.deepcopy(hass_storage[speicher]["data"]))
    hass_storage[speicher]["data"] = kaputt
    caplog.clear()

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    e = ids(hass, entry)
    for wert in ("temperatur_aktuell", "temperatur_max_7_tage", "ram_belegt"):
        assert hass.states.get(e[wert]).state not in ("unavailable", "unknown")
    assert hass.states.get(e["temperatur_max_7_tage"]).state == "45.0"
    assert hass.states.get(e["laufzeit_unsauber_beendet"]).state == "off"
    assert caplog.text.count("unbrauchbar") == 1
    # Home Assistant selbst schreibt für NaN ein null
    aufgehoben = repr(hass_storage[f"{speicher}.unlesbar"]["data"])
    assert aufgehoben == repr(kaputt).replace("nan", "None")

    # Danach ist die Datei wieder in Ordnung
    caplog.clear()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert "unbrauchbar" not in caplog.text

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not [k for k in hass_storage if k.startswith(DOMAIN)]


async def test_gesunde_datei_macht_keinen_wirbel(
    hass, rechner, freezer, hass_storage, caplog
) -> None:
    entry = await einrichten(hass)
    for _ in range(3):
        await weiter(hass, freezer, 3700)
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert "unbrauchbar" not in caplog.text
    assert not [k for k in hass_storage if k.endswith(".unlesbar")]


# --- Laufwerk mit Lesefehler -------------------------------------------------------------


async def test_lesefehler_steht_einmal_im_log(
    hass, rechner, freezer, monkeypatch, caplog
) -> None:
    caplog.set_level(logging.INFO)
    entry = await einrichten(hass, ["datentraeger", "ram"])
    e = ids(hass, entry)
    echt, kaputt = os.statvfs, False

    def statvfs(ort):
        if kaputt and str(ort).endswith("config"):
            raise OSError(errno.EIO, "Input/output error")
        return echt(ort)

    monkeypatch.setattr(os, "statvfs", statvfs)
    for _ in range(2):
        caplog.clear()
        kaputt = True
        for _ in range(3):
            await weiter(hass, freezer)
        assert hass.states.get(e["datentraeger_belegt"]).state == "unavailable"
        assert hass.states.get(e["ram_belegt"]).state != "unavailable"
        zeilen = [r for r in caplog.records if "/config" in r.getMessage()]
        assert [r.levelname for r in zeilen] == ["WARNING"]
        assert "Input/output error" in zeilen[0].getMessage()

        caplog.clear()
        kaputt = False
        for _ in range(3):
            await weiter(hass, freezer)
        assert hass.states.get(e["datentraeger_belegt"]).state != "unavailable"
        zeilen = [r for r in caplog.records if "/config" in r.getMessage()]
        assert [r.levelname for r in zeilen] == ["INFO"]


async def test_dialoge_trotz_haengendem_laufwerk(hass, rechner, haengt) -> None:
    """Hinzufügen und Ändern gehen auf, auch wenn das Laufwerk nie antwortet."""
    entry = await einrichten(hass, ["datentraeger"])
    sub, flows = modul(entry, "datentraeger"), hass.config_entries.subentries
    haengt(os, "statvfs", "config")
    haengt(Path, "is_dir", "Müllers Platte")
    async with asyncio.timeout(5):
        f = await flows.async_init(
            (entry.entry_id, "datentraeger"),
            context={"source": "reconfigure", "subentry_id": sub.subentry_id},
        )
        (werte,) = f["data_schema"].schema
        assert werte.default() == list(sub.data["werte"])  # nichts geht verloren
        f = await flows.async_init(
            (entry.entry_id, "datentraeger"), context={"source": "user"}
        )
        assert f["reason"] == "alle_vergeben"  # was nicht antwortet, fehlt


async def test_defekte_zeilen_im_betrieb(hass, rechner, freezer, caplog) -> None:
    """In jeder Tabelle aus /proc eine: Trotzdem laufen alle Werte weiter."""
    entry = await einrichten(hass, ["ram", "cpu", "datentraeger", "netzwerk"])
    e = ids(hass, entry)
    for nr, tabellen in enumerate(
        ((), ("meminfo", "stat", "diskstats", "self/mounts", "net/dev", "net/route"))
    ):
        rechner.cpu(belegt=1300 + nr * 100, leer=9700)
        for tabelle in tabellen:
            with (rechner.wurzel / "proc" / tabelle).open("a") as datei:
                datei.write("defekt:\n")
        await weiter(hass, freezer)
        fehlt = [k for k, x in e.items() if hass.states.get(x).state == "unavailable"]
        assert fehlt == []
    assert "nicht lesbar" not in caplog.text


# --- Hardware, die fehlt oder dazukommt ---------------------------------------------------


async def test_anschluss_fehlt_beim_start(hass, rechner, freezer) -> None:
    """Ein USB-Adapter oder VPN ist oft erst nach Home Assistant da."""
    entry = await einrichten(hass, ["netzwerk", "ram"])
    e = ids(hass, entry)
    netz = (rechner.wurzel / "proc/net/dev").read_text()
    ohne = "\n".join(z for z in netz.split("\n") if not z.startswith("end0"))
    await hass.config_entries.async_unload(entry.entry_id)
    rechner.datei("proc/net/dev", ohne)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(e["netzwerk_empfangen_gesamt"]).state == "unavailable"
    assert hass.states.get(e["ram_belegt"]).state != "unavailable"

    rechner.datei("proc/net/dev", netz)
    await weiter(hass, freezer)
    assert float(hass.states.get(e["netzwerk_empfangen_gesamt"]).state) > 0
    assert ids(hass, entry) == e


async def test_swap(hass, rechner, freezer) -> None:
    def speicher(gesamt, frei) -> None:
        rechner.datei(
            "proc/meminfo",
            f"MemTotal: {8 * GIB} kB\nMemFree: {GIB} kB\nMemAvailable: {6 * GIB} kB\n"
            f"SwapTotal: {gesamt} kB\nSwapFree: {frei} kB\n",
        )

    speicher(2 * GIB, GIB // 2)
    entry = await einrichten(hass, ["ram"])
    swap = ["swap_gesamt", "swap_belegt", "swap_belegt_prozent"]
    f = await auswaehlen(hass, entry, "ram", werte=["belegt", *swap])
    assert f["reason"] == "reconfigure_successful"

    def stand():
        e = ids(hass, entry)
        return [hass.states.get(e[f"ram_{k}"]).state for k in swap]

    assert [float(x) for x in stand()] == [2, 1.5, 75]
    speicher(2 * GIB, 2 * GIB)
    await weiter(hass, freezer)
    assert [float(x) for x in stand()] == [2, 0, 0]
    speicher(0, 0)  # swapoff
    await weiter(hass, freezer)
    assert stand() == ["unavailable"] * 3
    assert hass.states.get(ids(hass, entry)["ram_belegt"]).state != "unavailable"


# --- Einrichten, entfernen, neu laden --------------------------------------------------


@pytest.mark.parametrize("art", ["datentraeger", "netzwerk", "cpu", "temperatur"])
async def test_nichts_gewaehlt_und_dann_doch(hass, rechner, art) -> None:
    entry = await einrichten(hass, [])
    flows = hass.config_entries.subentries
    f = await flows.async_init((entry.entry_id, art), context={"source": "user"})
    if (ziel := MODULE[art].ziel) and ziel.eigener_schritt:
        (feld,) = f["data_schema"].schema
        f = await flows.async_configure(f["flow_id"], {feld.schema: feld.default()})
    mehr = {"fuehler": KENNUNG} if art == "temperatur" else {}
    f = await flows.async_configure(f["flow_id"], {**mehr, "werte": []})
    assert f["errors"] == {"werte": "nichts_gewaehlt"}
    assert not entry.subentries

    werte = next(k for k in f["data_schema"].schema if k.schema == "werte")
    auswahl = f["data_schema"].schema[werte].config["options"]
    f = await flows.async_configure(f["flow_id"], {**mehr, "werte": auswahl[:1]})
    await hass.async_block_till_done()
    assert f["type"] == "create_entry"
    assert modul(entry, art).data["werte"] == auswahl[:1]
    assert len(ids(hass, entry)) >= 1


@pytest.mark.parametrize(
    ("art", "grund"),
    [
        ("datentraeger", "alle_vergeben"),
        ("netzwerk", "alle_vergeben"),
        ("temperatur", "alle_fuehler_vergeben"),
        ("cpu", "already_configured"),
    ],
)
async def test_nichts_mehr_auszuwaehlen(hass, rechner, art, grund) -> None:
    """Der Dialog sagt das, statt eine leere Liste zu zeigen."""
    entry = await einrichten(hass, [])
    flows = hass.config_entries.subentries
    for _ in range(10):
        f = await flows.async_init((entry.entry_id, art), context={"source": "user"})
        if f["type"] == "abort":
            break
        while f["type"] == "form":
            angaben = {}
            for k, feld in f["data_schema"].schema.items():
                angaben[k.schema] = k.default() or feld.config["options"][:1]
            f = await flows.async_configure(f["flow_id"], angaben)
        assert f["type"] == "create_entry"
        await hass.async_block_till_done()
    assert (f["type"], f["reason"]) == ("abort", grund)
    ziele = [s.unique_id for s in entry.subentries.values()]
    assert ziele and len(ziele) == len(set(ziele))


async def test_entfernen_waehrend_home_assistant_startet(
    hass, rechner, freezer, hass_storage, caplog
) -> None:
    entry = await einrichten(hass)
    await hass.config_entries.async_unload(entry.entry_id)
    hass.set_state(CoreState.starting)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.config_entries.async_remove(entry.entry_id)
    hass.set_state(CoreState.running)
    await weiter(hass, freezer, 400)
    _nichts_uebrig(hass, hass_storage, entry)
    assert "Traceback" not in caplog.text


async def test_entfernen_waehrend_ein_laufwerk_haengt(
    hass, rechner, hass_storage, monkeypatch, caplog
) -> None:
    entry = await einrichten(hass, ["datentraeger", "temperatur"])
    weiter_gehts, echt = threading.Event(), os.statvfs

    def statvfs(ort):
        weiter_gehts.wait(10)
        return echt(ort)

    monkeypatch.setattr(os, "statvfs", statvfs)
    monkeypatch.setattr(klasse("datentraeger"), "ZEITLIMIT_ABFRAGE", 0.05)
    await entry.runtime_data.abfrage.async_refresh()
    await hass.config_entries.async_remove(entry.entry_id)
    weiter_gehts.set()
    # Mit gestellter Uhr liefe das Zeitlimit oben nicht ab
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=400))
    await hass.async_block_till_done(wait_background_tasks=True)
    _nichts_uebrig(hass, hass_storage, entry)
    assert "Traceback" not in caplog.text


def _nichts_uebrig(hass, hass_storage, entry) -> None:
    assert not hass.config_entries.async_entries(DOMAIN)
    assert not [k for k in hass_storage if k.startswith(DOMAIN)]
    assert not er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert not dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert not [s for s in hass.states.async_all() if "ha_server" in s.entity_id]


async def test_entfernen_und_neu_hinzufuegen(hass, rechner, freezer) -> None:
    entry = await einrichten(hass)
    vorher = sorted(ids(hass, entry).values())
    rechner.fuehler(1, "coretemp", 80000, label="Package id 0")
    await weiter(hass, freezer)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    rechner.fuehler(1, "coretemp", 45000, label="Package id 0")
    entry = await einrichten(hass)
    e = ids(hass, entry)
    assert sorted(e.values()) == vorher
    assert hass.states.get(e["temperatur_max_7_tage"]).state == "45.0"


async def test_zwanzigmal_neu_laden(hass, rechner, freezer) -> None:
    """Es bleibt nichts liegen, was mit jedem Mal mehr würde."""
    entry = await einrichten(hass)

    async def neu_laden(anzahl):
        for _ in range(anzahl):
            assert await hass.config_entries.async_reload(entry.entry_id)
            await hass.async_block_till_done()
            assert entry.state is ConfigEntryState.LOADED

    await neu_laden(1)
    zuhoerer = dict(hass.bus.async_listeners())
    entitaeten = len(hass.states.async_all())
    am_koordinator = len(entry.runtime_data.abfrage._listeners)
    await neu_laden(20)
    await weiter(hass, freezer)
    # Weniger dürfen es werden: Home Assistant speichert nebenher seine Register
    mehr = {k: v for k, v in hass.bus.async_listeners().items() if v > zuhoerer[k]}
    assert mehr == {}
    assert len(hass.states.async_all()) == entitaeten
    assert len(entry.runtime_data.abfrage._listeners) == am_koordinator


# --- README -------------------------------------------------------------------------------


async def test_beispielkarte_aus_der_readme(hass, rechner) -> None:
    """Die Namen darin gibt es bei der üblichen Einrichtung auf Deutsch wirklich."""
    bloecke = re.findall(
        r"^ *```yaml\n(.*?)^ *```", README.read_text("utf-8"), re.DOTALL | re.MULTILINE
    )
    karten = [yaml.safe_load(b) for b in bloecke]
    assert [k["type"] for k in karten] == ["custom:systempuls-board", "vertical-stack"]

    genannt = set(re.findall(r"\b(?:sensor|binary_sensor)\.\w+", bloecke[1]))
    # Der Anschluss heißt auf jedem Rechner anders
    for datei in ("proc/net/dev", "proc/net/route"):
        text = (rechner.wurzel / datei).read_text().replace("end0", "enp1s0")
        rechner.datei(datei, text)
    hass.config.language = "de"
    entry = await einrichten(hass)
    assert len(genannt) == 10
    assert genannt - set(ids(hass, entry).values()) == set()
