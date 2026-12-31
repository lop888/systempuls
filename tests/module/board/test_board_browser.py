"""Das Board in einem echten Browser, mit nachgestelltem Home Assistant.

Braucht nur pytest und Playwright mit Chromium. Läuft getrennt von den anderen Tests,
weil deren Umgebung Netzwerk und Ereignisschleife für sich beansprucht:

    python3 -m pytest --noconftest tests/module/board/test_board_browser.py
"""

from __future__ import annotations

import itertools
import mimetypes
import random
import re
import sys
import time
from pathlib import Path

import pytest

if any(name.startswith("pytest_homeassistant") for name in sys.modules):
    pytest.skip("läuft getrennt, siehe oben", allow_module_level=True)
playwright = pytest.importorskip("playwright.sync_api")

INTEGRATION = Path(__file__).parents[3] / "custom_components/systempuls"
WWW = INTEGRATION / "module/board/www"
NACHBAU = Path(__file__).parent / "nachbau.js"
ADRESSE = "http://systempuls.test"
DESIGNS = sorted(p.stem for p in (WWW / "designs").glob("*.js"))

GERAETE = {
    "haupt": {"name": "HA-Server"},
    "ram": {"model": "RAM"},
    "cpu": {"model": "CPU"},
    "zeit": {"model": "Laufzeit"},
    "warm": {
        "model": "Temperatur coretemp · Package id 0",
        "hw_version": "hwmon:coretemp:Package id 0",
    },
    "platte": {"model": "Datenträger /config", "hw_version": "/config"},
    "lan": {"model": "Netzwerk eno1", "hw_version": "eno1"},
    "innen": {"model": "Netzwerk hassio", "hw_version": "hassio"},
}
# Gerät, Wert, Zustand, Einheit
WERTE = [
    ("ram", "ram_belegt_prozent", 38, "%"),
    ("ram", "ram_belegt", 5.86, "GiB"),
    ("ram", "ram_verfuegbar", 9.55, "GiB"),
    ("ram", "ram_verfuegbar_prozent", 62, "%"),
    ("ram", "ram_gesamt", 15.41, "GiB"),
    ("cpu", "cpu_auslastung", 13, "%"),
    ("cpu", "cpu_load_1", 0.8, None),
    ("cpu", "cpu_kerne", 6, None),
    ("warm", "temperatur_aktuell", 47, "°C"),
    ("warm", "temperatur_max_7_tage", 71, "°C"),
    ("warm", "temperatur_min_7_tage", 35, "°C"),
    ("platte", "datentraeger_belegt_prozent", 35, "%"),
    ("platte", "datentraeger_frei_prozent", 65, "%"),
    ("platte", "datentraeger_frei", 143.3, "GiB"),
    ("lan", "netzwerk_empfangen", 3.1, "Mbit/s"),
    ("lan", "netzwerk_senden", 0.9, "Mbit/s"),
    ("lan", "netzwerk_empfangen_gesamt", 19, "GiB"),
    ("lan", "netzwerk_gesendet_gesamt", 84, "GiB"),
    ("innen", "netzwerk_senden", 0.5, "Mbit/s"),
    ("innen", "netzwerk_empfangen_gesamt", 44, "GiB"),
    ("innen", "netzwerk_gesendet_gesamt", 2, "GiB"),
    ("zeit", "laufzeit_rechner_start", "2026-01-02T03:04:05+00:00", None),
    ("zeit", "laufzeit_ha_start", "2026-01-03T03:04:05+00:00", None),
    ("zeit", "laufzeit_unsauber_beendet", "off", None),
]


def alle(zustand) -> list:
    return [(geraet, art, zustand, einheit) for geraet, art, _, einheit in WERTE]


def mit(gesucht: str, zustand, einheit) -> list:
    return [w if w[1] != gesucht else (w[0], w[1], zustand, einheit) for w in WERTE]


def statt(geraet: str, *neu) -> list:
    """Bei einem Modul ist etwas anderes angehakt als in WERTE."""
    return [*(w for w in WERTE if w[0] != geraet), *((geraet, *n) for n in neu)]


def kerne(*last) -> list:
    werte = [(f"cpu_auslastung_kern-{i}", x, "%") for i, x in enumerate(last)]
    return statt("cpu", *werte)


# 83 von 100 GiB belegt, 5 hält das Dateisystem zurück, 12 sind noch zu haben
VOLL = {"belegt_prozent": 87.4}
BELEGT = ("datentraeger_belegt", 83, "GiB", VOLL)
FREI = ("datentraeger_frei", 12, "GiB", VOLL)
GESAMT = ("datentraeger_gesamt", 100, "GiB")
# Die beiden haben keine Zeile, in der steht, ob alles in Ordnung ist
OHNE_LAGE = ("armaturen", "aquarium")
ENTWARNUNG = (
    "Alles im normalen Bereich",
    "Keine Alarme",
    "Alle Linien verkehren planmäßig",
    "Alles ruhig im Serverschrank",
    "| OK |",
)


def entwarnt(text: str) -> list[str]:
    # casefold auf beiden Seiten, denn es macht aus „ß“ ein „ss“
    return [gut for gut in ENTWARNUNG if gut.casefold() in text.casefold()]


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        chromium = p.chromium.launch()
        yield chromium
        chromium.close()


@pytest.fixture
def seite(browser):
    """Eine leere Seite, in der das Board geladen ist."""
    kontext = browser.new_context(locale="de")

    def ausliefern(route) -> None:
        pfad = route.request.url.removeprefix(ADRESSE).partition("?")[0].lstrip("/")
        if not pfad:
            leer = '<!doctype html><html lang="de"><body></body></html>'
            route.fulfill(body=leer, content_type="text/html")
        elif (datei := WWW / pfad).is_file():
            art = mimetypes.guess_type(datei.name)[0] or "application/octet-stream"
            route.fulfill(body=datei.read_bytes(), content_type=art)
        else:
            route.fulfill(status=404)

    kontext.route("**/*", ausliefern)
    s = kontext.new_page()
    fehler: list[str] = []
    s.on("pageerror", lambda e: fehler.append(str(e)))
    s.goto(f"{ADRESSE}/")
    s.add_script_tag(path=NACHBAU)
    s.add_script_tag(url=f"{ADRESSE}/systempuls-board.js?v=test", type="module")
    s.wait_for_function("!!customElements.get('systempuls-seite')")
    yield s
    assert fehler == []
    kontext.close()


def zeige(
    seite, design, werte=WERTE, geraete=GERAETE, danach=None, versteckt=()
) -> list[str]:
    """Texte eines Designs, auf Wunsch nachdem sich die Zustände geändert haben.

    versteckt: Entitäten, die in Home Assistant ausgeblendet sind.
    """
    return seite.evaluate(
        """async ([design, geraete, werte, danach, versteckt]) => {
          const hass = nachbau(geraete, werte);
          for (const id of versteckt) hass.entities[id].hidden = true;
          const el = await baue(design, hass);
          if (danach) {
            el.hass = { ...hass, states: nachbau(geraete, danach).states };
            await setzen(el);
          }
          return texte(el);
        }""",
        [design, geraete, werte, danach, list(versteckt)],
    )


def meldungen(seite, werte=WERTE, geraete=GERAETE) -> list[list]:
    return seite.evaluate(
        """async ([geraete, werte]) => {
          const el = await baue("klar", nachbau(geraete, werte));
          return el._werte.meldungen.map((m) => [m.name, m.stufe]);
        }""",
        [geraete, werte],
    )


def lage(seite, werte) -> str:
    """Die Zeile unter dem Namen in Klar."""
    return zeige(seite, "klar", werte)[1]


@pytest.mark.parametrize(
    "art", ["netzwerk_empfangen_prozent", "netzwerk_senden_prozent"]
)
@pytest.mark.parametrize(
    ("prozent", "stufe"), [(79, 0), (80, 1), (94.99, 1), (95, 2), (99, 2)]
)
def test_netzwerk_nur_in_prozent(seite, art, prozent, stufe) -> None:
    """Ohne Mbit/s fehlte der Anschluss ganz und mit ihm die Warnung."""
    werte = statt("lan", (art, prozent, "%"))
    assert meldungen(seite, werte) == ([["eno1", stufe]] if stufe else [])
    assert "eno1" in zeige(seite, "klar", werte)


def test_netzwerk_eine_meldung_je_anschluss(seite) -> None:
    """Beide Richtungen voll: Genannt wird die vollere, und zwar einmal."""
    beide = [
        ("netzwerk_empfangen_prozent", 96, "%"),
        ("netzwerk_senden_prozent", 99, "%"),
    ]
    raten = [("netzwerk_empfangen", 960, "Mbit/s"), ("netzwerk_senden", 990, "Mbit/s")]
    for werte in (statt("lan", *beide), statt("lan", *raten, *beide)):
        assert meldungen(seite, werte) == [["eno1", 2]]
        assert lage(seite, werte) == "eno1 99,0 %"


def test_netzwerk_prozent_fehlt(seite) -> None:
    """Kabel gezogen: Linkgeschwindigkeit und Anteil gibt es dann nicht."""
    werte = statt("lan", ("netzwerk_empfangen_prozent", "unavailable", "%"))
    assert meldungen(seite, werte) == []
    assert lage(seite, werte) == "eno1: kein Signal"


@pytest.mark.parametrize("design", DESIGNS)
def test_netzwerk_prozent_in_jedem_design(seite, design) -> None:
    werte = statt("lan", ("netzwerk_empfangen_prozent", 99, "%"))
    text = " | ".join(zeige(seite, design, werte))
    if design == "armaturen":  # zeigt keine Zahl, dafür wird der Pfeil rot
        licht = """(farbe) => [...document.querySelector("systempuls-ansicht")
          .shadowRoot.querySelectorAll(".lampe[data-an]")]
          .map((l) => [l.textContent, l.style.getPropertyValue("--licht")])"""
        assert ["Empfangen", "#e2321c"] in seite.evaluate(licht)
        return
    assert "99,0" in text
    assert "eno1" in text.casefold()
    # Ein Anteil ist keine Rate und wird auch nicht mit einer zusammengezählt
    assert "990" not in text
    assert "99,0 Mbit/s" not in text
    if design == "aquarium":
        schild = """() => [...document.querySelector("systempuls-ansicht")
          .shadowRoot.querySelectorAll(".schild[data-stufe='2']")]
          .map((s) => s.textContent)"""
        assert seite.evaluate(schild) == ["Blasen links: Empfangen99,0 %eno1"]


def test_vital_nennt_beide_einheiten(seite) -> None:
    """Rate in der einen, Anteil in der anderen Richtung."""
    werte = statt(
        "lan",
        ("netzwerk_empfangen", 3.1, "Mbit/s"),
        ("netzwerk_senden_prozent", 96, "%"),
    )
    assert "3,1 ↓ Mbit/s 96,0 ↑ %" in " ".join(zeige(seite, "vital", werte))


@pytest.mark.parametrize(
    "angehakt", [(BELEGT, GESAMT), (FREI, GESAMT), (BELEGT, FREI), (BELEGT,), (FREI,)]
)
def test_platte_warnt_bei_jeder_auswahl(seite, angehakt) -> None:
    """83 von 100 GiB sind nicht 83 %, wenn das Dateisystem einen Teil zurückhält."""
    werte = statt("platte", *angehakt)
    assert meldungen(seite, werte) == [["/config", 1]]
    assert lage(seite, werte) == "/config 87,4 %"


