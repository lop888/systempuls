"""Modul Datenträger allein, ohne Main und ohne Home Assistant."""

from __future__ import annotations

import errno
import json
import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from custom_components.systempuls.gemeinsam import Probe, Pruefpunkt, Ziel, frist
from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls.module.datentraeger import modul
from custom_components.systempuls.module.datentraeger.modul import Datentraeger

PLATTE = "/media/Müllers Platte"  # in /proc/diskstats steht sie nicht
RATEN = ("lesen", "schreiben", "auslastung")
MANIFEST = json.loads(Path(modul.__file__).with_name("modul.json").read_text("utf-8"))


@pytest.fixture
def uhr(monkeypatch) -> list[float]:
    """Steht still, bis der Test sie weiterstellt."""
    stand = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: stand[0])
    return stand


def _lesefehler(_ort):
    raise OSError(errno.EIO, "Input/output error")


def _config() -> Datentraeger:
    """Das Laufwerk unter /config, noch nie abgefragt."""
    return Datentraeger(Probe(), "/config")


def _raten(q: Datentraeger) -> tuple:
    werte = q.lesen()
    return tuple(werte.get(k) for k in RATEN)


def _kann_ziele() -> dict[str, set[str]]:
    """So fragt der Main für die Auswahl nach: alle zugleich."""
    return frist.zugleich(Datentraeger.kann, Datentraeger.ziele())


def _anzeigen() -> dict[str, str]:
    return {pfad: ziel.anzeige for pfad, ziel in Datentraeger.ziele().items()}


# --- Raten


def test_schnelle_doppelabfrage(rechner, uhr) -> None:
    """Kurz nacheinander gemessen gilt die letzte Rate weiter, statt zu fehlen."""
    q = _config()
    assert q.lesen().get("lesen") is None
    uhr[0] += 10
    rechner.platte(gelesen=2048 + 20480, geschrieben=4096, ms=1000)
    assert q.lesen()["lesen"] == 1
    uhr[0] += 0.2
    rechner.platte(gelesen=2048 + 24576, geschrieben=4096, ms=1000)
    assert q.lesen()["lesen"] == 1


@pytest.mark.parametrize("betroffen", ["beide Zähler", "nur einer"])
def test_zaehlerreset_bei_einer_doppelabfrage(rechner, uhr, betroffen) -> None:
    """Er zählt sofort. Sonst gälte noch einmal die alte Rate und danach fehlte eine."""
    q = _config()

    def zaehler(sektoren: int, ms: int, zweiter: int = 0) -> None:
        """zweiter: Vorsprung für das Schreiben."""
        rechner.platte(gelesen=sektoren, geschrieben=sektoren + zweiter, ms=ms)

    keine, normal = (None,) * 3, (1, 1, 50)
    zaehler(10**6, 10**5)
    assert _raten(q) == keine
    uhr[0] += 10
    zaehler(10**6 + 20480, 10**5 + 5000)
    assert _raten(q) == normal
    uhr[0] += 0.2
    rest = 0 if betroffen == "beide Zähler" else 2 * 10**9
    zaehler(0, 0, zweiter=rest)
    assert _raten(q) == keine
    uhr[0] += 0.2  # noch eine Doppelabfrage: Basis bleibt die Messung nach dem Reset
    assert _raten(q) == keine
    uhr[0] += 9.8
    zaehler(20480, 5000, zweiter=rest)
    assert _raten(q) == normal


def test_doppelabfrage_verschiebt_die_basis_nicht(rechner, uhr) -> None:
    """Die nächste Rate gilt für die ganze Zeit seit der letzten echten Messung."""
    q, gelesen = _config(), []
    for pause, sektoren in ((0, 0), (10, 20480), (0.2, 24576), (9.8, 61440)):
        uhr[0] += pause
        rechner.platte(gelesen=sektoren, geschrieben=0, ms=0)
        gelesen.append(q.lesen().get("lesen"))
    assert gelesen == [None, 1, 1, 2]


