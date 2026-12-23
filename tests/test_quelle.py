"""Lesen von /proc und /sys, ohne Home Assistant."""

from __future__ import annotations

import shutil
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from custom_components.systempuls import quelle
from custom_components.systempuls.config_flow import _bester_fuehler
from custom_components.systempuls.quelle import LokaleQuelle
from custom_components.systempuls.speicher import Verlauf


@pytest.fixture
def ohne_pause(monkeypatch) -> None:
    """Zwei Messungen direkt nacheinander gelten als zwei Messungen."""
    monkeypatch.setattr(quelle, "MINDESTABSTAND", 0)


def test_ram(rechner) -> None:
    ram = LokaleQuelle().lesen({"ram"})["ram"]
    assert (ram["gesamt"], ram["belegt"], ram["verfuegbar"]) == (8192, 2048, 6144)
    assert (ram["belegt_prozent"], ram["frei_prozent"]) == (25.0, 12.5)
    assert ram["swap_gesamt"] is None  # kein Swap eingerichtet


def test_cpu_braucht_zwei_messungen(rechner, ohne_pause) -> None:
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
    assert q.lesen({"temperatur"}, {"temperatur": {a, b}})["temperatur"] == {a: 31.0}
    # Die kurze Kennung zählt nur, solange sie eindeutig ist
    kurz = "hwmon:drivetemp:temp1"
    assert q.lesen({"temperatur"}, {"temperatur": {kurz}})["temperatur"] == {kurz: 31.0}
    rechner.datei("sys/class/hwmon/hwmon3/temp1_input", "35000\n")
    assert q.lesen({"temperatur"}, {"temperatur": {kurz}})["temperatur"] == {}


def test_gleichnamige_fuehler_bleiben_unterscheidbar(rechner) -> None:
    """Zwei Chips ohne Gerät dahinter und ein Chip mit zweimal "Other"."""
    rechner.fuehler(2, "acpitz", 41000)
    rechner.fuehler(3, "acpitz", 52000)
    rechner.fuehler(4, "dell_smm", 43000, label="Other", temp=2)
    rechner.fuehler(4, "dell_smm", 44000, label="Other", temp=3)
    q = LokaleQuelle()
    neu = {k: v["wert"] for k, v in q.fuehler().items() if "acpi" in k or "dell" in k}
    assert neu == {
        "hwmon:acpitz:temp1@hwmon2": 41.0,
        "hwmon:acpitz:temp1@hwmon3": 52.0,
        "hwmon:dell_smm:Other temp2": 43.0,
        "hwmon:dell_smm:Other temp3": 44.0,
    }
    assert q.lesen({"temperatur"}, {"temperatur": set(neu)})["temperatur"] == neu


def test_doppelte_fuehler(rechner) -> None:
    """Ein Intel-Rechner zeigt Mainboard und CPU je zweimal."""
    rechner.zone(0, "acpitz", 27800, hwmon=2)
    rechner.zone(1, "x86_pkg_temp", 45000)
    q = LokaleQuelle()
    einzeln = [v["name"] for v in q.fuehler().values() if not v["doppelt"]]
    assert einzeln == ["nvme · Composite", "coretemp · Package id 0", "acpitz"]
    # Wer einen davon schon angedockt hat, behält ihn
    alt = {"thermal:x86_pkg_temp": 45.0, "hwmon:acpitz:temp1": 27.8}
    assert q.lesen({"temperatur"}, {"temperatur": set(alt)})["temperatur"] == alt
    # Ohne coretemp ist x86_pkg_temp der einzige CPU-Fühler
    shutil.rmtree(rechner.wurzel / "sys/class/hwmon/hwmon1")
    assert _bester_fuehler(q.fuehler()) == "thermal:x86_pkg_temp"
    for weg in ("hwmon/hwmon0", "thermal/thermal_zone1"):
        shutil.rmtree(rechner.wurzel / "sys/class" / weg)
    assert _bester_fuehler(q.fuehler()) == "thermal:acpitz"


