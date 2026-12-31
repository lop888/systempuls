"""Lesen von /proc und /sys, ohne Home Assistant."""

from __future__ import annotations

import errno
import random
import shutil
import threading
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from custom_components.systempuls import quelle
from custom_components.systempuls.config_flow import _bester_fuehler
from custom_components.systempuls.quelle import LokaleQuelle
from custom_components.systempuls.speicher import Verlauf

CPU = "hwmon:coretemp:Package id 0"


@pytest.fixture
def ohne_pause(monkeypatch) -> None:
    """Zwei Messungen direkt nacheinander gelten als zwei Messungen."""
    monkeypatch.setattr(quelle, "MINDESTABSTAND", 0)


@pytest.fixture
def uhr(monkeypatch) -> list[float]:
    """Steht still, bis der Test sie weiterstellt."""
    stand = [100.0]
    monkeypatch.setattr(quelle.time, "monotonic", lambda: stand[0])
    return stand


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


@pytest.mark.parametrize("load", [None, "", "0.5 0.4", "a b c", "0.5 0.4 \udcff"])
def test_cpu_ohne_load(rechner, uhr, caplog, load) -> None:
    """Hier fielen mit dem Load auch Auslastung, Kerne und Takt aus."""
    caplog.set_level("INFO")
    rechner.datei("sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", "1800000\n")
    datei, q, verlauf = rechner.wurzel / "proc/loadavg", LokaleQuelle(), []
    for nr in range(5):
        if nr == 1 and load is None:
            datei.unlink()
        elif nr == 1:
            datei.write_bytes(load.encode("utf-8", "surrogateescape"))
        elif nr == 4:
            datei.write_text("0.50 0.40 0.30 1/200 999\n")
        rechner.cpu(belegt=1000 + nr * 300, leer=9000 + nr * 700)
        cpu = q.lesen({"cpu"})["cpu"]
        assert (cpu["kerne"], cpu["takt"]) == (2, 1800)
        assert cpu["auslastung"] == cpu["auslastung_kern"][1] == (30 if nr else None)
        verlauf.append([cpu[f"load_{x}"] for x in (1, 5, 15, "prozent")])
        uhr[0] += 10
    da, fehlt = [0.5, 0.4, 0.3, 25], [None] * 4
    assert verlauf == [da, fehlt, fehlt, fehlt, da]
    assert [r.levelname for r in caplog.records] == ["WARNING", "INFO"]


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


PLATTEN = {
    "hwmon:nvme:Composite@0000:03:00.0": 33,
    "hwmon:nvme:Composite@0000:04:00.0": 44,
    "hwmon:drivetemp:temp1@0000:00:17.0-ata-1": 21,
    "hwmon:drivetemp:temp1@0000:00:17.0-ata-2": 22,
}


def test_gleiche_platten_nach_einem_neustart(rechner) -> None:
    """Linux nummeriert sie dann neu, und ein Modul zeigte die andere Platte."""
    rechner.platten()
    angedockt = {k: v["wert"] for k, v in LokaleQuelle().fuehler().items()}
    for nvme, vorher in (("43", 0), ("34", 1), ("43", 2)):
        rechner.platten(nvme, vorher)
        ziele = {"temperatur": set(angedockt)}
        assert LokaleQuelle().lesen({"temperatur"}, ziele)["temperatur"] == angedockt
    assert angedockt == PLATTEN


def test_gleiche_platten_sind_erkennbar(rechner) -> None:
    rechner.platten()
    alle = LokaleQuelle().fuehler().values()
    assert [(v["name"], v["modell"]) for v in alle] == [
        ("nvme · Composite (03:00.0)", "Modell 3"),
        ("nvme · Composite (04:00.0)", "Modell 4"),
        ("drivetemp · temp1 (00:17.0-ata-1)", None),
        ("drivetemp · temp1 (00:17.0-ata-2)", None),
    ]


def test_kennungen_von_frueher(rechner) -> None:
    """Es zählt, wer jetzt so heißt. Alles andere bleibt, wie es ist."""
    rechner.platten("43", vorher=1)
    rechner.fuehler(8, "coretemp", 45000, label="Package id 0")
    rechner.fuehler(9, "k10temp", 45000, label="Tctl", geraet="18.3")
    unveraendert = {
        CPU,
        "hwmon:nvme:Composite",
        "hwmon:nvme:Composite@nvme7",
        "hwmon:nvme:Sensor 1@hwmon0",
        "hwmon:k10temp:Tctl@18.3",
        "thermal:acpitz@thermal_zone0",
        *PLATTEN,
    }
    umzug = {
        "hwmon:nvme:Composite@nvme0": "hwmon:nvme:Composite@0000:04:00.0",
        "hwmon:nvme:Sensor 1@nvme1": "hwmon:nvme:Sensor 1@0000:03:00.0",
        "hwmon:drivetemp:temp1@1:0:0:0": "hwmon:drivetemp:temp1@0000:00:17.0-ata-1",
    }
    assert LokaleQuelle().feste_kennungen(unveraendert | set(umzug)) == umzug


@pytest.mark.parametrize(
    ("pfad", "geraet"),
    [
        ("pci0000:00/0000:00:1d.0/0000:03:00.0/nvme/nvme1", "0000:03:00.0"),
        ("platform/soc/27bcc0000.nvme/nvme/nvme0", "27bcc0000.nvme"),
        ("pci0000:00/0000:00:17.0/ata3/host2/target2:0:0/2:0:0:0", None),
        ("pci0000:00/0000:00:17.0/ata5/host7/target7:0:0/7:0:0:0", "-ata-3"),
        ("pci0000:00/0000:00:17.0/ata5/host7/target7:0:1/7:0:1:0", "-ata-3-0:1:0"),
        # Hier ist die Nummer das Einzige, was es gibt, oder sie ist schon fest
        ("virtual/nvme-fabrics/ctl/nvme0", None),
        ("pci0000:00/0000:01:00.0/host0/port-0:3/target0:0:3/0:0:3:0", None),
        ("pci0000:00/0000:00:18.3", None),
        ("platform/coretemp.0", None),
        ("virtual/thermal/thermal_zone0", None),
    ],
)
def test_woran_ein_geraet_steckt(rechner, pfad, geraet) -> None:
    """Pfade von echten Rechnern. None: Es bleibt beim Namen von Linux."""
    ordner = "sys/devices/pci0000:00/0000:00:17.0/ata5/ata_port/ata5"
    rechner.datei(f"{ordner}/port_no", "3\n")
    if geraet is None:
        geraet = pfad.rpartition("/")[2]
    elif geraet.startswith("-"):
        geraet = f"0000:00:17.0{geraet}"
    rechner.fuehler(2, "chip", 41000, geraet=f"sys/devices/{pfad}")
    rechner.fuehler(3, "chip", 42000, geraet="anderswo")
    gleiche = [k for k in LokaleQuelle().fuehler() if "chip" in k]
    assert gleiche == [f"hwmon:chip:temp1@{geraet}", "hwmon:chip:temp1@anderswo"]


