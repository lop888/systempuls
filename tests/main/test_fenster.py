"""Die Verwaltungsseite: Übersicht, Dialog und alle Knöpfe, dazu Reparaturen und Diagnose."""

from __future__ import annotations

import json

import pytest
from homeassistant.components import frontend
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.systempuls.const import CONF_FREIGABEN, DOMAIN
from custom_components.systempuls.main import verzeichnis
from custom_components.systempuls.main.fenster import SEITE

ZIELE = """
class Test(Modul):
    @classmethod
    def ziele(cls):
        return {"x": Ziel(name="Ix", messwert=20, einheit="°C"), "y": Ziel(name="Ypsilon")}
    @classmethod
    def kann(cls, ziel=None):
        return {"a", "b"} if ziel == "x" else {"b"}
    @classmethod
    def zielname(cls, ziel):
        return {"x": "Ix", "y": "Ypsilon"}[ziel]
    def lesen(self):
        return {"a": 1, "b": 2}
    def ansicht(self):
        return [
            Status("Lage", 5, "gut"),
            Hinweis("Achtung"),
            Tabelle(["Name", "Wert"], [["x", 1.5], ["y", None]], "Tafel"),
            Diagramm([(0, 1), (3600, None), (7200, 3)], "°C", "Verlauf"),
        ]
    async def aktion(self, name):
        return f"{name} {self.ziel}"
    def diagnose(self):
        return {"ort": self.ziel}
MODUL = Test
"""
STECKBRIEF = {
    "mehrfach": True,
    "ziel": {"feld": "ort", "aenderbar": True},
    "aktionen": ["los"],
    "einstellungen": [
        {"key": "grenze", "art": "zahl", "vorgabe": 5, "min": 1, "max": 9},
        {
            "key": "farbe",
            "art": "auswahl",
            "vorgabe": "rot",
            "optionen": ["rot", "blau"],
        },
    ],
    "texte": {
        "de": {
            "name": "Eins",
            "ziel": "Ort",
            "werte": {"a": "Alpha", "b": "Beta"},
            "aktionen": {"los": "Los geht's"},
            "einstellungen": {
                "grenze": {"name": "Grenze", "hilfe": "Ab wann"},
                "farbe": {"name": "Farbe", "optionen": {"rot": "Rot", "blau": "Blau"}},
            },
        }
    },
}


@pytest.fixture
async def oberflaeche(hass) -> None:
    assert await async_setup_component(hass, "http", {})
    hass.http.app._router.freeze = lambda: None
    hass.data[frontend.DATA_EXTRA_MODULE_URL] = frontend.UrlManager(
        lambda art, url: None, []
    )
    hass.config.components.add("frontend")


@pytest.fixture
def seite(hass, oberflaeche, werkbank, hass_ws_client):
    """seite(module…) lädt Systempuls und gibt eine Verbindung zurück, wie die Seite sie hat."""

    class Seite:
        async def laden(self, *module, **mehr):
            self.m = await werkbank.laden(hass, *module, **mehr)
            self.ws = await hass_ws_client(hass)
            self.nr = 0
            return self

        async def fragen(self, typ, **angaben):
            self.nr += 1
            befehl = {"id": self.nr, "type": f"systempuls/{typ}", "sprache": "de"}
            await self.ws.send_json(befehl | angaben)
            while (antwort := await self.ws.receive_json())["id"] != self.nr:
                pass
            await hass.async_block_till_done()
            return antwort

        async def tun(self, was, **angaben):
            antwort = await self.fragen("tun", was=was, **angaben)
            assert antwort["success"], antwort
            return antwort["result"]

        async def stand(self, typ="uebersicht", **angaben):
            """Das erste Ereignis eines Abonnements."""
            assert (await self.fragen(typ, **angaben))["success"]
            while "event" not in (antwort := await self.ws.receive_json()):
                pass
            return antwort["event"]

    return Seite()


