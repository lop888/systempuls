"""Ein echtes Home Assistant in einem Wegwerfordner, für Tests von außen."""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Self

import aiohttp

DOMAIN = "systempuls"
KONFIGURATION = """
homeassistant: {{name: Test, time_zone: Europe/Berlin, language: de, country: DE, unit_system: metric}}
http: {{server_host: 127.0.0.1, server_port: {port}}}
config:
repairs:
frontend:
logger: {{default: warning, logs: {{custom_components.systempuls: info}}}}
"""


class HA:
    """Starten, bedienen, stoppen. Programm und Speicher liegen in ordner."""

    def __init__(
        self, ordner: Path, port: int = 8199, wurzel: Path | None = None
    ) -> None:
        self.ordner, self.port, self.wurzel = ordner, port, wurzel
        self.log = ordner / "ha.log"
        self.token = ""
        self._prozess: subprocess.Popen | None = None
        (ordner / "custom_components").mkdir(parents=True, exist_ok=True)
        (ordner / "configuration.yaml").write_text(KONFIGURATION.format(port=port))

    def einspielen(self, quelle: Path) -> None:
        """Wie ein Update: Der alte Ordner geht ganz weg, der neue kommt hin."""
        ziel = self.ordner / "custom_components" / DOMAIN
        shutil.rmtree(ziel, ignore_errors=True)
        shutil.copytree(quelle, ziel, ignore=shutil.ignore_patterns("__pycache__"))
        if self.wurzel:  # liest dann den nachgestellten Rechner statt /proc und /sys
            for datei, alt, neu in (
                ("quelle.py", 'wurzel: str = "/"', f'wurzel: str = "{self.wurzel}"'),
                (
                    "gemeinsam/linux.py",
                    'WURZEL = Path("/")',
                    f'WURZEL = Path("{self.wurzel}")',
                ),
            ):
                if (ziel / datei).exists():
                    text = (ziel / datei).read_text("utf-8")
                    assert text.count(alt) == 1, datei
                    (ziel / datei).write_text(text.replace(alt, neu), "utf-8")

    async def __aenter__(self) -> Self:
        hass = Path(sys.executable).parent / "hass"
        with self.log.open("a") as log:
            self._prozess = subprocess.Popen(  # noqa: ASYNC220
                [hass, "-c", self.ordner], stdout=log, stderr=log, env={**os.environ}
            )
        self.http = aiohttp.ClientSession(f"http://127.0.0.1:{self.port}")
        for _ in range(240):
            try:
                async with self.http.get("/api/onboarding") as r:
                    if r.status in (200, 404):
                        break
            except aiohttp.ClientError:
                pass
            await asyncio.sleep(0.5)
        if not self.token:
            await self._anmelden()
        self.ws = await self.http.ws_connect("/api/websocket", max_msg_size=0)
        await self.ws.receive_json()
        await self.ws.send_json({"type": "auth", "access_token": self.token})
        assert (await self.ws.receive_json())["type"] == "auth_ok"
        self._nr = 0
        while (await self.rest("/api/config"))["state"] != "RUNNING":
            await asyncio.sleep(0.5)
        return self

    async def _anmelden(self) -> None:
        kunde = f"http://127.0.0.1:{self.port}/"
        nutzer = {
            "client_id": kunde,
            "name": "T",
            "username": "t",
            "password": "t",
            "language": "de",
        }
        async with self.http.post("/api/onboarding/users", json=nutzer) as r:
            code = (await r.json())["auth_code"]
        angaben = {"grant_type": "authorization_code", "code": code, "client_id": kunde}
        async with self.http.post("/auth/token", data=angaben) as r:
            self.token = (await r.json())["access_token"]
        # Dieser Zugang läuft nach 30 Minuten ab, der hier nicht
        async with self.http.ws_connect("/api/websocket") as ws:
            await ws.receive_json()
            await ws.send_json({"type": "auth", "access_token": self.token})
            await ws.receive_json()
            await ws.send_json(
                {
                    "id": 1,
                    "type": "auth/long_lived_access_token",
                    "client_name": "T",
                    "lifespan": 9,
                }
            )
            self.token = (await ws.receive_json())["result"]

    async def __aexit__(self, *_) -> None:
        if self._prozess.poll() is None:
            await self.stoppen()

    async def stoppen(self, hart: bool = False) -> None:
        """Geordnet herunterfahren oder, wie bei Stromausfall, einfach weg."""
        await self.http.close()
        self._prozess.send_signal(signal.SIGKILL if hart else signal.SIGTERM)
        await asyncio.to_thread(self._prozess.wait, 120)

    async def rest(self, pfad: str, daten=None):
        kopf = {"Authorization": f"Bearer {self.token}"}
        art = "GET" if daten is None else "POST"
        async with self.http.request(art, pfad, json=daten, headers=kopf) as r:
            return json.loads(await r.text() or "null")

    async def ruf(self, typ: str, **angaben):
        self._nr += 1
        await self.ws.send_json({"id": self._nr, "type": typ, **angaben})
        while (a := await self.ws.receive_json()).get("id") != self._nr or a[
            "type"
        ] != "result":
            pass
        if not a["success"]:
            raise RuntimeError(a["error"])
        return a["result"]

    async def meldung(self, typ: str, **angaben):
        """Für Abonnements: die erste Nachricht danach."""
        await self.ruf(typ, **angaben)
        while (a := await self.ws.receive_json())["type"] != "event":
            pass
        return a["event"]

    # --- Systempuls

    async def eintrag(self) -> dict:
        return (await self.ruf("config_entries/get", domain=DOMAIN))[0]

    async def zustaende(self) -> dict[str, str]:
        nummern = await self.entitaeten()
        alle = {s["entity_id"]: s["state"] for s in await self.rest("/api/states")}
        return {n: alle.get(n, "<weg>") for n in nummern}

    async def entitaeten(self) -> dict[str, dict]:
        alle = await self.ruf("config/entity_registry/list")
        return {e["entity_id"]: e for e in alle if e["platform"] == DOMAIN}

    async def dialog(self, pfad: str, handler, *eingaben, **mehr) -> dict:
        f = await self.rest(pfad, {"handler": handler, **mehr})
        for eingabe in eingaben:
            daten = eingabe(f) if callable(eingabe) else eingabe
            f = await self.rest(f"{pfad}/{f['flow_id']}", daten)
        return f

    def gespeichert(self, name: str) -> dict:
        return json.loads((self.ordner / ".storage" / name).read_text("utf-8"))["data"]

    def fehler_im_log(self) -> list[str]:
        """Zeilen, die mit Systempuls zu tun haben und schlimmer sind als eine Auskunft."""
        zeilen = self.log.read_text("utf-8", "replace").splitlines()
        muster = re.compile(r" (ERROR|CRITICAL) .*systempuls", re.IGNORECASE)
        return [z for z in zeilen if muster.search(z)]


def warte_bis(bedingung, sekunden: float = 60):
    async def lauf():
        ende = time.monotonic() + sekunden
        while time.monotonic() < ende:
            if ergebnis := await bedingung():
                return ergebnis
            await asyncio.sleep(0.3)
        raise TimeoutError(bedingung.__name__)

    return lauf()
