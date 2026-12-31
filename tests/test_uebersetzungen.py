"""Jeder Wert braucht in jeder Sprache einen Namen."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from custom_components.systempuls.const import BOARD_AUS, BOARD_DESIGNS, BOARD_KARTE
from custom_components.systempuls.werte import MODULE

INTEGRATION = Path(__file__).parent.parent / "custom_components/systempuls"
ORDNER = INTEGRATION / "translations"
WWW = INTEGRATION / "www"
SPRACHEN = sorted(p.stem for p in ORDNER.glob("*.json"))


def _lesen(sprache: str) -> dict:
    return json.loads((ORDNER / f"{sprache}.json").read_text("utf-8"))


def _pfade(d: dict, vorne: str = "") -> set[str]:
    erg = set()
    for k, v in d.items():
        erg |= _pfade(v, f"{vorne}{k}.") if isinstance(v, dict) else {vorne + k}
    return erg


@pytest.mark.parametrize("sprache", SPRACHEN)
def test_alle_werte_haben_namen(sprache: str) -> None:
    texte = _lesen(sprache)
    assert set(texte["selector"]["module"]["options"]) == set(MODULE)
    assert set(texte["config_subentries"]) == set(MODULE)
    board = {BOARD_AUS, BOARD_KARTE, *BOARD_DESIGNS}
    assert set(texte["selector"]["board"]["options"]) == board
    for modul in MODULE.values():
        namen = {w.key for w in modul.werte}
        assert set(texte["selector"][f"werte_{modul.key}"]["options"]) == namen
        for wert in modul.werte:
            art = "binary_sensor" if wert.binaer else "sensor"
            assert texte["entity"][art][f"{modul.key}_{wert.key}"]["name"]
    # Das Attribut heißt wie der eigene Wert dazu
    sensoren = texte["entity"]["sensor"]
    for name in ("ram_belegt", "ram_verfuegbar", "datentraeger_frei"):
        attribut = sensoren[name]["state_attributes"]["belegt_prozent"]["name"]
        anteil = f"{name.partition('_')[0]}_belegt_prozent"
        assert attribut == sensoren[anteil]["name"]


@pytest.mark.parametrize("sprache", SPRACHEN)
def test_gleiche_schluessel_wie_deutsch(sprache: str) -> None:
    assert _pfade(_lesen(sprache)) == _pfade(_lesen("de"))


def _texte(d: dict, vorne: str = "") -> dict[str, str]:
    erg = {}
    for k, v in d.items():
        erg |= _texte(v, f"{vorne}{k}.") if isinstance(v, dict) else {vorne + k: v}
    return erg


def _platzhalter(text: str) -> list[str]:
    return sorted(re.findall(r"\{\w+\}", text))


@pytest.mark.parametrize("sprache", SPRACHEN)
def test_platzhalter_und_eindeutige_namen(sprache: str) -> None:
    vorlage, texte = _texte(_lesen("en")), _texte(_lesen(sprache))
    for pfad, text in texte.items():
        assert _platzhalter(text) == _platzhalter(vorlage[pfad]), pfad
        assert text == text.strip() != "", pfad
    for modul in MODULE:
        muster = rf"entity\.\w+\.{modul}_\w+\.name"
        namen = [t for p, t in texte.items() if re.fullmatch(muster, p)]
        assert len(namen) == len({n.casefold() for n in namen}), modul


def _board_texte() -> set[str]:
    """Englische Texte aus dem Quelltext des Boards; sie sind die Schlüssel."""
    erg = set()
    text = r'"((?:[^"\\]|\\.)*)"'
    for datei in (WWW / "systempuls-board.js", *(WWW / "designs").glob("*.js")):
        quelle = datei.read_text("utf-8")
        quelle = re.sub(r"^\s*(\*|//|/\*).*$", "", quelle, flags=re.MULTILINE)
        funde = re.findall(rf"(?<!\w)(?:t|_hinweis)\(\s*{text},\s*{text}", quelle)
        # Jeder Aufruf mit festem Text, sonst gäbe es keinen Schlüssel dazu
        assert len(funde) == len(re.findall(r"(?<!\w)t\(|\._hinweis\(", quelle))
        erg |= {englisch for _, englisch in funde}
    kern = (WWW / "systempuls-board.js").read_text("utf-8")
    designs = re.search(r"const DESIGNS = \{(.*?)\n\};", kern, re.DOTALL)[1]
    return erg | {
        englisch for _, englisch in re.findall(rf"\[{text}, {text}\]", designs)
    }


def test_board_kennt_dieselben_sprachen() -> None:
    kern = (WWW / "systempuls-board.js").read_text("utf-8")
    liste = re.search(r"const SPRACHEN = \((.*?)\)\.split", kern, re.DOTALL)[1]
    board = "".join(re.findall(r'"([^"]*)"', liste)).split()
    assert board == sorted(p.stem for p in (WWW / "sprachen").glob("*.json"))
    assert sorted([*board, "de", "en"]) == SPRACHEN


@pytest.mark.parametrize("sprache", [s for s in SPRACHEN if s not in ("de", "en")])
def test_board_vollstaendig_uebersetzt(sprache: str) -> None:
    texte = json.loads((WWW / "sprachen" / f"{sprache}.json").read_text("utf-8"))
    # E und F auf der Tankuhr bleiben, wie sie sind
    assert set(texte) == _board_texte() - {"E", "F"}
    for englisch, text in texte.items():
        assert _platzhalter(text) == _platzhalter(englisch), englisch
        assert text.count("|") == englisch.count("|"), englisch
    # Die Abfahrtstafel hat je Zeile nur so viele Klappen
    for lang, schluessel in (
        (15, ("Usage", "Clock", "Used", "Available", "Host")),
        (12, ("cancelled", "on time", "busy", "crowded", "seats free", "running")),
    ):
        for k in schluessel:
            assert len(texte[k]) <= lang, texte[k]
