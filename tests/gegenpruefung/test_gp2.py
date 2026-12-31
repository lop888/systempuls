"""Zweite Gegenprüfung: was Abnehmer, Seiten und Gespeichertes bei Änderungen erleben."""

from __future__ import annotations

import asyncio
import random
from pathlib import Path

import pytest
from homeassistant.components import frontend

from custom_components.systempuls.main import fenster, verwaltung
from custom_components.systempuls.main.gedaechtnis import Gedaechtnis
from custom_components.systempuls.main.verzeichnis import ModulFehler

ZIEL = {"mehrfach": True, "ziel": {"feld": "ziel", "aenderbar": True}}
MODUS = {
    "key": "modus",
    "art": "auswahl",
    "vorgabe": "an",
    "optionen": ["an", "anders", "aus"],
    "aus": "aus",
}

# Startet nicht, wenn S.kaputt gesetzt ist
GEBER = """
class Test(Modul):
    @classmethod
    def ziele(cls):
        return {z: Ziel(z) for z in "XYZ"}
    async def starten(self):
        S.log.append(f"{self.main.modul} startet")
        if warten := getattr(S, "warten", None):
            await warten.wait()
        if getattr(S, "kaputt", False):
            raise OSError("geht nicht")
    async def stoppen(self):
        if zu := getattr(S, "zu", {}).get(self.ziel):
            await zu.wait()
    async def daten_abfragen(self):
        if messen := getattr(S, "messen", {}).get(self.ziel):
            await messen.wait()
        return {"a": getattr(S, "wert", 1), "b": 2}
MODUL = Test
"""
NEHMER = """
class Test(Modul):
    async def starten(self):
        self.da = {}
        S.nehmer = self
    async def daten_empfangen(self, lieferung):
        self.da[lieferung.ziel] = lieferung.werte.get("a")
    def daten_bereitstellen(self, gemessen):
        return Daten({"a": sum(w or 0 for w in self.da.values())})
MODUL = Test
"""
BRAUCHT = {"geber": {"pflicht": False, "werte": ["a"]}}


def _paar(werkbank, *, pflicht: bool = False, **mehr) -> None:
    werkbank.modul("geber", GEBER, **mehr)
    braucht = {"geber": {"pflicht": pflicht, "werte": ["a"]}}
    werkbank.modul("nehmer", NEHMER, abhaengigkeiten=braucht)


def _aendern(m, platz, **daten) -> None:
    sub = m.entry.subentries[platz.key]
    m.hass.config_entries.async_update_subentry(
        m.entry, sub, data={**sub.data, **daten}
    )


async def _bis(bedingung) -> None:
    for _ in range(300):
        if bedingung():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("kommt nicht")


# --- Abnehmer -----------------------------------------------------------------


@pytest.mark.parametrize("reihe", [("geber", "nehmer"), ("nehmer", "geber")])
@pytest.mark.parametrize("pflicht", [False, True])
async def test_geber_auf_aus_gestellt(hass, werkbank, pflicht, reihe) -> None:
    _paar(werkbank, pflicht=pflicht, einstellungen=[MODUS])
    m = await werkbank.laden(hass, *reihe)
    assert werkbank.S.nehmer.da == {None: 1}
    _aendern(m, m.platz("geber"), modus="aus")
    await m.warten()
    await m.runde()
    assert m.zustand("geber") == "nicht_eingerichtet"
    if pflicht:
        assert m.zustand("nehmer").startswith("wartet")
    else:
        assert werkbank.S.nehmer.da == {None: None}


@pytest.mark.parametrize("pflicht", [False, True])
async def test_geber_scheitert_nach_neuer_einstellung(hass, werkbank, pflicht) -> None:
    _paar(werkbank, pflicht=pflicht, einstellungen=[MODUS])
    m = await werkbank.laden(hass, "geber", "nehmer")
    werkbank.S.kaputt = True
    _aendern(m, m.platz("geber"), modus="anders")
    await m.warten()
    await m.runde()
    assert m.zustand("geber") == "gestoert start"
    if pflicht:
        assert m.zustand("nehmer").startswith("wartet")
    else:
        assert werkbank.S.nehmer.da == {None: None}


