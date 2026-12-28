"""Gemeinsame Basis aller Entitäten."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigSubentry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_FUEHLER, CONF_ZIEL, DOMAIN
from .coordinator import SystempulsCoordinator
from .werte import Wert


class SystempulsEntity(CoordinatorEntity[SystempulsCoordinator]):
    """Ein Wert eines Moduls. Jedes Modul ist ein eigenes Gerät."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SystempulsCoordinator,
        sub: ConfigSubentry,
        wert: Wert,
        kern: int | None = None,
    ) -> None:
        super().__init__(coordinator)
        self._sub, self._wert, self._kern = sub, wert, kern
        self._attr_unique_id = f"{sub.subentry_id}-{wert.key}"
        self._attr_translation_key = f"{sub.subentry_type}_{wert.key}"
        if kern is not None:
            self._attr_unique_id += f"-{kern}"
            self._attr_translation_placeholders = {"kern": str(kern)}
        self._attr_icon = wert.icon
        entry = coordinator.config_entry
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sub.subentry_id)},
            name=f"{entry.title} {sub.title}",
            manufacturer="Systempuls",
            model=sub.title,
            # Woran das Modul hängt; das Board bildet daraus kurze Namen
            hw_version=sub.data.get(CONF_ZIEL) or sub.data.get(CONF_FUEHLER),
            via_device_id=coordinator.geraet_id,
        )

    @property
    def _messwerte(self) -> dict[str, Any]:
        """Alles, was das Modul gerade liefert, auch nicht angehakte Werte."""
        werte = self.coordinator.data.get(self._sub.subentry_type, {})
        if CONF_ZIEL in self._sub.data:
            werte = werte.get(self._sub.data[CONF_ZIEL], {})
        return werte

    @property
    def _roh(self) -> Any:
        wert = self._messwerte.get(self._wert.key)
        if self._kern is not None:
            return (wert or {}).get(self._kern)
        return wert

    @property
    def available(self) -> bool:
        """Kein Messwert heißt nicht verfügbar, damit Lücken sichtbar bleiben."""
        return super().available and self._roh is not None