def _lesefehler(rechner, monkeypatch) -> None:
    lesen = quelle.Path.read_text

    def read_text(datei, *args, **kwargs):
        if str(datei).endswith("hwmon1/temp1_input"):
            raise OSError(errno.EIO, "Input/output error")
        return lesen(datei, *args, **kwargs)

    monkeypatch.setattr(quelle.Path, "read_text", read_text)


# Womit ein Fühler ausfällt und was dazu im Log steht
STUMM = {
    "Lesefehler": (_lesefehler, "Input/output error"),
    "Text statt Zahl": (lambda r, _: r.fuehler(1, "coretemp", "n/a"), "'n/a'"),
    "leer": (lambda r, _: r.fuehler(1, "coretemp", ""), "dort steht ''"),
    "abgeklemmt": (lambda r, _: r.fuehler(1, "coretemp", -273000), "'-273000'"),
    "verschwunden": (
        lambda r, _: shutil.rmtree(r.wurzel / "sys/class/hwmon/hwmon1"),
        "nicht gefunden",
    ),
    "zweiter gleicher": (
        lambda r, _: r.fuehler(2, "coretemp", 50000, label="Package id 0"),
        "neu auswählen",
    ),
}


@pytest.mark.parametrize("wie", STUMM)
def test_fuehler_ohne_messwert_steht_im_log(rechner, monkeypatch, caplog, wie) -> None:
    """Einmal je Ausfall und mit der Ursache. Bisher fehlte dazu jedes Wort."""
    caplog.set_level("INFO")
    q, (ausfall, grund) = LokaleQuelle(), STUMM[wie]
    for _ in range(2):
        assert _grade(q) == {CPU: 45}
        with monkeypatch.context() as m:
            ausfall(rechner, m)
            for _ in range(3):
                assert _grade(q) == {}
        shutil.rmtree(rechner.wurzel / "sys/class/hwmon/hwmon2", ignore_errors=True)
        rechner.fuehler(1, "coretemp", 45000, label="Package id 0")
        for _ in range(3):
            assert _grade(q) == {CPU: 45}
        ausgefallen, wieder_da = caplog.records
        assert (ausgefallen.levelname, wieder_da.levelname) == ("WARNING", "INFO")
        assert "coretemp · Package id 0" in ausgefallen.getMessage()
        assert grund in ausgefallen.getMessage()
        caplog.clear()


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


def test_nachmessen_haengt_nur_beim_haengenden(rechner, haengt) -> None:
    """Zwei Prozessoren: Antwortet der eine nicht, wird der andere trotzdem gemessen."""
    zweite = "hwmon:coretemp:Package id 1"
    rechner.fuehler(2, "coretemp", 52000, label="Package id 1")
    q, gemessen = LokaleQuelle(), threading.Event()
    q.lesen({"temperatur"}, {"temperatur": {CPU, zweite}})
    haengt(LokaleQuelle, "_grad", "hwmon1/temp1_input")
    grad = q._grad

    def merken(datei):
        if datei.parent.name == "hwmon2":
            gemessen.set()
        return grad(datei)

    q._grad, ergebnis = merken, []
    faden = threading.Thread(
        target=lambda: ergebnis.append(q.nachmessen([CPU, zweite])), daemon=True
    )
    faden.start()
    assert gemessen.wait(2)
    haengt.loesen()
    assert ergebnis == [{CPU: 45, zweite: 52}]


# Was vom Chip der NVMe hängt. Ab Linux 6.18 sind auch die Namen gesperrt, solange dort
# eine Messung läuft
HAENGT = {"Messwert": "_grad", "Name": "_kanal"}


@pytest.mark.parametrize("kennung", [CPU, "hwmon:nvme:Composite@nvme1"])
@pytest.mark.parametrize("was", HAENGT)
def test_abfrage_ruehrt_fremde_chips_nicht_an(rechner, haengt, was, kennung) -> None:
    """Sonst fehlt mit einer sterbenden NVMe auch die Temperatur der CPU."""
    rechner.fuehler(2, "nvme", 41000, label="Composite", geraet="nvme1")
    haengt(LokaleQuelle, HAENGT[was], "hwmon0/temp1_input")
    q, beginn = LokaleQuelle(), time.monotonic()
    grad = 45 if kennung == CPU else 41
    assert _grade(q, kennung) == q.nachmessen({kennung}) == {kennung: grad}
    assert time.monotonic() - beginn < 2


@pytest.mark.parametrize("was", HAENGT)
def test_auswahl_trotz_haengendem_fuehler(rechner, haengt, monkeypatch, was) -> None:
    """Die Auswahl zeigt, wer antwortet. Je Fühler bleibt höchstens ein Zugriff übrig."""
    zugriffe, echt = [], getattr(LokaleQuelle, HAENGT[was])
    monkeypatch.setattr(
        LokaleQuelle,
        HAENGT[was],
        lambda q, d: zugriffe.append(d.parent.name) or echt(q, d),
    )
    haengt(LokaleQuelle, HAENGT[was], "hwmon0/temp1_input")
    for _ in range(5):  # so oft geht der Dialog auf
        assert list(LokaleQuelle().fuehler()) == [CPU]
    kann = LokaleQuelle().kann()
    assert "belegt" in kann["ram"]
    assert "aktuell" in kann["temperatur"]
    assert "hwmon0" not in zugriffe  # er wartet noch davor

    haengt.loesen()
    assert zugriffe.count("hwmon0") == 1
    assert set(LokaleQuelle().fuehler()) == {CPU, "hwmon:nvme:Composite"}


