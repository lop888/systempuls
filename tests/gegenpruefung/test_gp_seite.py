"""Gegenprüfung: die Verwaltungsseite in einem echten Browser.

python3 -m pytest --noconftest tests/gegenpruefung/test_gp_seite.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

if any(name.startswith("pytest_homeassistant") for name in sys.modules):
    pytest.skip("läuft getrennt, siehe oben", allow_module_level=True)
playwright = pytest.importorskip("playwright.sync_api")

MAIN = Path(__file__).parents[2] / "custom_components/systempuls/main"
BOESE = '<img src=x onerror="window.boese=1">'
TEXTE = json.loads((MAIN / "texte.json").read_text("utf-8"))["de"]["seite"]
KANN = ["einrichten", "deaktivieren", "neustarten", "pruefen", "entfernen"]
STAND = {
    "texte": TEXTE,
    "main": {
        "version": "0.4.0",
        "datum": "2026-12-31",
        "schnittstelle": "1.0",
        "intervall": 30,
        "min": 10,
        "max": 3600,
    },
    "angedockt": [
        {
            "modul": "eins",
            "symbol": None,
            "version": "1.0.0",
            "datum": "2026-12-31",
            "schnittstelle": "1.0",
            "passt": True,
            "herkunft": BOESE,
            "pruefsumme": "a" * 64,
            "platz": "p1",
            "titel": BOESE,
            "zustand": "bereit",
            "zustand_text": BOESE,
            "grund": BOESE,
            "neu": None,
            "wartet": False,
            "kann": KANN,
        }
    ],
    "verfuegbar": [
        {
            "modul": "kaputt",
            "symbol": None,
            "version": None,
            "datum": None,
            "schnittstelle": None,
            "passt": False,
            "herkunft": None,
            "pruefsumme": None,
            "titel": BOESE,
            "grund": BOESE,
            "freigegeben": False,
        }
    ],
}
EINZEL = {
    "platz": "p1",
    "entitaeten": [{"name": BOESE, "entitaet": "sensor.weg"}],
    "ansicht": [
        {"art": "status", "name": BOESE, "wert": BOESE, "stufe": None},
        {"art": "hinweis", "text": BOESE, "stufe": BOESE},
        {
            "art": "tabelle",
            "titel": BOESE,
            "spalten": [BOESE],
            "zeilen": [[BOESE], [None]],
        },
        {
            "art": "diagramm",
            "titel": BOESE,
            "einheit": BOESE,
            "punkte": [[1, 2], [2, None], [3, 4]],
        },
        {"art": "diagramm", "titel": "", "einheit": "", "punkte": []},
        {"art": "neu"},
    ],
    "aktionen": [{"name": "x", "text": BOESE}],
    "abhaengigkeiten": [
        {
            "name": BOESE,
            "pflicht": True,
            "ab": None,
            "zustand": None,
            "zustand_text": None,
        }
    ],
    "stoerungen": [BOESE],
    "protokoll": [
        {"zeit": "2026-12-31T10:00:00+00:00", "text": BOESE, "zustand": None}
    ],
    "technik": {
        "seit": "2026-12-31T10:00:00+00:00",
        "letzte_abfrage": None,
        "dauer": None,
        "naechster_versuch": None,
        "neustarts": 0,
        "liest": [BOESE],
    },
}
AUFBAU = """([stand, einzel, fehler]) => {
  window.rufe = []; window.abos = {};
  window.seite = document.createElement("systempuls-verwaltung");
  document.body.append(seite);
  seite.hass = {
    language: "de", states: {}, locale: {}, config: {time_zone: "UTC"},
    connection: { subscribeMessage: (cb, msg) => {
      if (fehler) return Promise.reject({code: "unknown_command", message: fehler});
      abos[msg.type] = cb;
      setTimeout(() => cb(msg.type.endsWith("modul") ? einzel : stand));
      return Promise.resolve(() => {});
    }},
    callWS: async (msg) => { rufe.push(msg); return msg.type.endsWith("diagnose") ? {x: 1} : null; },
  };
}"""


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        b = p.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            args=["--no-sandbox", "--disable-background-networking"],
        )
        yield b
        b.close()


@pytest.fixture
def seite(browser):
    s = browser.new_page()
    s.meldungen = []
    s.on("pageerror", lambda e: s.meldungen.append(str(e)))
    s.set_content("<body></body>")
    s.add_script_tag(
        content=(MAIN / "www/verwaltung.js").read_text("utf-8"), type="module"
    )
    s.wait_for_function("Boolean(customElements.get('systempuls-verwaltung'))")
    yield s
    s.close()


def test_kein_html_und_kein_absturz(seite) -> None:
    seite.evaluate(AUFBAU, [STAND, EINZEL, None])
    seite.locator("button.titel").click()
    seite.locator("tr.mehr svg").wait_for()
    seite.wait_for_timeout(100)
    assert seite.locator("img").count() == 0
    assert not seite.evaluate("window.boese") and seite.meldungen == []


def test_fehler_beim_ersten_mal_ist_zu_sehen(seite) -> None:
    seite.evaluate(AUFBAU, [STAND, EINZEL, "Keine Verbindung"])
    seite.wait_for_timeout(100)
    text = seite.evaluate("seite.shadowRoot.querySelector('main').parentNode.innerText")
    assert "Keine Verbindung" in text


def test_intervall_bleibt_beim_tippen(seite) -> None:
    """Alle paar Sekunden kommt ein neuer Stand, dann ist die halbe Eingabe weg."""
    seite.evaluate(AUFBAU, [STAND, EINZEL, None])
    feld = seite.locator('input[type="number"]')
    feld.click()
    feld.press("Control+a")
    feld.type("12")
    seite.evaluate("s => abos['systempuls/uebersicht'](s)", STAND)
    feld = seite.locator('input[type="number"]')
    assert feld.input_value() == "12"


def test_offene_diagnose_fragt_nicht_bei_jedem_stand(seite) -> None:
    """Jedes Neuzeichnen löst „toggle“ aus, also läuft diagnose() des Moduls jedes Mal."""
    seite.evaluate(AUFBAU, [STAND, EINZEL, None])
    seite.locator("button.titel").click()
    seite.locator("details summary").click()
    seite.wait_for_timeout(100)
    for _ in range(5):
        seite.evaluate("e => abos['systempuls/modul'](e)", EINZEL)
        seite.wait_for_timeout(50)
    anzahl = seite.evaluate("rufe.filter(r => r.type === 'systempuls/diagnose').length")
    assert anzahl == 1
