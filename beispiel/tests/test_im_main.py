"""Die Belastungsampel im echten Systempuls, bedient wie über die Verwaltungsseite."""

import json
import shutil
import sys
from pathlib import Path

import pytest
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.systempuls.main.vertragspruefung import verstoesse

TRAEGER = "systempuls_ampel"
ORDNER = Path(__file__).parents[1] / "custom_components" / TRAEGER
PAKET = f"systempuls_erweiterung.{TRAEGER}"  # so heißt es, wenn Systempuls es lädt
ALLE = ["belastung", "stufe", "rot", "rot_heute"]
EINSTELLUNGEN = {
    "schwelle_gelb": 20,
    "schwelle_rot": 60,
    "ruhe": 0,
    "bewertung": "streng",
    "melden": True,
}


def test_haelt_den_vertrag_ein():
    assert verstoesse(ORDNER / "systempuls", PAKET) == []


class Seite:
    """Die Verwaltungsseite: dieselben Befehle, die der Browser schickt."""

    def __init__(self, hass, main, rechner, client, freezer) -> None:
        self.hass, self.main, self.client = hass, main, client
        self._rechner, self._uhr = rechner, freezer
        self._belegt, self._leer = 1000, 9000  # was die CPU bisher getan hat

    async def rufen(self, befehl: str, **angaben):
        """Antwort des Befehls. Scheitert er, der Satz, den der Nutzer sieht."""
        nachricht = {"type": f"systempuls/{befehl}", "sprache": "de", **angaben}
        await self.client.send_json_auto_id(nachricht)
        antwort = await self.client.receive_json()
        if befehl in ("uebersicht", "modul"):  # Abonnements: Der Stand kommt danach
            nummer = antwort["id"]
            antwort = await self.client.receive_json()
            await self.client.send_json_auto_id(
                {"type": "unsubscribe_events", "subscription": nummer}
            )
            assert (await self.client.receive_json())["success"]
            return antwort["event"]
        await self.main.warten()
        return antwort["result"] if antwort["success"] else antwort["error"]["message"]

    async def tun(self, was: str, modul: str = "ampel", **angaben):
        platz = await self.angedockt(modul)
        return await self.rufen("tun", was=was, platz=platz["platz"], **angaben)

    async def angedockt(self, modul: str = "ampel") -> dict | None:
        liste = (await self.rufen("uebersicht"))["angedockt"]
        return next((m for m in liste if m["modul"] == modul), None)

    async def verfuegbar(self, modul: str = "ampel") -> dict | None:
        liste = (await self.rufen("uebersicht"))["verfuegbar"]
        return next((m for m in liste if m["modul"] == modul), None)

    async def freigeben(self, modul: str = "ampel") -> None:
        summe = (await self.verfuegbar(modul))["pruefsumme"]
        await self.rufen("tun", was="freigeben", name=modul, pruefsumme=summe)

    async def speichern(self, **einstellungen):
        platz = await self.angedockt()
        return await self.rufen(
            "speichern",
            modul="ampel",
            platz=platz and platz["platz"],
            werte=ALLE,
            einstellungen={**EINSTELLUNGEN, **einstellungen},
        )

    async def runde(self, cpu: int = 10) -> None:
        """31 Sekunden später, also eine Abfrage weiter. cpu: Auslastung seit der letzten."""
        self._belegt += cpu * 10
        self._leer += (100 - cpu) * 10
        self._rechner.cpu(belegt=self._belegt, leer=self._leer)
        await self.main.weiter(self._uhr, 31)
        await self.rufen("uebersicht")  # sonst trennt Home Assistant nach 55 s Stille

    async def stand_von(self, modul: str = "ampel") -> dict:
        """Was die Seite zu diesem Modul zeigt."""
        platz = (await self.angedockt(modul))["platz"]
        return await self.rufen("modul", platz=platz)

    def werte(self) -> list[str]:
        """Die vier Entitäten in Home Assistant."""
        return [
            self.hass.states.get(f"{art}.rechner_load_light_{name}").state
            for art, name in (
                ("sensor", "load"),
                ("sensor", "level"),
                ("binary_sensor", "red"),
                ("sensor", "red_today"),
            )
        ]


WEG = ["unavailable"] * 4