def test_anderer_kanal_am_selben_chip(rechner, haengt) -> None:
    rechner.fuehler(2, "dell_smm", 43000, label="CPU")
    rechner.fuehler(2, "dell_smm", 44000, label="GPU", temp=2)
    haengt(LokaleQuelle, "_grad", "hwmon2/temp1_input")
    namen = [v["name"] for v in LokaleQuelle().fuehler().values()]
    assert "dell_smm · GPU" in namen
    assert "dell_smm · CPU" not in namen


@pytest.mark.parametrize("was", HAENGT)
def test_gleicher_fuehler_haengt(rechner, haengt, was) -> None:
    """Der andere bekommt gleich die lange Kennung. Die kurze gälte nur, bis er antwortet."""
    rechner.fuehler(2, "nvme", 41000, label="Composite", geraet="nvme1")
    haengt(LokaleQuelle, HAENGT[was], "hwmon0/temp1_input")
    q, gesund = LokaleQuelle(), "hwmon:nvme:Composite@nvme1"
    vorher = q.fuehler()
    assert set(vorher) == {CPU, gesund}
    assert vorher[gesund]["name"] == "nvme · Composite (nvme1)"
    haengt.loesen()
    assert set(q.fuehler()) == {CPU, gesund, "hwmon:nvme:Composite@hwmon0"}
    assert _grade(q, gesund) == {gesund: 41}


def test_alle_fuehler_haengen(rechner, haengt) -> None:
    haengt(LokaleQuelle, "_grad", "_input")
    q = LokaleQuelle()
    assert q.fuehler() == {}
    kann = q.kann()
    assert kann["temperatur"] == set()
    assert "belegt" in kann["ram"]


def test_viele_haengen_zugleich(rechner, haengt, monkeypatch) -> None:
    """Fühler und Laufwerke, etwa am selben Controller: Es bleibt bei einer Frist."""
    for nr in range(2, 8):
        rechner.fuehler(nr, "drivetemp", 31000, label="weg", geraet=f"{nr}:0:0:0")
    haengt(LokaleQuelle, "_grad", "1_input")
    haengt(quelle.Path, "is_dir", "Müllers Platte")
    haengt(quelle.os, "statvfs", "config")
    monkeypatch.setattr(quelle, "FRIST", 0.6)
    dauer = []
    for _ in range(2):
        beginn = time.monotonic()
        kann = LokaleQuelle().kann()
        dauer.append(time.monotonic() - beginn)
        assert kann["temperatur"] == kann["datentraeger"] == set()
        assert "belegt" in kann["ram"]
    # Erst is_dir, dann statvfs. Beim zweiten Mal ist schon bekannt, was hängt
    assert 1.2 <= dauer[0] < 1.8
    assert dauer[1] < 0.6


def test_haengt_es_lange_wird_neu_gefragt(rechner, haengt, uhr, monkeypatch) -> None:
    """Sonst sperrte ein Zugriff, der nie endet, seinen Fühler bis zum Neustart aus."""
    zugriffe, grad = [], LokaleQuelle._grad
    haengt(LokaleQuelle, "_grad", "hwmon0/temp1_input")
    wartet = LokaleQuelle._grad
    monkeypatch.setattr(
        LokaleQuelle, "_grad", lambda q, d: zugriffe.append(d) or wartet(q, d)
    )
    nvme = rechner.wurzel / "sys/class/hwmon/hwmon0/temp1_input"
    for pause, bisher in ((0, 1), (1, 1), (quelle.ERNEUT, 2), (1, 2)):
        uhr[0] += pause
        assert list(LokaleQuelle().fuehler()) == [CPU]
        assert zugriffe.count(nvme) == bisher
    # Der alte hängt noch, aber der Fühler antwortet wieder
    monkeypatch.setattr(LokaleQuelle, "_grad", grad)
    uhr[0] += quelle.ERNEUT
    assert len(LokaleQuelle().fuehler()) == 2


def _grade(q: LokaleQuelle, kennung: str = CPU) -> dict[str, float]:
    return q.lesen({"temperatur"}, {"temperatur": {kennung}})["temperatur"]


def _neue_nummer(rechner, ordner: str) -> None:
    """Der Treiber wurde neu geladen und meldet sich als hwmon9 oder thermal_zone9."""
    alt = rechner.wurzel / "sys/class" / ordner
    alt.rename(alt.with_name(alt.name[:-1] + "9"))


# Kennung, ihr Ordner, und wer danach unter dessen Nummer steckt
NEUER_FUEHLER = {
    "anderer Chip": (
        CPU,
        "hwmon/hwmon1",
        lambda r: r.fuehler(1, "nvme", 81000, label="Composite"),
    ),
    "zweiter Prozessor": (
        CPU,
        "hwmon/hwmon1",
        lambda r: r.fuehler(1, "coretemp", 81000, label="Package id 1"),
    ),
    "gleicher Chip an einem anderen Gerät": (
        "hwmon:k10temp:Tctl@18.3",
        "hwmon/hwmon2",
        lambda r: r.fuehler(2, "k10temp", 81000, label="Tctl", geraet="1a.3"),
    ),
    "andere Thermalzone": (
        "thermal:cpu-thermal",
        "thermal/thermal_zone0",
        lambda r: r.zone(0, "gpu-thermal", 81000),
    ),
}


@pytest.mark.parametrize("lage", NEUER_FUEHLER)
def test_nummer_geht_an_einen_fremden_fuehler(rechner, monkeypatch, lage) -> None:
    """Hier standen die 81 °C einer NVMe als Temperatur der CPU."""
    kennung, ordner, kommt = NEUER_FUEHLER[lage]
    for nr, geraet in ((2, "18.3"), (3, "19.3")):
        rechner.fuehler(nr, "k10temp", 45000, label="Tctl", geraet=geraet)
    rechner.zone(0, "cpu-thermal", 45000)
    q = LokaleQuelle()
    assert _grade(q, kennung) == q.nachmessen({kennung}) == {kennung: 45}

    _neue_nummer(rechner, ordner)
    kommt(rechner)
    gemessen, grad = [], q._grad
    monkeypatch.setattr(q, "_grad", lambda d: gemessen.append(d) or grad(d))
    assert q.nachmessen({kennung}) == {}
    assert gemessen == []  # auch das Ablesen allein hielte eine Festplatte wach
    # Die nächste Abfrage findet ihn wieder, danach geht es wie vorher weiter
    assert _grade(q, kennung) == q.nachmessen({kennung}) == {kennung: 45}


