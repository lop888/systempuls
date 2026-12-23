"""Board: eine Seite in der Seitenleiste und eine Karte für eigene Dashboards.

Das Board läuft ganz im Browser und zeigt nur, was als Entität da ist. Hier wird es
nur bei Home Assistant angemeldet. Steht es auf „aus“, lädt der Browser nichts davon.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.loader import async_get_integration
from homeassistant.util.hass_dict import HassKey

from .const import BOARD_AUS, BOARD_DESIGNS, DOMAIN

SEITE = "systempuls"  # Adresse der Seite
DATEIEN = "/systempuls_static"


@dataclass
class Stand:
    """Was gerade bei Home Assistant angemeldet ist."""

    url: str
    board: str = BOARD_AUS


STAND: HassKey[Stand] = HassKey(f"{DOMAIN}_board")


async def async_zeigen(hass: HomeAssistant, board: str) -> None:
    """Board so anmelden, wie es in den Optionen steht."""
    if "frontend" not in hass.config.components:
        return  # Home Assistant ohne Oberfläche
    if (stand := hass.data.get(STAND)) is None:
        if board == BOARD_AUS:
            return
        version = (await async_get_integration(hass, DOMAIN)).version
        # Der Pfad lässt sich bis zum nächsten Start nicht wieder abmelden
        await hass.http.async_register_static_paths(
            [StaticPathConfig(DATEIEN, str(Path(__file__).parent / "www"), True)]
        )
        stand = hass.data[STAND] = Stand(f"{DATEIEN}/systempuls-board.js?v={version}")
    _anmelden(hass, stand, board)


@callback
def async_entfernen(hass: HomeAssistant) -> None:
    """Seite und Karte wieder abmelden."""
    if stand := hass.data.get(STAND):
        _anmelden(hass, stand, BOARD_AUS)


@callback
def _anmelden(hass: HomeAssistant, stand: Stand, board: str) -> None:
    if board == stand.board:
        return
    if stand.board == BOARD_AUS:
        frontend.add_extra_js_url(hass, stand.url)
    elif board == BOARD_AUS:
        frontend.remove_extra_js_url(hass, stand.url)
    if board in BOARD_DESIGNS:
        frontend.async_register_built_in_panel(
            hass,
            "custom",
            sidebar_title="Systempuls",
            sidebar_icon="mdi:heart-pulse",
            frontend_url_path=SEITE,
            config={
                "design": board,
                "_panel_custom": {
                    "name": "systempuls-seite",
                    "module_url": stand.url,
                    "embed_iframe": False,
                    "trust_external": False,
                },
            },
            update=True,
        )
    elif stand.board in BOARD_DESIGNS:
        frontend.async_remove_panel(hass, SEITE)
    stand.board = board