@pytest.fixture
async def seite(hass, rechner, werkbank, hass_ws_client, freezer) -> Seite:
    """Systempuls mit ram (25 % belegt) und cpu. Die Ampel liegt da, mehr nicht."""
    assert await async_setup_component(hass, "websocket_api", {})
    hass.config.components.add("frontend")  # sonst gibt es keine Verwaltungsseite
    werkbank.mit_den_echten()
    werkbank.uebernehmen(ORDNER)
    main = await werkbank.laden(
        hass,
        ("ram", {"werte": ["belegt_prozent"]}),
        ("cpu", {"werte": ["auslastung"]}),
        freigeben=False,
    )
    return Seite(hass, main, rechner, await hass_ws_client(hass), freezer)


@pytest.fixture
async def ampel(seite) -> Seite:
    """Dasselbe mit freigegebener und angedockter Ampel, die schon Werte hat."""
    await seite.freigeben()
    await seite.speichern()
    await seite.runde()
    return seite


async def test_gefunden_aber_nicht_ohne_freigabe_geladen(seite):
    gefunden = await seite.verfuegbar()
    assert (gefunden["titel"], gefunden["version"]) == ("Belastungsampel", "1.0.0")
    assert gefunden["herkunft"] == TRAEGER
    assert gefunden["freigegeben"] is False
    formular = await seite.rufen("formular", modul="ampel")
    assert formular == "Wartet auf deine Freigabe."
    await seite.runde()
    assert await seite.angedockt() is None
    assert not [name for name in sys.modules if name.startswith(PAKET)]


async def test_andocken_und_werte(seite):
    await seite.freigeben()
    assert (await seite.verfuegbar())["freigegeben"] is True
    formular = await seite.rufen("formular", modul="ampel")
    assert [e["wert"] for e in formular["einstellungen"]] == [
        70,
        90,
        300,
        "normal",
        True,
    ]

    assert await seite.speichern() is None
    await seite.runde(cpu=10)  # ram liegt bei 25 %, cpu bei 10 %
    assert (await seite.angedockt())["zustand"] == "bereit"
    assert seite.werte() == ["25.0", "gelb", "off", "0"]
    await seite.runde(cpu=80)
    assert seite.werte() == ["80.0", "rot", "on", "1"]
    protokoll = (await seite.stand_von())["protokoll"]
    assert [z["text"] for z in protokoll if "rot geworden" in z["text"]]


async def test_einstellungen_aendern(ampel):
    seit = (await ampel.stand_von())["technik"]["seit"]
    assert await ampel.speichern(schwelle_gelb=30) is None
    await ampel.runde()
    assert ampel.werte() == ["25.0", "gruen", "off", "0"]
    technik = (await ampel.stand_von())["technik"]
    assert (technik["seit"], technik["neustarts"]) == (seit, 0)  # ohne Neustart
    assert "schwelle_rot" in await ampel.speichern(schwelle_rot=101)


async def test_seite_knopf_selbsttest_und_diagnose(ampel):
    await ampel.runde(cpu=80)
    ansicht = (await ampel.stand_von())["ansicht"]
    assert [teil["art"] for teil in ansicht] == ["status", "tabelle", "diagramm"]
    assert (ansicht[0]["wert"], ansicht[0]["stufe"]) == ("Red", "fehler")

    antwort = await ampel.tun("aktion", name="zuruecksetzen")
    assert antwort == "The counter is back to 0"
    await ampel.runde(cpu=80)
    assert ampel.werte()[3] == "0"
    assert all(punkt["gut"] for punkt in await ampel.tun("pruefen"))
    platz = (await ampel.angedockt())["platz"]
    diagnose = await ampel.rufen("diagnose", platz=platz)
    assert diagnose["quellen"] == {"ram": 25.0, "cpu": 80.0}


async def test_ram_deaktivieren(ampel):
    assert ampel.werte()[0] == "25.0"
    await ampel.tun("deaktivieren", "ram")
    await ampel.runde(cpu=10)
    assert ampel.werte() == ["10.0", "gruen", "off", "0"]
    assert (await ampel.angedockt())["zustand"] == "eingeschraenkt"
    hinweise = [
        t for t in (await ampel.stand_von())["ansicht"] if t["art"] == "hinweis"
    ]
    assert [h["text"] for h in hinweise] == ["No values from RAM"]

    await ampel.tun("deaktivieren", "cpu")
    await ampel.runde()
    assert ampel.werte() == WEG

    await ampel.tun("aktivieren", "ram")
    await ampel.runde()  # sie misst nichts selbst und kommt doch weiter dran
    assert ampel.werte()[0] == "25.0"


HOERER = """
class Hoerer(Modul):
    def lesen(self):
        return {"a": 1}

    async def ereignis_empfangen(self, von, name, daten):
        S.log.append((von, name, daten["belastung"]))
        S.log.append(await self.main.dienst_rufen("ampel", "stand"))

MODUL = Hoerer
"""