@pytest.mark.parametrize("wie", ["Abfrage", "Nachmessen"])
def test_nummer_wechselt_mitten_in_der_messung(rechner, monkeypatch, wie) -> None:
    """Zwischen Erkennen und Ablesen liegen Mikrosekunden, aber ein Max bleibt 7 Tage."""
    q = LokaleQuelle()
    assert _grade(q) == {CPU: 45}
    grad = q._grad

    def dazwischen(datei):
        monkeypatch.setattr(q, "_grad", grad)
        _neue_nummer(rechner, "hwmon/hwmon1")
        rechner.fuehler(1, "nvme", 81000, label="Composite")
        return grad(datei)

    monkeypatch.setattr(q, "_grad", dazwischen)
    assert (_grade(q) if wie == "Abfrage" else q.nachmessen({CPU})) == {}
    assert _grade(q) == {CPU: 45}


def test_abfrage_ueberholt_das_nachmessen(rechner, monkeypatch) -> None:
    """Beides läuft nebeneinander. Was die Abfrage neu gefunden hat, bleibt gemerkt."""
    q = LokaleQuelle()
    _grade(q)
    _neue_nummer(rechner, "hwmon/hwmon1")
    rechner.fuehler(1, "nvme", 81000, label="Composite")
    ausweis = q._ausweis

    def ueberholt(datei):
        fremd = ausweis(datei)
        monkeypatch.setattr(q, "_ausweis", ausweis)
        assert _grade(q) == {CPU: 45}
        return fremd

    monkeypatch.setattr(q, "_ausweis", ueberholt)
    assert q.nachmessen({CPU}) == {}
    assert q.nachmessen({CPU}) == {CPU: 45}


def test_treiber_neu_geladen(rechner) -> None:
    """Kommt er unter derselben Nummer wieder, geht es ohne neue Suche weiter."""
    q = LokaleQuelle()
    _grade(q)
    shutil.rmtree(rechner.wurzel / "sys/class/hwmon/hwmon1")
    assert q.nachmessen({CPU}) == {}
    rechner.fuehler(1, "coretemp", 52000, label="Package id 0")
    assert q.nachmessen({CPU}) == {CPU: 52}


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


@pytest.mark.parametrize("betroffen", ["beide Zähler", "nur einer"])
def test_zaehlerreset_bei_einer_doppelabfrage(rechner, uhr, betroffen) -> None:
    """Er zählt sofort. Sonst gälte noch einmal die alte Rate und danach fehlte eine."""
    q = LokaleQuelle()
    ziele = {"datentraeger": {"/config"}, "netzwerk": {"end0"}}

    def raten() -> tuple:
        w = q.lesen(set(ziele), ziele)
        netz, platte = w["netzwerk"]["end0"], w["datentraeger"]["/config"]
        return (
            *(netz.get(k) for k in ("empfangen", "senden", "senden_prozent")),
            *(platte.get(k) for k in RATEN),
        )

    def zaehler(byte: int, sektoren: int, ms: int, zweiter: int = 0) -> None:
        """zweiter: Vorsprung für Senden und Schreiben."""
        rechner.netz(empfangen=byte, gesendet=byte + zweiter)
        rechner.platte(gelesen=sektoren, geschrieben=sektoren + zweiter, ms=ms)

    keine, normal = (None,) * 6, (10, 10, 1, 1, 1, 50)
    zaehler(10**9, 10**6, 10**5)
    assert raten() == keine
    uhr[0] += 10
    zaehler(10**9 + 12_500_000, 10**6 + 20480, 10**5 + 5000)
    assert raten() == normal
    uhr[0] += 0.2
    rest = 0 if betroffen == "beide Zähler" else 2 * 10**9
    zaehler(0, 0, 0, zweiter=rest)
    assert raten() == keine
    uhr[0] += 0.2  # noch eine Doppelabfrage: Basis bleibt die Messung nach dem Reset
    assert raten() == keine
    uhr[0] += 9.8
    zaehler(12_500_000, 20480, 5000, zweiter=rest)
    assert raten() == normal


def test_doppelabfrage_verschiebt_die_basis_nicht(rechner, uhr) -> None:
    """Die nächste Rate gilt für die ganze Zeit seit der letzten echten Messung."""
    q, empfangen = LokaleQuelle(), []
    for pause, byte in ((0, 0), (10, 12_500_000), (0.2, 13_500_000), (9.8, 37_500_000)):
        uhr[0] += pause
        rechner.netz(empfangen=byte, gesendet=0)
        w = q.lesen({"netzwerk"}, {"netzwerk": {"end0"}})["netzwerk"]["end0"]
        empfangen.append(w.get("empfangen"))
    assert empfangen == [None, 10, 10, 20]


RATEN = ("lesen", "schreiben", "auslastung")


def _config(q: LokaleQuelle) -> dict:
    """Werte des Laufwerks unter /config; leer, wenn dort gerade keins hängt."""
    ziel = {"datentraeger": {"/config"}}
    return q.lesen({"datentraeger"}, ziel)["datentraeger"].get("/config", {})


