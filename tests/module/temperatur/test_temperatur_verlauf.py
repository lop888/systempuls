"""Der 7-Tage-Verlauf eines Fühlers: Stunden, falsche Uhren, die Speicherdatei."""

from __future__ import annotations

import json
import random

import pytest

from custom_components.systempuls.module.temperatur import chips
from custom_components.systempuls.module.temperatur.verlauf import Verlauf, brauchbares

GUT = {"1": [40.0, 3600.0, 71.0, 3700.0]}


def test_verlauf_behaelt_sieben_tage() -> None:
    v = Verlauf()
    for stunde in range(400):
        v.neu(20 + stunde % 50, stunde * 3600.0)
    assert len(v.stunden) == 168
    assert v.auswerten(399 * 3600)["stunden"] == 168
    # Seit 100 Stunden nichts Neues: die älteren zählen trotzdem nicht mehr mit
    assert v.auswerten(499 * 3600)["stunden"] == 68
    assert v.auswerten(9999 * 3600) is None


def test_verlauf_uebersteht_eine_falsche_uhr() -> None:
    """Die Uhr geht beim Start kurz 10 Tage vor und wird dann gestellt."""
    v, jetzt = Verlauf(), 1000
    for stunde in range(jetzt - 99, jetzt + 1):
        v.neu(40, stunde * 3600.0)
    v.neu(45, (jetzt + 240) * 3600.0)
    werte = v.auswerten(jetzt * 3600)
    assert (werte["stunden"], werte["max"]) == (100, 40)


def test_uhr_ging_tagelang_vor() -> None:
    """Danach verdrängten die Stunden aus der Zukunft jede neue.

    Max und Min blieben leer.
    """
    v = Verlauf()
    for stunde in range(5000, 5200):  # gut 8 Tage mit falscher Uhrzeit
        v.neu(90, stunde * 3600.0)
    for stunde in range(300):
        v.neu(40, stunde * 3600.0)
        werte = v.auswerten(stunde * 3600)
        assert (werte["max"], werte["stunden"]) == (40, min(stunde + 1, 168))
    assert len(v.stunden) == 2 * 168


def test_uhr_geht_nach_dem_start_nach() -> None:
    """Ohne Uhrenbatterie stimmt sie erst nach dem Abgleich übers Netz."""
    v = Verlauf()
    for stunde in range(1000, 1168):
        v.neu(40, stunde * 3600.0)
    v.neu(70, 1167 * 3600.0 + 60)
    v.neu(50, 10 * 3600.0)
    assert v.auswerten(10 * 3600)["max"] == 50
    v.neu(41, 1168 * 3600.0)
    werte = v.auswerten(1168 * 3600)
    assert (werte["max"], werte["stunden"]) == (70, 168)  # nichts verloren


def test_zurueckgestellte_uhr_in_derselben_stunde() -> None:
    """Kein Höchst- oder Tiefstwert mit einem Zeitpunkt, der noch kommt."""
    v = Verlauf()

    def werte(zeit):
        e = v.auswerten(zeit)
        return e and (e["min"], e["min_zeit"], e["max"], e["max_zeit"])

    v.neu(30, 100)
    v.neu(95, 1000)
    v.neu(10, 1100)
    assert werte(1100) == (10, 1100, 95, 1000)
    # Uhr um 950 Sekunden zurück: Es gilt, was bis dahin gemessen war
    assert werte(150) == (30, 100, 30, 100)
    v.neu(40, 160)
    v.neu(20, 170)
    assert werte(170) == (20, 170, 40, 160)
    assert werte(50) is None  # davor war noch nichts
    # Ging nur gerade die Uhr nach, ist nichts verloren
    assert werte(1200) == (10, 1100, 95, 1000)


def test_uhr_springt_in_die_vorige_stunde() -> None:
    """Auch von ihr sind die Zwischenstände noch da. Hier stand als Min die 42."""
    v = Verlauf()
    for grad, zeit in ((40, 100), (95, 900), (20, 1200), (50, 3700), (55, 3800)):
        v.neu(grad, zeit)
    v.neu(42, 200)
    werte = v.auswerten(200)
    assert (werte["min"], werte["min_zeit"]) == (40, 100)
    assert (werte["max"], werte["max_zeit"]) == (42, 200)
    werte = v.auswerten(3900)  # und wieder zurück: nichts verloren
    assert (werte["min"], werte["max"], werte["stunden"]) == (20, 95, 2)


