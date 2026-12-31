"""Die Dialoge in Home Assistant: Einrichtung, Einstellungen, Module andocken und ändern.

Für jedes mitgelieferte Modul gibt es einen, gebaut aus seiner modul.json. Ein neues Modul
braucht hier deshalb nichts. Erweiterungen haben ihren Dialog auf der Verwaltungsseite, denn
Home Assistant nimmt die Texte dazu nur aus der Integration selbst.
"""

from __future__ import annotations

import asyncio
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from ..const import (
    CONF_INTERVALL,
    CONF_MODULE,
    CONF_WERTE,
    DOMAIN,
    INTERVALL_MAX,
    INTERVALL_MIN,
    INTERVALL_STANDARD,
)
from ..gemeinsam import Ziel
from .einrichtung import Frage, beschriftung, bestes, eigene, standard
from .verwaltung import verzeichnis
from .verzeichnis import Art, Einstellung, mitgelieferte

# Home Assistant lädt diese Datei in einem eigenen Faden, hier darf gelesen werden. Welche
# Module es gibt, will es später wissen, ohne darauf warten zu können
MODULE = {a.id: a for a in mitgelieferte() if a.manifest and not a.problem}

INTERVALL_FELD = vol.All(
    NumberSelector(
        NumberSelectorConfig(
            min=INTERVALL_MIN,
            max=INTERVALL_MAX,
            step=1,
            unit_of_measurement="s",
            mode=NumberSelectorMode.BOX,
        )
    ),
    vol.Coerce(int),
)


def _liste(optionen: list[str], key: str) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=optionen,
            multiple=True,
            mode=SelectSelectorMode.LIST,
            translation_key=key,
        )
    )


def _klappliste(optionen: list[Any], key: str | None = None) -> SelectSelector:
    mehr = {"translation_key": key} if key else {}
    return SelectSelector(
        SelectSelectorConfig(options=optionen, mode=SelectSelectorMode.DROPDOWN, **mehr)
    )


def _feld(angabe: Einstellung, key: str) -> Any:
    """Das passende Eingabefeld zu einer Einstellung aus modul.json."""
    if angabe.art == "auswahl":
        return _klappliste(list(angabe.optionen), key)
    if angabe.art == "schalter":
        return BooleanSelector()
    if angabe.art == "text":
        return TextSelector()
    grenzen = {"min": angabe.min, "max": angabe.max, "step": angabe.schritt}
    grenzen["unit_of_measurement"] = angabe.einheit
    feld = NumberSelector(
        NumberSelectorConfig(
            mode=NumberSelectorMode.BOX,
            **{k: v for k, v in grenzen.items() if v is not None},
        )
    )
    ganz = isinstance(angabe.vorgabe, int) and isinstance(angabe.schritt or 1, int)
    return vol.All(feld, vol.Coerce(int)) if ganz else feld


def _einstellungen(art: Art, bisher: dict[str, Any]) -> dict[Any, Any]:
    """Felder für alle Einstellungen eines Moduls."""
    assert art.manifest
    allein = art.manifest.einbindung == "einstellung"
    return {
        vol.Required(e.key, default=bisher.get(e.key, e.vorgabe)): _feld(
            e, e.key if allein else f"{art.id}_{e.key}"
        )
        for e in art.manifest.einstellungen
    }


def _allgemeine(bisher: dict[str, Any]) -> dict[Any, Any]:
    """Felder der Module, die nicht angedockt, sondern nur eingestellt werden."""
    felder: dict[Any, Any] = {}
    for art in MODULE.values():
        if art.manifest and art.manifest.einbindung == "einstellung":
            felder |= _einstellungen(art, bisher)
    return felder


class SystempulsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Haupteintrag anlegen, auf Wunsch gleich mit Modulen."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        # Ein liegen gebliebener Dialog (Seite neu geladen) darf nicht sperren
        await self.async_set_unique_id("lokal", raise_on_progress=False)
        self._abort_if_unique_id_configured()
        fehler: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_NAME] = user_input[CONF_NAME].strip()
            if not user_input[CONF_NAME]:  # nur Leerzeichen, die prüft der Dialog nicht
                fehler[CONF_NAME] = "name_fehlt"
            # Noch einmal nachsehen: Seit dem Öffnen kann etwas ausgefallen sein
            unter = await self._vorschlaege(user_input[CONF_MODULE])
            if not all(unter.values()):
                fehler[CONF_MODULE] = "modul_ohne_werte"
            if not fehler:
                weg = (CONF_NAME, CONF_MODULE)
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={},
                    options={k: v for k, v in user_input.items() if k not in weg},
                    subentries=list(unter.values()),
                )

        andockbar = [m for m, a in MODULE.items() if a.manifest.werte]
        vorschlaege = await self._vorschlaege(andockbar)
        module = [m for m in andockbar if vorschlaege[m]]
        if not module:
            return self.async_abort(reason="nicht_unterstuetzt")
        vorgabe = {
            CONF_NAME: "HA-Server",
            CONF_INTERVALL: INTERVALL_STANDARD,
            CONF_MODULE: module,
            **(user_input or {}),
        }
        gewaehlt = [m for m in module if m in vorgabe[CONF_MODULE]]
        schema = {
            vol.Required(CONF_NAME, default=vorgabe[CONF_NAME]): TextSelector(),
            vol.Required(
                CONF_INTERVALL, default=vorgabe[CONF_INTERVALL]
            ): INTERVALL_FELD,
            vol.Optional(CONF_MODULE, default=gewaehlt): _liste(module, "module"),
            **_allgemeine(vorgabe),
        }
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema(schema), errors=fehler
        )

    async def _vorschlaege(self, module: list[str]) -> dict[str, dict[str, Any] | None]:
        """Alle zugleich, denn von einer kaputten Platte hängen Fühler und Laufwerk."""
        alle = await verzeichnis(self.hass)
        fragen = (Frage(self.hass, alle, alle.arten[m]).vorschlag() for m in module)
        return dict(zip(module, await asyncio.gather(*fragen), strict=True))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SystempulsOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return dict(SUBFLOWS)


