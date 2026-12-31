"""Das Modul im Betrieb: starten, messen, sichern, stoppen. Auf dem Prüfstand."""

from __future__ import annotations

import asyncio
import json
import shutil
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from custom_components.systempuls.gemeinsam import Haengt, Pruefpunkt
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.temperatur import chips
from custom_components.systempuls.module.temperatur.modul import (
    CPU_FUEHLER,
    MESSTAKT,
    MODUL,
    SPEICHERN_NACH,
    WERTE,
)

FUEHLER = "sys/class/hwmon/hwmon1/temp1_input"
CPU = "hwmon:coretemp:Package id 0"
NVME = "hwmon:nvme:Composite"
STUNDE = 3600
MANIFEST = json.loads((Path(chips.__file__).parent / "modul.json").read_text("utf-8"))


def pruefstand(ziel: str = CPU, **mehr) -> Pruefstand:
    stand = Pruefstand(MODUL, ziel, **mehr)
    # Die Ortszeit des Prüfstands geht bei gestellter Uhr um die Zeitzone daneben
    stand.ortszeit = lambda zeit: datetime.fromtimestamp(zeit, UTC)
    return stand


async def starten(ziel: str = CPU, **mehr) -> Pruefstand:
    """Wie der Main: starten und gleich einmal abfragen."""
    stand = pruefstand(ziel, **mehr)
    await stand.starten()
    stand.daten = await stand.abfragen()
    return stand


async def messtakt(stand, freezer, anzahl: int = 1) -> None:
    """Nur die Messungen zwischen zwei Abfragen."""
    for _ in range(anzahl):
        freezer.tick(MESSTAKT)
        await stand.takt()


async def weiter(stand, freezer, sekunden: float = 31) -> None:
    """Bis zur nächsten Abfrage. Kurz davor kommt noch ein Takt."""
    freezer.tick(sekunden)
    await stand.takt()
    stand.daten = await stand.abfragen()


def werte(stand) -> tuple[float | None, ...]:
    return tuple(
        stand.daten.werte.get(k) for k in ("aktuell", "max_7_tage", "min_7_tage")
    )


# --- Messungen zwischen den Abfragen


async def test_cpu_zwischen_den_abfragen(rechner, freezer) -> None:
    """Eine kurze Lastspitze zählt, auch wenn die Abfrage sie nicht trifft."""
    rechner.datei(FUEHLER, "22000")
    stand = await starten()
    await messtakt(stand, freezer, 5)
    rechner.datei(FUEHLER, "38000")
    await messtakt(stand, freezer, 3)
    rechner.datei(FUEHLER, "22000")
    await messtakt(stand, freezer, 6)
    assert werte(stand) == (22, 22, 22)  # geschrieben wird nur bei der Abfrage
    await weiter(stand, freezer, 3)
    aktuell, hoch, tief = werte(stand)
    assert (hoch, tief) == (38, 22)
    assert 24.5 < aktuell < 25.5  # 3 von rund 16 Messungen
    # Die Spitze fällt nach dem nächsten Abstand wieder heraus
    await weiter(stand, freezer)
    assert werte(stand) == (22, 38, 22)


async def test_fremder_fuehler_unter_der_nummer_der_cpu(rechner, freezer) -> None:
    """Seine 81 °C stehen weder im Mittelwert noch 7 Tage lang als Höchstwert da."""
    stand, hwmon = await starten(), rechner.wurzel / "sys/class/hwmon"
    rechner.datei(FUEHLER, "47000")
    await messtakt(stand, freezer, 3)
    # Der Treiber der CPU wird neu geladen, die NVMe ist schneller
    (hwmon / "hwmon1").rename(hwmon / "hwmon5")
    rechner.fuehler(1, "nvme", 81000, label="Composite")
    await messtakt(stand, freezer, 5)
    await weiter(stand, freezer, 15)
    assert werte(stand) == (47, 47, 45)
    # Unter der neuen Nummer geht es alle zwei Sekunden weiter
    rechner.datei("sys/class/hwmon/hwmon5/temp1_input", "63000")
    await messtakt(stand, freezer, 2)
    rechner.datei("sys/class/hwmon/hwmon5/temp1_input", "47000")
    await messtakt(stand, freezer, 5)
    await weiter(stand, freezer, 17)
    aktuell, hoch, tief = werte(stand)
    assert (hoch, tief) == (63, 45)
    assert 50 < aktuell < 52  # 2 von rund 9 Messungen