@pytest.mark.pflicht(1)
async def test_uebersicht(hass, werkbank, seite) -> None:
    """Tabelle mit Modul, Version, Datum, Zustand und Kompatibilität."""
    werkbank.modul("eins", ZIELE, **STECKBRIEF)
    werkbank.modul("eigen", mitgeliefert=True, version="0.4.0")
    werkbank.modul("zu_neu".replace("_", ""), schnittstelle="9.0")
    s = await seite.laden(("eins", {"ort": "x"}), "eigen", optionen={"deaktiviert": []})
    stand = await s.stand()
    json.dumps(stand)
    assert stand["main"]["schnittstelle"] == "1.0" and stand["main"]["intervall"] == 30
    eins, eigen = stand["angedockt"]
    assert (eins["titel"], eins["version"], eins["datum"]) == (
        "Eins",
        "1.0.0",
        "2026-12-31",
    )
    assert (eins["zustand"], eins["zustand_text"]) == ("bereit", "Betriebsbereit")
    assert eins["passt"] and eins["herkunft"] == "traeger_eins"
    assert eigen["herkunft"] is None and eigen["pruefsumme"] is None
    assert "entfernen" in eins["kann"] and "aktivieren" not in eins["kann"]
    frei = {m["modul"]: m for m in stand["verfuegbar"]}
    assert set(frei) == {"eins", "zuneu"}  # „eigen“ gibt es nur einmal
    assert not frei["zuneu"]["passt"]
    assert frei["zuneu"]["grund"] == "Braucht die Schnittstelle 9.0, hier ist 1.0."
    assert stand["texte"]["angedockt"] == "Angedockte Module"


async def test_einzelheiten(hass, werkbank, seite) -> None:
    werkbank.modul("eins", ZIELE, **STECKBRIEF)
    s = await seite.laden(("eins", {"ort": "x"}))
    d = await s.stand("modul", platz="unter0eins")
    assert d["entitaeten"] == [
        {"name": "Alpha", "entitaet": "sensor.rechner_eins_alpha"},
        {"name": "Beta", "entitaet": "sensor.rechner_eins_beta"},
    ]
    assert [e["art"] for e in d["ansicht"]] == [
        "status",
        "hinweis",
        "tabelle",
        "diagramm",
    ]
    assert d["ansicht"][3]["punkte"] == [[0, 1], [3600, None], [7200, 3]]
    assert d["aktionen"] == [{"name": "los", "text": "Los geht's"}]
    assert [z["zustand"] for z in d["protokoll"]] == ["bereit", "startet"]
    assert await s.tun("aktion", platz="unter0eins", name="los") == "los x"
    diagnose = await s.fragen("diagnose", platz="unter0eins")
    assert diagnose["result"] == {"ort": "x"}
    punkte = await s.tun("pruefen", platz="unter0eins")
    assert [(p["name"], p["gut"]) for p in punkte] == [
        ("Läuft", True),
        ("Antwortet", True),
        ("Alle angehakten Werte messbar", True),
    ]


async def test_andocken_und_aendern(hass, werkbank, seite) -> None:
    """Der ganze Weg über den Dialog: Ziel, Werte, Einstellungen."""
    werkbank.modul("eins", ZIELE, **STECKBRIEF)
    s = await seite.laden()
    f = (await s.fragen("formular", modul="eins"))["result"]
    assert f["ziel"]["name"] == "Ort" and f["ziel"]["gewaehlt"] == "x"
    texte = [o["text"] for o in f["ziel"]["optionen"]]
    assert texte == ["Ix (20 °C)", "Ypsilon"]
    assert [(w["name"], w["an"]) for w in f["werte"]] == [
        ("Alpha", True),
        ("Beta", True),
    ]
    f = (await s.fragen("formular", modul="eins", ziel="y"))["result"]
    assert [w["key"] for w in f["werte"]] == ["b"]
    grenze, farbe = f["einstellungen"]
    assert (grenze["name"], grenze["hilfe"], grenze["wert"]) == ("Grenze", "Ab wann", 5)
    assert farbe["optionen"][1] == {"wert": "blau", "text": "Blau"}

    neu = {"modul": "eins", "ziel": "x", "werte": ["a"], "einstellungen": {"grenze": 7}}
    assert (await s.fragen("speichern", **neu))["success"]
    platz = s.m.platz("eins")
    sub = s.m.entry.subentries[platz.key]
    assert (sub.title, sub.unique_id) == ("Eins Ix", "eins:x")
    assert dict(sub.data) == {"ort": "x", "werte": ["a"], "grenze": 7, "farbe": "rot"}
    assert s.m.zustand("eins") == "bereit"
    assert hass.states.get("sensor.rechner_eins_ix_alpha").state == "1"

    # Dasselbe Ziel geht kein zweites Mal
    f = (await s.fragen("formular", modul="eins"))["result"]
    assert [o["wert"] for o in f["ziel"]["optionen"]] == ["y"]
    assert not (await s.fragen("speichern", **neu))["success"]

    anders = {**neu, "platz": platz.key, "ziel": "y", "werte": ["b"]}
    assert (await s.fragen("speichern", **anders))["success"]
    sub = s.m.entry.subentries[platz.key]
    assert (sub.title, sub.unique_id) == ("Eins Ypsilon", "eins:y")
    assert platz.block.ziel == "y" and s.m.zustand("eins") == "bereit"
    assert hass.states.get("sensor.rechner_eins_ix_alpha") is None