class SystempulsOptionsFlow(OptionsFlow):
    """Abfrageintervall ändern und was Module hier einstellen lassen."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        optionen = dict(self.config_entry.options)
        if user_input is not None:
            # Was abgeschaltet und was freigegeben ist, steht auch dort und bleibt
            return self.async_create_entry(data=optionen | user_input)
        intervall = optionen.get(CONF_INTERVALL, INTERVALL_STANDARD)
        schema = {
            vol.Required(CONF_INTERVALL, default=intervall): INTERVALL_FELD,
            **_allgemeine(optionen),
        }
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))


class ModulFlow(ConfigSubentryFlow):
    """Ein Modul andocken oder seine Werte ändern."""

    modul: str
    _ziel: str | None = None  # nur, wenn es schon im ersten Schritt gewählt wurde

    @property
    def _art(self) -> Art:
        return MODULE[self.modul]

    @property
    def _eigener(self) -> Any:
        if self.source != SOURCE_RECONFIGURE:
            return None
        return self._get_reconfigure_subentry()

    async def _frage(self) -> Frage:
        return Frage(self.hass, await verzeichnis(self.hass), self._art)

    def _speichern(
        self, titel: str, daten: dict[str, Any], ziel: str | None
    ) -> SubentryFlowResult:
        kennung = self._art.manifest.kennung(ziel)
        if eigener := self._eigener:
            return self.async_update_and_abort(
                self._get_entry(),
                eigener,
                title=titel,
                unique_id=kennung,
                data=daten,
            )
        return self.async_create_entry(title=titel, data=daten, unique_id=kennung)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return await self._formular("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return await self._formular("reconfigure", user_input)

    async def _formular(
        self, step: str, user_input: dict[str, Any] | None
    ) -> SubentryFlowResult:
        """Alles auf einmal: das Ziel, wenn es eins gibt, und die Werte."""
        manifest, entry, eigener = self._art.manifest, self._get_entry(), self._eigener
        if not manifest.mehrfach and not eigener and eigene(entry, self._art):
            return self.async_abort(reason="already_configured")
        frage = await self._frage()
        feld = manifest.ziel.feld if manifest.ziel else None
        ziele: dict[str, Ziel] = {}
        if feld:
            alle, ziele = await frage.ziele(), await frage.frei(entry, eigener)
            kann = set().union(*(await frage.kann_ziele(alle)).values())
            if alle and not ziele:
                return self.async_abort(reason=manifest.ziel.vergeben)
        else:
            kann = await frage.kann()
        bisher = list(eigener.data[CONF_WERTE]) if eigener else []
        werte = [w.key for w in manifest.werte if w.key in kann or w.key in bisher]
        if not werte:
            return self.async_abort(reason="nicht_unterstuetzt")

        fehler: dict[str, str] = {}
        if user_input is not None:
            neu = user_input.get(feld)
            if feld and neu not in ziele:
                # abgezogen oder in einem zweiten Fenster angedockt
                fehler[feld] = manifest.ziel.weg
            if not user_input.get(CONF_WERTE):
                fehler[CONF_WERTE] = "nichts_gewaehlt"
            if not fehler:
                name = ziele[neu].name if feld else None
                titel = await frage.titel_danach(eigener, neu, name)
                return self._speichern(titel, user_input, neu)

        vorgabe = user_input or (dict(eigener.data) if eigener else {})
        schema: dict[Any, Any] = {}
        if ziele:
            gewaehlt = vorgabe.get(feld)
            if gewaehlt not in ziele:
                gewaehlt = bestes(ziele)
            schema[vol.Required(feld, default=gewaehlt)] = _klappliste(
                [
                    SelectOptionDict(value=k, label=beschriftung(self.hass, z))
                    for k, z in ziele.items()
                ]
            )
        angehakt = vorgabe.get(CONF_WERTE, standard(self._art, kann))
        schema |= self._werte_feld(werte, angehakt)
        schema |= _einstellungen(self._art, vorgabe)
        return self.async_show_form(
            step_id=step, data_schema=vol.Schema(schema), errors=fehler
        )

    def _werte_feld(self, werte: list[str], angehakt: list[str]) -> dict[Any, Any]:
        liste = _liste(werte, f"werte_{self.modul}")
        return {vol.Optional(CONF_WERTE, default=angehakt): liste}


class ZielFlow(ModulFlow):
    """Erst das Ziel wählen, dann dessen Werte.

    Zwei Schritte, damit nur Werte angeboten werden, die das Ziel auch liefert.
    """

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        manifest = self._art.manifest
        feld = manifest.ziel.feld
        if user_input is not None:
            self._ziel = user_input[feld]
            return await self.async_step_werte()
        if not manifest.mehrfach and eigene(self._get_entry(), self._art):
            return self.async_abort(reason="already_configured")
        frage = await self._frage()
        if not (frei := await frage.frei(self._get_entry())):
            grund = manifest.ziel.vergeben if await frage.ziele() else None
            return self.async_abort(reason=grund or "nicht_unterstuetzt")
        auswahl = _klappliste(
            [
                SelectOptionDict(value=k, label=beschriftung(self.hass, z))
                for k, z in frei.items()
            ]
        )
        schema = {vol.Required(feld, default=bestes(frei)): auswahl}
        return self.async_show_form(step_id="user", data_schema=vol.Schema(schema))

    async def async_step_werte(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return await self._werte("werte", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        self._ziel = self._eigener.data[self._art.manifest.ziel.feld]
        return await self._werte("reconfigure", user_input)

    async def _werte(
        self, step: str, user_input: dict[str, Any] | None
    ) -> SubentryFlowResult:
        manifest, eigener, ziel = self._art.manifest, self._eigener, self._ziel
        frage = await self._frage()
        fehler: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_WERTE):
                titel = await frage.titel_danach(
                    eigener, ziel, await frage.zielname(ziel)
                )
                daten = {manifest.ziel.feld: ziel, **user_input}
                return self._speichern(titel, daten, ziel)
            fehler[CONF_WERTE] = "nichts_gewaehlt"
        kann = await frage.kann(ziel)
        bisher = list(eigener.data[CONF_WERTE]) if eigener else []
        werte = [w.key for w in manifest.werte if w.key in kann | set(bisher)]
        if not werte:
            return self.async_abort(reason="nicht_unterstuetzt")
        angehakt = [] if fehler else bisher or standard(self._art, kann)
        vorgabe = user_input or (dict(eigener.data) if eigener else {})
        schema = self._werte_feld(werte, angehakt)
        schema |= _einstellungen(self._art, vorgabe)
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema(schema),
            description_placeholders={"ziel": ziel},
            errors=fehler,
        )


def _dialog(art: Art) -> type[ModulFlow]:
    assert art.manifest
    in_zwei = art.manifest.ziel and art.manifest.ziel.eigener_schritt
    basis = ZielFlow if in_zwei else ModulFlow
    return type(f"Flow_{art.id}", (basis,), {"modul": art.id})


SUBFLOWS: dict[str, type[ConfigSubentryFlow]] = {
    key: _dialog(art)
    for key, art in MODULE.items()
    if art.manifest and art.manifest.einbindung == "untereintrag"
}