async def test_mittelwert_hoechstens_eine_minute(rechner) -> None:
    stand = await starten()
    m = stand.block
    m._proben.clear()
    m._proben.extend([(0, 90.0), (100, 30.0), (150, 33.0)])
    assert m._mittel(155) == 33  # Abfrage alle 30 s
    stand.intervall = STUNDE
    assert m._mittel(155) == 31.5


async def test_mittelwert_nur_seit_der_letzten_abfrage(rechner, freezer) -> None:
    """Auch nach einer Abfrage von Hand zählt nichts von davor mit."""
    stand = await starten()
    for milligrad in (85000, 25000):
        freezer.tick(5)
        rechner.datei(FUEHLER, str(milligrad))
        stand.daten = await stand.abfragen()
        assert werte(stand)[0] == milligrad / 1000
    # Max und Min führen ihr eigenes Gedächtnis
    assert werte(stand)[1:] == (85, 25)

    for grad in (40, 40, 50):  # Messungen zwischen zwei Abfragen zählen alle mit
        rechner.datei(FUEHLER, f"{grad}000")
        await messtakt(stand, freezer)
    freezer.tick(2)
    rechner.datei(FUEHLER, "30000")
    stand.daten = await stand.abfragen()
    assert werte(stand)[0] == 40


async def test_messung_laeuft_ueber_die_abfrage_hinaus(
    rechner, freezer, monkeypatch
) -> None:
    """Sie begann davor, also zählt sie für die nächste Abfrage nicht mehr mit."""
    stand, fertig = await starten(), threading.Event()
    monkeypatch.setattr(stand.block, "nachmessen", lambda: fertig.wait(5) and 85)
    freezer.tick(2)
    messung = asyncio.create_task(stand.takt())
    await asyncio.sleep(0)  # sie hat jetzt begonnen
    freezer.tick(1)
    stand.daten = await stand.abfragen()
    assert werte(stand) == (45, 45, 45)
    freezer.tick(1)
    fertig.set()
    await messung
    freezer.tick(5)
    rechner.datei(FUEHLER, "25000")
    stand.daten = await stand.abfragen()
    assert werte(stand) == (25, 85, 25)  # hier standen 55


async def test_nur_cpu_wird_oefter_gemessen(rechner, freezer, monkeypatch) -> None:
    """Festplatten sollen schlafen können."""
    cpu, nvme = await starten(CPU), await starten(NVME)
    assert [sekunden for sekunden, _ in cpu.takte] == [MESSTAKT]
    gemessen, grad = [], chips.grad
    monkeypatch.setattr(
        chips, "grad", lambda d: gemessen.append(d.parent.name) or grad(d)
    )
    for _ in range(5):
        await messtakt(cpu, freezer)
        await messtakt(nvme, freezer)
    assert gemessen == ["hwmon1"] * 5
    await weiter(cpu, freezer)
    await weiter(nvme, freezer)
    assert gemessen.count("hwmon0") == 1


@pytest.mark.parametrize(
    ("kennung", "cpu"),
    [
        *((f"{anfang}x", True) for anfang in CPU_FUEHLER),
        ("hwmon:nvme:Composite", False),
        ("hwmon:drivetemp:temp1@0000:00:17.0-ata-1", False),
        ("thermal:acpitz", False),
        ("hwmon:amdgpu:edge", False),
    ],
)
async def test_wer_einen_eigenen_takt_bekommt(rechner, kennung, cpu) -> None:
    stand = pruefstand(kennung)
    await stand.starten()
    assert bool(stand.takte) == cpu


async def test_takt_faellt_aus_solange_einer_haengt(rechner, freezer) -> None:
    """Der Main sagt dann Haengt. Das ist kein Fehler, und danach geht es weiter."""
    stand = await starten()

    async def haengt(*_):
        raise Haengt

    stand.im_faden = haengt
    await messtakt(stand, freezer, 3)
    del stand.im_faden
    rechner.datei(FUEHLER, "61000")
    await messtakt(stand, freezer)
    await weiter(stand, freezer, 2)
    assert werte(stand) == (61, 61, 45)


# --- Min und Max


async def test_uhr_wird_zurueckgestellt(rechner, freezer) -> None:
    """Max und Min nennen nie einen Zeitpunkt, der noch kommt."""
    freezer.move_to("2026-12-27 12:40:00+00:00")
    stand = await starten()
    freezer.tick(60)
    rechner.datei(FUEHLER, "95000")
    stand.daten = await stand.abfragen()

    def hoechster():
        zeitpunkt = stand.daten.attribute["max_7_tage"]["zeitpunkt"]
        return werte(stand)[1], zeitpunkt <= datetime.now(UTC)

    assert hoechster() == (95, True)
    freezer.move_to("2026-12-27 12:10:00+00:00")
    rechner.datei(FUEHLER, "50000")
    stand.daten = await stand.abfragen()
    assert hoechster() == (50, True)
    assert werte(stand)[0] == 50
    freezer.move_to("2026-12-27 12:45:00+00:00")
    stand.daten = await stand.abfragen()
    assert hoechster() == (95, True)  # gemessen war es ja