@pytest.mark.parametrize("samen", range(3))
def test_uhrsprung_bis_zu_einer_stunde_ist_genau(samen) -> None:
    """Verglichen mit allen einzelnen Messungen, die es bis zur neuen Uhrzeit gab."""
    zufall, v, zeit, vorn = random.Random(samen), Verlauf(), 1e6, 1e6
    messungen: list[tuple[float, float]] = []
    for nr in range(3000):
        if zeit >= vorn and zufall.random() < 0.05:
            zeit -= zufall.uniform(0, 3600)
        else:
            zeit += zufall.uniform(0, 900)
        vorn = max(vorn, zeit)
        messungen.append((zeit, round(zufall.uniform(-20, 110), 1)))
        v.neu(messungen[-1][1], zeit)
        if nr % 5 and zeit == vorn:
            continue
        grade = [  # aus den 168 Stunden vor der spätesten, mehr ist nicht gespeichert
            grad
            for t, grad in messungen[-2000:]
            if t <= zeit and t // 3600 > vorn // 3600 - 168
        ]
        werte = v.auswerten(zeit)
        assert (werte["min"], werte["max"]) == (min(grade), max(grade))
    assert len(v._genau) == 2  # mehr als die beiden letzten merkt es sich nicht


def test_geloeschte_stunde_bleibt_geloescht() -> None:
    """Springt die Uhr hin und her, kommen ihre Zwischenstände nicht zurück."""
    v = Verlauf()
    for grad, zeit in ((90, 100), (91, 200)):
        v.neu(grad, zeit)
    for stunde in range(1, 169):  # die letzte verdrängt die erste
        v.stunden[str(stunde)] = [40, stunde * 3600, 40, stunde * 3600]
    v.neu(40, 169 * 3600)
    assert "0" not in v.stunden
    for zeit in (300, 400):
        v.neu(50, zeit)
    assert v.auswerten(400)["max"] == 50


def test_zurueckgestellte_uhr_nach_einem_neustart() -> None:
    """Ohne die Zwischenstände zählen die Werte, deren Zeit schon vorbei ist."""
    gespeichert = {"0": [30, 100, 95, 1000]}
    v = Verlauf(gespeichert)
    werte = v.auswerten(150)
    assert (werte["max"], werte["max_zeit"], werte["stunden"]) == (30, 100, 1)
    assert v.auswerten(50) is None
    v.neu(40, 160)
    assert v.auswerten(160)["max"] == 40
    assert gespeichert == {"0": [30, 100, 95, 1000]}  # Format wie in 0.3.1


# --- Speicherdatei


def test_nur_das_unbrauchbare_faellt_weg() -> None:
    roh = {"a": {**GUT, "2": ["kaputt"]}, "b": 5}
    daten = {k: brauchbares(stunden) for k, stunden in roh.items()}
    assert daten == {"a": GUT, "b": {}}
    assert Verlauf(daten["a"]).auswerten(7000)["max"] == 71
    assert brauchbares(daten["a"]) == daten["a"]
    assert brauchbares(None) == {}


@pytest.mark.parametrize("null_zuerst", [True, False])
def test_stundenschluessel_mit_nullen(null_zuerst) -> None:
    """Steht dieselbe Stunde zweimal da, gilt die Schreibweise von Systempuls."""
    paare = [("01", [30.0, 3700.0, 75.0, 4200.0]), ("1", GUT["1"])]
    v = Verlauf(brauchbares(dict(paare if null_zuerst else paare[::-1])))
    assert v.stunden == GUT
    assert v.auswerten(3650)["max"] == 40  # die 71 kommt erst noch
    assert v.auswerten(3800)["max"] == 71
    v.neu(80, 4000)
    assert (v.auswerten(7200)["max"], len(v.stunden)) == (80, 1)


def test_fremder_zeitstempel() -> None:
    """Er kostet nur seine Stunde, nicht die davor und danach."""
    gut = {"1": [40.0, 3600.0, 71.0, 7199.9], "4": [35.0, 14400.0, 60.0, 14400.0]}
    fremd = {"2": [30.0, 7300.0, 99.0, 36000.0], "3": [10.0, 10799.9, 50.0, 10800.0]}
    assert brauchbares(gut) == gut
    daten = brauchbares(gut | fremd)
    assert daten == gut
    werte = Verlauf(daten).auswerten(5 * 3600)
    assert (werte["max"], werte["max_zeit"]) == (71, 7199.9)
    assert (werte["min"], werte["min_zeit"], werte["stunden"]) == (35, 14400, 2)