@pytest.mark.parametrize("luecke", [True, False])
def test_anderes_laufwerk_am_selben_pfad(rechner, uhr, luecke) -> None:
    """Zwei Backup-Platten im Wechsel: Zwischen ihren Zählern gibt es keine Rate."""
    q = LokaleQuelle()
    _config(q)
    if luecke:  # die Abfrage dazwischen trifft den leeren Pfad
        uhr[0] += 10
        rechner.datei("proc/self/mounts", "overlay / overlay rw 0 0\n")
        assert _config(q) == {}
    uhr[0] += 10
    rechner.datei("proc/self/mounts", "/dev/sdb1 /config ext4 rw 0 0\n")
    zaehler = "8 17 sdb1 1 0 {} 5 1 0 {} 5 0 {} 10\n"
    rechner.datei("proc/diskstats", zaehler.format(204802048, 4096, 2000))
    neu = _config(q)
    assert neu["gelesen_gesamt"] == 100001
    assert not set(RATEN) & set(neu)  # hier standen 5000 MiB/s

    uhr[0] += 10
    rechner.datei("proc/diskstats", zaehler.format(204802048 + 40960, 24576, 7000))
    assert [_config(q)[k] for k in RATEN] == [2, 1, 50]


@pytest.mark.parametrize("grund", ["ausgehängt", "Netzlaufwerk darüber"])
def test_dasselbe_laufwerk_nach_einer_luecke(rechner, uhr, grund) -> None:
    """Danach beginnt die Messung neu, auch wenn der Zähler weiterlief."""
    q, gelesen = LokaleQuelle(), []
    da, weg = "/dev/sda8 /config ext4 rw 0 0\n", "overlay / overlay rw 0 0\n"
    if grund != "ausgehängt":
        weg = f"{da}//nas/x /config cifs rw 0 0\n"
    for nr, mounts in enumerate((da, da, weg, da, da)):
        rechner.datei("proc/self/mounts", mounts)
        rechner.platte(gelesen=2048 + nr * 20480, geschrieben=4096, ms=1000)
        gelesen.append(_config(q).get("lesen"))
        uhr[0] += 10
    assert gelesen == [None, 1, None, None, 1]


def test_anderes_laufwerk_mit_gleichem_namen(rechner, uhr) -> None:
    """Zwei USB-Sticks heißen nacheinander beide sda. Der Kernel nummeriert sie durch."""
    geraet = "sys/devices/usb1/block/sda"
    (rechner.wurzel / geraet / "sda8").mkdir(parents=True)
    (rechner.wurzel / "sys/class/block").mkdir(parents=True)
    (rechner.wurzel / "sys/class/block/sda8").symlink_to(
        rechner.wurzel / geraet / "sda8"
    )
    rechner.datei(f"{geraet}/diskseq", "7\n")
    q, gelesen = LokaleQuelle(), []
    _config(q)
    for nr, sektoren in (("7", 22528), ("8", 9000000), ("8", 9020480)):
        uhr[0] += 10
        rechner.datei(f"{geraet}/diskseq", f"{nr}\n")
        rechner.platte(gelesen=sektoren, geschrieben=4096, ms=1000)
        gelesen.append(_config(q).get("lesen"))
    assert gelesen == [1, None, 1]


def test_haengendes_laufwerk_verfaelscht_keine_rate(rechner, uhr, monkeypatch) -> None:
    """Es liest stetig 1 MiB/s und antwortet dabei einmal zehn Minuten lang nicht."""
    q, statvfs, warten = LokaleQuelle(), quelle.os.statvfs, [0]

    def langsam(ort):
        uhr[0] += warten[0]
        return statvfs(ort)

    monkeypatch.setattr(quelle.os, "statvfs", langsam)
    gelesen = []
    for pause in (0, 0, 600, 0, 0):
        rechner.platte(gelesen=int(uhr[0] * 2048), geschrieben=4096, ms=1000)
        warten[0] = pause
        gelesen.append(_config(q).get("lesen"))
        uhr[0] += 30
    assert gelesen == [None, 1, 1, 1, 1]  # nach der Pause standen hier 21


@pytest.mark.parametrize("luecke", [True, False])
def test_neuer_anschluss_mit_altem_namen(rechner, uhr, luecke) -> None:
    """Ein VPN oder USB-Adapter kommt mit höherem Zähler wieder."""
    q, nummer = LokaleQuelle(), "sys/class/net/end0/ifindex"

    def empfangen():
        w = q.lesen({"netzwerk"}, {"netzwerk": {"end0"}})["netzwerk"]
        return w.get("end0", {}).get("empfangen")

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


# Was nacheinander eingehängt wurde -> was davon zu sehen ist. Ohne Angabe ext4
UEBEREINANDER = {
    "Netzlaufwerk über der Platte": ("sda8 /config, nas /config", {}),
    "Platte über dem Netzlaufwerk": ("nas /config, sda8 /config", {"/config": "sda8"}),
    "Automount": ("systemd-1 /config, sda8 /config", {"/config": "sda8"}),
    "zwei Platten": ("sda8 /config, sdb1 /config", {"/config": "sdb1"}),
    "dieselbe Platte zweimal": ("sda8 /config, sda8 /config", {"/config": "sda8"}),
    "drei Lagen": ("sda8 /config, nas /config, sdb1 /config", {"/config": "sdb1"}),
    "woanders noch zu sehen": (
        "sda8 /config, sda8 /ssl, nas /config",
        {"/ssl": "sda8"},
    ),
    "Netzlaufwerk eine Ebene höher": ("sdb1 /media/usb, nas /media", {}),
    "danach wieder eingehängt": (
        "sdb1 /media/usb, nas /media, sdb1 /media/usb",
        {"/media/usb": "sdb1"},
    ),
    "nur ähnlicher Name": ("sdb1 /media/usb2, nas /media/usb", {"/media/usb2": "sdb1"}),
    "Wurzel steht weiter hinten": (
        "sdb1 /media/usb, overlay /, sda8 /config",
        {"/config": "sda8", "/media/usb": "sdb1"},
    ),
}
KEINE_PLATTE = {"nas": "cifs", "systemd-1": "autofs", "overlay": "overlay"}


