"""Gegenprüfung: die Speicherdatei."""

from __future__ import annotations

from contextlib import suppress

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.systempuls.const import DOMAIN

SICHERT = """
class Test(Modul):
    async def starten(self):
        S.log.append((self.ziel, dict(self.main.gespeichert)))
        self.main.sichern(self.stand, 1)
    def stand(self):
        return {S.schluessel[self.main.modul]: self.ziel or "gut"}
    async def stoppen(self):
        await self.main.sofort_sichern(self.stand())
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
"""
SCHLECHT = """
class Test(Modul):
    async def starten(self):
        self.main.sichern(self.stand, 1)
    def stand(self):
        S.log.append("gefragt")
        INHALT
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
"""
FEHLER = ["raise KeyError('x')", "return None", "return {'schlecht': S}"]


async def test_neues_ziel_bekommt_nicht_den_stand_des_alten(hass, werkbank) -> None:
    werkbank.modul(
        "eins",
        SICHERT,
        mehrfach=True,
        speicher=["merk"],
        ziel={"feld": "ziel", "aenderbar": True},
    )
    werkbank.S.schluessel = {"eins": "merk"}
    m = await werkbank.laden(hass, ("eins", {"ziel": "alt"}))
    sub = m.entry.subentries[m.platz("eins").key]
    werkbank.S.log.clear()
    hass.config_entries.async_update_subentry(
        m.entry, sub, data={**sub.data, "ziel": "neu"}, unique_id="eins:neu"
    )
    await m.warten()
    assert werkbank.S.log == [("neu", {})]  # sonst steht hier der Stand von „alt“


@pytest.mark.parametrize("inhalt", FEHLER)
async def test_fremder_fehler_verhindert_speichern(
    hass, werkbank, hass_storage, inhalt
) -> None:
    werkbank.modul(
        "schlecht", SCHLECHT.replace("INHALT", inhalt), speicher=["schlecht"]
    )
    werkbank.modul("gut", SICHERT, speicher=["merk"])
    werkbank.S.schluessel = {"gut": "merk"}
    m = await werkbank.laden(hass, "schlecht", "gut")
    await m.wecker(2)
    await m.warten()
    daten = hass_storage.get(f"{DOMAIN}.{m.entry.entry_id}", {}).get("data", {})
    assert daten.get("merk") == "gut"


@pytest.mark.parametrize("inhalt", FEHLER[:2])
async def test_fehler_beim_sichern_verhindert_das_entladen(
    hass, werkbank, inhalt
) -> None:
    werkbank.modul(
        "schlecht", SCHLECHT.replace("INHALT", inhalt), speicher=["schlecht"]
    )
    werkbank.modul("gut")
    m = await werkbank.laden(hass, "schlecht", "gut")
    await hass.config_entries.async_unload(m.entry.entry_id)
    assert m.entry.state is ConfigEntryState.NOT_LOADED


async def test_nicht_speicherbares_beim_entladen(hass, werkbank, hass_storage) -> None:
    werkbank.modul(
        "schlecht", SCHLECHT.replace("INHALT", FEHLER[2]), speicher=["schlecht"]
    )
    werkbank.modul("gut", SICHERT, speicher=["merk"])
    werkbank.S.schluessel = {"gut": "merk"}
    m = await werkbank.laden(hass, "schlecht", "gut")
    await hass.config_entries.async_unload(m.entry.entry_id)
    await hass.async_block_till_done()
    daten = hass_storage.get(f"{DOMAIN}.{m.entry.entry_id}", {}).get("data", {})
    assert daten.get("merk") == "gut"


async def test_zweites_fenster_dockt_einfaches_modul_doppelt_an(hass, werkbank) -> None:
    """Nicht mehrfach andockbar, zwei offene Dialoge, zwei verschiedene Ziele."""
    from custom_components.systempuls.main.fenster import Anzeige, _texte

    werkbank.modul(
        "eins",
        """
class Test(Modul):
    @classmethod
    def ziele(cls):
        return {"x": Ziel(name="X"), "y": Ziel(name="Y")}
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
        ziel={"feld": "ziel"},
        speicher=["merk"],
    )
    m = await werkbank.laden(hass)
    anzeige = Anzeige(m.main, await _texte(hass, "de"), "de")
    art = m.main.verzeichnis.arten["eins"]
    for ziel in ("x", "y"):
        eingabe = {"ziel": ziel, "werte": ["a"], "einstellungen": {}}
        with suppress(Exception):  # so wäre es richtig
            await anzeige.speichern(art, None, eingabe)
    await m.warten()
    assert len(m.main.plaetze) == 1
