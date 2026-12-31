"""Modul Laufzeit für sich allein, am nachgestellten Rechner."""

from __future__ import annotations

import json
import os
import shutil
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.systempuls.gemeinsam import Probe
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.laufzeit import modul
from custom_components.systempuls.module.laufzeit.modul import Laufzeit

MANIFEST = json.loads(Path(modul.__file__).with_name("modul.json").read_text("utf-8"))
WERTE = {wert["key"] for wert in MANIFEST["werte"]}
JETZT = datetime(2026, 12, 24, 12, tzinfo=UTC)
HUNDERT_STUNDEN = 360_000


class Uhr:
    """Uhrzeit und Zeit seit dem Start des Rechners. Beide stehen, bis man stellt."""

    def __init__(self) -> None:
        # Der Bruchteil einer Sekunde darf in keiner Startzeit auftauchen
        self.jetzt = JETZT + timedelta(seconds=0.4)
        self.seit_boot = float(HUNDERT_STUNDEN)

    def weiter(self, sekunden: float) -> None:
        self.stellen(sekunden)
        self.seit_boot += sekunden

    def stellen(self, sekunden: float) -> None:
        self.jetzt += timedelta(seconds=sekunden)


@pytest.fixture
def uhr(rechner, monkeypatch) -> Uhr:
    """Der Rechner läuft seit 100 Stunden, Home Assistant seit 99."""
    u = Uhr()
    zeit = SimpleNamespace(clock_gettime=lambda _: u.seit_boot, CLOCK_BOOTTIME=7)
    monkeypatch.setattr(modul, "time", zeit)
    monkeypatch.setattr(modul, "datetime", SimpleNamespace(now=lambda _: u.jetzt))
    rechner.datei("proc/uptime", f"{HUNDERT_STUNDEN}.00 1.0\n")
    prozess(rechner, "(python3)")
    return u


def prozess(rechner, name: str) -> None:
    """/proc/self/stat eines Prozesses, der eine Stunde nach dem Rechner startete."""
    ticks = 3600 * os.sysconf("SC_CLK_TCK")
    felder = ["S", *(["0"] * 18), str(ticks), *(["0"] * 10)]
    rechner.datei("proc/self/stat", f"4711 {name} {' '.join(felder)}\n")


async def lesen(stand: Pruefstand | None = None) -> dict[str, Any]:
    return (await (stand or Pruefstand(Laufzeit)).abfragen()).werte


# --- Messen ---------------------------------------------------------------------------


async def test_startzeit_und_dauer(uhr) -> None:
    assert await lesen() == {
        "rechner_start": JETZT - timedelta(hours=100),
        "rechner_laufzeit": 100,
        "ha_start": JETZT - timedelta(hours=99),
        "ha_laufzeit": 99,
        "unsauber_beendet": False,
    }


@pytest.mark.parametrize("name", ["(python3 -m)", "(a (b) c)", "()"])
async def test_prozessname_mit_leerzeichen_und_klammern(rechner, uhr, name) -> None:
    prozess(rechner, name)
    assert (await lesen())["ha_laufzeit"] == 99


def test_startzeit_haengt_nicht_an_der_rundung(rechner, monkeypatch) -> None:
    """/proc/uptime rundet; das darf „Rechner gestartet“ nicht um 1 s verschieben."""
    genau = []
    monkeypatch.setattr(Laufzeit, "_startzeit", lambda _, n, t: genau.append(t))
    for versatz in (0, 0.5):
        uptime = time.clock_gettime(time.CLOCK_BOOTTIME) - versatz
        rechner.datei("proc/uptime", f"{uptime:.2f} 1.0\n")
        Laufzeit(Probe()).lesen()
    erste, _, zweite, _ = genau
    assert abs(erste - zweite) < timedelta(seconds=0.2)

    # In LXC läuft die Uhr des Containers, die gilt dann auch
    rechner.datei("proc/uptime", "360000.5 1.0\n")
    Laufzeit(Probe()).lesen()
    alter = datetime.now(UTC) - genau[-2]
    assert abs(alter.total_seconds() - 360000.5) < 1


