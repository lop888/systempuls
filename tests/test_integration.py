"""Einrichtung, Module und Entitäten in einem echten Home Assistant.

Die Tests stammen aus 0.3.9 und erwarten dasselbe wie dort: Für den Nutzer hat sich mit dem
neuen Aufbau nichts geändert. Wo doch, steht im Test, warum.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import os
import shutil
import threading
import time
from types import MappingProxyType, SimpleNamespace

import pytest
from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM

from custom_components.systempuls.gemeinsam import Modul, frist, linux
from custom_components.systempuls.main import dialoge, verzeichnis
from custom_components.systempuls.main.abfrage import ZWEITE_MESSUNG, Abfrage
from custom_components.systempuls.main.gedaechtnis import Gedaechtnis
from custom_components.systempuls.main.platz import Platz
from custom_components.systempuls.main.verwaltung import Verwaltung
from custom_components.systempuls.module.temperatur import chips
from custom_components.systempuls.module.temperatur.modul import (
    MESSTAKT,
    SPEICHERN_NACH,
)

try:
    from pytest_homeassistant.common import async_fire_time_changed
except ImportError:  # Home Assistant vor 2026.12
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

DOMAIN = "systempuls"
FUEHLER = "sys/class/hwmon/hwmon1/temp1_input"
CPU = "hwmon:coretemp:Package id 0"
CPU_NAME = "coretemp · Package id 0"
UEBERSETZUNGEN = verzeichnis.SYSTEMPULS / "translations"
# Was sich andocken lässt, je mit seinem Steckbrief
MODULE = {k: a.manifest for k, a in dialoge.MODULE.items() if a.manifest.werte}


def klasse(art) -> type[Modul]:
    """Der Programmcode eines mitgelieferten Moduls."""
    return importlib.import_module(f"{verzeichnis.PAKET}.module.{art}.modul").MODUL


async def einrichten(hass, module=tuple(MODULE)):
    flows = hass.config_entries.flow
    f = await flows.async_init(DOMAIN, context={"source": "user"})
    f = await flows.async_configure(
        f["flow_id"], {"name": "HA-Server", "intervall": 30, "module": list(module)}
    )
    assert f["type"] == "create_entry"
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.state is ConfigEntryState.LOADED
    return entry


def modul(entry, art):
    return next(s for s in entry.subentries.values() if s.subentry_type == art)


async def auswaehlen(hass, entry, art, **angaben):
    """Wie „Werte auswählen“ in der Oberfläche."""
    flows = hass.config_entries.subentries
    f = await flows.async_init(
        (entry.entry_id, art),
        context={
            "source": "reconfigure",
            "subentry_id": modul(entry, art).subentry_id,
        },
    )
    f = await flows.async_configure(f["flow_id"], angaben)
    await hass.async_block_till_done()
    return f


def ids(hass, entry):
    """„ram_belegt“ -> Entitäts-ID; Kerne heißen „cpu_auslastung_kern-0“."""
    erg = {}
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        art = entry.subentries[e.config_subentry_id].subentry_type
        erg[f"{art}_{e.unique_id.partition('-')[2]}"] = e.entity_id
    return erg


def platz(entry, art, ziel=None) -> Platz:
    """Ein angedocktes Modul, wie es gerade läuft."""
    return next(
        p
        for p in entry.runtime_data.plaetze.values()
        if p.art.id == art and ziel in (None, p.wunsch.ziel)
    )


def teile(entry) -> set[tuple[str, str | None]]:
    """(Modul, Ziel) von allem, was angedockt ist und läuft."""
    plaetze = entry.runtime_data.plaetze.values()
    return {(p.art.id, p.wunsch.ziel) for p in plaetze if p.untereintrag and p.laeuft}


def daten(entry) -> dict[str, dict]:
    """Die letzten Messwerte, geordnet wie in 0.3.9: Modul -> Ziel oder Wert."""
    erg = {}
    for p in entry.runtime_data.plaetze.values():
        if p.untereintrag:
            werte, ziel = dict(p.daten.werte), p.wunsch.ziel
            if p.art.id == "temperatur":
                werte = {ziel: werte["aktuell"]} if "aktuell" in werte else {}
            elif ziel:
                werte = {ziel: werte}
            erg.setdefault(p.art.id, {}).update(werte)
    return erg


def messungen(entry, ziel) -> set[asyncio.Task]:
    """Was dieser Fühler zwischen zwei Abfragen gerade misst."""
    p = platz(entry, "temperatur", ziel)
    return p.zugang._aufgaben - {p.auftrag}


def zwischenmessen(entry) -> None:
    """Den Takt der CPU-Fühler von Hand auslösen."""
    entry.runtime_data.takte._schlag(MESSTAKT, None)


async def weiter(hass, freezer, sekunden=31):
    freezer.tick(sekunden)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def messtakt(hass, freezer, entry, anzahl=1, haengt=None):
    """Nur die Messungen zwischen zwei Abfragen. Auf den, der hängt, wartet es nicht."""
    for _ in range(anzahl):
        freezer.tick(MESSTAKT)
        async_fire_time_changed(hass)
        for art, ziel in teile(entry):
            if art == "temperatur" and ziel != haengt:
                # läuft an Home Assistant vorbei
                await asyncio.gather(*messungen(entry, ziel))
        await hass.async_block_till_done()


async def test_werte_an_und_abwaehlen(hass, rechner, freezer, caplog) -> None:
    entry = await einrichten(hass)
    e = ids(hass, entry)
    assert float(hass.states.get(e["ram_gesamt"]).state) == 8
    assert float(hass.states.get(e["ram_belegt_prozent"]).state) == 25
    assert "ram_frei" not in e  # steht erst nach dem Anhaken zur Verfügung

    assert hass.states.get(e["cpu_auslastung"]).state == "unavailable"
    rechner.cpu(belegt=1300, leer=9700)
    await weiter(hass, freezer)
    assert float(hass.states.get(e["cpu_auslastung"]).state) == 30

    f = await auswaehlen(hass, entry, "ram", werte=["frei", "belegt"])
    assert f["reason"] == "reconfigure_successful"
    assert {k for k in ids(hass, entry) if k.startswith("ram_")} == {
        "ram_frei",
        "ram_belegt",
    }
    f = await auswaehlen(hass, entry, "ram", werte=[])
    assert f["errors"] == {"werte": "nichts_gewaehlt"}

    await auswaehlen(hass, entry, "cpu", werte=["auslastung_kern"])
    rechner.cpu(belegt=1400, leer=9700)
    await weiter(hass, freezer)
    e = ids(hass, entry)
    assert float(hass.states.get(e["cpu_auslastung_kern-1"]).state) == 100
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert "cpu_auslastung_kern-1" in ids(hass, entry)  # überlebt ein Neuladen

    assert "Traceback" not in caplog.text
    assert "deprecated" not in caplog.text


@pytest.mark.parametrize("erster_start", [False, True])
async def test_kerne_kommen_erst_spaeter(hass, rechner, freezer, erster_start) -> None:
    """War /proc/stat beim Start nicht lesbar, braucht es danach kein Neuladen."""
    entry = await einrichten(hass, ["cpu"])
    if not erster_start:
        await auswaehlen(hass, entry, "cpu", werte=["auslastung_kern"])
        registry = er.async_get(hass)
        kern = ids(hass, entry)["cpu_auslastung_kern-1"]
        registry.async_update_entity(kern, new_entity_id="sensor.mein_kern")
    (rechner.wurzel / "proc/stat").unlink()
    if erster_start:  # nur die Kerne angehakt, aber noch nie einen gesehen
        # Im Betrieb kennt das Modul sie schon und startet deswegen nicht mehr neu
        await hass.config_entries.async_unload(entry.entry_id)
        sub = modul(entry, "cpu")
        neu = {"werte": ["auslastung_kern"]}
        hass.config_entries.async_update_subentry(entry, sub, data=neu)
        assert await hass.config_entries.async_setup(entry.entry_id)
    else:
        await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    vorher = ids(hass, entry)
    assert len(vorher) == (0 if erster_start else 2)

    for belegt in (1200, 1300):  # zwei reguläre Abfragen, keine von Hand
        rechner.cpu(belegt, leer=9300)
        await weiter(hass, freezer)
    e = ids(hass, entry)
    assert set(e) == {"cpu_auslastung_kern-0", "cpu_auslastung_kern-1"}
    assert {float(hass.states.get(x).state) for x in e.values()} == {100}
    if not erster_start:
        assert e == vorher
        assert "sensor.mein_kern" in e.values()

    await weiter(hass, freezer)
    assert ids(hass, entry) == e  # nichts doppelt angelegt


async def test_neuer_kern_im_betrieb(hass, rechner, freezer, caplog) -> None:
    """Einer virtuellen Maschine lassen sich Kerne im Betrieb zuteilen."""
    entry = await einrichten(hass, ["cpu"])
    await auswaehlen(hass, entry, "cpu", werte=["auslastung_kern"])
    for belegt in (1200, 1300):
        rechner.cpu(belegt, leer=9000)
        with (rechner.wurzel / "proc/stat").open("a") as stat:
            stat.write(f"cpu2 {belegt} 0 0 9000 0 0 0 0 0 0\n")
        await weiter(hass, freezer)
    e = ids(hass, entry)
    assert len(e) == 3
    assert float(hass.states.get(e["cpu_auslastung_kern-2"]).state) == 100
    # Fällt ein Kern weg, fehlt nur er
    rechner.cpu(belegt=1400, leer=9000)
    await weiter(hass, freezer)
    assert hass.states.get(e["cpu_auslastung_kern-2"]).state == "unavailable"
    assert float(hass.states.get(e["cpu_auslastung_kern-0"]).state) == 100
    assert "does not generate unique IDs" not in caplog.text


async def test_kern_gibt_es_nicht_mehr(hass, rechner) -> None:
    """In einer verkleinerten virtuellen Maschine blieb er für immer „nicht verfügbar“."""

    async def neustart(laufend: int, eingebaut: int | None = None) -> dict[int, str]:
        rechner.cpu(belegt=1000, leer=9000, kerne=laufend)
        if eingebaut is not None:
            rechner.eingebaut(eingebaut)
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        return {int(k.partition("-")[2]): v for k, v in ids(hass, entry).items()}

    entry = await einrichten(hass, ["cpu"])
    await auswaehlen(hass, entry, "cpu", werte=["auslastung_kern"])
    vorher = await neustart(4, 4)
    assert set(vorher) == {0, 1, 2, 3}
    registry = er.async_get(hass)
    registry.async_update_entity(vorher[3], new_entity_id="sensor.mein_kern")
    vorher[3] = "sensor.mein_kern"

    # Nur abgeschaltet, etwa um Strom zu sparen: Die Lücke soll man sehen
    assert await neustart(3) == vorher
    assert hass.states.get("sensor.mein_kern").state == "unavailable"
    # Welche es gibt, lässt sich nicht sagen
    (rechner.wurzel / "proc/stat").unlink()
    rechner.eingebaut(2)
    await hass.config_entries.async_reload(entry.entry_id)
    assert set(ids(hass, entry).values()) == set(vorher.values())
    assert await neustart(2, 0) == vorher

    uebrig = await neustart(2, 2)
    assert uebrig == {nr: vorher[nr] for nr in (0, 1)}
    assert hass.states.get("sensor.mein_kern") is None
    # Bekommt sie die Kerne zurück, ist alles wieder wie vorher
    assert await neustart(4, 4) == vorher


async def test_modul_entfernen(hass, rechner) -> None:
    entry = await einrichten(hass)
    geraete = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    haupt = next(g for g in geraete if (DOMAIN, entry.entry_id) in g.identifiers)
    assert len(geraete) == 1 + len(MODULE)
    assert all(g.via_device_id == haupt.id for g in geraete if g is not haupt)

    hass.config_entries.async_remove_subentry(entry, modul(entry, "cpu").subentry_id)
    await hass.async_block_till_done()
    assert not [k for k in ids(hass, entry) if k.startswith("cpu_")]
    geraete = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(geraete) == len(MODULE)


@pytest.mark.parametrize("was", ["Modul", "Werte", "Modul weg", "Intervall"])
@pytest.mark.parametrize(
    "wann",
    ["beim Entladen", "dazwischen", "beim Laden", "beim Lesen", "nach dem Anlegen"],
)
async def test_aenderung_waehrend_des_neuladens(
    hass, rechner, monkeypatch, wann, was
) -> None:
    """Sie ging verloren: Ein neues Modul bekam bis zum nächsten Neuladen keine Werte.

    In 0.3.9 lud eine solche Änderung alles noch einmal neu. Jetzt passt sich nur an, was
    davon betroffen ist: Es bleibt bei dem einen Neuladen, das der Nutzer wollte.
    """
    entry = await einrichten(hass, ["ram", "cpu"])
    eintraege, geladen, angepasst = hass.config_entries, [], []
    beginnen, abgleichen = Verwaltung.beginnen, Verwaltung.abgleichen
    monkeypatch.setattr(
        Verwaltung, "beginnen", lambda k: geladen.append(k) or beginnen(k)
    )
    monkeypatch.setattr(
        Verwaltung, "abgleichen", lambda k: angepasst.append(k) or abgleichen(k)
    )
    so_weit, weiter_gehts = asyncio.Event(), asyncio.Event()
    objekt, name = {
        "beim Entladen": (Verwaltung, "beenden"),
        "dazwischen": (eintraege, "async_unload"),
        "beim Laden": (Gedaechtnis, "laden"),
        "beim Lesen": (Abfrage, "runde"),
        "nach dem Anlegen": (eintraege, "async_forward_entry_setups"),
    }[wann]
    original = getattr(objekt, name)

    async def anhalten(*args, **kwargs):
        ergebnis = await original(*args, **kwargs)
        so_weit.set()
        await weiter_gehts.wait()
        return ergebnis

    monkeypatch.setattr(objekt, name, anhalten)
    laden = hass.async_create_task(eintraege.async_reload(entry.entry_id))
    await so_weit.wait()
    if was == "Modul":
        neu = ConfigSubentry(
            data=MappingProxyType({"ziel": "/config", "werte": ["gesamt"]}),
            subentry_type="datentraeger",
            title="Datenträger /config",
            unique_id="/config",
        )
        eintraege.async_add_subentry(entry, neu)
    elif was == "Werte":
        eintraege.async_update_subentry(
            entry, modul(entry, "ram"), data={"werte": ["frei"]}
        )
    elif was == "Modul weg":
        eintraege.async_remove_subentry(entry, modul(entry, "cpu").subentry_id)
    else:
        eintraege.async_update_entry(entry, options={**entry.options, "intervall": 45})
    weiter_gehts.set()
    await laden
    await hass.async_block_till_done()

    e, k = ids(hass, entry), entry.runtime_data
    assert entry.state is ConfigEntryState.LOADED
    assert (("datentraeger", "/config") in teile(entry)) == (was == "Modul")
    assert (("cpu", None) in teile(entry)) == ("cpu_kerne" in e) == (was != "Modul weg")
    assert k.abfrage.update_interval.total_seconds() == (
        45 if was == "Intervall" else 30
    )
    ram = {x for x in e if x.startswith("ram_")}
    assert (ram == {"ram_frei"}) == (was == "Werte")
    wert = {"Modul": "datentraeger_gesamt", "Werte": "ram_frei"}.get(was, "ram_belegt")
    assert float(hass.states.get(e[wert]).state) > 0
    # Höchstens einmal zusätzlich angepasst, danach je Änderung wieder genau einmal
    assert geladen == [k]
    assert len(angepasst) == (0 if wann in ("dazwischen", "beim Laden") else 1)
    angepasst.clear()
    eintraege.async_update_entry(entry, options={**entry.options, "intervall": 60})
    await hass.async_block_till_done()
    assert (geladen, angepasst) == ([k], [k])
    assert k.abfrage.update_interval.total_seconds() == 60


async def test_gescheiterter_start_wird_nicht_doppelt_angemeldet(
    hass, rechner, monkeypatch
) -> None:
    """Sonst gälte jede Änderung danach mehrfach.

    An einer gescheiterten Abfrage scheitert der Start nicht mehr, sie trifft nur ihr
    Modul. Hier geht deshalb das Anlegen der Entitäten schief.
    """
    entry = await einrichten(hass, ["ram"])

    async def geht_nicht(*_):
        raise ConfigEntryNotReady("gerade nicht")

    with monkeypatch.context() as m:
        m.setattr(hass.config_entries, "async_forward_entry_setups", geht_nicht)
        for _ in range(2):
            await hass.config_entries.async_reload(entry.entry_id)
            assert entry.state is ConfigEntryState.SETUP_RETRY
            assert not entry.update_listeners
    await hass.config_entries.async_reload(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    assert len(entry.update_listeners) == 1


async def test_eigener_name_bleibt(hass, rechner) -> None:
    """Ein umbenanntes Modul behält seinen Namen, wenn sich nur Werte ändern."""
    entry = await einrichten(hass)
    for art, werte in (("ram", ["frei"]), ("temperatur", ["aktuell"])):
        hass.config_entries.async_update_subentry(
            entry, modul(entry, art), title=f"Mein {art}"
        )
        await hass.async_block_till_done()
        angaben = {k: v for k, v in modul(entry, art).data.items() if k != "werte"}
        await auswaehlen(hass, entry, art, **angaben, werte=werte)
        assert modul(entry, art).title == f"Mein {art}"
        assert list(modul(entry, art).data["werte"]) == werte


@pytest.mark.parametrize(
    ("titel", "danach"),
    [
        ("Systemplatte", "Systemplatte"),
        ("nvme · Composite im Keller", "nvme · Composite im Keller"),
        # Automatische in jeder Sprache und mit dem Gerät dahinter
        ("Temperatur nvme · Composite", f"Temperature {CPU_NAME}"),
        ("Température nvme · Composite (nvme0)", f"Temperature {CPU_NAME}"),
        ("Temperature nvme · Composite (01:00.0)", f"Temperature {CPU_NAME}"),
    ],
)
async def test_eigener_name_bleibt_bei_anderem_fuehler(
    hass, rechner, titel, danach
) -> None:
    """Wer im Modul einen anderen Fühler wählt, verlor den eigenen Namen."""
    entry = await einrichten(hass, ["temperatur"])
    nvme = {"fuehler": "hwmon:nvme:Composite", "werte": ["aktuell"]}
    sub = modul(entry, "temperatur")
    hass.config_entries.async_update_subentry(
        entry, sub, title=titel, data=nvme, unique_id=nvme["fuehler"]
    )
    await hass.async_block_till_done()
    vorher = ids(hass, entry)
    await auswaehlen(hass, entry, "temperatur", fuehler=CPU, werte=["aktuell"])
    assert (sub.title, sub.unique_id) == (danach, CPU)
    assert ids(hass, entry) == vorher
    assert hass.states.get(vorher["temperatur_aktuell"]).state == "45.0"


async def test_ohne_module_und_doppelt(hass, rechner) -> None:
    entry = await einrichten(hass, [])
    assert not entry.subentries
    flows = hass.config_entries.subentries
    for grund in (None, "already_configured"):
        f = await flows.async_init((entry.entry_id, "ram"), context={"source": "user"})
        if grund:
            assert f["reason"] == grund
        else:
            f = await flows.async_configure(f["flow_id"], {})
            assert f["type"] == "create_entry"
        await hass.async_block_till_done()


async def test_einrichtung_ohne_namen(hass, rechner) -> None:
    """Mit Leerzeichen als Namen hieß alles nur „  RAM“."""
    flows = hass.config_entries.flow
    f = await flows.async_init(DOMAIN, context={"source": "user"})
    for name in ("", "  ", "\t"):
        f = await flows.async_configure(f["flow_id"], {"name": name, "module": ["ram"]})
        assert (f["type"], f["errors"]) == ("form", {"name": "name_fehlt"})
        assert not hass.config_entries.async_entries(DOMAIN)
    (rechner.wurzel / "proc/stat").unlink()
    beides = {"name": " ", "module": ["ram", "cpu"]}
    f = await flows.async_configure(f["flow_id"], beides)
    assert f["errors"] == {"name": "name_fehlt", "module": "modul_ohne_werte"}
    f = await flows.async_configure(f["flow_id"], {"name": " Kiste "})
    await hass.async_block_till_done()
    assert (f["type"], f["title"]) == ("create_entry", "Kiste")
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert ids(hass, entry)["ram_belegt"] == "sensor.kiste_ram_used"


async def test_abgebrochene_einrichtung_sperrt_nicht(hass, rechner) -> None:
    """Seite mitten in der Einrichtung neu geladen: Der alte Dialog bleibt offen."""
    flows = hass.config_entries.flow
    erster = await flows.async_init(DOMAIN, context={"source": "user"})
    assert erster["type"] == "form"
    await einrichten(hass, ["ram"])
    assert not flows.async_progress()  # der alte Dialog ist damit erledigt
    f = await flows.async_init(DOMAIN, context={"source": "user"})
    assert f["reason"] == "single_instance_allowed"


@pytest.mark.parametrize("art", ["datentraeger", "netzwerk"])
async def test_einrichtung_nimmt_das_erste_brauchbare_ziel(
    hass, rechner, monkeypatch, art
) -> None:
    """Liefert /config gerade nichts, entstand ein Modul ohne eine einzige Entität."""
    ziele, kann = list(klasse(art).ziele()), klasse(art).kann
    monkeypatch.setattr(
        klasse(art), "kann", lambda ziel: set() if ziel == ziele[0] else kann(ziel)
    )
    entry = await einrichten(hass, [art])
    sub = modul(entry, art)
    assert (sub.data["ziel"], sub.unique_id) == (ziele[1], ziele[1])
    assert ziele[1] in sub.title
    assert list(sub.data["werte"]) == [w.key for w in MODULE[art].werte if w.standard]
    da = [
        e
        for e in ids(hass, entry).values()
        if hass.states.get(e).state != "unavailable"
    ]
    assert len(da) >= 2


def ohne(*dateien):
    return lambda r: [(r.wurzel / "proc" / datei).unlink() for datei in dateien]


# Modul -> womit es ausfällt
AUSFALL = {
    "ram": ohne("meminfo"),
    "cpu": ohne("stat"),
    "temperatur": lambda r: shutil.rmtree(r.wurzel / "sys/class/hwmon"),
    "datentraeger": lambda r: r.datei("proc/self/mounts", "overlay / overlay rw 0 0\n"),
    "netzwerk": lambda r: r.datei("proc/net/dev", "Inter-|\n face |\n"),
    "laufzeit": ohne("uptime", "self/stat"),
}


@pytest.mark.parametrize("weg", AUSFALL)
async def test_modul_faellt_waehrend_der_einrichtung_aus(hass, rechner, weg) -> None:
    """Es entsteht kein leeres Modul. Der Dialog sagt das, und die Eingaben bleiben."""
    flows = hass.config_entries.flow
    f = await flows.async_init(DOMAIN, context={"source": "user"})
    AUSFALL[weg](rechner)
    angaben = {
        "name": "Kiste",
        "intervall": 45,
        "module": list(MODULE),
        "board": "karte",
    }
    f = await flows.async_configure(f["flow_id"], angaben)
    assert (f["type"], f["errors"]) == ("form", {"module": "modul_ohne_werte"})
    assert not hass.config_entries.async_entries(DOMAIN)

    felder = f["data_schema"].schema
    angaben["module"].remove(weg)
    assert {k.schema: k.default() for k in felder} == angaben
    assert felder["module"].config["options"] == angaben["module"]
    f = await flows.async_configure(f["flow_id"], {})  # so noch einmal absenden
    await hass.async_block_till_done()
    assert f["type"] == "create_entry"
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert (entry.title, entry.options["intervall"]) == ("Kiste", 45)
    subs = entry.subentries.values()
    assert [s.subentry_type for s in subs] == angaben["module"]
    assert all(s.data["werte"] for s in subs)


async def test_modul_fehlt_nur_kurz(hass, rechner, monkeypatch) -> None:
    """Etwa eine Platte, die erst anlaufen muss. Beim zweiten Absenden ist sie dabei."""
    flows = hass.config_entries.flow
    f = await flows.async_init(DOMAIN, context={"source": "user"})
    laufwerk = klasse("datentraeger")
    kann, pannen = laufwerk.kann, ["/config", "/media/Müllers Platte"]

    def anfangs_nicht(ziel):
        if ziel in pannen:
            pannen.remove(ziel)
            return set()
        return kann(ziel)

    monkeypatch.setattr(laufwerk, "kann", anfangs_nicht)
    f = await flows.async_configure(f["flow_id"], {"module": ["datentraeger"]})
    assert f["errors"] == {"module": "modul_ohne_werte"}
    f = await flows.async_configure(f["flow_id"], {})
    await hass.async_block_till_done()
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert modul(entry, "datentraeger").data["ziel"] == "/config"


async def test_gar_nichts_mehr_lesbar(hass, rechner) -> None:
    flows = hass.config_entries.flow
    f = await flows.async_init(DOMAIN, context={"source": "user"})
    for ausfall in AUSFALL.values():
        ausfall(rechner)
    f = await flows.async_configure(f["flow_id"], {"module": ["ram"]})
    assert (f["type"], f["reason"]) == ("abort", "nicht_unterstuetzt")


async def test_einrichtung_mit_haengendem_fuehler(hass, rechner, haengt) -> None:
    """Hier ging der Dialog nicht auf, auch nicht für jemanden, der nur RAM will."""
    haengt(chips, "grad", "hwmon1/temp1_input")
    async with asyncio.timeout(5):
        entry = await einrichten(hass, ["ram", "temperatur"])
        assert modul(entry, "temperatur").unique_id == "hwmon:nvme:Composite"
        await auswaehlen(hass, entry, "ram", werte=["frei"])
        assert float(hass.states.get(ids(hass, entry)["ram_frei"]).state) == 1

        # Der angedockte antwortet nicht mehr und bleibt trotzdem änderbar
        haengt(chips, "grad", "hwmon0/temp1_input")
        angaben = {"fuehler": "hwmon:nvme:Composite", "werte": ["aktuell"]}
        flows = hass.config_entries.subentries
        kontext = {
            "source": "reconfigure",
            "subentry_id": modul(entry, "temperatur").subentry_id,
        }
        f = await flows.async_init((entry.entry_id, "temperatur"), context=kontext)
        assert f["type"] == "form"
        haengt.loesen()
        f = await flows.async_configure(f["flow_id"], angaben)
        assert f["reason"] == "reconfigure_successful"
        await hass.async_block_till_done()


async def test_kaputte_platte_waehrend_der_einrichtung(
    hass, rechner, haengt, monkeypatch
) -> None:
    """Ihr Fühler und ihr Laufwerk hängen beide. Gewartet wird einmal, nicht je Teil."""
    haengt(chips, "grad", "hwmon0/temp1_input")
    haengt(os, "statvfs", "Müllers Platte")
    monkeypatch.setattr(frist, "FRIST", 1)
    flows, dauer = hass.config_entries.flow, []

    async def messen(schritt):
        beginn = time.monotonic()
        ergebnis = await schritt
        dauer.append(time.monotonic() - beginn)
        return ergebnis

    f = await messen(flows.async_init(DOMAIN, context={"source": "user"}))
    f = await messen(flows.async_configure(f["flow_id"], {}))
    assert f["type"] == "create_entry"
    await hass.async_block_till_done()
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert len(entry.subentries) == len(MODULE)
    f = await messen(
        hass.config_entries.subentries.async_init(
            (entry.entry_id, "datentraeger"), context={"source": "user"}
        )
    )
    oeffnen, absenden, laufwerk = dauer
    assert 1 <= oeffnen < 1.9
    assert absenden < 0.9  # was hängt, ist schon bekannt
    assert laufwerk < 0.9


async def test_faellt_beim_absenden_aus(hass, rechner, haengt, monkeypatch) -> None:
    """Dann wartet auch das Absenden, aber auf alles zugleich."""
    flows = hass.config_entries.flow
    f = await flows.async_init(DOMAIN, context={"source": "user"})
    haengt(chips, "grad", "hwmon0/temp1_input")
    haengt(os, "statvfs", "Müllers Platte")
    monkeypatch.setattr(frist, "FRIST", 1)
    beginn = time.monotonic()
    f = await flows.async_configure(f["flow_id"], {})
    assert f["type"] == "create_entry"
    assert 1 <= time.monotonic() - beginn < 1.9
    await hass.async_block_till_done()


async def test_fuehler_einmal_je_dialogschritt(hass, rechner, monkeypatch) -> None:
    """Zweimal gelesen, wären Angebot und Auswahl nicht unbedingt derselbe Stand."""
    entry = await einrichten(hass, [])
    gelesen, grad = [], chips.grad
    monkeypatch.setattr(chips, "grad", lambda d: gelesen.append(str(d)) or grad(d))
    flows = hass.config_entries.subentries
    f = await flows.async_init(
        (entry.entry_id, "temperatur"), context={"source": "user"}
    )
    assert len(gelesen) == len(set(gelesen)) == 3
    gelesen.clear()
    f = await flows.async_configure(f["flow_id"], {"fuehler": CPU, "werte": []})
    assert f["errors"] == {"werte": "nichts_gewaehlt"}
    assert len(gelesen) == len(set(gelesen)) == 3


async def test_fuehler_waehrend_des_dialogs_weg(hass, rechner) -> None:
    """In einem zweiten Fenster angedockt oder abgezogen: neu fragen."""
    rechner.fuehler(2, "drivetemp", 31000)
    entry = await einrichten(hass)
    flows = hass.config_entries.subentries
    neu = (entry.entry_id, "temperatur"), {"source": "user"}
    a = await flows.async_init(neu[0], context=neu[1])
    b = await flows.async_init(neu[0], context=neu[1])
    nvme = {"fuehler": "hwmon:nvme:Composite", "werte": ["aktuell"]}
    a = await flows.async_configure(a["flow_id"], nvme)
    await hass.async_block_till_done()
    assert a["type"] == "create_entry"
    b = await flows.async_configure(b["flow_id"], nvme)
    assert b["errors"] == {"fuehler": "fuehler_weg"}
    platte = {"fuehler": "hwmon:drivetemp:temp1", "werte": ["aktuell"]}
    b = await flows.async_configure(b["flow_id"], platte)
    await hass.async_block_till_done()
    assert b["type"] == "create_entry"


async def test_anschluss_in_zwei_fenstern(hass, rechner) -> None:
    """Derselbe Anschluss gleichzeitig in zwei Dialogen: Er wird nur einmal angedockt."""
    entry = await einrichten(hass, [])
    flows = hass.config_entries.subentries
    offen = []
    for _ in range(2):
        f = await flows.async_init(
            (entry.entry_id, "netzwerk"), context={"source": "user"}
        )
        f = await flows.async_configure(f["flow_id"], {"ziel": "end0"})
        offen.append(f["flow_id"])
    ergebnis = []
    for flow in offen:
        f = await flows.async_configure(flow, {"werte": ["empfangen"]})
        ergebnis.append(f["type"])
        await hass.async_block_till_done()
    assert ergebnis == ["create_entry", "abort"]
    assert len(entry.subentries) == 1


async def fuehlerauswahl(hass, entry, aendern=False) -> tuple[str, dict[str, str]]:
    """Was der Dialog vorschlägt und wie er die Fühler nennt."""
    sub = modul(entry, "temperatur").subentry_id
    kontext = {"source": "reconfigure", "subentry_id": sub}
    flows = hass.config_entries.subentries
    f = await flows.async_init(
        (entry.entry_id, "temperatur"),
        context=kontext if aendern else {"source": "user"},
    )
    flows.async_abort(f["flow_id"])
    (feld,) = (k for k in f["data_schema"].schema if k == "fuehler")
    optionen = f["data_schema"].schema[feld].config["options"]
    return feld.default(), {o["value"]: o["label"] for o in optionen}


async def test_doppelter_fuehler_bleibt_aenderbar(hass, rechner) -> None:
    """Neu wird er nicht mehr angeboten, ein angedockter zeigt seinen Namen."""
    rechner.zone(0, "acpitz", 27800, hwmon=2)
    entry = await einrichten(hass, ["temperatur"])
    sub = modul(entry, "temperatur")
    assert sub.unique_id == CPU
    _, namen = await fuehlerauswahl(hass, entry)
    assert list(namen.values()) == ["nvme · Composite (39 °C)", "acpitz (28 °C)"]
    alt = {"fuehler": "hwmon:acpitz:temp1", "werte": ["aktuell"]}
    hass.config_entries.async_update_subentry(
        entry, sub, data=alt, unique_id="hwmon:acpitz:temp1"
    )
    await hass.async_block_till_done()
    gewaehlt, namen = await fuehlerauswahl(hass, entry, aendern=True)
    assert namen[gewaehlt] == "acpitz · temp1 (28 °C)"


async def test_auswahl_in_fahrenheit(hass, rechner) -> None:
    """Punkt oder Komma weiß der Dialog nicht, deshalb gibt es ganze Grad."""
    rechner.fuehler(2, "drivetemp", -300)
    hass.config.units = US_CUSTOMARY_SYSTEM
    entry = await einrichten(hass, ["temperatur"])
    _, namen = await fuehlerauswahl(hass, entry)
    assert list(namen.values()) == [
        "nvme · Composite (102 °F)",
        "drivetemp · temp1 (31 °F)",
    ]


async def test_auswahl_nennt_keine_kennung(hass, rechner) -> None:
    """Mal ist der angedockte einer von zweien, mal der letzte. Er heißt immer gleich."""
    entry = await einrichten(hass, ["temperatur"])
    drei, vier = "hwmon:nvme:Composite@0000:03:00.0", "hwmon:nvme:Composite"
    angaben = {"fuehler": vier, "werte": ["aktuell"]}
    await auswaehlen(hass, entry, "temperatur", **angaben)

    # Eine zweite kommt dazu: Welche von beiden gemeint war, ist nicht mehr zu sagen
    rechner.platten()
    gewaehlt, namen = await fuehlerauswahl(hass, entry, aendern=True)
    assert gewaehlt == vier
    assert [n for k, n in namen.items() if "nvme" in k] == [
        "nvme · Composite (03:00.0) · Modell 3 (33 °C)",
        "nvme · Composite (04:00.0) · Modell 4 (44 °C)",
        "nvme · Composite",
    ]
    await auswaehlen(hass, entry, "temperatur", fuehler=drei, werte=["aktuell"])

    # Die andere kommt weg: Es ist noch derselbe Fühler, auch ohne den Zusatz
    rechner.platten("3")
    gewaehlt, namen = await fuehlerauswahl(hass, entry, aendern=True)
    assert gewaehlt == drei
    assert [n for k, n in namen.items() if "nvme" in k] == ["nvme · Composite (33 °C)"]
    assert "nvme" not in str((await fuehlerauswahl(hass, entry))[1])
    e = ids(hass, entry)["temperatur_aktuell"]
    assert hass.states.get(e).state == "33.0"

    # Jetzt fehlt sie ganz. Auch dann steht dort ein Name und nicht ihre Kennung
    rechner.platten("")
    gewaehlt, namen = await fuehlerauswahl(hass, entry, aendern=True)
    assert namen[gewaehlt] == "nvme · Composite (03:00.0)"


async def von_038(hass, hass_storage, *angedockt):
    """Module für zwei gleiche NVMe mit 7-Tage-Werten, so wie 0.3.8 sie anlegt."""
    entry = await einrichten(hass, [])
    await hass.config_entries.async_unload(entry.entry_id)
    stunde, verlauf = int(time.time() // 3600) - 1, {}
    for nr, kennung in enumerate(angedockt):
        daten = {"fuehler": kennung, "werte": ["aktuell", "max_7_tage"]}
        sub = ConfigSubentry(
            data=MappingProxyType(daten),
            subentry_type="temperatur",
            title=f"Temperatur nvme · Composite ({kennung.rpartition('@')[2]})",
            unique_id=kennung,
        )
        hass.config_entries.async_add_subentry(entry, sub)
        zeit = stunde * 3600.0
        verlauf[kennung] = {str(stunde): [20.0, zeit, 71.0 + nr, zeit + 60]}
    # Ohne ein Modul, das sich etwas merkt, gibt es die Datei nicht mehr von selbst
    key = f"{DOMAIN}.{entry.entry_id}"
    stand = {"prozess": "0.3.8", "sauber": True, "unsauber": False, "verlauf": verlauf}
    hass_storage[key] = {"version": 1, "minor_version": 1, "key": key, "data": stand}
    return entry


def temperaturen(hass, entry) -> dict[str, tuple]:
    """Titel -> Kennung, aktueller und höchster Wert, Entitäts-ID."""
    erg = {}
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        sub = entry.subentries[e.config_subentry_id]
        wert = (hass.states.get(e.entity_id).state, e.entity_id)
        erg.setdefault(sub.title, [sub.unique_id, sub.data["fuehler"]]).append(wert)
    return erg


async def test_zwei_nvme_nach_dem_update(hass, rechner, hass_storage) -> None:
    """Ab dem ersten Start zählt, woran sie stecken. Zu sehen ist dasselbe wie vorher."""
    rechner.platten("34")
    alt, neu = "hwmon:nvme:Composite@nvme{}", "hwmon:nvme:Composite@0000:0{}:00.0"
    entry = await von_038(hass, hass_storage, alt.format(0), alt.format(1))
    speicher = f"{DOMAIN}.{entry.entry_id}"
    laeufe = []
    for nvme in (
        "34",
        "34",
        "43",
        "43",
    ):  # Beim dritten Mal vertauscht Linux die Nummern
        rechner.platten(nvme)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        laeufe.append(temperaturen(hass, entry))
        assert set(hass_storage[speicher]["data"]["verlauf"]) == {
            neu.format(3),
            neu.format(4),
        }
        assert await hass.config_entries.async_unload(entry.entry_id)
    assert laeufe[0] == laeufe[1] == laeufe[2] == laeufe[3]
    for nr, (titel, (uid, fuehler, aktuell, hoch)) in enumerate(laeufe[0].items()):
        assert titel == f"Temperatur nvme · Composite (nvme{nr})"
        assert uid == fuehler == neu.format(3 + nr)
        assert (aktuell[0], hoch[0]) == (str(33.0 + 11 * nr), str(71.0 + nr))
        assert f"nvme{nr}" in aktuell[1]


async def test_umzug_trifft_auf_ein_neues_modul(hass, rechner, hass_storage) -> None:
    """Beide meinen dieselbe Platte. Das alte bleibt dann stehen, statt alles zu stören."""
    rechner.platten("34")
    alt, neu = "hwmon:nvme:Composite@nvme0", "hwmon:nvme:Composite@0000:03:00.0"
    entry = await von_038(hass, hass_storage, alt, neu)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert [s.unique_id for s in entry.subentries.values()] == [alt, neu]
    werte = [w[2][0] for w in temperaturen(hass, entry).values()]
    assert werte == ["unavailable", "33.0"]


async def test_zusatzangaben_haben_einen_namen(hass, rechner) -> None:
    """Sonst steht in jeder Sprache „Stunden mit daten“ da."""
    entry = await einrichten(hass)
    texte = json.loads((UEBERSETZUNGEN / "en.json").read_text("utf-8"))["entity"]
    fremde = {"device_class", "friendly_name", "icon", "state_class"}
    fremde |= {"unit_of_measurement", "options"}
    gefunden = {}
    for name, entity_id in ids(hass, entry).items():
        eigene = set(hass.states.get(entity_id).attributes) - fremde
        namen = texte[entity_id.partition(".")[0]][name].get("state_attributes", {})
        if eigene or namen:
            assert eigene == set(namen), name
            gefunden[name] = len(eigene)
    assert gefunden == {
        "ram_belegt": 1,
        "ram_verfuegbar": 1,
        "temperatur_max_7_tage": 3,
        "temperatur_min_7_tage": 3,
        "datentraeger_belegt": 1,
        "datentraeger_frei": 1,
    }


async def test_cpu_zwischen_den_abfragen(hass, rechner, freezer) -> None:
    """Eine kurze Lastspitze zählt, auch wenn die Abfrage sie nicht trifft."""
    rechner.datei(FUEHLER, "22000")
    entry = await einrichten(hass, ["temperatur"])
    e = ids(hass, entry)

    def werte():
        return tuple(
            float(hass.states.get(e[f"temperatur_{k}"]).state)
            for k in ("aktuell", "max_7_tage", "min_7_tage")
        )

    await messtakt(hass, freezer, entry, 5)
    rechner.datei(FUEHLER, "38000")
    await messtakt(hass, freezer, entry, 3)
    rechner.datei(FUEHLER, "22000")
    await messtakt(hass, freezer, entry, 6)
    assert werte() == (22, 22, 22)  # geschrieben wird nur bei der Abfrage
    await weiter(hass, freezer, 3)
    aktuell, hoch, tief = werte()
    assert (hoch, tief) == (38, 22)
    assert 24.5 < aktuell < 25.5  # 3 von rund 16 Messungen
    # Die Spitze fällt nach dem nächsten Abstand wieder heraus
    await weiter(hass, freezer)
    assert werte() == (22, 38, 22)


async def test_fremder_fuehler_unter_der_nummer_der_cpu(hass, rechner, freezer) -> None:
    """Seine 81 °C stehen weder im Mittelwert noch 7 Tage lang als Höchstwert da."""
    entry = await einrichten(hass, ["temperatur"])
    e, hwmon = ids(hass, entry), rechner.wurzel / "sys/class/hwmon"

    def werte():
        return tuple(
            float(hass.states.get(e[f"temperatur_{k}"]).state)
            for k in ("aktuell", "max_7_tage", "min_7_tage")
        )

    rechner.datei(FUEHLER, "47000")
    await messtakt(hass, freezer, entry, 3)
    # Der Treiber der CPU wird neu geladen, die NVMe ist schneller
    (hwmon / "hwmon1").rename(hwmon / "hwmon5")
    rechner.fuehler(1, "nvme", 81000, label="Composite")
    await messtakt(hass, freezer, entry, 5)
    await weiter(hass, freezer, 15)
    assert werte() == (47, 47, 45)
    # Unter der neuen Nummer geht es alle zwei Sekunden weiter
    rechner.datei("sys/class/hwmon/hwmon5/temp1_input", "63000")
    await messtakt(hass, freezer, entry, 2)
    rechner.datei("sys/class/hwmon/hwmon5/temp1_input", "47000")
    await messtakt(hass, freezer, entry, 5)
    await weiter(hass, freezer, 17)
    aktuell, hoch, tief = werte()
    assert (hoch, tief) == (63, 45)
    assert 50 < aktuell < 52  # 2 von rund 9 Messungen


ZWEITE_CPU = "hwmon:coretemp:Package id 1"


async def zwei_prozessoren(hass, rechner):
    rechner.fuehler(2, "coretemp", 50000, label="Package id 1")
    entry = await einrichten(hass, ["temperatur"])
    neu = ConfigSubentry(
        data=MappingProxyType(
            {"fuehler": ZWEITE_CPU, "werte": ["aktuell", "max_7_tage"]}
        ),
        subentry_type="temperatur",
        title="Zweiter",
        unique_id=ZWEITE_CPU,
    )
    hass.config_entries.async_add_subentry(entry, neu)
    await hass.async_block_till_done()
    plaetze = entry.runtime_data.plaetze.values()
    schnelle = {p.wunsch.ziel for p in plaetze if p.zugang and p.zugang._ende}
    assert schnelle == {CPU, ZWEITE_CPU}
    return entry


async def test_ein_prozessor_haengt(hass, rechner, freezer, monkeypatch) -> None:
    """Der andere wird weiter alle zwei Sekunden gemessen. Hier fehlten seine Spitzen."""
    entry = await zwei_prozessoren(hass, rechner)
    zweite = "sys/class/hwmon/hwmon2/temp1_input"
    weiter_gehts, grad, gemessen = threading.Event(), chips.grad, []

    def hoechster(ziel):
        verlauf = platz(entry, "temperatur", ziel).block._verlauf
        return verlauf.auswerten(dt_util.utcnow().timestamp())["max"]

    def haengt(datei):
        gemessen.append(datei.parent.name)
        if datei.parent.name == "hwmon1":
            weiter_gehts.wait(10)
        return grad(datei)

    monkeypatch.setattr(chips, "grad", haengt)
    for milligrad in (50000, 88000, 50000, 50000):
        rechner.datei(zweite, str(milligrad))
        await messtakt(hass, freezer, entry, haengt=CPU)
    assert gemessen.count("hwmon2") == 4
    assert gemessen.count("hwmon1") == 1  # nicht verdoppelt
    assert hoechster(ZWEITE_CPU) == 88
    assert hoechster(CPU) == 45

    weiter_gehts.set()
    await asyncio.gather(*messungen(entry, CPU))
    rechner.datei(FUEHLER, "61000")
    await messtakt(hass, freezer, entry, 2)
    assert gemessen.count("hwmon1") == 3
    await weiter(hass, freezer, 25)
    assert hoechster(CPU) == 61
    assert set(daten(entry)["temperatur"]) == {CPU, ZWEITE_CPU}


async def test_nvme_stirbt(hass, rechner, monkeypatch, caplog) -> None:
    """Ab Linux 6.18 sperrt der Kernel dann auch ihren Namen. Die CPU misst weiter."""
    entry = await einrichten(hass, ["temperatur", "ram"])
    neu = {"fuehler": "hwmon:nvme:Composite", "werte": ["aktuell"]}
    hass.config_entries.async_add_subentry(
        entry,
        ConfigSubentry(
            data=MappingProxyType(neu),
            subentry_type="temperatur",
            title="NVMe",
            unique_id=neu["fuehler"],
        ),
    )
    await hass.async_block_till_done()
    k = entry.runtime_data
    assert set(daten(entry)["temperatur"]) == {CPU, neu["fuehler"]}
    monkeypatch.setattr(klasse("temperatur"), "ZEITLIMIT_ABFRAGE", 0.3)
    weiter_gehts, text = threading.Event(), linux.text

    def gesperrt(datei):
        if datei.parent.name == "hwmon0" and datei.name != "name":
            weiter_gehts.wait(10)
        return text(datei)

    monkeypatch.setattr(linux, "text", gesperrt)
    try:
        for _ in range(3):
            await k.abfrage.async_refresh()
            assert set(daten(entry)["temperatur"]) == {CPU}
            assert daten(entry)["ram"]["belegt_prozent"] == 25
        assert caplog.text.count("NVMe antwortet nicht") == 1
        assert caplog.text.count("antwortet nicht") == 1
    finally:
        weiter_gehts.set()
    await platz(entry, "temperatur", neu["fuehler"]).auftrag
    await k.abfrage.async_refresh()
    assert set(daten(entry)["temperatur"]) == {CPU, neu["fuehler"]}


async def test_neu_laden_mit_haengendem_fuehler(
    hass, rechner, monkeypatch, hass_storage
) -> None:
    """Es wartet nicht auf ihn und nimmt Home Assistant keinen seiner Fäden weg.

    Davon gibt es nur 64. Nach gut 60 Mal Neuladen stand hier alles still.
    """
    entry = await zwei_prozessoren(hass, rechner)
    monkeypatch.setattr(klasse("temperatur"), "ZEITLIMIT_ABFRAGE", 0.3)
    weiter_gehts, grad, haengen = threading.Event(), chips.grad, []

    def haengt(datei):
        if datei.parent.name == "hwmon1":
            haengen.append(threading.current_thread())
            weiter_gehts.wait(10)
            return 99.0  # kommt erst, wenn längst ein anderer misst
        return grad(datei)

    monkeypatch.setattr(chips, "grad", haengt)
    zwischenmessen(entry)
    try:
        for _ in range(4):
            async with asyncio.timeout(3):
                await hass.config_entries.async_reload(entry.entry_id)
            assert entry.state is ConfigEntryState.LOADED
            assert set(daten(entry)["temperatur"]) == {ZWEITE_CPU}
        async with asyncio.timeout(3):
            assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        weiter_gehts.set()
    # Vorher 5: Mit jedem Neuladen kam einer dazu. Jetzt bleibt es bei einem zwischen den
    # Abfragen und einem aus der Abfrage selbst
    assert len(haengen) == 2
    for faden in haengen:
        assert faden.daemon  # die von Home Assistant sind es nicht
        await hass.async_add_executor_job(faden.join, 5)
    await hass.async_block_till_done()
    await asyncio.sleep(0)
    gespeichert = hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]
    assert {h[2] for h in gespeichert["verlauf"][CPU].values()} == {45.0}


async def test_mittelwert_hoechstens_eine_minute(hass, rechner) -> None:
    entry = await einrichten(hass, ["temperatur"])
    m = platz(entry, "temperatur").block
    m._proben.clear()
    m._proben.extend([(0, 90.0), (100, 30.0), (150, 33.0)])
    assert m._mittel(155) == 33  # Abfrage alle 30 s
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "intervall": 3600}
    )
    await hass.async_block_till_done()
    assert m._mittel(155) == 31.5


async def nur_von_hand(hass, entry):
    """Abfragen und Messungen dazwischen nur noch, wenn der Test sie auslöst."""
    hass.config_entries.async_update_entry(entry, pref_disable_polling=True)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data


async def test_mittelwert_nur_seit_der_letzten_abfrage(hass, rechner, freezer) -> None:
    """Auch nach einer Abfrage von Hand zählt nichts von davor mit."""
    entry = await einrichten(hass, ["temperatur"])
    k, e = await nur_von_hand(hass, entry), ids(hass, entry)
    for milligrad in (85000, 25000):
        freezer.tick(5)
        rechner.datei(FUEHLER, str(milligrad))
        await k.abfrage.async_refresh()
        assert daten(entry)["temperatur"][CPU] == milligrad / 1000
    # Max und Min führen ihr eigenes Gedächtnis
    assert float(hass.states.get(e["temperatur_max_7_tage"]).state) == 85
    assert float(hass.states.get(e["temperatur_min_7_tage"]).state) == 25

    for grad in (40, 40, 50):  # Messungen zwischen zwei Abfragen zählen alle mit
        freezer.tick(2)
        platz(entry, "temperatur").block._aufnehmen(grad, time.monotonic())
    freezer.tick(2)
    rechner.datei(FUEHLER, "30000")
    await k.abfrage.async_refresh()
    assert daten(entry)["temperatur"][CPU] == 40


async def test_messung_laeuft_ueber_die_abfrage_hinaus(
    hass, rechner, freezer, monkeypatch
) -> None:
    """Sie begann davor, also zählt sie für die nächste Abfrage nicht mehr mit."""
    entry = await einrichten(hass, ["temperatur"])
    k, e = await nur_von_hand(hass, entry), ids(hass, entry)
    fertig = threading.Event()
    m = platz(entry, "temperatur").block
    monkeypatch.setattr(m, "nachmessen", lambda: fertig.wait(5) and 85)
    freezer.tick(2)
    messung = hass.async_create_background_task(m._zwischenmessen(), "Messung")
    freezer.tick(1)
    await k.abfrage.async_refresh()
    fertig.set()
    await messung
    freezer.tick(5)
    rechner.datei(FUEHLER, "25000")
    await k.abfrage.async_refresh()
    assert daten(entry)["temperatur"][CPU] == 25  # hier standen 55
    assert float(hass.states.get(e["temperatur_max_7_tage"]).state) == 85


async def test_uhr_wird_zurueckgestellt(hass, rechner, freezer) -> None:
    """Max und Min nennen nie einen Zeitpunkt, der noch kommt."""
    freezer.move_to("2026-12-27 12:40:00+00:00")
    entry = await einrichten(hass, ["temperatur"])
    k, e = await nur_von_hand(hass, entry), ids(hass, entry)
    freezer.tick(60)
    rechner.datei(FUEHLER, "95000")
    await k.abfrage.async_refresh()

    def hoechster():
        s = hass.states.get(e["temperatur_max_7_tage"])
        return float(s.state), s.attributes["zeitpunkt"] <= dt_util.utcnow()

    assert hoechster() == (95, True)
    freezer.move_to("2026-12-27 12:10:00+00:00")
    rechner.datei(FUEHLER, "50000")
    await k.abfrage.async_refresh()
    assert hoechster() == (50, True)
    assert float(hass.states.get(e["temperatur_aktuell"]).state) == 50
    freezer.move_to("2026-12-27 12:45:00+00:00")
    await k.abfrage.async_refresh()
    assert hoechster() == (95, True)  # gemessen war es ja


async def test_nur_cpu_wird_oefter_gemessen(
    hass, rechner, freezer, monkeypatch
) -> None:
    """Festplatten sollen schlafen können."""
    entry = await einrichten(hass, ["temperatur"])
    flows = hass.config_entries.subentries
    f = await flows.async_init(
        (entry.entry_id, "temperatur"), context={"source": "user"}
    )
    nvme = {"fuehler": "hwmon:nvme:Composite", "werte": ["aktuell"]}
    await flows.async_configure(f["flow_id"], nvme)
    await hass.async_block_till_done()
    gemessen, grad = [], chips.grad
    monkeypatch.setattr(
        chips, "grad", lambda d: gemessen.append(d.parent.name) or grad(d)
    )
    await messtakt(hass, freezer, entry, 5)
    assert gemessen == ["hwmon1"] * 5
    await weiter(hass, freezer)
    assert gemessen.count("hwmon0") == 1

    # Wer das Abfragen in Home Assistant abschaltet, will auch das nicht
    hass.config_entries.async_update_entry(entry, pref_disable_polling=True)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    gemessen.clear()
    await messtakt(hass, freezer, entry, 3)
    assert not gemessen


async def test_nachzuegler_nach_dem_neuladen(
    hass, rechner, freezer, hass_storage
) -> None:
    """Eine späte Messung darf den Stand des Nachfolgers nicht überschreiben."""
    # „sauber“ schreibt nur noch das Modul Laufzeit, deshalb ist es dabei
    entry = await einrichten(hass, ["temperatur", "laufzeit"])
    alt = platz(entry, "temperatur").block
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    alt._aufnehmen(99.0, time.monotonic())
    await weiter(hass, freezer, SPEICHERN_NACH + 1)
    gespeichert = hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]
    assert gespeichert["sauber"] is False
    assert {h[2] for h in gespeichert["verlauf"][CPU].values()} == {45.0}


async def test_haengender_fuehler(hass, rechner, monkeypatch, caplog) -> None:
    """Antwortet einer nicht mehr, fehlen seine Werte und alle anderen laufen."""
    entry = await einrichten(hass)
    e, k = ids(hass, entry), entry.runtime_data
    monkeypatch.setattr(klasse("temperatur"), "ZEITLIMIT_ABFRAGE", 0.3)
    datei = rechner.wurzel / FUEHLER
    datei.unlink()
    os.mkfifo(datei)  # Lesen wartet hier, bis jemand hineinschreibt
    rechner.datei(
        "proc/meminfo", "MemTotal: 1000 kB\nMemFree: 9 kB\nMemAvailable: 100 kB\n"
    )
    offen = os.open(datei, os.O_RDWR | os.O_NONBLOCK)  # hält die Leitung offen
    try:
        async with asyncio.timeout(10):
            for _ in range(3):
                await k.abfrage.async_refresh()
        zwischenmessen(entry)
        (erste,) = messungen(entry, CPU)
        zwischenmessen(entry)
        assert messungen(entry, CPU) == {erste} and not erste.done()
        assert float(hass.states.get(e["ram_belegt_prozent"]).state) == 90
        assert hass.states.get(e["temperatur_aktuell"]).state == "unavailable"
        assert caplog.text.count("antwortet nicht") == 1
    finally:
        datei.unlink()
        rechner.datei(FUEHLER, "47000\n")
        os.close(offen)
    await hass.async_add_executor_job(time.sleep, 0.1)
    await k.abfrage.async_refresh()
    assert 45 < float(hass.states.get(e["temperatur_aktuell"]).state) <= 47


async def test_blockierte_messung(hass, rechner, monkeypatch) -> None:
    """Wie oben, aber der Fühler hängt beim Lesen selbst und kommt wieder."""
    entry = await einrichten(hass)
    k = entry.runtime_data
    monkeypatch.setattr(klasse("temperatur"), "ZEITLIMIT_ABFRAGE", 0.3)
    weiter_gehts, grad = threading.Event(), chips.grad

    def haengt(datei):
        if "hwmon1" in str(datei):
            weiter_gehts.wait(5)
        return grad(datei)

    monkeypatch.setattr(chips, "grad", haengt)
    try:
        await k.abfrage.async_refresh()
        assert CPU not in daten(entry)["temperatur"]
        assert daten(entry)["ram"]["belegt_prozent"] == 25
    finally:
        weiter_gehts.set()
    await platz(entry, "temperatur").auftrag
    await k.abfrage.async_refresh()
    assert daten(entry)["temperatur"][CPU] == 45


async def test_ueberlappende_abfragen(hass, rechner, monkeypatch, caplog) -> None:
    """Eine zweite Abfrage liest nicht doppelt und hält die laufende nicht für tot."""
    entry = await einrichten(hass)
    gelesen, lesen = [], klasse("temperatur").lesen

    def langsam(m):
        gelesen.append(m)
        time.sleep(0.05)
        return lesen(m)

    async def abfragen():
        main = entry.runtime_data
        await main.abfrage.runde(main.plaetze.values())
        return daten(entry)

    monkeypatch.setattr(klasse("temperatur"), "lesen", langsam)
    a, b = await asyncio.gather(abfragen(), abfragen())
    assert a["temperatur"] == b["temperatur"] == {CPU: 45.0}
    assert len(gelesen) == 1
    assert "antwortet nicht" not in caplog.text


async def test_formulare_fuer_die_oberflaeche(hass, rechner, hass_client) -> None:
    """Alle Formulare über denselben Weg holen wie der Browser."""
    assert await async_setup_component(hass, "config", {})
    client = await hass_client()
    pfad = "/api/config/config_entries"

    async def senden(adresse, daten):
        antwort = await client.post(f"{pfad}/{adresse}", json=daten)
        assert antwort.status == 200, await antwort.text()
        await hass.async_block_till_done()
        return await antwort.json()

    f = await senden("flow", {"handler": DOMAIN})
    assert {x["name"] for x in f["data_schema"]} == {
        "name",
        "intervall",
        "module",
        "board",
    }
    f = await senden(
        f"flow/{f['flow_id']}", {"name": "Test", "intervall": 30, "module": []}
    )
    entry = hass.config_entries.async_entries(DOMAIN)[0]

    f = await senden("options/flow", {"handler": entry.entry_id})
    assert {x["name"] for x in f["data_schema"]} == {"intervall", "board"}
    await senden(f"options/flow/{f['flow_id']}", {"intervall": 60})
    assert entry.runtime_data.intervall == 60

    ziele = {"datentraeger": "/config", "netzwerk": "end0"}
    for art in MODULE:
        f = await senden("subentries/flow", {"handler": [entry.entry_id, art]})
        assert f["type"] == "form"
        if art in ziele:
            f = await senden(f"subentries/flow/{f['flow_id']}", {"ziel": ziele[art]})
        assert "werte" in {x["name"] for x in f["data_schema"]}
        f = await senden(f"subentries/flow/{f['flow_id']}", {})
        assert f["type"] == "create_entry"
    assert len(entry.subentries) == len(MODULE)
    # Steht erst hier: Solange nichts angedockt ist, läuft keine Abfrage mehr
    assert entry.runtime_data.abfrage.update_interval.total_seconds() == 60


async def test_datentraeger_und_netzwerk(hass, rechner, freezer) -> None:
    entry = await einrichten(hass, ["datentraeger", "netzwerk"])
    assert modul(entry, "datentraeger").data["ziel"] == "/config"
    assert modul(entry, "netzwerk").data["ziel"] == "end0"
    for art in ("datentraeger", "netzwerk"):
        await auswaehlen(hass, entry, art, werte=[w.key for w in MODULE[art].werte])
    e = ids(hass, entry)

    def wert(name):
        return float(hass.states.get(e[name]).state)

    freezer.tick(10)
    rechner.platte(gelesen=2048 + 40960, geschrieben=4096 + 20480, ms=6000)
    rechner.netz(empfangen=10**9 + 125 * 10**6, gesendet=10**8 + 12_500_000)
    await entry.runtime_data.abfrage.async_refresh()
    assert (wert("datentraeger_lesen"), wert("datentraeger_schreiben")) == (2, 1)
    assert wert("datentraeger_auslastung") == 50
    summe = wert("datentraeger_belegt_prozent") + wert("datentraeger_frei_prozent")
    assert summe == pytest.approx(100)
    assert (wert("netzwerk_empfangen"), wert("netzwerk_senden")) == (100, 10)
    assert (wert("netzwerk_empfangen_prozent"), wert("netzwerk_link")) == (10, 1000)

    # Zähler springt zurück: Lücke statt einer negativen Rate
    freezer.tick(10)
    rechner.netz(empfangen=5, gesendet=5)
    await entry.runtime_data.abfrage.async_refresh()
    assert hass.states.get(e["netzwerk_empfangen"]).state == "unavailable"

    # Genauso, wenn das eine Abfrage kurz nach der letzten trifft
    for tick, zaehler, zustand in (
        (10, 12_500_005, "10.0"),
        (0.2, 0, "unavailable"),
        (10, 12_500_000, "10.0"),
    ):
        freezer.tick(tick)
        rechner.netz(empfangen=zaehler, gesendet=zaehler)
        await entry.runtime_data.abfrage.async_refresh()
        assert hass.states.get(e["netzwerk_empfangen"]).state == zustand

    # ausgehängt: Lücke statt der Werte des Ordners darunter
    rechner.datei("proc/self/mounts", "overlay / overlay rw 0 0\n")
    await entry.runtime_data.abfrage.async_refresh()
    assert hass.states.get(e["datentraeger_belegt"]).state == "unavailable"


@pytest.mark.parametrize(
    ("art", "wert", "anteil"),
    [
        ("datentraeger", "belegt", 87.4),
        ("datentraeger", "frei", 87.4),
        ("ram", "belegt", 25),
        ("ram", "verfuegbar", 25),
    ],
)
async def test_mengen_nennen_den_anteil(
    hass, rechner, monkeypatch, art, wert, anteil
) -> None:
    """Aus belegt und gesamt folgt er nicht: Laufwerke halten einen Teil zurück."""
    gib = 1024**3 // 4096
    platte = SimpleNamespace(
        f_blocks=100 * gib, f_bfree=17 * gib, f_bavail=12 * gib, f_frsize=4096
    )
    monkeypatch.setattr(os, "statvfs", lambda _: platte)
    entry = await einrichten(hass, [art])
    await auswaehlen(hass, entry, art, werte=[wert, "gesamt"])
    e = ids(hass, entry)
    menge = hass.states.get(e[f"{art}_{wert}"])
    assert menge.attributes["belegt_prozent"] == anteil
    # Die Datenbank bekommt davon nichts ab
    assert "belegt_prozent" in menge.state_info["unrecorded_attributes"]
    gesamt = hass.states.get(e[f"{art}_gesamt"])
    assert "belegt_prozent" not in gesamt.attributes


async def test_load_nicht_lesbar(hass, rechner, freezer) -> None:
    """Er fehlt allein. Auslastung und Kerne laufen weiter, und er kommt von selbst wieder."""
    rechner.datei("sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", "1800000\n")
    entry = await einrichten(hass, ["cpu"])
    await auswaehlen(hass, entry, "cpu", werte=[w.key for w in MODULE["cpu"].werte])
    e = ids(hass, entry)
    for nr, load in enumerate(("", "0.50 0.40 0.30 1/200 999\n"), 1):
        rechner.datei("proc/loadavg", load)
        rechner.cpu(belegt=1000 + nr * 300, leer=9000 + nr * 700)
        await weiter(hass, freezer)
        fehlt = {k for k, x in e.items() if hass.states.get(x).state == "unavailable"}
        werte = {f"cpu_load_{x}" for x in ("1", "5", "15", "prozent")}
        assert fehlt == (set() if load else werte)
        assert float(hass.states.get(e["cpu_auslastung"]).state) == 30
        assert float(hass.states.get(e["cpu_auslastung_kern-1"]).state) == 30


async def test_laufzeit_nicht_lesbar(hass, rechner, freezer) -> None:
    """„Unsauber beendet“ steht auch dann noch da. Darauf baut das Board."""
    entry = await einrichten(hass, ["laufzeit"])
    AUSFALL["laufzeit"](rechner)
    await weiter(hass, freezer)
    zustaende = {k: hass.states.get(v).state for k, v in ids(hass, entry).items()}
    assert zustaende == {
        "laufzeit_rechner_start": "unavailable",
        "laufzeit_ha_start": "unavailable",
        "laufzeit_unsauber_beendet": "off",
    }


@pytest.mark.parametrize(
    ("datei", "wer"), [("proc/uptime", "Rechner"), ("proc/self/stat", "HA")]
)
async def test_laufzeit_halb_lesbar(hass, rechner, freezer, caplog, datei, wer) -> None:
    """Ohne /proc/uptime fehlte auch „HA gestartet“, das gar nicht darin steht."""
    entry = await einrichten(hass, ["laufzeit"])
    alle = [w.key for w in MODULE["laufzeit"].werte]
    await auswaehlen(hass, entry, "laufzeit", werte=alle)
    e = ids(hass, entry)

    def ohne_wert() -> set[str]:
        return {k for k, x in e.items() if hass.states.get(x).state == "unavailable"}

    text = (rechner.wurzel / datei).read_text()
    fehlt = {f"laufzeit_{wer.casefold()}_{x}" for x in ("start", "laufzeit")}
    for kaputt in (None, "", "unlesbar 1 2"):
        if kaputt is None:
            (rechner.wurzel / datei).unlink()
        else:
            rechner.datei(datei, kaputt)
        await weiter(hass, freezer)
        assert ohne_wert() == fehlt
    assert caplog.text.count(f"Laufzeit {wer} nicht lesbar") == 1
    kann = await hass.async_add_executor_job(klasse("laufzeit").kann)
    assert kann == set(alle) - {x.partition("_")[2] for x in fehlt}

    rechner.datei(datei, text)
    await weiter(hass, freezer)
    assert not ohne_wert()
    assert f"Laufzeit {wer} wieder lesbar" in caplog.text


async def test_min_max_sieben_tage(hass, rechner, freezer) -> None:
    entry = await einrichten(hass, ["temperatur"])
    assert "coretemp" in modul(entry, "temperatur").title
    e = ids(hass, entry)

    def werte():
        return tuple(
            hass.states.get(e[f"temperatur_{k}"]).state
            for k in ("aktuell", "max_7_tage", "min_7_tage")
        )

    for milligrad in (71000, 40000):
        rechner.datei(FUEHLER, str(milligrad))
        await weiter(hass, freezer)
    assert werte() == ("40.0", "71.0", "40.0")

    (rechner.wurzel / FUEHLER).unlink()
    await weiter(hass, freezer)
    assert werte() == ("unavailable", "71.0", "40.0")

    rechner.datei(FUEHLER, "50000")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert werte() == ("50.0", "71.0", "40.0")  # Verlauf überlebt das Neuladen
    assert hass.states.get(e["temperatur_max_7_tage"]).attributes["stunden_mit_daten"]

    await weiter(hass, freezer, 7 * 86400)
    assert werte() == ("50.0", "50.0", "50.0")


async def test_unsauber_beendet(hass, rechner, monkeypatch, hass_storage) -> None:
    entry = await einrichten(hass, ["laufzeit"])
    e = ids(hass, entry)["laufzeit_unsauber_beendet"]
    speicher = f"{DOMAIN}.{entry.entry_id}"
    laufzeit = importlib.import_module(klasse("laufzeit").__module__)
    assert hass.states.get(e).state == "off"

    async def neustart(sauber, prozess):
        assert await hass.config_entries.async_unload(entry.entry_id)
        hass_storage[speicher]["data"]["sauber"] = sauber
        monkeypatch.setattr(laufzeit, "PROZESS", prozess)
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    await neustart(False, "nach dem Absturz")
    assert hass.states.get(e).state == "on"
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(e).state == "on"  # bloßes Neuladen löscht den Befund nicht

    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert hass_storage[speicher]["data"]["sauber"] is True
    await neustart(True, "nach sauberem Ende")
    assert hass.states.get(e).state == "off"


@pytest.mark.parametrize(
    ("sprache", "ram", "laufzeit"),
    [
        ("de", "sensor.ha_server_ram_belegt", "HA-Server Laufzeit"),
        ("en", "sensor.ha_server_ram_used", "HA-Server Uptime"),
        ("fr", "sensor.ha_server_ram_utilise", "HA-Server Temps de fonctionnement"),
        # Bei nichtlateinischer Schrift nimmt Home Assistant für die IDs Englisch
        ("bg", "sensor.ha_server_ram_used", "HA-Server Време на работа"),
        ("ja", "sensor.ha_server_ram_used", "HA-Server Uptime"),
    ],
)
async def test_namen_in_der_sprache_der_anlage(
    hass, rechner, sprache, ram, laufzeit
) -> None:
    hass.config.language = sprache
    entry = await einrichten(hass, ["ram", "laufzeit"])
    assert ids(hass, entry)["ram_belegt"] == ram
    geraete = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert laufzeit in {g.name for g in geraete}


async def test_zweite_messung_kommt_bald(hass, rechner, freezer) -> None:
    """Auch bei einer Stunde Abstand sind CPU-Last und Raten nach Sekunden da."""
    entry = await einrichten(hass, ["cpu", "netzwerk"])
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "intervall": 3600}
    )
    await hass.async_block_till_done()
    e = ids(hass, entry)
    assert hass.states.get(e["cpu_auslastung"]).state == "unavailable"
    rechner.cpu(belegt=1250, leer=9750)
    await weiter(hass, freezer, ZWEITE_MESSUNG + 1)
    assert hass.states.get(e["cpu_auslastung"]).state == "25.0"
    assert hass.states.get(e["netzwerk_empfangen"]).state != "unavailable"


async def test_zweite_messung_faellt_beim_entladen_weg(hass, rechner, freezer) -> None:
    entry = await einrichten(hass, ["cpu"])
    p = platz(entry, "cpu")
    await hass.config_entries.async_unload(entry.entry_id)
    vorher = p.daten, p.abgefragt
    assert p.abgefragt
    await weiter(hass, freezer, ZWEITE_MESSUNG + 1)
    assert p.daten is vorher[0] and p.abgefragt == vorher[1]


async def test_ein_defektes_modul_trifft_nur_sich(hass, rechner) -> None:
    """Je Modul steht das in tests/module, hier laufen beide zusammen."""
    entry = await einrichten(hass, ["ram", "cpu"])
    (rechner.wurzel / "proc/meminfo").unlink()
    await entry.runtime_data.abfrage.async_refresh()
    assert daten(entry)["ram"] == {}
    assert daten(entry)["cpu"]["kerne"] == 2


async def test_konfigurieren_behaelt_andere_optionen(hass, rechner) -> None:
    """Neu seit 0.4.0: Welche Module abgeschaltet sind, steht in denselben Optionen."""
    entry = await einrichten(hass, ["ram", "cpu"])
    aus = platz(entry, "cpu")
    await entry.runtime_data.schalten(aus, an=False)
    flows = hass.config_entries.options
    f = await flows.async_init(entry.entry_id)
    f = await flows.async_configure(f["flow_id"], {"intervall": 45, "board": "aus"})
    await hass.async_block_till_done()
    assert f["type"] == "create_entry"
    assert entry.options["intervall"] == 45
    assert entry.options["deaktiviert"] == [aus.key]
    assert teile(entry) == {("ram", None)}
