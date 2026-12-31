"""Welche Module der Main findet und warum er eines nicht nimmt."""

from __future__ import annotations

import json
import shutil
import sys

import pytest
from homeassistant.helpers import issue_registry as ir
from werkbank import EINFACH

from custom_components.systempuls.const import CONF_FREIGABEN, DOMAIN
from custom_components.systempuls.main import verzeichnis
from custom_components.systempuls.main.verzeichnis import ModulFehler, passt, suchen


@pytest.mark.pflicht(3)
async def test_neues_modul_ohne_neustart(hass, werkbank) -> None:
    """Installieren, nachsehen, freigeben, andocken: Der Main kennt es vorher nicht."""
    werkbank.modul("alt")
    m = await werkbank.laden(hass, "alt")
    alt = m.platz("alt").block
    ordner = werkbank.modul("neu")
    assert "neu" not in m.main.verzeichnis.arten
    await m.main.nachsehen()
    art = m.main.verzeichnis.arten["neu"]
    assert art.erweiterung and art.herkunft == "traeger_neu" and not art.problem
    # Bis hier wurde nur gelesen, kein Programmcode ausgeführt
    assert art.klasse is None and f"{art.paket}.modul" not in sys.modules
    with pytest.raises(ModulFehler, match="freigabe"):
        await m.main.verzeichnis.klasse(art, m.main.freigaben)
    await m.main.freigeben("neu", verzeichnis.pruefsumme(ordner))
    assert art.klasse and m.platz("alt").block is alt


@pytest.mark.pflicht(3)
async def test_mitgeliefertes_modul_wird_von_selbst_gefunden(hass, werkbank) -> None:
    """Ein Ordner in module/ reicht, freigegeben werden muss er nicht."""
    werkbank.modul("eigen", mitgeliefert=True)
    m = await werkbank.laden(hass, "eigen")
    assert m.zustand("eigen") == "bereit"
    assert not m.main.verzeichnis.arten["eigen"].erweiterung


@pytest.mark.pflicht(3)
@pytest.mark.parametrize(
    ("datei", "inhalt", "grund"),
    [
        ("modul.json", "{kaputt", "manifest"),
        ("modul.json", "[]", "manifest"),
        ("modul.json", '{"id": "eins"}', "manifest"),
        ("modul.json", {"id": "Groß"}, "manifest"),
        ("modul.json", {"unbekannt": 1}, "manifest"),
        ("modul.json", {"version": "neu"}, "manifest"),
        ("modul.json", {"datum": "31.12.2026"}, "manifest"),
        ("modul.json", {"werte": [{"key": "a"}, {"key": "a"}]}, "manifest"),
        ("modul.json", {"werte": [{"key": "a", "klasse": "quatsch"}]}, "manifest"),
        ("modul.json", {"werte": [{"key": "a", "klasse": "enum"}]}, "manifest"),
        ("modul.json", {"mehrfach": True}, "manifest"),
        ("modul.json", {"einbindung": "einstellung", "werte": []}, "manifest"),
        (
            "modul.json",
            {"einstellungen": [{"key": "x", "art": "zahl", "vorgabe": 5, "max": 3}]},
            "manifest",
        ),
        ("texte.json", "", "manifest"),
        ("texte.json", "{}", "manifest"),
        ("modul.py", "import homeassistant", "vertrag"),
        ("modul.py", "from homeassistant.core import HomeAssistant", "vertrag"),
        ("modul.py", "from custom_components.systempuls.main import platz", "vertrag"),
        (
            "modul.py",
            "from custom_components.systempuls.module.ram import modul",
            "vertrag",
        ),
        ("modul.py", "from custom_components.anderes.systempuls import x", "vertrag"),
        ("modul.py", "from ... import systempuls", "vertrag"),
        ("modul.py", "import requests", "vertrag"),
        ("modul.py", "import importlib", "vertrag"),
        ("modul.py", "__import__('os')", "vertrag"),
        ("modul.py", "import asyncio\nasyncio.create_task(x())", "vertrag"),
        ("modul.py", "from threading import Thread", "vertrag"),
        ("modul.py", "class A:\n def f(self):\n  self.main._platz", "vertrag"),
        ("modul.py", "class A:\n def f(self):\n  self.main.hass", "vertrag"),
        ("modul.py", "def (", "vertrag"),
        ("noch_eine.py", "import homeassistant", "vertrag"),
    ],
)
async def test_unbrauchbares_modul(hass, werkbank, datei, inhalt, grund) -> None:
    """Es steht mit Begründung in der Liste, wird nie geladen und stört niemanden."""
    werkbank.modul("gut")
    ordner = werkbank.modul("eins")
    if isinstance(inhalt, dict):
        inhalt = json.dumps(json.loads((ordner / datei).read_text("utf-8")) | inhalt)
    (ordner / datei).write_text(inhalt, "utf-8")
    m = await werkbank.laden(hass, "gut")
    arten = m.main.verzeichnis.arten
    schlecht = next(a for a in arten.values() if a.id != "gut")
    assert schlecht.problem.code == grund
    with pytest.raises(ModulFehler):
        await m.main.verzeichnis.klasse(schlecht, {schlecht.id: schlecht.pruefsumme})
    assert not any(n.endswith("traeger_eins.modul") for n in sys.modules)
    assert m.zustand("gut") == "bereit"