async def test_andere_module_hoeren_und_fragen(ampel):
    """Ereignis und Dienst, benutzt von einer zweiten Erweiterung."""
    werkbank = ampel.main.werkbank
    braucht = {"ampel": {"werte": [], "ereignisse": ["rot"]}}
    werkbank.modul("hoerer", HOERER, abhaengigkeiten=braucht)
    await ampel.rufen("tun", was="nachsehen")
    await ampel.freigeben("hoerer")
    await ampel.rufen("speichern", modul="hoerer", werte=["a"], einstellungen={})
    await ampel.runde(cpu=80)
    await ampel.runde(cpu=80)
    ereignis, stand = werkbank.S.log
    assert ereignis == ("ampel", "rot", 80.0)
    assert stand == {"belastung": 80.0, "stufe": "rot", "rot": True, "rot_heute": 1}


async def test_deaktivieren_aktivieren_neu_laden(ampel):
    await ampel.runde(cpu=80)
    await ampel.tun("deaktivieren")
    await ampel.runde(cpu=10)
    assert ampel.werte() == WEG
    await ampel.tun("aktivieren")
    await ampel.runde(cpu=10)
    assert ampel.werte() == ["25.0", "gelb", "off", "1"]

    # Wie ein Neustart von Home Assistant
    assert await ampel.hass.config_entries.async_reload(ampel.main.entry.entry_id)
    await ampel.runde(cpu=10)
    await ampel.runde(cpu=10)
    assert ampel.werte() == ["25.0", "gelb", "off", "1"]


async def test_aktualisieren(ampel):
    """Eine neue Fassung braucht eine neue Freigabe, danach läuft sie ohne Neustart."""
    await ampel.runde(cpu=80)
    await ampel.runde(cpu=10)
    datei = ampel.main.werkbank.fremde / TRAEGER / "systempuls/modul.json"
    text = datei.read_text("utf-8").replace('"version": "1.0.0"', '"version": "1.0.1"')
    datei.write_text(text, "utf-8")
    await ampel.rufen("tun", was="nachsehen")
    alt = await ampel.angedockt()
    assert (alt["version"], alt["neu"]["version"]) == ("1.0.0", "1.0.1")
    summe = alt["neu"]["pruefsumme"]
    await ampel.rufen("tun", was="freigeben", name="ampel", pruefsumme=summe)
    await ampel.runde(cpu=10)
    assert (await ampel.angedockt())["version"] == "1.0.1"
    assert ampel.werte() == ["25.0", "gelb", "off", "1"]


async def test_entfernen_laesst_nichts_uebrig(ampel, hass_storage):
    def spuren() -> list[str]:
        entitaeten = er.async_get(ampel.hass).entities.values()
        eintrag = ampel.main.entry.entry_id
        geraete = dr.async_entries_for_config_entry(dr.async_get(ampel.hass), eintrag)
        gespeichert = [
            key
            for key, inhalt in hass_storage.items()
            if key.startswith("systempuls") and "rot_heute" in json.dumps(inhalt)
        ]
        return [
            *(e.entity_id for e in entitaeten if "load_light" in e.entity_id),
            *(g.name for g in geraete if "Load light" in (g.name or "")),
            *(s for s in ampel.hass.states.async_entity_ids() if "load_light" in s),
            *gespeichert,
        ]

    vorher = [(await ampel.stand_von(m))["technik"]["seit"] for m in ("ram", "cpu")]
    await ampel.runde(cpu=80)
    await ampel.tun("deaktivieren")  # dabei wird gesichert
    assert len(spuren()) >= 9  # 4 Entitäten, ihre Zustände und der Zähler
    await ampel.tun("entfernen")
    await ampel.runde()
    assert spuren() == []
    assert await ampel.angedockt() is None
    assert (await ampel.verfuegbar())["titel"] == "Belastungsampel"

    # ram und cpu haben davon nichts gemerkt
    for modul, seit in zip(("ram", "cpu"), vorher, strict=True):
        assert (await ampel.angedockt(modul))["zustand"] == "bereit"
        technik = (await ampel.stand_von(modul))["technik"]
        assert (technik["seit"], technik["neustarts"]) == (seit, 0)

    # Auch die Dateien weg, wie nach dem Deinstallieren
    shutil.rmtree(ampel.main.werkbank.fremde / TRAEGER)
    await ampel.rufen("tun", was="nachsehen")
    assert await ampel.verfuegbar() is None