def test_nachmessen(rechner) -> None:
    """Liest nur, was vorher gefunden wurde, und nichts, was weg ist."""
    q, cpu = LokaleQuelle(), "hwmon:coretemp:Package id 0"
    assert q.nachmessen({cpu}) == {}
    q.lesen({"temperatur"}, {"temperatur": {cpu}})
    datei = rechner.fuehler(1, "coretemp", 61000)
    assert q.nachmessen({cpu}) == {cpu: 61.0}
    datei.unlink()
    assert q.nachmessen({cpu}) == {}


def test_nur_angedockte_fuehler_werden_gemessen(rechner, monkeypatch) -> None:
    """Sonst hält die Abfrage Festplatten wach, die niemand beobachten will."""
    rechner.fuehler(2, "drivetemp", 31000)
    gemessen = []
    grad = LokaleQuelle._grad
    monkeypatch.setattr(
        LokaleQuelle, "_grad", lambda q, d: gemessen.append(d.parent.name) or grad(q, d)
    )
    cpu = "hwmon:coretemp:Package id 0"
    werte = LokaleQuelle().lesen({"temperatur"}, {"temperatur": {cpu}})
    assert werte["temperatur"] == {cpu: 45.0}
    assert gemessen == ["hwmon1"]


def test_schnelle_doppelabfrage(rechner, monkeypatch) -> None:
    """Kurz nacheinander gemessen gilt die letzte Rate weiter, statt zu fehlen."""
    uhr = [100.0]
    monkeypatch.setattr(quelle.time, "monotonic", lambda: uhr[0])
    q = LokaleQuelle()

    def lesen():
        w = q.lesen(
            {"cpu", "datentraeger", "netzwerk"},
            {"datentraeger": {"/config"}, "netzwerk": {"end0"}},
        )
        netz, platte = w["netzwerk"]["end0"], w["datentraeger"]["/config"]
        return netz.get("empfangen"), platte.get("lesen"), w["cpu"]["auslastung"]

    assert lesen() == (None, None, None)
    uhr[0] += 10
    rechner.netz(empfangen=10**9 + 12_500_000, gesendet=10**8)
    rechner.platte(gelesen=2048 + 20480, geschrieben=4096, ms=1000)
    rechner.cpu(belegt=1300, leer=9700)
    assert lesen() == (10, 1, 30)
    uhr[0] += 0.2
    rechner.cpu(belegt=1310, leer=9700)
    assert lesen() == (10, 1, 30)


def test_netzwerk_prozent_auf_zwei_stellen(rechner, monkeypatch) -> None:
    """An einem Gigabit-Anschluss stünde sonst fast immer 0,0 %."""
    uhr = [100.0]
    monkeypatch.setattr(quelle.time, "monotonic", lambda: uhr[0])
    q, ziel = LokaleQuelle(), {"netzwerk": {"end0"}}
    q.lesen({"netzwerk"}, ziel)
    uhr[0] += 10
    rechner.netz(empfangen=10**9 + 535_000, gesendet=10**8 + 12_500_000)
    w = q.lesen({"netzwerk"}, ziel)["netzwerk"]["end0"]
    assert (w["empfangen"], w["empfangen_prozent"]) == (0.428, 0.04)
    assert (w["senden"], w["senden_prozent"]) == (10, 1)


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
    rechner.datei("proc/net/route", "Iface Destination\nwlan0 00000000 0101A8C0\n")
    assert q.ziele("netzwerk") == {"wlan0": "wlan0 (Internet)", "end0": "end0"}


def test_belegt_wie_df(rechner, monkeypatch) -> None:
    """ext4 hält einen Teil zurück: belegt + frei ist weniger als gesamt."""
    gib = 1024**3 // 4096
    platte = SimpleNamespace(
        f_blocks=100 * gib, f_bfree=40 * gib, f_bavail=35 * gib, f_frsize=4096
    )
    monkeypatch.setattr(quelle.os, "statvfs", lambda _: platte)
    ziele = {"datentraeger": {"/config"}}
    w = LokaleQuelle().lesen({"datentraeger"}, ziele)["datentraeger"]["/config"]
    assert (w["gesamt"], w["belegt"], w["frei"]) == (102400, 61440, 35840)
    assert (w["belegt_prozent"], w["frei_prozent"]) == (63.2, 36.8)