@pytest.mark.pflicht(8)
@pytest.mark.parametrize(
    ("gebraucht", "geht"),
    [("1.0", True), ("1.1", False), ("0.9", False), ("2.0", False), ("1.10", False)],
)
async def test_schnittstelle(hass, werkbank, gebraucht, geht) -> None:
    """Vorn dieselbe Zahl, hinten höchstens die vorhandene."""
    werkbank.modul("eins", schnittstelle=gebraucht)
    m = await werkbank.laden(hass, "eins")
    assert m.zustand("eins") == ("bereit" if geht else "inkompatibel schnittstelle")
    assert (m.platz("eins").block is not None) is geht
    assert passt("1.2", "1.10") and not passt("1.10", "1.2")


@pytest.mark.pflicht(8)
async def test_abhaengigkeit_zu_alt(hass, werkbank) -> None:
    werkbank.modul("basis", version="1.9.0")
    werkbank.modul("braucht", abhaengigkeiten={"basis": {"ab": "1.10"}})
    werkbank.modul("mag", abhaengigkeiten={"basis": {"ab": "1.10", "pflicht": False}})
    m = await werkbank.laden(hass, "basis", "braucht", "mag")
    assert m.zustand("braucht") == "inkompatibel abhaengigkeit_alt"
    assert m.platz("braucht").grund.werte == ("basis", "1.10", "1.9.0")
    assert m.zustand("mag") == m.zustand("basis") == "bereit"


@pytest.mark.pflicht(9)
async def test_doppelte_id(hass, werkbank) -> None:
    """Eine Erweiterung kann ein mitgeliefertes Modul weder ersetzen noch verdrängen."""
    werkbank.modul("ram", mitgeliefert=True)
    werkbank.modul("ram", traeger="boese", code="S.log.append('geladen')\n" + EINFACH)
    werkbank.modul("x", traeger="a_erste")
    werkbank.modul("x", traeger="b_zweite")
    m = await werkbank.laden(hass, "ram", "x")
    arten = m.main.verzeichnis.arten
    assert set(arten) == {"ram", "ram@boese", "x", "x@b_zweite"}
    assert not arten["ram"].erweiterung and arten["ram@boese"].problem.code == "doppelt"
    assert arten["x"].herkunft == "a_erste"
    assert arten["x@b_zweite"].problem.werte == ("x", "a_erste")
    assert m.zustand("ram") == m.zustand("x") == "bereit"
    assert "geladen" not in werkbank.S.log


@pytest.mark.pflicht(9)
async def test_doppelte_schluessel(hass, werkbank) -> None:
    """Zwei Module dürfen sich in der Speicherdatei nicht dasselbe Fach teilen."""
    werkbank.modul("eins", speicher=["verlauf"])
    werkbank.modul("zwei", speicher=["verlauf"])
    m = await werkbank.laden(hass, "eins", "zwei")
    assert m.zustand("eins") == "bereit"
    assert m.zustand("zwei") == "inkompatibel schluessel"


@pytest.mark.pflicht(7)
async def test_kreis(hass, werkbank) -> None:
    """Module, die sich gegenseitig brauchen, laufen nicht. Wer nur daran hängt, wartet."""
    werkbank.modul("a", abhaengigkeiten={"b": {}})
    werkbank.modul("b", abhaengigkeiten={"c": {"pflicht": False}})
    werkbank.modul("c", abhaengigkeiten={"a": {}})
    werkbank.modul("d", abhaengigkeiten={"a": {}})
    werkbank.modul("e")
    m = await werkbank.laden(hass, "a", "b", "c", "d", "e")
    assert {m.zustand(n) for n in "abc"} == {"inkompatibel kreis"}
    assert m.platz("a").grund.werte[0].count("→") == 3
    assert m.zustand("d") == "wartet abhaengigkeit_wartet"
    assert m.zustand("e") == "bereit"


