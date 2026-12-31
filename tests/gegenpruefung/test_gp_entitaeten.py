"""Gegenprüfung: Entitäten, Diagnose und Verwaltungsseite."""

from __future__ import annotations

import asyncio

from homeassistant.helpers import device_registry as dr

from custom_components.systempuls.const import DOMAIN
from custom_components.systempuls.diagnostics import async_get_config_entry_diagnostics


def _werte(hass, m, name, werte, **mehr):
    sub = m.entry.subentries[m.platz(name).key]
    hass.config_entries.async_update_subentry(
        m.entry, sub, data={**sub.data, "werte": werte}, **mehr
    )


async def test_ab_und_gleich_wieder_anwaehlen(hass, werkbank) -> None:
    werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    for warten in (0, 0.001, 0.02):
        _werte(hass, m, "eins", ["a"])
        await asyncio.sleep(warten)
        _werte(hass, m, "eins", ["a", "b"])
        await m.warten()
        await m.runde()
        assert m.wert("eins", "b") == "2"


async def test_ab_und_anwaehlen_unmittelbar(hass, werkbank) -> None:
    """Zwei Abgleiche direkt hintereinander, ohne Pause für Home Assistant."""
    werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    _werte(hass, m, "eins", ["a"])
    await m.main.abgleichen()
    _werte(hass, m, "eins", ["a", "b"])
    await m.main.abgleichen()
    await m.warten()
    await m.runde()
    assert m.wert("eins", "b") == "2"


async def test_modul_umbenennen(hass, werkbank) -> None:
    werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    key, block = m.platz("eins").key, m.platz("eins").block
    _werte(hass, m, "eins", ["a", "b"], title="Anders")
    await m.warten()
    alle = dr.async_entries_for_config_entry(dr.async_get(hass), m.entry.entry_id)
    geraet = next(g for g in alle if (DOMAIN, key) in g.identifiers)
    assert geraet.name == "Rechner Anders" and m.platz("eins").block is block
    assert m.wert("eins") == "1"


async def test_diagnose_mit_gleichen_titeln(hass, werkbank) -> None:
    werkbank.modul("eins")
    werkbank.modul("zwei")
    m = await werkbank.laden(hass, "eins", "zwei")
    for name in ("eins", "zwei"):
        _werte(hass, m, name, ["a", "b"], title="Gleich")
    await m.warten()
    diagnose = await async_get_config_entry_diagnostics(hass, m.entry)
    assert len(diagnose["module"]) == 2


async def test_diagnose_waehrend_entfernt_wird(hass, werkbank) -> None:
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    def lesen(self):
        return {"a": 1, "b": 2}
    def diagnose(self):
        time.sleep(0.2)
        return {}
MODUL = Test
""",
    )
    werkbank.modul("zwei")
    m = await werkbank.laden(hass, "eins", "zwei")
    lauf = hass.async_create_task(async_get_config_entry_diagnostics(hass, m.entry))
    await asyncio.sleep(0.05)
    hass.config_entries.async_remove_subentry(m.entry, m.platz("zwei").key)
    await lauf


async def test_viele_zyklen_ohne_leck(hass, werkbank) -> None:
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    async def starten(self):
        self.main.regelmaessig(2, lambda: None)
        self.main.dienst_anbieten("x", self.starten)
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
        zwei_messungen=True,
    )
    m = await werkbank.laden(hass, "eins")

    def stand():
        return (
            len(asyncio.all_tasks()),
            len(hass.data),
            sum(len(v) for v in hass.bus._listeners.values()),
            {k: len(v) for k, v in m.main.takte._hoerer.items()},
            len(m.main.abfrage._listeners),
            sum(not h.cancelled() for h in asyncio.get_running_loop()._scheduled),
        )

    async def zyklus():
        await m.main.neustarten(m.platz("eins"))
        await m.main.schalten(m.platz("eins"), an=False)
        await m.main.schalten(m.platz("eins"), an=True)
        await hass.config_entries.async_reload(m.entry.entry_id)
        await m.warten()

    await zyklus()
    vorher = stand()
    for _ in range(10):
        await zyklus()
    nachher = stand()
    assert nachher[:5] == vorher[:5]
    assert abs(nachher[5] - vorher[5]) <= 2
