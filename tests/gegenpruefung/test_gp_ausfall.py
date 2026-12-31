"""Gegenprüfung: Was ein schlechtes Modul bei anderen und beim Main anrichtet."""

from __future__ import annotations

import asyncio
import sys
import threading

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.systempuls.main import verwaltung
from custom_components.systempuls.main.ressourcen import im_faden


async def test_unbekannter_wert_mit_zahl_als_name(hass, werkbank) -> None:
    werkbank.modul(
        "kaputt",
        """
class Test(Modul):
    def lesen(self):
        return {"a": 1, "b": 2, 5: 3}
MODUL = Test
""",
    )
    werkbank.modul("gut")
    m = await werkbank.laden(hass, "gut", "kaputt")
    await m.runde()
    assert m.wert("gut") == "1"


JE = [{"key": "a", "je": "kern"}]


@pytest.mark.parametrize(
    "antwort", ["raise RuntimeError('x')", "raise ValueError('x')", "return 5"]
)
async def test_teile_verhindert_das_laden(hass, werkbank, antwort) -> None:
    werkbank.modul(
        "kaputt",
        f"""
class Test(Modul):
    @classmethod
    def teile(cls, wert):
        {antwort}
    def lesen(self):
        return {{"a": {{"0": 1}}}}
MODUL = Test
""",
        werte=JE,
        texte={"en": {"name": "Kaputt", "werte": {"a": "Kern {kern}"}}},
    )
    werkbank.modul("gut")
    if antwort == "return 5":  # erst mit einer Entität von früher fällt es auf
        m = await werkbank.laden(hass, "kaputt", "gut")
        await hass.config_entries.async_reload(m.entry.entry_id)
        assert m.entry.state is ConfigEntryState.LOADED
    else:
        await werkbank.laden(hass, ("kaputt", {"werte": ["a"]}), "gut")


@pytest.mark.parametrize("antwort", ["None", '{z: "neu" for z in ziele}'])
async def test_ziele_umziehen_verhindert_das_laden(hass, werkbank, antwort) -> None:
    """Keine Antwort, oder zwei alte Kennungen meinen heute dasselbe Gerät."""
    werkbank.modul(
        "eins",
        f"""
class Test(Modul):
    @classmethod
    def ziele_umziehen(cls, ziele):
        return {antwort}
    def lesen(self):
        return {{"a": 1, "b": 2}}
MODUL = Test
""",
        mehrfach=True,
        ziel={"feld": "ziel"},
    )
    await werkbank.laden(hass, ("eins", {"ziel": "x"}), ("eins", {"ziel": "y"}))


@pytest.mark.parametrize(
    "texte",
    [
        {"name": "Kaputt", "werte": {"a": "Kern {nr}"}},
        {"name": "Kaputt", "namen": ["a"], "werte": {"a": "A"}},
    ],
)
async def test_falsche_texte_kosten_andere_ihre_entitaeten(
    hass, werkbank, texte
) -> None:
    werkbank.modul(
        "kaputt",
        """
class Test(Modul):
    def lesen(self):
        return {"a": {"0": 1}}
MODUL = Test
""",
        werte=JE,
        texte={"en": texte},
    )
    werkbank.modul("gut")
    m = await werkbank.laden(hass, ("kaputt", {"werte": ["a"]}), "gut")
    assert hass.states.get("sensor.rechner_gut_a"), "gut hat keine Entitäten"
    assert m.wert("gut") == "1"


async def test_zeitpunkt_mit_einheit_haelt_andere_entitaeten_an(hass, werkbank) -> None:
    """Der Steckbrief gilt als richtig, die Entität wirft aber bei jeder Abfrage."""
    werkbank.modul(
        "kaputt",
        """
from datetime import UTC, datetime
class Test(Modul):
    def lesen(self):
        return {"a": datetime.now(UTC)}
MODUL = Test
""",
        werte=[{"key": "a", "klasse": "timestamp", "einheit": "s"}],
    )
    werkbank.modul(
        "gut",
        """
class Test(Modul):
    def lesen(self):
        S.nr += 1
        return {"a": S.nr, "b": 2}
MODUL = Test
""",
    )
    werkbank.S.nr = 0
    m = await werkbank.laden(hass, ("kaputt", {"werte": ["a"]}), "gut")
    await m.runde()
    await m.runde()
    assert m.wert("gut") == str(werkbank.S.nr)


async def test_kaputte_fremde_datei_verhindert_das_laden(hass, werkbank) -> None:
    """Nicht einmal angedockt und nicht freigegeben, nur vorhanden."""
    ordner = werkbank.modul("kaputt")
    werkbank.modul("gut")
    werkbank.schreiben(ordner / "modul.json", "[" * 200_000)
    m = await werkbank.laden(hass, "gut", freigeben=False, optionen={})
    assert m.main.verzeichnis.arten


async def test_sehr_tief_verschachtelter_programmcode(hass, werkbank) -> None:
    ordner = werkbank.modul("kaputt")
    werkbank.modul("gut")
    werkbank.schreiben(ordner / "daten.py", "x = " + "-" * 200_000 + "1")
    m = await werkbank.laden(hass, "gut")
    assert m.wert("gut") == "1"


async def test_sys_exit_beendet_home_assistant(hass) -> None:
    """SystemExit in einer Aufgabe hält die Ereignisschleife an. Es muss umgewandelt werden."""
    try:
        await im_faden(hass, "exit", object(), sys.exit, 1)
    except BaseException as fehler:  # noqa: BLE001
        assert isinstance(fehler, Exception), type(fehler)


async def test_haengende_diagnose_sammelt_keine_faeden(
    hass, werkbank, monkeypatch
) -> None:
    monkeypatch.setattr(verwaltung, "SELBSTTEST", 0.05)
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    def lesen(self):
        return {"a": 1, "b": 2}
    def diagnose(self):
        S.log.append("sieht nach")
        S.weiter.wait(10)
        return {}
MODUL = Test
""",
    )
    werkbank.S.weiter = threading.Event()
    m = await werkbank.laden(hass, "eins")
    for _ in range(5):
        with pytest.raises(Exception):  # noqa: B017
            await m.main.diagnose(m.platz("eins"))
    anzahl = werkbank.S.log.count("sieht nach")
    werkbank.S.weiter.set()
    await asyncio.sleep(0.05)
    assert anzahl == 1


async def test_haengendes_teile_haelt_den_start_auf(
    hass, werkbank, monkeypatch
) -> None:
    """START_WARTEN soll Home Assistant schützen, danach wartet aber noch teile()."""
    monkeypatch.setattr(verwaltung, "START_WARTEN", 0.1)
    monkeypatch.setattr("custom_components.systempuls.main.verzeichnis.NACHFRAGEN", 1)
    for name in ("eins", "zwei"):
        werkbank.modul(
            name,
            """
class Test(Modul):
    @classmethod
    def teile(cls, wert):
        S.weiter.wait(10)
        return {0}
    def lesen(self):
        return {"a": {"0": 1}}
MODUL = Test
""",
            werte=JE,
            texte={"en": {"name": name.capitalize(), "werte": {"a": "Kern {kern}"}}},
        )
    werkbank.S.weiter = threading.Event()
    beginn = asyncio.get_running_loop().time()
    await werkbank.laden(hass, ("eins", {"werte": ["a"]}), ("zwei", {"werte": ["a"]}))
    dauer = asyncio.get_running_loop().time() - beginn
    werkbank.S.weiter.set()
    assert dauer < 1.5
