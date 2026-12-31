"""Die Belastungsampel allein auf dem Prüfstand, ohne Home Assistant."""

import json
from datetime import datetime
from pathlib import Path

import pytest
from custom_components.systempuls_ampel.systempuls import modul
from custom_components.systempuls_ampel.systempuls.modul import MODUL

from custom_components.systempuls.gemeinsam import (
    Diagramm,
    Hinweis,
    Lieferung,
    Status,
    Tabelle,
)
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand

ORDNER = Path(modul.__file__).parent
MANIFEST = json.loads((ORDNER / "modul.json").read_text("utf-8"))
NICHTS = {"belastung": None, "stufe": None, "rot": None, "rot_heute": None}


async def aufbauen(gespeichert=None, **einstellungen) -> Pruefstand:
    """Ein laufendes Modul. Ohne andere Angabe wird es sofort rot, das hält die Tests kurz."""
    alle = {"bewertung": "streng", **einstellungen}
    stand = Pruefstand(MODUL, einstellungen=alle, gespeichert=gespeichert)
    await stand.starten()
    return stand


async def messen(stand: Pruefstand, ram=None, cpu=None) -> dict:
    """Eine Runde: Erst liefern die anderen Module, dann ist die Ampel dran."""
    for von, key, wert in (("ram", "belegt_prozent", ram), ("cpu", "auslastung", cpu)):
        werte = {} if wert is None else {key: wert}
        await stand.block.daten_empfangen(Lieferung(von, None, werte))
    return dict((await stand.abfragen()).werte)


def bausteine(stand: Pruefstand, art: type) -> list:
    return [teil for teil in stand.block.ansicht() if isinstance(teil, art)]


async def test_der_hoehere_zaehlt():
    stand = await aufbauen()
    assert (await messen(stand, ram=40, cpu=20))["belastung"] == 40
    assert (await messen(stand, ram=40, cpu=60))["belastung"] == 60


@pytest.mark.parametrize(
    ("belastung", "stufe"),
    [(0, "gruen"), (69.9, "gruen"), (70, "gelb"), (89.9, "gelb"), (90, "rot")],
)
async def test_stufen(belastung, stufe):
    werte = await messen(await aufbauen(), ram=belastung)
    assert (werte["stufe"], werte["rot"]) == (stufe, stufe == "rot")


async def test_eins_fehlt():
    stand = await aufbauen()
    assert (await messen(stand, ram=40))["belastung"] == 40
    assert stand.block.status_abfragen() == "Keine Werte von CPU"
    assert (await messen(stand, cpu=30))["belastung"] == 30
    assert stand.block.status_abfragen() == "Keine Werte von RAM"
    await messen(stand, ram=40, cpu=30)
    assert stand.block.status_abfragen() is None


async def test_beide_fehlen():
    stand = await aufbauen()
    assert await messen(stand) == NICHTS
    await messen(stand, ram=95)
    assert await messen(stand) == NICHTS
    assert stand.block.status_abfragen() == "Keine Werte von RAM, CPU"


async def test_rot_zaehlt_und_meldet_einmal(freezer):
    stand = await aufbauen(ruhe=0)
    for _ in range(3):
        assert (await messen(stand, ram=95))["rot_heute"] == 1
        freezer.tick(30)
    assert stand.ereignisse == [("rot", {"belastung": 95})]
    await messen(stand, ram=10)
    assert (await messen(stand, ram=95))["rot_heute"] == 2
    assert len(stand.ereignisse) == 2


async def test_ruhe_nach_rot(freezer):
    stand = await aufbauen(ruhe=60)
    await messen(stand, ram=95)
    for sekunden, erwartet in ((30, 1), (59, 1), (60, 2)):
        await messen(stand, ram=10)
        freezer.tick(sekunden)
        werte = await messen(stand, ram=95)
        assert (werte["rot"], werte["rot_heute"]) == (True, erwartet)
    assert len(stand.ereignisse) == 2


async def test_normal_wartet_die_zweite_messung_ab():
    stand = await aufbauen(bewertung="normal")
    assert (await messen(stand, ram=95))["stufe"] == "gelb"
    await messen(stand, ram=10)
    assert (await messen(stand, ram=95))["stufe"] == "gelb"
    await messen(stand)  # eine Lücke unterbricht die Folge auch
    assert (await messen(stand, ram=95))["stufe"] == "gelb"
    assert (await messen(stand, ram=95))["stufe"] == "rot"


async def test_nicht_melden():
    stand = await aufbauen(melden=False)
    assert (await messen(stand, ram=95))["rot_heute"] == 1
    assert stand.ereignisse == []


async def test_einstellungen_im_betrieb():
    stand = await aufbauen()
    assert (await messen(stand, ram=50))["stufe"] == "gruen"
    neu = {**stand.block.einstellungen, "schwelle_gelb": 30, "schwelle_rot": 45}
    assert await stand.block.konfigurieren(neu) is True
    assert (await messen(stand, ram=50))["stufe"] == "rot"


