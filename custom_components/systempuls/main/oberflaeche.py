"""Seiten, Karten und Dateien der Module bei der Oberfläche von Home Assistant anmelden.

Beim Neuladen bleibt alles stehen, sonst spränge eine offene Seite weg. Erst wenn feststeht,
wer danach noch läuft, räumt aufraeumen() weg, was niemand mehr braucht.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.util.hass_dict import HassKey

from ..const import DOMAIN
from .ueberwachung import RUHT
from .verzeichnis import Art

if TYPE_CHECKING:
    from .platz import Platz

type Besitzer = tuple[str, object]  # Platz und der Zugang, der es angemeldet hat


@dataclass
class Angemeldet:
    """Was gerade bei Home Assistant angemeldet ist."""

    # Dateien lassen sich bis zum nächsten Start von Home Assistant nicht wieder abmelden
    dateien: set[str] = field(default_factory=set)
    skripte: dict[str, Besitzer] = field(default_factory=dict)
    seiten: dict[str, Besitzer] = field(default_factory=dict)


ANGEMELDET: HassKey[Angemeldet] = HassKey(f"{DOMAIN}_angemeldet")


async def ausliefern(hass: HomeAssistant, adresse: str, ordner: str) -> None:
    """Einen Ordner für den Browser freigeben."""
    stand = hass.data.setdefault(ANGEMELDET, Angemeldet())
    if hass.http is None or adresse in stand.dateien:
        return  # Home Assistant ohne Oberfläche, oder schon erledigt
    stand.dateien.add(adresse)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(adresse, ordner, True)]
    )


@callback
def seite_anmelden(
    hass: HomeAssistant,
    pfad: str,
    element: str,
    url: str,
    angaben: Mapping[str, Any],
    **mehr: Any,
) -> None:
    """Eine eigene Seite. Steht sie genau so schon da, bleibt sie in Ruhe."""
    config = {
        **deepcopy(dict(angaben)),  # sonst fiele eine Änderung darin nicht auf
        "_panel_custom": {
            "name": element,
            "module_url": url,
            "embed_iframe": False,
            "trust_external": False,
        },
    }
    alt = hass.data.get(frontend.DATA_PANELS, {}).get(pfad)
    if (
        alt
        and alt.config == config
        and all(getattr(alt, k) == w for k, w in mehr.items())
    ):
        return
    frontend.async_register_built_in_panel(
        hass, "custom", frontend_url_path=pfad, config=config, update=True, **mehr
    )


@callback
def abmelden(hass: HomeAssistant) -> None:
    """Alle Seiten und Skripte weg, etwa weil Systempuls entfernt oder deaktiviert wurde."""
    stand = hass.data.get(ANGEMELDET, Angemeldet())
    while stand.skripte:
        frontend.remove_extra_js_url(hass, stand.skripte.popitem()[0])
    while stand.seiten:
        frontend.async_remove_panel(hass, stand.seiten.popitem()[0])


class Oberflaeche:
    """Für ein Modul der einzige Weg in die Oberfläche."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._stand = hass.data.setdefault(ANGEMELDET, Angemeldet())

    @property
    def _da(self) -> bool:
        return "frontend" in self._hass.config.components

    async def ausliefern(self, art: Art) -> str:
        assert art.manifest
        adresse = art.manifest.adresse
        if art.erweiterung or not adresse:
            adresse = f"/systempuls_modul/{art.herkunft or art.id}"
        if self._da:
            await ausliefern(self._hass, adresse, str(art.ordner / "www"))
        return adresse

    @staticmethod
    def _mit_fassung(art: Art, adresse: str) -> str:
        """Nach einem Update soll der Browser nicht die alte Datei aus dem Speicher nehmen."""
        assert art.manifest
        fassung = "-".join(filter(None, (art.manifest.version, art.pruefsumme[:8])))
        return f"{adresse}{'&' if '?' in adresse else '?'}v={fassung}"

    @callback
    def skript(self, platz: Platz, adresse: str) -> None:
        if not self._da:
            return
        url = self._mit_fassung(platz.art, adresse)
        if url not in self._stand.skripte:
            frontend.add_extra_js_url(self._hass, url)
        self._stand.skripte[url] = (platz.key, platz.zugang)

    @callback
    def seite(
        self,
        platz: Platz,
        pfad: str,
        element: str,
        adresse: str,
        titel: str | None,
        symbol: str | None,
        angaben: Mapping[str, Any],
    ) -> None:
        if not self._da:
            return
        besitzer = self._stand.seiten.get(pfad)
        if (
            besitzer
            and besitzer[0] != platz.key
            or (not besitzer and pfad in self._hass.data.get(frontend.DATA_PANELS, {}))
        ):
            raise ValueError(f"Die Seite /{pfad} gibt es schon")
        seite_anmelden(
            self._hass,
            pfad,
            element,
            self._mit_fassung(platz.art, adresse),
            angaben,
            sidebar_title=titel,
            sidebar_icon=symbol,
        )
        self._stand.seiten[pfad] = (platz.key, platz.zugang)

    @callback
    def aufraeumen(self, plaetze: Mapping[str, Platz]) -> None:
        """Abmelden, was zu Modulen gehört, die nicht mehr laufen sollen."""

        def weg(besitzer: Besitzer) -> bool:
            key, zugang = besitzer
            platz = plaetze.get(key)
            if platz is None or platz.zustand in RUHT or platz.neustarts.aufgegeben:
                return True
            # Solange es startet, hat es vielleicht nur noch nichts neu angemeldet
            return platz.laeuft and platz.zugang is not zugang

        for url in [u for u, b in self._stand.skripte.items() if weg(b)]:
            del self._stand.skripte[url]
            frontend.remove_extra_js_url(self._hass, url)
        for pfad in [p for p, b in self._stand.seiten.items() if weg(b)]:
            del self._stand.seiten[pfad]
            frontend.async_remove_panel(self._hass, pfad)