async def test_startzeit_springt_nur_wenn_die_uhr_gestellt_wird(rechner, uhr) -> None:
    """Der Zeitabgleich zupft an der Uhr, das ist noch kein neuer Start."""
    stand, starts = Pruefstand(Laufzeit), []
    for sekunden in (0, 30, -60, 31, 3600):  # zusammen 0, 30, -30, 1 und 3601
        uhr.weiter(10)
        rechner.datei("proc/uptime", f"{uhr.seit_boot:.2f} 1.0\n")
        uhr.stellen(sekunden)
        werte = await lesen(stand)
        starts.append((werte["rechner_start"], werte["ha_start"]))
    alt = (JETZT - timedelta(hours=100), JETZT - timedelta(hours=99))
    assert starts[:4] == [alt] * 4
    assert starts[4] == tuple(zeit + timedelta(seconds=3601) for zeit in alt)


async def test_laufzeit_nicht_lesbar(rechner) -> None:
    """„Unsauber beendet“ steht auch dann noch da. Darauf baut das Board."""
    stand = Pruefstand(Laufzeit)
    await stand.starten()
    assert set(await lesen(stand)) == WERTE
    for datei in ("uptime", "self/stat"):
        (rechner.wurzel / "proc" / datei).unlink()
    assert await lesen(stand) == {"unsauber_beendet": False}


@pytest.mark.parametrize(
    ("datei", "wer"), [("proc/uptime", "Rechner"), ("proc/self/stat", "HA")]
)
async def test_laufzeit_halb_lesbar(rechner, datei, wer) -> None:
    """Ohne /proc/uptime fehlte auch „HA gestartet“, das gar nicht darin steht."""
    stand = Pruefstand(Laufzeit)
    assert set(await lesen(stand)) == WERTE
    text = (rechner.wurzel / datei).read_text()
    fehlt = {f"{wer.casefold()}_{x}" for x in ("start", "laufzeit")}
    for kaputt in (None, "", "unlesbar 1 2"):
        if kaputt is None:
            (rechner.wurzel / datei).unlink()
        else:
            rechner.datei(datei, kaputt)
        assert set(await lesen(stand)) == WERTE - fehlt
    assert stand.stoerungen == [(f"Laufzeit {wer}", "No such file or directory")]
    assert Laufzeit.kann() == WERTE - fehlt

    rechner.datei(datei, text)
    assert set(await lesen(stand)) == WERTE
    assert stand.stoerungen[1:] == [(f"Laufzeit {wer}", None)]


async def test_unbrauchbare_zahl_laesst_die_messung_scheitern(rechner, uhr) -> None:
    """Damit lässt sich nicht rechnen. Danach geht es ohne Neustart weiter."""
    stand = Pruefstand(Laufzeit)
    for text in ("nan 1.0\n", "inf 1.0\n", "1e300 1.0\n"):
        rechner.datei("proc/uptime", text)
        assert await lesen(stand) == {"unsauber_beendet": False}
    rechner.datei("proc/uptime", f"{HUNDERT_STUNDEN}.00 1.0\n")
    assert (await lesen(stand))["rechner_laufzeit"] == 100


async def test_ein_defektes_modul_trifft_nur_sich(rechner) -> None:
    """Hier das fremde: Arbeitsspeicher und CPU lassen sich nicht lesen."""
    for datei in ("meminfo", "stat"):
        (rechner.wurzel / "proc" / datei).unlink()
    assert set(await lesen()) == WERTE


async def test_liest_nur_was_im_manifest_steht(rechner, uhr) -> None:
    vorher = await lesen()
    texte = {d: (rechner.wurzel / d[1:]).read_text() for d in MANIFEST["ressourcen"]}
    shutil.rmtree(rechner.wurzel)
    for datei, text in texte.items():
        rechner.datei(datei[1:], text)
    assert await lesen() == vorher


async def test_echter_rechner() -> None:
    """Auf dem Rechner, auf dem die Tests laufen, kommen sinnvolle Werte heraus."""
    werte = await lesen()
    assert 0 <= werte["ha_laufzeit"] <= werte["rechner_laufzeit"]


# --- Unsauber beendet -----------------------------------------------------------------


def nach_neustart(stand: Pruefstand, monkeypatch, prozess: str) -> Pruefstand:
    """Home Assistant ist neu gestartet und findet vor, was zuletzt gespeichert war."""
    monkeypatch.setattr(modul, "PROZESS", prozess)
    return Pruefstand(Laufzeit, gespeichert=stand.gespeichert)


