"""Was sich die Module teilen: Fäden für blockierende Zugriffe und Taktgeber."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Hashable
from concurrent.futures import Future
from datetime import datetime, timedelta
from functools import partial
from threading import Thread
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

from ..const import DOMAIN
from ..gemeinsam import Haengt

_LOGGER = logging.getLogger(__name__)

ERNEUT = 300  # Sekunden; hängt ein Zugriff so lange, ist ein zweiter Versuch erlaubt

# Zugriffe, die noch nicht zurück sind: (seit wann, Ergebnis). Das steht hier und nicht
# an der Verwaltung, denn ein hängender Faden überlebt auch das Neuladen der Integration
_unterwegs: dict[Hashable, tuple[float, Future[Any]]] = {}


async def im_faden[T](
    hass: HomeAssistant, ort: Hashable, lies: Callable[..., T], *args: Any
) -> T:
    """Lesen in einem eigenen Faden, nicht in einem von Home Assistant.

    Dort gibt es nur 64 für alles zusammen. Was hängt, gibt seinen nicht mehr her, und mit
    jedem Neuladen käme einer dazu, bis ganz Home Assistant stillsteht. Außerdem würde es
    beim Beenden darauf warten.

    Ist am selben Ort noch einer unterwegs, wird kein zweiter gestartet.
    """
    vorher = _unterwegs.get(ort)
    if vorher and (dauer := time.monotonic() - vorher[0]) < ERNEUT:
        raise Haengt(f"seit {dauer:.0f} s")
    ergebnis: Future[T] = Future()
    ergebnis.set_running_or_notify_cancel()  # läuft und lässt sich nicht abbrechen

    def lauf() -> None:
        try:
            ergebnis.set_result(lies(*args))
        except Exception as fehler:  # noqa: BLE001 - geht an den, der gefragt hat
            ergebnis.set_exception(fehler)
        except BaseException as fehler:  # noqa: BLE001 - beendete sonst Home Assistant
            ergebnis.set_exception(RuntimeError(repr(fehler)))

    eintrag = _unterwegs[ort] = (time.monotonic(), ergebnis)
    ergebnis.add_done_callback(
        lambda _: _unterwegs.pop(ort) if _unterwegs.get(ort) is eintrag else None
    )
    Thread(target=lauf, name=DOMAIN, daemon=True).start()
    return await asyncio.wrap_future(ergebnis, loop=hass.loop)


def haengende() -> list[tuple[Hashable, float]]:
    """Für die Diagnose: welche Zugriffe gerade unterwegs sind und seit wie vielen s."""
    jetzt = time.monotonic()
    return [(ort, jetzt - seit) for ort, (seit, _) in list(_unterwegs.items())]


class Takte:
    """Je Abstand ein Taktgeber für alle, die ihn brauchen. Ohne Bedarf läuft keiner."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._hoerer: dict[float, list[Callable[[], None]]] = {}
        self._aus: dict[float, CALLBACK_TYPE] = {}

    def anmelden(self, sekunden: float, tun: Callable[[], None]) -> CALLBACK_TYPE:
        """tun() alle paar Sekunden rufen. Gibt zurück, womit man es wieder abmeldet."""
        self._hoerer.setdefault(sekunden, []).append(tun)
        if sekunden not in self._aus:
            self._aus[sekunden] = async_track_time_interval(
                self._hass,
                partial(self._schlag, sekunden),
                timedelta(seconds=sekunden),
                name=f"{DOMAIN} alle {sekunden} s",
                cancel_on_shutdown=True,
            )

        def abmelden() -> None:
            hoerer = self._hoerer.get(sekunden, [])
            if tun in hoerer:
                hoerer.remove(tun)
            if not hoerer and (aus := self._aus.pop(sekunden, None)):
                aus()

        return abmelden

    @callback
    def _schlag(self, sekunden: float, _: datetime) -> None:
        for tun in list(self._hoerer.get(sekunden, ())):
            tun()
