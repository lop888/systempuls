"""Diagnose zum Herunterladen: wie jedes Modul dasteht und warum."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .gemeinsam import SCHNITTSTELLE
from .main import DATUM, VERSION
from .main.platz import Platz
from .main.ressourcen import haengende
from .main.verwaltung import SystempulsEntry, Verwaltung


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SystempulsEntry
) -> dict[str, Any]:
    main = entry.runtime_data
    return {
        "main": {"version": VERSION, "datum": DATUM, "schnittstelle": SCHNITTSTELLE},
        "optionen": dict(entry.options),
        "module": [await _modul(main, p) for p in list(main.plaetze.values())],
        "gefunden": {
            a.id: {
                "version": a.manifest and a.manifest.version,
                "herkunft": a.herkunft,
                "problem": a.problem and [a.problem.code, *a.problem.werte],
            }
            for a in main.verzeichnis.arten.values()
        },
        "zugriffe_unterwegs": [
            [" ".join(map(str, ort)), round(seit, 1)] for ort, seit in haengende()
        ],
    }


async def _modul(main: Verwaltung, platz: Platz) -> dict[str, Any]:
    try:
        eigene = await main.diagnose(platz)
    except Exception as fehler:  # noqa: BLE001 - gerade dann braucht man den Rest
        eigene = {"fehler": f"{type(fehler).__name__}: {fehler}"}
    return {
        "titel": platz.wunsch.titel,
        "modul": platz.art.id,
        "version": platz.art.manifest and platz.art.manifest.version,
        "zustand": platz.zustand,
        "grund": platz.grund and [platz.grund.code, *platz.grund.werte],
        "seit": platz.seit.isoformat(),
        "neustarts": platz.neustarts.anzahl,
        "aufgegeben": platz.neustarts.aufgegeben is not None,
        "dauer_der_abfrage": platz.dauer,
        "stoerungen": dict(platz.stoerungen),
        "protokoll": [
            [
                z.zeit.isoformat(),
                z.zustand or z.ereignis,
                *(z.grund.werte if z.grund else ()),
            ]
            for z in platz.protokoll
        ],
        "eigene": eigene,
    }