async def test_unsauber_beendet(rechner, monkeypatch) -> None:
    stand = Pruefstand(Laufzeit)
    await stand.starten()
    assert (await lesen(stand))["unsauber_beendet"] is False

    async def neustart(sauber, prozess):
        nonlocal stand
        await stand.stoppen()
        stand.gespeichert["sauber"] = sauber
        stand = nach_neustart(stand, monkeypatch, prozess)
        await stand.starten()
        return (await lesen(stand))["unsauber_beendet"]

    assert await neustart(False, "nach dem Absturz") is True
    await stand.stoppen()
    stand = Pruefstand(Laufzeit, gespeichert=stand.gespeichert)
    await stand.starten()
    # bloßes Neuladen löscht den Befund nicht
    assert (await lesen(stand))["unsauber_beendet"] is True

    await stand.stoppen()
    assert stand.gespeichert["sauber"] is True
    assert await neustart(True, "nach sauberem Ende") is False


async def test_absturz_ist_ein_ereignis(rechner, monkeypatch) -> None:
    """Gemeldet wird er einmal, und zwar beim ersten Start danach."""
    stand, absturz = Pruefstand(Laufzeit), [("unsauber_beendet", {})]
    for lauf, endet_sauber, gemeldet in (
        ("1", True, []),
        ("2", False, []),
        ("3", True, absturz),
        ("3", True, []),  # nur neu geladen
        ("4", False, []),
        ("5", False, absturz),
        ("6", True, absturz),
        ("7", True, []),
    ):
        stand = nach_neustart(stand, monkeypatch, lauf)
        await stand.starten()
        assert stand.ereignisse == gemeldet, lauf
        if endet_sauber:
            await stand.stoppen()


async def test_steht_gleich_nach_dem_start_im_speicher(rechner) -> None:
    """Nicht erst nach Minuten: Der Absturz kann jederzeit kommen."""
    stand = Pruefstand(Laufzeit)
    await stand.starten()
    laeuft = {"prozess": modul.PROZESS, "sauber": False, "unsauber": False}
    assert stand.gespeichert == laeuft
    assert set(laeuft) == set(MANIFEST["speicher"])
    await stand.stoppen()
    assert stand.gespeichert == {**laeuft, "sauber": True}


UNSINN = [0, 1, "ja", "", None, [], {}, 1.0]


@pytest.mark.parametrize("wert", UNSINN, ids=repr)
@pytest.mark.parametrize("key", ["sauber", "unsauber"])
@pytest.mark.parametrize("neu_geladen", [True, False])
async def test_unsinn_im_gespeicherten(rechner, key, wert, neu_geladen) -> None:
    """Er zählt nicht, und der Main bekommt den alten Inhalt noch zu sehen."""
    prozess = modul.PROZESS if neu_geladen else "ein früherer"
    alt = {"prozess": prozess, "sauber": True, "unsauber": False, key: wert}
    stand, aufgehoben = Pruefstand(Laufzeit, gespeichert=alt), []
    stand.unbrauchbar = lambda: aufgehoben.append(stand.gespeichert)
    await stand.starten()
    assert aufgehoben == [alt]
    assert (await lesen(stand))["unsauber_beendet"] is False
    assert stand.ereignisse == []

    # Danach ist wieder alles in Ordnung
    stand = Pruefstand(Laufzeit, gespeichert=stand.gespeichert)
    await stand.starten()
    assert not stand.aufgehoben


async def test_nur_ein_merker_ist_unsinn(rechner) -> None:
    """Der andere zählt trotzdem."""
    for alt in (
        {"prozess": "ein früherer", "sauber": False, "unsauber": "ja"},
        {"prozess": modul.PROZESS, "sauber": "ja", "unsauber": True},
    ):
        stand = Pruefstand(Laufzeit, gespeichert=alt)
        await stand.starten()
        assert stand.aufgehoben
        assert (await lesen(stand))["unsauber_beendet"] is True


