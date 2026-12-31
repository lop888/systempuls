"""Fühler finden, auswählen und ablesen, ohne Home Assistant."""

from __future__ import annotations

import errno
import shutil
import threading
import time
from pathlib import Path

import pytest

from custom_components.systempuls.gemeinsam import Probe, frist
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.temperatur import chips
from custom_components.systempuls.module.temperatur.modul import WERTE, Temperatur

CPU = "hwmon:coretemp:Package id 0"
CPU_NAME = "Fühler coretemp · Package id 0"  # so steht er im Log


@pytest.fixture
def uhr(monkeypatch) -> list[float]:
    """Steht still, bis der Test sie weiterstellt."""
    stand = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: stand[0])
    return stand


def _modul(kennung: str = CPU) -> Temperatur:
    return Temperatur(Probe(), kennung)


def _grade(m: Temperatur) -> dict[str, float]:
    """Eine Abfrage: Kennung -> Grad, leer ohne Messwert."""
    gemessen = m.lesen()
    return {m.ziel: gemessen["aktuell"]} if gemessen else {}


def _nachgemessen(m: Temperatur) -> dict[str, float]:
    grad = m.nachmessen()
    return {} if grad is None else {m.ziel: grad}


def _angedockt(kennungen) -> dict[str, float]:
    """Je Kennung ein eigenes Modul, alle einmal abgefragt."""
    ergebnis = {}
    for kennung in kennungen:
        ergebnis |= _grade(_modul(kennung))
    return ergebnis


def _vorgabe() -> str | None:
    """Was der Main vorschlägt: kleinster Rang, bei gleichem der erste."""
    offen = {k: z for k, z in Temperatur.ziele().items() if not z.versteckt}
    return min(offen, key=lambda k: offen[k].rang, default=None)


# --- Auswahl


def test_nicht_angeschlossener_fuehler_fehlt(rechner) -> None:
    assert set(Temperatur.ziele()) == {
        "hwmon:nvme:Composite",
        "hwmon:coretemp:Package id 0",
    }


def test_zwei_gleiche_fuehler(rechner) -> None:
    """Fällt einer von zweien aus, bleibt der andere unter seiner Kennung lesbar."""
    rechner.fuehler(2, "drivetemp", 31000, geraet="0:0:0:0")
    zweiter = rechner.fuehler(3, "drivetemp", 35000, geraet="1:0:0:0")
    a, b = "hwmon:drivetemp:temp1@0:0:0:0", "hwmon:drivetemp:temp1@1:0:0:0"
    assert {a, b} <= set(Temperatur.ziele())
    zweiter.unlink()
    assert _angedockt({a, b}) == {a: 31.0}
    # Die kurze Kennung zählt nur, solange sie eindeutig ist
    kurz = _modul("hwmon:drivetemp:temp1")
    assert _grade(kurz) == {kurz.ziel: 31.0}
    rechner.datei("sys/class/hwmon/hwmon3/temp1_input", "35000\n")
    assert _grade(kurz) == {}


def test_gleichnamige_fuehler_bleiben_unterscheidbar(rechner) -> None:
    """Zwei Chips ohne Gerät dahinter und ein Chip mit zweimal "Other"."""
    rechner.fuehler(2, "acpitz", 41000)
    rechner.fuehler(3, "acpitz", 52000)
    rechner.fuehler(4, "dell_smm", 43000, label="Other", temp=2)
    rechner.fuehler(4, "dell_smm", 44000, label="Other", temp=3)
    alle = Temperatur.ziele().items()
    neu = {k: z.messwert for k, z in alle if "acpi" in k or "dell" in k}
    assert neu == {
        "hwmon:acpitz:temp1@hwmon2": 41.0,
        "hwmon:acpitz:temp1@hwmon3": 52.0,
        "hwmon:dell_smm:Other temp2": 43.0,
        "hwmon:dell_smm:Other temp3": 44.0,
    }
    assert _angedockt(neu) == neu


