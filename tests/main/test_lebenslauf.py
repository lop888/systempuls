"""Starten, stoppen, neu starten, aufgeben: was der Main mit einem Modul macht."""

from __future__ import annotations

import asyncio
import threading

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from werkbank import EINFACH, Main, MockConfigEntry

from custom_components.systempuls.const import DOMAIN
from custom_components.systempuls.gemeinsam import NichtErreichbar
from custom_components.systempuls.main import schnittstellen, ueberwachung, verwaltung
from custom_components.systempuls.main.ressourcen import haengende


@pytest.mark.pflicht(2)
async def test_ohne_module(hass, werkbank) -> None:
    """Der Main läuft auch, wenn es kein einziges Modul gibt, und fragt dann nichts ab."""
    m = await werkbank.laden(hass)
    assert m.main.plaetze == {} and m.main.verzeichnis.arten == {}
    assert m.main.abfrage.update_interval is None
    assert await hass.config_entries.async_unload(m.entry.entry_id)


@pytest.mark.pflicht(2)
async def test_mit_modulen_aber_keins_angedockt(hass) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Rechner", unique_id="lokal")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    main = Main(hass, entry, None).main
    assert len(main.verzeichnis.arten) == 7
    assert all(a.klasse is None for a in main.verzeichnis.arten.values())
    assert main.abfrage.update_interval is None


@pytest.mark.pflicht(4)
async def test_deaktivieren_und_aktivieren(hass, werkbank, freezer) -> None:
    werkbank.modul("eins")
    werkbank.modul("zwei")
    m = await werkbank.laden(hass, "eins", "zwei")
    assert m.zustand("eins") == m.zustand("zwei") == "bereit"
    assert m.wert("eins") == "1"
    zwei, log = m.platz("zwei").block, werkbank.S.log

    await m.main.schalten(m.platz("eins"), an=False)
    await m.warten()
    assert m.zustand("eins") == "deaktiviert"
    assert log.count("eins stoppt") == 1
    assert m.wert("eins") == "unavailable"
    zustand = hass.states.get("sensor.rechner_eins_a")
    assert "restored" not in zustand.attributes  # Es gibt sie noch, sie wartet nur
    assert m.platz("zwei").block is zwei and m.wert("zwei") == "1"

    log.clear()
    await m.weiter(freezer, 31)
    assert log == ["zwei liest"]  # Ein deaktiviertes Modul wird nicht mehr abgefragt

    await m.main.schalten(m.platz("eins"), an=True)
    await m.warten()
    assert m.zustand("eins") == "bereit" and m.wert("eins") == "1"
    assert log.count("eins startet") == 1 and "zwei startet" not in log
    assert "deaktiviert" not in m.entry.options


@pytest.mark.pflicht(4)
async def test_deaktiviert_bleibt_deaktiviert(hass, werkbank, freezer) -> None:
    """Weder Neuladen noch Zeit noch ein anderes Modul holen es zurück."""
    werkbank.modul("eins")
    werkbank.modul("zwei", abhaengigkeiten={"eins": {"pflicht": True}})
    m = await werkbank.laden(hass, "eins", "zwei")
    await m.main.schalten(m.platz("eins"), an=False)
    await m.warten()
    assert m.zustand("zwei") == "wartet abhaengigkeit_wartet"
    werkbank.S.log.clear()
    await m.main.neustarten(m.platz("zwei"))
    await m.main.nachsehen()
    assert await hass.config_entries.async_reload(m.entry.entry_id)
    await m.weiter(freezer, 4000)
    assert m.zustand("eins") == "deaktiviert"
    assert werkbank.S.log == []
    # Die Entitäten gibt es auch nach dem Neuladen, obwohl kein Programmcode lief
    assert m.wert("eins") == "unavailable"
    assert "restored" not in hass.states.get("sensor.rechner_eins_a").attributes