@pytest.mark.parametrize("luecke", [True, False])
def test_anderes_laufwerk_am_selben_pfad(rechner, uhr, luecke) -> None:
    """Zwei Backup-Platten im Wechsel: Zwischen ihren Zählern gibt es keine Rate."""
    q = _config()
    q.lesen()
    if luecke:  # die Abfrage dazwischen trifft den leeren Pfad
        uhr[0] += 10
        rechner.datei("proc/self/mounts", "overlay / overlay rw 0 0\n")
        assert q.lesen() == {}
    uhr[0] += 10
    rechner.datei("proc/self/mounts", "/dev/sdb1 /config ext4 rw 0 0\n")
    zaehler = "8 17 sdb1 1 0 {} 5 1 0 {} 5 0 {} 10\n"
    rechner.datei("proc/diskstats", zaehler.format(204802048, 4096, 2000))
    neu = q.lesen()
    assert neu["gelesen_gesamt"] == 100001
    assert not set(RATEN) & set(neu)  # hier standen 5000 MiB/s

    uhr[0] += 10
    rechner.datei("proc/diskstats", zaehler.format(204802048 + 40960, 24576, 7000))
    assert _raten(q) == (2, 1, 50)


@pytest.mark.parametrize("grund", ["ausgehängt", "Netzlaufwerk darüber"])
def test_dasselbe_laufwerk_nach_einer_luecke(rechner, uhr, grund) -> None:
    """Danach beginnt die Messung neu, auch wenn der Zähler weiterlief."""
    q, gelesen = _config(), []
    da, weg = "/dev/sda8 /config ext4 rw 0 0\n", "overlay / overlay rw 0 0\n"
    if grund != "ausgehängt":
        weg = f"{da}//nas/x /config cifs rw 0 0\n"
    for nr, mounts in enumerate((da, da, weg, da, da)):
        rechner.datei("proc/self/mounts", mounts)
        rechner.platte(gelesen=2048 + nr * 20480, geschrieben=4096, ms=1000)
        gelesen.append(q.lesen().get("lesen"))
        uhr[0] += 10
    assert gelesen == [None, 1, None, None, 1]


def test_anderes_laufwerk_mit_gleichem_namen(rechner, uhr) -> None:
    """Zwei USB-Sticks heißen nacheinander beide sda. Linux nummeriert sie durch."""
    geraet = "sys/devices/usb1/block/sda"
    (rechner.wurzel / geraet / "sda8").mkdir(parents=True)
    (rechner.wurzel / "sys/class/block").mkdir(parents=True)
    (rechner.wurzel / "sys/class/block/sda8").symlink_to(
        rechner.wurzel / geraet / "sda8"
    )
    rechner.datei(f"{geraet}/diskseq", "7\n")
    q, gelesen = _config(), []
    q.lesen()
    for nr, sektoren in (("7", 22528), ("8", 9000000), ("8", 9020480)):
        uhr[0] += 10
        rechner.datei(f"{geraet}/diskseq", f"{nr}\n")
        rechner.platte(gelesen=sektoren, geschrieben=4096, ms=1000)
        gelesen.append(q.lesen().get("lesen"))
    assert gelesen == [1, None, 1]


def test_haengendes_laufwerk_verfaelscht_keine_rate(rechner, uhr, monkeypatch) -> None:
    """Es liest stetig 1 MiB/s und antwortet dabei einmal zehn Minuten lang nicht."""
    q, statvfs, warten = _config(), os.statvfs, [0]

    def langsam(ort):
        uhr[0] += warten[0]
        return statvfs(ort)

    monkeypatch.setattr(os, "statvfs", langsam)
    gelesen = []
    for pause in (0, 0, 600, 0, 0):
        rechner.platte(gelesen=int(uhr[0] * 2048), geschrieben=4096, ms=1000)
        warten[0] = pause
        gelesen.append(q.lesen().get("lesen"))
        uhr[0] += 30
    assert gelesen == [None, 1, 1, 1, 1]  # nach der Pause standen hier 21


