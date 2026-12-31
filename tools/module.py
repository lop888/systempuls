"""Welche Datei und welcher Test gehört zu welchem Modul?

    python3 -I tools/module.py                       alle Module mit Version, Größe und Tests
    python3 -I tools/module.py --tests ram           was nach einer Änderung an ram laufen muss
    git diff --name-only | python3 -I tools/module.py --tests
                                                     dasselbe, abgeleitet aus den Änderungen
    git diff --name-only | python3 -I tools/module.py --erlaubt ram
                                                     hat jemand nur dort geändert?
    python3 -I tools/module.py --versionen           nach Änderungen: Versionen prüfen und merken

Zugeordnet wird über die Ordner, ein neues Modul muss also nirgends eingetragen werden. Jedes
Modul trägt die Fassung von Systempuls, in der es zuletzt geändert wurde.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from pathlib import Path

PROJEKT = Path(__file__).resolve().parent.parent
INTEGRATION = PROJEKT / "custom_components/systempuls"
GEMERKT = PROJEKT / "tests/module.json"
# Eine Änderung hieran kann alles betreffen
FUER_ALLE = ("main", "gemeinsam")
MIT_BESCHREIBUNG = ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef


def lesen(datei: Path) -> dict:
    return json.loads(datei.read_text("utf-8"))


def teile() -> dict[str, Path]:
    """Main, gemeinsame Helfer und alle Module: Name -> Ordner."""
    module = {m.parent.name: m.parent for m in INTEGRATION.glob("module/*/modul.json")}
    return {n: INTEGRATION / n for n in FUER_ALLE} | dict(sorted(module.items()))


def teil(pfad: str) -> str:
    """Zu welchem Teil eine Datei gehört. Was keinem Modul gehört, zählt zum Main."""
    if m := re.search(r"(?:systempuls|tests)/module/([a-z0-9]+)/", pfad):
        return m[1]
    if re.search(r"tests_extern/zwilling_", pfad):
        return "zwilling"
    return "gemeinsam" if "systempuls/gemeinsam/" in pfad else "main"


def version(name: str) -> tuple[str, str]:
    """(Version, Datum) aus modul.json. Main und Helfer haben sie zusammen in main/."""
    if name in FUER_ALLE:
        text = (INTEGRATION / "main/__init__.py").read_text("utf-8")
        return tuple(
            re.search(rf'^{was} = "(.+?)"', text, re.MULTILINE)[1]
            for was in ("VERSION", "DATUM")
        )
    manifest = lesen(INTEGRATION / "module" / name / "modul.json")
    return manifest["version"], manifest["datum"]


def inhalt(name: str) -> str:
    """Fingerabdruck dessen, was zählt: ohne Kommentare, Beschreibungen und die Version."""
    ordner, h = teile()[name], hashlib.sha256()
    dateien = [f for f in ordner.rglob("*") if f.is_file()]
    if name == "main":
        dateien += [*INTEGRATION.glob("*.py")]
    for datei in sorted(dateien):
        if "__pycache__" in datei.parts or datei.suffix == ".md":
            continue
        roh = datei.read_bytes()
        if datei.suffix == ".py":
            baum = ast.parse(roh)
            for k in ast.walk(baum):
                if isinstance(k, MIT_BESCHREIBUNG) and ast.get_docstring(
                    k, clean=False
                ):
                    k.body = k.body[1:] or [ast.Pass()]
            roh = ast.unparse(baum).encode()
            if datei == INTEGRATION / "main/__init__.py":
                roh = b""
        elif datei.name == "modul.json":
            daten = {
                k: v for k, v in lesen(datei).items() if k not in ("version", "datum")
            }
            roh = json.dumps(daten, sort_keys=True).encode()
        h.update(f"{datei.relative_to(INTEGRATION).as_posix()}\0".encode())
        h.update(hashlib.sha256(roh).digest())
    return h.hexdigest()[:16]


def stand() -> dict[str, dict[str, str]]:
    return {
        n: {"version": " vom ".join(version(n)), "inhalt": inhalt(n)} for n in teile()
    }


def maengel() -> list[str]:
    """Was geändert ist, muss die Version von jetzt tragen und im Steckbrief stehen."""
    alt = lesen(GEMERKT) if GEMERKT.exists() else {}
    fassung = lesen(INTEGRATION / "manifest.json")["version"]
    funde = []
    for name, jetzt in stand().items():
        vorher = alt.get(name, {})
        if jetzt["inhalt"] != vorher.get("inhalt"):
            if jetzt["version"].split()[0] != fassung:
                funde.append(f"{name}: geändert, trägt aber noch {jetzt['version']}")
            elif jetzt != vorher:
                funde.append(f"{name}: geändert, bitte --versionen laufen lassen")
        if name in FUER_ALLE:
            continue
        nr, datum = version(name)
        tag = ".".join(reversed(datum.split("-")))
        text = (teile()[name] / "STECKBRIEF.md").read_text("utf-8")
        oben = re.search(r"^## Versionshistorie\n+- \*\*(.+?):\*\*", text, re.MULTILINE)
        if not oben or oben[1] != f"{nr} vom {tag}":
            funde.append(f"{name}: Im Steckbrief fehlt oben „{nr} vom {tag}“")
    return funde


def tests(namen: set[str]) -> list[str]:
    """Eigene Tests und immer das Zusammenspiel. Bei Main und Helfern alles."""
    if namen & set(FUER_ALLE):
        return ["tests"]
    return [
        *(f"tests/module/{n}" for n in sorted(namen) if n in teile()),
        "tests/test_aufbau.py",
        "tests/test_bestand.py",
        "tests/test_einzeln.py",
    ]


def main() -> int:
    was, wer = (*sys.argv[1:], "", "")[:2]
    if wer and wer not in teile():
        print(f"{wer!r} gibt es nicht. Es gibt: {', '.join(teile())}")
        return 2
    if was == "--tests":
        print(*tests({wer} if wer else {teil(p) for p in sys.stdin.read().split()}))
    elif was == "--erlaubt":
        fremd = [p for p in sys.stdin.read().split() if teil(p) != wer]
        print("FREMDE DATEIEN:", *fremd) if fremd else print("ok, nur eigene Dateien")
        return bool(fremd)
    elif was == "--versionen":
        funde = [f for f in maengel() if "--versionen" not in f]
        if funde:
            print(*funde, sep="\n")
            return 1
        GEMERKT.write_text(json.dumps(stand(), indent=1) + "\n", "utf-8")
        print(f"gemerkt: {len(teile())} Teile")
    else:
        print(f"{'Teil':14}{'Version':24}{'Zeilen':>7}{'Testdateien':>13}")
        for name, ordner in teile().items():
            zeilen = sum(
                len(f.read_text("utf-8").splitlines()) for f in ordner.rglob("*.py")
            )
            ort = PROJEKT / "tests" / (name if name in FUER_ALLE else f"module/{name}")
            anzahl = len(list(ort.glob("test_*.py")))
            print(f"{name:14}{' vom '.join(version(name)):24}{zeilen:7}{anzahl:13}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