@pytest.mark.pflicht(6)
@pytest.mark.parametrize(
    ("eingabe", "satz"),
    [
        ({"werte": []}, "Bitte mindestens einen Wert anhaken."),
        ({"werte": ["quatsch"]}, "Bitte mindestens einen Wert anhaken."),
        ({"ziel": "z"}, "Diese Hardware liefert dafür keine Werte."),
        ({"einstellungen": {"grenze": 50}}, "Eine Einstellung fehlt oder passt nicht"),
        (
            {"einstellungen": {"farbe": "grün"}},
            "Eine Einstellung fehlt oder passt nicht",
        ),
        ({"modul": "gibtesnicht"}, "Die Dateien von „gibtesnicht“ fehlen."),
    ],
)
async def test_falsche_eingaben(hass, werkbank, seite, eingabe, satz) -> None:
    """Auch an der Seite vorbei geschickt kommt nichts Falsches in den Eintrag."""
    werkbank.modul("eins", ZIELE, **STECKBRIEF)
    s = await seite.laden()
    gut = {"modul": "eins", "ziel": "x", "werte": ["a"], "einstellungen": {}}
    antwort = await s.fragen("speichern", **gut | eingabe)
    assert not antwort["success"] and satz in antwort["error"]["message"]
    assert not s.m.entry.subentries


async def test_knoepfe(hass, werkbank, seite) -> None:
    werkbank.modul("eins")
    s = await seite.laden("eins")
    m, platz = s.m, s.m.platz("eins")
    await s.tun("deaktivieren", platz=platz.key)
    assert m.zustand("eins") == "deaktiviert"
    await s.tun("aktivieren", platz=platz.key)
    assert m.zustand("eins") == "bereit"
    alt = platz.block
    await s.tun("neustarten", platz=platz.key)
    assert m.zustand("eins") == "bereit" and platz.block is not alt
    await s.tun("intervall", sekunden=60)
    assert m.main.abfrage.update_interval.total_seconds() == 60
    assert platz.zugang.intervall == 60 and platz.block is not None
    assert not (await s.fragen("tun", was="intervall", sekunden=1))["success"]
    await s.tun("entfernen", platz=platz.key)
    assert m.main.plaetze == {} and not m.entry.subentries
    antwort = await s.fragen("tun", was="neustarten", platz=platz.key)
    assert not antwort["success"]


async def test_erweiterung_ueber_die_seite(hass, werkbank, seite) -> None:
    """Installieren, nachsehen, freigeben, andocken, aktualisieren, entfernen."""
    s = await seite.laden()
    werkbank.modul("eins")
    await s.tun("nachsehen")
    (frei,) = (await s.stand())["verfuegbar"]
    assert frei["modul"] == "eins" and not frei["freigegeben"]
    # Ohne Freigabe verrät schon der Dialog nichts, denn dafür liefe Programmcode
    antwort = await s.fragen("formular", modul="eins")
    assert antwort["error"]["message"] == "Wartet auf deine Freigabe."
    antwort = await s.fragen("tun", was="freigeben", name="eins", pruefsumme="falsch")
    assert not antwort["success"]
    await s.tun("freigeben", name="eins", pruefsumme=frei["pruefsumme"])
    neu = {"modul": "eins", "werte": ["a"], "einstellungen": {}}
    assert (await s.fragen("speichern", **neu))["success"]
    assert s.m.zustand("eins") == "bereit"

    ordner = werkbank.modul("eins", version="2.0.0")
    await s.tun("nachsehen")
    (zeile,) = (await s.stand())["angedockt"]
    assert zeile["version"] == "1.0.0" and zeile["neu"]["version"] == "2.0.0"
    await s.tun("freigeben", name="eins", pruefsumme=zeile["neu"]["pruefsumme"])
    (zeile,) = (await s.stand())["angedockt"]
    assert zeile["version"] == "2.0.0" and zeile["neu"] is None
    assert s.m.entry.options[CONF_FREIGABEN]["eins"] == verzeichnis.pruefsumme(ordner)


