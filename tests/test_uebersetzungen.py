"""Jeder Wert braucht in jeder Sprache einen Namen."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from custom_components.systempuls.main.dialoge import MODULE as ALLE
from custom_components.systempuls.module.board.modul import AUS, DESIGNS

# Was sich andocken lässt, je mit seinem Steckbrief
MODULE = {k: a.manifest for k, a in ALLE.items() if a.manifest.werte}

INTEGRATION = Path(__file__).parent.parent / "custom_components/systempuls"
ORDNER = INTEGRATION / "translations"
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
    board = {AUS, "karte", *DESIGNS}
    assert set(texte["selector"]["board"]["options"]) == board
    for name, modul in MODULE.items():
        namen = {w.key for w in modul.werte}
        assert set(texte["selector"][f"werte_{name}"]["options"]) == namen
        for wert in modul.werte:
            art = "binary_sensor" if wert.binaer else "sensor"
            assert texte["entity"][art][f"{name}_{wert.key}"]["name"]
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
