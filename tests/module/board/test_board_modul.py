"""Modul Board: was angemeldet wird und ob alle Dateien und Übersetzungen da sind.

Wie das Board aussieht und rechnet, prüft test_board_browser.py in einem echten Browser.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.board import modul
from custom_components.systempuls.module.board.modul import DESIGNS, Board

ORDNER = Path(modul.__file__).parent
WWW = ORDNER / "www"
TEXTE = json.loads((ORDNER / "texte.json").read_text("utf-8"))
SPRACHEN = sorted(TEXTE)
(EINSTELLUNG,) = json.loads((ORDNER / "modul.json").read_text("utf-8"))["einstellungen"]

SKRIPT = ("skript", "/dateien/systempuls-board.js")


def seite(design: str) -> tuple:
    return (
        "seite",
        "systempuls",
        "systempuls-seite",
        "/dateien/systempuls-board.js",
        {
            "titel": "Systempuls",
            "symbol": "mdi:heart-pulse",
            "angaben": {"design": design},
        },
    )


# --- Anmelden -------------------------------------------------------------------------


@pytest.mark.parametrize("wahl", EINSTELLUNG["optionen"])
async def test_was_angemeldet_wird(wahl) -> None:
    stand = Pruefstand(Board, einstellungen={"board": wahl})
    await stand.starten()
    erwartet = {"aus": [], "karte": [SKRIPT]}
    assert stand.anmeldungen == erwartet.get(wahl, [SKRIPT, seite(wahl)])
    assert stand.block.diagnose() == {"design": wahl}


@pytest.mark.parametrize("einstellungen", [{"board": "aus"}, {}, None])
async def test_ausgeschaltet_gibt_es_auch_keine_dateien(einstellungen) -> None:
    """Ein Eintrag aus Version 0.2 kennt das Board noch gar nicht."""
    stand = Pruefstand(Board, einstellungen=einstellungen)

    async def freigeben() -> str:
        raise AssertionError("ohne Board kein Zugriff")

    stand.dateien_ausliefern = freigeben
    await stand.starten()
    assert stand.anmeldungen == []
    assert stand.block.diagnose() == {"design": "aus"}


async def test_unbekanntes_design_gibt_keine_seite() -> None:
    """Etwa nach einer Rückkehr zu einer älteren Version. Die Karte geht trotzdem."""
    stand = Pruefstand(Board, einstellungen={"board": "aus der Zukunft"})
    await stand.starten()
    assert stand.anmeldungen == [SKRIPT]


async def test_adresse_kommt_vom_main() -> None:
    stand = Pruefstand(Board, einstellungen={"board": "karte"})

    async def freigeben() -> str:
        return "/woanders/5"

    stand.dateien_ausliefern = freigeben
    await stand.starten()
    assert stand.anmeldungen == [("skript", "/woanders/5/systempuls-board.js")]


async def test_stoppen_und_neu_starten() -> None:
    """Abmelden ist Sache des Main. Ein neues Modul meldet an, was jetzt gilt."""
    alt = Pruefstand(Board, einstellungen={"board": "vital"})
    await alt.starten()
    for _ in range(2):  # auch zweimal
        await alt.stoppen()
    assert alt.anmeldungen == [SKRIPT, seite("vital")]
    assert (alt.takte, alt.stoerungen, alt.speicherstand()) == ([], [], {})
    # Im Betrieb umstellen geht nicht, der Main legt dafür ein neues an
    assert await alt.block.konfigurieren({"board": "karte"}) is False
    neu = Pruefstand(Board, einstellungen={"board": "karte"})
    await neu.starten()
    assert neu.anmeldungen == [SKRIPT]


async def test_misst_nichts() -> None:
    stand = Pruefstand(Board, einstellungen={"board": "klar"})
    await stand.starten()
    assert (await stand.abfragen()).werte == {}
    assert (Board.kann(), Board.ziele()) == (set(), {})
    (punkt,) = await stand.block.selbsttest()
    assert punkt.gut


# --- Mitgelieferte Dateien ------------------------------------------------------------


def test_ein_design_steht_ueberall() -> None:
    """In der Auswahl, in jeder Sprache und, siehe unten, im Browser."""
    assert set(EINSTELLUNG["optionen"]) == {"aus", *DESIGNS, "karte"}
    for sprache, text in TEXTE.items():
        namen = text["einstellungen"]["board"]["optionen"]
        assert list(namen) == EINSTELLUNG["optionen"], sprache


def test_dateien_vollstaendig() -> None:
    kern = (WWW / "systempuls-board.js").read_text("utf-8")
    liste = re.search(r"const DESIGNS = \{(.*?)\n\};", kern, re.DOTALL)
    assert re.findall(r"^  (\w+):", liste[1], re.MULTILINE) == list(DESIGNS)
    assert {p.stem for p in (WWW / "designs").iterdir()} == set(DESIGNS)

    gebraucht = set()
    for name in DESIGNS:
        text = (WWW / "designs" / f"{name}.js").read_text("utf-8")
        assert "export const stil" in text
        assert "export function bauen" in text
        for datei, rest in re.findall(r'"([\w-]+)\.woff2"(.*)', text):
            gebraucht.add(f"{datei}.woff2")
            if mehr := re.search(r'\}, "([a-z ]+)"\]', rest):
                gebraucht |= {f"{datei}-{teil}.woff2" for teil in mehr[1].split()}
    vorhanden = {p.name for p in (WWW / "schriften").glob("*.woff2")}
    assert gebraucht == vorhanden
    assert (WWW / "schriften" / "LIZENZ.txt").is_file()


def test_nichts_von_aussen() -> None:
    """Das Board lädt nichts aus dem Internet."""
    erlaubt = {
        "http://www.w3.org/2000/svg",  # Namensraum, wird nicht abgerufen
        "https://github.com/lop888/systempuls#board",  # Link im Karteneditor
    }
    dateien = list(WWW.rglob("*.js"))
    assert len(dateien) == 1 + len(DESIGNS)
    for datei in dateien:
        text = datei.read_text("utf-8")
        assert set(re.findall(r"https?://[^\s\"'`)]+", text)) <= erlaubt, datei.name
        assert "innerHTML" not in text or datei.name == "systempuls-board.js"


# --- Übersetzungen --------------------------------------------------------------------


def _platzhalter(text: str) -> list[str]:
    return sorted(re.findall(r"\{\w+\}", text))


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
