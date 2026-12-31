"""Was der Main nicht glaubt: falsche Einstellungen und falsche Antworten eines Moduls."""

from __future__ import annotations

from types import MappingProxyType

import pytest
from homeassistant.config_entries import ConfigSubentry
from homeassistant.helpers import entity_registry as er

from custom_components.systempuls.const import DOMAIN

EINSTELLUNGEN = [
    {"key": "schwelle", "art": "zahl", "vorgabe": 80, "min": 1, "max": 100},
    {"key": "name", "art": "text", "vorgabe": "x"},
    {"key": "laut", "art": "schalter", "vorgabe": False},
    {"key": "farbe", "art": "auswahl", "vorgabe": "rot", "optionen": ["rot", "blau"]},
]
MIT_EINSTELLUNGEN = """
class Test(Modul):
    async def starten(self):
        S.log.append(("startet", dict(self.einstellungen)))
    async def konfigurieren(self, einstellungen):
        S.log.append(("konfiguriert", dict(einstellungen)))
        return S.im_betrieb
    def lesen(self):
        return {"a": self.einstellungen["schwelle"], "b": 2}
MODUL = Test
"""


@pytest.mark.pflicht(6)
@pytest.mark.parametrize(
    "falsch",
    [
        {"schwelle": "viel"},
        {"schwelle": 0},
        {"schwelle": 101},
        {"schwelle": True},
        {"schwelle": None},
        {"name": 5},
        {"laut": "ja"},
        {"farbe": "grün"},
        {"farbe": ["rot"]},
    ],
)
async def test_fehlerhafte_einstellung(hass, werkbank, falsch) -> None:
    """Das Modul startet nicht und sagt warum. Nach der Korrektur läuft es von selbst los."""
    werkbank.modul("eins", MIT_EINSTELLUNGEN, einstellungen=EINSTELLUNGEN)
    werkbank.modul("gut")
    m = await werkbank.laden(hass, ("eins", falsch), "gut")
    assert m.zustand("eins") == "nicht_eingerichtet einstellung"
    assert next(iter(falsch)) in m.platz("eins").grund.werte[0]
    assert werkbank.S.log == ["gut startet", "gut liest"]
    sub = m.entry.subentries[m.platz("eins").key]
    hass.config_entries.async_update_subentry(m.entry, sub, data={"werte": ["a"]})
    await m.warten()
    vorgaben = {e["key"]: e["vorgabe"] for e in EINSTELLUNGEN}
    assert m.zustand("eins") == "bereit" and m.wert("eins") == "80"
    assert ("startet", vorgaben) in werkbank.S.log


@pytest.mark.pflicht(6)
@pytest.mark.parametrize("im_betrieb", [True, False, None, "ja"])
async def test_einstellung_im_betrieb_aendern(hass, werkbank, im_betrieb) -> None:
    """Übernimmt das Modul sie selbst, läuft es durch. Sonst startet nur dieses eine neu."""
    werkbank.modul("eins", MIT_EINSTELLUNGEN, einstellungen=EINSTELLUNGEN)
    werkbank.modul("zwei")
    werkbank.S.im_betrieb = im_betrieb
    m = await werkbank.laden(hass, "eins", "zwei")
    eins, zwei = m.platz("eins").block, m.platz("zwei").block
    sub = m.entry.subentries[m.platz("eins").key]
    daten = {**sub.data, "schwelle": 42}
    hass.config_entries.async_update_subentry(m.entry, sub, data=daten)
    await m.warten()
    assert (m.platz("eins").block is eins) is (im_betrieb is True)
    assert m.platz("zwei").block is zwei
    assert m.platz("eins").block.einstellungen["schwelle"] == 42
    await m.runde()
    assert m.wert("eins") == "42"