@pytest.mark.parametrize("lage", UEBEREINANDER)
def test_ueberlagerter_mount(rechner, monkeypatch, lage) -> None:
    """Es zählt, was obenauf liegt. Was verdeckt ist, wird nicht einmal angefasst.

    Der Zugriff ginge sonst an das Laufwerk darüber und hinge, wenn dessen Server weg ist.
    """
    haengt, sichtbar = UEBEREINANDER[lage]
    punkte = [eintrag.split() for eintrag in haengt.split(", ")]
    zeilen = ""
    for geraet, pfad in punkte:
        (rechner.wurzel / pfad[1:]).mkdir(parents=True, exist_ok=True)
        art = KEINE_PLATTE.get(geraet)
        zeilen += (
            f"{geraet if art else f'/dev/{geraet}'} {pfad} {art or 'ext4'} rw 0 0\n"
        )
    rechner.datei("proc/self/mounts", zeilen)

    angefasst = set()

    def belauschen(echt):
        def merken(ort, *args, **kwargs):
            angefasst.add(f"/{ort.relative_to(rechner.wurzel).as_posix()}")
            return echt(ort, *args, **kwargs)

        return merken

    monkeypatch.setattr(quelle.Path, "is_dir", belauschen(quelle.Path.is_dir))
    monkeypatch.setattr(quelle.os, "statvfs", belauschen(quelle.os.statvfs))
    q = LokaleQuelle()
    namen = {pfad: f"{pfad} ({geraet}, ext4)" for pfad, geraet in sichtbar.items()}
    assert q.ziele("datentraeger") == namen
    ziele = {"datentraeger": {pfad for _, pfad in punkte}}
    assert set(q.lesen({"datentraeger"}, ziele)["datentraeger"]) == set(sichtbar)
    assert angefasst == set(sichtbar)


def test_home_assistant_os(rechner) -> None:
    """So hängt der Supervisor ein NAS und eine USB-Platte ein, gesehen in HA OS 18.4."""
    zeilen = "overlay / overlay rw 0 0\n"
    for geraet, pfad, art in (
        ("/dev/sda8", "/config", "ext4"),
        ("/dev/sda8", "/media", "ext4"),
        ("systemd-1", "/media/nas", "autofs"),
        ("//nas/daten", "/media/nas", "cifs"),
        ("systemd-1", "/media/usb", "autofs"),
        ("/dev/sdc", "/media/usb", "ext4"),
        ("/dev/sda8", "/share", "ext4"),
    ):
        (rechner.wurzel / pfad[1:]).mkdir(parents=True, exist_ok=True)
        zeilen += f"{geraet} {pfad} {art} rw 0 0\n"
    rechner.datei("proc/self/mounts", zeilen)
    assert list(LokaleQuelle().ziele("datentraeger")) == ["/config", "/media/usb"]


# Zeile in /proc/diskstats -> ob sie zum angedockten Laufwerk gehört
KAPUTTE_ZEILE = {
    "8 2": False,
    "": False,
    "8 16 sdb 1 0 x 5 1 0 y 5 0 z 10": False,
    "8 16 sd\udcff 1 0 \udcff 5 1 0 9 5 0 9 10": False,  # kein gültiges UTF-8
    "8 8 sda8": True,
    "8 8 sda8 1 0 2048 5 1 0 4096 5 0": True,
    "8 8 sda8 1 0 viel 5 1 0 4096 5 0 1000 10": True,
    "8 8 sda8 1 0 -5 5 1 0 4096 5 0 1000 10": True,
    "8 8 sda8 1 0 2048 5 1 0 ² 5 0 1000 10": True,
}


@pytest.mark.parametrize("zeile", KAPUTTE_ZEILE)
def test_defekte_diskstats_belegung_bleibt(rechner, uhr, caplog, zeile) -> None:
    """Sie kostet höchstens ihr eigenes Laufwerk den Durchsatz, und nur so lange."""
    eigene, q, gelesen = KAPUTTE_ZEILE[zeile], LokaleQuelle(), []
    for nr in range(5):
        rechner.platte(gelesen=2048 + nr * 20480, geschrieben=4096, ms=1000)
        if nr == 2:
            datei = rechner.wurzel / "proc/diskstats"
            zeilen = [zeile] if eigene else [zeile, datei.read_text(), zeile]
            datei.write_bytes("\n".join(zeilen).encode("utf-8", "surrogateescape"))
        werte = _config(q)
        assert 0 <= werte["belegt_prozent"] <= 100
        gelesen.append(werte.get("lesen"))
        uhr[0] += 10
    assert gelesen == ([None, 1, None, None, 1] if eigene else [None, 1, 1, 1, 1])
    assert not caplog.records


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
    eigene, q, empfangen = DEFEKTER_ANSCHLUSS[zeile], LokaleQuelle(), []
    for nr in range(5):
        rechner.netz(empfangen=nr * 12_500_000, gesendet=0)
        if nr == 2:
            _stoeren(rechner, "proc/net/dev", zeile, statt="end0" if eigene else None)
        werte = q.lesen({"netzwerk"}, {"netzwerk": {"end0"}})["netzwerk"]
        empfangen.append(werte.get("end0", {}).get("empfangen"))
        uhr[0] += 10
    assert empfangen == ([None, 10, None, None, 10] if eigene else [None, *[10] * 4])
    assert not caplog.records


# Tabelle in /proc -> wie viele Zeilen Überschrift sie hat
TABELLEN = {
    "proc/meminfo": 0,
    "proc/stat": 0,
    "proc/diskstats": 0,
    "proc/self/mounts": 0,
    "proc/net/dev": 2,
    "proc/net/route": 1,
}


def _stoeren(rechner, datei: str, zeile: str, statt: str | None = None) -> None:
    """Eine Zeile gegen eine defekte tauschen oder vorn und hinten eine einschieben."""
    pfad = rechner.wurzel / datei
    zeilen = pfad.read_text("utf-8").splitlines()
    if statt:
        zeilen = [zeile if z.startswith(statt) else z for z in zeilen]
    else:
        zeilen.insert(TABELLEN[datei], zeile)
        zeilen.append(zeile)
    pfad.write_bytes("\n".join(zeilen).encode("utf-8", "surrogateescape"))


@pytest.mark.parametrize("zeile", ["Name:", "x \udcff", "", "nas  cifs rw 0 0"])
@pytest.mark.parametrize("datei", TABELLEN)
def test_fremde_defekte_zeile_aendert_nichts(
    rechner, monkeypatch, caplog, datei, zeile
) -> None:
    """Weder an den Werten noch an der Auswahl."""
    voll = SimpleNamespace(f_blocks=100, f_bfree=40, f_bavail=40, f_frsize=4096)
    monkeypatch.setattr(quelle.os, "statvfs", lambda _: voll)

    def alles():
        q = LokaleQuelle()
        auswahl = {modul: q.ziele(modul) for modul in ("datentraeger", "netzwerk")}
        ziele = {modul: set(namen) for modul, namen in auswahl.items()}
        return auswahl, q.lesen({"ram", "cpu", *ziele}, ziele)

    vorher = alles()
    assert all(vorher[0].values())
    assert all(vorher[1].values())
    _stoeren(rechner, datei, zeile)
    assert alles() == vorher
    assert not caplog.records


