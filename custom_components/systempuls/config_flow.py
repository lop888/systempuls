"""Einrichtung: ein Haupteintrag je Rechner, Module als Untereinträge."""

from __future__ import annotations

import asyncio
import re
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
from homeassistant.const import CONF_NAME, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import (
    BOARD_AUS,
    BOARD_DESIGNS,
    BOARD_KARTE,
    CONF_BOARD,
    CONF_FUEHLER,
    CONF_INTERVALL,
    CONF_MODULE,
    CONF_WERTE,
    CONF_ZIEL,
    DOMAIN,
    INTERVALL_MAX,
    INTERVALL_MIN,
    INTERVALL_STANDARD,
)
from .quelle import CPU_FUEHLER, LokaleQuelle, fuehlername
from .werte import MODULE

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


BOARD_FELD = SelectSelector(
    SelectSelectorConfig(
        options=[BOARD_AUS, *BOARD_DESIGNS, BOARD_KARTE],
        mode=SelectSelectorMode.DROPDOWN,
        translation_key="board",
    )
)


def _liste(optionen: list, key: str) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=optionen,
            multiple=True,
            mode=SelectSelectorMode.LIST,
            translation_key=key,
        )
    )


def _bester_fuehler(fuehler: dict[str, dict[str, Any]]) -> str | None:
    einzeln = [k for k, v in fuehler.items() if not v["doppelt"]]
    for anfang in CPU_FUEHLER:
        for kennung in einzeln:
            if kennung.startswith(anfang):
                return kennung
    return next(iter(einzeln), None)


def _beschriftung(hass: HomeAssistant, fuehler: dict[str, Any]) -> str:
    """Name in der Auswahl, dazu der Messwert in der Einheit der Anlage.

    Ganze Grad reichen, um einen Fühler zu erkennen. Ob Komma oder Punkt, steht im
    Benutzerprofil, und das kennt der Dialog nicht.
    """
    name = " · ".join(filter(None, (fuehler["name"], fuehler["modell"])))
    if fuehler["wert"] is None:
        return name
    einheit = hass.config.units.temperature_unit
    grad = TemperatureConverter.convert(
        fuehler["wert"], UnitOfTemperature.CELSIUS, einheit
    )
    return f"{name} ({round(grad)} {einheit})"


def _selbst_benannt(titel: str, kennung: str) -> bool:
    """Ein automatischer Titel endet in jeder Sprache mit dem Namen des Fühlers.

    Dahinter steht höchstens noch das Gerät. So unterscheidet das auch das Board.
    """
    name = re.escape(fuehlername(kennung.partition("@")[0]))
    return not re.search(rf" {name}( \(.*\))?$", titel)


def _standard(modul: str, kann: set[str]) -> list[str]:
    return [w.key for w in MODULE[modul].werte if w.standard and w.key in kann]


async def _titel(hass: HomeAssistant, modul: str, name: str | None = None) -> str:
    """Name des Moduls in der Sprache der Anlage; er steckt auch in den Entitäts-IDs."""
    texte = await async_get_translations(
        hass, hass.config.language, "selector", [DOMAIN]
    )
    titel = texte[f"component.{DOMAIN}.selector.module.options.{modul}"]
    return f"{titel} {name}" if name else titel


async def _untereintrag(
    hass: HomeAssistant, quelle: LokaleQuelle, modul: str
) -> dict[str, Any] | None:
    """Ein Modul mit dem ersten brauchbaren Ziel und den voreingestellten Werten.

    None, wenn es gerade nichts liefert. Leer angelegt hätte es keine einzige Entität.
    """
    lies = hass.async_add_executor_job
    if modul == "temperatur":
        fuehler = await lies(quelle.fuehler)
        if (uid := _bester_fuehler(fuehler)) is None:
            return None
        werte = [w.key for w in MODULE[modul].werte if w.standard]
        daten, name = {CONF_FUEHLER: uid}, fuehler[uid]["name"]
    elif MODULE[modul].ziel:
        ziele = await lies(quelle.kann_ziele, modul)
        gut = ((z, w) for z, kann in ziele.items() if (w := _standard(modul, kann)))
        uid, werte = next(gut, (None, []))
        daten, name = {CONF_ZIEL: uid}, uid
    else:
        kann = await lies(quelle.kann, (modul,))
        uid, werte = modul, _standard(modul, kann[modul])
        daten, name = {}, None
    if not werte:
        return None
    return {
        "data": {**daten, CONF_WERTE: werte},
        "subentry_type": modul,
        "title": await _titel(hass, modul, name),
        "unique_id": uid,
    }


class SystempulsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Haupteintrag anlegen, auf Wunsch gleich mit Modulen."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        # Ein liegen gebliebener Dialog (Seite neu geladen) darf nicht sperren
        await self.async_set_unique_id("lokal", raise_on_progress=False)
        self._abort_if_unique_id_configured()
        quelle = LokaleQuelle()
        fehler: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_NAME] = user_input[CONF_NAME].strip()
            if not user_input[CONF_NAME]:  # nur Leerzeichen, die prüft der Dialog nicht
                fehler[CONF_NAME] = "name_fehlt"
            # Noch einmal nachsehen: Seit dem Öffnen kann etwas ausgefallen sein. Alle
            # zugleich, denn von einer kaputten Platte hängen Fühler und Laufwerk
            unter = await asyncio.gather(
                *(_untereintrag(self.hass, quelle, m) for m in user_input[CONF_MODULE])
            )
            if not all(unter):
                fehler[CONF_MODULE] = "modul_ohne_werte"
            if not fehler:
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={},
                    options={k: user_input[k] for k in (CONF_INTERVALL, CONF_BOARD)},
                    subentries=unter,
                )

        kann = await self.hass.async_add_executor_job(quelle.kann)
        module = [m for m in MODULE if _standard(m, kann.get(m, set()))]
        if not module:
            return self.async_abort(reason="nicht_unterstuetzt")
        vorgabe = {
            CONF_NAME: "HA-Server",
            CONF_INTERVALL: INTERVALL_STANDARD,
            CONF_MODULE: module,
            CONF_BOARD: BOARD_AUS,
            **(user_input or {}),
        }
        gewaehlt = [m for m in module if m in vorgabe[CONF_MODULE]]
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default=vorgabe[CONF_NAME]): TextSelector(),
                    vol.Required(
                        CONF_INTERVALL, default=vorgabe[CONF_INTERVALL]
                    ): INTERVALL_FELD,
                    vol.Optional(CONF_MODULE, default=gewaehlt): _liste(
                        module, "module"
                    ),
                    vol.Required(CONF_BOARD, default=vorgabe[CONF_BOARD]): BOARD_FELD,
                }
            ),
            errors=fehler,
        )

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
    """Abfrageintervall und Board ändern."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        optionen = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_INTERVALL,
                        default=optionen.get(CONF_INTERVALL, INTERVALL_STANDARD),
                    ): INTERVALL_FELD,
                    vol.Required(
                        CONF_BOARD, default=optionen.get(CONF_BOARD, BOARD_AUS)
                    ): BOARD_FELD,
                }
            ),
        )


class ModulFlow(ConfigSubentryFlow):
    """Modul andocken oder seine Werte ändern."""

    modul: str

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
        entry = self._get_entry()
        aendern = self.source == SOURCE_RECONFIGURE
        eigener = self._get_reconfigure_subentry() if aendern else None
        vergeben = {
            s.unique_id
            for s in entry.subentries.values()
            if s.subentry_type == self.modul and s is not eigener
        }
        modul = MODULE[self.modul]
        if not modul.mehrfach and vergeben:
            return self.async_abort(reason="already_configured")

        quelle, lies = LokaleQuelle(), self.hass.async_add_executor_job
        alle: dict[str, dict[str, Any]] = {}
        if self.modul == "temperatur":  # einmal nachsehen reicht für alles
            alle = await lies(quelle.fuehler)
            kann = {w.key for w in modul.werte} if alle else set()
        else:
            kann = (await lies(quelle.kann, (self.modul,)))[self.modul]
        bisher = list(eigener.data[CONF_WERTE]) if eigener else []
        werte = [w.key for w in modul.werte if w.key in kann or w.key in bisher]

        fuehler: dict[str, dict[str, Any]] = {}
        alt = eigener.data.get(CONF_FUEHLER) if eigener else None
        if self.modul == "temperatur":
            for k, v in alle.items():
                if alt in (k, v["genau"]):  # auch wenn er jetzt keine Adresse braucht
                    fuehler[alt] = v
                elif not v["doppelt"] and not {k, v["genau"]} & vergeben:
                    fuehler[k] = v
            if alt and alt not in fuehler:  # misst gerade nicht
                fuehler[alt] = {
                    "name": fuehlername(*alt.split("@", 1)),
                    "modell": None,
                    "wert": None,
                    "doppelt": False,
                }
            if alle and not fuehler:
                return self.async_abort(reason="alle_fuehler_vergeben")
        if not werte:
            return self.async_abort(reason="nicht_unterstuetzt")

        fehler: dict[str, str] = {}
        if user_input is not None:
            titel, uid = await _titel(self.hass, self.modul), self.modul
            if self.modul == "temperatur":
                uid = user_input[CONF_FUEHLER]
                if uid in fuehler:
                    titel = await _titel(self.hass, self.modul, fuehler[uid]["name"])
                else:  # abgezogen oder in einem zweiten Fenster angedockt
                    fehler[CONF_FUEHLER] = "fuehler_weg"
            if not user_input.get(CONF_WERTE):
                fehler[CONF_WERTE] = "nichts_gewaehlt"
            if not fehler:
                if eigener:
                    # Eigenen Namen nicht überschreiben
                    if alt in (None, uid) or _selbst_benannt(eigener.title, alt):
                        titel = eigener.title
                    return self.async_update_and_abort(
                        entry, eigener, title=titel, unique_id=uid, data=user_input
                    )
                return self.async_create_entry(
                    title=titel, data=user_input, unique_id=uid
                )

        vorgabe = user_input or (dict(eigener.data) if eigener else {})
        schema: dict[Any, Any] = {}
        if fuehler:
            gewaehlt = vorgabe.get(CONF_FUEHLER)
            if gewaehlt not in fuehler:
                gewaehlt = _bester_fuehler(fuehler)
            schema[vol.Required(CONF_FUEHLER, default=gewaehlt)] = SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(value=k, label=_beschriftung(self.hass, v))
                        for k, v in fuehler.items()
                    ],
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        schema[
            vol.Optional(
                CONF_WERTE,
                default=vorgabe.get(CONF_WERTE, _standard(self.modul, kann)),
            )
        ] = _liste(werte, f"werte_{self.modul}")
        return self.async_show_form(
            step_id=step, data_schema=vol.Schema(schema), errors=fehler
        )


class ZielFlow(ConfigSubentryFlow):
    """Laufwerk oder Anschluss: erst das Ziel wählen, dann dessen Werte.

    Zwei Schritte, damit nur Werte angeboten werden, die das Ziel auch liefert.
    """

    modul: str
    _ziel: str

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            self._ziel = user_input[CONF_ZIEL]
            return await self.async_step_werte()
        ziele = await self.hass.async_add_executor_job(LokaleQuelle().ziele, self.modul)
        if not ziele:
            return self.async_abort(reason="nicht_unterstuetzt")
        vergeben = {
            s.unique_id
            for s in self._get_entry().subentries.values()
            if s.subentry_type == self.modul
        }
        frei = {k: v for k, v in ziele.items() if k not in vergeben}
        if not frei:
            return self.async_abort(reason="alle_vergeben")
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ZIEL, default=next(iter(frei))): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=k, label=v)
                                for k, v in frei.items()
                            ],
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_werte(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return await self._werte("werte", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        self._ziel = self._get_reconfigure_subentry().data[CONF_ZIEL]
        return await self._werte("reconfigure", user_input)

    async def _werte(
        self, step: str, user_input: dict[str, Any] | None
    ) -> SubentryFlowResult:
        eigener = (
            self._get_reconfigure_subentry()
            if self.source == SOURCE_RECONFIGURE
            else None
        )
        fehler: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_WERTE):
                daten = {CONF_ZIEL: self._ziel, CONF_WERTE: user_input[CONF_WERTE]}
                if eigener:
                    return self.async_update_and_abort(
                        self._get_entry(), eigener, data=daten
                    )
                return self.async_create_entry(
                    title=await _titel(self.hass, self.modul, self._ziel),
                    data=daten,
                    unique_id=self._ziel,
                )
            fehler[CONF_WERTE] = "nichts_gewaehlt"
        kann = await self.hass.async_add_executor_job(
            LokaleQuelle().kann_ziel, self.modul, self._ziel
        )
        bisher = list(eigener.data[CONF_WERTE]) if eigener else []
        werte = [w.key for w in MODULE[self.modul].werte if w.key in kann | set(bisher)]
        if not werte:
            return self.async_abort(reason="nicht_unterstuetzt")
        vorgabe = [] if fehler else bisher or _standard(self.modul, kann)
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_WERTE, default=vorgabe): _liste(
                        werte, f"werte_{self.modul}"
                    )
                }
            ),
            description_placeholders={"ziel": self._ziel},
            errors=fehler,
        )


SUBFLOWS: dict[str, type[ConfigSubentryFlow]] = {
    key: type(f"Flow_{key}", (ZielFlow if m.ziel else ModulFlow,), {"modul": key})
    for key, m in MODULE.items()
}