@pytest.mark.parametrize("womit", ["Tabelle fehlt", "Lesefehler"])
def test_abgebrochene_abfrage_verhindert_die_naechste_rate(
    rechner, uhr, monkeypatch, womit
) -> None:
    """Auch wenn sie erst beim Laufwerk scheitert und die Zähler schon da waren."""
    stand, gelesen = Pruefstand(Datentraeger, "/config"), []
    mounts = (rechner.wurzel / "proc/self/mounts").read_text("utf-8")
    for nr in range(5):
        rechner.platte(gelesen=2048 + nr * 20480, geschrieben=4096, ms=1000)
        with monkeypatch.context() as m:
            if nr == 2 and womit == "Lesefehler":
                m.setattr(os, "statvfs", _lesefehler)
                assert stand.block.lesen() == {}
            elif nr == 2:
                (rechner.wurzel / "proc/self/mounts").unlink()
                with pytest.raises(FileNotFoundError):  # fängt und meldet der Main
                    stand.block.lesen()
                rechner.datei("proc/self/mounts", mounts)
            else:
                gelesen.append(stand.block.lesen().get("lesen"))
        uhr[0] += 10
    assert gelesen == [None, 1, None, 1]


def test_durchsatz_gerundet_und_begrenzt(rechner, uhr) -> None:
    """Drei Stellen, sonst stünde bei wenigen KiB/s eine 0. Bei 100 % ist Schluss."""
    q = _config()
    q.lesen()
    uhr[0] += 10
    rechner.platte(gelesen=2048 + 21480, geschrieben=4096 + 100, ms=1000 + 10_050)
    assert _raten(q) == (1.049, 0.005, 100)


# --- Belegung


def test_belegt_wie_df(rechner, monkeypatch) -> None:
    """ext4 hält einen Teil zurück: belegt + frei ist weniger als gesamt."""
    gib = 1024**3 // 4096
    platte = SimpleNamespace(
        f_blocks=100 * gib, f_bfree=40 * gib, f_bavail=35 * gib, f_frsize=4096
    )
    monkeypatch.setattr(os, "statvfs", lambda _: platte)
    w = _config().lesen()
    assert (w["gesamt"], w["belegt"], w["frei"]) == (102400, 61440, 35840)
    assert (w["belegt_prozent"], w["frei_prozent"]) == (63.2, 36.8)
    # Knapp davor: 83 von 100 GiB belegt, aber nur noch 12 zu haben
    platte.f_bfree, platte.f_bavail = 17 * gib, 12 * gib
    assert _config().lesen()["belegt_prozent"] == 87.4


def test_leeres_dateisystem(rechner, monkeypatch) -> None:
    """Ohne ein Ganzes gibt es keinen Anteil, die Mengen aber schon."""
    nichts = SimpleNamespace(f_blocks=0, f_bfree=0, f_bavail=0, f_frsize=4096)
    monkeypatch.setattr(os, "statvfs", lambda _: nichts)
    w = _config().lesen()
    assert (w["gesamt"], w["belegt"], w["frei"]) == (0, 0, 0)
    assert w["belegt_prozent"] is w["frei_prozent"] is None
    assert not {"belegt_prozent", "frei_prozent"} & Datentraeger.kann("/config")


# --- Was sich andocken lässt


def test_laufwerke(rechner) -> None:
    """Das HA-Laufwerk zuerst, jede Platte einmal, Umlaute lesbar, kein Netzlaufwerk."""
    assert list(Datentraeger.ziele()) == ["/config", PLATTE]
    # für sdb1 gibt es keine Zähler, also werden auch keine Raten angeboten
    assert "lesen" in Datentraeger.kann("/config")
    assert "lesen" not in Datentraeger.kann(PLATTE)


