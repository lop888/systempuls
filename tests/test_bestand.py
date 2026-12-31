"""Was ein Nutzer von 0.3.9 hatte, hat er danach noch genauso: Aufnahme und Vergleich.

Die Aufnahme bestand_039.json stammt aus der unveränderten Fassung 0.3.9 (Tag v0.3.9). Dieser
Test benutzt nur, was Home Assistant von außen sieht: Dialoge, Entitäten, Geräte, Zustände,
Speicherdatei und Board. Er läuft deshalb auf beiden Fassungen.

    BESTAND_SCHREIBEN=1 pytest tests/test_bestand.py      nur auf 0.3.9: neu aufnehmen
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations
from homeassistant.setup import async_setup_component

try:
    from pytest_homeassistant.common import async_fire_time_changed
except ImportError:  # Home Assistant vor 2026.12
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

try:
    from probatio import to_field_list as felder_von
except ImportError:  # Home Assistant vor 2026.12
    from voluptuous_serialize import convert as felder_von

DOMAIN = "systempuls"
AUFNAHME = Path(__file__).parent / "bestand_039.json"
SCHREIBEN = bool(os.environ.get("BESTAND_SCHREIBEN"))
ANFANG = "2026-12-24T12:00:00+00:00"
MODULE = ("ram", "cpu", "temperatur", "datentraeger", "netzwerk", "laufzeit")
# Seit so vielen Sekunden läuft der nachgestellte Rechner, HA startete eine Stunde danach
UPTIME = 360000.5


@pytest.fixture
def umgebung(hass, rechner, freezer, monkeypatch):
    """Immer dieselbe Uhr und derselbe Rechner, sonst wäre jede Aufnahme anders."""
    freezer.move_to(ANFANG)
    monkeypatch.setattr(time, "clock_gettime", lambda _: UPTIME)
    ticks = os.sysconf("SC_CLK_TCK")
    felder = ["S", *(["0"] * 18), str(3600 * ticks), *(["0"] * 10)]
    rechner.datei("proc/self/stat", f"4711 (python3) {' '.join(felder)}\n")
    rechner.datei("proc/uptime", f"{UPTIME} 1.0\n")
    rechner.datei(
        "proc/meminfo",
        "MemTotal: 16384000 kB\nMemFree: 1024000 kB\nMemAvailable: 12288000 kB\n"
        "SwapTotal: 2048000 kB\nSwapFree: 1536000 kB\n",
    )
    for nr, takt in enumerate((800000, 1200000)):
        rechner.datei(
            f"sys/devices/system/cpu/cpu{nr}/cpufreq/scaling_cur_freq", f"{takt}\n"
        )
    monkeypatch.setattr(os, "statvfs", _platte)
    return rechner


def _platte(ort):
    """Belegung hinge sonst an der Platte, auf der die Tests laufen."""
    gross = 500_000 if str(ort).endswith("config") else 2_000_000
    return os.statvfs_result(
        (4096, 4096, gross, gross // 2, gross // 2 - 1000, 1, 1, 1, 0, 255)
    )


@pytest.fixture
async def oberflaeche(hass) -> None:
    assert await async_setup_component(hass, "http", {})
    hass.http.app._router.freeze = lambda: None
    hass.data[frontend.DATA_EXTRA_MODULE_URL] = frontend.UrlManager(
        lambda art, url: None, []
    )
    hass.config.components.add("frontend")


def formular(schritt) -> dict:
    """So, wie es die Oberfläche bekommt."""
    felder = felder_von(schritt["data_schema"], custom_serializer=cv.custom_serializer)
    return {
        "schritt": schritt["step_id"],
        "felder": felder,
        "fehler": schritt["errors"] or {},
        "platzhalter": dict(schritt["description_placeholders"] or {}),
    }


async def durchlaufen(hass, entry, art, *eingaben, aendern=None) -> list[dict]:
    """Ein Modul-Dialog: jedes Formular und zum Schluss das Ergebnis."""
    flows = hass.config_entries.subentries
    kontext = {"source": "user"}
    if aendern:
        kontext = {"source": "reconfigure", "subentry_id": aendern.subentry_id}
    f = await flows.async_init((entry.entry_id, art), context=kontext)
    erg = []
    for eingabe in eingaben:
        erg.append(formular(f))
        f = await flows.async_configure(f["flow_id"], eingabe)
    await hass.async_block_till_done(wait_background_tasks=True)
    ende = {"art": str(f["type"].value), "grund": f.get("reason")}
    if ende["art"] == "create_entry":
        ende |= {
            "titel": f["title"],
            "daten": dict(f["data"]),
            "kennung": f["unique_id"],
        }
    elif ende["art"] == "form":
        ende = formular(f)
    return [*erg, ende]


def entitaeten(hass, entry) -> dict:
    """Alles, was Home Assistant über die Entitäten weiß, ohne die zufälligen Nummern."""
    namen = {
        s.subentry_id: f"{s.subentry_type}:{s.unique_id}"
        for s in entry.subentries.values()
    }
    geraete = dr.async_get(hass)
    erg = {}
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        sub, _, rest = e.unique_id.partition("-")
        g = geraete.async_get(e.device_id)
        erg[e.entity_id] = {
            "kennung": f"{namen[sub]}-{rest}",
            "modul": namen[e.config_subentry_id],
            "text": e.translation_key,
            "name": e.original_name,
            "mit_geraetenamen": e.has_entity_name,
            "symbol": e.original_icon,
            "klasse": e.original_device_class,
            "einheit": e.unit_of_measurement,
            "art": dict(e.capabilities or {}),
            "anzeige": {k: dict(v) for k, v in e.options.items()},
            "aus": e.disabled_by,
            "geraet": {
                "name": g.name,
                "hersteller": g.manufacturer,
                "modell": g.model,
                "hw": g.hw_version,
                "haengt_an": g.via_device_id
                and geraete.async_get(g.via_device_id).name,
            },
        }
    return erg


def zustaende(hass, entry) -> dict:
    erg = {}
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        s = hass.states.get(e.entity_id)
        erg[e.entity_id] = s and [
            s.state,
            json.loads(json.dumps(s.attributes, default=str)),
        ]
    return erg


def vergleiche(name: str, jetzt) -> None:
    jetzt = json.loads(json.dumps(jetzt, default=str))
    alle = json.loads(AUFNAHME.read_text("utf-8")) if AUFNAHME.exists() else {}
    if SCHREIBEN:
        alle[name] = jetzt
        text = json.dumps(alle, ensure_ascii=False, indent=1, sort_keys=True)
        AUFNAHME.write_text(text + "\n", "utf-8")
        return
    assert jetzt == alle[name]


async def _weiter(hass, freezer, sekunden) -> None:
    freezer.tick(sekunden)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def alles_andocken(hass, entry) -> dict:
    """Jedes Modul mit allen Werten, die es gibt, dazu ein zweiter Fühler und so weiter."""
    dialoge = {}
    fuehler = "hwmon:nvme:Composite"
    platte, wlan = "/media/Müllers Platte", "wlan0"
    dialoge["temperatur dazu"] = await durchlaufen(
        hass,
        entry,
        "temperatur",
        {"fuehler": fuehler, "werte": []},
        {"fuehler": fuehler, "werte": ["aktuell", "max_7_tage", "min_7_tage"]},
    )
    dialoge["datentraeger dazu"] = await durchlaufen(
        hass,
        entry,
        "datentraeger",
        {"ziel": platte},
        {"werte": []},
        {"werte": ["belegt_prozent", "frei"]},
    )
    dialoge["netzwerk dazu"] = await durchlaufen(
        hass, entry, "netzwerk", {"ziel": wlan}, {"werte": ["empfangen", "senden"]}
    )
    for art in ("ram", "cpu", "laufzeit"):
        dialoge[f"{art} doppelt"] = await durchlaufen(hass, entry, art)
    for sub in list(entry.subentries.values()):
        flows = hass.config_entries.subentries
        f = await flows.async_init(
            (entry.entry_id, sub.subentry_type),
            context={"source": "reconfigure", "subentry_id": sub.subentry_id},
        )
        name = f"{sub.subentry_type}:{sub.unique_id} ändern"
        dialoge[name] = formular(f)
        auswahl = next(x for x in dialoge[name]["felder"] if x["name"] == "werte")[
            "selector"
        ]["select"]["options"]
        eingabe = {"werte": auswahl}
        if "fuehler" in sub.data:
            eingabe["fuehler"] = sub.data["fuehler"]
        f = await flows.async_configure(f["flow_id"], eingabe)
        assert f["reason"] == "reconfigure_successful"
        await hass.async_block_till_done(wait_background_tasks=True)
    return dialoge


async def _einrichten(hass, module=MODULE, **mehr):
    flows = hass.config_entries.flow
    f = await flows.async_init(DOMAIN, context={"source": "user"})
    erstes = formular(f)
    f = await flows.async_configure(
        f["flow_id"],
        {"name": "HA-Server", "intervall": 30, "module": list(module), **mehr},
    )
    assert f["type"] == "create_entry"
    await hass.async_block_till_done(wait_background_tasks=True)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.state is ConfigEntryState.LOADED
    return entry, erstes


def _eintrag(entry) -> dict:
    return {
        "titel": entry.title,
        "daten": dict(entry.data),
        "optionen": dict(entry.options),
        "version": entry.version,
        "kennung": entry.unique_id,
        "module": [
            [s.subentry_type, s.unique_id, s.title, dict(s.data)]
            for s in entry.subentries.values()
        ],
    }


async def test_voreinstellung(hass, umgebung, freezer) -> None:
    """Was jemand bekommt, der bei der Einrichtung nur bestätigt."""
    entry, erstes = await _einrichten(hass)
    vergleiche("Einrichtung: Formular", erstes)
    vergleiche("Einrichtung: Eintrag", _eintrag(entry))
    vergleiche("Einrichtung: Entitäten", entitaeten(hass, entry))
    vergleiche("Einrichtung: Zustände", zustaende(hass, entry))


async def test_alle_werte(hass, umgebung, freezer, hass_storage) -> None:
    """Jeder Wert jedes Moduls, über mehrere Abfragen."""
    entry, _ = await _einrichten(hass)
    vergleiche("Alles: Dialoge", await alles_andocken(hass, entry))
    vergleiche("Alles: Eintrag", _eintrag(entry))
    vergleiche("Alles: Entitäten", entitaeten(hass, entry))
    verlauf = [zustaende(hass, entry)]
    rechner = umgebung
    for nr in range(1, 4):
        rechner.cpu(belegt=1000 + 300 * nr, leer=9000 + 700 * nr)
        rechner.platte(2048 + 60_000 * nr, 4096 + 90_000 * nr, 1000 + 4000 * nr)
        rechner.netz(10**9 + 40_000_000 * nr, 10**8 + 9_000_000 * nr)
        rechner.fuehler(1, "coretemp", 45000 + 2500 * nr, label="Package id 0")
        rechner.fuehler(0, "nvme", 38850 - 1000 * nr, label="Composite")
        await _weiter(hass, freezer, 31)
        verlauf.append(zustaende(hass, entry))
    vergleiche("Alles: Zustände", verlauf)

    await _weiter(hass, freezer, 301)  # so lange wartet das Speichern
    inhalt = hass_storage[f"{DOMAIN}.{entry.entry_id}"]
    assert inhalt["data"].pop("prozess")
    vergleiche("Alles: Speicher im Betrieb", inhalt["data"])
    assert await hass.config_entries.async_unload(entry.entry_id)
    inhalt = hass_storage[f"{DOMAIN}.{entry.entry_id}"]
    kopie = {k: v for k, v in inhalt["data"].items() if k != "prozess"}
    vergleiche("Alles: Speicher danach", [inhalt["version"], kopie])
    vergleiche("Alles: Zustände nach dem Entladen", zustaende(hass, entry))
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    vergleiche(
        "Alles: Reste nach dem Entfernen", [k for k in hass_storage if DOMAIN in k]
    )


async def test_nichts_messbar(hass, umgebung, freezer) -> None:
    """Fallen alle Dateien weg, stehen dieselben Entitäten auf „nicht verfügbar“."""
    entry, _ = await _einrichten(hass)
    await alles_andocken(hass, entry)
    for datei in (
        "proc/meminfo",
        "proc/stat",
        "proc/net/dev",
        "proc/self/mounts",
        "proc/uptime",
        "proc/self/stat",
        "sys/class/hwmon/hwmon0/temp1_input",
        "sys/class/hwmon/hwmon1/temp1_input",
    ):
        (umgebung.wurzel / datei).unlink()
    await _weiter(hass, freezer, 31)
    vergleiche("Ausfall: Zustände", zustaende(hass, entry))


@pytest.mark.parametrize("sprache", ["de", "en", "ka", "sr-Latn"])
async def test_namen(hass, umgebung, sprache) -> None:
    """Alle Texte, die Home Assistant zu Systempuls kennt."""
    erg = {}
    for art in ("config", "options", "config_subentries", "selector", "entity"):
        erg |= await async_get_translations(hass, sprache, art, [DOMAIN])
    vergleiche(f"Texte {sprache}", erg)


async def test_board(hass, umgebung, oberflaeche) -> None:
    entry, _ = await _einrichten(hass, ["ram"])
    erg = {}
    for wahl in ("klar", "karte", "aquarium", "aus"):
        f = await hass.config_entries.options.async_init(entry.entry_id)
        if wahl == "klar":
            vergleiche("Einstellungen: Formular", formular(f))
        f = await hass.config_entries.options.async_configure(
            f["flow_id"], {"intervall": 45, "board": wahl}
        )
        await hass.async_block_till_done(wait_background_tasks=True)
        panel = hass.data.get(frontend.DATA_PANELS, {}).get("systempuls")
        karten = hass.data[frontend.DATA_EXTRA_MODULE_URL].urls
        erg[wahl] = {
            "optionen": dict(entry.options),
            "seite": panel
            and [
                panel.component_name,
                panel.sidebar_title,
                panel.sidebar_icon,
                panel.require_admin,
                panel.config["design"],
                panel.config["_panel_custom"]["name"],
                panel.config["_panel_custom"]["module_url"].partition("?")[0],
            ],
            "karten": [u.partition("?")[0] for u in karten if "systempuls" in u],
        }
    vergleiche("Board", erg)