@pytest.mark.pflicht(6)
@pytest.mark.parametrize(
    "daten", [{}, {"werte": None}, {"werte": "a"}, {"werte": ["weg"]}]
)
async def test_kaputter_untereintrag(hass, werkbank, daten) -> None:
    """Von Hand verpfuschte Angaben legen weder dieses Modul noch andere lahm."""
    werkbank.modul("eins")
    werkbank.modul("gut")
    m = await werkbank.laden(hass, "gut")
    sub = ConfigSubentry(
        data=MappingProxyType(daten),
        subentry_type="eins",
        title="Eins",
        unique_id="eins",
    )
    hass.config_entries.async_add_subentry(m.entry, sub)
    await m.warten()
    assert m.zustand("eins") == m.zustand("gut") == "bereit"
    assert hass.states.get("sensor.rechner_eins_a") is None


@pytest.mark.pflicht(6)
async def test_ziel_fehlt(hass, werkbank) -> None:
    werkbank.modul("eins", mehrfach=True, ziel={"feld": "ziel"})
    m = await werkbank.laden(hass, "eins")
    assert m.zustand("eins") == "nicht_eingerichtet einstellung"
    assert m.platz("eins").grund.werte == ("ziel",)


WERTE = [
    {"key": "a", "einheit": "%"},
    {"key": "text", "statistik": "keine"},
    {"key": "zeit", "klasse": "timestamp", "statistik": "keine"},
    {"key": "an", "binaer": True},
    {"key": "je", "je": "kern"},
]


@pytest.mark.pflicht(15)
@pytest.mark.parametrize(
    ("liefert", "falsch"),
    [
        ("{'a': 'viel'}", "a"),
        ("{'a': float('nan')}", "a"),
        ("{'a': float('inf')}", "a"),
        ("{'a': True}", "a"),
        ("{'a': [1]}", "a"),
        ("{'text': 'x' * 300}", "text"),
        ("{'text': {}}", "text"),
        ("{'zeit': 123}", "zeit"),
        ("{'zeit': __import__('datetime').datetime(2026, 1, 1)}", "zeit"),
        ("{'an': 1}", "an"),
        ("{'je': 5}", "je"),
        ("{'je': {0: 'x'}}", "je"),
        ("{'fremd': 1}", "fremd"),
    ],
)
async def test_ungueltiger_wert(hass, werkbank, caplog, liefert, falsch) -> None:
    """Der falsche Wert fehlt, die richtigen kommen an, und im Log steht kein Absturz."""
    liefert = liefert.replace("__import__('datetime')", "S.datetime")
    werkbank.modul(
        "eins",
        f"""
class Test(Modul):
    def lesen(self):
        return {{"a": 1, "text": "gut"}} | {liefert}
MODUL = Test
""",
        werte=WERTE,
    )
    import datetime

    werkbank.S.datetime = datetime
    alle = {"werte": [w["key"] for w in WERTE]}
    m = await werkbank.laden(hass, ("eins", alle))
    assert m.zustand("eins") == "eingeschraenkt ungueltig"
    assert m.platz("eins").grund.werte == (falsch,)
    zustand = hass.states.get(f"sensor.rechner_eins_{falsch}")
    assert zustand is None or zustand.state == "unavailable"
    if falsch != "a":
        assert m.wert("eins") == "1"
    if falsch != "text":
        assert m.wert("eins", "text") == "gut"
    assert "Traceback" not in caplog.text


@pytest.mark.pflicht(15)
@pytest.mark.parametrize(
    "code",
    [
        "def lesen(self): return None",
        "def lesen(self): return [1, 2]",
        "async def daten_abfragen(self): return 'x'",
        "def daten_abfragen(self): return {}",
        "def lesen(self): return {'a': 1}\n    def daten_bereitstellen(self, g): return g",
        "def lesen(self): return {'a': 1}\n    def daten_bereitstellen(self, g): return None",
        "def lesen(self): return {'a': 1}\n    def daten_bereitstellen(self): return Daten({})",
    ],
)
async def test_ungueltige_antwort(hass, werkbank, code) -> None:
    """Hält sich ein Modul nicht an den Vertrag, ist das ein Programmfehler dieses Moduls."""
    werkbank.modul("eins", f"class Test(Modul):\n    {code}\nMODUL = Test")
    werkbank.modul("gut")
    m = await werkbank.laden(hass, "eins", "gut")
    assert m.zustand("eins") == "gestoert programmfehler"
    assert m.zustand("gut") == "bereit" and m.wert("gut") == "1"