async def test_nur_fuer_administratoren(
    hass, werkbank, seite, hass_ws_client, hass_read_only_access_token
) -> None:
    werkbank.modul("eins")
    await seite.laden("eins")
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    befehle = [
        {"type": "systempuls/uebersicht"},
        {"type": "systempuls/modul", "platz": "unter0eins"},
        {"type": "systempuls/diagnose", "platz": "unter0eins"},
        {"type": "systempuls/formular", "modul": "eins"},
        {
            "type": "systempuls/speichern",
            "modul": "eins",
            "werte": [],
            "einstellungen": {},
        },
        {"type": "systempuls/tun", "was": "entfernen", "platz": "unter0eins"},
    ]
    for nr, befehl in enumerate(befehle, 1):
        await ws.send_json({"id": nr, "sprache": "de", **befehl})
        antwort = await ws.receive_json()
        assert not antwort["success"] and antwort["error"]["code"] == "unauthorized"
    assert seite.m.entry.subentries
    panel = hass.data[frontend.DATA_PANELS][SEITE]
    assert panel.require_admin and panel.config_panel_domain == DOMAIN
    assert panel.sidebar_title is None


async def test_seite_uebersteht_das_neuladen(hass, werkbank, seite) -> None:
    """Das Abonnement hängt nicht am alten Main. Danach kommt der Stand des neuen."""
    werkbank.modul("eins")
    s = await seite.laden("eins")
    await s.stand()
    assert await hass.config_entries.async_reload(s.m.entry.entry_id)
    await hass.async_block_till_done()
    while (antwort := await s.ws.receive_json()).get("event") is None:
        pass
    assert antwort["event"]["angedockt"][0]["zustand"] in ("bereit", "startet", "endet")
    assert SEITE in hass.data[frontend.DATA_PANELS]
    assert await hass.config_entries.async_remove(s.m.entry.entry_id)
    assert SEITE not in hass.data[frontend.DATA_PANELS]


@pytest.mark.pflicht(17)
async def test_eigene_seite_und_karte(hass, werkbank, seite) -> None:
    """Was ein Modul anmeldet, bleibt beim Neuladen stehen und geht mit dem Modul."""
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    async def starten(self):
        adresse = await self.main.dateien_ausliefern()
        self.main.skript_laden(f"{adresse}/karte.js")
        self.main.seite_anmelden("meine-seite", "x-seite", f"{adresse}/karte.js",
                                 titel="Meine", symbol="mdi:star", angaben={"x": 1})
MODUL = Test
""",
        dateien={"www/karte.js": "// hallo"},
        werte=[],
    )
    s = await seite.laden("eins")
    m, platz = s.m, s.m.platz("eins")
    panele, skripte = (
        hass.data[frontend.DATA_PANELS],
        hass.data["frontend_extra_module_url"],
    )
    url = next(iter(skripte.urls))
    assert url.startswith("/systempuls_modul/traeger_eins/karte.js?v=1.0.0-")
    assert panele["meine-seite"].config["x"] == 1
    entfernt = []
    hass.bus.async_listen("panels_updated", lambda e: entfernt.append(dict(panele)))
    await m.main.neustarten(platz)
    assert await hass.config_entries.async_reload(m.entry.entry_id)
    await hass.async_block_till_done()
    assert all("meine-seite" in stand for stand in entfernt)
    assert list(skripte.urls) == [url]
    await m.main.schalten(m.platz("eins"), an=False)
    assert "meine-seite" not in panele and not skripte.urls
    await m.main.schalten(m.platz("eins"), an=True)
    assert "meine-seite" in panele and list(skripte.urls) == [url]
    m.hass.config_entries.async_remove_subentry(m.entry, platz.key)
    await m.warten()
    assert "meine-seite" not in panele and not skripte.urls


async def test_fremde_seite_bleibt(hass, werkbank, seite) -> None:
    """Ein Modul kann keine Seite von Home Assistant überschreiben."""
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    async def starten(self):
        self.main.seite_anmelden("lovelace", "x-seite", "/x.js")
MODUL = Test
""",
        werte=[],
    )
    frontend.async_register_built_in_panel(hass, "lovelace")
    s = await seite.laden("eins")
    assert s.m.zustand("eins") == "gestoert start"
    assert hass.data[frontend.DATA_PANELS]["lovelace"].component_name == "lovelace"