@pytest.mark.parametrize("design", DESIGNS)
@pytest.mark.parametrize("angehakt", [(BELEGT, GESAMT), (FREI, GESAMT), (BELEGT,)])
def test_platte_ohne_anteil(seite, design, angehakt) -> None:
    """Kommt der Anteil nicht mit, wird er nicht geraten, und Entwarnung gibt es keine."""
    ohne = [a[:3] for a in angehakt]
    text = " | ".join(zeige(seite, design, statt("platte", *ohne)))
    assert not entwarnt(text)
    for geraten in ("83,0 %", "17,0 %", "88,0 %", "12,0 %"):
        assert geraten not in text
    assert "/config: – %" in text


def test_platte_belegt_und_frei(seite) -> None:
    """Beides zusammen reicht auch ohne Attribut."""
    ohne = [a[:3] for a in (BELEGT, GESAMT, FREI)]
    assert meldungen(seite, statt("platte", *ohne)) == [["/config", 1]]


def test_platte_mit_prozent(seite) -> None:
    anteil = ("datentraeger_belegt_prozent", 87.4, "%")
    werte = statt("platte", anteil, BELEGT[:3], GESAMT)
    assert meldungen(seite, werte) == [["/config", 1]]


def test_ram_rechnet_mit_gesamt(seite) -> None:
    """Dort hält niemand etwas zurück: belegt ist gesamt minus verfügbar."""
    belegt, frei = ("ram_belegt", 14, "GiB"), ("ram_verfuegbar", 2, "GiB")
    gesamt = ("ram_gesamt", 16, "GiB")
    for angehakt in ((belegt, gesamt), (frei, gesamt), (belegt, frei)):
        assert lage(seite, statt("ram", *angehakt)) == "RAM 87,5 %"
    allein = ("ram_verfuegbar", 0.5, "GiB", {"belegt_prozent": 96.9})
    assert meldungen(seite, statt("ram", allein)) == [["RAM", 2]]


# None: Home Assistant kennt die Entität noch gar nicht
@pytest.mark.parametrize("weg", ["unavailable", "unknown", None])
@pytest.mark.parametrize("prozent", ["belegt_prozent", "frei_prozent"])
@pytest.mark.parametrize("menge", [BELEGT, FREI])
def test_platte_prozentwert_fehlt(seite, menge, prozent, weg) -> None:
    """Angehakt, aber gerade ohne Messwert: Das Attribut kennt den Anteil trotzdem."""
    werte = statt("platte", menge, (f"datentraeger_{prozent}", weg, "%"))
    assert meldungen(seite, werte) == [["/config", 1]]
    assert lage(seite, werte) == "/config 87,4 %"


@pytest.mark.parametrize("prozent", ["belegt_prozent", "frei_prozent"])
def test_platte_prozentwert_fehlt_ohne_attribut(seite, prozent) -> None:
    """Auch dann wird nicht mit „gesamt“ gerechnet: 83 von 100 GiB sind nicht 83 %."""
    fehlt = (f"datentraeger_{prozent}", "unavailable", "%")
    for mengen in ((BELEGT, GESAMT), (FREI, GESAMT), (BELEGT,)):
        werte = statt("platte", *(m[:3] for m in mengen), fehlt)
        assert meldungen(seite, werte) == []
        assert lage(seite, werte) == "/config: – %"
    beide = statt("platte", BELEGT[:3], FREI[:3], fehlt)
    assert lage(seite, beide) == "/config 87,4 %"


def test_vorrang_beim_belegten_anteil(seite) -> None:
    """Ein Prozentwert, der misst, geht vor. Das Attribut könnte veraltet sein."""

    def angehakt(belegt, frei, *mengen) -> list:
        belegt = ("datentraeger_belegt_prozent", belegt, "%")
        frei = ("datentraeger_frei_prozent", frei, "%")
        return statt("platte", belegt, frei, *mengen)

    mengen = (BELEGT, FREI, GESAMT)
    assert lage(seite, angehakt(91, 10, *mengen)) == "/config 91,0 %"
    assert lage(seite, angehakt("unknown", 10, *mengen)) == "/config 90,0 %"
    assert lage(seite, angehakt("unknown", "unknown", *mengen)) == "/config 87,4 %"
    # Ohne Messwert zählt auch das Attribut nicht mehr
    alt = (*BELEGT[:1], "unknown", "GiB", {"belegt_prozent": 99})
    assert lage(seite, angehakt("unknown", "unknown", alt, FREI)) == "/config 87,4 %"
    weg = angehakt("unavailable", "unavailable", alt)
    assert meldungen(seite, weg) == []
    assert lage(seite, weg) == "/config: kein Signal"


@pytest.mark.parametrize("prozent", ["belegt_prozent", "frei_prozent"])
def test_null_prozent_ist_ein_messwert(seite, prozent) -> None:
    """Eine echte 0 ist etwas anderes als ein fehlender Wert."""
    fehlt = (f"datentraeger_{prozent}", "unavailable", "%")
    leer = ("datentraeger_belegt", 0, "GiB", {"belegt_prozent": 0})
    assert lage(seite, statt("platte", leer, fehlt)) == "Alles im normalen Bereich."
    assert "0,0 %" in zeige(seite, "klar", statt("platte", leer, fehlt))
    voll = ("datentraeger_frei", 0, "GiB", {"belegt_prozent": 100})
    assert lage(seite, statt("platte", voll, fehlt)) == "/config 100,0 %"
    nichts_frei = ("datentraeger_frei_prozent", 0, "%")
    assert lage(seite, statt("platte", BELEGT, nichts_frei)) == "/config 100,0 %"


@pytest.mark.parametrize("prozent", ["belegt_prozent", "verfuegbar_prozent"])
def test_ram_prozentwert_fehlt(seite, prozent) -> None:
    """Dort reicht zur Not auch „gesamt“."""
    fehlt, voll = (f"ram_{prozent}", "unavailable", "%"), {"belegt_prozent": 87.5}
    belegt, frei = ("ram_belegt", 14, "GiB"), ("ram_verfuegbar", 2, "GiB")
    gesamt = ("ram_gesamt", 16, "GiB")
    for mengen in (
        ((*belegt, voll),),
        ((*frei, voll),),
        (belegt, gesamt),
        (frei, gesamt),
        (belegt, frei),
    ):
        werte = statt("ram", *mengen, fehlt)
        assert meldungen(seite, werte) == [["RAM", 1]]
        assert lage(seite, werte) == "RAM 87,5 %"
    assert lage(seite, statt("ram", belegt, fehlt)) == "RAM: – %"


@pytest.mark.parametrize("design", DESIGNS)
@pytest.mark.parametrize(
    ("geraet", "menge", "prozent", "wert"),
    [
        ("platte", BELEGT, "datentraeger_belegt_prozent", 87.4),
        ("platte", BELEGT, "datentraeger_frei_prozent", 12.6),
        ("ram", ("ram_belegt", 14, "GiB", VOLL), "ram_belegt_prozent", 87.4),
        ("ram", ("ram_belegt", 14, "GiB", VOLL), "ram_verfuegbar_prozent", 12.6),
    ],
)
def test_prozentwert_faellt_aus_und_kommt_wieder(
    seite, design, geraet, menge, prozent, wert
) -> None:
    """Solange das Attribut da ist, ändert sich auf dem Board nichts, auch nicht am Gegenstück."""
    seite.clock.set_fixed_time("2026-01-10T12:00:00Z")
    da = statt(geraet, menge, (prozent, wert, "%"))
    weg = statt(geraet, menge, (prozent, "unavailable", "%"))
    erwartet = zeige(seite, design, da)
    assert not entwarnt(" | ".join(erwartet))
    assert zeige(seite, design, weg) == erwartet
    assert zeige(seite, design, da, danach=weg) == erwartet
    assert zeige(seite, design, weg, danach=da) == erwartet


@pytest.mark.parametrize("design", DESIGNS)
@pytest.mark.parametrize("unsauber", ["off", "unavailable"])
def test_laufzeit_antwortet_nicht(seite, design, unsauber) -> None:
    """„Unsauber beendet“ weiß Home Assistant auch dann noch, gemessen wird das nicht."""
    weg = [
        w if w[0] != "zeit" else (*w[:2], "unavailable", w[3])
        for w in mit("laufzeit_unsauber_beendet", unsauber, None)
    ]
    if unsauber == "off":
        weg[-1] = WERTE[-1]
    text = " | ".join(zeige(seite, design, weg))
    assert not entwarnt(text)
    assert "Laufzeit: kein Signal" in text


def test_laufzeit_kommt_wieder(seite) -> None:
    weg = mit("laufzeit_ha_start", "unavailable", None)
    assert lage(seite, weg) == "Alles im normalen Bereich."  # nur einer von zweien
    ganz_weg = [w if w[0] != "zeit" else (*w[:2], "unavailable", w[3]) for w in WERTE]
    assert lage(seite, ganz_weg) == "Laufzeit: kein Signal"
    wieder = zeige(seite, "klar", ganz_weg, danach=WERTE)
    assert wieder[1] == "Alles im normalen Bereich."
    ohne_modul = [w for w in WERTE if w[0] != "zeit"]
    assert lage(seite, ohne_modul) == "Alles im normalen Bereich."


@pytest.mark.parametrize("design", DESIGNS)
def test_ausfall_auch_ohne_platz_auf_dem_board(seite, design) -> None:
    """Nur der Durchsatz angehakt: Den zeigt das Board nicht, den Ausfall schon."""
    weg = statt("platte", ("datentraeger_lesen", "unavailable", "MiB/s"))
    da = statt("platte", ("datentraeger_lesen", 1, "MiB/s"))
    assert "/config: kein Signal" in " | ".join(zeige(seite, design, weg))
    assert "/config" not in " | ".join(zeige(seite, design, weg, danach=da))


def test_zeitung_nennt_auch_die_zweite_meldung(seite) -> None:
    """Die Schlagzeile hat Platz für eine. Eine volle CPU stand sonst nirgends."""
    werte = [w if w[1] != "cpu_auslastung" else (*w[:2], 85, "%") for w in WERTE]
    werte = [
        w if w[1] != "datentraeger_belegt_prozent" else (*w[:2], 96, "%") for w in werte
    ]
    werte += [("innen", "netzwerk_link", 1000, "Mbit/s")]
    text = zeige(seite, "zeitung", werte)
    assert "Kein Zimmer frei auf /config" in text
    assert "CPU-Last 85,0 %" in text
    # Schweigt nur die CPU, reicht die Schlagzeile
    text = zeige(seite, "zeitung", mit("cpu_auslastung", "unavailable", "%"))
    assert "Der Prozessor schweigt" in text and "CPU: kein Signal" not in text