async def test_neustart_scheitert_erst_spaet(hass, werkbank, monkeypatch) -> None:
    """Der Start dauert länger als START_WARTEN und misslingt dann."""
    monkeypatch.setattr(verwaltung, "START_WARTEN", 0.05)
    _paar(werkbank)
    m = await werkbank.laden(hass, "geber", "nehmer")
    werkbank.S.warten, werkbank.S.kaputt = asyncio.Event(), True
    await m.main.neustarten(m.platz("geber"))
    werkbank.S.warten.set()
    await _bis(lambda: m.zustand("geber") == "gestoert start")
    await m.runde()
    assert werkbank.S.nehmer.da == {None: None}


async def test_neue_fassung_startet_nicht(hass, werkbank) -> None:
    _paar(werkbank)
    m = await werkbank.laden(hass, "geber", "nehmer")
    werkbank.modul("geber", GEBER, version="1.1.0")
    await m.main.nachsehen()
    werkbank.S.kaputt = True
    await m.main.freigeben("geber", m.main.verzeichnis.arten["geber"].pruefsumme)
    await m.warten()
    await m.runde()
    assert m.zustand("geber") == "gestoert start"
    assert werkbank.S.nehmer.da == {None: None}


async def test_kette_stimmt_nach_der_naechsten_abfrage(hass, werkbank) -> None:
    """a -> b -> c: Fällt a aus, stimmen b und c nach derselben Runde wieder."""
    _paar(werkbank)
    letzter = NEHMER.replace("S.nehmer", "S.letzter")
    werkbank.modul("letzter", letzter, abhaengigkeiten={"nehmer": {"werte": ["a"]}})
    m = await werkbank.laden(hass, "geber", "nehmer", "letzter")
    await m.runde()
    assert m.wert("letzter") == "1"
    await m.main.schalten(m.platz("geber"), an=False)
    await m.warten()
    assert werkbank.S.nehmer.da == {None: None}
    await m.runde()
    assert m.wert("nehmer") == "0"
    assert m.wert("letzter") == "0"


async def test_aus_und_wieder_an(hass, werkbank) -> None:
    """Der Abnehmer weiß es sofort und rechnet mit der nächsten Abfrage neu."""
    _paar(werkbank)
    m = await werkbank.laden(hass, "geber", "nehmer")
    geber = m.platz("geber")
    await m.main.schalten(geber, an=False)
    await m.warten()
    assert werkbank.S.nehmer.da == {None: None}
    await m.runde()
    assert m.wert("nehmer") == "0"
    await m.main.schalten(geber, an=True)
    await m.warten()
    assert werkbank.S.nehmer.da == {None: 1}
    await m.runde()
    assert m.wert("nehmer") == "1"


async def test_ziele_getauscht_in_einem_abgleich(hass, werkbank) -> None:
    """A geht von X weg, B kommt nach X. A stoppt langsam, dann löscht A, was B liefert."""
    _paar(werkbank, **ZIEL)
    m = await werkbank.laden(
        hass, ("geber", {"ziel": "X"}), ("geber", {"ziel": "Y"}), "nehmer"
    )
    a, b = m.platz("geber", "X"), m.platz("geber", "Y")
    werkbank.S.zu = {"X": asyncio.Event()}
    async with m.main._abgleich:  # ein anderer Abgleich läuft gerade noch
        for platz, ziel in ((a, "Z"), (b, "X")):
            _aendern(m, platz, ziel=ziel)
            await asyncio.sleep(0)
    await _bis(lambda: b.laeuft and b.wunsch.ziel == "X" and b.daten.werte)
    await asyncio.sleep(0.05)
    werkbank.S.zu["X"].set()
    await m.warten()
    assert b.daten.werte["a"] == 1
    assert werkbank.S.nehmer.da == {"X": 1, "Y": None, "Z": 1}


async def test_alte_werte_unter_neuem_ziel(hass, werkbank) -> None:
    """Zielwechsel während einer Runde, die noch auf ein anderes Modul wartet."""
    _paar(werkbank, **ZIEL)
    m = await werkbank.laden(
        hass, ("geber", {"ziel": "X"}), ("geber", {"ziel": "Y"}), "nehmer"
    )
    S, a = werkbank.S, m.platz("geber", "X")
    S.messen, S.zu = {"Y": asyncio.Event()}, {"X": asyncio.Event()}
    runde = hass.async_create_task(m.main.abfrage.runde(m.main.plaetze.values()))
    await asyncio.sleep(0.05)
    S.kaputt = True
    _aendern(m, a, ziel="Z")
    await _bis(lambda: a.zustand == "endet")
    S.messen["Y"].set()
    await runde
    S.zu["X"].set()
    await m.warten()
    await m.runde()
    assert m.main.plaetze[a.key].zustand == "gestoert"
    assert S.nehmer.da.get("Z") is None