def test_ziele_wie_der_main_sie_braucht(rechner) -> None:
    """Der Pfad ist Kennung und Name. Die Auswahl nennt auch Gerät und Dateisystem."""
    assert Datentraeger.ziele() == {
        "/config": Ziel(name="/config", anzeige="/config (sda8, ext4)"),
        PLATTE: Ziel(name=PLATTE, anzeige=f"{PLATTE} (sdb1, ext4)"),
    }
    assert Datentraeger.zielname("/gibt/es/nicht/mehr") == "/gibt/es/nicht/mehr"


def test_reihenfolge_der_auswahl(rechner) -> None:
    """Das erste wird vorgeschlagen: /config, dann die Wurzel, dann kurze Pfade."""
    pfade = ["/config", "/", "/ssl", "/media/a", "/media/b"]
    zeilen = ""
    for nr, pfad in enumerate(reversed(pfade)):
        (rechner.wurzel / pfad[1:]).mkdir(parents=True, exist_ok=True)
        zeilen += f"/dev/x{nr} {pfad} ext4 rw 0 0\n"
    rechner.datei("proc/self/mounts", zeilen)
    assert list(Datentraeger.ziele()) == pfade


def test_einzelne_datei_ist_kein_laufwerk(rechner) -> None:
    """Docker hängt auch Dateien wie /etc/hosts ein, vom selben Laufwerk wie Ordner."""
    rechner.datei("etc/hosts", "")
    datei = "/dev/sdb1 /etc/hosts ext4 rw 0 0\n"
    ordner = "/dev/sdb1 /media/Müllers\\040Platte ext4 rw 0 0\n"
    for zeilen, erwartet in ((datei, []), (datei + ordner, [PLATTE])):
        rechner.datei("proc/self/mounts", zeilen)
        assert list(Datentraeger.ziele()) == erwartet


def test_ziele_nicht_lesbar(rechner, caplog) -> None:
    (rechner.wurzel / "proc/self/mounts").unlink()
    assert Datentraeger.ziele() == {}
    (zeile,) = caplog.records
    assert zeile.levelname == "WARNING"
    assert zeile.getMessage().startswith("Ziele für datentraeger nicht lesbar: ")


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

    Der Zugriff ginge sonst an das Laufwerk darüber und hinge, wenn dessen Server weg
    ist.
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

    monkeypatch.setattr(Path, "is_dir", belauschen(Path.is_dir))
    monkeypatch.setattr(os, "statvfs", belauschen(os.statvfs))
    namen = {pfad: f"{pfad} ({geraet}, ext4)" for pfad, geraet in sichtbar.items()}
    assert _anzeigen() == namen
    werte = {pfad: Datentraeger(Probe(), pfad).lesen() for _, pfad in punkte}
    assert {pfad for pfad, w in werte.items() if w} == set(sichtbar)
    assert angefasst == set(sichtbar)


def test_home_assistant_os(rechner) -> None:
    """So hängt der Supervisor NAS und USB-Platte ein, gesehen in HA OS 18.4."""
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
    assert list(Datentraeger.ziele()) == ["/config", "/media/usb"]


def test_raspberry_pi(rechner) -> None:
    """SD-Karte statt Festplatte."""
    rechner.datei("proc/self/mounts", "/dev/mmcblk0p8 /config ext4 rw 0 0\n")
    rechner.datei("proc/diskstats", "179 8 mmcblk0p8 1 0 2048 5 1 0 4096 5 0 9 10\n")
    assert _anzeigen() == {"/config": "/config (mmcblk0p8, ext4)"}
    assert "schreiben" in Datentraeger.kann("/config")