@pytest.mark.parametrize("design", DESIGNS)
def test_jeder_wert_allein(seite, design) -> None:
    """Auch wenn von einem Modul nur ein Wert angehakt ist, führt ein Tippen dorthin."""
    ram, voll = {"belegt_prozent": 38}, {"belegt_prozent": 35}
    for geraet, *wert in (
        ("ram", "ram_belegt", 5.86, "GiB", ram),
        ("ram", "ram_belegt_prozent", 38, "%"),
        ("ram", "ram_verfuegbar", 9.55, "GiB", ram),
        ("ram", "ram_verfuegbar_prozent", 62, "%"),
        ("cpu", "cpu_auslastung", 13, "%"),
        ("warm", "temperatur_aktuell", 47, "°C"),
        ("platte", "datentraeger_belegt", 77, "GiB", voll),
        ("platte", "datentraeger_belegt_prozent", 35, "%"),
        ("platte", "datentraeger_frei", 143.3, "GiB", voll),
        ("platte", "datentraeger_frei_prozent", 65, "%"),
        ("lan", "netzwerk_empfangen", 3.1, "Mbit/s"),
        ("lan", "netzwerk_senden", 0.9, "Mbit/s"),
        ("lan", "netzwerk_empfangen_prozent", 0.3, "%"),
        ("lan", "netzwerk_senden_prozent", 0.1, "%"),
    ):
        zeige(seite, design, statt(geraet, wert))
        ziel = f"[data-id='sensor.{geraet}_{wert[0]}']"
        assert seite.locator(f"systempuls-ansicht {ziel}").count(), wert[0]


@pytest.mark.parametrize("design", ["klar", "tafel", "terminal"])
def test_nur_max_angehakt(seite, design) -> None:
    werte = statt("warm", ("temperatur_max_7_tage", 71, "°C"))
    assert "71,0" in " | ".join(zeige(seite, design, werte))


@pytest.mark.parametrize("design", ["vital", "tafel"])
def test_raten_hat_erst_der_dritte_anschluss(seite, design) -> None:
    """Die beiden ersten zählen nur zusammen, wie viel es war."""
    geraete = {**GERAETE, "vpn": {"model": "Netzwerk wg0", "hw_version": "wg0"}}
    werte = [w for w in WERTE if not w[1].startswith("netzwerk") or "gesamt" in w[1]]
    werte += [("vpn", "netzwerk_empfangen", 7.7, "Mbit/s")]
    text = " | ".join(zeige(seite, design, werte, geraete)).casefold()
    assert "7,7" in text and "wg0" in text


def test_aquarium_zaehlt_die_fische_nach(seite) -> None:
    """Beim Hochfahren ist die Zahl der Kerne noch nicht bekannt."""
    fische = """() => document.querySelector("systempuls-ansicht").shadowRoot
      .querySelectorAll(".becken [data-id$='cpu_auslastung']:not([hidden])").length"""
    werte = mit("cpu_kerne", 8, None)
    zeige(seite, "aquarium", alle("unavailable"), danach=werte)
    assert seite.evaluate(fische) == 8


def test_nur_kerne_angehakt(seite) -> None:
    ruhig = "Alles im normalen Bereich."
    assert lage(seite, kerne("unavailable")) == "CPU: kein Signal"
    assert lage(seite, kerne("unavailable", "unavailable")) == "CPU: kein Signal"
    # Einer von vieren fehlt: kein Ausfall, der Durchschnitt gilt für die anderen
    assert lage(seite, kerne(10, "unavailable", 20, 30)) == ruhig
    assert "20,0 %" in zeige(seite, "klar", kerne(10, "unavailable", 20, 30))
    # Ein voller Kern ist noch keine volle CPU
    assert lage(seite, kerne(100, 2, 3, 4)) == ruhig
    assert meldungen(seite, kerne(100, 60, 80, 81)) == [["CPU-Last", 1]]
    assert lage(seite, kerne(100, 98, 97, 95)) == "CPU-Last 97,5 %"
    # Die Auslastung selbst geht vor
    alles = [*kerne(100, 100), ("cpu", "cpu_auslastung", 13, "%")]
    assert lage(seite, alles) == ruhig


def test_ausgeblendete_kerne_zaehlen_mit(seite) -> None:
    """Gezeigt werden sie nicht, zur Last der CPU gehören sie trotzdem."""
    cpu = """async ([geraete, werte, versteckt]) => {
      const hass = nachbau(geraete, werte);
      for (const id of versteckt) hass.entities[`sensor.cpu_cpu_${id}`].hidden = true;
      const { cpu } = (await baue("klar", hass))._werte;
      return [cpu.auslastung?.text, cpu.kerne_einzeln?.length];
    }"""
    werte = kerne(10, 90, 95)
    versteckt = ["auslastung_kern-1", "auslastung_kern-2"]
    assert seite.evaluate(cpu, [GERAETE, werte, versteckt]) == ["65,0 %", 1]
    # Ist die Auslastung selbst ausgeblendet, soll sie auch nicht errechnet dastehen
    werte = [*werte, ("cpu", "cpu_auslastung", 65, "%")]
    assert seite.evaluate(cpu, [GERAETE, werte, ["auslastung"]]) == [None, 3]


KERN_1 = "sensor.cpu_cpu_auslastung_kern-1"


@pytest.mark.parametrize("design", DESIGNS)
@pytest.mark.parametrize("allein", [False, True])
def test_nur_noch_ein_ausgeblendeter_kern_misst(seite, design, allein) -> None:
    """Dort standen 42 % und „CPU: kein Signal“, ohne andere Module „HA-Server: kein Signal“."""

    def text(*last) -> str:
        werte = [w for w in kerne(*last) if w[0] == "cpu" or not allein]
        return " | ".join(zeige(seite, design, werte, versteckt=[KERN_1]))

    einer = text("unavailable", 42)
    assert "kein signal" not in einer.casefold()
    if design == "terminal":  # zeigt nur die Kerne selbst, und zwar die sichtbaren
        assert "CPU0" in einer and "CPU1" not in einer
    else:
        assert "42,0" in einer
    keiner = text("unavailable", "unavailable")
    assert "kein signal" in keiner.casefold()
    assert not entwarnt(keiner)


def test_ausgeblendeter_kern_bei_offenem_board(seite) -> None:
    """Auch seine Zustandswechsel kommen an, ohne die Seite neu zu laden."""
    ruhig, stumm = "Alles im normalen Bereich.", "CPU: kein Signal"
    schritte = [
        ("unavailable", 42, ruhig, "42,0 %"),
        ("unavailable", "unavailable", stumm, "–"),
        ("unknown", 99, "CPU-Last 99,0 %", "99,0 %"),
        (10, 30, ruhig, "20,0 %"),
        (10, "unavailable", ruhig, "10,0 %"),
        (None, None, stumm, "–"),
        ("unavailable", 42, ruhig, "42,0 %"),
    ]
    ergebnis = seite.evaluate(
        """async ([geraete, schritte, versteckt]) => {
          let el;
          const erg = [];
          for (const werte of schritte) {
            const hass = nachbau(geraete, werte);
            hass.entities[versteckt].hidden = true;
            if (el) el.hass = { ...el.hass, states: hass.states };
            else el = await baue("klar", hass);
            await setzen(el);
            const zeile = el.shadowRoot.querySelector("[data-w='cpu.auslastung']");
            const kerne = el.shadowRoot.querySelectorAll(".kerne i").length;
            erg.push([texte(el)[1], zeile.textContent, kerne]);
          }
          return erg;
        }""",
        [GERAETE, [kerne(*s[:2]) for s in schritte], KERN_1],
    )
    # Der ausgeblendete Kern bekommt dabei nie einen eigenen Balken
    assert ergebnis == [[*s[2:], 1] for s in schritte]


@pytest.mark.parametrize("design", DESIGNS)
def test_ausgeblendete_gesamtlast_bleibt_weg(seite, design) -> None:
    """Sie steht nirgends, weder selbst noch als Durchschnitt der Kerne."""
    werte = [*kerne("unavailable", 42), ("cpu", "cpu_auslastung", 43, "%")]
    versteckt = [KERN_1, "sensor.cpu_cpu_auslastung"]
    text = " | ".join(zeige(seite, design, werte, versteckt=versteckt))
    assert "42,0" not in text and "43,0" not in text
    assert "CPU: kein Signal" in text  # vom Sichtbaren misst nichts mehr


@pytest.mark.parametrize("design", DESIGNS)
def test_nur_kerne_in_jedem_design(seite, design) -> None:
    text = " | ".join(zeige(seite, design, kerne(100, 98, 97, 95)))
    assert "97,5" in text
    assert not entwarnt(text)


@pytest.mark.parametrize("design", DESIGNS)
@pytest.mark.parametrize(
    "werte",
    [
        statt("lan", ("netzwerk_senden_prozent", 99, "%")),
        statt("platte", BELEGT, GESAMT),
        statt("platte", FREI),
        kerne(40, 60),
    ],
    ids=["prozent", "belegt_und_gesamt", "frei", "kerne"],
)
def test_andere_auswahl_kommt_erst_spaeter(seite, design, werte) -> None:
    """Beim Hochfahren geöffnet, danach steht dasselbe da wie nach dem Neuladen."""
    seite.clock.set_fixed_time("2026-01-10T12:00:00Z")  # Uhrzeit und Laufzeiten
    noch_nichts = [(*w[:2], "unavailable", *w[3:]) for w in werte]
    spaeter = zeige(seite, design, noch_nichts, danach=werte)
    assert spaeter == zeige(seite, design, werte)


def test_grenzen_gelten_in_jeder_einheit(seite) -> None:
    """In den USA zeigt Home Assistant °F. 47 °C sind dort 116,6 und kein Alarm."""
    for grad, einheit in ((47, "°C"), (116.6, "°F"), (320.15, "K")):
        assert meldungen(seite, mit("temperatur_aktuell", grad, einheit)) == []
    heiss = mit("temperatur_aktuell", 199.4, "°F")  # 93 °C
    assert meldungen(seite, heiss) == [["Temperatur CPU", 2]]


@pytest.mark.parametrize("design", DESIGNS)
def test_entwarnung_nur_wenn_alles_stimmt(seite, design) -> None:
    """Gegenprobe: Ist alles in Ordnung, steht das auch da."""
    geraete = {**GERAETE, "haupt": {"name": "Kiste"}}
    text = " | ".join(zeige(seite, design, geraete=geraete))
    if design not in (*OHNE_LAGE, "zeitung"):  # dort hängt es vom Datum ab
        assert len(entwarnt(text)) == 1
    assert "kein signal" not in text.casefold()


@pytest.mark.parametrize("design", DESIGNS)
def test_ausfall_wird_nicht_beschoenigt(seite, design) -> None:
    text = " | ".join(zeige(seite, design, danach=alle("unavailable"))).casefold()
    for falsch in (
        "alles im normalen bereich",
        "keine alarme",
        "planmäßig",
        "keine vorkommnisse",
        "1970",
        "0:00",
        "0 | 0 | 0 | 0 | 0 | 0",  # Laufzeit auf dem Zählwerk
    ):
        assert falsch.casefold() not in text
    assert "kein signal" in text


def test_eine_platte_antwortet_nicht(seite) -> None:
    """Der Rest ist in Ordnung, trotzdem darf dort kein „alles gut“ stehen."""
    werte = [w if w[0] != "platte" else (*w[:2], "unavailable", w[3]) for w in WERTE]
    assert "/config: kein Signal" in zeige(seite, "klar", werte)
    assert meldungen(seite, werte) == []  # aber auch kein Alarm