@pytest.mark.parametrize(
    "alt",
    [
        {},
        {"prozess": 5},
        {"prozess": None, "sauber": True},
        {"sauber": True, "unsauber": True},  # der Befund galt für den Start davor
        {"prozess": "x", "sauber": True, "unsauber": False, "spaeter_neu": 1},
    ],
    ids=str,
)
async def test_was_fehlt_oder_dazukommt_stoert_nicht(rechner, alt) -> None:
    stand = Pruefstand(Laufzeit, gespeichert=alt)
    await stand.starten()
    assert not stand.aufgehoben
    assert (await lesen(stand))["unsauber_beendet"] is False


async def test_zweimal_stoppen(rechner) -> None:
    """Kommt das zweite spät, läuft schon das nächste Modul, und dessen Eintrag gilt."""
    alt = Pruefstand(Laufzeit)
    await alt.starten()
    await alt.stoppen()
    neu = Pruefstand(Laufzeit, gespeichert=alt.gespeichert)
    await neu.starten()
    alt.gespeichert = neu.gespeichert
    await alt.stoppen()
    assert alt.gespeichert["sauber"] is False


async def test_gescheiterter_start_vergisst_den_absturz_nicht(rechner) -> None:
    """Der Main versucht es neu. Bis dahin darf nichts als „sauber“ dastehen."""
    absturz = {"prozess": "ein früherer", "sauber": False, "unsauber": False}
    stand = Pruefstand(Laufzeit, gespeichert=absturz)

    async def platte_voll(inhalt):
        raise OSError("No space left on device")

    stand.sofort_sichern, echt = platte_voll, stand.sofort_sichern
    with pytest.raises(OSError):
        await stand.starten()
    stand.sofort_sichern = echt
    await stand.stoppen()
    assert (stand.gespeichert, stand.ereignisse) == (absturz, [])

    stand = Pruefstand(Laufzeit, gespeichert=stand.gespeichert)
    await stand.starten()
    assert (await lesen(stand))["unsauber_beendet"] is True
    assert stand.ereignisse == [("unsauber_beendet", {})]


# --- Vertrag --------------------------------------------------------------------------


def test_auswahl(rechner) -> None:
    """„Unsauber beendet“ allein lohnt das Modul nicht."""
    assert Laufzeit.kann() == WERTE
    (rechner.wurzel / "proc/uptime").unlink()
    assert Laufzeit.kann() == {"ha_start", "ha_laufzeit", "unsauber_beendet"}
    (rechner.wurzel / "proc/self/stat").unlink()
    assert Laufzeit.kann() == set()


def test_ohne_ziel(rechner) -> None:
    assert (Laufzeit.ziele(), Laufzeit.ziele_umziehen({"x"})) == ({}, {})
    assert Laufzeit.teile("ha_start") == set()


async def test_neues_modul_weiss_nichts_vom_alten(uhr) -> None:
    """Die genannte Startzeit gilt nur, solange das Modul läuft."""
    alt = Pruefstand(Laufzeit, gespeichert={"prozess": "x", "sauber": False})
    await alt.starten()
    vorher = await lesen(alt)
    uhr.stellen(20)
    assert await lesen(alt) == vorher
    neu = Pruefstand(Laufzeit)
    assert neu.block.diagnose() == {"boot": None, "nur_neu_geladen": False}
    werte = await lesen(neu)
    assert werte["ha_start"] == vorher["ha_start"] + timedelta(seconds=20)
    assert werte["unsauber_beendet"] is False


async def test_nichts_bleibt_liegen(rechner) -> None:
    stand = Pruefstand(Laufzeit)
    await stand.starten()
    await lesen(stand)
    await stand.stoppen()
    assert (stand.takte, stand.dienste, stand.stoerungen) == ([], {}, [])


async def test_diagnose(rechner, uhr) -> None:
    """In einem LXC-Container startet der Wirt früher als der Container."""
    stand = Pruefstand(Laufzeit)
    await stand.starten()
    rechner.datei("proc/uptime", "7200.00 1.0\n")
    assert (await lesen(stand))["rechner_start"] == JETZT - timedelta(hours=2)
    boot = (JETZT - timedelta(hours=100)).isoformat()
    assert stand.block.diagnose() == {"boot": boot, "nur_neu_geladen": False}
    stand = Pruefstand(Laufzeit, gespeichert=stand.gespeichert)
    await stand.starten()
    assert stand.block.diagnose() == {"boot": None, "nur_neu_geladen": True}