@pytest.mark.pflicht(4)
async def test_nur_deaktivierte_module(hass, werkbank) -> None:
    """Sind alle deaktiviert, läuft auch kein Takt mehr."""
    werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    assert m.main.abfrage.update_interval.total_seconds() == 30
    await m.main.schalten(m.platz("eins"), an=False)
    await m.warten()
    assert m.main.abfrage.update_interval is None


@pytest.mark.pflicht(5)
async def test_entfernen_im_betrieb(hass, werkbank, hass_storage) -> None:
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    async def starten(self):
        await self.main.sofort_sichern({"merk": [1]})
    async def stoppen(self):
        S.log.append("stoppt")
    async def entfernen(self):
        S.log.append("entfernt")
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
        speicher=["merk"],
    )
    werkbank.modul("zwei")
    m = await werkbank.laden(hass, "eins", "zwei")
    key = f"{DOMAIN}.{m.entry.entry_id}"
    assert hass_storage[key]["data"]["merk"] == [1]
    zwei = m.platz("zwei").block
    werkbank.S.log.clear()

    hass.config_entries.async_remove_subentry(m.entry, m.platz("eins").key)
    await m.warten()
    assert werkbank.S.log == ["stoppt", "entfernt"]
    assert [p.art.id for p in m.main.plaetze.values()] == ["zwei"]
    assert "merk" not in hass_storage[key]["data"]
    assert hass.states.get("sensor.rechner_eins_a") is None
    registry = er.async_get(hass)
    alle = er.async_entries_for_config_entry(registry, m.entry.entry_id)
    assert {e.config_subentry_id for e in alle} == {m.platz("zwei").key}
    assert m.platz("zwei").block is zwei


@pytest.mark.pflicht(5)
async def test_entfernen_waehrend_einer_messung(hass, werkbank) -> None:
    """Die Messung darf zu Ende gehen, ihr Ergebnis zählt aber nicht mehr."""
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    def lesen(self):
        S.liest.set()
        S.weiter.wait(5)
        return {"a": 1, "b": 2}
    def daten_bereitstellen(self, gemessen):
        S.log.append("bereitgestellt")
        return super().daten_bereitstellen(gemessen)
    async def stoppen(self):
        S.log.append("stoppt")
MODUL = Test
""",
    )
    werkbank.S.liest, werkbank.S.weiter = threading.Event(), threading.Event()
    werkbank.S.weiter.set()
    m = await werkbank.laden(hass, "eins")
    werkbank.S.weiter.clear()
    werkbank.S.liest.clear()
    werkbank.S.log.clear()
    abfrage = hass.async_create_task(m.main.abfrage.async_refresh())
    await asyncio.to_thread(werkbank.S.liest.wait, 5)
    platz = m.platz("eins")
    hass.config_entries.async_remove_subentry(m.entry, platz.key)
    await asyncio.sleep(0.05)
    werkbank.S.weiter.set()
    await abfrage
    await m.warten()
    assert werkbank.S.log[-1] == "stoppt" and platz.block is None
    assert m.main.plaetze == {}


@pytest.mark.pflicht(10)
async def test_ausfall_trifft_nur_ein_modul(hass, werkbank, freezer, caplog) -> None:
    """Ein Programmfehler: neu starten, nach drei Neustarts aufgeben, die anderen laufen."""
    werkbank.modul(
        "kaputt",
        """