@pytest.mark.parametrize("start", range(12))
async def test_zufall(hass, werkbank, monkeypatch, start) -> None:
    """Beliebig schnell aus, an, neu: Am Ende weiß der Abnehmer genau, was läuft."""
    monkeypatch.setattr(verwaltung, "START_WARTEN", 0.02)
    _paar(werkbank, **ZIEL)
    m = await werkbank.laden(
        hass, ("geber", {"ziel": "X"}), ("geber", {"ziel": "Y"}), "nehmer"
    )
    wuerfel, tun = random.Random(start), []
    for nr in range(40):
        werkbank.S.wert = nr
        platz = wuerfel.choice(list(m.main.plaetze.values()))
        match wuerfel.randrange(4):
            case 0:
                was = m.main.schalten(platz, an=False)
            case 1:
                was = m.main.schalten(platz, an=True)
            case 2:
                was = m.main.neustarten(platz)
            case _:
                was = m.main.abfrage.runde(m.main.plaetze.values())
        tun.append(hass.async_create_task(was))
        await asyncio.sleep(wuerfel.choice((0, 0, 0.001, 0.01)))
    await asyncio.gather(*tun)
    await m.main.schalten(m.platz("nehmer"), an=True)
    await m.warten()
    da = werkbank.S.nehmer.da
    for ziel in "XY":
        platz = m.platz("geber", ziel)
        erwartet = platz.daten.werte["a"] if platz.wunsch.an else None
        assert platz.laeuft is platz.wunsch.an
        assert da.get(ziel) == erwartet


# --- Takte --------------------------------------------------------------------


async def test_neustart_waehrend_eines_langsamen_takts(hass, werkbank) -> None:
    """Der Zugriff braucht 1,5 s, etwa weil eine Platte anläuft. Bis 5 s wartete der Main."""
    code = """
class Test(Modul):
    def tief(self):
        S.unterwegs = True
        time.sleep(S.dauer)
    async def _takt(self):
        await self.main.im_faden(self.tief)
    async def starten(self):
        await self.main.im_faden(self.tief)
        self.main.regelmaessig(10, self._takt)
    def lesen(self):
        return {"a": 1, "b": 2}
MODUL = Test
"""
    werkbank.S.dauer = 0
    werkbank.modul("eins", code)
    m = await werkbank.laden(hass, "eins")
    werkbank.S.dauer, werkbank.S.unterwegs = 1.5, False
    await m.wecker(10.5)
    await _bis(lambda: werkbank.S.unterwegs)
    werkbank.S.dauer = 0
    await m.main.neustarten(m.platz("eins"))
    zustand = m.zustand("eins")
    await asyncio.sleep(1.5)  # der Faden soll nicht in den nächsten Test ragen
    assert zustand == "bereit"


# --- Seiten -------------------------------------------------------------------

SEITE = """
class Test(Modul):
    async def starten(self):
        if warten := getattr(S, "warten", None):
            await warten.wait()
        if getattr(S, "kaputt", False):
            raise RuntimeError("kaputt")
        S.block = self
        self.anmelden()
    def anmelden(self):
        self.main.seite_anmelden("meine", "meine-seite", "/x.js", titel="M",
                                 angaben=getattr(S, "angaben", {}))
MODUL = Test
"""


@pytest.fixture
def oberflaeche(hass):
    hass.config.components.add("frontend")
    return lambda: hass.data.get(frontend.DATA_PANELS, {})


async def test_seite_bleibt_beim_neuladen_mit_langsamem_start(
    hass, werkbank, monkeypatch, oberflaeche
) -> None:
    werkbank.modul("eins", SEITE)
    m = await werkbank.laden(hass, "eins")
    assert "meine" in oberflaeche()
    monkeypatch.setattr(verwaltung, "START_WARTEN", 0.05)
    werkbank.S.warten = asyncio.Event()
    assert await hass.config_entries.async_reload(m.entry.entry_id)
    try:
        assert m.zustand("eins") == "startet"
        assert "meine" in oberflaeche()
    finally:
        werkbank.S.warten.set()
        await m.warten()