@pytest.mark.parametrize("design", DESIGNS)
@pytest.mark.parametrize("vorher", ["unavailable", None])
def test_werte_kommen_erst_spaeter(seite, design, vorher) -> None:
    """Beim Hochfahren von Home Assistant geöffnet: Danach fehlt kein Abschnitt."""

    def kern(texte):
        return {re.sub(r"[\d.,:|·#_\s–]+", "", x) for x in texte}

    assert not any("Modul hinzu" in x for x in zeige(seite, design, alle(vorher)))
    spaeter = zeige(seite, design, alle(vorher), danach=WERTE)
    assert kern(spaeter) == kern(zeige(seite, design))


def test_schreibweise_kommt_spaeter(seite) -> None:
    """Auf langsamen Leitungen steht das Board, bevor Home Assistant Einheiten liefert."""
    vorher, nachher = seite.evaluate(
        """async ([geraete, werte]) => {
          const hass = nachbau(geraete, werte);
          const el = await baue("klar", { ...hass, formatEntityState: (s) => s.state });
          const vorher = texte(el);
          el.hass = hass;
          return [vorher, texte(el)];
        }""",
        [GERAETE, WERTE],
    )
    assert "143.3" in " ".join(vorher)
    assert "143,3 GiB" in " ".join(nachher)
    assert nachher == zeige(seite, "klar")


def test_listen_kommen_spaeter(seite) -> None:
    """Home Assistant kennt seine Entitäten und Geräte erst kurz nach dem Öffnen."""
    laedt, danach, leer = seite.evaluate(
        """async ([geraete, werte]) => {
          const hass = nachbau(geraete, werte);
          const el = document.createElement("systempuls-ansicht");
          document.body.append(el);
          const text = async (teil) => {
            el.hass = { ...hass, ...teil };
            await warte(150);
            return texte(el).join(" ");
          };
          return [
            await text({ entities: null, devices: null }),
            await text({}),
            await text({ entities: {} }),
          ];
        }""",
        [GERAETE, WERTE],
    )
    assert laedt == ""
    assert "eno1" in danach
    assert "Noch nichts zu zeigen" in leer


def test_klar_zahlen_in_der_richtigen_spalte(seite) -> None:
    """hassio hat hier kein „Empfangen“; der Rest darf nicht nachrutschen."""
    zeilen = seite.evaluate(
        """async ([geraete, werte]) => {
          const el = await baue("klar", nachbau(geraete, werte));
          const zellen = (zeile) => [...zeile.children].map((z) => z.textContent);
          return [...el.shadowRoot.querySelectorAll("tr")].map(zellen);
        }""",
        [GERAETE, WERTE],
    )
    kopf, lan, innen = zeilen
    assert kopf[1:] == ["Empfangen", "Senden", "Empfangen gesamt", "Gesendet gesamt"]
    assert lan == ["eno1", "3,1 Mbit/s", "0,9 Mbit/s", "19,0 GiB", "84,0 GiB"]
    assert innen == ["hassio", "", "0,5 Mbit/s", "44,0 GiB", "2,0 GiB"]


def test_nur_echte_anschluesse_zusammenzaehlen(seite) -> None:
    """Was über hassio oder ein VLAN läuft, steckt schon in eno1."""
    text = "".join(zeige(seite, "armaturen"))
    assert "Empfangen gesamt (GiB)000190" in text
    assert "Gesendet gesamt (GiB)000840" in text
    assert "0,90 Mbit/s" in zeige(seite, "aquarium")
    nur_innen = [w for w in WERTE if w[0] != "lan"]
    assert "0,50 Mbit/s" in zeige(seite, "aquarium", nur_innen)
    geraete = {
        **GERAETE,
        "gast": {"model": "Netzwerk eno1.20", "hw_version": "eno1.20"},
    }
    mit_vlan = [*WERTE, ("gast", "netzwerk_senden", 0.7, "Mbit/s")]
    assert "0,90 Mbit/s" in zeige(seite, "aquarium", mit_vlan, geraete)


@pytest.mark.parametrize(
    ("kennung", "titel", "name"),
    [
        ("nvme:Composite@nvme{}", "nvme · Composite (nvme{})", "NVMe nvme{}"),
        (
            "nvme:Composite@0000:0{}:00.0",
            "nvme · Composite (0{}:00.0)",
            "NVMe 0{}:00.0",
        ),
        # Vor 0.3.9 angedockt: Die Kennung ist umgezogen, der Titel ist noch der alte
        ("nvme:Composite@0000:0{}:00.0", "nvme · Composite (nvme{})", "NVMe nvme{}"),
        ("coretemp:Package id {}", "coretemp · Package id {}", "CPU {}"),
        # SATA: am selben Controller reicht die Nummer des Anschlusses
        (
            "drivetemp:temp1@0000:00:17.0-ata-{}",
            "drivetemp · temp1 (00:17.0-ata-{})",
            "SATA {}",
        ),
        (
            "drivetemp:temp1@0000:0{}:00.0-ata-1",
            "drivetemp · temp1 (0{}:00.0-ata-1)",
            "SATA 0{}:00.0-1",
        ),
        (
            "drivetemp:temp1@0000:00:17.0-ata-{}",
            "drivetemp · temp1 ({}:0:0:0)",
            "SATA {}:0:0:0",
        ),
        # Zwei Fühler derselben NVMe, während es noch eine zweite davon gibt
        (
            "nvme:Sensor {}@0000:01:00.0",
            "nvme · Sensor {} (01:00.0)",
            "NVMe 01:00.0 Sensor {}",
        ),
    ],
)
def test_gleiche_fuehler_unterscheidbar(seite, kennung, titel, name) -> None:
    """Zwei NVMe oder zwei Prozessoren. Allein bleibt der Name kurz, siehe unten."""
    geraete = {k: g for k, g in GERAETE.items() if k != "warm"}
    werte = [w for w in WERTE if w[0] != "warm"]
    for nr in (0, 1):
        geraete[f"t{nr}"] = {
            "model": f"Temperatur {titel.format(nr)}",
            "hw_version": f"hwmon:{kennung.format(nr)}",
        }
        werte.append((f"t{nr}", "temperatur_aktuell", 40 + 40 * nr, "°C"))
    beide = [f"Temperatur {name.format(nr)}" for nr in (0, 1)]
    assert meldungen(seite, werte, geraete) == [[beide[1], 1]]
    assert set(beide) <= set(zeige(seite, "klar", werte, geraete))


@pytest.mark.parametrize("breite", [360, 1100])
@pytest.mark.parametrize("design", DESIGNS)
def test_gleiche_platten_in_jedem_design(seite, design, breite) -> None:
    """Wo wenig Platz ist, darf nicht gerade das wegfallen, was sie unterscheidet."""
    fuehler = [f"drivetemp:temp1@0000:00:17.0-ata-{nr}" for nr in (1, 2, 3, 4)]
    fuehler += [f"drivetemp:temp1@0000:05:00.0-ata-{nr}" for nr in (1, 2)]
    fuehler += [f"nvme:Composite@0000:0{nr}:00.0" for nr in (1, 4)]
    fuehler += [f"spd5118:temp1@0-005{nr}" for nr in (0, 1)]
    for auswahl in (
        fuehler,
        [*fuehler[:4], *fuehler[6:]],
    ):  # zwei Controller oder einer
        geraete, werte = {"haupt": {"name": "NAS"}}, []
        for nr, kennung in enumerate(auswahl):
            name, _, geraet = kennung.replace(":", " · ", 1).partition("@")
            titel = f"Temperatur {name} ({geraet.removeprefix('0000:')})"
            geraete[f"t{nr}"] = {"model": titel, "hw_version": f"hwmon:{kennung}"}
            # Alle gleich warm, dann unterscheidet sich eine Zeile nur im Namen
            for art in ("aktuell", "min_7_tage", "max_7_tage"):
                werte.append((f"t{nr}", f"temperatur_{art}", 40, "°C"))
        zeilen = seite.evaluate(
            """async ([design, geraete, werte, breite]) => {
              const el = await baue(design, nachbau(geraete, werte));
              el.style.width = `${breite}px`;
              await document.fonts.ready;
              await warte(150);
              const terminal = el.shadowRoot.querySelector("pre:not(.messen)");
              return terminal ? terminal.textContent.split("\\n") : texte(el);
            }""",
            [design, geraete, werte, breite],
        )
        namen = [re.sub(r"^\w: ", "", z).upper() for z in zeilen]  # Blaupause: „A: “
        namen = [n for n in namen if re.search("SATA|NVME|SPD5", n)]
        if design == "tafel":
            namen = [n for n in namen if "MAX" not in n]
        assert len(namen) == len(auswahl)
        assert len(set(namen)) == len(auswahl), namen


@pytest.mark.parametrize(
    ("geraet", "neu", "erwartet"),
    [
        ("lan", {}, "eno1"),
        ("lan", {"name_by_user": "Glasfaser"}, "Glasfaser"),
        ("lan", {"name_by_user": "Internet (eno1)"}, "Internet (eno1)"),
        ("lan", {"name_by_user": "Server Netzwerk eno1"}, "eno1"),
        ("lan", {"model": "Der eno1 im Keller"}, "Der eno1 im Keller"),
        ("platte", {"hw_version": "/", "model": "Datenträger /"}, "/"),
        ("platte", {"hw_version": "/", "model": "Daten/System"}, "Daten/System"),
        ("warm", {}, "CPU"),
        ("warm", {"model": "Prozessor"}, "Prozessor"),
        (
            "warm",
            {"model": "Temperatur k10temp · Tdie", "hw_version": "hwmon:k10temp:Tdie"},
            "CPU",
        ),
        (
            "warm",
            {
                "model": "Temperatur nct6775 · SYSTIN (platform)",
                "hw_version": "hwmon:nct6775:SYSTIN@platform",
            },
            "nct6775 · SYSTIN (platform)",
        ),
        (  # „soc“ steht hier nur für das Gerät dahinter
            "warm",
            {
                "model": "Temperatur gpu_thermal · temp1 (soc)",
                "hw_version": "hwmon:gpu_thermal:temp1@soc",
            },
            "gpu_thermal · temp1 (soc)",
        ),
    ],
)
def test_kurze_namen(seite, geraet, neu, erwartet) -> None:
    """Automatische Titel werden gekürzt, eigene Namen nicht."""
    geraete = {**GERAETE, geraet: {**GERAETE[geraet], **neu}}
    namen = seite.evaluate(
        """async ([geraete, werte]) => {
          const d = (await baue("klar", nachbau(geraete, werte)))._werte;
          return [...d.temperatur, ...d.datentraeger, ...d.netzwerk].map((x) => x.name);
        }""",
        [geraete, WERTE],
    )
    assert erwartet in namen