class Test(Modul):
    async def starten(self):
        S.log.append("startet")
    def lesen(self):
        if S.kaputt:
            raise RuntimeError("Fehler im Modul")
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.modul("gut")
    werkbank.S.kaputt = False
    m = await werkbank.laden(hass, "kaputt", "gut")
    gut = m.platz("gut").block
    werkbank.S.kaputt = True
    await m.runde()
    assert m.zustand("kaputt") == "gestoert programmfehler"
    assert m.wert("kaputt") == "unavailable" and m.wert("gut") == "1"
    assert caplog.text.count("Programmfehler im Modul kaputt") == 1

    pausen = []
    for _ in range(40):
        await m.weiter(freezer, 31)
        if (platz := m.platz("kaputt")).neustarts.aufgegeben:
            break
        if platz.wecker:
            pausen.append(platz.neustarts.versuche)
    assert m.zustand("kaputt") == "gestoert aufgegeben"
    assert werkbank.S.log.count("startet") == 1 + ueberwachung.VERSUCHE
    assert sorted(set(pausen)) == [1, 2, 3]
    assert m.platz("gut").block is gut and m.wert("gut") == "1"

    nummer = f"aufgegeben_{m.platz('kaputt').key}"
    meldung = ir.async_get(hass).async_get_issue(DOMAIN, nummer)
    assert meldung and meldung.is_fixable
    # Danach wird es in Ruhe gelassen, auch nach Stunden
    werkbank.S.log.clear()
    await m.weiter(freezer, 9000)
    assert "startet" not in werkbank.S.log

    werkbank.S.kaputt = False
    await m.main.neustarten(m.platz("kaputt"))
    assert m.zustand("kaputt") == "bereit" and m.wert("kaputt") == "1"
    assert ir.async_get(hass).async_get_issue(DOMAIN, nummer) is None


@pytest.mark.pflicht(10)
async def test_lesefehler_ist_kein_grund_zum_neustart(hass, werkbank, caplog) -> None:
    """Fehlt nur eine Datei, bleibt das Modul stehen und versucht es weiter."""
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    async def starten(self):
        S.log.append("startet")
    def lesen(self):
        if S.weg:
            raise FileNotFoundError(2, "No such file or directory", "/proc/x")
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.S.weg = True
    m = await werkbank.laden(hass, "eins")
    for _ in range(6):
        await m.runde()
    assert m.zustand("eins") == "gestoert nicht_lesbar"
    assert werkbank.S.log == ["startet"]
    assert caplog.text.count("Modul eins nicht lesbar") == 1
    werkbank.S.weg = False
    await m.runde()
    assert m.zustand("eins") == "bereit"
    assert caplog.text.count("Modul eins wieder lesbar") == 1


@pytest.mark.pflicht(10)
@pytest.mark.parametrize("wo", ["import", "__init__", "starten", "ansicht", "status"])
async def test_fehler_an_anderer_stelle(hass, werkbank, wo) -> None:
    """Wo auch immer ein Modul abstürzt, der Main und die anderen laufen weiter."""
    werkbank.modul(
        "kaputt",
        f"""
WO = "{wo}"
if WO == "import":
    raise RuntimeError("beim Laden")
class Test(Modul):
    def __init__(self, *a):
        super().__init__(*a)
        if WO == "__init__":
            raise RuntimeError(WO)
    async def starten(self):
        if WO == "starten":
            raise RuntimeError(WO)
    def lesen(self):
        return {{"a": 1, "b": 2}}
    def status_abfragen(self):
        if WO == "status":
            raise RuntimeError(WO)
    def ansicht(self):
        raise RuntimeError(WO)
MODUL = Test
""",
    )
    werkbank.modul("gut")
    m = await werkbank.laden(hass, "kaputt", "gut")
    await m.runde()
    erwartet = {
        "import": "gestoert laden",
        "ansicht": "bereit",
    }.get(wo, "gestoert programmfehler")
    assert m.zustand("kaputt") == erwartet
    assert m.zustand("gut") == "bereit" and m.wert("gut") == "1"


