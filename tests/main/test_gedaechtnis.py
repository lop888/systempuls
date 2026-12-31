"""Die Speicherdatei: wer was behält und was beim Umstieg von 0.3.9 daraus wird."""

from __future__ import annotations

import pytest

from custom_components.systempuls.const import DOMAIN

MERKT = """
class Test(Modul):
    async def starten(self):
        S.log.append(dict(self.main.gespeichert))
        self.stand = {**self.main.gespeichert.get("merk", {}), "x": 1}
        self.main.sichern(lambda: {"merk": self.stand}, 300)
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
"""


@pytest.mark.pflicht(18)
@pytest.mark.parametrize("mehrfach", [False, True])
async def test_gespeichertes_uebersteht_neuladen(
    hass, werkbank, hass_storage, mehrfach
) -> None:
    """Auch was noch auf sein Speichern wartet, geht beim Entladen nicht verloren."""
    mehr = {"mehrfach": True, "ziel": {"feld": "ziel"}} if mehrfach else {}
    werkbank.modul("eins", MERKT, speicher=["merk"], **mehr)
    m = await werkbank.laden(hass, ("eins", {"ziel": "z"}) if mehrfach else "eins")
    assert await hass.config_entries.async_reload(m.entry.entry_id)
    await hass.async_block_till_done()
    assert werkbank.S.log == [{}, {"merk": {"x": 1}}]
    inhalt = {"z": {"x": 1}} if mehrfach else {"x": 1}
    assert hass_storage[f"{DOMAIN}.{m.entry.entry_id}"]["data"] == {"merk": inhalt}


@pytest.mark.pflicht(18)
async def test_nur_verwaistes_wird_vergessen(hass, werkbank, hass_storage) -> None:
    """Reste eines nicht angedockten Moduls gehen, Unbekanntes bleibt stehen."""
    werkbank.modul("eins", MERKT, speicher=["merk"])
    werkbank.modul("weg", speicher=["alt"])
    werkbank.modul("aus", speicher=["ruht"])
    hass_storage[f"{DOMAIN}.nr"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"{DOMAIN}.nr",
        "data": {"merk": {"y": 2}, "alt": True, "ruht": 5, "unbekannt": 7},
    }
    m = await werkbank.laden(
        hass, "eins", "aus", entry_id="nr", optionen={"deaktiviert": ["unter1aus"]}
    )
    assert werkbank.S.log == [{"merk": {"y": 2}}]
    assert m.zustand("aus") == "deaktiviert"
    assert await hass.config_entries.async_unload("nr")
    assert hass_storage[f"{DOMAIN}.nr"]["data"] == {
        "merk": {"y": 2, "x": 1},
        "ruht": 5,
        "unbekannt": 7,
    }