def cpu_fuehler() -> list[tuple[str, str]]:
    """Zu jedem CPU-Fühler im Modul temperatur eine echte Kennung und ihr Name."""
    # Solange dort noch keine Liste steht, gilt die aus quelle.py
    dateien = [*(INTEGRATION / "module/temperatur").glob("*.py")]
    dateien += INTEGRATION.glob("quelle.py")
    text = "\n".join(datei.read_text("utf-8") for datei in dateien)
    muster = r"^CPU_FUEHLER\b[^=]*= \((.*?)^\)"
    liste = re.search(muster, text, re.DOTALL | re.MULTILINE)[1]
    weiter = {
        "hwmon:coretemp:Package": [" id 0"],
        "hwmon:k10temp:": ["temp1"],
        "hwmon:zenpower:": ["Tdie", "temp1"],
        "thermal:cpu": ["-thermal", "0-thermal", "-0-0-thermal", "ss-0-thermal"],
        "thermal:package": ["-thermal"],
        "hwmon:cpu_thermal": [":temp1"],
        "thermal:soc": ["-thermal"],
        "hwmon:coretemp:": ["Core 3"],
    }
    anfaenge = re.findall(r'^    "([^"]+)"', liste, re.MULTILINE)
    assert set(weiter) < set(anfaenge)
    return [
        (anfang + ende, "Core 3" if ende == "Core 3" else "CPU")
        for anfang in anfaenge
        for ende in weiter.get(anfang, [""])
    ]


@pytest.mark.parametrize(("kennung", "name"), cpu_fuehler())
def test_jede_cpu_heisst_auch_so(seite, kennung, name) -> None:
    """Ältere AMD und manche ARM hießen anders und standen hinter der NVMe."""
    titel = kennung.partition(":")[2].replace(":", " · ")
    geraete = {
        **{k: g for k, g in GERAETE.items() if k != "warm"},
        "a": {"model": "Temperatur acpitz", "hw_version": "thermal:acpitz"},
        "nvme": {
            "model": "Temperatur nvme · Composite",
            "hw_version": "hwmon:nvme:Composite",
        },
        "warm": {"model": f"Temperatur {titel}", "hw_version": kennung},
    }
    werte = [*WERTE, ("a", "temperatur_aktuell", 28, "°C")]
    werte += [("nvme", "temperatur_aktuell", 66, "°C")]
    namen = """async ([geraete, werte]) =>
      (await baue("klar", nachbau(geraete, werte)))._werte.temperatur.map((f) => f.name)"""
    erwartet = [name, "Mainboard", "NVMe"]
    assert seite.evaluate(namen, [geraete, werte]) == erwartet
    # Das Thermometer im Aquarium zeigt den ersten
    zeige(seite, "aquarium", werte, geraete)
    ziel = "systempuls-ansicht .becken [data-id='sensor.{}_temperatur_aktuell']"
    assert seite.locator(ziel.format("warm")).count() == 1
    assert seite.locator(ziel.format("nvme")).count() == 0


def test_umbenennen_aendert_die_reihenfolge_nicht(seite) -> None:
    geraete = {**GERAETE, "lan": {**GERAETE["lan"], "name_by_user": "Zuhause"}}
    text = zeige(seite, "klar", geraete=geraete)
    assert text.index("Zuhause") < text.index("hassio")


def test_neuaufbau_nur_wenn_noetig(seite) -> None:
    """Eine Änderung irgendwo in Home Assistant setzt das Board nicht zurück."""
    aufbauten = seite.evaluate(
        """async ([geraete, werte]) => {
          let hass = nachbau(geraete, werte);
          const el = await baue("klar", hass);
          const board = () => el.shadowRoot.querySelector(".board");
          const neu = async (teil) => {
            const alt = board();
            el.hass = hass = { ...hass, ...teil };
            await warte(60);
            return board() !== alt;
          };
          const { entities, devices } = hass;
          const lampe = { entity_id: "light.x", platform: "hue", device_id: "x" };
          const lan = { ...devices.lan, name_by_user: "LAN" };
          const id = Object.keys(entities)[0];
          const weg = { ...entities[id], hidden: true };
          return {
            fremdeEntitaet: await neu({ entities: { ...entities, "light.x": lampe } }),
            fremdesGeraet: await neu({ devices: { ...devices, x: { name: "Lampe" } } }),
            eigenesGeraet: await neu({ devices: { ...devices, lan } }),
            versteckt: await neu({ entities: { ...entities, [id]: weg } }),
            getrennt: await neu({ connected: false }),
            verbunden: await neu({ connected: true }),
          };
        }""",
        [GERAETE, WERTE],
    )
    assert [name for name, neu in aufbauten.items() if neu] == [
        "eigenesGeraet",
        "versteckt",
        "verbunden",
    ]


def test_ausfall_bleibt_in_der_kurve_sichtbar(seite) -> None:
    aufruf = "([geraete, werte]) => ausfallInDerKurve(geraete, werte)"
    kurve = seite.evaluate(aufruf, [GERAETE, WERTE])
    assert " " not in kurve["vorher"].strip()
    assert kurve["abfragen"] == 2  # nach der Unterbrechung neu geholt
    (loch,) = re.findall(r"(?<=#) +(?=#)", kurve["nachher"])
    # 10 Minuten Ausfall, der letzte Wert davor gilt noch eine Minute
    assert 7.5 / 60 < len(loch) / len(kurve["nachher"]) < 10 / 60


@pytest.mark.parametrize("design", ["terminal", "zeitung"])
def test_zwei_ausfaelle_in_einer_stunde(seite, design) -> None:
    """Über dem ersten lag eine gerade Linie, als hätte es dort Messwerte gegeben."""
    kurve = seite.evaluate(
        """async ([design, geraete, werte]) => {
          const jetzt = Date.now();
          const vor = (min) => jetzt - min * 6e4;
          const iso = (min) => new Date(vor(min)).toISOString();
          // Minuten vor jetzt. Der letzte ist nur ein schneller Neustart
          const aus = [[50, 40], [25, 15], [6, 5]];
          const callWS = async ({ entity_ids: [last, start] }) => {
            const punkte = [];
            for (let min = 60; min > 0; min -= 0.5) {
              if (aus.some(([von, bis]) => min < von && min > bis)) continue;
              punkte.push({ lu: vor(min) / 1000, s: String(50 + (min % 2)) });
            }
            // Zuerst der Stand zu Beginn der Stunde, dann jede Änderung
            const starts = [300, ...aus.map(([, bis]) => bis + 0.2)];
            const laeufe = starts.map((min) => ({ lu: vor(Math.min(60, min)) / 1000, s: iso(min) }));
            return { [last]: punkte, ...(start && { [start]: laeufe }) };
          };
          const jetziger = werte.map((w) => (w[1] === "laufzeit_ha_start" ? [w[0], w[1], iso(5.2)] : w));
          const el = await baue(design, nachbau(geraete, jetziger, { callWS }));
          await warte(150);
          if (design === "zeitung") return el.shadowRoot.querySelector(".kurve path:last-child").getAttribute("d");
          const zeilen = el.shadowRoot.querySelector("pre:not(.messen)").textContent.split("\\n");
          return zeilen[zeilen.findIndex((z) => z.includes("CPU-LAST")) + 5].slice(6);
        }""",
        [design, GERAETE, WERTE],
    )
    if design == "zeitung":
        # Jedes „M“ beginnt nach einer Lücke neu, die Punkte stehen je Minute 5 auseinander
        teile = [re.findall(r"([\d.]+) [\d.]+", teil) for teil in kurve.split("M")[1:]]
        raender = [(float(teil[0]), float(teil[-1])) for teil in teile]
        luecken = [b[0] - a[1] for a, b in itertools.pairwise(raender)]
        assert luecken == pytest.approx([50, 50], abs=6)
    else:
        luecken = re.findall(r"(?<=#) +(?=#)", kurve)
        # Zehn Minuten, der letzte Wert davor gilt noch eine Minute
        assert [len(x) / len(kurve) for x in luecken] == pytest.approx(
            [9 / 60, 9 / 60], abs=0.02
        )


@pytest.mark.parametrize("neu_verbunden", [True, False])
def test_schrift_kommt_nach(seite, neu_verbunden) -> None:
    """Brach beim Öffnen das Netz weg, blieb die Ersatzschrift bis zum Neuladen."""
    netz, gefragt = [False], []

    def ausliefern(route) -> None:
        gefragt.append(route.request.url.rpartition("/")[2].partition("?")[0])
        if netz[0]:
            route.fallback()
        else:
            route.abort()

    seite.context.route("**/schriften/*", ausliefern)
    geraete = {
        **GERAETE,
        "haupt": {"name": "Mały serwer"},
    }  # „ł“ steht in der zweiten Datei
    mit_uhr(seite, "terminal", geraete=geraete)
    stand = """() => Object.fromEntries([...document.fonts].filter((f) => f.family.includes("VT323"))
      .map((f) => [f.unicodeRange === "U+0-10FFFF" ? "" : "ext", f.status]))"""
    beide = {"vt323.woff2", "vt323-ext.woff2"}
    assert seite.evaluate(stand) == {"": "error", "ext": "error"}
    assert set(gefragt) == beide
    netz[0] = True
    gefragt.clear()
    if neu_verbunden:
        verbunden(seite, False)
        verbunden(seite, True)
    else:  # nur die Schrift war nicht zu haben
        seite.clock.run_for(30_000)
    seite.wait_for_function(f"Object.values(({stand})()).every((x) => x === 'loaded')")
    assert sorted(gefragt) == sorted(beide)
    seite.clock.run_for(60_000)
    assert len(gefragt) == 2  # was da ist, wird nicht noch einmal geholt


def mit_uhr(seite, design, werte=WERTE, geraete=GERAETE, **mehr) -> None:
    """Board als „probe“ auf der Seite. Die Uhr läuft nur, wenn der Test sie weiterstellt."""
    seite.clock.install(time="2026-01-10T12:00:00Z")
    seite.evaluate(
        """([design, geraete, werte, mehr]) => {
          window.probe = document.createElement("systempuls-ansicht");
          probe.style.cssText = "display:block;width:1100px";
          document.body.append(probe);
          probe.design = design;
          probe.hass = nachbau(geraete, werte, mehr);
        }""",
        [design, geraete, werte, mehr],
    )
    ende = time.time() + 10
    while time.time() < ende and not seite.evaluate("!!probe._gebaut"):
        seite.clock.run_for(20)
    seite.evaluate("document.fonts.ready.then(() => true)")
    seite.wait_for_timeout(150)  # das Terminal misst seine Spalten mit der Schrift


def verbunden(seite, ja: bool) -> None:
    seite.evaluate("(ja) => { probe.hass = { ...probe.hass, connected: ja }; }", ja)
    seite.clock.run_for(100)
    seite.wait_for_timeout(50)


@pytest.mark.parametrize("design", DESIGNS)
def test_home_assistant_ist_abgestuerzt(seite, design) -> None:
    """Dort stand weiter „Keine Alarme“, und der Puls schlug mit der letzten Last."""

    def text() -> str:
        # Ohne die Kurve der letzten Stunde, die wächst auch so weiter
        teile = seite.evaluate("texte(probe)")
        kurve = re.compile(r"[_# ]+|Max: .*|\d+ %")
        return " | ".join(x for x in teile if not kurve.fullmatch(x))

    mit_uhr(seite, design)
    seite.clock.run_for(1000)
    vorher = text()
    assert "47" in vorher and "kein signal" not in vorher.casefold()
    for _ in range(3):  # kurze Aussetzer zählen nicht zusammen
        verbunden(seite, False)
        seite.clock.run_for(3000)
        assert text() == vorher
        verbunden(seite, True)
    verbunden(seite, False)
    seite.clock.run_for(5000)
    danach = text()
    assert "HA-Server: kein Signal" in danach
    assert not entwarnt(danach)
    assert "47" not in danach
    if design == "vital":
        assert "kein Signal" in seite.evaluate("texte(probe)")  # statt des Pulses
    verbunden(seite, True)
    seite.clock.run_for(1000)
    assert text() == vorher


