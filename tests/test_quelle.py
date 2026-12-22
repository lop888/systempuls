"""Lesen von /proc und /sys, ohne Home Assistant."""

from __future__ import annotations

from custom_components.systempuls.quelle import LokaleQuelle
from custom_components.systempuls.speicher import Verlauf


def test_ram(rechner) -> None:
    ram = LokaleQuelle().lesen({"ram"})["ram"]
    assert (ram["gesamt"], ram["belegt"], ram["verfuegbar"]) == (8192, 2048, 6144)
    assert (ram["belegt_prozent"], ram["frei_prozent"]) == (25.0, 12.5)
    assert ram["swap_gesamt"] is None  # kein Swap eingerichtet


def test_cpu_braucht_zwei_messungen(rechner) -> None:
    q = LokaleQuelle()
    assert q.lesen({"cpu"})["cpu"]["auslastung"] is None
    rechner.cpu(belegt=1300, leer=9700)
    cpu = q.lesen({"cpu"})["cpu"]
    assert cpu["auslastung"] == 30.0
    assert cpu["auslastung_kern"] == {0: 30.0, 1: 30.0}


def test_takt_ohne_zahl_stoert_die_cpu_nicht(rechner) -> None:
    """Manche Treiber melden statt des Takts nur Text."""
    rechner.datei("sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", "<unknown>\n")
    cpu = LokaleQuelle().lesen({"cpu"})["cpu"]
    assert cpu["takt"] is None
    assert cpu["kerne"] == 2
    rechner.datei("sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq", "1800000\n")
    assert LokaleQuelle().lesen({"cpu"})["cpu"]["takt"] == 1800


def test_ein_defektes_modul_trifft_nur_sich(rechner) -> None:
    (rechner.wurzel / "proc/meminfo").unlink()
    werte = LokaleQuelle().lesen({"ram", "cpu"})
    assert werte["ram"] == {}
    assert werte["cpu"]["kerne"] == 2


def test_nicht_angeschlossener_fuehler_fehlt(rechner) -> None:
    assert set(LokaleQuelle().fuehler()) == {
        "hwmon:nvme:Composite",
        "hwmon:coretemp:Package id 0",
    }


def test_zwei_gleiche_fuehler(rechner) -> None:
    """Fällt einer von zweien aus, bleibt der andere unter seiner Kennung lesbar."""
    rechner.fuehler(2, "drivetemp", 31000, geraet="0:0:0:0")
    zweiter = rechner.fuehler(3, "drivetemp", 35000, geraet="1:0:0:0")
    q = LokaleQuelle()
    a, b = "hwmon:drivetemp:temp1@0:0:0:0", "hwmon:drivetemp:temp1@1:0:0:0"
    assert {a, b} <= set(q.fuehler())
    zweiter.unlink()
    werte = q.lesen({"temperatur"})["temperatur"]
    assert werte[a] == 31.0
    assert b not in werte


def test_laufwerke(rechner) -> None:
    """Das HA-Laufwerk zuerst, jede Platte einmal, Umlaute lesbar, kein Netzlaufwerk."""
    q = LokaleQuelle()
    assert list(q.ziele("datentraeger")) == ["/config", "/media/Müllers Platte"]
    # für sdb1 gibt es keine Zähler, also werden auch keine Raten angeboten
    assert "lesen" in q.kann_ziel("datentraeger", "/config")
    assert "lesen" not in q.kann_ziel("datentraeger", "/media/Müllers Platte")


def test_anschluesse(rechner) -> None:
    """Der Weg ins Internet zuerst; lo und veth fehlen."""
    q = LokaleQuelle()
    assert list(q.ziele("netzwerk")) == ["end0", "wlan0"]
    assert {"link", "senden_prozent"} <= q.kann_ziel("netzwerk", "end0")
    # WLAN und virtuelle Karten nennen keine Geschwindigkeit
    assert not {"link", "senden_prozent"} & q.kann_ziel("netzwerk", "wlan0")


def test_echter_rechner() -> None:
    """Auf dem Rechner, auf dem die Tests laufen, kommen sinnvolle Werte heraus."""
    q = LokaleQuelle("/")
    werte = q.lesen({"ram", "cpu", "laufzeit", "temperatur"})
    assert 0 < werte["ram"]["belegt_prozent"] < 100
    assert werte["cpu"]["kerne"] > 0
    assert (
        0 <= werte["laufzeit"]["ha_laufzeit"] <= werte["laufzeit"]["rechner_laufzeit"]
    )
    assert isinstance(werte["temperatur"], dict)


def test_verlauf_behaelt_sieben_tage() -> None:
    v = Verlauf()
    for stunde in range(400):
        v.neu("a", 20 + stunde % 50, stunde * 3600.0)
    assert len(v.daten["a"]) == 168
    assert v.auswerten("a", 399 * 3600)["stunden"] == 168
    assert v.auswerten("a", 9999 * 3600) is None