def test_unmoegliche_temperatur_kostet_nur_ihre_stunde() -> None:
    """999 °C aus einer beschädigten Datei standen sonst 7 Tage lang als Max da."""
    gut = {"1": GUT["1"], "3": [35.0, 10800.0, 60.0, 10900.0]}
    falsch = {"2": [30.0, 7200.0, 999.0, 7300.0], "4": [-273.0, 14400.0, 50.0, 14500.0]}
    assert brauchbares(gut) == gut
    daten = brauchbares(gut | falsch)
    assert daten == gut
    werte = Verlauf(daten).auswerten(5 * 3600)
    assert (werte["min"], werte["max"], werte["stunden"]) == (35, 71, 2)


@pytest.mark.parametrize("grenze", [-60, 200])
def test_grenzen_der_temperatur(rechner, grenze) -> None:
    """Gespeichert gilt genau das, was ein Fühler gerundet liefern kann.

    199,999 °C liest Systempuls noch und schreibt 200,0. Das darf beim nächsten Start
    nicht als beschädigt gelten.
    """
    geliefert, moeglich = set(), set()
    for milligrad in range(grenze * 1000 - 200, grenze * 1000 + 201):
        datei = rechner.datei("fuehler", f"{milligrad}\n")
        try:
            geliefert.add(chips.grad(datei))
        except chips.KEIN_MESSWERT:
            geliefert.add(None)
        moeglich.add(round(milligrad / 1000, 1))
    assert {None, float(grenze)} < geliefert
    for grad in moeglich:
        stunde = {"0": [min(grad, 40.0), 0.0, max(grad, 40.0), 1.0]}
        behalten = brauchbares(stunde)
        assert (behalten == stunde) == (grad in geliefert)


def test_gespeichertes_zaehlt_nach_einer_uhrkorrektur() -> None:
    """Stunden aus der Zukunft bleiben gespeichert und zählen, wenn die Uhr dort ist."""
    v = Verlauf()
    for stunde, grad in ((10, 40), (500, 70), (11, 50)):  # die 500 war falsch gestellt
        v.neu(grad, stunde * 3600 + 5.5)
    neu = Verlauf(brauchbares(json.loads(json.dumps(v.stunden))))
    assert neu.stunden == v.stunden
    hoechste = [neu.auswerten(s * 3600 + 9)["max"] for s in (10, 11, 500)]
    assert hoechste == [40, 50, 70]


@pytest.mark.parametrize("samen", range(4))
def test_eigene_daten_sind_immer_brauchbar(samen) -> None:
    """Auch bei springender Uhr und krummen Zeiten knapp vor der vollen Stunde."""
    zufall, zeit = random.Random(samen), 1.7e9
    alle = {"a": Verlauf(), "b": Verlauf()}
    for _ in range(4000):
        zeit += zufall.choice((2, 30, 900, 40_000, -1800, -90_000)) * zufall.random()
        if zufall.random() < 0.1:
            zeit = zeit // 3600 * 3600 + zufall.choice((0, 1e-6, -1e-6, 3599.9999999))
        v = alle[zufall.choice("ab")]
        v.neu(round(zufall.uniform(-20, 110), 1), zeit)
    for v in alle.values():
        roh = json.loads(json.dumps(v.stunden))
        assert len(roh) > 100
        assert brauchbares(roh) == roh


def test_fenster_und_auswertung_sehen_dasselbe() -> None:
    """Aus dem einen kommt das Diagramm, aus dem anderen Max und Min."""
    v = Verlauf()
    for grad, zeit in ((40, 100), (95, 900), (20, 1200), (50, 3700), (55, 3800)):
        v.neu(grad, zeit)
    assert v.fenster(3750) == {0: [20, 1200, 95, 900], 1: [50, 3700, 50, 3700]}
    assert v.fenster(200) == {0: [40, 100, 40, 100]}
    assert v.fenster(50) == {}
    assert v.fenster(168 * 3600) == {1: [50, 3700, 55, 3800]}
    for zeit in (3750, 200, 168 * 3600):
        hoechste = max(e[2] for e in v.fenster(zeit).values())
        assert v.auswerten(zeit)["max"] == hoechste