async def test_min_max_sieben_tage(rechner, freezer) -> None:
    assert "coretemp" in MODUL.zielname(CPU)
    stand = await starten()
    for milligrad in (71000, 40000):
        rechner.datei(FUEHLER, str(milligrad))
        await weiter(stand, freezer)
    assert werte(stand) == (40, 71, 40)

    (rechner.wurzel / FUEHLER).unlink()
    await weiter(stand, freezer)
    assert werte(stand) == (None, 71, 40)

    rechner.datei(FUEHLER, "50000")
    await stand.stoppen()
    stand = await starten(gespeichert=stand.gespeichert)
    assert werte(stand) == (50, 71, 40)  # Verlauf überlebt das Neuladen
    assert stand.daten.attribute["max_7_tage"]["stunden_mit_daten"]

    await weiter(stand, freezer, 7 * 86400)
    assert werte(stand) == (50, 50, 50)


async def test_zusatzangaben(rechner, freezer) -> None:
    """Wann Min und Max gemessen wurden und wie viele der 168 Stunden Daten haben."""
    freezer.move_to("2026-12-27 12:40:07.654321+00:00")
    stand = await starten()
    freezer.tick(3 * STUNDE)
    rechner.datei(FUEHLER, "71000")
    stand.daten = await stand.abfragen()
    zeiten = {"max": (15, 40, 7), "min": (12, 40, 7)}
    assert stand.daten.attribute == {
        f"{art}_7_tage": {
            "zeitpunkt": datetime(2026, 12, 27, *zeit, tzinfo=UTC),
            "stunden_mit_daten": 2,
            "stunden_gesamt": 168,
        }
        for art, zeit in zeiten.items()
    }


@pytest.mark.parametrize("gemessen", [None, {}])
async def test_abfrage_ohne_messwert(rechner, freezer, gemessen) -> None:
    """Nur „Aktuell“ fehlt, auch wenn die Messungen dazwischen etwas ergaben."""
    stand = await starten()
    rechner.datei(FUEHLER, "71000")
    await messtakt(stand, freezer, 3)
    stand.daten = stand.block.daten_bereitstellen(gemessen)
    assert werte(stand) == (None, 71, 45)
    assert set(stand.daten.werte) == set(stand.daten.attribute) == WERTE - {"aktuell"}
    # Für die nächste zählen die drei nicht mehr mit
    rechner.datei(FUEHLER, "50000")
    freezer.tick(2)
    stand.daten = await stand.abfragen()
    assert werte(stand) == (50, 71, 45)


async def test_noch_nie_gemessen(rechner) -> None:
    (rechner.wurzel / FUEHLER).unlink()
    stand = await starten()
    assert (stand.daten.werte, stand.daten.attribute) == ({}, {})
    assert stand.stoerungen == [("Fühler coretemp · Package id 0", "nicht gefunden")]
    await stand.stoppen()
    assert stand.gespeichert == {"verlauf": {}}


# --- Starten, sichern und stoppen