@pytest.mark.pflicht(15)
@pytest.mark.parametrize(
    "modul", ["MODUL = 5", "MODUL = str", "x = 1", "MODUL = Modul()"]
)
async def test_keine_modulklasse(hass, werkbank, modul) -> None:
    werkbank.modul("eins", modul)
    m = await werkbank.laden(hass, "eins")
    assert m.zustand("eins") == "gestoert laden"


@pytest.mark.pflicht(15)
async def test_attribute(hass, werkbank) -> None:
    """Angekündigte Attribute kommen an, andere nicht. Gleichnamige Werte liefert der Main."""
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    def lesen(self):
        return {"a": 1, "b": 2}
    def daten_bereitstellen(self, gemessen):
        return Daten(gemessen, {"a": {"seit": "gestern", "fremd": 1, "kaputt": object()}})
MODUL = Test
""",
        werte=[{"key": "a", "attribute": ["seit", "b", "kaputt"]}, {"key": "b"}],
    )
    m = await werkbank.laden(hass, "eins")
    attribute = hass.states.get("sensor.rechner_eins_a").attributes
    assert attribute["seit"] == "gestern" and attribute["b"] == 2
    assert "fremd" not in attribute and "kaputt" not in attribute
    assert m.zustand("eins") == "eingeschraenkt ungueltig"
    assert set(m.platz("eins").grund.werte[0].split(", ")) == {"a.fremd", "a.kaputt"}


async def test_werte_fehlen_erst_nach_zwei_runden(hass, werkbank) -> None:
    """Raten gibt es erst ab der zweiten Messung. Das ist noch keine Störung."""
    werkbank.modul(
        "eins",
        "class T(Modul):\n def lesen(self): return dict(S.werte)\nMODUL = T",
    )
    werkbank.S.werte = {"a": 1}
    m = await werkbank.laden(hass, "eins")
    assert m.zustand("eins") == "bereit"
    await m.runde()
    assert m.zustand("eins") == "eingeschraenkt werte_fehlen"
    assert m.platz("eins").grund.werte == ("b",)
    werkbank.S.werte = {}
    await m.runde()
    await m.runde()
    assert m.zustand("eins") == "gestoert keine_werte"
    werkbank.S.werte = {"a": 1, "b": 2}
    await m.runde()
    assert m.zustand("eins") == "bereit"


async def test_eindeutige_nummern_bleiben(hass, werkbank) -> None:
    """Aufbau der eindeutigen IDs wie seit jeher: Untereintrag, Wert, Teil."""
    werkbank.modul(
        "eins",
        "class T(Modul):\n def lesen(self): return {'a': 1, 'je': {0: 5, 1: None}}\nMODUL = T",
        werte=[{"key": "a"}, {"key": "je", "je": "kern"}],
        texte={
            "en": {"name": "Eins", "werte": {"a": "A"}, "namen": {"je": "Kern {kern}"}}
        },
    )
    m = await werkbank.laden(hass, ("eins", {"werte": ["a", "je"]}))
    registry = er.async_get(hass)
    alle = er.async_entries_for_config_entry(registry, m.entry.entry_id)
    assert {e.unique_id: e.entity_id for e in alle} == {
        "unter0eins-a": "sensor.rechner_eins_a",
        "unter0eins-je-0": "sensor.rechner_eins_kern_0",
        "unter0eins-je-1": "sensor.rechner_eins_kern_1",
    }
    assert {e.platform for e in alle} == {DOMAIN}