async def test_seite_bleibt_beim_neustart_wenn_sich_anderes_aendert(
    hass, werkbank, oberflaeche
) -> None:
    """Das eine startet gerade neu, das andere wird abgeschaltet."""
    werkbank.modul("eins", SEITE)
    werkbank.modul("zwei")
    m = await werkbank.laden(hass, "eins", "zwei")
    werkbank.S.warten = asyncio.Event()
    neu = hass.async_create_task(m.main.neustarten(m.platz("eins")))
    await _bis(lambda: m.zustand("eins") == "startet")
    da = "meine" in oberflaeche()
    aus = hass.async_create_task(m.main.schalten(m.platz("zwei"), an=False))
    await _bis(lambda: m.zustand("zwei") == "deaktiviert")
    await asyncio.sleep(0.05)
    bleibt = "meine" in oberflaeche()
    werkbank.S.warten.set()
    await asyncio.gather(neu, aus)
    assert da and bleibt


async def test_seite_eines_aufgegebenen_moduls(hass, werkbank, oberflaeche) -> None:
    werkbank.modul("eins", SEITE)
    m = await werkbank.laden(hass, "eins")
    werkbank.S.kaputt = True
    await m.main.neustarten(m.platz("eins"))
    for _ in range(3):
        await m.wecker(4000)
        await m.warten()
    assert m.zustand("eins") == "gestoert aufgegeben"
    assert "meine" not in oberflaeche()


async def test_seite_mit_veraenderten_angaben(hass, werkbank, oberflaeche) -> None:
    werkbank.modul("eins", SEITE)
    werkbank.S.angaben = {"liste": [1]}
    await werkbank.laden(hass, "eins")
    gemeldet = []
    hass.bus.async_listen(frontend.EVENT_PANELS_UPDATED, gemeldet.append)
    werkbank.S.angaben["liste"].append(2)
    werkbank.S.block.anmelden()
    await hass.async_block_till_done()
    assert gemeldet


# --- Gedächtnis ---------------------------------------------------------------


@pytest.mark.parametrize("zuerst", ["alt", "neu"])
async def test_umziehen_auf_vorhandenes(hass, werkbank, zuerst) -> None:
    """Steht unter dem neuen Namen schon etwas, gilt das. Egal, in welcher Reihenfolge."""
    werkbank.modul("geber", GEBER, speicher=["stand"], **ZIEL)
    m = await werkbank.laden(hass)
    manifest = m.main.verzeichnis.arten["geber"].manifest
    gedaechtnis = Gedaechtnis(hass, "probe")
    paare = [("alt", "veraltet"), ("neu", "gilt")]
    if zuerst == "neu":
        paare.reverse()
    gedaechtnis._daten = {"stand": dict(paare)}
    await gedaechtnis.umziehen(manifest, {"alt": "neu", "neu": "neu"})
    assert gedaechtnis.fach(manifest, "neu") == {"stand": "gilt"}


async def test_abgebrochenes_sichern_nimmt_nichts_mit(
    hass, werkbank, hass_storage
) -> None:
    """Eins bricht beim sofortigen Sichern ab, der wartende Stand des anderen ist weg.

    Das Schreiben dauert, etwa auf einer SD-Karte. So bricht der Main einen Takt ab, der
    sichert, oder ein stoppen(), das zu lange braucht.
    """
    werkbank.modul("eins", speicher=["eins"])
    werkbank.modul("zwei", speicher=["zwei"])
    m = await werkbank.laden(hass)
    eins, zwei = (m.main.verzeichnis.arten[k].manifest for k in ("eins", "zwei"))
    gedaechtnis = Gedaechtnis(hass, "probe")
    gedaechtnis.sichern(zwei, None, lambda: {"zwei": "wichtig"}, 300)
    async with gedaechtnis._store._write_lock:  # es wird gerade noch geschrieben
        aufgabe = hass.async_create_task(gedaechtnis.sofort(eins, None, {"eins": 1}))
        await asyncio.sleep(0.01)
        aufgabe.cancel()
        await asyncio.wait({aufgabe})
    await gedaechtnis.abschliessen()
    gespeichert = hass_storage.get("systempuls.probe", {}).get("data", {})
    assert gespeichert == {"eins": 1, "zwei": "wichtig"}


# --- Anfang und Ende ----------------------------------------------------------