@pytest.mark.pflicht(11)
async def test_blockierte_messung(hass, werkbank, caplog) -> None:
    """Hängt ein Zugriff, wird er nie verdoppelt, auch nicht nach Neuladen und Neustart."""
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    ZEITLIMIT_ABFRAGE = 0.05
    def lesen(self):
        S.log.append("liest")
        S.weiter.wait(10)
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.modul("gut")
    werkbank.S.weiter = threading.Event()
    m = await werkbank.laden(hass, "eins", "gut")
    for _ in range(5):
        await m.main.abfrage.async_refresh()
    assert werkbank.S.log.count("liest") == 1
    assert m.zustand("eins") == "gestoert haengt" and m.wert("gut") == "1"
    assert caplog.text.count("Eins antwortet nicht, die Werte fehlen so lange") == 1

    await m.main.neustarten(m.platz("eins"))
    assert await hass.config_entries.async_reload(m.entry.entry_id)
    await m.main.abfrage.async_refresh()
    assert werkbank.S.log.count("liest") == 1  # immer noch derselbe Faden
    assert m.zustand("eins") == "gestoert haengt"
    assert [ort[0] for ort, _ in haengende()] == ["eins"]

    werkbank.S.weiter.set()
    await asyncio.sleep(0.1)
    await m.runde()
    assert m.zustand("eins") == "bereit" and m.wert("eins") == "1"
    assert haengende() == []
    assert "Eins antwortet wieder" in caplog.text


@pytest.mark.pflicht(11)
async def test_blockiert_trotz_abbruch(hass, werkbank, monkeypatch) -> None:
    """Lässt sich ein Modul nicht einmal abbrechen, startet daneben kein zweites."""
    monkeypatch.setattr(verwaltung, "STOPPEN", 0.05)
    werkbank.modul(
        "stur",
        """
class Test(Modul):
    async def starten(self):
        S.log.append("startet")
    def lesen(self):
        return {"a": 1, "b": 2}
    async def stoppen(self):
        while not S.schluss:
            try:
                await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                S.log.append("Abbruch verschluckt")
MODUL = Test
""",
    )
    werkbank.S.schluss = False
    m = await werkbank.laden(hass, "stur")
    await m.main.neustarten(m.platz("stur"))
    assert "Abbruch verschluckt" in werkbank.S.log
    assert m.zustand("stur") == "gestoert blockiert"
    assert werkbank.S.log.count("startet") == 1
    werkbank.S.schluss = True
    await asyncio.sleep(0.05)
    await m.warten()
    assert m.zustand("stur") == "bereit"
    assert werkbank.S.log.count("startet") == 2