@pytest.mark.parametrize("name", ["MemTotal", "MemFree", "MemAvailable", "SwapFree"])
def test_ram_luecke_statt_falscher_werte(rechner, name) -> None:
    """Ohne „SwapFree“ stünde dort sonst, der Swap sei voll."""
    rechner.datei(
        "proc/meminfo",
        "MemTotal: 8000 kB\nMemFree: 1000 kB\nMemAvailable: 6000 kB\n"
        "SwapTotal: 4000 kB\nSwapFree: 3000 kB\n",
    )
    assert LokaleQuelle().lesen({"ram"})["ram"]["swap_belegt_prozent"] == 25
    _stoeren(rechner, "proc/meminfo", f"{name}: ? kB", statt=name)
    assert LokaleQuelle().lesen({"ram"})["ram"] == {}


def test_auswahl_trotz_haengendem_laufwerk(rechner, haengt) -> None:
    """Etwa eine Platte in einem Ordner eines Netzlaufwerks, dessen Server weg ist."""
    q = LokaleQuelle()
    haengt(quelle.Path, "is_dir", "Müllers Platte")
    assert list(q.ziele("datentraeger")) == ["/config"]
    haengt(quelle.os, "statvfs", "config")
    assert q.kann_ziel("datentraeger", "/config") == set()
    kann = q.kann()
    assert kann["datentraeger"] == set()
    assert "belegt" in kann["ram"]


@pytest.fixture
def viele_platten(rechner) -> list[str]:
    """/config und fünf Platten in Ordnern eines Netzlaufwerks."""
    pfade = [f"/media/nas/{x}-weg" for x in "abcde"]
    zeilen = "/dev/sda8 /config ext4 rw 0 0\n"
    for pfad in pfade:
        (rechner.wurzel / pfad[1:]).mkdir(parents=True)
        zeilen += f"/dev/sd{pfad[-5]}1 {pfad} ext4 rw 0 0\n"
    rechner.datei("proc/self/mounts", zeilen)
    return pfade


@pytest.mark.parametrize("zugriff", ["is_dir", "statvfs"])
def test_mehrere_haengende_laufwerke(
    viele_platten, haengt, monkeypatch, zugriff
) -> None:
    """Sie warteten nacheinander: bei zweien 20 s, bei fünfen 50 s. Jetzt zählt eine Frist."""
    haengt(quelle.Path if zugriff == "is_dir" else quelle.os, zugriff, "-weg")
    monkeypatch.setattr(quelle, "FRIST", 0.4)
    q, beginn = LokaleQuelle(), time.monotonic()
    assert "belegt" in q.kann(["datentraeger"])["datentraeger"]
    assert time.monotonic() - beginn < 1.2
    ziele = q.kann_ziele("datentraeger")
    assert "belegt" in ziele.pop("/config")  # das gesunde bleibt wählbar
    assert ziele == ({} if zugriff == "is_dir" else {p: set() for p in viele_platten})


def test_eine_platte_an_zwei_orten(rechner, monkeypatch, haengt) -> None:
    """Es zählt der erste, der antwortet. Steht er fest, wird der andere nicht gefragt."""
    haengt(quelle.Path, "is_dir", "config")
    gefragt, is_dir = [], quelle.Path.is_dir
    monkeypatch.setattr(
        quelle.Path, "is_dir", lambda p: gefragt.append(p.name) or is_dir(p)
    )
    for orte, erwartet in (
        (("config", "ssl"), ["config", "ssl"]),
        (("ssl", "media/config"), ["ssl"]),
    ):
        zeilen = [f"/dev/sda8 /{ort} ext4 rw 0 0\n" for ort in orte]
        rechner.datei("proc/self/mounts", "".join(zeilen))
        gefragt.clear()
        assert list(LokaleQuelle().ziele("datentraeger")) == ["/ssl"]
        assert gefragt == erwartet


def test_anschluesse(rechner) -> None:
    """Der Weg ins Internet zuerst; lo und veth fehlen."""
    q = LokaleQuelle()
    assert list(q.ziele("netzwerk")) == ["end0", "wlan0"]
    assert {"link", "senden_prozent"} <= q.kann_ziel("netzwerk", "end0")
    # WLAN und virtuelle Karten nennen keine Geschwindigkeit
    assert not {"link", "senden_prozent"} & q.kann_ziel("netzwerk", "wlan0")
    rechner.datei("proc/net/route", "Iface Destination\nwlan0 00000000 0101A8C0\n")
    assert q.ziele("netzwerk") == {"wlan0": "wlan0 (Internet)", "end0": "end0"}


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
    ziele = LokaleQuelle().ziele("netzwerk")
    alle = ["end0", "tun0", "wlan0"]
    assert list(ziele) == vorn + [n for n in alle if n not in vorn]
    # Bei zweien, die gleich gut sind, wäre die Angabe geraten
    internet = vorn if len(vorn) == 1 else []
    assert [n for n, name in ziele.items() if name != n] == internet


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
    # Knapp davor: 83 von 100 GiB belegt, aber nur noch 12 zu haben
    platte.f_bfree, platte.f_bavail = 17 * gib, 12 * gib
    assert _config(LokaleQuelle())["belegt_prozent"] == 87.4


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


@pytest.mark.parametrize(
    ("labels", "bester"),
    [
        (("Tctl", "Tccd1", "Tccd2"), "Tctl"),
        (("Tctl", "Tdie", "Tccd1"), "Tdie"),
        ((None,), "temp1"),  # vor Zen gab es noch keine Namen
    ],
)
def test_amd(rechner, labels, bester) -> None:
    """Ältere Ryzen zeigen unter Tctl absichtlich 10 bis 27 °C zu viel, Tdie stimmt."""
    shutil.rmtree(rechner.wurzel / "sys/class/hwmon")
    rechner.fuehler(0, "nvme", 38850, label="Composite")
    rechner.fuehler(1, "amdgpu", 47000, label="edge")
    for nr, label in enumerate(labels, 1):
        rechner.fuehler(2, "k10temp", 50000 + nr * 1000, label=label, temp=nr)
    assert _bester_fuehler(LokaleQuelle().fuehler()) == f"hwmon:k10temp:{bester}"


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


