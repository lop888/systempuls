"""Gegenprüfung: Reihenfolgen und Verklemmungen im Lebenslauf."""

from __future__ import annotations

import asyncio
import time

import pytest

from custom_components.systempuls.main import kommunikation, verwaltung

LANGSAM_ZU = """
class Test(Modul):
    async def starten(self):
        S.log.append(f"{self.main.modul} startet")
    async def stoppen(self):
        S.log.append(f"{self.main.modul} stoppt")
        S.stoppt.set()
        await S.weiter.wait()
    def lesen(self):
        S.log.append(f"{self.main.modul} liest")
        return {"a": 1, "b": 2}
MODUL = Test
"""


def _ereignisse(werkbank) -> None:
    werkbank.S.stoppt, werkbank.S.weiter = asyncio.Event(), asyncio.Event()


async def test_entferntes_modul_startet_nicht_mehr(hass, werkbank) -> None:
    """Entfernen, während ein Neustart läuft: Danach darf es nicht weiterlaufen."""
    werkbank.modul("eins", LANGSAM_ZU)
    _ereignisse(werkbank)
    m = await werkbank.laden(hass, "eins")
    platz = m.platz("eins")
    neustart = hass.async_create_task(m.main.neustarten(platz))
    await werkbank.S.stoppt.wait()
    hass.config_entries.async_remove_subentry(m.entry, platz.key)
    await asyncio.sleep(0.05)
    assert m.main.plaetze == {}
    werkbank.S.log.clear()
    werkbank.S.weiter.set()
    await neustart
    await m.warten()
    assert "eins startet" not in werkbank.S.log
    assert platz.block is None


async def test_abhaengiges_modul_bleibt_nicht_haengen(hass, werkbank) -> None:
    """Das Gebrauchte ist wieder da, bevor das abhängige fertig gestoppt hat."""
    werkbank.modul("geber")
    werkbank.modul("nehmer", LANGSAM_ZU, abhaengigkeiten={"geber": {"pflicht": True}})
    _ereignisse(werkbank)
    m = await werkbank.laden(hass, "geber", "nehmer")
    assert m.zustand("nehmer") == "bereit"
    geber = m.platz("geber")
    await m.main.schalten(geber, an=False)
    await werkbank.S.stoppt.wait()
    an = hass.async_create_task(m.main.schalten(geber, an=True))
    for _ in range(100):
        await asyncio.sleep(0.01)
        if geber.zustand == "bereit":
            break
    assert geber.zustand == "bereit"
    await asyncio.sleep(0.1)
    werkbank.S.weiter.set()
    await an
    await m.warten()
    assert m.zustand("nehmer") == "bereit"


