"""Module reden nur über den Main: Messwerte, Ereignisse und Dienste."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.systempuls.main import kommunikation, platz

GEBER = """
class Geber(Modul):
    async def starten(self):
        self.main.dienst_anbieten("rechne", self.rechne)
        S.geber = self
    async def rechne(self, x=0):
        if x == "kaputt":
            raise RuntimeError("verrechnet")
        if x == "weg":
            raise OSError("Platte weg")
        if x == "langsam":
            await asyncio.sleep(60)
        return x * 2
    def lesen(self):
        S.log.append("geber liest")
        return {"a": S.a, "b": 2}
MODUL = Geber
"""
NEHMER = """
class Nehmer(Modul):
    async def starten(self):
        S.nehmer = self
        self.summe = 0
    async def daten_empfangen(self, lieferung):
        S.log.append(("bekommt", lieferung.von, lieferung.ziel, dict(lieferung.werte)))
        self.summe = lieferung.werte.get("a", 0) + 100
    async def ereignis_empfangen(self, von, name, daten):
        S.log.append(("hört", von, name, dict(daten)))
    def lesen(self):
        S.log.append("nehmer liest")
        return {"a": self.summe, "b": 0}
MODUL = Nehmer
"""
WILL = {"geber": {"werte": ["a"], "ereignisse": ["alarm"], "pflicht": False}}


@pytest.fixture
def beide(werkbank):
    werkbank.modul("geber", GEBER)
    werkbank.modul("nehmer", NEHMER, abhaengigkeiten=WILL)
    werkbank.S.a = 1
    return werkbank


@pytest.mark.pflicht(20)
async def test_messwerte_kommen_in_derselben_runde_an(hass, beide) -> None:
    """Zuerst misst der Geber, dann bekommt der Nehmer die Werte, dann ist er selbst dran."""
    m = await beide.laden(hass, "nehmer", "geber")
    beide.S.a, beide.S.log[:] = 7, []
    await m.runde()
    assert beide.S.log == [
        "geber liest",
        ("bekommt", "geber", None, {"a": 7}),  # nur, was in modul.json steht
        "nehmer liest",
    ]
    assert m.wert("nehmer") == "107"


@pytest.mark.pflicht(14)
async def test_ereignisse_warten_auf_einen_ausgefallenen_empfaenger(
    hass, beide
) -> None:
    m = await beide.laden(hass, "nehmer", "geber")
    nehmer = m.platz("nehmer")
    await m.main._stoppen(nehmer)  # wie mitten in einem Ausfall
    beide.S.log.clear()
    for nr in range(platz.EREIGNISSE + 5):
        beide.S.geber.main.ereignis_melden("alarm", nr=nr)
        beide.S.geber.main.ereignis_melden("anderes", nr=nr)  # will er nicht hören
    await m.runde()
    assert beide.S.log == ["geber liest"]  # Der Geber läuft unbeeindruckt weiter
    assert len(nehmer.fach.ereignisse) == platz.EREIGNISSE
    beide.S.log.clear()
    await m.main.neustarten(nehmer)
    gehoert = [e[3]["nr"] for e in beide.S.log if e[0] == "hört"]
    assert gehoert == list(
        range(5, platz.EREIGNISSE + 5)
    )  # die neuesten, in Reihenfolge
    assert sum(e[0] == "bekommt" for e in beide.S.log) == 1  # nur die letzte Lieferung


@pytest.mark.pflicht(14)
async def test_deaktiviertes_modul_sammelt_keine_post(hass, beide) -> None:
    m = await beide.laden(hass, "nehmer", "geber")
    nehmer = m.platz("nehmer")
    await m.main.schalten(nehmer, an=False)
    beide.S.geber.main.ereignis_melden("alarm")
    await m.runde()
    assert not nehmer.fach.ereignisse and not nehmer.fach.lieferungen
    beide.S.log.clear()
    await m.main.schalten(nehmer, an=True)
    assert not any(e[0] == "hört" for e in beide.S.log)


@pytest.mark.pflicht(14)
async def test_fehler_beim_annehmen(hass, beide, caplog) -> None:
    """Verrechnet sich der Empfänger, merkt der Absender nichts davon."""
    beide.modul(
        "nehmer",
        NEHMER.replace(
            "self.summe = lief", "raise RuntimeError('x')\n        self.x = lief"
        ),
        abhaengigkeiten=WILL,
    )
    m = await beide.laden(hass, "nehmer", "geber")
    await m.runde()
    assert m.zustand("geber") == "bereit"
    assert m.zustand("nehmer") == "eingeschraenkt programmfehler"
    assert caplog.text.count("Programmfehler im Modul nehmer") == 1


@pytest.mark.pflicht(12)
async def test_dienst(hass, beide, monkeypatch) -> None:
    monkeypatch.setattr(kommunikation, "ZEITLIMIT", 0.05)
    from custom_components.systempuls.gemeinsam import NichtErreichbar

    m = await beide.laden(hass, "nehmer", "geber")
    rufen = beide.S.nehmer.main.dienst_rufen
    assert await rufen("geber", "rechne", x=21) == 42
    with pytest.raises(OSError, match="Platte weg"):
        await rufen("geber", "rechne", x="weg")
    for x in ("langsam", "kaputt"):
        with pytest.raises(NichtErreichbar):
            await rufen("geber", "rechne", x=x)
    with pytest.raises(NichtErreichbar):
        await rufen("geber", "gibt es nicht")
    with pytest.raises(RuntimeError, match="abhaengigkeiten"):
        await beide.S.geber.main.dienst_rufen("nehmer", "x")
    await m.main.schalten(m.platz("geber"), an=False)
    with pytest.raises(NichtErreichbar):
        await rufen("geber", "rechne", x=1)
    assert m.zustand("nehmer") == "bereit"


@pytest.mark.pflicht(13)
async def test_anbieter_stoppt_mitten_im_dienst(hass, beide, monkeypatch) -> None:
    from custom_components.systempuls.gemeinsam import NichtErreichbar
    from custom_components.systempuls.main import schnittstellen

    monkeypatch.setattr(schnittstellen, "SCHLUSS", 0.05)
    m = await beide.laden(hass, "nehmer", "geber")
    ruf = hass.async_create_task(
        beide.S.nehmer.main.dienst_rufen("geber", "rechne", x="langsam")
    )
    await asyncio.sleep(0)
    await m.main.schalten(m.platz("geber"), an=False)
    with pytest.raises(NichtErreichbar):
        await ruf
    assert m.zustand("geber") == "deaktiviert" and m.zustand("nehmer") == "bereit"


@pytest.mark.pflicht(20)
async def test_mehrfach_angedockter_geber(hass, werkbank) -> None:
    """Zu jedem Ziel eine eigene Lieferung, und beim Dienst sagt ziel, wer gemeint ist."""
    mehrfach = {"mehrfach": True, "ziel": {"feld": "ziel"}}
    code = GEBER.replace("return x * 2", "return self.ziel")
    werkbank.modul("geber", code, **mehrfach)
    werkbank.modul("nehmer", NEHMER, abhaengigkeiten=WILL)
    werkbank.S.a = 1
    m = await werkbank.laden(
        hass, "nehmer", ("geber", {"ziel": "x"}), ("geber", {"ziel": "y"})
    )
    werkbank.S.log.clear()
    await m.runde()
    bekommt = [e[2] for e in werkbank.S.log if e[0] == "bekommt"]
    assert sorted(bekommt) == ["x", "y"]
    rufen = werkbank.S.nehmer.main.dienst_rufen
    assert await rufen("geber", "rechne", ziel="y") == "y"
    from custom_components.systempuls.gemeinsam import NichtErreichbar

    with pytest.raises(NichtErreichbar):
        await rufen("geber", "rechne")  # welches?


@pytest.mark.pflicht(7)
async def test_fehlende_abhaengigkeit(hass, werkbank) -> None:
    """Es wartet, startet, sobald das andere da ist, und wartet wieder, wenn es geht."""
    werkbank.modul("basis")
    werkbank.modul("braucht", abhaengigkeiten={"basis": {}})
    m = await werkbank.laden(hass, "braucht")
    assert m.zustand("braucht") == "wartet abhaengigkeit_fehlt"
    from types import MappingProxyType

    from homeassistant.config_entries import ConfigSubentry

    sub = ConfigSubentry(
        data=MappingProxyType({"werte": ["a"]}),
        subentry_type="basis",
        title="Basis",
        unique_id="basis",
    )
    hass.config_entries.async_add_subentry(m.entry, sub)
    await m.warten()
    assert m.zustand("basis") == m.zustand("braucht") == "bereit"
    werkbank.S.log.clear()
    hass.config_entries.async_remove_subentry(m.entry, sub.subentry_id)
    await m.warten()
    assert m.zustand("braucht") == "wartet abhaengigkeit_fehlt"
    assert "braucht stoppt" in werkbank.S.log


@pytest.mark.pflicht(7)
async def test_abhaengigkeit_faellt_aus_und_kommt_wieder(hass, werkbank) -> None:
    """Startet die Basis neu, läuft der Rest durch. Bleibt sie weg, wartet er."""
    werkbank.modul("basis")
    werkbank.modul("mitte", abhaengigkeiten={"basis": {}})
    werkbank.modul("spitze", abhaengigkeiten={"mitte": {}})
    werkbank.modul("frei", abhaengigkeiten={"basis": {"pflicht": False}})
    m = await werkbank.laden(hass, "spitze", "mitte", "basis", "frei")
    bloecke = {n: m.platz(n).block for n in ("mitte", "spitze", "frei")}
    await m.main.neustarten(m.platz("basis"))
    await m.warten()
    assert bloecke == {n: m.platz(n).block for n in bloecke}
    await m.main.schalten(m.platz("basis"), an=False)
    await m.warten()
    assert m.zustand("mitte") == m.zustand("spitze") == "wartet abhaengigkeit_wartet"
    assert m.platz("frei").block is bloecke["frei"]
    await m.main.schalten(m.platz("basis"), an=True)
    await m.warten()
    assert {m.zustand(n) for n in ("basis", "mitte", "spitze", "frei")} == {"bereit"}


@pytest.mark.pflicht(14)
@pytest.mark.parametrize("wie", ["deaktivieren", "entfernen", "anderes ziel"])
async def test_abnehmer_erfahren_dass_nichts_mehr_kommt(hass, werkbank, wie) -> None:
    """Sonst rechneten sie für immer mit dem letzten Wert weiter."""
    code = GEBER.replace('self.main.dienst_anbieten("rechne", self.rechne)', "")
    werkbank.modul("geber", code, ziel={"feld": "ziel"})
    werkbank.modul("nehmer", NEHMER, abhaengigkeiten=WILL)
    werkbank.S.a = 7
    m = await werkbank.laden(hass, "nehmer", ("geber", {"ziel": "x"}))
    assert m.wert("nehmer") == "107"
    werkbank.S.log.clear()
    geber = m.platz("geber")
    sub = m.entry.subentries[geber.key]
    if wie == "deaktivieren":
        await m.main.schalten(geber, an=False)
    elif wie == "entfernen":
        hass.config_entries.async_remove_subentry(m.entry, geber.key)
    else:
        daten = {**sub.data, "ziel": "y"}
        hass.config_entries.async_update_subentry(m.entry, sub, data=daten)
    await m.warten()
    assert ("bekommt", "geber", "x", {}) in werkbank.S.log
    if wie != "anderes ziel":
        await m.runde()
        assert m.wert("nehmer") == "100"


async def test_letzter_stand_gleich_nach_dem_start(hass, beide) -> None:
    m = await beide.laden(hass, "nehmer", "geber")
    await m.main.schalten(m.platz("nehmer"), an=False)
    beide.S.log.clear()
    await m.main.schalten(m.platz("nehmer"), an=True)
    assert ("bekommt", "geber", None, {"a": 1}) in beide.S.log
    assert "geber liest" not in beide.S.log and m.wert("nehmer") == "101"


async def test_wer_nur_rechnet_kommt_auch_dran(hass, werkbank) -> None:
    werkbank.modul(
        "rechnet",
        "class T(Modul):\n def daten_bereitstellen(self, g): return Daten({'a': 1})\nMODUL = T",
    )
    m = await werkbank.laden(hass, "rechnet")
    assert m.main.abfrage.update_interval.total_seconds() == 30
