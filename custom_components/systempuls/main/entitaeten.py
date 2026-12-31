"""Die Entitäten der Module. Sie gehören dem Main, ein Modul liefert nur die Werte dazu.

So bleiben sie mit Namen, Verlauf und Automationen bestehen, auch wenn das Modul gerade
deaktiviert ist oder nicht läuft. Dann sind sie „nicht verfügbar“.
"""

from __future__ import annotations

import asyncio
import logging
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ..const import DOMAIN
from .verzeichnis import Wert

if TYPE_CHECKING:
    from .platz import Platz
    from .verwaltung import Verwaltung

_LOGGER = logging.getLogger(__name__.rpartition(".main")[0])

STATISTIK = {
    "messwert": SensorStateClass.MEASUREMENT,
    "zaehler": SensorStateClass.TOTAL_INCREASING,
    "keine": None,
}


class ModulEntitaet(CoordinatorEntity["Abfrage"]):
    """Ein Wert eines Moduls. Jedes Modul ist ein eigenes Gerät."""

    _attr_has_entity_name = True

    def __init__(
        self,
        main: Verwaltung,
        platz: Platz,
        wert: Wert,
        teil: str | None,
        geraet: DeviceInfo,
    ) -> None:
        super().__init__(main.abfrage)
        self._platz, self._wert, self._teil = platz, wert, teil
        self._attr_unique_id = kennung(platz, wert.key, teil)
        self._attr_device_info = geraet
        self._attr_icon = wert.symbol
        self._attr_device_class = wert.klasse
        if not platz.art.erweiterung:
            self._attr_translation_key = f"{platz.art.id}_{wert.key}"
            if teil is not None:
                self._attr_translation_placeholders = {wert.je: teil}
            return
        # Texte einer Erweiterung kennt Home Assistant nicht, also gleich der fertige Name
        text = platz.art.text(main.hass.config.language)
        name = text.get("namen", {}).get(wert.key) or text.get("werte", {}).get(
            wert.key, wert.key
        )
        self._attr_name = name if teil is None else name.format(**{wert.je: teil})

    @property
    def _messwert(self) -> Any:
        wert = self._platz.daten.werte.get(self._wert.key)
        return wert if self._teil is None else (wert or {}).get(self._teil)

    @property
    def available(self) -> bool:
        """Kein Messwert heißt nicht verfügbar, damit Lücken sichtbar bleiben."""
        return super().available and self._messwert is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Was das Modul dazu liefert. Ein Attribut, das wie ein Wert heißt, ist dieser."""
        eigene = self._platz.daten.attribute.get(self._wert.key, {})
        werte, manifest = self._platz.daten.werte, self._platz.manifest
        attribute = {
            a: eigene.get(a, werte.get(a))
            for a in self._wert.attribute
            if a in eigene or manifest.wert(a)
        }
        return attribute or None


class Messwert(ModulEntitaet, SensorEntity):
    """Ein Messwert."""

    def __init__(self, main, platz, wert, teil, geraet) -> None:
        super().__init__(main, platz, wert, teil, geraet)
        self._attr_native_unit_of_measurement = wert.einheit
        self._attr_suggested_unit_of_measurement = wert.anzeige_einheit
        self._attr_suggested_display_precision = wert.stellen
        self._attr_state_class = STATISTIK[wert.statistik]

    @property
    def native_value(self) -> Any:
        return self._messwert


class Meldung(ModulEntitaet, BinarySensorEntity):
    """Etwas, das stimmt oder nicht."""

    @property
    def is_on(self) -> bool:
        return self._messwert


@lru_cache
def _art[T](basis: type[T], nicht_aufzeichnen: frozenset[str]) -> type[T]:
    """Welche Attribute nicht in die Datenbank sollen, liest Home Assistant an der Klasse ab."""
    angaben = {"_unrecorded_attributes": nicht_aufzeichnen}
    return type(basis.__name__, (basis,), angaben)


def kennung(platz: Platz, key: str, teil: str | None = None) -> str:
    return "-".join(filter(None, (platz.key, key, teil)))


class Entitaeten:
    """Legt an, was angehakt ist, und räumt weg, was es nicht mehr ist."""

    def __init__(self, main: Verwaltung) -> None:
        self._main = main
        self._hinzu: dict[bool, AddConfigEntryEntitiesCallback] = {}
        self._da: dict[str, ModulEntitaet] = {}  # eindeutige ID -> Entität
        self._hauptgeraet: str | None = None

    @callback
    def anmelden(self, binaer: bool, hinzu: AddConfigEntryEntitiesCallback) -> None:
        """Eine Plattform von Home Assistant ist bereit."""
        self._hinzu[binaer] = hinzu
        for platz in self._main.plaetze.values():
            self._anlegen(platz, binaer)

    @callback
    def abgleichen(self, platz: Platz) -> None:
        """Ein Modul ist neu, oder der Nutzer hat etwas daran geändert."""
        if not platz.untereintrag or not platz.art.manifest:
            return
        self.aufraeumen(platz)
        dr.async_get(self._main.hass).async_get_or_create(
            config_entry_id=self._main.entry.entry_id,
            config_subentry_id=platz.untereintrag,
            **self._geraet(platz),
        )
        for binaer in self._hinzu:
            self._anlegen(platz, binaer)

    def vergessen(self, platz: Platz) -> None:
        """Abgedockt. Gerät und Entitäten hat Home Assistant selbst schon entfernt."""
        for nummer in self._von(platz):
            del self._da[nummer]

    async def ersetzen(self, platz: Platz) -> None:
        """Ein Modul hat einen neuen Steckbrief, seine Entitäten sollen dazu passen.

        In Home Assistant bleiben sie dieselben, mit Namen, Verlauf und Automationen.
        """
        for nummer in self._von(platz):
            entitaet = self._da.pop(nummer)
            if entitaet.hass:  # nicht bei einer, die der Nutzer deaktiviert hat
                await entitaet.async_remove()
        self.abgleichen(platz)

    def _von(self, platz: Platz) -> list[str]:
        return [k for k in self._da if k.startswith(f"{platz.key}-")]

    def hauptgeraet(self) -> None:
        entry = self._main.entry
        geraet = dr.async_get(self._main.hass).async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Systempuls",
        )
        self._hauptgeraet = geraet.id

    def _geraet(self, platz: Platz) -> dict[str, Any]:
        return {
            "identifiers": {(DOMAIN, platz.key)},
            "name": f"{self._main.entry.title} {platz.wunsch.titel}",
            "manufacturer": "Systempuls",
            "model": platz.wunsch.titel,
            # Woran das Modul hängt; das Board bildet daraus kurze Namen
            "hw_version": platz.wunsch.ziel,
            "via_device_id": self._hauptgeraet,
        }

    @callback
    def _anlegen(self, platz: Platz, binaer: bool) -> None:
        """Ein Fehler hier darf die anderen Module nicht ihre Entitäten kosten."""
        try:
            self._neue(platz, binaer)
        except Exception:
            _LOGGER.exception("Modul %s: Entitäten fehlen", platz.art.id)

    def _neue(self, platz: Platz, binaer: bool) -> None:
        if not platz.untereintrag or not platz.art.manifest:
            return
        neu: list[ModulEntitaet] = []
        klasse = _art(
            Meldung if binaer else Messwert,
            frozenset(platz.manifest.nicht_aufzeichnen),
        )
        geraet = DeviceInfo(**self._geraet(platz))
        for wert in platz.manifest.werte:
            if wert.binaer is not binaer or wert.key not in platz.wunsch.angehakt:
                continue
            for teil in self._teile(platz, wert) if wert.je else (None,):
                nummer = kennung(platz, wert.key, teil)
                if nummer not in self._da:
                    neu.append(klasse(self._main, platz, wert, teil, geraet))
                    self._da[nummer] = neu[-1]
        if neu:
            self._hinzu[binaer](neu, config_subentry_id=platz.untereintrag)

    def _teile(self, platz: Platz, wert: Wert) -> list[str]:
        """Welche Teile es gibt, zeigt erst die Messung. Ohne sie zählt, was schon da war."""
        if platz.laeuft:
            return list(platz.daten.werte.get(wert.key) or {})
        anfang = f"{kennung(platz, wert.key)}-"
        return [
            e.unique_id.removeprefix(anfang)
            for e in self._registriert(platz)
            if e.unique_id.startswith(anfang)
        ]

    @callback
    def nachsehen(self) -> None:
        """Nach jeder Abfrage: Ist ein Teil dazugekommen, etwa ein CPU-Kern?"""
        for platz in self._main.plaetze.values():
            if platz.laeuft and any(
                w.je and w.key in platz.wunsch.angehakt for w in platz.manifest.werte
            ):
                for binaer in self._hinzu:
                    self._anlegen(platz, binaer)

    def _registriert(self, platz: Platz) -> list[er.RegistryEntry]:
        registry, entry = er.async_get(self._main.hass), self._main.entry
        return [
            e
            for e in er.async_entries_for_config_entry(registry, entry.entry_id)
            if e.unique_id.startswith(f"{platz.key}-")
        ]

    @callback
    def aufraeumen(
        self, platz: Platz, teile: dict[str, set[str]] | None = None
    ) -> None:
        """Entitäten löschen, deren Haken entfernt wurde oder deren Teil es nicht mehr gibt.

        Einer virtuellen Maschine lassen sich Kerne wegnehmen. Kommt einer zurück, gibt ihm
        Home Assistant seine alte Entität wieder, auch mit eigenem Namen.
        """
        registry = er.async_get(self._main.hass)
        for eintrag in self._registriert(platz):
            key, _, teil = eintrag.unique_id.removeprefix(f"{platz.key}-").partition(
                "-"
            )
            vorhanden = (teile or {}).get(key)
            fehlt = teil and vorhanden and teil not in vorhanden
            if key not in platz.wunsch.angehakt or fehlt:
                registry.async_remove(eintrag.entity_id)
                self._da.pop(eintrag.unique_id, None)

    async def aufraeumen_beim_start(self, frist: float) -> None:
        """Was sich geändert hat, während Systempuls nicht lief."""
        main = self._main

        async def eins(platz: Platz) -> None:
            teile = {}
            try:
                async with asyncio.timeout(max(1, frist)):
                    for wert in platz.manifest.werte:
                        if wert.je and wert.key in platz.wunsch.angehakt:
                            antwort = await main.verzeichnis.fragen(
                                platz.art, main.freigaben, "teile", wert.key
                            )
                            teile[wert.key] = {str(t) for t in antwort}
            except Exception as fehler:  # noqa: BLE001 - dann bleibt stehen, was da ist
                _LOGGER.debug("%s: Teile unbekannt: %s", platz.art.id, fehler)
            self.aufraeumen(platz, teile)

        plaetze = [p for p in main.plaetze.values() if p.untereintrag]
        await asyncio.gather(*(eins(p) for p in plaetze if p.laeuft))
        for platz in plaetze:
            if not platz.laeuft and platz.art.manifest:
                self.aufraeumen(platz)
        registry = er.async_get(main.hass)
        for e in er.async_entries_for_config_entry(registry, main.entry.entry_id):
            if e.unique_id.partition("-")[0] not in main.plaetze:
                registry.async_remove(e.entity_id)
