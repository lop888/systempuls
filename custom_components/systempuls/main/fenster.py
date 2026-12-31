"""Die Verwaltungsseite: was sie zeigt und was sich dort tun lässt.

Hier stehen nur Daten und Befehle, das Aussehen macht www/verwaltung.js. Alle Befehle sind
Administratoren vorbehalten. Texte gehen in der Sprache dessen hinaus, der fragt.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any

import voluptuous as vol
from homeassistant.components import frontend, websocket_api
from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
    ConfigSubentry,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util.hass_dict import HassKey

from ..const import CONF_INTERVALL, CONF_WERTE, DOMAIN, INTERVALL_MAX, INTERVALL_MIN
from ..gemeinsam import SCHNITTSTELLE, Diagramm, Element, Hinweis, Status, Tabelle
from . import DATUM, VERSION
from .einrichtung import Frage, beschriftung, bestes, eigene, standard
from .entitaeten import kennung
from .oberflaeche import ausliefern, seite_anmelden
from .platz import Platz, Zeile
from .schnittstellen import ERWARTBAR
from .ueberwachung import Grund, Zustand
from .verwaltung import GEAENDERT, Verwaltung, untereintrag
from .verzeichnis import Art, ModulFehler, passt

_LOGGER = logging.getLogger(__name__.rpartition(".main")[0])

SEITE = "systempuls-module"
DATEIEN = "/systempuls_main"
ZEILEN = 200  # höchstens in einer Tabelle
PUNKTE = 1000  # höchstens in einem Diagramm
BALD = 0.2  # Sekunden; so lange sammeln sich Änderungen, bevor die Seite sie bekommt

_TEXTE: HassKey[dict[str, dict[str, Any]]] = HassKey(f"{DOMAIN}_texte")
_BEFEHLE: HassKey[bool] = HassKey(f"{DOMAIN}_befehle")


async def anmelden(hass: HomeAssistant) -> None:
    """Die Seite öffnet sich über das Zahnrad bei Systempuls, in der Seitenleiste steht sie nicht."""
    if "frontend" not in hass.config.components:
        return
    ordner = Path(__file__).parent / "www"
    await ausliefern(hass, DATEIEN, str(ordner))
    url = f"{DATEIEN}/verwaltung.js?v={VERSION}"
    seite_anmelden(
        hass,
        SEITE,
        "systempuls-verwaltung",
        url,
        {},
        require_admin=True,
        config_panel_domain=DOMAIN,
    )
    if not hass.data.get(_BEFEHLE):
        hass.data[_BEFEHLE] = True
        for befehl in (_uebersicht, _modul, _diagnose, _formular, _speichern, _tun):
            websocket_api.async_register_command(hass, befehl)


@callback
def abmelden(hass: HomeAssistant) -> None:
    if SEITE in hass.data.get(frontend.DATA_PANELS, {}):
        frontend.async_remove_panel(hass, SEITE)


# --- Texte -------------------------------------------------------------------


async def _texte(hass: HomeAssistant, sprache: str) -> dict[str, Any]:
    """Texte des Main in dieser Sprache, sonst auf Englisch."""
    alle = hass.data.setdefault(_TEXTE, {})
    if sprache not in alle:
        datei = Path(__file__).parent / "texte.json"

        def lesen() -> dict[str, Any]:
            gelesen = json.loads(datei.read_text("utf-8"))
            eigene = gelesen.get(sprache) or gelesen.get(sprache.split("-")[0]) or {}
            return gelesen["en"] | eigene

        alle[sprache] = await hass.async_add_executor_job(lesen)
    return alle[sprache]


class Anzeige:
    """Macht aus dem Stand der Verwaltung, was die Seite zeigt."""

    def __init__(self, main: Verwaltung, texte: dict[str, Any], sprache: str) -> None:
        self._main, self._texte, self._sprache = main, texte, sprache

    def _name(self, modul: str) -> str:
        art = self._main.verzeichnis.arten.get(modul)
        return art.name(self._sprache) if art else modul

    def grund(self, grund: Grund | None, art: Art | None = None) -> str | None:
        if not grund:
            return None
        werte = list(grund.werte)
        if grund.code == "werte_fehlen" and art:
            namen = art.text(self._sprache).get("werte", {})
            werte = [", ".join(namen.get(k, k) for k in werte)]
        elif grund.code.startswith("abhaengigkeit"):
            werte[0] = self._name(werte[0])
        satz = self._texte["gruende"].get(grund.code, grund.code)
        return satz.format(*werte, "", "", "")

    # --- Übersicht

    def uebersicht(self) -> dict[str, Any]:
        main = self._main
        return {
            "main": {
                "version": VERSION,
                "datum": DATUM,
                "schnittstelle": SCHNITTSTELLE,
                "intervall": main.intervall,
                "min": INTERVALL_MIN,
                "max": INTERVALL_MAX,
            },
            "angedockt": [self._zeile(p) for p in main.plaetze.values()],
            "verfuegbar": [
                self._verfuegbar(a)
                for a in main.verzeichnis.arten.values()
                if self._andockbar(a)
            ],
        }

    def _andockbar(self, art: Art) -> bool:
        """Was noch zur Wahl steht. Was nicht passt, steht mit Begründung dabei."""
        if not art.manifest:
            return True
        if art.manifest.einbindung == "einstellung":
            return False
        return art.manifest.mehrfach or not eigene(self._main.entry, art)

    def _steckbrief(self, art: Art) -> dict[str, Any]:
        manifest = art.manifest
        return {
            "modul": art.id,
            "version": manifest and manifest.version,
            "datum": manifest and manifest.datum,
            "schnittstelle": manifest and manifest.schnittstelle,
            "passt": bool(manifest)
            and not art.problem
            and passt(manifest.schnittstelle),
            "herkunft": art.herkunft if art.erweiterung else None,
            "pruefsumme": art.pruefsumme or None,
        }

    def _verfuegbar(self, art: Art) -> dict[str, Any]:
        frei = self._main.freigaben.get(art.id) == art.pruefsumme
        return self._steckbrief(art) | {
            "titel": art.name(self._sprache),
            "grund": self.grund(art.problem),
            "freigegeben": frei or not art.erweiterung,
        }

    def _zeile(self, platz: Platz) -> dict[str, Any]:
        art = platz.art
        neu = self._main.verzeichnis.arten.get(art.id)
        neuer = neu if neu and neu.pruefsumme != art.pruefsumme else None
        wartet = platz.grund is not None and platz.grund.code == "freigabe"
        brauchbar = art.manifest and not art.problem and not wartet
        einstellbar = brauchbar and (
            art.manifest.werte or art.manifest.einstellungen or art.manifest.ziel
        )
        return self._steckbrief(art) | {
            "platz": platz.key,
            "titel": platz.wunsch.titel,
            "zustand": platz.zustand,
            "zustand_text": self._texte["zustaende"][platz.zustand],
            "grund": self.grund(platz.grund, art),
            "neu": self._steckbrief(neuer) if neuer and neuer.manifest else None,
            "wartet": wartet,
            "kann": [
                was
                for was, geht in (
                    ("einrichten", einstellbar),
                    ("aktivieren", not platz.wunsch.an),
                    ("deaktivieren", platz.wunsch.an and brauchbar),
                    ("neustarten", platz.wunsch.an and brauchbar),
                    ("pruefen", platz.block is not None),
                    ("entfernen", platz.untereintrag is not None),
                )
                if geht
            ],
        }

    # --- Ein Modul im Einzelnen

    def modul(self, platz: Platz) -> dict[str, Any]:
        art = platz.art
        text = art.text(self._sprache)
        manifest = art.manifest
        aktionen = manifest.aktionen if manifest and platz.block else ()
        return {
            "platz": platz.key,
            "entitaeten": self._entitaeten(platz, text),
            "ansicht": self._ansicht(platz),
            "aktionen": [
                {"name": a, "text": text.get("aktionen", {}).get(a, a)}
                for a in aktionen
            ],
            "abhaengigkeiten": self._abhaengigkeiten(platz),
            "stoerungen": [f"{w}: {g}" for w, g in platz.stoerungen.items()],
            "protokoll": [self._protokoll(art, z) for z in reversed(platz.protokoll)],
            "technik": {
                "seit": platz.seit.isoformat(),
                "letzte_abfrage": _zeit(platz.abgefragt),
                "dauer": platz.dauer,
                "naechster_versuch": _zeit(platz.naechster),
                "neustarts": platz.neustarts.anzahl,
                "liest": list(manifest.ressourcen) if manifest else [],
            },
        }

    def _entitaeten(
        self, platz: Platz, text: Mapping[str, Any]
    ) -> list[dict[str, Any]]:
        """Name und Entität je angehaktem Wert. Den Zustand hat die Seite selbst."""
        if not platz.art.manifest or not platz.untereintrag:
            return []
        alle = {
            e.unique_id: e.entity_id
            for e in er.async_entries_for_config_entry(
                er.async_get(self._main.hass), self._main.entry.entry_id
            )
        }
        zeilen = []
        for wert in platz.manifest.werte:
            if wert.key not in platz.wunsch.angehakt:
                continue
            name = text.get("werte", {}).get(wert.key, wert.key)
            nummer = kennung(platz, wert.key)
            if not wert.je:
                zeilen.append({"name": name, "entitaet": alle.get(nummer)})
                continue
            teile = [k for k in alle if k.startswith(f"{nummer}-")]
            for teil in sorted(teile, key=lambda k: (len(k), k)):
                nr = teil.removeprefix(f"{nummer}-")
                zeilen.append({"name": f"{name} {nr}", "entitaet": alle[teil]})
        return zeilen

    def _ansicht(self, platz: Platz) -> list[dict[str, Any]]:
        if not platz.block:
            return []
        try:
            return [_element(e) for e in platz.block.ansicht()]
        except Exception as fehler:  # noqa: BLE001 - was auch immer es ist
            self._main.nebenbei(platz, fehler)
            return [_element(Hinweis(f"{type(fehler).__name__}: {fehler}", "fehler"))]

    def _abhaengigkeiten(self, platz: Platz) -> list[dict[str, Any]]:
        if not platz.art.manifest:
            return []
        zeilen = []
        for name, braucht in platz.manifest.abhaengigkeiten.items():
            andere = [p for p in self._main.plaetze.values() if p.art.id == name]
            zustand = min(
                (p.zustand for p in andere),
                key=lambda z: z is not Zustand.BEREIT,
                default=None,
            )
            zeilen.append(
                {
                    "name": self._name(name),
                    "pflicht": braucht.pflicht,
                    "ab": braucht.ab if braucht.ab != "0.0" else None,
                    "zustand": zustand,
                    "zustand_text": zustand and self._texte["zustaende"][zustand],
                }
            )
        return zeilen

    def _protokoll(self, art: Art, zeile: Zeile) -> dict[str, Any]:
        if zeile.zustand:
            grund = self.grund(zeile.grund, art)
            text = self._texte["zustaende"][zeile.zustand]
            text = f"{text}: {grund}" if grund else text
        else:
            text = (
                art.text(self._sprache)
                .get("ereignisse", {})
                .get(zeile.ereignis, str(zeile.ereignis))
            )
        return {"zeit": zeile.zeit.isoformat(), "text": text, "zustand": zeile.zustand}

    async def pruefung(self, platz: Platz) -> list[dict[str, Any]]:
        """Selbsttest mit lesbaren Namen."""
        text = platz.art.text(self._sprache)
        eigene, werte = text.get("pruefpunkte", {}), text.get("werte", {})
        namen = self._texte["pruefpunkte"] | eigene
        return [
            {
                "name": namen.get(p.name, p.name),
                "gut": bool(p.gut),
                "text": ", ".join(werte.get(t, t) for t in p.text.split(", ")),
            }
            for p in await self._main.pruefen(platz)
        ]

    # --- Andocken und einrichten

    def _abbruch(self, code: str) -> HomeAssistantError:
        return HomeAssistantError(self._texte["modul"]["abort"].get(code, code))

    def _frei(self, art: Art, platz: Platz | None) -> None:
        """Ein einfaches Modul gibt es nur einmal, auch bei zwei offenen Fenstern."""
        mehrfach = art.manifest and art.manifest.mehrfach
        if not platz and not mehrfach and eigene(self._main.entry, art):
            raise self._abbruch("already_configured")

    async def formular(
        self, art: Art, platz: Platz | None, gewaehlt: str | None
    ) -> dict[str, Any]:
        """Alles, was der Dialog braucht. Wählt der Nutzer ein anderes Ziel, noch einmal."""
        main, manifest = self._main, art.manifest
        if not manifest:
            raise ModulFehler("manifest", art.id)
        self._frei(art, platz)
        eigener = untereintrag(main.entry, platz) if platz else None
        frage = Frage(main.hass, main.verzeichnis, art, main.freigaben)
        text = art.text(self._sprache)
        ziel = None
        if manifest.ziel:
            frei = await frage.frei(main.entry, eigener)
            alt = platz.wunsch.ziel if platz else None
            if alt and not manifest.ziel.aenderbar:
                frei = {alt: frei[alt]}
            if not frei:
                gibt_es = await frage.ziele()
                raise self._abbruch(
                    manifest.ziel.vergeben if gibt_es else "nicht_unterstuetzt"
                )
            wahl = next((z for z in (gewaehlt, alt, bestes(frei)) if z in frei), None)
            wahl = wahl or next(iter(frei))
            bekannt = frei[wahl].werte
            kann = await frage.kann(wahl) if bekannt is None else set(bekannt)
            ziel = {
                "name": text.get("ziel", manifest.ziel.feld),
                "gewaehlt": wahl,
                "optionen": [
                    {"wert": k, "text": beschriftung(main.hass, z)}
                    for k, z in frei.items()
                ],
            }
        else:
            kann = await frage.kann() if manifest.werte else set()
        bisher = platz.wunsch.angehakt if platz else ()
        angehakt = bisher or standard(art, kann)
        werte = [w for w in manifest.werte if w.key in kann or w.key in bisher]
        if manifest.werte and not werte:
            raise self._abbruch("nicht_unterstuetzt")
        einstellungen = platz.wunsch.einstellungen if platz else {}
        namen = text.get("einstellungen", {})
        return {
            "modul": art.id,
            "platz": platz and platz.key,
            "titel": platz.wunsch.titel if platz else art.name(self._sprache),
            "hinweis": text.get("hinweis"),
            "ziel": ziel,
            "werte": [
                {
                    "key": w.key,
                    "name": text.get("werte", {}).get(w.key, w.key),
                    "an": w.key in angehakt,
                }
                for w in werte
            ],
            "einstellungen": [
                {
                    **{
                        k: v
                        for k, v in asdict(e).items()
                        if k not in ("aus", "optionen")
                    },
                    "name": namen.get(e.key, {}).get("name", e.key),
                    "hilfe": namen.get(e.key, {}).get("hilfe"),
                    "wert": einstellungen.get(e.key, e.vorgabe),
                    "optionen": [
                        {
                            "wert": o,
                            "text": namen.get(e.key, {}).get("optionen", {}).get(o, o),
                        }
                        for o in e.optionen
                    ],
                }
                for e in manifest.einstellungen
            ],
        }

    async def speichern(self, art: Art, platz: Platz | None, eingabe: Any) -> None:
        """Prüfen und in den Eintrag schreiben. Den Rest macht der Abgleich."""
        main, manifest = self._main, art.manifest
        if not manifest:
            raise ModulFehler("manifest", art.id)
        await main.verzeichnis.klasse(art, main.freigaben)  # nichts ohne Freigabe
        try:
            einstellungen = {
                e.key: e.pruefen(eingabe["einstellungen"].get(e.key, e.vorgabe))
                for e in manifest.einstellungen
            }
        except ValueError as fehler:
            raise ModulFehler("einstellung", str(fehler)) from fehler
        eintraege = main.hass.config_entries
        if manifest.einbindung == "einstellung":
            optionen = {**main.entry.options, **einstellungen}
            eintraege.async_update_entry(main.entry, options=optionen)
            await main.abgleichen()
            return
        self._frei(art, platz)
        werte = [w.key for w in manifest.werte if w.key in eingabe["werte"]]
        if manifest.werte and not werte:
            raise HomeAssistantError(self._texte["modul"]["error"]["nichts_gewaehlt"])
        daten: dict[str, Any] = {CONF_WERTE: werte} | einstellungen
        frage = Frage(main.hass, main.verzeichnis, art, main.freigaben)
        eigener = untereintrag(main.entry, platz) if platz else None
        ziel = name = None
        if manifest.ziel:
            frei, ziel = await frage.frei(main.entry, eigener), eingabe.get("ziel")
            fest = platz and not manifest.ziel.aenderbar and ziel != platz.wunsch.ziel
            if ziel not in frei or fest:
                fehler = art.text(self._sprache).get("fehler", {})
                raise HomeAssistantError(
                    fehler.get(manifest.ziel.weg)
                    or self._texte["modul"]["abort"]["nicht_unterstuetzt"]
                )
            daten, name = {manifest.ziel.feld: ziel} | daten, frei[ziel].name
        titel = await frage.titel_danach(eigener, ziel, name)
        try:
            if eigener:
                eintraege.async_update_subentry(
                    main.entry,
                    eigener,
                    data=daten,
                    title=titel,
                    unique_id=manifest.kennung(ziel),
                )
            else:
                eintraege.async_add_subentry(
                    main.entry,
                    ConfigSubentry(
                        data=MappingProxyType(daten),
                        subentry_type=art.id,
                        title=titel,
                        unique_id=manifest.kennung(ziel),
                    ),
                )
        except AbortFlow as fehler:  # in einem zweiten Fenster schon angedockt
            raise self._abbruch(fehler.reason) from fehler
        await main.abgleichen()


def _zeit(zeit: datetime | None) -> str | None:
    return zeit and zeit.isoformat()


def _element(element: Element) -> dict[str, Any]:
    """Ein Baustein der Ansicht, gekürzt auf das, was eine Seite verträgt."""
    if not isinstance(element, Status | Hinweis | Tabelle | Diagramm):
        raise TypeError(f"ansicht() liefert {type(element).__name__}")
    teil = asdict(element)
    if isinstance(element, Tabelle):
        teil["zeilen"] = [list(z) for z in list(element.zeilen)[:ZEILEN]]
    elif isinstance(element, Diagramm):
        teil["punkte"] = [
            [float(t), None if w is None else float(w)]
            for t, w in list(element.punkte)[-PUNKTE:]
        ]
    return {"art": type(element).__name__.lower(), **teil}


# --- Befehle -----------------------------------------------------------------


@callback
def _main(hass: HomeAssistant) -> Verwaltung | None:
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        return entry.runtime_data
    return None


async def _anzeige(
    hass: HomeAssistant, msg: Mapping[str, Any]
) -> tuple[Verwaltung, Anzeige]:
    texte = await _texte(hass, msg["sprache"])
    if not (main := _main(hass)):
        raise HomeAssistantError(texte["seite"]["nicht_geladen"])
    return main, Anzeige(main, texte, msg["sprache"])


def _platz(main: Verwaltung, key: str | None) -> Platz:
    if key not in main.plaetze:
        raise ModulFehler("fehlt", str(key))
    return main.plaetze[key]


def _befehl(typ: str, felder: dict[Any, Any]) -> Callable[..., Any]:
    """Ein Befehl nur für Administratoren. Erwartbare Fehler kommen als lesbarer Satz an."""

    def huelle(tun: Callable[..., Any]) -> Any:
        async def lauf(
            hass: HomeAssistant,
            connection: websocket_api.ActiveConnection,
            msg: dict[str, Any],
        ) -> None:
            try:
                antwort = await tun(hass, msg)
            except (ModulFehler, *ERWARTBAR) as fehler:
                grund = Grund("nicht_erreichbar", (str(fehler),))
                if isinstance(fehler, ModulFehler):
                    grund = fehler.grund
                texte, main = await _texte(hass, msg["sprache"]), _main(hass)
                satz = main and Anzeige(main, texte, msg["sprache"]).grund(grund)
                raise HomeAssistantError(satz or str(fehler)) from fehler
            connection.send_result(msg["id"], antwort)

        schema = {vol.Required("type"): typ, vol.Required("sprache"): str, **felder}
        return websocket_api.websocket_command(schema)(
            websocket_api.require_admin(websocket_api.async_response(lauf))
        )

    return huelle


def _abo(typ: str, felder: dict[Any, Any]) -> Callable[..., Any]:
    """Ein Abonnement: gleich der Stand von jetzt, danach jede Änderung."""

    def huelle(bauen: Callable[[Anzeige, dict[str, Any]], Any]) -> Any:
        async def lauf(
            hass: HomeAssistant,
            connection: websocket_api.ActiveConnection,
            msg: dict[str, Any],
        ) -> None:
            texte = await _texte(hass, msg["sprache"])
            geplant: CALLBACK_TYPE | None = None

            @callback
            def senden() -> None:
                nonlocal geplant
                geplant, main = None, _main(hass)
                stand = main and bauen(Anzeige(main, texte, msg["sprache"]), msg)
                connection.send_event(msg["id"], stand)

            @callback
            def bald(*_: Any) -> None:
                nonlocal geplant
                if not geplant:
                    geplant = hass.loop.call_later(BALD, senden).cancel

            @callback
            def eintrag(_: ConfigEntryChange, entry: ConfigEntry) -> None:
                if entry.domain == DOMAIN:
                    bald()

            enden = [
                async_dispatcher_connect(hass, GEAENDERT, bald),
                async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, eintrag),
            ]

            @callback
            def ende() -> None:
                if geplant:
                    geplant()
                for aus in enden:
                    aus()

            connection.subscriptions[msg["id"]] = ende
            connection.send_result(msg["id"])
            senden()

        schema = {vol.Required("type"): typ, vol.Required("sprache"): str, **felder}
        return websocket_api.websocket_command(schema)(
            websocket_api.require_admin(websocket_api.async_response(lauf))
        )

    return huelle


@_abo("systempuls/uebersicht", {})
def _uebersicht(anzeige: Anzeige, msg: dict[str, Any]) -> dict[str, Any]:
    return anzeige.uebersicht() | {"texte": anzeige._texte["seite"]}


@_abo("systempuls/modul", {vol.Required("platz"): str})
def _modul(anzeige: Anzeige, msg: dict[str, Any]) -> dict[str, Any] | None:
    platz = anzeige._main.plaetze.get(msg["platz"])
    return platz and anzeige.modul(platz)


@_befehl("systempuls/diagnose", {vol.Required("platz"): str})
async def _diagnose(hass: HomeAssistant, msg: dict[str, Any]) -> dict[str, Any]:
    main, _ = await _anzeige(hass, msg)
    return await main.diagnose(_platz(main, msg["platz"]))


@_befehl(
    "systempuls/formular",
    {
        vol.Required("modul"): str,
        vol.Optional("platz"): vol.Any(str, None),
        vol.Optional("ziel"): vol.Any(str, None),
    },
)
async def _formular(hass: HomeAssistant, msg: dict[str, Any]) -> dict[str, Any]:
    main, anzeige = await _anzeige(hass, msg)
    art, platz = _wahl(main, msg)
    return await anzeige.formular(art, platz, msg.get("ziel"))


@_befehl(
    "systempuls/speichern",
    {
        vol.Required("modul"): str,
        vol.Optional("platz"): vol.Any(str, None),
        vol.Optional("ziel"): vol.Any(str, None),
        vol.Required("werte"): [str],
        vol.Required("einstellungen"): dict,
    },
)
async def _speichern(hass: HomeAssistant, msg: dict[str, Any]) -> None:
    main, anzeige = await _anzeige(hass, msg)
    art, platz = _wahl(main, msg)
    await anzeige.speichern(art, platz, msg)


def _wahl(main: Verwaltung, msg: Mapping[str, Any]) -> tuple[Art, Platz | None]:
    """Um welches Modul es geht: ein angedocktes oder eins, das es werden soll."""
    if msg.get("platz"):
        platz = _platz(main, msg["platz"])
        return platz.art, platz
    if not (art := main.verzeichnis.arten.get(msg["modul"])):
        raise ModulFehler("fehlt", msg["modul"])
    return art, None


@_befehl(
    "systempuls/tun",
    {
        vol.Required("was"): vol.In(
            (
                "aktivieren",
                "deaktivieren",
                "neustarten",
                "pruefen",
                "entfernen",
                "aktion",
                "freigeben",
                "nachsehen",
                "intervall",
            )
        ),
        vol.Optional("platz"): str,
        vol.Optional("name"): str,  # der Aktion oder der Erweiterung
        vol.Optional("pruefsumme"): str,
        vol.Optional("sekunden"): vol.All(
            int, vol.Range(min=INTERVALL_MIN, max=INTERVALL_MAX)
        ),
    },
)
async def _tun(hass: HomeAssistant, msg: dict[str, Any]) -> Any:
    main, anzeige = await _anzeige(hass, msg)
    match msg["was"]:
        case "nachsehen":
            await main.nachsehen()
        case "intervall":
            optionen = {**main.entry.options, CONF_INTERVALL: msg["sekunden"]}
            hass.config_entries.async_update_entry(main.entry, options=optionen)
            await main.abgleichen()
        case "freigeben":
            await main.freigeben(msg["name"], msg["pruefsumme"])
        case was:
            platz = _platz(main, msg.get("platz"))
            if was in ("aktivieren", "deaktivieren"):
                await main.schalten(platz, was == "aktivieren")
            elif was == "neustarten":
                await main.neustarten(platz)
            elif was == "pruefen":
                return await anzeige.pruefung(platz)
            elif was == "aktion":
                return await main.aktion(platz, msg["name"])
            elif platz.untereintrag:
                hass.config_entries.async_remove_subentry(
                    main.entry, platz.untereintrag
                )
                await main.abgleichen()
    return None