async def test_vertauschte_schwellen():
    stand = await aufbauen(schwelle_gelb=90, schwelle_rot=50)
    assert (await messen(stand, ram=40, cpu=1))["stufe"] == "gruen"
    assert (await messen(stand, ram=60, cpu=1))["stufe"] == "rot"
    assert bausteine(stand, Hinweis) == [
        Hinweis("„Gelb ab“ liegt nicht unter „Rot ab“")
    ]
    punkte = {p.name: p.gut for p in await stand.block.selbsttest()}
    assert punkte == {"ram": True, "cpu": True, "schwellen": False}


async def test_mitternacht(freezer):
    freezer.move_to(datetime(2026, 12, 31, 23, 59, 30).astimezone())
    stand = await aufbauen(ruhe=0)
    assert (await messen(stand, ram=95))["rot_heute"] == 1
    freezer.tick(60)  # immer noch rot, aber nicht erst heute geworden
    werte = await messen(stand, ram=95)
    assert (werte["rot"], werte["rot_heute"]) == (True, 0)
    await messen(stand, ram=10)
    assert (await messen(stand, ram=95))["rot_heute"] == 1


async def test_neustart(freezer):
    freezer.move_to(datetime(2026, 12, 31, 12).astimezone())
    stand = await aufbauen()
    await messen(stand, ram=95)
    # Auch bei einem Absturz ist der Zähler da, das Sichern ist schon beauftragt
    assert stand.speicherstand()["ampel"]["rot_heute"] == 1
    await stand.stoppen()

    freezer.tick(60)  # innerhalb der Ruhe: dasselbe Rot wie vorher
    neu = await aufbauen(stand.gespeichert)
    assert (await messen(neu, ram=95))["rot_heute"] == 1
    assert neu.ereignisse == []
    await neu.stoppen()

    freezer.tick(86400)
    assert (await messen(await aufbauen(neu.gespeichert), ram=10))["rot_heute"] == 0


@pytest.mark.parametrize("kaputt", ["x", {}, {"tag": "", "rot_heute": "x"}])
async def test_gespeichertes_ist_unbrauchbar(kaputt):
    stand = await aufbauen({"ampel": kaputt})
    assert stand.aufgehoben
    assert (await messen(stand, ram=95))["rot_heute"] == 1


async def test_zuruecksetzen():
    stand = await aufbauen()
    await messen(stand, ram=95)
    assert await stand.block.aktion("zuruecksetzen") == "Der Zähler steht wieder auf 0"
    assert stand.speicherstand()["ampel"]["rot_heute"] == 0
    assert (await messen(stand, ram=95))["rot_heute"] == 0


async def test_dienst():
    stand = await aufbauen()
    assert await stand.dienste["stand"]() == NICHTS
    werte = await messen(stand, ram=95)
    assert await stand.dienste["stand"]() == werte


async def test_ansicht(freezer):
    stand = await aufbauen()
    beginn = datetime.now().timestamp()
    await messen(stand, ram=95, cpu=20)
    freezer.tick(30)
    await messen(stand)
    freezer.tick(30)
    await messen(stand, cpu=20)
    assert bausteine(stand, Status) == [Status("Ampel", "Grün", "gut")]
    assert bausteine(stand, Hinweis) == [Hinweis("Keine Werte von RAM")]
    assert bausteine(stand, Tabelle)[0].zeilen == [("RAM", None), ("CPU", 20)]
    punkte = [(beginn, 95), (beginn + 30, None), (beginn + 60, 20)]
    assert bausteine(stand, Diagramm)[0].punkte == punkte


async def test_verlauf_zeigt_pausen_und_endet_nach_einer_stunde(freezer):
    stand = await aufbauen()
    await messen(stand, ram=10)
    freezer.tick(1800)  # so lange kam keine Abfrage
    await messen(stand, ram=20)
    assert [w for _, w in bausteine(stand, Diagramm)[0].punkte] == [10, None, 20]
    freezer.tick(1801)
    await messen(stand, ram=30)
    assert [w for _, w in bausteine(stand, Diagramm)[0].punkte] == [None, 20, None, 30]


async def test_ansicht_ohne_werte():
    stand = await aufbauen()
    assert bausteine(stand, Status) == [Status("Ampel", None, None)]
    assert bausteine(stand, Diagramm)[0].punkte == []


async def test_diagnose():
    stand = await aufbauen()
    await messen(stand, ram=95)
    diagnose = stand.block.diagnose()
    json.dumps(diagnose)  # nur einfache Werte
    assert diagnose["quellen"] == {"ram": 95, "cpu": None}


def test_liefert_was_im_manifest_steht():
    assert MODUL.kann() == {w["key"] for w in MANIFEST["werte"]}


def test_beide_sprachen_haben_dieselben_texte():
    def schluessel(block, davor=""):
        for key, wert in block.items():
            yield davor + key
            if isinstance(wert, dict):
                yield from schluessel(wert, f"{davor}{key}.")

    texte = json.loads((ORDNER / "texte.json").read_text("utf-8"))
    assert set(schluessel(texte["de"])) == set(schluessel(texte["en"]))