async def test_abhaengiges_nach_absturz_des_gebrauchten(
    hass, werkbank, monkeypatch
) -> None:
    """Dasselbe ohne Zutun des Nutzers: Das Gebrauchte startet nach Fehlern neu."""
    monkeypatch.setattr(
        "custom_components.systempuls.main.ueberwachung.PAUSEN", (0.05,)
    )
    werkbank.modul(
        "geber",
        """
class Test(Modul):
    def lesen(self):
        if S.kaputt:
            raise RuntimeError("x")
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.modul("nehmer", LANGSAM_ZU, abhaengigkeiten={"geber": {"pflicht": True}})
    _ereignisse(werkbank)
    werkbank.S.kaputt = False
    m = await werkbank.laden(hass, "geber", "nehmer")
    werkbank.S.kaputt = True
    for _ in range(3):
        await m.main.abfrage.async_refresh()
    werkbank.S.kaputt = False
    await werkbank.S.stoppt.wait()
    await asyncio.sleep(0.3)
    assert m.zustand("geber") == "bereit"
    werkbank.S.weiter.set()
    await m.warten()
    assert m.zustand("nehmer") == "bereit"


async def test_aufgegebenes_modul_wartet_nicht_auf_vorhandenes(hass, werkbank) -> None:
    """Aufgegeben, dann das Gebrauchte aus und an: Es stimmt weder Zustand noch Reparatur."""
    werkbank.modul("geber")
    werkbank.modul("nehmer", abhaengigkeiten={"geber": {"pflicht": True}})
    m = await werkbank.laden(hass, "geber", "nehmer")
    nehmer = m.platz("nehmer")
    for _ in range(4):  # so wie nach vier gescheiterten Versuchen
        await m.main._stoppen(nehmer)
        m.main._gescheitert(
            nehmer, verwaltung.Grund("programmfehler", ("x",)), programmfehler=True
        )
    assert m.zustand("nehmer") == "gestoert aufgegeben"
    await m.main.schalten(m.platz("geber"), an=False)
    await m.warten()
    await m.main.schalten(m.platz("geber"), an=True)
    await m.warten()
    assert m.zustand("geber") == "bereit"
    assert m.zustand("nehmer") in ("bereit", "gestoert aufgegeben")


async def test_keine_abfrage_waehrend_des_endes(hass, werkbank) -> None:
    werkbank.modul("eins", LANGSAM_ZU)
    _ereignisse(werkbank)
    m = await werkbank.laden(hass, "eins")
    platz = m.platz("eins")
    neustart = hass.async_create_task(m.main.neustarten(platz))
    await werkbank.S.stoppt.wait()
    werkbank.S.log.clear()
    await m.main.abfrage.async_refresh()
    zustand = str(platz.zustand)
    werkbank.S.weiter.set()
    await neustart
    assert zustand == "endet"


async def test_keine_abfrage_vor_ende_des_starts(hass, werkbank, monkeypatch) -> None:
    monkeypatch.setattr(verwaltung, "START_WARTEN", 0.05)
    werkbank.modul(
        "langsam",
        """
class Test(Modul):
    fertig = False
    async def starten(self):
        await S.weiter.wait()
        self.fertig = True
    def lesen(self):
        S.log.append(self.fertig)
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.S.weiter = asyncio.Event()
    m = await werkbank.laden(hass, "langsam")
    await m.main.abfrage.async_refresh()
    zustand = m.zustand("langsam")
    werkbank.S.weiter.set()
    await m.warten()
    assert zustand == "startet"
    assert False not in werkbank.S.log


async def test_startendes_modul_laesst_sich_abschalten(hass, werkbank) -> None:
    """Der Abgleich wartet auf den Start, der Klick auf „Deaktivieren“ deshalb auch."""
    werkbank.modul(
        "langsam",
        """
class Test(Modul):
    ZEITLIMIT_START = 3
    async def starten(self):
        await asyncio.sleep(S.dauer)
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.modul("gut")
    werkbank.S.dauer = 0
    m = await werkbank.laden(hass, "langsam", "gut")
    await m.main.schalten(m.platz("langsam"), an=False)
    werkbank.S.dauer = 60
    an = hass.async_create_task(m.main.schalten(m.platz("langsam"), an=True))
    await asyncio.sleep(0.05)
    assert m.zustand("langsam") == "startet"
    beginn = time.monotonic()
    await m.main.schalten(m.platz("langsam"), an=False)
    dauer = time.monotonic() - beginn
    await an
    assert m.zustand("langsam") == "deaktiviert"
    assert dauer < 1.5


async def test_abgebrochener_neustart(hass, werkbank) -> None:
    """Wird die Aufgabe des Aufrufers abgebrochen, bleibt nichts in „endet“ stecken."""
    werkbank.modul("eins", LANGSAM_ZU)
    _ereignisse(werkbank)
    m = await werkbank.laden(hass, "eins")
    neustart = hass.async_create_task(m.main.neustarten(m.platz("eins")))
    await werkbank.S.stoppt.wait()
    neustart.cancel()
    werkbank.S.weiter.set()
    await asyncio.sleep(0.1)
    await m.warten()
    assert m.zustand("eins") == "bereit"


async def test_abgebrochene_messung_bleibt_nicht_unbemerkt(hass, werkbank) -> None:
    """CancelledError aus dem Modul selbst, etwa von einer eigenen abgebrochenen Aufgabe."""
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    async def daten_abfragen(self):
        raise asyncio.CancelledError
MODUL = Test
""",
    )
    m = await werkbank.laden(hass, "eins")
    await m.runde()
    assert m.platz("eins").zustand in ("gestoert", "eingeschraenkt")


async def test_keine_zweite_instanz_nach_neuladen(hass, werkbank, monkeypatch) -> None:
    monkeypatch.setattr(verwaltung, "STOPPEN", 0.05)
    werkbank.modul(
        "stur",
        """
class Test(Modul):
    async def starten(self):
        S.laufend += 1
        S.hoechstens = max(S.hoechstens, S.laufend)
    def lesen(self):
        return {"a": 1, "b": 2}
    async def stoppen(self):
        while not S.schluss:
            try:
                await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                pass
        S.laufend -= 1
MODUL = Test
""",
    )
    werkbank.S.schluss, werkbank.S.laufend, werkbank.S.hoechstens = False, 0, 0
    m = await werkbank.laden(hass, "stur")
    assert await hass.config_entries.async_reload(m.entry.entry_id)
    hoechstens = werkbank.S.hoechstens
    werkbank.S.schluss = True
    await asyncio.sleep(0.1)
    await m.warten()
    assert hoechstens == 1


async def test_haengender_empfaenger_haelt_die_runde_auf(
    hass, werkbank, monkeypatch
) -> None:
    """Je Ziel des Gebers wartet die Runde einmal das volle Zeitlimit ab."""
    monkeypatch.setattr(kommunikation, "ZEITLIMIT", 0.3)
    werkbank.modul("geber", mehrfach=True, ziel={"feld": "ziel"})
    werkbank.modul(
        "nehmer",
        """
class Test(Modul):
    async def daten_empfangen(self, lieferung):
        await asyncio.sleep(60 if S.haengt else 0)
MODUL = Test
""",
        werte=[],
        abhaengigkeiten={"geber": {"pflicht": False, "werte": ["a"]}},
    )
    werkbank.modul("gut")
    werkbank.S.haengt = False
    geber = [("geber", {"ziel": f"z{nr}"}) for nr in range(5)]
    m = await werkbank.laden(hass, *geber, ("nehmer", {"werte": []}), "gut")
    werkbank.S.haengt = True
    beginn = time.monotonic()
    await m.main.abfrage.async_refresh()
    assert time.monotonic() - beginn < 2 * 0.3


@pytest.mark.parametrize("wert", ["None", '"5"'])
async def test_falsches_zeitlimit_reisst_andere_mit(hass, werkbank, wert) -> None:
    werkbank.modul(
        "kaputt",
        f"""
class Test(Modul):
    ZEITLIMIT_ABFRAGE = {wert}
    def lesen(self):
        return {{"a": 1, "b": 2}}
MODUL = Test
""",
    )
    werkbank.modul("gut")
    m = await werkbank.laden(hass, "gut", "kaputt")
    await m.runde()
    assert m.wert("gut") == "1"


async def test_entladen_waehrend_ein_modul_startet(hass, werkbank) -> None:
    """Auch das Entladen und der Stopp von Home Assistant warten auf den Abgleich."""
    werkbank.modul(
        "langsam",
        """
class Test(Modul):
    ZEITLIMIT_START = 3
    async def starten(self):
        await asyncio.sleep(S.dauer)
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.S.dauer = 0
    m = await werkbank.laden(hass, "langsam")
    await m.main.schalten(m.platz("langsam"), an=False)
    werkbank.S.dauer = 60
    an = hass.async_create_task(m.main.schalten(m.platz("langsam"), an=True))
    await asyncio.sleep(0.05)
    beginn = time.monotonic()
    assert await hass.config_entries.async_unload(m.entry.entry_id)
    dauer = time.monotonic() - beginn
    await an
    assert dauer < 1.5


async def test_ereignis_waehrend_des_endes_wartet_auf_das_neue(hass, werkbank) -> None:
    """Laut post.ereignis() wartet es, bis das Modul wieder läuft."""
    werkbank.modul(
        "geber",
        """
class Test(Modul):
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.modul(
        "nehmer",
        """
class Test(Modul):
    zu = False
    async def ereignis_empfangen(self, von, name, daten):
        S.log.append("beim beendeten" if self.zu else "beim neuen")
    async def stoppen(self):
        self.zu = True
        S.stoppt.set()
        await S.weiter.wait()
MODUL = Test
""",
        werte=[],
        abhaengigkeiten={"geber": {"pflicht": False, "ereignisse": ["los"]}},
    )
    _ereignisse(werkbank)
    m = await werkbank.laden(hass, "geber", ("nehmer", {"werte": []}))
    neustart = hass.async_create_task(m.main.neustarten(m.platz("nehmer")))
    await werkbank.S.stoppt.wait()
    m.platz("geber").zugang.ereignis_melden("los")
    await asyncio.sleep(0.05)
    werkbank.S.weiter.set()
    await neustart
    await m.warten()
    assert werkbank.S.log == ["beim neuen"]


async def test_kein_wecker_nach_dem_entladen(hass, werkbank, monkeypatch) -> None:
    """Die zweite Messung wird erst nach schluss() bestellt."""
    monkeypatch.setattr(verwaltung, "START_WARTEN", 0.05)
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    async def starten(self):
        await S.weiter.wait()
    async def daten_abfragen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
        zwei_messungen=True,
    )
    werkbank.S.weiter = asyncio.Event()
    main = (await werkbank.laden(hass, "eins")).main
    async with main._abgleich:  # irgendein Abgleich läuft gerade
        ende = hass.async_create_task(
            hass.config_entries.async_unload(main.entry.entry_id)
        )
        await asyncio.sleep(0.05)
        werkbank.S.weiter.set()
        await asyncio.sleep(0.05)
    assert await ende
    zweite, main.abfrage._zweite = main.abfrage._zweite, None
    if zweite:
        zweite()
    assert zweite is None