def test_ohne_verbindung_laeuft_die_uhr_weiter(seite) -> None:
    """Am Tablet an der Wand ging sie so lange nach, wie Home Assistant weg war."""
    mit_uhr(seite, "vital")
    uhr = "() => probe.shadowRoot.querySelector('time').textContent"
    vorher = seite.evaluate(uhr)
    verbunden(seite, False)
    seite.clock.run_for(5000)
    seite.clock.fast_forward(20 * 60_000)
    minuten = [int(x[-2:]) for x in (vorher, seite.evaluate(uhr))]
    assert minuten == [0, 20]


def test_verstecktes_board_wird_nicht_geleert(seite) -> None:
    """Im Hintergrund trennt Home Assistant selbst. Beim Zurückkommen soll nichts flackern."""
    mit_uhr(seite, "klar")
    seite.evaluate(
        """() => {
          window.versteckt = (ja) => {
            Object.defineProperty(document, "hidden", { value: ja, configurable: true });
            document.dispatchEvent(new Event("visibilitychange"));
          };
          versteckt(true);
        }"""
    )
    verbunden(seite, False)
    seite.clock.run_for(600_000)
    seite.evaluate("versteckt(false)")
    seite.clock.run_for(4000)
    ruhig = "Alles im normalen Bereich."
    assert seite.evaluate("texte(probe)[1]") == ruhig
    seite.clock.run_for(2000)
    assert seite.evaluate("texte(probe)[1]") == "HA-Server: kein Signal"
    verbunden(seite, True)
    assert seite.evaluate("texte(probe)[1]") == ruhig


KURVE = """() => {
  const zeilen = probe.shadowRoot.querySelector("pre:not(.messen)").textContent.split("\\n");
  return zeilen[zeilen.findIndex((z) => z.includes("CPU-LAST")) + 5].slice(6);
}"""


def test_ohne_verbindung_steht_die_kurve(seite) -> None:
    """Sonst liefe sie mit dem letzten Wert weiter, als wäre gemessen worden."""
    mit_uhr(seite, "terminal", mit("cpu_auslastung", 90, "%"))
    seite.clock.run_for(30 * 60_000)
    halb = seite.evaluate(KURVE)
    verbunden(seite, False)
    seite.clock.run_for(10 * 60_000)
    kurve = seite.evaluate(KURVE)
    assert len(halb.strip()) == pytest.approx(len(halb) / 2, abs=2)
    leer = len(kurve) - len(kurve.rstrip())
    assert leer == pytest.approx(len(kurve) / 6, abs=2)  # 10 von 60 Minuten
    assert len(kurve.strip()) == pytest.approx(len(halb.strip()), abs=2)


@pytest.mark.parametrize("design", ["terminal", "zeitung"])
@pytest.mark.parametrize(("weg", "abfragen"), [(60, 2), (0.5, 1)])
def test_kurve_nach_einem_ansichtswechsel(seite, design, weg, abfragen) -> None:
    """Dasselbe Element kommt wieder. Dazwischen hat es keinen Messwert bekommen."""
    mit_uhr(seite, design)
    seite.evaluate(
        """() => {
          window.gefragt = 0;
          probe.hass = { ...probe.hass, callWS: async () => { gefragt++; return {}; } };
          probe._bauen();
        }"""
    )
    seite.clock.run_for(100)
    seite.evaluate("probe.remove()")
    seite.clock.run_for(int(weg * 1000))
    seite.evaluate("document.body.append(probe)")
    seite.clock.run_for(100)
    assert seite.evaluate("gefragt") == abfragen


def aufhalten(seite, datei: str) -> list:
    """Diese Datei lädt so lange, bis der Test sie beantwortet."""
    wartet: list = []
    seite.context.route(f"**/{datei}*", lambda route: wartet.append(route))
    return wartet


ZU_SEHEN = """() => {
  const board = probe.shadowRoot.querySelector(".board");
  return board ? board.className : texte(probe).join(" ").slice(0, 35);
}"""


@pytest.mark.parametrize(
    ("gewaehlt", "zu_sehen"),
    [
        (["vital", "klar"], "board klar"),
        (["klar", "vital", "tafel"], "board tafel"),
        (["vital", "klar", "vital"], "Design konnte nicht geladen werden."),
        (["vital"], "Design konnte nicht geladen werden."),
    ],
    ids=["vorbei", "zwischendurch", "doch wieder", "gewollt"],
)
def test_design_scheitert_verspaetet(seite, gewaehlt, zu_sehen) -> None:
    """Der Fehler eines Designs, das keiner mehr will, räumte das richtige vom Board."""
    wartet = aufhalten(seite, "designs/vital.js")
    seite.evaluate(
        """async ([geraete, werte, gewaehlt]) => {
          window.probe = document.createElement("systempuls-ansicht");
          document.body.append(probe);
          probe.hass = nachbau(geraete, werte);
          for (const design of gewaehlt) {
            probe.design = design;
            await warte(100);
          }
        }""",
        [GERAETE, WERTE, gewaehlt],
    )
    assert len(wartet) == 1
    wartet[0].abort()
    seite.wait_for_timeout(150)
    assert seite.evaluate(ZU_SEHEN) == zu_sehen
    if not zu_sehen.startswith("board"):
        return
    # Und es lebt: Neue Werte kommen an
    neu = mit("cpu_auslastung", 99, "%")
    text = seite.evaluate(
        """async ([geraete, werte]) => {
          probe.hass = { ...probe.hass, states: nachbau(geraete, werte).states };
          await setzen(probe);
          return texte(probe).join(" | ");
        }""",
        [GERAETE, neu],
    )
    assert "99,0" in text


def test_sprache_schnell_zweimal_umgestellt(seite) -> None:
    """Das Wörterbuch der ersten kommt zuletzt: Die Auswahl bleibt bei der zweiten."""
    wartet = aufhalten(seite, "sprachen/fr.json")
    seite.evaluate(
        """async ([geraete, werte]) => {
          window.probe = document.createElement("systempuls-seite");
          document.body.append(probe);
          for (const language of ["fr", "es"]) {
            probe.hass = nachbau(geraete, werte, { language, locale: { language } });
            await warte(100);
          }
        }""",
        [GERAETE, WERTE],
    )
    namen = (
        """() => [...probe.shadowRoot.querySelectorAll("option")].map((o) => o.text)"""
    )
    vorher = seite.evaluate(namen)
    assert "Acuario" in vorher
    franzoesisch = (WWW / "sprachen/fr.json").read_bytes()
    wartet[0].fulfill(body=franzoesisch, content_type="application/json")
    seite.wait_for_timeout(150)
    assert seite.evaluate(namen) == vorher


def test_gewaehltes_design_bleibt_ohne_speicher(seite) -> None:
    """Privates Fenster: Home Assistant setzt die Seite nach einem Neustart erneut."""
    ergebnis = seite.evaluate(
        """async ([geraete, werte]) => {
          const gesperrt = () => { throw new Error("gesperrt"); };
          Storage.prototype.getItem = Storage.prototype.setItem = gesperrt;
          const s = document.createElement("systempuls-seite");
          document.body.append(s);
          s.panel = { config: { design: "klar" } };
          s.hass = nachbau(geraete, werte);
          await warte(200);
          const wahl = s.shadowRoot.querySelector("select");
          wahl.value = "plan";
          wahl.dispatchEvent(new Event("change"));
          s.panel = { config: { design: "klar" } };
          const danach = s._ansicht.design;
          s.panel = { config: { design: "vital" } }; // in den Optionen geändert
          return [danach, wahl.value, s._ansicht.design];
        }""",
        [GERAETE, WERTE],
    )
    assert ergebnis == ["plan", "vital", "vital"]


def test_vorlesehilfen_nennen_den_wert(seite) -> None:
    namen = seite.evaluate(
        """async ([geraete, werte]) => {
          const el = await baue("armaturen", nachbau(geraete, werte));
          const felder = [...el.shadowRoot.querySelectorAll("[data-id]")];
          return felder.map((x) => x.getAttribute("aria-label"));
        }""",
        [GERAETE, WERTE],
    )
    assert "cpu_auslastung: 13,0 %" in namen


def test_einheit_wird_bei_offenem_board_umgestellt(seite) -> None:
    """Wer in Home Assistant die Einheit ändert, darf nicht die alte neben der neuen Zahl sehen."""
    seite.clock.set_fixed_time("2026-01-10T12:00:00Z")  # sonst springt die Minute
    danach = [
        (g, a, 0.6, "MB/s")
        if a in ("netzwerk_empfangen", "netzwerk_senden")
        else (g, a, v, e)
        for g, a, v, e in WERTE
    ]
    danach = [w if w[1] != "ram_belegt" else (*w[:2], 1900, "MiB") for w in danach]
    for design in DESIGNS:
        if design in ("terminal", "zeitung"):
            continue  # deren Kurve enthält auch die Werte von vorher
        assert zeige(seite, design, danach=danach) == zeige(seite, design, danach), (
            design
        )


def test_verschiedene_einheiten_stehen_dabei(seite) -> None:
    werte = [
        ("lan", "netzwerk_empfangen", 5, "MB/s"),
        ("lan", "netzwerk_senden", 40, "Mbit/s"),
        ("ram", "ram_belegt", 800, "MiB"),
        ("ram", "ram_gesamt", 8, "GiB"),
    ]
    vital = " ".join(zeige(seite, "vital", werte))
    assert "5,0 ↓ MB/s 40,0 ↑ Mbit/s" in vital
    assert "800,0 MiB/8,0 GiB" in zeige(seite, "terminal", werte)


def test_kerne_tragen_ihre_eigene_nummer(seite) -> None:
    """Auch wenn Kern 0 ausgeblendet ist und jemand Entitäts-IDs umbenannt hat."""
    zeilen = seite.evaluate(
        """async (geraete) => {
          const hass = nachbau(geraete, []);
          for (const [id, kern] of [["sensor.a", 3], ["sensor.b", 1]]) {
            hass.entities[id] = { entity_id: id, platform: "systempuls", translation_key: "cpu_auslastung_kern",
              device_id: "cpu", name: `Auslastung Kern ${kern}` };
            const attributes = { unit_of_measurement: "%", friendly_name: `HA CPU Auslastung Kern ${kern}` };
            hass.states[id] = { entity_id: id, state: String(kern * 10), attributes };
          }
          const el = await baue("terminal", hass);
          return el.shadowRoot.querySelector("pre:not(.messen)").textContent.split("\\n");
        }""",
        GERAETE,
    )
    kerne = [
        (z.split("[")[0].strip(), z[-7:]) for z in zeilen if "CPU" in z and "[" in z
    ]
    assert kerne == [("CPU1", "10,0 %]"), ("CPU3", "30,0 %]")]


@pytest.mark.parametrize("design", DESIGNS)
def test_uhr_des_tablets_geht_nach(seite, design) -> None:
    gleich = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + 90))
    werte = [
        ("zeit", "laufzeit_ha_start", gleich, None),
        ("zeit", "laufzeit_rechner_start", gleich, None),
    ]
    assert not [x for x in zeige(seite, design, werte) if re.search(r"-\d", x)]