async def _beheben(hass, client, nummer) -> dict:
    """So klickt der Nutzer auf „Beheben“ und dann auf „Absenden“."""
    antwort = await client.post(
        "/api/repairs/issues/fix", json={"handler": DOMAIN, "issue_id": nummer}
    )
    schritt = await antwort.json()
    assert schritt["step_id"] == "confirm", schritt
    antwort = await client.post(
        f"/api/repairs/issues/fix/{schritt['flow_id']}", json={}
    )
    await hass.async_block_till_done()
    return await antwort.json()


async def test_reparaturen(hass, werkbank, seite, hass_client) -> None:
    """Aufgegebenes Modul neu starten, geänderte Erweiterung freigeben."""
    werkbank.modul(
        "eins",
        """
class Test(Modul):
    def lesen(self):
        if S.kaputt:
            raise RuntimeError("Fehler")
        return {"a": 1, "b": 2}
MODUL = Test
""",
    )
    werkbank.modul("zwei")
    werkbank.S.kaputt = False
    freigaben = werkbank.freigaben() | {"zwei": "alt"}
    s = await seite.laden("eins", "zwei", optionen={CONF_FREIGABEN: freigaben})
    assert await async_setup_component(hass, "repairs", {})
    client = await hass_client()
    platz = s.m.platz("eins")
    werkbank.S.kaputt = True
    platz.neustarts.versuche = 3
    for _ in range(3):
        await s.m.runde()
    assert s.m.zustand("eins") == "gestoert aufgegeben"
    werkbank.S.kaputt = False
    assert (await _beheben(hass, client, f"aufgegeben_{platz.key}"))[
        "type"
    ] == "create_entry"
    assert s.m.zustand("eins") == "bereit"

    assert s.m.zustand("zwei") == "wartet freigabe"
    nummer = "freigabe_unter1zwei"
    assert (await _beheben(hass, client, nummer))["type"] == "create_entry"
    assert s.m.zustand("zwei") == "bereit"
    assert not [i for i in ir.async_get(hass).issues.values() if i.domain == DOMAIN]


async def test_diagnose_zum_herunterladen(hass, werkbank, seite) -> None:
    from custom_components.systempuls.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    werkbank.modul("eins", ZIELE, **STECKBRIEF)
    werkbank.modul("zwei", ZIELE.replace('{"ort": self.ziel}', "1 / 0"), **STECKBRIEF)
    s = await seite.laden(("eins", {"ort": "x"}), ("zwei", {"ort": "x"}))
    d = await async_get_config_entry_diagnostics(hass, s.m.entry)
    json.dumps(d)
    module = {x["titel"]: x for x in d["module"] if x["titel"] != "Board"}
    assert module["Eins"]["zustand"] == "bereit"
    assert module["Eins"]["eigene"] == {"ort": "x"}
    assert "ZeroDivisionError" in module["Zwei"]["eigene"]["fehler"]


async def test_andocken_nicht_ohne_freigabe(hass, werkbank, seite) -> None:
    werkbank.modul("eins")
    s = await seite.laden(freigeben=False)
    antwort = await s.fragen("speichern", modul="eins", werte=["a"], einstellungen={})
    assert antwort["error"]["message"] == "Wartet auf deine Freigabe."
    assert not s.m.entry.subentries