@pytest.mark.pflicht(3)
async def test_freigabe_gilt_nur_fuer_diese_dateien(hass, werkbank) -> None:
    """Ändert sich eine Datei, läuft nach dem nächsten Start nichts davon ungefragt."""
    ordner = werkbank.modul("eins", dateien={"www/karte.js": "// alt"})
    m = await werkbank.laden(hass, "eins")
    assert m.zustand("eins") == "bereit"
    werkbank.schreiben(ordner / "www/karte.js", "// neu")
    await m.main.nachsehen()
    assert m.zustand("eins") == "bereit"  # Die alte Fassung läuft, bis er zustimmt

    assert await hass.config_entries.async_unload(m.entry.entry_id)
    from custom_components.systempuls.main.verwaltung import VERZEICHNIS

    del hass.data[VERZEICHNIS]  # wie nach einem Neustart von Home Assistant
    werkbank.aufraeumen()
    werkbank.S.log.clear()
    assert await hass.config_entries.async_setup(m.entry.entry_id)
    assert m.zustand("eins") == "wartet freigabe"
    assert werkbank.S.log == [] and m.platz("eins").art.klasse is None
    meldung = ir.async_get(hass).async_get_issue(DOMAIN, "freigabe_unter0eins")
    assert meldung and meldung.is_fixable

    with pytest.raises(ModulFehler, match="geaendert"):
        await m.main.freigeben("eins", "veraltet")
    neu = verzeichnis.pruefsumme(ordner)
    await m.main.freigeben("eins", neu)
    assert m.zustand("eins") == "bereit"
    assert m.entry.options[CONF_FREIGABEN] == {"eins": neu}
    assert ir.async_get(hass).async_get_issue(DOMAIN, "freigabe_unter0eins") is None


@pytest.mark.pflicht(3)
async def test_erweiterung_im_betrieb_aktualisieren(hass, werkbank) -> None:
    """Neue Fassung ohne Neustart von Home Assistant, nur dieses Modul hält kurz an."""
    werkbank.modul("eins")
    werkbank.modul("zwei")
    m = await werkbank.laden(hass, "eins", "zwei")
    zwei = m.platz("zwei").block
    neu = werkbank.modul(
        "eins",
        EINFACH.replace('"a": 1', '"a": 42'),
        version="1.1.0",
        werte=[{"key": "a", "einheit": "%"}, {"key": "b"}],
    )
    await m.main.nachsehen()
    assert m.platz("eins").manifest.version == "1.0.0" and m.wert("eins") == "1"
    await m.main.freigeben("eins", verzeichnis.pruefsumme(neu))
    await m.warten()
    assert m.platz("eins").manifest.version == "1.1.0" and m.wert("eins") == "42"
    assert m.zustand("eins") == "bereit" and m.platz("zwei").block is zwei
    # Dieselbe Entität, jetzt mit der Einheit aus dem neuen Steckbrief
    zustand = hass.states.get("sensor.rechner_eins_a")
    assert zustand.attributes["unit_of_measurement"] == "%"
    assert "restored" not in zustand.attributes


@pytest.mark.pflicht(3)
async def test_kaputtes_update_laesst_die_alte_fassung_laufen(hass, werkbank) -> None:
    werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    neu = werkbank.modul("eins", "raise RuntimeError('kaputt')", version="1.1.0")
    await m.main.nachsehen()
    alte = dict(m.entry.options[CONF_FREIGABEN])
    with pytest.raises(ModulFehler, match="laden"):
        await m.main.freigeben("eins", verzeichnis.pruefsumme(neu))
    await m.runde()
    assert m.platz("eins").manifest.version == "1.0.0"
    assert m.zustand("eins") == "bereit" and m.wert("eins") == "1"
    assert m.entry.options[CONF_FREIGABEN] == alte


@pytest.mark.pflicht(3)
async def test_erweiterung_deinstalliert(hass, werkbank) -> None:
    """Sind die Dateien weg, bleiben Einstellungen und Entitäten, bis der Nutzer entscheidet."""
    ordner = werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    from custom_components.systempuls.main.verwaltung import VERZEICHNIS

    assert await hass.config_entries.async_unload(m.entry.entry_id)
    shutil.move(ordner, ordner.parent / "weg")
    del hass.data[VERZEICHNIS]
    assert await hass.config_entries.async_setup(m.entry.entry_id)
    assert m.main.plaetze["unter0eins"].zustand == "wartet"
    assert m.main.plaetze["unter0eins"].grund.code == "fehlt"
    assert hass.states.get("sensor.rechner_eins_a").state == "unavailable"
    shutil.move(ordner.parent / "weg", ordner)
    await m.main.nachsehen()
    assert m.zustand("eins") == "bereit" and m.wert("eins") == "1"


async def test_pruefsumme_ohne_bytecode(werkbank) -> None:
    """Python legt beim Laden __pycache__ an, das ist keine Änderung am Modul."""
    ordner = werkbank.modul("eins")
    vorher = verzeichnis.pruefsumme(ordner)
    werkbank.schreiben(ordner / "__pycache__/modul.cpython-314.pyc", "x")
    assert verzeichnis.pruefsumme(ordner) == vorher
    werkbank.schreiben(ordner / "neu.txt", "")
    assert verzeichnis.pruefsumme(ordner) != vorher


def test_mitgelieferte_module_sind_in_ordnung() -> None:
    """Alle sieben, in der Reihenfolge von früher, und keins hat ein Problem."""
    arten = suchen()
    erwartet = [
        "ram",
        "cpu",
        "temperatur",
        "datentraeger",
        "netzwerk",
        "laufzeit",
        "board",
    ]
    assert [a.id for a in arten.values() if not a.erweiterung] == erwartet
    assert [a.problem for a in arten.values()] == [None] * len(arten)