def test_raspberry_pi(rechner) -> None:
    """SD-Karte, ein Fühler unter zwei Namen und Takt, aber kein Swap."""
    pi = rechner
    shutil.rmtree(pi.wurzel / "sys/class/hwmon")
    pi.zone(0, "cpu-thermal", 48312, hwmon=0)
    pi.datei("sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", "1500000\n")
    pi.datei("proc/self/mounts", "/dev/mmcblk0p8 /config ext4 rw 0 0\n")
    pi.datei("proc/diskstats", "179 8 mmcblk0p8 1 0 2048 5 1 0 4096 5 0 9 10\n")
    q = LokaleQuelle()
    fuehler = q.fuehler()
    assert _bester_fuehler(fuehler) == "thermal:cpu-thermal"
    assert [k for k, v in fuehler.items() if not v["doppelt"]] == [
        "thermal:cpu-thermal"
    ]
    kann = q.kann()
    assert "takt" in kann["cpu"]
    assert "swap_gesamt" not in kann["ram"]
    assert "schreiben" in kann["datentraeger"]


def test_rk3588(rechner) -> None:
    """Dort heißt der Fühler für die ganze CPU „package-thermal“."""
    shutil.rmtree(rechner.wurzel / "sys/class/hwmon")
    for nr, art in enumerate(("gpu-thermal", "package-thermal", "center-thermal")):
        rechner.zone(nr, art, 42000)
    assert _bester_fuehler(LokaleQuelle().fuehler()) == "thermal:package-thermal"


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


def test_startzeit_haengt_nicht_an_der_rundung(rechner, monkeypatch) -> None:
    """/proc/uptime rundet; das darf „Rechner gestartet“ nicht um 1 s verschieben."""
    genau = []
    monkeypatch.setattr(LokaleQuelle, "_startzeit", lambda _, n, t: genau.append(t))
    for versatz in (0, 0.5):
        uptime = time.clock_gettime(time.CLOCK_BOOTTIME) - versatz
        rechner.datei("proc/uptime", f"{uptime:.2f} 1.0\n")
        LokaleQuelle().lesen({"laufzeit"})
    erste, _, zweite, _ = genau
    assert abs(erste - zweite) < timedelta(seconds=0.2)

    # In LXC läuft die Uhr des Containers, die gilt dann auch
    rechner.datei("proc/uptime", "360000.5 1.0\n")
    LokaleQuelle().lesen({"laufzeit"})
    alter = datetime.now(UTC) - genau[-2]
    assert abs(alter.total_seconds() - 360000.5) < 1


def test_verlauf_behaelt_sieben_tage() -> None:
    v = Verlauf()
    for stunde in range(400):
        v.neu("a", 20 + stunde % 50, stunde * 3600.0)
    assert len(v.daten["a"]) == 168
    assert v.auswerten("a", 399 * 3600)["stunden"] == 168
    # Seit 100 Stunden nichts Neues: die älteren zählen trotzdem nicht mehr mit
    assert v.auswerten("a", 499 * 3600)["stunden"] == 68
    assert v.auswerten("a", 9999 * 3600) is None


def test_verlauf_uebersteht_eine_falsche_uhr() -> None:
    """Die Uhr geht beim Start kurz 10 Tage vor und wird dann gestellt."""
    v, jetzt = Verlauf(), 1000
    for stunde in range(jetzt - 99, jetzt + 1):
        v.neu("a", 40, stunde * 3600.0)
    v.neu("a", 45, (jetzt + 240) * 3600.0)
    werte = v.auswerten("a", jetzt * 3600)
    assert (werte["stunden"], werte["max"]) == (100, 40)
