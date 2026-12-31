"""Modul Netzwerk allein, ohne Main und ohne Home Assistant."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from custom_components.systempuls.gemeinsam import Probe, Pruefpunkt, Ziel
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.netzwerk import modul
from custom_components.systempuls.module.netzwerk.modul import Netzwerk

RATEN = ("empfangen", "senden", "senden_prozent")
MANIFEST = json.loads(Path(modul.__file__).with_name("modul.json").read_text("utf-8"))


@pytest.fixture
def uhr(monkeypatch) -> list[float]:
    """Steht still, bis der Test sie weiterstellt."""
    stand = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: stand[0])
    return stand


def _end0() -> Netzwerk:
    """Der Anschluss end0, noch nie abgefragt."""
    return Netzwerk(Probe(), "end0")


def _raten(q: Netzwerk) -> tuple:
    werte = q.lesen()
    return tuple(werte.get(k) for k in RATEN)


def _anzeigen() -> dict[str, str]:
    return {name: ziel.anzeige for name, ziel in Netzwerk.ziele().items()}


def _schreiben(rechner, datei: str, zeilen: list[str]) -> None:
    """Auch mit Bytes, die kein gültiges UTF-8 sind."""
    inhalt = "\n".join(zeilen).encode("utf-8", "surrogateescape")
    (rechner.wurzel / datei).write_bytes(inhalt)


# --- Raten


def test_schnelle_doppelabfrage(rechner, uhr) -> None:
    """Kurz nacheinander gemessen gilt die letzte Rate weiter, statt zu fehlen."""
    q = _end0()
    assert q.lesen().get("empfangen") is None
    uhr[0] += 10
    rechner.netz(empfangen=10**9 + 12_500_000, gesendet=10**8)
    assert q.lesen()["empfangen"] == 10
    uhr[0] += 0.2
    rechner.netz(empfangen=10**9 + 15_000_000, gesendet=10**8)
    assert q.lesen()["empfangen"] == 10


@pytest.mark.parametrize("betroffen", ["beide Zähler", "nur einer"])
def test_zaehlerreset_bei_einer_doppelabfrage(rechner, uhr, betroffen) -> None:
    """Er zählt sofort. Sonst gälte noch einmal die alte Rate und danach fehlte eine."""
    q = _end0()

    def zaehler(byte: int, zweiter: int = 0) -> None:
        """zweiter: Vorsprung für das Senden."""
        rechner.netz(empfangen=byte, gesendet=byte + zweiter)

    keine, normal = (None,) * 3, (10, 10, 1)
    zaehler(10**9)
    assert _raten(q) == keine
    uhr[0] += 10
    zaehler(10**9 + 12_500_000)
    assert _raten(q) == normal
    uhr[0] += 0.2
    rest = 0 if betroffen == "beide Zähler" else 2 * 10**9
    zaehler(0, zweiter=rest)
    assert _raten(q) == keine
    uhr[0] += 0.2  # noch eine Doppelabfrage: Basis bleibt die Messung nach dem Reset
    assert _raten(q) == keine
    uhr[0] += 9.8
    zaehler(12_500_000, zweiter=rest)
    assert _raten(q) == normal


def test_doppelabfrage_verschiebt_die_basis_nicht(rechner, uhr) -> None:
    """Die nächste Rate gilt für die ganze Zeit seit der letzten echten Messung."""
    q, empfangen = _end0(), []
    for pause, byte in ((0, 0), (10, 12_500_000), (0.2, 13_500_000), (9.8, 37_500_000)):
        uhr[0] += pause
        rechner.netz(empfangen=byte, gesendet=0)
        empfangen.append(q.lesen().get("empfangen"))
    assert empfangen == [None, 10, 10, 20]


@pytest.mark.parametrize("luecke", [True, False])
def test_neuer_anschluss_mit_altem_namen(rechner, uhr, luecke) -> None:
    """Ein VPN oder USB-Adapter kommt mit höherem Zähler wieder."""
    q, nummer = _end0(), "sys/class/net/end0/ifindex"

    def empfangen():
        return q.lesen().get("empfangen")

    rechner.datei(nummer, "2\n")
    empfangen()
    if luecke:
        uhr[0] += 10
        rechner.datei("proc/net/dev", "Inter-|\n face |\n")
        assert empfangen() is None
    else:
        rechner.datei(nummer, "9\n")
    uhr[0] += 10
    rechner.netz(empfangen=50 * 10**9, gesendet=10**8)
    assert empfangen() is None  # hier standen bis zu 39.200 Mbit/s
    uhr[0] += 10
    rechner.netz(empfangen=50 * 10**9 + 12_500_000, gesendet=10**8)
    assert empfangen() == 10


def test_netzwerk_prozent_auf_zwei_stellen(rechner, uhr) -> None:
    """An einem Gigabit-Anschluss stünde sonst fast immer 0,0 %."""
    q = _end0()
    q.lesen()
    uhr[0] += 10
    rechner.netz(empfangen=10**9 + 535_000, gesendet=10**8 + 12_500_000)
    w = q.lesen()
    assert (w["empfangen"], w["empfangen_prozent"]) == (0.428, 0.04)
    assert (w["senden"], w["senden_prozent"]) == (10, 1)


def test_abgebrochene_abfrage_verhindert_die_naechste_rate(rechner, uhr) -> None:
    q, empfangen = _end0(), []
    for nr in range(5):
        rechner.netz(empfangen=nr * 12_500_000, gesendet=0)
        if nr == 2:
            (rechner.wurzel / "proc/net/dev").unlink()
            with pytest.raises(FileNotFoundError):  # fängt und meldet der Main
                q.lesen()
        else:
            empfangen.append(q.lesen().get("empfangen"))
        uhr[0] += 10
    assert empfangen == [None, 10, None, 10]


# Was in /sys/class/net/end0/speed steht -> Linkgeschwindigkeit. None: Datei fehlt
TEMPO = {
    "2500\n": 2500,
    "-1\n": None,  # Kabel steckt nicht
    "0\n": None,
    "": None,
    "unknown\n": None,
    None: None,  # WLAN und virtuelle Karten
}


@pytest.mark.parametrize("text", TEMPO)
def test_ohne_linkgeschwindigkeit_kein_anteil(rechner, uhr, text) -> None:
    """Die Raten selbst bleiben, nur der Anteil braucht ein Ganzes."""
    datei = rechner.datei("sys/class/net/end0/speed", text or "")
    if text is None:
        datei.unlink()
    q, link = _end0(), TEMPO[text]
    q.lesen()
    uhr[0] += 10
    rechner.netz(empfangen=10**9 + 12_500_000, gesendet=10**8)
    w = q.lesen()
    assert (w["link"], w["empfangen"], w["senden"]) == (link, 10, 0)
    assert (w["empfangen_prozent"], w["senden_prozent"]) == (
        (0.4, 0) if link else (None, None)
    )


# --- Defekte Zeilen


# Zeile in /proc/net/dev -> ob sie zum angedockten Anschluss gehört
DEFEKTER_ANSCHLUSS = {
    "veth9: 5 1": False,
    "veth9": False,
    "": False,
    "veth9: x 1 0 0 0 0 0 0 5 1": False,
    "v\udcff: 5 1 0 0 0 0 0 0 5 1": False,  # kein gültiges UTF-8
    "end0:": True,
    "end0: 5 1 0 0": True,
    "end0: 5 1 0 0 0 0 0 0 -5 1": True,
}


@pytest.mark.parametrize("zeile", DEFEKTER_ANSCHLUSS)
def test_defekte_zeile_beim_netzwerk(rechner, uhr, caplog, zeile) -> None:
    """Sie kostet höchstens ihren eigenen Anschluss die Werte, und nur so lange."""
    eigene, empfangen = DEFEKTER_ANSCHLUSS[zeile], []
    stand, datei = Pruefstand(Netzwerk, "end0"), "proc/net/dev"
    for nr in range(5):
        rechner.netz(empfangen=nr * 12_500_000, gesendet=0)
        if nr == 2:
            zeilen = (rechner.wurzel / datei).read_text("utf-8").splitlines()
            if eigene:
                zeilen = [zeile if z.startswith("end0") else z for z in zeilen]
            else:
                zeilen = [*zeilen[:2], zeile, *zeilen[2:], zeile]
            _schreiben(rechner, datei, zeilen)
        empfangen.append(stand.block.lesen().get("empfangen"))
        uhr[0] += 10
    assert empfangen == ([None, 10, None, None, 10] if eigene else [None, *[10] * 4])
    assert not caplog.records
    assert not stand.stoerungen


# Tabelle in /proc -> wie viele Zeilen Überschrift sie hat
TABELLEN = {"proc/net/dev": 2, "proc/net/route": 1}


@pytest.mark.parametrize("zeile", ["Name:", "x \udcff", "", "nas  cifs rw 0 0"])
@pytest.mark.parametrize("datei", TABELLEN)
def test_fremde_defekte_zeile_aendert_nichts(rechner, caplog, datei, zeile) -> None:
    """Weder an den Werten noch an der Auswahl."""

    def alles():
        auswahl = Netzwerk.ziele()
        staende = {name: Pruefstand(Netzwerk, name) for name in auswahl}
        werte = {name: stand.block.lesen() for name, stand in staende.items()}
        assert not any(stand.stoerungen for stand in staende.values())
        return list(auswahl.items()), werte

    vorher = alles()
    assert vorher[0]
    assert all(vorher[1].values())
    kopf = TABELLEN[datei]
    zeilen = (rechner.wurzel / datei).read_text("utf-8").splitlines()
    _schreiben(rechner, datei, [*zeilen[:kopf], zeile, *zeilen[kopf:], zeile])
    assert alles() == vorher
    assert not caplog.records


# --- Was sich andocken lässt


def test_anschluesse(rechner) -> None:
    """Der Weg ins Internet zuerst; lo und veth fehlen."""
    assert list(Netzwerk.ziele()) == ["end0", "wlan0"]
    assert {"link", "senden_prozent"} <= Netzwerk.kann("end0")
    # WLAN und virtuelle Karten nennen keine Geschwindigkeit
    assert not {"link", "senden_prozent"} & Netzwerk.kann("wlan0")
    rechner.datei("proc/net/route", "Iface Destination\nwlan0 00000000 0101A8C0\n")
    assert _anzeigen() == {"wlan0": "wlan0 (Internet)", "end0": "end0"}
    assert list(Netzwerk.ziele()) == ["wlan0", "end0"]


# Routen in der Reihenfolge des Kernels -> Anschlüsse, die vorn stehen
WEGE = {
    "VPN legt zwei Hälften darüber": (
        ("tun0 0.0.0.0/1", "wlan0 0.0.0.0/0 600", "tun0 128.0.0.0/1"),
        ["wlan0"],
    ),
    "nur eine Hälfte": (("tun0 0.0.0.0/1",), []),
    "WLAN neben dem Kabel": (("end0 0.0.0.0/0 100", "wlan0 0.0.0.0/0 600"), ["end0"]),
    "andersherum": (("wlan0 0.0.0.0/0 600", "end0 0.0.0.0/0 100"), ["end0"]),
    "VPN als Standard": (("tun0 0.0.0.0/0 50", "end0 0.0.0.0/0 100"), ["tun0"]),
    "einer doppelt": (
        ("wlan0 0.0.0.0/0 50", "end0 0.0.0.0/0 100", "wlan0 0.0.0.0/0 600"),
        ["wlan0"],
    ),
    "gleich gut": (("wlan0 0.0.0.0/0 100", "tun0 0.0.0.0/0 100"), ["tun0", "wlan0"]),
    "gesperrt": (("* 0.0.0.0/0 0 0201", "wlan0 0.0.0.0/0 600"), ["wlan0"]),
    "nicht aktiv": (("end0 0.0.0.0/0 0 0002", "wlan0 0.0.0.0/0 600"), ["wlan0"]),
    "unbekannter Anschluss": (("ppp0 0.0.0.0/0", "wlan0 0.0.0.0/0 600"), ["wlan0"]),
    "defekte Metrik": (("end0 0.0.0.0/0 x", "wlan0 0.0.0.0/0 600"), ["wlan0"]),
    "kein Weg hinaus": (("end0 192.168.0.0/24 100",), []),
}


@pytest.mark.parametrize("lage", WEGE)
def test_weg_ins_internet(rechner, lage) -> None:
    """0.0.0.0/1 beginnt wie die Standardroute. Hier hieß dann das VPN „Internet“."""
    routen, vorn = WEGE[lage]
    with (rechner.wurzel / "proc/net/dev").open("a") as datei:
        datei.write("tun0: 7 1 0 0 0 0 0 0 7 1 0 0 0 0 0 0\n")
    rechner.routen(*routen)
    ziele = _anzeigen()
    alle = ["end0", "tun0", "wlan0"]
    assert list(ziele) == vorn + [n for n in alle if n not in vorn]
    # Bei zweien, die gleich gut sind, wäre die Angabe geraten
    internet = vorn if len(vorn) == 1 else []
    assert [n for n, name in ziele.items() if name != n] == internet
    # Die Diagnose sagt dasselbe wie die Auswahl
    wege = [n for n in ziele if Netzwerk(Probe(), n).diagnose()["internet"]]
    assert wege == internet


def test_echte_karten_vor_virtuellen(rechner) -> None:
    """Bei gleichem Rang steht vorn, hinter wem ein Gerät steckt."""
    with (rechner.wurzel / "proc/net/dev").open("a") as datei:
        datei.write("docker0: 7 1 0 0 0 0 0 0 7 1 0 0 0 0 0 0\n")
    (rechner.wurzel / "sys/class/net/wlan0/device").mkdir()
    assert list(Netzwerk.ziele()) == ["end0", "wlan0", "docker0"]


def test_ziele_wie_der_main_sie_braucht(rechner) -> None:
    """Der Name ist die Kennung, in der Auswahl steht dabei, wo es ins Internet geht."""
    assert Netzwerk.ziele() == {
        "end0": Ziel(name="end0", anzeige="end0 (Internet)"),
        "wlan0": Ziel(name="wlan0", anzeige="wlan0"),
    }
    assert Netzwerk.zielname("abgezogen0") == "abgezogen0"


def test_ziele_nicht_lesbar(rechner, caplog) -> None:
    (rechner.wurzel / "proc/net/dev").unlink()
    assert Netzwerk.ziele() == {}
    (zeile,) = caplog.records
    assert zeile.levelname == "WARNING"
    assert zeile.getMessage().startswith("Ziele für netzwerk nicht lesbar: ")


def test_ohne_routen_fehlt_nur_die_angabe(rechner, caplog) -> None:
    """Etwa in einem Kernel ohne IPv4."""
    (rechner.wurzel / "proc/net/route").unlink()
    assert _anzeigen() == {"end0": "end0", "wlan0": "wlan0"}
    assert not caplog.records


# --- Vertrag mit dem Main


async def test_lebenslauf(rechner) -> None:
    """Starten, abfragen, stoppen, noch einmal stoppen. Es bleibt nichts übrig."""
    stand = Pruefstand(Netzwerk, "end0")
    await stand.starten()
    daten = await stand.abfragen()
    assert (daten.werte["empfangen_gesamt"], daten.werte["link"]) == (954, 1000)
    assert daten.attribute == {}
    await stand.stoppen()
    await stand.stoppen()
    assert stand.takte == stand.ereignisse == stand.stoerungen == []


async def test_nichts_gespeichert(rechner) -> None:
    """Zähler von vor einem Neustart taugen nicht, deshalb hebt es keine auf."""
    stand = Pruefstand(Netzwerk, "end0", gespeichert={"unsinn": [1]})
    await stand.starten()
    await stand.abfragen()
    await stand.stoppen()
    assert stand.speicherstand() == {"unsinn": [1]}
    assert not stand.aufgehoben


async def test_ausfall_ist_eine_luecke(rechner) -> None:
    """Weg ist weg, egal ob der Anschluss fehlt oder die ganze Tabelle."""
    stand = Pruefstand(Netzwerk, "end0")
    assert (await stand.abfragen()).werte
    rechner.datei("proc/net/dev", "Inter-|\n face |\n")
    assert (await stand.abfragen()).werte == {}
    (rechner.wurzel / "proc/net/dev").unlink()
    assert (await stand.abfragen()).werte == {}
    assert not stand.stoerungen


def test_neues_objekt_weiss_nichts_vom_alten(rechner, uhr) -> None:
    """Nach einem Neustart des Moduls beginnen die Raten von vorn."""
    alt = _end0()
    alt.lesen()
    uhr[0] += 10
    assert "empfangen" in alt.lesen()
    uhr[0] += 10
    neu = _end0()
    assert neu.diagnose() == {"internet": True}
    assert "empfangen" not in neu.lesen()
    assert "empfangen" in alt.lesen()


def test_jedes_objekt_rechnet_fuer_sich(rechner, uhr) -> None:
    """Ist ein Anschluss kurz weg, fehlt nur dessen Rate."""
    zeile = "{}: {} 1 0 0 0 0 0 0 0 1 0 0 0 0 0 0\n"
    a, b, verlauf = _end0(), Netzwerk(Probe(), "wlan0"), []
    for nr in range(5):
        tabelle = "Inter-|\n face |\n" + zeile.format("end0", nr * 12_500_000)
        if nr != 2:
            tabelle += zeile.format("wlan0", nr * 25_000_000)
        rechner.datei("proc/net/dev", tabelle)
        verlauf.append((a.lesen().get("empfangen"), b.lesen().get("empfangen")))
        uhr[0] += 10
    assert verlauf == [(None, None), (10, 20), (10, None), (10, None), (10, 20)]


def test_kann_haelt_wort(rechner, uhr) -> None:
    """Was der Dialog anbietet, steht im Manifest und kommt nach zwei Messungen auch."""
    for name in Netzwerk.ziele():
        q = Netzwerk(Probe(), name)
        q.lesen()
        uhr[0] += 10
        da = {key for key, wert in q.lesen().items() if wert is not None}
        assert Netzwerk.kann(name) == da
    assert Netzwerk.kann("end0") == {w["key"] for w in MANIFEST["werte"]}
    assert Netzwerk.kann("abgezogen0") == Netzwerk.kann() == set()


def test_kann_ohne_tabelle(rechner) -> None:
    (rechner.wurzel / "proc/net/dev").unlink()
    assert Netzwerk.kann("end0") == set()


async def test_selbsttest(rechner) -> None:
    """Er nennt, was von den angehakten Werten hier nicht zu messen ist."""
    stand = Pruefstand(Netzwerk, "wlan0", angehakt={"senden", "link"})
    assert await stand.block.selbsttest() == [Pruefpunkt("messung", False, "link")]
    stand = Pruefstand(Netzwerk, "end0", angehakt={"senden", "link"})
    assert await stand.block.selbsttest() == [Pruefpunkt("messung", True)]


def test_diagnose(rechner) -> None:
    """Nummer und Tempo wie im Kernel, auch wenn daraus kein Messwert wird."""
    rechner.datei("sys/class/net/end0/ifindex", "2\n")
    q = _end0()
    assert q.diagnose() == {"internet": True}
    q.lesen()
    erwartet = {"nummer": "2", "tempo": "1000", "internet": True}
    assert q.diagnose() == json.loads(json.dumps(q.diagnose())) == erwartet
    wlan = Netzwerk(Probe(), "wlan0")
    wlan.lesen()
    assert wlan.diagnose() == {"nummer": None, "tempo": "-1", "internet": False}
    # Die Diagnose braucht man gerade dann, wenn etwas fehlt
    (rechner.wurzel / "proc/net/dev").unlink()
    assert q.diagnose() == {**erwartet, "internet": None}


def test_echter_rechner() -> None:
    """Auf dem Rechner, auf dem die Tests laufen, kommen sinnvolle Werte heraus."""
    for name in Netzwerk.ziele():  # in manchen Containern gibt es keinen
        werte = Netzwerk(Probe(), name).lesen()
        assert werte["empfangen_gesamt"] >= 0
        assert werte["gesendet_gesamt"] >= 0
        assert werte["link"] is None or werte["link"] > 0