@pytest.mark.pflicht(12)
async def test_start_braucht_zu_lange(hass, werkbank) -> None:
    """Der Start bricht ab, wird später wiederholt und hält niemanden auf."""
    werkbank.modul(
        "langsam",
        """
class Test(Modul):
    ZEITLIMIT_START = 0.05
    async def starten(self):
        S.log.append("startet")
        await S.weiter.wait()
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.modul("gut")
    werkbank.S.weiter = asyncio.Event()
    m = await werkbank.laden(hass, "langsam", "gut")
    platz = m.platz("langsam")
    assert m.zustand("langsam") == "gestoert start" and m.wert("gut") == "1"
    assert platz.block is None and platz.wecker
    for pause in ueberwachung.PAUSEN:
        assert platz.naechster
        werkbank.S.log.clear()
        await m.wecker(pause - 2)
        assert "startet" not in werkbank.S.log
        await m.wecker(pause + 1)
        await asyncio.sleep(0.1)
        assert werkbank.S.log.count("startet") == 1
    assert not platz.neustarts.aufgegeben  # Ein Gerät im Netz kommt vielleicht wieder
    werkbank.S.weiter.set()
    await m.wecker(3601)
    await m.warten()
    assert m.zustand("langsam") == "bereit" and m.wert("langsam") == "1"


@pytest.mark.pflicht(12)
async def test_langsamer_start_haelt_home_assistant_nicht_auf(
    hass, werkbank, monkeypatch
) -> None:
    monkeypatch.setattr(verwaltung, "START_WARTEN", 0.05)
    werkbank.modul(
        "langsam",
        """
class Test(Modul):
    async def starten(self):
        await S.weiter.wait()
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.S.weiter = asyncio.Event()
    m = await werkbank.laden(hass, "langsam")
    assert m.zustand("langsam") == "startet" and m.wert("langsam") == "unavailable"
    werkbank.S.weiter.set()
    await m.warten()
    assert m.zustand("langsam") == "bereit" and m.wert("langsam") == "1"


@pytest.mark.pflicht(12)
async def test_abbruch_mitten_im_start(hass, werkbank) -> None:
    """Deaktivieren wirkt auch, während das Modul noch startet."""
    werkbank.modul(
        "langsam",
        """
class Test(Modul):
    async def starten(self):
        S.startet.set()
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            S.log.append("abgebrochen")
            raise
MODUL = Test
""",
    )
    werkbank.S.startet = asyncio.Event()
    laden = hass.async_create_task(werkbank.laden(hass, "langsam"))
    await werkbank.S.startet.wait()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    main = entry.runtime_data
    platz = next(iter(main.plaetze.values()))
    platz.start.cancel()
    m = await laden
    await m.main.schalten(platz, an=False)
    assert werkbank.S.log == ["abgebrochen"]
    assert m.zustand("langsam") == "deaktiviert" and platz.block is None


@pytest.mark.pflicht(12)
async def test_stoppen_braucht_zu_lange(hass, werkbank, monkeypatch, caplog) -> None:
    monkeypatch.setattr(verwaltung, "STOPPEN", 0.05)
    code = EINFACH.replace(
        'S.log.append(f"{self.main.modul} stoppt")', "await asyncio.sleep(60)"
    )
    werkbank.modul("eins", code)
    m = await werkbank.laden(hass, "eins")
    await m.main.schalten(m.platz("eins"), an=False)
    await m.warten()
    assert m.zustand("eins") == "deaktiviert"
    assert "Eins ließ sich nicht sauber beenden" in caplog.text


@pytest.mark.pflicht(13)
async def test_neustart_bei_laufenden_aufgaben(hass, werkbank) -> None:
    """Angefangenes geht zu Ende, erst dann stoppt das Modul, erst danach startet das neue."""
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    async def starten(self):
        S.log.append("startet")
    async def stoppen(self):
        S.log.append("stoppt")
    def lesen(self):
        return {"a": 1, "b": 2}
    async def aktion(self, name):
        S.laeuft.set()
        await S.weiter.wait()
        S.log.append("Aktion fertig")
        return "ja"
MODUL = Test
""",
        aktionen=["los"],
    )
    werkbank.S.laeuft, werkbank.S.weiter = asyncio.Event(), asyncio.Event()
    m = await werkbank.laden(hass, "eins")
    platz, werkbank.S.log[:] = m.platz("eins"), []
    aktion = hass.async_create_task(m.main.aktion(platz, "los"))
    await werkbank.S.laeuft.wait()
    neustart = hass.async_create_task(m.main.neustarten(platz))
    await asyncio.sleep(0.05)
    assert platz.zustand == "endet" and werkbank.S.log == []
    werkbank.S.weiter.set()
    assert await aktion == "ja"
    await neustart
    assert werkbank.S.log == ["Aktion fertig", "stoppt", "startet"]
    assert m.zustand("eins") == "bereit" and platz.neustarts.anzahl == 1


@pytest.mark.pflicht(16)
async def test_viele_neustarts_hintereinander(hass, werkbank) -> None:
    werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    platz, werkbank.S.log[:] = m.platz("eins"), []
    for _ in range(25):
        await m.main.neustarten(platz)
        assert m.zustand("eins") == "bereit"
    log = [z for z in werkbank.S.log if "liest" not in z]
    assert log == ["eins stoppt", "eins startet"] * 25


@pytest.mark.pflicht(16)
async def test_alles_gleichzeitig(hass, werkbank) -> None:
    """Wild durcheinander schalten: Es läuft nie mehr als eins, und am Ende stimmt es."""
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    async def starten(self):
        S.laufend += 1
        S.hoechstens = max(S.hoechstens, S.laufend)
        await asyncio.sleep(0)
    async def stoppen(self):
        await asyncio.sleep(0)
        S.laufend -= 1
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.S.laufend = werkbank.S.hoechstens = 0
    m = await werkbank.laden(hass, "eins")
    platz = m.platz("eins")
    await asyncio.gather(
        *(m.main.neustarten(platz) for _ in range(5)),
        *(m.main.schalten(platz, an=bool(nr % 2)) for nr in range(6)),
        *(m.main.abgleichen() for _ in range(5)),
        *(m.main.abfrage.async_refresh() for _ in range(3)),
    )
    await m.main.schalten(platz, an=True)
    await m.warten()
    assert m.zustand("eins") == "bereit" and m.wert("eins") == "1"
    assert werkbank.S.laufend == 1 and werkbank.S.hoechstens == 1


@pytest.mark.pflicht(17)
async def test_nach_dem_stoppen_bleibt_nichts(hass, werkbank, monkeypatch) -> None:
    """Takte, Aufgaben, Dienste und Zuhörer sind weg, auch nach vielen Runden."""
    monkeypatch.setattr(schnittstellen, "SCHLUSS", 0.05)
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    async def starten(self):
        self.main.regelmaessig(2, self.takt)
        self.main.regelmaessig(2, self.lang)
        self.main.spaeter(100, self.takt)
        self.main.dienst_anbieten("hallo", self.takt)
    async def takt(self):
        S.log.append("takt")
    async def lang(self):
        S.log.append("lang")
        await asyncio.sleep(1000)
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    m = await werkbank.laden(hass, "eins")
    platz = m.platz("eins")
    await m.wecker(2.1)
    assert werkbank.S.log == ["takt", "lang"]
    await m.wecker(2.1)
    # Was noch läuft, wird nicht verdoppelt
    assert werkbank.S.log == ["takt", "lang", "takt"]

    zugang = platz.zugang
    for _ in range(3):
        await m.main.schalten(platz, an=False)
        assert m.main.takte._hoerer == {2: []} and m.main.takte._aus == {}
        assert m.main.post._dienste == {("eins", "hallo"): {}}
        assert not zugang._aufgaben and not zugang._ende
        werkbank.S.log.clear()
        await m.wecker(200)
        assert werkbank.S.log == []
        await m.main.schalten(platz, an=True)
        zugang = platz.zugang
        await m.wecker(2.1)
        assert werkbank.S.log == ["takt", "lang"]
    zuhoerer = len(m.main.abfrage._listeners)
    await m.main.neustarten(platz)
    assert len(m.main.abfrage._listeners) == zuhoerer


@pytest.mark.pflicht(17)
async def test_alter_zugang_ist_zu(hass, werkbank) -> None:
    """Was ein gestopptes Modul noch nachliefert, bekommt der Main nicht mehr."""
    werkbank.modul("eins", speicher=["merk"])
    m = await werkbank.laden(hass, "eins")
    platz = m.platz("eins")
    alt = platz.zugang
    await m.main.neustarten(platz)
    alt.stoerung("Platte", "kaputt")
    assert platz.stoerungen == {}
    for tun in (
        lambda: alt.regelmaessig(1, print),
        lambda: alt.sichern(dict),
        lambda: alt.ereignis_melden("x"),
        lambda: alt.dienst_anbieten("x", print),
    ):
        with pytest.raises(NichtErreichbar):
            tun()


async def test_kein_zuviel_an_polling(hass, werkbank, freezer) -> None:
    """Hat der Nutzer Abfragen abgeschaltet, läuft auch kein Takt eines Moduls."""
    code = EINFACH.replace(
        'S.log.append(f"{self.main.modul} startet")',
        'self.main.regelmaessig(2, lambda: S.log.append("takt"))',
    )
    werkbank.modul("eins", code, zwei_messungen=True)
    m = await werkbank.laden(hass, "eins", pref_disable_polling=True)
    assert m.zustand("eins") == "bereit"
    werkbank.S.log.clear()
    await m.weiter(freezer, 120)
    assert werkbank.S.log == []
