"""Hält sich ein Modul an den Vertrag? Gelesen wird nur sein Text, ausgeführt wird nichts.

Das hält die Module voneinander und vom Main getrennt. Ein Schutz vor böswilligem
Programmcode ist es nicht, den kann es in Home Assistant nicht geben. Deshalb läuft eine
Erweiterung erst, wenn der Nutzer sie freigegeben hat.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

from ..gemeinsam import Umgebung

GEMEINSAM = f"{__name__.rsplit('.', 2)[0]}.gemeinsam"

# aiohttp gehört dazu, weil Umgebung.sitzung() eine Verbindung daraus liefert
ERLAUBT = (sys.stdlib_module_names | {"aiohttp"}) - {
    "importlib",
    "multiprocessing",
    "runpy",
    "threading",
}
VERBOTEN = {"__import__", "eval", "exec"}
# Liefe am Main vorbei und bliebe nach dem Stoppen übrig
ASYNCIO = {
    "create_task",
    "ensure_future",
    "get_event_loop",
    "get_running_loop",
    "to_thread",
}
UMGEBUNG = {n for n in dir(Umgebung) if not n.startswith("_")}


def verstoesse(ordner: Path, paket: str) -> list[str]:
    """Alle Verstöße als „Datei:Zeile: was“. Leer heißt: alles in Ordnung."""
    funde = []
    for datei in sorted(ordner.rglob("*.py")):
        name = datei.relative_to(ordner)
        eigenes = ".".join((paket, *name.parent.parts))
        try:
            baum = ast.parse(datei.read_bytes())
        except (SyntaxError, ValueError) as fehler:
            funde.append(f"{name}:{getattr(fehler, 'lineno', 0)}: {fehler}")
            continue
        funde += [
            f"{name}:{zeile}: {was}"
            for zeile, was in (
                *_pruefen(baum, paket, eigenes),
                *_spaete_importe(baum, paket, eigenes),
            )
        ]
    return funde


def _pruefen(baum: ast.AST, paket: str, eigenes: str) -> Iterator[tuple[int, str]]:
    for knoten in ast.walk(baum):
        match knoten:
            case ast.Import() | ast.ImportFrom():
                for ziel in _importiert(knoten, eigenes):
                    if not _darf(ziel, paket):
                        yield knoten.lineno, f"import {ziel}"
            case ast.Name(id=name) if name in VERBOTEN:
                yield knoten.lineno, name
            case ast.Attribute(value=ast.Name(id="asyncio"), attr=name) if (
                name in ASYNCIO
            ):
                yield knoten.lineno, f"asyncio.{name}"
            case ast.Attribute(
                value=ast.Attribute(value=ast.Name(id="self"), attr="main"), attr=name
            ) if name not in UMGEBUNG:
                yield knoten.lineno, f"self.main.{name}"


def _spaete_importe(
    baum: ast.AST, paket: str, eigenes: str
) -> Iterator[tuple[int, str]]:
    """Eigene Dateien erst in einer Funktion zu laden geht nicht.

    Liegt inzwischen ein Update da, liefe sonst dessen Programmcode ohne Freigabe.
    """
    for funktion in ast.walk(baum):
        if isinstance(funktion, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            for knoten in ast.walk(funktion):
                if isinstance(knoten, ast.Import | ast.ImportFrom):
                    for ziel in _importiert(knoten, eigenes):
                        if ziel.startswith(f"{paket}."):
                            yield knoten.lineno, f"import {ziel} in einer Funktion"


def _importiert(knoten: ast.Import | ast.ImportFrom, eigenes: str) -> list[str]:
    """Vollständige Namen von allem, was diese Zeile importiert."""
    if isinstance(knoten, ast.Import):
        return [a.name for a in knoten.names]
    von = knoten.module or ""
    if knoten.level:
        teile = eigenes.split(".")
        oben = teile[: len(teile) - knoten.level + 1]
        von = ".".join((*oben, von)) if von else ".".join(oben)
    return [f"{von}.{a.name}" for a in knoten.names]


def _darf(ziel: str, paket: str) -> bool:
    if ziel.startswith(f"{GEMEINSAM}.pruefstand"):
        return False  # nur für Tests
    if any(ziel == p or ziel.startswith(f"{p}.") for p in (paket, GEMEINSAM)):
        return True
    anfang, _, rest = ziel.partition(".")
    return anfang in ERLAUBT and not (anfang == "asyncio" and rest in ASYNCIO)
