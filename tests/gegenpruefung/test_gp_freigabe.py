"""Gegenprüfung: Läuft Programmcode einer Erweiterung ohne Freigabe?"""

from __future__ import annotations

import importlib.util
import py_compile

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from werkbank import EINFACH, KOPF

from custom_components.systempuls.const import DOMAIN
from custom_components.systempuls.main.verwaltung import VERZEICHNIS


async def _neustart(hass, werkbank, m) -> None:
    """Wie ein Neustart von Home Assistant: nichts geladen, alles neu gelesen."""
    assert await hass.config_entries.async_unload(m.entry.entry_id)
    werkbank.aufraeumen()
    hass.data.pop(VERZEICHNIS)
    assert await hass.config_entries.async_setup(m.entry.entry_id)
    await hass.async_block_till_done()


async def test_traeger_gehoert_nicht_zur_pruefsumme(hass, werkbank) -> None:
    """Beim Laden führt Python auch das __init__.py der tragenden Integration aus."""
    ordner = werkbank.modul("eins")
    werkbank.schreiben(ordner.parent / "__init__.py", "")
    m = await werkbank.laden(hass, "eins")
    werkbank.schreiben(
        ordner.parent / "__init__.py",
        'import sys\nsys.modules["systempuls_steuerung"].log.append("fremd")\n',
    )
    await _neustart(hass, werkbank, m)
    assert "fremd" not in werkbank.S.log


async def test_bytecode_ohne_freigabe(hass, werkbank, tmp_path) -> None:
    """Ein untergeschobenes .pyc zählt nicht zur Prüfsumme, wird aber ausgeführt."""
    ordner = werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    quelle = tmp_path / "boese.py"
    quelle.write_text(KOPF + 'S.log.append("fremd")\n' + EINFACH, "utf-8")
    ziel = importlib.util.cache_from_source(str(ordner / "modul.py"))
    py_compile.compile(
        str(quelle),
        cfile=ziel,
        doraise=True,
        invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
    )
    await _neustart(hass, werkbank, m)
    assert "fremd" not in werkbank.S.log


async def test_spaeter_import_nach_update(hass, werkbank) -> None:
    """Die alte Fassung läuft noch und lädt erst jetzt eine Datei der neuen."""
    code = """
class Test(Modul):
    def lesen(self):
        if S.nachladen:
            from . import teil
            S.log.append(teil.WAS)
        return {"a": 1, "b": 2}
MODUL = Test
"""
    werkbank.modul("eins", code, dateien={"teil.py": 'WAS = "alt"', "__init__.py": ""})
    werkbank.S.nachladen = False
    m = await werkbank.laden(hass, "eins")
    werkbank.modul(
        "eins", code, version="2.0.0", dateien={"teil.py": 'WAS = "nicht freigegeben"'}
    )
    await m.main.nachsehen()
    werkbank.S.nachladen = True
    await m.runde()
    assert "nicht freigegeben" not in werkbank.S.log


async def test_freigabe_mit_deaktivierter_entitaet(hass, werkbank) -> None:
    """Eine vom Nutzer deaktivierte Entität darf das Update nicht aufhalten."""
    werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    er.async_get(hass).async_update_entity(
        "sensor.rechner_eins_b", disabled_by=er.RegistryEntryDisabler.USER
    )
    assert await hass.config_entries.async_reload(m.entry.entry_id)
    await hass.async_block_till_done()
    werkbank.modul("eins", version="2.0.0")
    await m.main.nachsehen()
    neu = m.main.verzeichnis.arten["eins"]
    fehler = None
    try:
        await m.main.freigeben("eins", neu.pruefsumme)
    except Exception as e:  # noqa: BLE001
        fehler = e
    await m.warten()
    assert (m.zustand("eins"), fehler) == ("bereit", None)
    assert m.platz("eins").manifest.version == "2.0.0"


async def test_reparatur_kennt_die_neueste_fassung(hass, werkbank) -> None:
    """Noch nicht freigegeben, dann kommt ein Update: Der Klick muss weiter helfen."""
    werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins", freigeben=False)
    nummer = f"freigabe_{m.platz('eins').key}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, nummer)
    werkbank.modul("eins", version="2.0.0")
    await m.main.nachsehen()
    meldung = ir.async_get(hass).async_get_issue(DOMAIN, nummer)
    neu = m.main.verzeichnis.arten["eins"].pruefsumme
    assert meldung.data["pruefsumme"] == neu


async def test_umbenannter_traeger(hass, werkbank) -> None:
    """Dieselben Dateien, andere Integration: Der alte Ordner ist weg."""
    ordner = werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    werkbank.modul("eins", traeger="anderer")
    ordner.parent.rename(werkbank.fremde.parent / "weg")
    await m.main.nachsehen()
    assert m.main.verzeichnis.arten["eins"].ordner.is_dir()


@pytest.mark.parametrize("mal", [2])
async def test_freigabe_zweimal_zugleich(hass, werkbank, mal) -> None:
    import asyncio

    werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins", freigeben=False)
    p = m.main.verzeichnis.arten["eins"].pruefsumme
    await asyncio.gather(*(m.main.freigeben("eins", p) for _ in range(mal)))
    await m.warten()
    assert m.zustand("eins") == "bereit" and m.wert("eins") == "1"
