"""Aufwand der alten und der neuen Fassung im Vergleich, auf demselben nachgestellten Rechner.

    python tests_extern/messung.py <Projektordner von 0.3.9>

Gemessen wird Rechenzeit des Prozesses, nicht vergangene Zeit. So stört es weniger, wenn
nebenher etwas anderes läuft. Jede Messung läuft fünfmal, abwechselnd alt und neu.
"""

from __future__ import annotations

import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent.parent
RUNDEN = 300
TEST = """
import gc, json, logging, os, threading, time, tracemalloc
from pathlib import Path


async def test_messung(hass, rechner):
    m = ["ram", "cpu", "temperatur", "datentraeger", "netzwerk", "laufzeit"]
    flows = hass.config_entries.flow
    f = await flows.async_init("systempuls", context={"source": "user"})
    a = time.process_time()
    f = await flows.async_configure(f["flow_id"], {"name": "R", "intervall": 30, "module": m})
    await hass.async_block_till_done()
    einrichten = time.process_time() - a
    entry = f["result"]
    a = time.process_time()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    laden = time.process_time() - a
    k = getattr(entry.runtime_data, "abfrage", entry.runtime_data)
    echt, anzahl = threading.Thread.start, [0]
    def start(self):
        anzahl[0] += 1
        return echt(self)
    threading.Thread.start = start
    for _ in range(20):
        await k.async_refresh()
    anzahl[0] = 0
    a, uhr = time.process_time(), time.perf_counter()
    for _ in range(RUNDEN):
        await k.async_refresh()
    abfrage, dauer = time.process_time() - a, time.perf_counter() - uhr
    faeden = anzahl[0] / RUNDEN
    threading.Thread.start = echt
    logging.disable()  # sonst sammelt das Testwerkzeug die Zeilen und zählt sie mit
    gc.collect(); tracemalloc.start(); vorher = tracemalloc.get_traced_memory()[0]
    for _ in range(100):
        await k.async_refresh()
    gc.collect(); wuchs = tracemalloc.get_traced_memory()[0] - vorher; tracemalloc.stop()
    aendern = []
    sub = next(s for s in entry.subentries.values() if s.subentry_type == "ram")
    for werte in (["gesamt"], ["gesamt", "belegt"]) * 5:
        a = time.process_time()
        hass.config_entries.async_update_subentry(entry, sub, data={"werte": werte})
        await hass.async_block_till_done(wait_background_tasks=True)
        aendern.append(time.process_time() - a)
    Path(os.environ["ERGEBNIS"]).write_text(json.dumps({
        "einrichten_ms": einrichten * 1000, "neu_laden_ms": laden * 1000,
        "abfrage_ms": abfrage / RUNDEN * 1000, "abfrage_dauer_ms": dauer / RUNDEN * 1000,
        "faeden_je_abfrage": faeden, "speicher_wuchs_kb": wuchs / 1024,
        "haken_aendern_ms": sum(aendern) / len(aendern) * 1000}))
""".replace("RUNDEN", str(RUNDEN))


def lauf(projekt: Path) -> dict[str, float]:
    with tempfile.TemporaryDirectory() as t:
        ordner = Path(t)
        for name in (
            "custom_components",
            "tests/conftest.py",
            "tests/werkbank.py",
            "pytest.ini",
        ):
            if (projekt / name).is_dir():
                shutil.copytree(projekt / name, ordner / name)
            elif (projekt / name).exists():
                (ordner / name).parent.mkdir(exist_ok=True)
                shutil.copy(projekt / name, ordner / name)
        (ordner / "tests/test_messung.py").write_text(TEST, "utf-8")
        ziel = ordner / "ergebnis.json"
        aufruf = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-W",
            "ignore",
            "tests/test_messung.py",
        ]
        aus = subprocess.run(
            aufruf,
            cwd=ordner,
            env={**os.environ, "ERGEBNIS": str(ziel)},
            capture_output=True,
            text=True,
            check=False,
        )
        if not ziel.exists():
            sys.exit(aus.stdout[-3000:])
        return json.loads(ziel.read_text())


def groesse(projekt: Path) -> dict[str, float]:
    ordner = projekt / "custom_components/systempuls"
    dateien = [
        f for f in ordner.rglob("*") if f.is_file() and "__pycache__" not in f.parts
    ]
    py = [f for f in dateien if f.suffix == ".py"]
    return {
        "python_dateien": len(py),
        "python_zeilen": sum(len(f.read_text("utf-8").splitlines()) for f in py),
        "ordner_mb": sum(f.stat().st_size for f in dateien) / 1024**2,
    }


def main() -> None:
    projekte = {"0.3.9": Path(sys.argv[1]).resolve(), "0.4.0": HIER}
    alle: dict[str, list[dict[str, float]]] = {n: [] for n in projekte}
    for _ in range(5):
        for name, projekt in projekte.items():
            alle[name].append(lauf(projekt))
    print(f"{'':22}{'0.3.9':>10}{'0.4.0':>10}   (Median aus 5, kleinster bis größter)")
    for was in alle["0.3.9"][0]:
        werte = {n: sorted(e[was] for e in alle[n]) for n in projekte}
        spanne = "  ".join(f"{w[0]:.2f}–{w[-1]:.2f}" for w in werte.values())
        mitte = "".join(f"{statistics.median(w):10.2f}" for w in werte.values())
        print(f"{was:22}{mitte}   {spanne}")
    alt, neu = (groesse(p) for p in projekte.values())
    for was in alt:
        print(f"{was:22}{alt[was]:10.1f}{neu[was]:10.1f}")


if __name__ == "__main__":
    main()