def _verlauf(grad: float, vor_stunden: int = 1) -> dict[str, list[float]]:
    """Eine Stunde, so wie sie in der Datei steht."""
    stunde = int(time.time() // STUNDE) - vor_stunden
    zeit = stunde * STUNDE + 5.0
    return {str(stunde): [grad, zeit, grad, zeit]}


async def test_starten_uebernimmt_gespeichertes(rechner) -> None:
    gespeichert = {"verlauf": _verlauf(71.0, 3) | _verlauf(20.0, 2)}
    vorher = json.dumps(gespeichert)
    stand = await starten(gespeichert=gespeichert)
    assert werte(stand) == (45, 71, 20)
    assert not stand.aufgehoben
    assert json.dumps(gespeichert) == vorher  # was der Main übergibt, bleibt so


UNSINN = {
    "Text": "kaputt",
    "Liste": [1, 2],
    "leer": None,
    "Stunde ist keine Zahl": {"abc": [40.0, 3600.0, 71.0, 3700.0]},
    "zu wenig Zahlen": {"1": [40.0, 3600.0]},
    "keine Zahl (NaN)": {"1": [float("nan"), 3600.0, 71.0, 3700.0]},
    "fremder Zeitstempel": {"1": [40.0, 3600.0, 71.0, 9999.0]},
    "heißer als möglich": {"1": [40.0, 3600.0, 999.0, 3700.0]},
}


@pytest.mark.parametrize("art", UNSINN)
async def test_unsinn_im_gespeicherten_verlauf(rechner, art) -> None:
    """Der Main hebt den alten Inhalt auf, das Modul läuft mit dem Rest weiter."""
    roh, bleibt = UNSINN[art], {}
    if isinstance(roh, dict):  # nur eine Stunde ist kaputt, die andere nicht
        bleibt = _verlauf(30.0)
        roh = bleibt | roh
    stand = pruefstand(gespeichert={"verlauf": roh})
    await stand.starten()
    assert stand.aufgehoben
    # Bald steht wieder etwas Brauchbares in der Datei, auch wenn nichts gemessen wird
    assert stand.speicherstand() == {"verlauf": bleibt}

    neu = await starten(gespeichert=stand.gespeichert)
    assert not neu.aufgehoben
    assert werte(neu)[:2] == (45, 45)


async def test_gesichert_wird_nur_was_sich_aendert(rechner, freezer) -> None:
    """Nach 5 Minuten, und nicht jede Messung schreibt auf die Platte."""
    stand, auftraege = pruefstand(), []
    stand.sichern = lambda inhalt, nach: auftraege.append((inhalt(), nach))
    await stand.starten()
    assert auftraege == []
    freezer.move_to("2026-12-27 12:10:00+00:00")
    stunde = str(int(time.time() // STUNDE))
    beginn = time.time()
    await stand.abfragen()
    eintrag = [45.0, beginn, 45.0, beginn]
    assert auftraege == [({"verlauf": {stunde: eintrag}}, SPEICHERN_NACH)]
    await messtakt(stand, freezer, 3)
    await stand.abfragen()
    assert len(auftraege) == 1  # weder heißer noch kälter
    rechner.datei(FUEHLER, "46000")
    await messtakt(stand, freezer)
    assert auftraege[1:] == [
        ({"verlauf": {stunde: [45.0, beginn, 46.0, time.time()]}}, 300)
    ]
    # Der Stand von vorhin ändert sich dadurch nicht mehr, auch wenn er noch wartet
    assert auftraege[0][0] == {"verlauf": {stunde: eintrag}}


async def test_stoppen_sichert_sofort(rechner, freezer) -> None:
    stand = await starten()
    zeit = time.time()
    await stand.stoppen()
    stunde = str(int(zeit // STUNDE))
    assert stand.gespeichert == {"verlauf": {stunde: [45.0, zeit, 45.0, zeit]}}
    assert stand._offen is None  # sonst schriebe später noch einmal der Alte


async def test_zweimal_stoppen(rechner) -> None:
    """Beim zweiten Mal läuft womöglich schon der Nachfolger, dessen Stand gilt."""
    stand = await starten()
    await stand.stoppen()
    stand.gespeichert = vom_nachfolger = {"verlauf": _verlauf(99.0)}
    await stand.stoppen()
    assert stand.gespeichert is vom_nachfolger


async def test_stoppen_ohne_start_loescht_nichts(rechner) -> None:
    """Etwa wenn Home Assistant beendet wird, während die Module noch starten."""
    gespeichert = {"verlauf": _verlauf(71.0)}
    stand = pruefstand(gespeichert=gespeichert)
    await stand.stoppen()
    assert stand.gespeichert == gespeichert


async def test_nachzuegler_nach_dem_stoppen(rechner, freezer, monkeypatch) -> None:
    """Eine späte Messung darf den Stand des Nachfolgers nicht überschreiben."""
    stand, fertig = await starten(), threading.Event()
    monkeypatch.setattr(stand.block, "nachmessen", lambda: fertig.wait(5) and 99.0)
    freezer.tick(2)
    messung = asyncio.create_task(stand.takt())
    await asyncio.sleep(0)
    await stand.stoppen()
    vorher = stand.gespeichert
    fertig.set()
    await messung
    assert stand.block.daten_bereitstellen({"aktuell": 99.0}).werte["max_7_tage"] == 45
    assert stand._offen is None
    assert stand.speicherstand() == vorher


async def test_neues_objekt_weiss_nichts_vom_alten(rechner, freezer) -> None:
    """Alles, was bleiben soll, geht über das Gespeicherte."""
    rechner.datei(FUEHLER, "90000")
    alt = await starten()
    await messtakt(alt, freezer, 3)
    rechner.datei(FUEHLER, "50000")

    neu = pruefstand()
    await neu.starten()
    assert neu.block.diagnose() == {"ort": None, "stunden_mit_daten": 0, "proben": 0}
    assert neu.block.nachmessen() is None  # er muss ihn erst selbst finden
    neu.daten = await neu.abfragen()
    assert werte(neu) == (50, 50, 50)
    # Und umgekehrt: Der alte bekommt vom neuen nichts mit
    assert max(e[2] for e in alt.block._verlauf.stunden.values()) == 90
    freezer.tick(2)
    alt.daten = await alt.abfragen()
    assert werte(alt) == (80, 90, 50)


async def test_zwei_fuehler_getrennt(rechner, freezer) -> None:
    """Jeder hat seinen eigenen Verlauf und seine eigene Störung."""
    cpu, nvme = await starten(CPU), await starten(NVME)
    assert (werte(cpu), werte(nvme)) == ((45,) * 3, (38.9,) * 3)
    shutil.rmtree(rechner.wurzel / "sys/class/hwmon/hwmon0")
    rechner.datei(FUEHLER, "61000")
    await weiter(cpu, freezer)
    await weiter(nvme, freezer)
    assert (werte(cpu), werte(nvme)) == ((61, 61, 45), (None, 38.9, 38.9))
    assert cpu.stoerungen == []
    assert nvme.stoerungen == [("Fühler nvme · Composite", "nicht gefunden")]


# --- Auskunft


async def test_ansicht_zeigt_luecken(rechner, freezer) -> None:
    """168 Punkte, je Stunde der höchste Wert. Was fehlt, wird nicht überbrückt."""
    freezer.move_to("2026-12-27 12:10:00+00:00")
    alt = _verlauf(99.0, 168) | _verlauf(30.0, 167) | _verlauf(50.0, 5)
    stand = await starten(gespeichert={"verlauf": alt})
    rechner.datei(FUEHLER, "71000")
    await messtakt(stand, freezer)
    (diagramm,) = stand.block.ansicht()
    assert (diagramm.titel, diagramm.einheit) == ("Höchster Wert je Stunde", "°C")
    zeiten = [zeit for zeit, _ in diagramm.punkte]
    jetzt = int(time.time() // STUNDE) * STUNDE
    assert zeiten == list(range(jetzt - 167 * STUNDE, jetzt + 1, STUNDE))
    erwartet = {0: 30, 162: 50, 167: 71}  # die 99 ist gerade herausgefallen
    assert [grad for _, grad in diagramm.punkte] == [
        erwartet.get(nr) for nr in range(168)
    ]
    # Dasselbe Fenster wie bei „Max 7 Tage“, auch mit zurückgestellter Uhr
    freezer.move_to("2026-12-27 12:10:01+00:00")
    assert stand.block.ansicht()[0].punkte[-1] == (jetzt, 45)


async def test_ansicht_ohne_daten(rechner) -> None:
    stand = pruefstand()
    (diagramm,) = stand.block.ansicht()
    assert len(diagramm.punkte) == 168
    assert {grad for _, grad in diagramm.punkte} == {None}


async def test_diagnose(rechner, freezer) -> None:
    freezer.move_to("2026-12-27 12:10:00+00:00")
    alt = _verlauf(99.0, 168) | _verlauf(50.0, 5)
    stand = await starten(gespeichert={"verlauf": alt})
    await messtakt(stand, freezer, 4)
    assert stand.block.diagnose() == {
        "ort": str(rechner.wurzel / FUEHLER),
        "stunden_mit_daten": 2,
        "proben": 4,
    }
    (rechner.wurzel / FUEHLER).unlink()
    await weiter(stand, freezer)
    assert stand.block.diagnose()["ort"] is None


async def test_selbsttest(rechner) -> None:
    """Er ändert nichts, auch nicht am Verlauf."""
    stand = await starten(angehakt=WERTE)
    vorher = stand.block.diagnose()
    assert await stand.block.selbsttest() == [Pruefpunkt("messung", True)]
    (rechner.wurzel / FUEHLER).unlink()
    fehlt = "aktuell, max_7_tage, min_7_tage"
    assert await stand.block.selbsttest() == [Pruefpunkt("messung", False, fehlt)]
    assert stand.block.diagnose() == vorher
    assert stand.stoerungen == []


async def test_manifest_nennt_was_das_modul_liefert(rechner) -> None:
    """Der Main bietet an, was in modul.json steht, und sichert nur, was dort steht."""
    stand = await starten()
    await stand.stoppen()
    attribute = {w["key"]: set(w.get("attribute", ())) for w in MANIFEST["werte"]}
    geliefert = {k: set(stand.daten.attribute.get(k, ())) for k in stand.daten.werte}
    assert geliefert == attribute
    assert list(stand.gespeichert) == MANIFEST["speicher"]