async def test_nach_gescheitertem_beginn_geht_es_wieder(
    hass, werkbank, monkeypatch
) -> None:
    werkbank.modul("eins")
    m = await werkbank.laden(hass, "eins")
    art = verwaltung.Entitaeten

    async def kaputt(*_) -> None:
        raise RuntimeError("Absicht")

    with monkeypatch.context() as mp:
        mp.setattr(art, "aufraeumen_beim_start", kaputt)
        assert not await hass.config_entries.async_reload(m.entry.entry_id)
    assert await hass.config_entries.async_reload(m.entry.entry_id)
    await m.warten()
    assert m.zustand("eins") == "bereit"
    assert m.main.abfrage.update_interval.total_seconds() == 30


@pytest.mark.parametrize("start", range(6))
async def test_nichts_laeuft_nach_dem_entladen(hass, werkbank, start) -> None:
    """Mitten im Durcheinander entladen: Es bleiben weder Aufgaben noch Objekte."""
    _paar(werkbank, **ZIEL)
    m = await werkbank.laden(hass, ("geber", {"ziel": "X"}), "nehmer")
    main, wuerfel, tun = m.main, random.Random(start), []
    for _ in range(8):
        platz = wuerfel.choice(list(main.plaetze.values()))
        was = wuerfel.choice(
            (
                lambda p=platz: main.schalten(p, an=False),
                lambda p=platz: main.schalten(p, an=True),
                lambda p=platz: main.neustarten(p),
            )
        )
        tun.append(hass.async_create_task(was()))
        await asyncio.sleep(0)
    assert await hass.config_entries.async_unload(m.entry.entry_id)
    await asyncio.gather(*tun)
    await asyncio.sleep(0.05)
    assert not [p for p in main.plaetze.values() if p.block or p.wecker or p.laeuft]
    uebrig = {t.get_name() for t in hass._background_tasks if not t.done()}
    assert not [n for n in uebrig if n.startswith("systempuls")]


# --- Takt und Freigabe --------------------------------------------------------


async def test_wer_nur_rechnet_kommt_dran(hass, werkbank) -> None:
    werkbank.modul("rechnet", NEHMER)
    werkbank.modul("still", "class Test(Modul):\n    pass\nMODUL = Test\n")
    m = await werkbank.laden(hass, "rechnet", "still")
    assert m.main.abfrage.update_interval.total_seconds() == 30
    await m.main.schalten(m.platz("rechnet"), an=False)
    assert m.main.abfrage.update_interval is None


async def test_speichern_nur_mit_freigabe(hass, werkbank) -> None:
    """Ohne Freigabe nicht. Die laufende alte Fassung lässt sich weiter einstellen."""
    werkbank.modul("eins", einstellungen=[MODUS])
    m = await werkbank.laden(hass, "eins", freigeben=False)
    eingabe = {"werte": ["a"], "einstellungen": {"modus": "anders"}}
    platz, anzeige = m.platz("eins"), fenster.Anzeige(m.main, {}, "de")
    with pytest.raises(ModulFehler):
        await anzeige.speichern(platz.art, platz, eingabe)
    await m.main.freigeben("eins", platz.art.pruefsumme)
    werkbank.modul("eins", einstellungen=[MODUS], version="1.1.0")
    await m.main.nachsehen()
    await anzeige.speichern(platz.art, platz, eingabe)
    assert platz.wunsch.einstellungen == {"modus": "anders"}
    assert m.zustand("eins") == "bereit"


async def test_ampel_zaehlt_eine_messung_nur_einmal(hass, werkbank) -> None:
    """„Rot“ braucht zwei Messungen in Folge. Hier gab es erst eine über der Schwelle."""
    code = "class Test(Modul):\n    def lesen(self):\n        return {K: S.K}\n"
    code += "MODUL = Test\n"
    for name, key in (("ram", "belegt_prozent"), ("cpu", "auslastung")):
        eigen = code.replace("S.K", f"S.{name}").replace("K", f'"{key}"')
        werkbank.modul(name, eigen, mitgeliefert=True, werte=[{"key": key}])
    beispiel = Path(__file__).parents[2] / "beispiel/custom_components/systempuls_ampel"
    werkbank.uebernehmen(beispiel)
    werkbank.S.ram, werkbank.S.cpu = 10, 10
    werte = {"werte": ["belastung", "stufe"]}
    m = await werkbank.laden(hass, "ram", "cpu", ("ampel", werte))
    werkbank.S.ram = 99
    await m.runde()
    assert m.platz("ampel").daten.werte["stufe"] == "gelb"
    await m.main.schalten(m.platz("cpu"), an=False)
    await m.warten()
    assert m.platz("ampel").daten.werte["stufe"] == "gelb"