PLATTEN = {
    "hwmon:nvme:Composite@0000:03:00.0": 33,
    "hwmon:nvme:Composite@0000:04:00.0": 44,
    "hwmon:drivetemp:temp1@0000:00:17.0-ata-1": 21,
    "hwmon:drivetemp:temp1@0000:00:17.0-ata-2": 22,
}


def test_gleiche_platten_nach_einem_neustart(rechner) -> None:
    """Linux nummeriert sie dann neu, und ein Modul zeigte die andere Platte."""
    rechner.platten()
    angedockt = {k: z.messwert for k, z in Temperatur.ziele().items()}
    for nvme, vorher in (("43", 0), ("34", 1), ("43", 2)):
        rechner.platten(nvme, vorher)
        assert _angedockt(angedockt) == angedockt
    assert angedockt == PLATTEN


def test_gleiche_platten_sind_erkennbar(rechner) -> None:
    rechner.platten()
    alle = Temperatur.ziele().values()
    assert [
        (z.name, z.anzeige and z.anzeige.removeprefix(f"{z.name} · ")) for z in alle
    ] == [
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
    assert Temperatur.ziele_umziehen(unveraendert | set(umzug)) == umzug


def test_ohne_geraet_in_der_kennung_zieht_nichts_um(rechner, monkeypatch) -> None:
    """Dann wird nicht einmal nachgesehen, welche Fühler es gibt."""
    monkeypatch.setattr(chips, "alle_chips", lambda: pytest.fail("nachgesehen"))
    assert Temperatur.ziele_umziehen({CPU, "hwmon:nvme:Composite", ""}) == {}
    assert Temperatur.ziele_umziehen(set()) == {}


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
    gleiche = [k for k in Temperatur.ziele() if "chip" in k]
    assert gleiche == [f"hwmon:chip:temp1@{geraet}", "hwmon:chip:temp1@anderswo"]


def test_doppelte_fuehler(rechner) -> None:
    """Ein Intel-Rechner zeigt Mainboard und CPU je zweimal."""
    rechner.zone(0, "acpitz", 27800, hwmon=2)
    rechner.zone(1, "x86_pkg_temp", 45000)
    einzeln = [z.name for z in Temperatur.ziele().values() if not z.versteckt]
    assert einzeln == ["nvme · Composite", "coretemp · Package id 0", "acpitz"]
    # Wer einen davon schon angedockt hat, behält ihn
    alt = {"thermal:x86_pkg_temp": 45.0, "hwmon:acpitz:temp1": 27.8}
    assert _angedockt(alt) == alt
    # Ohne coretemp ist x86_pkg_temp der einzige CPU-Fühler
    shutil.rmtree(rechner.wurzel / "sys/class/hwmon/hwmon1")
    assert _vorgabe() == "thermal:x86_pkg_temp"
    for weg in ("hwmon/hwmon0", "thermal/thermal_zone1"):
        shutil.rmtree(rechner.wurzel / "sys/class" / weg)
    assert _vorgabe() == "thermal:acpitz"


def test_raspberry_pi(rechner) -> None:
    """Ein Fühler unter zwei Namen."""
    shutil.rmtree(rechner.wurzel / "sys/class/hwmon")
    rechner.zone(0, "cpu-thermal", 48312, hwmon=0)
    assert _vorgabe() == "thermal:cpu-thermal"
    assert [k for k, z in Temperatur.ziele().items() if not z.versteckt] == [
        "thermal:cpu-thermal"
    ]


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
    assert _vorgabe() == f"hwmon:k10temp:{bester}"


def test_rk3588(rechner) -> None:
    """Dort heißt der Fühler für die ganze CPU „package-thermal“."""
    shutil.rmtree(rechner.wurzel / "sys/class/hwmon")
    for nr, art in enumerate(("gpu-thermal", "package-thermal", "center-thermal")):
        rechner.zone(nr, art, 42000)
    assert _vorgabe() == "thermal:package-thermal"


def test_echter_rechner() -> None:
    """Auf dem Rechner, auf dem die Tests laufen, kommen sinnvolle Werte heraus."""
    ziele = Temperatur.ziele()
    assert isinstance(ziele, dict)
    assert Temperatur.kann() == (WERTE if ziele else set())
    for kennung, grad in _angedockt(ziele).items():
        assert abs(grad - ziele[kennung].messwert) < 40


# --- Fühler ohne Messwert


def _lesefehler(rechner, monkeypatch) -> None:
    lesen = Path.read_text

    def read_text(datei, *args, **kwargs):
        if str(datei).endswith("hwmon1/temp1_input"):
            raise OSError(errno.EIO, "Input/output error")
        return lesen(datei, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)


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
def test_fuehler_ohne_messwert_steht_im_log(rechner, monkeypatch, wie) -> None:
    """Einmal je Ausfall und mit der Ursache. Bisher fehlte dazu jedes Wort."""
    stand, (ausfall, grund) = Pruefstand(Temperatur, CPU), STUMM[wie]
    for _ in range(2):
        assert _grade(stand.block) == {CPU: 45}
        with monkeypatch.context() as m:
            ausfall(rechner, m)
            for _ in range(3):
                assert _grade(stand.block) == {}
        shutil.rmtree(rechner.wurzel / "sys/class/hwmon/hwmon2", ignore_errors=True)
        rechner.fuehler(1, "coretemp", 45000, label="Package id 0")
        for _ in range(3):
            assert _grade(stand.block) == {CPU: 45}
        ausgefallen, wieder_da = stand.stoerungen
        assert ausgefallen[0] == CPU_NAME
        assert grund in ausgefallen[1]
        assert wieder_da == (CPU_NAME, None)
        stand.stoerungen.clear()


def test_zwei_gleiche_ohne_messwert(rechner) -> None:
    """Im Log steht dann, was beim ersten los ist."""
    rechner.fuehler(1, "coretemp", "n/a")
    rechner.fuehler(2, "coretemp", -273000, label="Package id 0")
    stand = Pruefstand(Temperatur, CPU)
    assert _grade(stand.block) == {}
    grund = "kein brauchbarer Messwert, dort steht 'n/a'"
    assert stand.stoerungen == [(CPU_NAME, grund)]


@pytest.mark.parametrize(
    ("milligrad", "grad"),
    [(-60000, None), (-59999, -60), (199999, 200), (200000, None)],
)
def test_genau_an_der_grenze(rechner, milligrad, grad) -> None:
    """Abgeklemmte Fühler melden gern glatte Werte weit außerhalb."""
    rechner.fuehler(1, "coretemp", milligrad)
    assert _modul().lesen().get("aktuell") == grad


# --- Zwischen zwei Abfragen


def test_nachmessen(rechner) -> None:
    """Liest nur, was vorher gefunden wurde, und nichts, was weg ist."""
    m = _modul()
    assert _nachgemessen(m) == {}
    m.lesen()
    datei = rechner.fuehler(1, "coretemp", 61000)
    assert _nachgemessen(m) == {CPU: 61.0}
    datei.unlink()
    assert _nachgemessen(m) == {}


def test_nachmessen_haengt_nur_beim_haengenden(rechner, haengt, monkeypatch) -> None:
    """Zwei Prozessoren: Antwortet der eine nicht, wird der andere trotzdem gemessen."""
    zweite = "hwmon:coretemp:Package id 1"
    rechner.fuehler(2, "coretemp", 52000, label="Package id 1")
    module, gemessen = [_modul(CPU), _modul(zweite)], threading.Event()
    assert [_grade(m) for m in module] == [{CPU: 45}, {zweite: 52}]
    haengt(chips, "grad", "hwmon1/temp1_input")
    grad, ergebnis = chips.grad, {}

    def merken(datei):
        if datei.parent.name == "hwmon2":
            gemessen.set()
        return grad(datei)

    monkeypatch.setattr(chips, "grad", merken)
    for m in module:
        threading.Thread(
            target=lambda m=m: ergebnis.update(_nachgemessen(m)), daemon=True
        ).start()
    assert gemessen.wait(2)
    assert CPU not in ergebnis
    haengt.loesen()
    assert ergebnis == {CPU: 45, zweite: 52}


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
    m = _modul(kennung)
    assert _grade(m) == _nachgemessen(m) == {kennung: 45}

    _neue_nummer(rechner, ordner)
    kommt(rechner)
    gemessen, grad = [], chips.grad
    monkeypatch.setattr(chips, "grad", lambda d: gemessen.append(d) or grad(d))
    assert _nachgemessen(m) == {}
    assert gemessen == []  # auch das Ablesen allein hielte eine Festplatte wach
    # Die nächste Abfrage findet ihn wieder, danach geht es wie vorher weiter
    assert _grade(m) == _nachgemessen(m) == {kennung: 45}


@pytest.mark.parametrize("wie", ["Abfrage", "Nachmessen"])
def test_nummer_wechselt_mitten_in_der_messung(rechner, monkeypatch, wie) -> None:
    """Dazwischen liegen nur Mikrosekunden, aber ein Max bleibt 7 Tage."""
    stand = Pruefstand(Temperatur, CPU)
    m, grad = stand.block, chips.grad
    assert _grade(m) == {CPU: 45}

    def dazwischen(datei):
        monkeypatch.setattr(chips, "grad", grad)
        _neue_nummer(rechner, "hwmon/hwmon1")
        rechner.fuehler(1, "nvme", 81000, label="Composite")
        return grad(datei)

    monkeypatch.setattr(chips, "grad", dazwischen)
    assert (_grade(m) if wie == "Abfrage" else _nachgemessen(m)) == {}
    # Gemessen wurde ja etwas, nur nicht dieser Fühler
    gemeldet = [(CPU_NAME, "kein Messwert")] if wie == "Abfrage" else []
    assert stand.stoerungen == gemeldet
    assert _grade(m) == {CPU: 45}


def test_abfrage_ueberholt_das_nachmessen(rechner, monkeypatch) -> None:
    """Beides läuft nebeneinander. Was die Abfrage neu gefunden hat, bleibt gemerkt."""
    m = _modul()
    _grade(m)
    _neue_nummer(rechner, "hwmon/hwmon1")
    rechner.fuehler(1, "nvme", 81000, label="Composite")
    ausweis = chips.ausweis

    def ueberholt(datei):
        fremd = ausweis(datei)
        monkeypatch.setattr(chips, "ausweis", ausweis)
        assert _grade(m) == {CPU: 45}
        return fremd

    monkeypatch.setattr(chips, "ausweis", ueberholt)
    assert _nachgemessen(m) == {}
    assert _nachgemessen(m) == {CPU: 45}


def test_treiber_neu_geladen(rechner) -> None:
    """Kommt er unter derselben Nummer wieder, geht es ohne neue Suche weiter."""
    m = _modul()
    _grade(m)
    shutil.rmtree(rechner.wurzel / "sys/class/hwmon/hwmon1")
    assert _nachgemessen(m) == {}
    rechner.fuehler(1, "coretemp", 52000, label="Package id 0")
    assert _nachgemessen(m) == {CPU: 52}


def test_nur_angedockte_fuehler_werden_gemessen(rechner, monkeypatch) -> None:
    """Sonst hält die Abfrage Festplatten wach, die niemand beobachten will."""
    rechner.fuehler(2, "drivetemp", 31000)
    gemessen, grad = [], chips.grad
    monkeypatch.setattr(
        chips, "grad", lambda d: gemessen.append(d.parent.name) or grad(d)
    )
    assert _grade(_modul()) == {CPU: 45.0}
    assert gemessen == ["hwmon1"]


# --- Ein Fühler antwortet nicht

# Was vom Chip der NVMe hängt. Ab Linux 6.18 sind auch die Namen gesperrt, solange dort
# eine Messung läuft
HAENGT = {"Messwert": "grad", "Name": "kanal"}


@pytest.mark.parametrize("kennung", [CPU, "hwmon:nvme:Composite@nvme1"])
@pytest.mark.parametrize("was", HAENGT)
def test_abfrage_ruehrt_fremde_chips_nicht_an(rechner, haengt, was, kennung) -> None:
    """Sonst fehlt mit einer sterbenden NVMe auch die Temperatur der CPU."""
    rechner.fuehler(2, "nvme", 41000, label="Composite", geraet="nvme1")
    haengt(chips, HAENGT[was], "hwmon0/temp1_input")
    m, beginn = _modul(kennung), time.monotonic()
    grad = 45 if kennung == CPU else 41
    assert _grade(m) == _nachgemessen(m) == {kennung: grad}
    assert time.monotonic() - beginn < 2


@pytest.mark.parametrize("was", HAENGT)
def test_auswahl_trotz_haengendem_fuehler(rechner, haengt, monkeypatch, was) -> None:
    """Die Auswahl zeigt, wer antwortet. Je Fühler bleibt höchstens ein Zugriff."""
    zugriffe, echt = [], getattr(chips, HAENGT[was])
    monkeypatch.setattr(
        chips, HAENGT[was], lambda d: zugriffe.append(d.parent.name) or echt(d)
    )
    haengt(chips, HAENGT[was], "hwmon0/temp1_input")
    for _ in range(5):  # so oft geht der Dialog auf
        assert list(Temperatur.ziele()) == [CPU]
    assert "aktuell" in Temperatur.kann()
    assert "hwmon0" not in zugriffe  # er wartet noch davor

    haengt.loesen()
    assert zugriffe.count("hwmon0") == 1
    assert set(Temperatur.ziele()) == {CPU, "hwmon:nvme:Composite"}


def test_anderer_kanal_am_selben_chip(rechner, haengt) -> None:
    rechner.fuehler(2, "dell_smm", 43000, label="CPU")
    rechner.fuehler(2, "dell_smm", 44000, label="GPU", temp=2)
    haengt(chips, "grad", "hwmon2/temp1_input")
    namen = [z.name for z in Temperatur.ziele().values()]
    assert "dell_smm · GPU" in namen
    assert "dell_smm · CPU" not in namen


@pytest.mark.parametrize("was", HAENGT)
def test_gleicher_fuehler_haengt(rechner, haengt, was) -> None:
    """Der andere bekommt gleich die lange Kennung.

    Die kurze gälte nur, bis er antwortet.
    """
    rechner.fuehler(2, "nvme", 41000, label="Composite", geraet="nvme1")
    haengt(chips, HAENGT[was], "hwmon0/temp1_input")
    gesund = "hwmon:nvme:Composite@nvme1"
    vorher = Temperatur.ziele()
    assert set(vorher) == {CPU, gesund}
    assert vorher[gesund].name == "nvme · Composite (nvme1)"
    haengt.loesen()
    assert set(Temperatur.ziele()) == {CPU, gesund, "hwmon:nvme:Composite@hwmon0"}
    assert _grade(_modul(gesund)) == {gesund: 41}


def test_alle_fuehler_haengen(rechner, haengt) -> None:
    haengt(chips, "grad", "_input")
    assert Temperatur.ziele() == {}
    assert Temperatur.kann() == set()


def test_viele_haengen_zugleich(rechner, haengt, monkeypatch) -> None:
    """Etwa am selben Controller: Es bleibt bei einer Frist."""
    for nr in range(2, 8):
        rechner.fuehler(nr, "drivetemp", 31000, label="weg", geraet=f"{nr}:0:0:0")
    haengt(chips, "grad", "1_input")
    monkeypatch.setattr(frist, "FRIST", 0.6)
    dauer = []
    for _ in range(2):
        beginn = time.monotonic()
        assert Temperatur.kann() == set()
        dauer.append(time.monotonic() - beginn)
    # Beim zweiten Mal ist schon bekannt, was hängt
    assert 0.6 <= dauer[0] < 1.2
    assert dauer[1] < 0.6


def test_haengt_es_lange_wird_neu_gefragt(rechner, haengt, uhr, monkeypatch) -> None:
    """Sonst sperrte ein Zugriff, der nie endet, seinen Fühler bis zum Neustart aus."""
    zugriffe, grad = [], chips.grad
    haengt(chips, "grad", "hwmon0/temp1_input")
    wartet = chips.grad
    monkeypatch.setattr(chips, "grad", lambda d: zugriffe.append(d) or wartet(d))
    nvme = rechner.wurzel / "sys/class/hwmon/hwmon0/temp1_input"
    for pause, bisher in ((0, 1), (1, 1), (frist.ERNEUT, 2), (1, 2)):
        uhr[0] += pause
        assert list(Temperatur.ziele()) == [CPU]
        assert zugriffe.count(nvme) == bisher
    # Der alte hängt noch, aber der Fühler antwortet wieder
    monkeypatch.setattr(chips, "grad", grad)
    uhr[0] += frist.ERNEUT
    assert len(Temperatur.ziele()) == 2


# --- Was der Main sonst noch fragt


def test_ziele_sagen_alles_fuer_den_dialog(rechner) -> None:
    """Zwei gleiche NVMe, eine CPU und ein doppelter Fühler."""
    rechner.platten()
    rechner.zone(0, "acpitz", 27800, hwmon=8)
    rechner.fuehler(9, "coretemp", 45250, label="Package id 0", geraet="coretemp.0")
    ziele = Temperatur.ziele()
    nvme = ziele["hwmon:nvme:Composite@0000:03:00.0"]
    assert (nvme.name, nvme.anzeige) == (
        "nvme · Composite (03:00.0)",
        "nvme · Composite (03:00.0) · Modell 3",
    )
    assert nvme.auch == {"hwmon:nvme:Composite@0000:03:00.0"}
    cpu = ziele[CPU]
    assert (cpu.name, cpu.anzeige) == ("coretemp · Package id 0", None)
    assert (cpu.messwert, cpu.einheit) == (45.2, "°C")
    assert cpu.auch == {f"{CPU}@coretemp.0"}  # auch so kann er angedockt sein
    assert cpu.werte == {"aktuell", "max_7_tage", "min_7_tage"}
    assert [z.name for z in ziele.values() if z.versteckt] == ["acpitz · temp1"]
    # Die Reihenfolge der Chips, nicht die Wichtigkeit. Die steht im Rang
    assert [k.split(":")[1] for k in ziele] == [
        *("nvme", "nvme", "drivetemp", "drivetemp"),
        *("acpitz", "coretemp", "acpitz"),
    ]
    assert _vorgabe() == CPU


def test_name_ohne_messwert(rechner) -> None:
    """So heißt der angedockte Fühler in der Auswahl, auch wenn er gerade fehlt."""
    assert not Temperatur.kann("hwmon:nvme:Composite@0000:03:00.0")
    for kennung, name in {
        CPU: "coretemp · Package id 0",
        "hwmon:nvme:Composite@0000:03:00.0": "nvme · Composite (03:00.0)",
        "hwmon:nvme:Composite@nvme0": "nvme · Composite (nvme0)",
        "hwmon:acpitz:temp1@hwmon2": "acpitz · temp1 (hwmon2)",
        "thermal:cpu-thermal": "cpu-thermal",
        "thermal:acpitz@thermal_zone1": "acpitz (thermal_zone1)",
    }.items():
        assert Temperatur.zielname(kennung) == name


def test_kann(rechner, haengt) -> None:
    """Ohne Ziel zählt, ob es überhaupt einen Fühler gibt, sonst nur dieser eine."""
    alles = {"aktuell", "max_7_tage", "min_7_tage"}
    nvme = "hwmon:nvme:Composite"
    assert Temperatur.kann() == Temperatur.kann(CPU) == Temperatur.kann(nvme) == alles
    assert Temperatur.kann("hwmon:coretemp:temp2") == set()  # nicht angeschlossen
    haengt(chips, "grad", "hwmon0/temp1_input")
    assert Temperatur.kann(nvme) == set()
    assert Temperatur.kann() == Temperatur.kann(CPU) == alles
    haengt.loesen()
    assert Temperatur.kann(nvme) == alles
    shutil.rmtree(rechner.wurzel / "sys/class/hwmon")
    assert Temperatur.kann() == Temperatur.kann(CPU) == set()