def test_nur_lokale_dateisysteme(rechner) -> None:
    """Netzlaufwerke fehlen bewusst: Hängt der Server, hinge die Abfrage mit."""
    lokal = ["ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "zfs", "vfat", "exfat"]
    lokal += ["ntfs3", "fuseblk", "bcachefs"]
    andere = ["cifs", "smb3", "nfs", "nfs4", "fuse.sshfs", "autofs", "tmpfs", "overlay"]
    zeilen = ""
    for nr, art in enumerate(lokal + andere):
        (rechner.wurzel / "media" / art).mkdir()
        zeilen += f"/dev/x{nr} /media/{art} {art} rw 0 0\n"
    rechner.datei("proc/self/mounts", zeilen)
    assert set(Datentraeger.ziele()) == {f"/media/{art}" for art in lokal}


@pytest.mark.parametrize("zeichen", ["\u2028", "\x85", "\u00a0", "\\040", "\\134"])
def test_seltene_zeichen_im_pfad(rechner, zeichen) -> None:
    """Oktal schreibt der Kernel nur Leerzeichen, Tab, Umbruch und Backslash."""
    echt = {"\\040": " ", "\\134": "\\"}.get(zeichen, zeichen)
    pfad = f"/media/a{echt}b"
    (rechner.wurzel / pfad[1:]).mkdir(parents=True)
    rechner.datei("proc/self/mounts", f"/dev/sda8 /media/a{zeichen}b ext4 rw 0 0\n")
    assert list(Datentraeger.ziele()) == [pfad]
    assert "lesen" in Datentraeger.kann(pfad)


@pytest.mark.parametrize("nummer", ["passt", "passt nicht"])
def test_laufwerk_hinter_device_mapper(rechner, uhr, nummer) -> None:
    """LVM und LUKS heißen in /proc/diskstats anders. Dort hilft die Gerätenummer."""
    geraet = os.stat(rechner.wurzel / "config").st_dev
    major, minor = os.major(geraet), os.minor(geraet)
    if nummer != "passt":  # so ist es bei btrfs und ZFS
        minor += 1
    rechner.datei("proc/self/mounts", "/dev/mapper/vg-daten /config ext4 rw 0 0\n")
    q, gelesen = _config(), []
    for sektoren in (2048, 22528):
        zeile = f"{major} {minor} dm-3 1 0 {sektoren} 5 1 0 4096 5 0 9 10\n"
        rechner.datei("proc/diskstats", zeile)
        werte = q.lesen()
        assert 0 <= werte["belegt_prozent"] <= 100
        gelesen.append((werte.get("gelesen_gesamt"), werte.get("lesen")))
        uhr[0] += 10
    da = nummer == "passt"
    assert gelesen == ([(1, None), (11, 1)] if da else [(None, None)] * 2)
    assert q.diagnose()["diskstats"] == ("dm-3" if da else None)


# --- Defekte Zeilen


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
    eigene, gelesen = KAPUTTE_ZEILE[zeile], []
    stand = Pruefstand(Datentraeger, "/config")
    for nr in range(5):
        rechner.platte(gelesen=2048 + nr * 20480, geschrieben=4096, ms=1000)
        if nr == 2:
            datei = rechner.wurzel / "proc/diskstats"
            zeilen = [zeile] if eigene else [zeile, datei.read_text(), zeile]
            datei.write_bytes("\n".join(zeilen).encode("utf-8", "surrogateescape"))
        werte = stand.block.lesen()
        assert 0 <= werte["belegt_prozent"] <= 100
        gelesen.append(werte.get("lesen"))
        uhr[0] += 10
    assert gelesen == ([None, 1, None, None, 1] if eigene else [None, 1, 1, 1, 1])
    assert not caplog.records
    assert not stand.stoerungen


def test_ohne_diskstats_bleibt_die_belegung(rechner) -> None:
    (rechner.wurzel / "proc/diskstats").unlink()
    stand = Pruefstand(Datentraeger, "/config")
    assert set(stand.block.lesen()) == {w["key"] for w in MANIFEST["werte"][:5]}
    assert not stand.stoerungen


@pytest.mark.parametrize("zeile", ["Name:", "x \udcff", "", "nas  cifs rw 0 0"])
@pytest.mark.parametrize("datei", ["proc/diskstats", "proc/self/mounts"])
def test_fremde_defekte_zeile_aendert_nichts(
    rechner, monkeypatch, caplog, datei, zeile
) -> None:
    """Weder an den Werten noch an der Auswahl."""
    voll = SimpleNamespace(f_blocks=100, f_bfree=40, f_bavail=40, f_frsize=4096)
    monkeypatch.setattr(os, "statvfs", lambda _: voll)

    def alles():
        auswahl = Datentraeger.ziele()
        staende = {pfad: Pruefstand(Datentraeger, pfad) for pfad in auswahl}
        werte = {pfad: stand.block.lesen() for pfad, stand in staende.items()}
        assert not any(stand.stoerungen for stand in staende.values())
        return list(auswahl.items()), werte

    vorher = alles()
    assert vorher[0]
    assert all(vorher[1].values())
    pfad = rechner.wurzel / datei  # vorn und hinten eine einschieben
    zeilen = [zeile, *pfad.read_text("utf-8").splitlines(), zeile]
    pfad.write_bytes("\n".join(zeilen).encode("utf-8", "surrogateescape"))
    assert alles() == vorher
    assert not caplog.records


# --- Laufwerke, die nicht antworten


def test_lesefehler_wird_einmal_gemeldet(rechner, monkeypatch) -> None:
    """Beginn und Ende je einmal, daraus macht der Main die Zeilen im Log."""
    stand = Pruefstand(Datentraeger, "/config")
    for _ in range(2):
        with monkeypatch.context() as m:
            m.setattr(os, "statvfs", _lesefehler)
            assert stand.block.lesen() == stand.block.lesen() == {}
        assert stand.block.lesen()["gesamt"] > 0
        assert stand.block.lesen()["gesamt"] > 0
    grund = "Input/output error"
    assert stand.stoerungen == [("Laufwerk /config", x) for x in (grund, None) * 2]


def test_ausgehaengt_ist_keine_stoerung(rechner) -> None:
    """Dann fehlen nur die Werte, sonst stünde bei jeder Wechselplatte etwas im Log."""
    stand = Pruefstand(Datentraeger, "/config")
    assert stand.block.lesen()
    rechner.datei("proc/self/mounts", "overlay / overlay rw 0 0\n")
    assert stand.block.lesen() == {}
    assert not stand.stoerungen


def test_auswahl_trotz_haengendem_laufwerk(rechner, haengt) -> None:
    """Etwa eine Platte in einem Ordner eines Netzlaufwerks, dessen Server weg ist."""
    haengt(Path, "is_dir", "Müllers Platte")
    assert list(Datentraeger.ziele()) == ["/config"]
    haengt(os, "statvfs", "config")
    assert Datentraeger.kann("/config") == set()
    assert _kann_ziele() == {"/config": set()}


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
    """Der Reihe nach waren es bei zweien 20 s, bei fünfen 50 s. Jetzt sind es 10."""
    haengt(Path if zugriff == "is_dir" else os, zugriff, "-weg")
    monkeypatch.setattr(frist, "FRIST", 0.4)
    beginn = time.monotonic()
    assert "belegt" in set().union(*_kann_ziele().values())
    assert time.monotonic() - beginn < 1.2
    ziele = _kann_ziele()
    assert "belegt" in ziele.pop("/config")  # das gesunde bleibt wählbar
    assert ziele == ({} if zugriff == "is_dir" else {p: set() for p in viele_platten})


def test_viele_haengen_zugleich(rechner, haengt, monkeypatch) -> None:
    """Eins hängt beim Suchen, eins beim Messen: Das kostet je Schritt eine Frist."""
    haengt(Path, "is_dir", "Müllers Platte")
    haengt(os, "statvfs", "config")
    monkeypatch.setattr(frist, "FRIST", 0.6)
    dauer = []
    for _ in range(2):
        beginn = time.monotonic()
        kann = _kann_ziele()
        dauer.append(time.monotonic() - beginn)
        assert set().union(*kann.values()) == set()
    # Erst is_dir, dann statvfs. Beim zweiten Mal ist schon bekannt, was hängt
    assert 1.2 <= dauer[0] < 1.8
    assert dauer[1] < 0.6


def test_eine_platte_an_zwei_orten(rechner, monkeypatch, haengt) -> None:
    """Es zählt der erste, der antwortet. Danach wird der andere nicht mehr gefragt."""
    haengt(Path, "is_dir", "config")
    gefragt, is_dir = [], Path.is_dir
    monkeypatch.setattr(Path, "is_dir", lambda p: gefragt.append(p.name) or is_dir(p))
    for orte, erwartet in (
        (("config", "ssl"), ["config", "ssl"]),
        (("ssl", "media/config"), ["ssl"]),
    ):
        zeilen = [f"/dev/sda8 /{ort} ext4 rw 0 0\n" for ort in orte]
        rechner.datei("proc/self/mounts", "".join(zeilen))
        gefragt.clear()
        assert list(Datentraeger.ziele()) == ["/ssl"]
        assert gefragt == erwartet


def test_abfrage_ruehrt_andere_laufwerke_nicht_an(rechner, haengt) -> None:
    """Sonst fehlte mit einer sterbenden Platte auch die Belegung von /config."""
    haengt(os, "statvfs", "Müllers Platte")
    beginn = time.monotonic()
    assert _config().lesen()["gesamt"] > 0
    assert time.monotonic() - beginn < 2


# --- Vertrag mit dem Main


async def test_lebenslauf(rechner) -> None:
    """Starten, abfragen, stoppen, noch einmal stoppen. Es bleibt nichts übrig."""
    stand = Pruefstand(Datentraeger, "/config")
    await stand.starten()
    daten = await stand.abfragen()
    assert daten.werte["gesamt"] > 0
    assert daten.attribute == {}  # belegt_prozent hängt der Main selbst an
    await stand.stoppen()
    await stand.stoppen()
    assert stand.takte == stand.ereignisse == stand.stoerungen == []


async def test_nichts_gespeichert(rechner) -> None:
    """Zähler von vor einem Neustart taugen nicht, deshalb hebt es keine auf."""
    stand = Pruefstand(Datentraeger, "/config", gespeichert={"unsinn": [1]})
    await stand.starten()
    await stand.abfragen()
    await stand.stoppen()
    assert stand.speicherstand() == {"unsinn": [1]}
    assert not stand.aufgehoben


async def test_ausfall_ist_eine_luecke(rechner) -> None:
    """Es zeigt nie etwas Gemerktes statt eines Messwerts."""
    stand = Pruefstand(Datentraeger, "/config")
    assert (await stand.abfragen()).werte
    (rechner.wurzel / "proc/self/mounts").unlink()
    assert (await stand.abfragen()).werte == {}


def test_neues_objekt_weiss_nichts_vom_alten(rechner, uhr) -> None:
    """Nach einem Neustart des Moduls beginnen die Raten von vorn."""
    alt = _config()
    alt.lesen()
    uhr[0] += 10
    assert "lesen" in alt.lesen()
    uhr[0] += 10
    neu = _config()
    assert neu.diagnose() == {}
    assert "lesen" not in neu.lesen()
    assert "lesen" in alt.lesen()


def test_jedes_objekt_rechnet_fuer_sich(rechner, uhr) -> None:
    """Ist ein Laufwerk kurz weg, fehlt nur dessen Rate."""
    eins, zwei = "/dev/sda8 /config ext4 rw 0 0\n", "/dev/sdb1 /ssl ext4 rw 0 0\n"
    zaehler = "8 8 sda8 1 0 {} 5 1 0 0 5 0 0 10\n8 17 sdb1 1 0 {} 5 1 0 0 5 0 0 10\n"
    a, b, verlauf = _config(), Datentraeger(Probe(), "/ssl"), []
    for nr in range(5):
        rechner.datei("proc/self/mounts", eins if nr == 2 else eins + zwei)
        rechner.datei("proc/diskstats", zaehler.format(nr * 20480, nr * 40960))
        verlauf.append((a.lesen().get("lesen"), b.lesen().get("lesen")))
        uhr[0] += 10
    assert verlauf == [(None, None), (1, 2), (1, None), (1, None), (1, 2)]


def test_kann_haelt_wort(rechner, uhr) -> None:
    """Was der Dialog anbietet, steht im Manifest und kommt nach zwei Messungen auch."""
    for pfad in Datentraeger.ziele():
        q = Datentraeger(Probe(), pfad)
        q.lesen()
        uhr[0] += 10
        assert Datentraeger.kann(pfad) == set(q.lesen())
    assert Datentraeger.kann("/config") == {w["key"] for w in MANIFEST["werte"]}
    assert Datentraeger.kann("/gibt/es/nicht") == Datentraeger.kann() == set()


def test_kann_ohne_mounts(rechner) -> None:
    (rechner.wurzel / "proc/self/mounts").unlink()
    assert Datentraeger.kann("/config") == set()


async def test_selbsttest(rechner) -> None:
    """Er nennt, was von den angehakten Werten hier nicht zu messen ist."""
    stand = Pruefstand(Datentraeger, PLATTE, angehakt={"belegt", "lesen"})
    assert await stand.block.selbsttest() == [Pruefpunkt("messung", False, "lesen")]
    stand = Pruefstand(Datentraeger, "/config", angehakt={"belegt", "lesen"})
    assert await stand.block.selbsttest() == [Pruefpunkt("messung", True)]


def test_diagnose(rechner, monkeypatch) -> None:
    """Gibt weiter, was die letzte Abfrage fand, und fasst das Laufwerk nicht an."""
    q = _config()
    assert q.diagnose() == {}
    q.lesen()
    gefunden = {"geraet": "/dev/sda8", "dateisystem": "ext4", "diskstats": "sda8"}
    assert q.diagnose() == json.loads(json.dumps(q.diagnose())) == gefunden
    # Hängt oder scheitert es am Laufwerk, steht immerhin da, welches es ist
    monkeypatch.setattr(os, "statvfs", _lesefehler)
    q.lesen()
    assert q.diagnose() == {**gefunden, "diskstats": None}
    rechner.datei("proc/self/mounts", "")
    q.lesen()
    assert q.diagnose() == {}


def test_diagnose_waehrend_es_haengt(rechner, haengt) -> None:
    """Dann braucht man sie am meisten. Welches Laufwerk es ist, steht schon fest."""
    q, ende = _config(), time.monotonic() + 5
    haengt(os, "statvfs", "config")
    threading.Thread(target=q.lesen, daemon=True).start()
    while not q.diagnose() and time.monotonic() < ende:
        time.sleep(0.01)
    assert q.diagnose() == {
        "geraet": "/dev/sda8",
        "dateisystem": "ext4",
        "diskstats": None,
    }


def test_echter_rechner() -> None:
    """Auf dem Rechner, auf dem die Tests laufen, kommen sinnvolle Werte heraus."""
    for pfad in Datentraeger.ziele():  # in manchen Containern gibt es keins
        werte = Datentraeger(Probe(), pfad).lesen()
        assert 0 <= werte["belegt_prozent"] <= 100
        assert 0 <= werte["belegt"] <= werte["gesamt"]
        assert werte["gesamt"] > 0
