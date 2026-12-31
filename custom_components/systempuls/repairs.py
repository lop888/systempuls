"""Reparaturen: was der Nutzer mit einem Klick lösen kann."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN
from .main.verzeichnis import ModulFehler


class Beheben(RepairsFlow):
    """Ein aufgegebenes Modul neu starten oder eine geänderte Erweiterung freigeben."""

    def __init__(self, angaben: dict[str, Any]) -> None:
        self._angaben = angaben

    async def async_step_init(self, user_input: dict[str, str] | None = None) -> Any:
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, str] | None = None) -> Any:
        if user_input is None:
            meldung = ir.async_get(self.hass).async_get_issue(DOMAIN, self.issue_id)
            return self.async_show_form(
                step_id="confirm",
                data_schema=vol.Schema({}),
                description_placeholders=meldung and meldung.translation_placeholders,
            )
        for entry in self.hass.config_entries.async_loaded_entries(DOMAIN):
            main = entry.runtime_data
            if not (platz := main.plaetze.get(self._angaben["platz"])):
                continue
            if self._angaben["code"] == "aufgegeben":
                await main.neustarten(platz)
                continue
            try:
                # Genau das, was gemeldet wurde. Ist inzwischen wieder etwas anders,
                # kommt dafür eine neue Meldung
                await main.freigeben(platz.art.id, self._angaben["pruefsumme"])
            except ModulFehler:
                await main.nachsehen()
        return self.async_create_entry(data={})


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    return Beheben(data or {})
