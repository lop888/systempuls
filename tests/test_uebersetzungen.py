"""Jeder Wert braucht in jeder Sprache einen Namen."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.systempuls.werte import MODULE

ORDNER = Path(__file__).parent.parent / "custom_components/systempuls/translations"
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
    for modul in MODULE.values():
        namen = {w.key for w in modul.werte}
        assert set(texte["selector"][f"werte_{modul.key}"]["options"]) == namen
        for wert in modul.werte:
            art = "binary_sensor" if wert.binaer else "sensor"
            assert texte["entity"][art][f"{modul.key}_{wert.key}"]["name"]


@pytest.mark.parametrize("sprache", SPRACHEN)
def test_gleiche_schluessel_wie_deutsch(sprache: str) -> None:
    assert _pfade(_lesen(sprache)) == _pfade(_lesen("de"))