def test_terminal_auf_dem_handy_zeigt_ganze_namen(seite) -> None:
    zeilen = seite.evaluate(
        """async (geraete) => {
          const werte = [["a", "netzwerk_empfangen", 40.18, "Mbit/s"], ["a", "netzwerk_senden", 8.04, "Mbit/s"]];
          const el = await baue("terminal", nachbau(geraete, werte));
          el.style.width = "360px";
          await warte(200);
          return el.shadowRoot.querySelector("pre:not(.messen)").textContent.split("\\n");
        }""",
        {
            "haupt": {"name": "HA"},
            "a": {"model": "Netzwerk enp0s20f0u1", "hw_version": "enp0s20f0u1"},
        },
    )
    assert any(z.startswith("enp0s20f0u1 ") and "Mbit/s" in z for z in zeilen), zeilen


def test_gemischte_temperatureinheiten(seite) -> None:
    """Nur „Aktuell“ auf °F gestellt: Min und Max dürfen nicht ohne Einheit daneben stehen."""
    werte = [
        ("cpu", "temperatur_aktuell", 113, "°F"),
        ("cpu", "temperatur_min_7_tage", 40, "°C"),
        ("cpu", "temperatur_max_7_tage", 60, "°C"),
    ]
    geraete = {
        "haupt": {"name": "HA"},
        "cpu": {
            "model": "Temperatur coretemp · Package id 0",
            "hw_version": "hwmon:coretemp:Package id 0",
        },
    }
    for design in ("vital", "terminal", "plan", "klar", "aquarium"):
        text = " ".join(zeige(seite, design, werte, geraete))
        assert "40,0 °C" in text and "60,0 °C" in text and "113,0 °F" in text, (
            design,
            text,
        )


@pytest.mark.parametrize(
    ("einheit", "skala"),
    [
        ("°C", [0, 25, 50, 75, 100]),
        ("°F", [32, 77, 122, 167, 212]),
        ("K", [273, 298, 323, 348, 373]),
    ],
)
def test_skala_in_der_einheit_des_werts(seite, einheit, skala) -> None:
    """In der Blaupause stand „max 159,8“ neben einer Skala, die bei 100 °C aufhört."""
    texte = [str(x) for x in skala]
    warm = [
        ("temperatur_aktuell", 104, einheit),
        ("temperatur_max_7_tage", 159.8, einheit),
    ]
    warm += [("temperatur_min_7_tage", 86, einheit)]
    nur_warm = [("warm", *w) for w in warm]
    plan = zeige(seite, "plan", nur_warm)
    ab = plan.index(texte[0])
    assert plan[ab : ab + 6] == [*texte, einheit]
    assert {"max 159,8", "min 86,0"} <= set(plan)
    for angehakt in (nur_warm, nur_warm[1:2]):  # auch wenn „Aktuell“ nicht angehakt ist
        rund = zeige(seite, "armaturen", angehakt)
        assert rund[:3] == texte[::2]


def pfade(*namen) -> tuple[list, dict]:
    """Je Pfad ein Laufwerk. Ein eigener Titel steht hinter dem „=“."""
    werte, geraete = [], {"haupt": {"name": "NAS"}}
    for nr, name in enumerate(namen):
        pfad, _, eigener = name.partition("=")
        titel = eigener or f"Datenträger {pfad}"
        geraete[f"d{nr}"] = {"model": titel, "hw_version": pfad}
        werte.append((f"d{nr}", "datentraeger_belegt_prozent", 40 + nr, "%"))
    return werte, geraete


def test_gleichnamige_ordner(seite) -> None:
    """„/media/backup“ und „/share/backup“ hießen im Armaturenbrett beide „backup“."""

    def namen(design, *liste) -> list[str]:
        text = zeige(seite, design, *pfade(*liste))
        paare = list(itertools.pairwise(text))
        if design == "armaturen":
            return [name for name, danach in paare if danach == "frei"]
        return [name for davor, name in paare if davor == "HDD"]

    gleich = ("/config", "/backup", "/media/backup", "/share/backup")
    lang = ("/media/usb-backup", "/share/usb-backup")
    assert namen("armaturen", *gleich, *lang) == [
        "config",
        "/backup",
        "media/backup",
        "share/backup",
        "media/usb-backup",
        "share/usb-backup",
    ]
    assert namen("tafel", *gleich, *lang) == [
        "/CONFIG",
        "/BACKUP",
        "/MEDIA/BACKUP",
        "/SHARE/BACKUP",
        "MEDIA/USB-BACKU",
        "SHARE/USB-BACKU",
    ]
    # Gibt es ihn nur einmal, reicht der letzte Ordner. Eigene Namen bleiben ganz
    einzeln = ("/", "/media/usb-backup", "/extra=Filme/Serien")
    assert namen("armaturen", *einzeln) == ["/", "usb-backup", "Filme/Serien"]
    assert namen("tafel", *einzeln) == ["/", "USB-BACKUP", "FILME/SERIEN"]


def test_tafel_kuerzt_nur_den_namen(seite) -> None:
    """USB-Adapter heißen gern nach ihrer MAC. Ohne Pfeil sahen beide Zeilen gleich aus."""
    geraete = {
        **GERAETE,
        "lan": {"model": "Netzwerk enx001122334455", "hw_version": "enx001122334455"},
        "warm": {**GERAETE["warm"], "model": "Prozessor im Keller"},
    }
    text = zeige(seite, "tafel", geraete=geraete)
    zeilen = [x for x in text if x.startswith(("ENX", "PROZESS"))]
    assert zeilen == [
        "PROZESSOR IM KE",
        "PROZESS MAX 7 T",
        "ENX0011223344 ↓",
        "ENX0011223344 ↑",
    ]


def test_gekuerzte_namen_bleiben_verschieden(seite) -> None:
    """Zwei Adapter desselben Herstellers unterscheiden sich erst in den letzten Ziffern."""
    adapter = ("enx00e04c680001", "enx00e04c680002")
    werte, geraete = pfade("/media/usb-backup-platte-1", "/media/usb-backup-platte-2")
    for nr, name in enumerate(adapter):
        geraete[f"n{nr}"] = {"model": f"Netzwerk {name}", "hw_version": name}
        werte.append((f"n{nr}", "netzwerk_empfangen", 3.1, "Mbit/s"))
    text = zeige(seite, "tafel", werte, geraete)
    assert [x for x in text if x.startswith(("ENX", "USB"))] == [
        "USB-…P-PLATTE-1",
        "USB-…P-PLATTE-2",
        "ENX0…4C680001 ↓",
        "ENX0…4C680002 ↓",
    ]
    # Im Terminal einer schmalen Karte ist noch weniger Platz
    zeilen = seite.evaluate(
        """async ([geraete, werte]) => {
          const el = await baue("terminal", nachbau(geraete, werte));
          el.style.width = "233px";
          await document.fonts.ready;
          await warte(150);
          return el.shadowRoot.querySelector("pre:not(.messen)").textContent.split("\\n");
        }""",
        [geraete, werte],
    )
    (eins, zwei) = (z for z in zeilen if z.startswith("enx"))
    assert eins != zwei


TOKIO = {"time_zone": "server", "number_format": "language"}


@pytest.mark.parametrize(
    ("sprache", "zeitformat", "uhrzeit"),
    [
        ("de", "language", "21:05"),
        ("de", "24", "21:05"),
        ("de", "12", "9:05 PM"),
        ("de", "system", "21:05"),  # der Browser steht auf Deutsch
        ("en", "language", "9:05 PM"),
        ("en", "24", "21:05"),
        ("en", "system", "21:05"),
        ("en-GB", "language", "21:05"),
    ],
)
def test_uhrzeit_wie_im_benutzerprofil(seite, sprache, zeitformat, uhrzeit) -> None:
    """Das Board zeigte immer 24 Stunden und immer die Zeitzone des Browsers."""
    seite.clock.set_fixed_time("2026-01-10T12:05:00Z")
    ansehen = """async ([design, geraete, werte, mehr]) => {
      const el = await baue(design, nachbau(geraete, werte, mehr));
      const uhr = el.shadowRoot.querySelector("time, .uhr");
      return [texte(el).join(" | "), uhr?.querySelectorAll("b").length];
    }"""
    locale = {"language": sprache, "time_format": zeitformat, **TOKIO}
    mehr = {"locale": locale, "config": {"time_zone": "Asia/Tokyo"}}

    def zu_sehen(design) -> tuple[str, int]:
        return seite.evaluate(ansehen, [design, GERAETE, WERTE, mehr])

    for design in ("vital", "tafel", "terminal"):
        text, klappen = zu_sehen(design)
        assert re.search(rf"(?<!\d){uhrzeit}(?! PM)", text), (design, text)
        if design == "tafel":
            assert klappen == (5 if len(uhrzeit) == 5 else len("10:05 PM"))
    # HA gestartet: 03:04 UTC, das ist in Tokio 12:04
    halb = "PM" in uhrzeit
    assert ("12:04 PM" in zu_sehen("plan")[0].replace("\u202f", " ")) == halb
    assert "12:04" in zu_sehen("plan")[0]


@pytest.mark.parametrize(
    ("zone", "nummer", "datum"),
    [
        ("Asia/Tokyo", 11, "Sonntag, 11. Januar 2026"),
        ("America/Los_Angeles", 10, "Samstag, 10. Januar 2026"),
    ],
)
def test_zeitung_kennt_das_datum_der_zeitzone(seite, zone, nummer, datum) -> None:
    seite.clock.set_fixed_time("2026-01-10T15:30:00Z")
    mehr = {"locale": {"language": "de", **TOKIO}, "config": {"time_zone": zone}}
    text = seite.evaluate(
        """async ([geraete, werte, mehr]) =>
          texte(await baue("zeitung", nachbau(geraete, werte, mehr)))""",
        [GERAETE, WERTE, mehr],
    )
    assert f"Nr. {nummer}" in text
    assert datum in text


@pytest.mark.parametrize("design", DESIGNS)
@pytest.mark.parametrize("sprache", ["he", "ja"])
def test_andere_sprachen_sehen_aus_wie_englisch(seite, design, sprache) -> None:
    """Auf Hebräisch läuft Home Assistant von rechts nach links: Aus 19:58 wurde 85:91.

    Und wo das Board Englisch schreibt, stand dazwischen „3 日“ statt „3 days“.
    """
    seite.clock.set_fixed_time("2026-01-10T12:05:00Z")
    ansehen = """async ([design, geraete, werte, language]) => {
      document.documentElement.dir = language === "he" ? "rtl" : "ltr";
      const locale = { language, number_format: "language", time_format: "24" };
      const el = await baue(design, nachbau(geraete, werte, { language, locale }));
      const board = el.shadowRoot.querySelector(".board");
      const ziffern = [...el.shadowRoot.querySelectorAll(".uhr i, .ziffern i")].slice(0, 5);
      const links = ziffern.map((x) => x.getBoundingClientRect().left);
      return {
        texte: texte(el),
        richtung: getComputedStyle(board).direction,
        geordnet: links.every((x, i) => !i || x > links[i - 1]),
      };
    }"""
    fremd = seite.evaluate(ansehen, [design, GERAETE, WERTE, sprache])
    assert fremd["richtung"] == "ltr"
    assert fremd["geordnet"]
    assert fremd == seite.evaluate(ansehen, [design, GERAETE, WERTE, "en"])


