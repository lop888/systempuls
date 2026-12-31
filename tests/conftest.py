"""Ein nachgestellter Rechner aus Textdateien, so wie Linux /proc und /sys zeigt."""

from __future__ import annotations

import shutil
import socket
import threading
from pathlib import Path

import freezegun.api
import pytest

from custom_components.systempuls.gemeinsam import frist, linux

GIB = 1024 * 1024  # in KiB, wie /proc/meminfo

# Die gestellte Uhr soll auch in den Fäden gelten, in denen Systempuls liest. Mit den
# voreingestellten 5 Ebenen sieht freezegun dort „threading“ und nimmt die echte
freezegun.api.call_stack_inspection_limit = 2


class Rechner:
    """Schreibt genau die Dateien, die Systempuls liest."""

    def __init__(self, wurzel: Path) -> None:
        self.wurzel = wurzel
        self.datei(
            "proc/meminfo",
            f"MemTotal: {8 * GIB} kB\nMemFree: {GIB} kB\nMemAvailable: {6 * GIB} kB\n"
            "SwapTotal: 0 kB\nSwapFree: 0 kB\n",
        )
        self.cpu(belegt=1000, leer=9000)
        self.datei("proc/loadavg", "0.50 0.40 0.30 1/200 999\n")
        self.datei("proc/uptime", "360000.5 1.0\n")
        self.datei("proc/self/stat", Path("/proc/self/stat").read_text())
        self.datei(
            "proc/self/mounts",
            "overlay / overlay rw 0 0\n"
            "/dev/sda8 /ssl ext4 rw 0 0\n"
            "/dev/sda8 /config ext4 rw 0 0\n"
            "/dev/sdb1 /media/Müllers\\040Platte ext4 rw 0 0\n"
            "//nas/x /share cifs rw 0 0\n",
        )
        for ordner in ("config", "ssl", "media/Müllers Platte", "share"):
            (wurzel / ordner).mkdir(parents=True)
        self.platte(gelesen=2048, geschrieben=4096, ms=1000)
        self.netz(empfangen=10**9, gesendet=10**8)
        self.routen("end0 0.0.0.0/0 100", "end0 192.168.0.0/24 100")
        self.datei("sys/class/net/end0/speed", "1000\n")
        self.datei("sys/class/net/wlan0/speed", "-1\n")
        self.fuehler(0, "nvme", 38850, label="Composite")
        self.fuehler(1, "coretemp", 45000, label="Package id 0")
        self.fuehler(1, "coretemp", -273000, temp=2)  # nicht angeschlossen

    def datei(self, pfad: str, text: str) -> Path:
        ziel = self.wurzel / pfad
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(text, "utf-8")
        return ziel

    def cpu(self, belegt: int, leer: int, kerne: int = 2) -> None:
        """Gleich belastete Kerne."""
        zeile = "{} {} 0 0 {} 0 0 0 0 0 0\n"
        self.datei(
            "proc/stat",
            zeile.format("cpu", belegt * kerne, leer * kerne)
            + "".join(zeile.format(f"cpu{nr}", belegt, leer) for nr in range(kerne))
            + "intr 5\n",
        )

    def eingebaut(self, kerne: int) -> None:
        """So viele Kerne hat der Rechner, auch wenn einige davon abgeschaltet sind."""
        ordner = self.wurzel / "sys/devices/system/cpu"
        shutil.rmtree(ordner, ignore_errors=True)
        for name in ("cpufreq", *(f"cpu{nr}" for nr in range(kerne))):
            (ordner / name).mkdir(parents=True)

    def platte(self, gelesen: int, geschrieben: int, ms: int) -> None:
        """Zähler in Sektoren zu 512 Byte, dazu die beschäftigte Zeit."""
        self.datei(
            "proc/diskstats",
            f"   8  8 sda8 1 0 {gelesen} 5 1 0 {geschrieben} 5 0 {ms} 10 0 0 0 0\n",
        )

    def netz(self, empfangen: int, gesendet: int) -> None:
        zeilen = "Inter-|   Receive | Transmit\n face |bytes\n"
        for name, rx, tx in (
            ("lo", 5, 5),
            ("veth1", 5, 5),
            ("wlan0", 7, 7),
            ("end0", empfangen, gesendet),
        ):
            zeilen += f"{name}: {rx} 1 0 0 0 0 0 0 {tx} 1 0 0 0 0 0 0\n"
        self.datei("proc/net/dev", zeilen)

    def routen(self, *routen: str) -> None:
        """Je „Anschluss Ziel/Länge Metrik Flags“, die letzten beiden nach Bedarf."""
        kopf = "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU"
        zeilen = [f"{kopf}\tWindow\tIRTT"]
        for route in routen:
            teile = route.split()
            name, ziel, metrik, flags = (*teile, *("0", "0003")[len(teile) - 2 :])
            adresse, _, laenge = ziel.partition("/")
            maske = (0xFFFFFFFF << (32 - int(laenge)) & 0xFFFFFFFF).to_bytes(4)
            ziel, maske = (
                teil[::-1].hex().upper() for teil in (socket.inet_aton(adresse), maske)
            )
            zeilen.append(
                f"{name}\t{ziel}\t0101A8C0\t{flags}\t0\t0\t{metrik}\t{maske}\t0\t0\t0"
            )
        # Der Kernel füllt jede Zeile auf 127 Zeichen auf
        self.datei("proc/net/route", "".join(f"{z:<127}\n" for z in zeilen))

    def fuehler(
        self,
        nr: int,
        chip: str,
        milligrad: int,
        *,
        label: str | None = None,
        geraet: str | None = None,
        temp: int = 1,
    ) -> Path:
        ordner = f"sys/class/hwmon/hwmon{nr}"
        self.datei(f"{ordner}/name", f"{chip}\n")
        if label:
            self.datei(f"{ordner}/temp{temp}_label", f"{label}\n")
        if geraet:
            (self.wurzel / geraet).mkdir(parents=True, exist_ok=True)
            (self.wurzel / ordner / "device").symlink_to(self.wurzel / geraet)
        return self.datei(f"{ordner}/temp{temp}_input", f"{milligrad}\n")

    def platten(self, nvme: str = "34", vorher: int = 0) -> None:
        """Zwei NVMe und zwei SATA, nummeriert wie nach einem Start von Linux.

        nvme nennt ihre Steckplätze in der Reihenfolge, in der sie fertig waren: Bei
        "43" heißt die an 0000:04:00.0 nvme0. Meldet sich vor den SATA-Platten etwas
        anderes, etwa ein USB-Stick, verschieben sich auch deren Nummern.
        """
        for ordner in ("class/hwmon", "devices/pci0000:00"):
            shutil.rmtree(self.wurzel / "sys" / ordner, ignore_errors=True)
        pci = "sys/devices/pci0000:00/0000:00"
        for nr, platz in enumerate(nvme):
            ordner = f"{pci}:1d.0/0000:0{platz}:00.0/nvme/nvme{nr}"
            grad = int(platz) * 11_000
            self.fuehler(nr, "nvme", grad, label="Composite", geraet=ordner)
            self.datei(f"{ordner}/model", f"Modell {platz}\n")
        for port in (1, 2):
            ata, host = f"ata{port + vorher}", port - 1 + vorher
            ordner = f"{pci}:17.0/{ata}"
            self.datei(f"{ordner}/ata_port/{ata}/port_no", f"{port}\n")
            ordner += f"/host{host}/target{host}:0:0/{host}:0:0:0"
            self.fuehler(1 + port, "drivetemp", 20_000 + port * 1000, geraet=ordner)

    def zone(self, nr: int, art: str, milligrad: int, *, hwmon: int | None = None):
        """Eine thermal_zone; der Kernel spiegelt sie auf Wunsch unter hwmon."""
        ordner = f"sys/class/thermal/thermal_zone{nr}"
        self.datei(f"{ordner}/type", f"{art}\n")
        self.datei(f"{ordner}/temp", f"{milligrad}\n")
        if hwmon is not None:
            self.fuehler(hwmon, art.replace("-", "_"), milligrad, geraet=ordner)


