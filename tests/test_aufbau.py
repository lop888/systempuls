"""Der Aufbau selbst wird geprüft: keine Querverbindungen, nichts vergessen, Versionen stimmen.

Diese Tests kennen kein Modul beim Namen. Kommt eins dazu, gelten sie auch dafür.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from custom_components.systempuls.main import verzeichnis
from custom_components.systempuls.main.vertragspruefung import verstoesse

PROJEKT = Path(__file__).parent.parent
INTEGRATION = verzeichnis.SYSTEMPULS
MODULE = sorted(m.parent.name for m in verzeichnis.MITGELIEFERT.glob("*/modul.json"))
VERWALTUNG = [*sorted((INTEGRATION / "main").rglob("*.py")), *INTEGRATION.glob("*.py")]


def werkzeug(name: str):
    spec = importlib.util.spec_from_file_location(
        f"werkzeug_{name}", PROJEKT / f"tools/{name}.py"
    )
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _texte(knoten: ast.AST):
    """Alle Zeichenketten im Programmcode, ohne Beschreibungen."""
    beschreibungen = {
        id(k.body[0].value)
        for k in ast.walk(knoten)
        if isinstance(
            k, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
        )
        and k.body
        and isinstance(k.body[0], ast.Expr)
    }
    for k in ast.walk(knoten):
        ist_text = isinstance(k, ast.Constant) and isinstance(k.value, str)
        if ist_text and id(k) not in beschreibungen:
            yield k.lineno, k.value


@pytest.mark.parametrize("name", MODULE)
def test_modul_haelt_den_vertrag(name) -> None:
    """Kein Modul greift auf den Main, ein anderes Modul oder Home Assistant zu."""
    ordner = verzeichnis.MITGELIEFERT / name
    assert verstoesse(ordner, f"{verzeichnis.PAKET}.module.{name}") == []


@pytest.mark.parametrize("datei", VERWALTUNG, ids=lambda d: d.name)
def test_main_kennt_kein_modul(datei) -> None:
    """Weder als Import noch als Name im Programmcode. Sonst gäbe es eine Sonderbehandlung."""
    baum = ast.parse(datei.read_text("utf-8"))
    funde = [(z, t) for z, t in _texte(baum) if t in MODULE]
    for k in ast.walk(baum):
        if isinstance(k, ast.ImportFrom) and re.match(
            r"(.*\.)?module(\.|$)", k.module or ""
        ):
            funde.append((k.lineno, k.module))
    assert funde == []


def test_auch_die_seite_kennt_kein_modul() -> None:
    text = (INTEGRATION / "main/www/verwaltung.js").read_text("utf-8")
    assert [m for m in MODULE if re.search(rf"""["'`]{m}["'`]""", text)] == []


def test_gemeinsames_haengt_an_nichts() -> None:
    """Module lassen sich ohne Home Assistant und ohne Main prüfen."""
    programm = (
        "import sys, types\n"
        "for n, p in (('custom_components', 'custom_components'),"
        " ('custom_components.systempuls', 'custom_components/systempuls')):\n"
        "    m = types.ModuleType(n); m.__path__ = [p]; sys.modules[n] = m\n"
        "import custom_components.systempuls.gemeinsam.pruefstand\n"
        "import importlib\n"
        f"for m in {MODULE}:\n"
        "    importlib.import_module(f'custom_components.systempuls.module.{m}.modul')\n"
        "print([n for n in sys.modules if n.startswith(('homeassistant',"
        " 'custom_components.systempuls.main'))])\n"
    )
    aufruf = [sys.executable, "-B", "-c", programm]
    lauf = subprocess.run(
        aufruf, cwd=PROJEKT, capture_output=True, text=True, check=False
    )
    assert lauf.stdout.strip() == "[]", lauf.stderr


@pytest.mark.parametrize("name", MODULE)
def test_modul_ist_vollstaendig(name) -> None:
    ordner = verzeichnis.MITGELIEFERT / name
    steckbrief = (ordner / "STECKBRIEF.md").read_text("utf-8")
    for abschnitt in (
        "Eingänge und Ausgänge",
        "Abhängigkeiten",
        "Konfiguration",
        "Ressourcenbedarf",
        "Worauf achten",
        "Empfohlene Tests",
        "Bekannte Grenzen",
        "Versionshistorie",
    ):
        assert re.search(rf"^## {abschnitt}\n+\S", steckbrief, re.MULTILINE), abschnitt
    assert list((PROJEKT / "tests/module" / name).glob("test_*.py"))
    assert json.loads((ordner / "modul.json").read_text("utf-8"))["id"] == name


def _form(x):
    return {k: _form(v) for k, v in x.items()} if isinstance(x, dict) else type(x)


@pytest.mark.parametrize("name", [*MODULE, "main"])
def test_texte_in_allen_sprachen(name) -> None:
    """Jede Sprache hat dieselben Schlüssel, und kein Text ist leer."""
    ordner = INTEGRATION / "main" if name == "main" else verzeichnis.MITGELIEFERT / name
    texte = json.loads((ordner / "texte.json").read_text("utf-8"))
    main = json.loads((INTEGRATION / "main/texte.json").read_text("utf-8"))
    assert texte.keys() == main.keys()
    for sprache, text in texte.items():
        assert _form(text) == _form(texte["de"]), sprache
        assert '""' not in json.dumps(text), sprache


def test_platzhalter_in_allen_sprachen() -> None:
    """Was in geschweiften Klammern steht, füllt der Main. Es darf nirgends fehlen."""

    def alle(x, weg=()):
        if isinstance(x, dict):
            for k, v in x.items():
                yield from alle(v, (*weg, k))
        else:
            yield weg, sorted(re.findall(r"\{\w+\}", x))

    for datei in [
        *INTEGRATION.glob("module/*/texte.json"),
        INTEGRATION / "main/texte.json",
    ]:
        texte = json.loads(datei.read_text("utf-8"))
        for sprache, text in texte.items():
            assert dict(alle(text)) == dict(alle(texte["de"])), (datei, sprache)


def test_jeder_grund_hat_einen_satz() -> None:
    """Jeder Grund, den der Main nennt, steht in texte.json."""
    codes = set()
    for datei in VERWALTUNG:
        for k in ast.walk(ast.parse(datei.read_text("utf-8"))):
            ruft = isinstance(k, ast.Call) and getattr(k.func, "id", "")
            if ruft in ("Grund", "ModulFehler") and isinstance(k.args[0], ast.Constant):
                codes.add(k.args[0].value)
    texte = json.loads((INTEGRATION / "main/texte.json").read_text("utf-8"))["de"]
    assert codes - {"aus"} <= texte["gruende"].keys()
    from custom_components.systempuls.main.ueberwachung import Zustand

    assert {z.value for z in Zustand} == texte["zustaende"].keys()


def test_translations_auf_dem_stand() -> None:
    aufruf = [sys.executable, "-I", "tools/texte.py", "--pruefen"]
    lauf = subprocess.run(
        aufruf, cwd=PROJEKT, capture_output=True, text=True, check=False
    )
    assert lauf.returncode == 0, lauf.stdout


def test_versionen_stimmen() -> None:
    """Geändert, aber Version oder Steckbrief vergessen: tools/module.py sagt, was fehlt."""
    assert werkzeug("module").maengel() == []


def test_zuordnung_der_tests() -> None:
    w = werkzeug("module")
    assert w.teil("custom_components/systempuls/module/neu/modul.py") == "neu"
    assert w.teil("tests/module/neu/test_neu.py") == "neu"
    assert w.teil("custom_components/systempuls/main/platz.py") == "main"
    assert w.tests({"main"}) == ["tests"]
    assert f"tests/module/{MODULE[0]}" in w.tests({MODULE[0]})