@pytest.mark.parametrize("design", DESIGNS)
def test_karte_mit_fester_hoehe(seite, design) -> None:
    """Im Dashboard lässt sich die Höhe einstellen. Das Board lag dann auf den nächsten Karten."""
    frei, klein, gross = seite.evaluate(
        """async ([geraete, werte, design]) => {
          const fach = document.createElement("div");
          fach.style.width = "900px";
          const karte = document.createElement("systempuls-board");
          karte.setConfig({ design });
          fach.append(karte);
          document.body.append(fach);
          karte.hass = nachbau(geraete, werte);
          for (let i = 0; i < 300 && !karte._gebaut; i++) await warte(10);
          const erg = [];
          for (const hoehe of ["auto", "296px", "2500px"]) {
            fach.style.height = hoehe;
            await warte(100);
            karte.scrollTop = 1e6;
            erg.push({ karte: karte.offsetHeight, inhalt: karte.scrollHeight, bis: Math.round(karte.scrollTop) + karte.clientHeight,
              board: karte._el.offsetHeight });
          }
          return erg;
        }""",
        [GERAETE, WERTE, design],
    )
    assert frei["karte"] == frei["inhalt"] == frei["board"] > 296
    assert klein["karte"] == 296
    assert klein["inhalt"] > 296
    assert klein["bis"] == pytest.approx(klein["inhalt"], abs=1)  # bis unten erreichbar
    assert gross["karte"] == gross["inhalt"] == gross["board"] == 2500


@pytest.mark.parametrize("design", DESIGNS)
def test_karte_ohne_feste_hoehe_scrollt_nicht(seite, design) -> None:
    """Sie wird so hoch wie ihr Inhalt, da darf nichts Unsichtbares überstehen."""
    ueber = seite.evaluate(
        """async ([geraete, werte, design]) => {
          const el = await baue(design, nachbau(geraete, werte));
          await document.fonts.ready;
          const ueber = [];
          for (const breite of [233, 320, 390, 560, 760, 1100, 1700]) {
            el.style.width = `${breite}px`;
            await warte(50);
            if (el.scrollHeight > el.clientHeight) ueber.push([breite, el.scrollHeight, el.clientHeight]);
          }
          return ueber;
        }""",
        [GERAETE, WERTE, design],
    )
    assert ueber == []


SEITE = """async ([geraete, werte, { design = "klar", oben = 0, unten = 0, schmal = false, ...mehr }]) => {
  // So viel Platz lässt Home Assistant für Kerbe und Leiste eines Handys
  document.documentElement.style.cssText = `--safe-area-inset-top:${oben}px;--safe-area-inset-bottom:${unten}px`;
  document.body.style.margin = 0;
  const rahmen = document.createElement("div");
  rahmen.style.cssText = "box-sizing:border-box;padding:var(--safe-area-inset-top) 0 var(--safe-area-inset-bottom)";
  window.probe = document.createElement("systempuls-seite");
  probe.panel = { config: { design } };
  probe.narrow = schmal;
  probe.hass = nachbau(geraete, werte, mehr);
  rahmen.append(probe);
  document.body.replaceChildren(rahmen);
  for (let i = 0; i < 300 && !probe._ansicht._gebaut; i++) await warte(10);
}"""


@pytest.mark.parametrize(
    ("angaben", "knopf"),
    [
        ({"schmal": True}, True),
        ({"dockedSidebar": "docked"}, False),
        ({"dockedSidebar": "auto"}, False),
        ({"dockedSidebar": "always_hidden"}, True),
        # Hier will jemand keine Seitenleiste, oder die App bringt ihre eigene mit
        ({"schmal": True, "kioskMode": True}, False),
        (
            {"schmal": True, "auth": {"external": {"config": {"hasSidebar": True}}}},
            False,
        ),
    ],
)
def test_menueknopf_ohne_seitenleiste(seite, angaben, knopf) -> None:
    """Dieselben Regeln wie auf den eigenen Seiten von Home Assistant."""
    seite.evaluate(SEITE, [GERAETE, WERTE, angaben])
    button = seite.locator("systempuls-seite button")
    assert button.is_visible() == knopf
    # Auch wenn man es umstellt, während die Seite offen ist
    seite.evaluate(
        """() => { probe.hass = { ...probe._ansicht.hass, kioskMode: false, auth: {}, dockedSidebar: "always_hidden" }; }"""
    )
    assert button.is_visible()


@pytest.mark.parametrize("oben", [0, 47])
def test_kopfzeile_bleibt_beim_scrollen(seite, oben) -> None:
    """Menü und Design-Auswahl verschwanden nach oben, anders als auf jeder anderen Seite."""
    seite.set_viewport_size({"width": 390, "height": 700})
    seite.evaluate(SEITE, [GERAETE, WERTE, {"design": "zeitung", "oben": oben}])
    for stelle in (0, 60, 900, 0):
        kopf, davor, schatten = seite.evaluate(
            """async ([stelle, oben]) => {
              scrollTo(0, stelle);
              await warte(50);
              const kopf = probe.shadowRoot.querySelector("header");
              const da = (y) => probe.shadowRoot.elementFromPoint(300, y)?.closest("header") === kopf;
              return [
                [kopf.getBoundingClientRect().top, scrollY],
                da(oben + 20) && (!oben || da(oben / 2)),
                getComputedStyle(kopf).boxShadow !== "none",
              ];
            }""",
            [stelle, oben],
        )
        assert kopf == [oben, stelle]
        assert davor  # auch in der Kerbe scheint nichts durch
        assert schatten == (stelle > 0)  # sonst verschwimmt er mit dem Inhalt


@pytest.mark.parametrize("design", DESIGNS)
def test_seite_fuellt_auch_ein_handy_mit_kerbe(seite, design) -> None:
    """Sie war um Kerbe und untere Leiste zu hoch und ließ sich deshalb immer scrollen."""
    seite.set_viewport_size({"width": 1100, "height": 1700})
    for rand in ({}, {"oben": 47, "unten": 34}):
        seite.evaluate(SEITE, [GERAETE, WERTE, {"design": design, **rand}])
        hoehen = "[document.documentElement.scrollHeight, probe.offsetHeight]"
        assert seite.evaluate(hoehen) == [1700, 1700 - sum(rand.values())]


@pytest.mark.parametrize("design", DESIGNS)
def test_tastatur_bleibt_an_ihrer_stelle(seite, design) -> None:
    """Mit jedem neuen Wert war die Markierung im Terminal weg."""
    schritte = [
        mit("cpu_auslastung", 0, "%"),
        mit("cpu_auslastung", 99, "%"),
        [w if w[0] != "zeit" else (*w[:2], "unavailable", w[3]) for w in WERTE],
        WERTE,
    ]
    verloren = seite.evaluate(
        """async ([design, geraete, werte, schritte]) => {
          const el = await baue(design, nachbau(geraete, werte));
          const hier = () => el.shadowRoot.activeElement?.dataset.id;
          const verloren = [];
          const ids = new Set([...el.shadowRoot.querySelectorAll("[data-id]")].map((x) => x.dataset.id));
          for (const id of ids) {
            el.shadowRoot.querySelector(`[data-id="${id}"]`).focus();
            for (const [nr, neu] of schritte.entries()) {
              el.hass = { ...el.hass, states: nachbau(geraete, neu).states };
              if (hier() !== id) verloren.push([id, nr, hier()]);
            }
          }
          return [ids.size, verloren];
        }""",
        [design, GERAETE, WERTE, schritte],
    )
    assert verloren[0] > 5
    assert verloren[1] == []


def test_klick_waehrend_ein_wert_kommt(seite) -> None:
    """Zwischen Drücken und Loslassen neu gezeichnet: Das Terminal öffnete dann nichts."""
    seite.evaluate(
        """async ([geraete, werte]) => {
          window.probe = await baue("terminal", nachbau(geraete, werte));
          window.offen = [];
          probe.addEventListener("hass-more-info", (e) => offen.push(e.detail.entityId));
        }""",
        [GERAETE, WERTE],
    )
    ziel = "sensor.warm_temperatur_aktuell"
    ort = seite.locator(f"systempuls-ansicht [data-id='{ziel}']").bounding_box()
    seite.mouse.move(ort["x"] + ort["width"] - 5, ort["y"] + ort["height"] / 2)
    seite.mouse.down()
    seite.evaluate(
        """([geraete, werte]) => {
          probe.hass = { ...probe.hass, states: nachbau(geraete, werte).states };
        }""",
        [GERAETE, mit("temperatur_aktuell", 51, "°C")],
    )
    seite.mouse.up()
    assert seite.evaluate("offen") == [ziel]


UNFUG = re.compile(r"\b(undefined|NaN|Infinity|null|unavailable|unknown)\b|\[object")
ZUFALL = {
    "%": lambda r: r.choice([0, 100, round(r.uniform(0, 100), 1)]),
    "°C": lambda r: round(r.uniform(-20, 110), 1),
    "GiB": lambda r: r.choice([0, round(r.uniform(0, 9000), 2)]),
    "Mbit/s": lambda r: r.choice([0, 0.001, round(r.uniform(0, 2500), 3)]),
}


def zufallswerte(r) -> list:
    """Beliebig angehakt, beliebig ausgefallen; None: Entität noch nicht da."""
    art = r.random()
    auswahl = [w for w in WERTE if art < 0.3 or r.random() < 0.6]
    aus = r.choice([0, 0.1, 0.5])
    werte = []
    for geraet, wert, zustand, einheit in auswahl:
        neu = ZUFALL[einheit](r) if einheit in ZUFALL else zustand
        if r.random() < aus:
            neu = r.choice(["unavailable", "unknown", None])
        werte.append((geraet, wert, neu, einheit))
    return werte


@pytest.mark.parametrize("design", DESIGNS)
def test_beliebige_werte(seite, design) -> None:
    """Nie Rohtext auf dem Board, und nach einem Wechsel dasselbe wie frisch geladen."""
    r = random.Random(20261228)
    seite.clock.set_fixed_time("2026-01-04T12:34:56Z")  # die Uhrzeit steht mit drauf
    for nr in range(25):
        vorher, nachher = zufallswerte(r), zufallswerte(r)
        erg = seite.evaluate(
            """async ([design, geraete, vorher, nachher]) => {
              const el = await baue(design, nachbau(geraete, vorher));
              const erst = texte(el);
              el.hass = nachbau(geraete, nachher);
              await setzen(el);
              for (let i = 0; i < 100 && !el._gebaut; i++) await warte(10);
              await setzen(el);
              const offen = texte(el);
              return { erst, offen, frisch: texte(await baue(design, nachbau(geraete, nachher))) };
            }""",
            [design, GERAETE, vorher, nachher],
        )
        for name, text in erg.items():
            fund = UNFUG.search(" | ".join(text))
            assert not fund, (nr, name, fund, vorher if name == "erst" else nachher)
        if design != "terminal":  # dort steht auch die Kurve der Zeit davor
            assert erg["offen"] == erg["frisch"], (nr, vorher, nachher)