@pytest.fixture
def rechner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Rechner:
    """Der nachgestellte Rechner; alle Module lesen dann automatisch ihn."""
    r = Rechner(tmp_path / "rechner")
    monkeypatch.setattr(linux, "WURZEL", r.wurzel)
    return r


@pytest.fixture
def haengt(monkeypatch: pytest.MonkeyPatch):
    """haengt(objekt, name, ziel): Dieser Zugriff wartet, bis der Test zu Ende ist.

    haengt.loesen() beendet die Störung schon vorher.
    """
    monkeypatch.setattr(frist, "FRIST", 0.25)
    weiter_gehts, vorher = threading.Event(), set(threading.enumerate())

    def einrichten(objekt, name: str, ziel: str) -> None:
        echt = getattr(objekt, name)

        def langsam(*args, **kwargs):
            if str(args[-1]).endswith(ziel):
                weiter_gehts.wait(10)
            return echt(*args, **kwargs)

        monkeypatch.setattr(objekt, name, langsam)

    def loesen() -> None:
        weiter_gehts.set()
        for faden in set(threading.enumerate()) - vorher:
            if faden.daemon:
                faden.join(5)

    einrichten.loesen = loesen
    yield einrichten
    loesen()


@pytest.fixture
def werkbank(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Baut Testmodule als Dateien, siehe werkbank.py."""
    from werkbank import Werkbank  # erst hier, damit Modultests ohne den Main laufen

    bank = Werkbank(tmp_path / "werkbank", monkeypatch)
    yield bank
    bank.aufraeumen()


@pytest.fixture(autouse=True)
def _main_ohne_fehler(caplog: pytest.LogCaptureFixture):
    """Zwei Meldungen des Main dürfen nie vorkommen, egal was ein Modul anstellt."""
    yield
    for satz in ("Fehler im Main von Systempuls", "darf es nicht gehen"):
        assert satz not in caplog.text


@pytest.fixture(autouse=True)
def _eigene_integrationen(enable_custom_integrations: None) -> None:
    """Home Assistant soll custom_components laden."""