def test_uhr_ging_tagelang_vor() -> None:
    """Danach verdrängten die Stunden aus der Zukunft jede neue, Max und Min blieben leer."""
    v = Verlauf()
    for stunde in range(5000, 5200):  # gut 8 Tage mit falscher Uhrzeit
        v.neu("a", 90, stunde * 3600.0)
    for stunde in range(300):
        v.neu("a", 40, stunde * 3600.0)
        werte = v.auswerten("a", stunde * 3600)
        assert (werte["max"], werte["stunden"]) == (40, min(stunde + 1, 168))
    assert len(v.daten["a"]) == 2 * 168


def test_uhr_geht_nach_dem_start_nach() -> None:
    """Ohne Uhrenbatterie stimmt sie erst nach dem Abgleich übers Netz."""
    v = Verlauf()
    for stunde in range(1000, 1168):
        v.neu("a", 40, stunde * 3600.0)
    v.neu("a", 70, 1167 * 3600.0 + 60)
    v.neu("a", 50, 10 * 3600.0)
    assert v.auswerten("a", 10 * 3600)["max"] == 50
    v.neu("a", 41, 1168 * 3600.0)
    werte = v.auswerten("a", 1168 * 3600)
    assert (werte["max"], werte["stunden"]) == (70, 168)  # nichts verloren


def test_zurueckgestellte_uhr_in_derselben_stunde() -> None:
    """Kein Höchst- oder Tiefstwert mit einem Zeitpunkt, der noch kommt."""
    v = Verlauf()

    def werte(zeit):
        e = v.auswerten("a", zeit)
        return e and (e["min"], e["min_zeit"], e["max"], e["max_zeit"])

    v.neu("a", 30, 100)
    v.neu("a", 95, 1000)
    v.neu("a", 10, 1100)
    assert werte(1100) == (10, 1100, 95, 1000)
    # Uhr um 950 Sekunden zurück: Es gilt, was bis dahin gemessen war
    assert werte(150) == (30, 100, 30, 100)
    v.neu("a", 40, 160)
    v.neu("a", 20, 170)
    assert werte(170) == (20, 170, 40, 160)
    assert werte(50) is None  # davor war noch nichts
    # Ging nur gerade die Uhr nach, ist nichts verloren
    assert werte(1200) == (10, 1100, 95, 1000)


def test_uhr_springt_in_die_vorige_stunde() -> None:
    """Auch von ihr sind die Zwischenstände noch da. Hier stand als Min die 42."""
    v = Verlauf()
    for grad, zeit in ((40, 100), (95, 900), (20, 1200), (50, 3700), (55, 3800)):
        v.neu("a", grad, zeit)
    v.neu("a", 42, 200)
    werte = v.auswerten("a", 200)
    assert (werte["min"], werte["min_zeit"]) == (40, 100)
    assert (werte["max"], werte["max_zeit"]) == (42, 200)
    werte = v.auswerten("a", 3900)  # und wieder zurück: nichts verloren
    assert (werte["min"], werte["max"], werte["stunden"]) == (20, 95, 2)


@pytest.mark.parametrize("samen", range(3))
def test_uhrsprung_bis_zu_einer_stunde_ist_genau(samen) -> None:
    """Verglichen mit allen einzelnen Messungen, die nach der neuen Uhrzeit schon da waren."""
    zufall, v, zeit, vorn = random.Random(samen), Verlauf(), 1e6, 1e6
    messungen: list[tuple[float, float]] = []
    for nr in range(3000):
        if zeit >= vorn and zufall.random() < 0.05:
            zeit -= zufall.uniform(0, 3600)
        else:
            zeit += zufall.uniform(0, 900)
        vorn = max(vorn, zeit)
        messungen.append((zeit, round(zufall.uniform(-20, 110), 1)))
        v.neu("a", messungen[-1][1], zeit)
        if nr % 5 and zeit == vorn:
            continue
        grade = [  # die 168 Stunden vor der spätesten Messung, mehr ist nicht gespeichert
            grad
            for t, grad in messungen[-2000:]
            if t <= zeit and t // 3600 > vorn // 3600 - 168
        ]
        werte = v.auswerten("a", zeit)
        assert (werte["min"], werte["max"]) == (min(grade), max(grade))
    assert len(v._genau["a"]) == 2  # mehr als die beiden letzten merkt es sich nicht


def test_geloeschte_stunde_bleibt_geloescht() -> None:
    """Springt die Uhr hin und her, kommen ihre Zwischenstände nicht zurück."""
    v = Verlauf()
    for grad, zeit in ((90, 100), (91, 200)):
        v.neu("a", grad, zeit)
    for stunde in range(1, 169):  # die letzte verdrängt die erste
        v.daten["a"][str(stunde)] = [40, stunde * 3600, 40, stunde * 3600]
    v.neu("a", 40, 169 * 3600)
    assert "0" not in v.daten["a"]
    for zeit in (300, 400):
        v.neu("a", 50, zeit)
    assert v.auswerten("a", 400)["max"] == 50


def test_zurueckgestellte_uhr_nach_einem_neustart() -> None:
    """Ohne die Zwischenstände von vorher zählen die Werte, deren Zeit schon vorbei ist."""
    gespeichert = {"a": {"0": [30, 100, 95, 1000]}}
    v = Verlauf(gespeichert)
    werte = v.auswerten("a", 150)
    assert (werte["max"], werte["max_zeit"], werte["stunden"]) == (30, 100, 1)
    assert v.auswerten("a", 50) is None
    v.neu("a", 40, 160)
    assert v.auswerten("a", 160)["max"] == 40
    assert gespeichert == {"a": {"0": [30, 100, 95, 1000]}}  # Format wie in 0.3.1
