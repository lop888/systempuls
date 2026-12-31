"""Welche Module es gibt: suchen, prüfen, laden.

Gesucht wird an zwei Stellen. Mitgelieferte Module liegen in module/ und kommen mit jedem
Update von Systempuls. Erweiterungen liegen in einer eigenen kleinen Integration, in deren
Ordner systempuls/. So überstehen sie das Update, und Installieren, Aktualisieren und
Entfernen übernimmt der Marketplace von Home Assistant.

Beim Suchen wird nur gelesen. Programmcode eines Moduls läuft erst, wenn es jemand andockt,
und bei einer Erweiterung erst, wenn der Nutzer genau diese Dateien freigegeben hat.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import json
import logging
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from graphlib import CycleError, TopologicalSorter
from importlib.util import spec_from_file_location
from pathlib import Path
from string import Formatter
from types import ModuleType
from typing import Any

import voluptuous as vol
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.components.sensor.const import NON_NUMERIC_DEVICE_CLASSES
from homeassistant.core import HomeAssistant

from ..const import DOMAIN
from ..gemeinsam import SCHNITTSTELLE, Modul
from .ressourcen import im_faden
from .ueberwachung import Grund
from .vertragspruefung import verstoesse

_LOGGER = logging.getLogger(__name__)

SYSTEMPULS = Path(__file__).parent.parent
MITGELIEFERT = SYSTEMPULS / "module"
ERWEITERUNGEN = SYSTEMPULS.parent  # custom_components
UNTERORDNER = "systempuls"  # so heißt der Ordner des Moduls in einer Erweiterung
NACHFRAGEN = 30  # Sekunden für eine Antwort, die ein Modul erst nachsehen muss
# Unter diesem Namen lädt Python eine Erweiterung. Nicht als Teil der Integration, die sie
# mitbringt, denn dann liefe deren __init__.py mit, und die hat niemand freigegeben
ERWEITERUNGSPAKET = "systempuls_erweiterung"
PAKET = __name__.rsplit(".", 2)[0]  # custom_components.systempuls


class ModulFehler(Exception):
    """Ein Modul lässt sich nicht benutzen. Trägt den Grund für die Anzeige."""

    def __init__(self, code: str, *werte: str) -> None:
        super().__init__(code, *werte)
        self.grund = Grund(code, werte)


# --- Was in modul.json steht -------------------------------------------------

_ID = vol.Match(r"^[a-z][a-z0-9]*$", "nur kleine Buchstaben und Ziffern")
_KEY = vol.Match(r"^[a-z][a-z0-9_]*$", "nur kleine Buchstaben, Ziffern und _")
_VERSION = vol.Match(r"^\d+\.\d+(\.\d+)?$", "Zahlen mit Punkten")
# Von denen ohne Zahl nur der Zeitpunkt, die anderen brauchen weitere Angaben
_OHNE_ZAHL = {str(k) for k in NON_NUMERIC_DEVICE_CLASSES}
_KLASSEN = {str(k) for k in SensorDeviceClass} - _OHNE_ZAHL | {"timestamp"}
_KLASSEN_BINAER = {str(k) for k in BinarySensorDeviceClass}

_WERT = vol.Schema(
    {
        vol.Required("key"): _KEY,
        "standard": bool,
        "binaer": bool,
        "symbol": vol.Match(r"^mdi:"),
        "einheit": str,
        "anzeige_einheit": str,
        "klasse": vol.In(_KLASSEN | _KLASSEN_BINAER),
        "stellen": vol.All(int, vol.Range(min=0, max=6)),
        "statistik": vol.In(("messwert", "zaehler", "keine")),
        "je": _KEY,
        "attribute": [_KEY],
    }
)
_EINSTELLUNG = vol.Schema(
    {
        vol.Required("key"): _KEY,
        vol.Required("art"): vol.In(("zahl", "text", "schalter", "auswahl")),
        vol.Required("vorgabe"): vol.Any(str, bool, int, float),
        "min": vol.Any(int, float),
        "max": vol.Any(int, float),
        "schritt": vol.Any(int, float),
        "einheit": str,
        "optionen": [str],
        "aus": str,
    }
)
_ABHAENGIGKEIT = vol.Schema(
    {"pflicht": bool, "ab": _VERSION, "werte": [_KEY], "ereignisse": [_KEY]}
)
_MANIFEST = vol.Schema(
    {
        vol.Required("id"): _ID,
        vol.Required("version"): _VERSION,
        vol.Required("datum"): vol.Match(r"^\d{4}-\d\d-\d\d$", "JJJJ-MM-TT"),
        vol.Required("schnittstelle"): vol.Match(r"^\d+\.\d+$", "etwa 1.0"),
        "reihe": int,
        "einbindung": vol.In(("untereintrag", "einstellung")),
        "mehrfach": bool,
        "ziel": {
            vol.Required("feld"): _KEY,
            "eigener_schritt": bool,
            "aenderbar": bool,
            "weg": _KEY,
            "vergeben": _KEY,
            "kennung_ohne_modul": bool,
        },
        "zwei_messungen": bool,
        "adresse": vol.Match(r"^/systempuls_[a-z]+$"),
        "ressourcen": [str],
        "speicher": [_KEY],
        "nicht_aufzeichnen": [_KEY],
        "werte": [_WERT],
        "einstellungen": [_EINSTELLUNG],
        "aktionen": [_KEY],
        "abhaengigkeiten": {_ID: _ABHAENGIGKEIT},
    }
)


@dataclass(frozen=True, kw_only=True)
class Wert:
    """Ein einzeln wählbarer Wert."""

    key: str
    standard: bool = True  # bei der Einrichtung schon angehakt
    binaer: bool = False
    symbol: str | None = None
    einheit: str | None = None
    anzeige_einheit: str | None = None
    klasse: str | None = None
    stellen: int | None = None
    # „zaehler“ läuft hoch und beginnt irgendwann wieder bei 0, „keine“ sind feste Werte
    statistik: str = "messwert"
    je: str | None = None  # je Teil eine Entität, z. B. je "kern"
    attribute: tuple[str, ...] = ()

    @property
    def ist_zahl(self) -> bool:
        """Home Assistant nimmt hier nur Zahlen. Sonst darf es auch Text sein."""
        if self.binaer or self.klasse == "timestamp":
            return False
        angaben = (self.einheit, self.klasse, self.stellen)
        return self.statistik != "keine" or any(a is not None for a in angaben)


@dataclass(frozen=True, kw_only=True)
class Einstellung:
    """Ein Feld im Einrichtungsformular eines Moduls."""

    key: str
    art: str
    vorgabe: Any
    min: float | None = None
    max: float | None = None
    schritt: float | None = None
    einheit: str | None = None
    optionen: tuple[str, ...] = ()
    aus: str | None = None  # bei diesem Wert gilt das Modul als nicht eingerichtet

    def pruefen(self, wert: Any) -> Any:
        """Der Wert in der richtigen Art. ValueError, wenn er nicht passt."""
        match self.art:
            case "schalter":
                gut = isinstance(wert, bool)
            case "text":
                gut = isinstance(wert, str)
            case "auswahl":
                gut = wert in self.optionen
            case _:
                gut = isinstance(wert, int | float) and not isinstance(wert, bool)
                gut = gut and (self.min is None or wert >= self.min)
                gut = gut and (self.max is None or wert <= self.max)
        if not gut:
            raise ValueError(f"{self.key}: {str(wert)[:40]!r}")
        return wert


@dataclass(frozen=True, kw_only=True)
class Abhaengigkeit:
    """Was ein Modul von einem anderen braucht."""

    pflicht: bool = True  # False: Es geht auch ohne
    ab: str = "0.0"  # älter darf es nicht sein
    werte: tuple[str, ...] = ()  # nach jeder Abfrage liefern
    ereignisse: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class Zielangabe:
    """Wie im Dialog ausgewählt wird, woran das Modul hängt."""

    feld: str
    eigener_schritt: bool = True  # erst das Ziel, dann dessen Werte
    aenderbar: bool = False
    weg: str = "nicht_unterstuetzt"  # Text, wenn es inzwischen verschwunden ist
    vergeben: str = "alle_vergeben"  # Text, wenn keins mehr frei ist
    kennung_ohne_modul: bool = False  # nur für Module, die es schon vor 0.4.0 gab


@dataclass(frozen=True, kw_only=True)
class Manifest:
    """Alles, was der Main über ein Modul wissen muss."""

    id: str
    version: str
    datum: str
    schnittstelle: str
    reihe: int = 100
    einbindung: str = "untereintrag"
    mehrfach: bool = False
    ziel: Zielangabe | None = None
    zwei_messungen: bool = False  # manche Werte gibt es erst ab der zweiten Abfrage
    adresse: str | None = None  # unter der die Dateien in www/ zu haben sind
    ressourcen: tuple[str, ...] = ()
    speicher: tuple[str, ...] = ()
    nicht_aufzeichnen: tuple[str, ...] = ()
    werte: tuple[Wert, ...] = ()
    einstellungen: tuple[Einstellung, ...] = ()
    aktionen: tuple[str, ...] = ()
    abhaengigkeiten: Mapping[str, Abhaengigkeit] = field(default_factory=dict)

    @classmethod
    def lesen(cls, roh: Any) -> Manifest:
        """Aus dem Inhalt von modul.json. vol.Invalid oder ValueError, wenn etwas fehlt."""
        d = _MANIFEST(roh)
        d = {k: tuple(v) if isinstance(v, list) else v for k, v in d.items()}
        for feld, art in (("werte", Wert), ("einstellungen", Einstellung)):
            d[feld] = tuple(
                art(**{k: tuple(v) if isinstance(v, list) else v for k, v in x.items()})
                for x in d.get(feld, ())
            )
            if len({x.key for x in d[feld]}) < len(d[feld]):
                raise ValueError(f"{feld}: ein key steht doppelt")
        for wert in d["werte"]:
            erlaubt = _KLASSEN_BINAER if wert.binaer else _KLASSEN
            if wert.klasse and wert.klasse not in erlaubt:
                raise ValueError(f"{wert.key}: klasse {wert.klasse} geht hier nicht")
        for einstellung in d["einstellungen"]:
            einstellung.pruefen(einstellung.vorgabe)
        if d.get("einbindung") == "einstellung" and (d["werte"] or "ziel" in d):
            raise ValueError("einbindung: als Einstellung nur ohne werte und ziel")
        if d.get("mehrfach") and "ziel" not in d:
            raise ValueError("mehrfach: nur mit ziel")
        if "ziel" in d:
            d["ziel"] = Zielangabe(**d["ziel"])
        d["abhaengigkeiten"] = {
            k: Abhaengigkeit(
                **{a: tuple(b) if isinstance(b, list) else b for a, b in v.items()}
            )
            for k, v in d.get("abhaengigkeiten", {}).items()
        }
        return cls(**d)

    def wert(self, key: str) -> Wert | None:
        return next((w for w in self.werte if w.key == key), None)

    def kennung(self, ziel: str | None) -> str:
        """Eindeutig unter allem, was angedockt ist. Zwei Module dürfen dasselbe Ziel haben."""
        if not self.ziel:
            return self.id
        return ziel if self.ziel.kennung_ohne_modul else f"{self.id}:{ziel}"


def nummer(version: str) -> tuple[int, ...]:
    """„0.4.10“ -> (0, 4, 10), damit 10 größer ist als 9."""
    return tuple(int(x) for x in version.split("."))


def passt(gebraucht: str, vorhanden: str = SCHNITTSTELLE) -> bool:
    """Vorn dieselbe Zahl, hinten höchstens die vorhandene."""
    (vorn, hinten), (hier_vorn, hier_hinten) = nummer(gebraucht), nummer(vorhanden)
    return vorn == hier_vorn and hinten <= hier_hinten


# --- Was in texte.json steht -------------------------------------------------

_SAETZE = {str: str}
_TEXTE = vol.Schema(
    {
        str: {
            vol.Required("name"): str,
            **dict.fromkeys(("modul", "hinzufuegen", "ziel", "hinweis"), str),
            **dict.fromkeys(
                ("fehler", "werte", "namen", "aktionen", "ereignisse"), _SAETZE
            ),
            **dict.fromkeys(("texte", "pruefpunkte"), _SAETZE),
            "attribute": {str: _SAETZE},
            "einstellungen": {str: {"name": str, "hilfe": str, "optionen": _SAETZE}},
        }
    }
)


# --- Ein gefundenes Modul ----------------------------------------------------


@dataclass
class Art:
    """Ein Modul, wie es auf der Platte liegt. Angedockt wird es als Platz (verwaltung.py)."""

    id: str
    ordner: Path
    paket: str
    erweiterung: bool
    roh: str = ""  # modul.json im Wortlaut
    manifest: Manifest | None = None
    texte: dict[str, Any] = field(default_factory=dict)
    pruefsumme: str = ""
    problem: Grund | None = None  # warum es sich nicht benutzen lässt
    stufe: int = 0  # so viele Module müssen vor ihm abgefragt sein
    klasse: type[Modul] | None = None  # erst da, wenn es jemand braucht

    @property
    def herkunft(self) -> str:
        """Ordner der Integration, die das Modul mitbringt."""
        return self.ordner.parent.name if self.erweiterung else SYSTEMPULS.name

    def text(self, sprache: str) -> dict[str, Any]:
        """Eigene Texte in dieser Sprache, sonst auf Englisch, sonst, was da ist."""
        for wahl in (sprache, sprache.split("-")[0], "en", *self.texte):
            if isinstance(text := self.texte.get(wahl), dict):
                return text
        return {}

    def name(self, sprache: str) -> str:
        return str(self.text(sprache).get("name") or self.id)


def pruefsumme(ordner: Path) -> str:
    """Fingerabdruck aller Dateien. __pycache__ legt Python selbst an, das zählt nicht."""
    h = hashlib.sha256()
    for datei in sorted(ordner.rglob("*")):
        if datei.is_file() and "__pycache__" not in datei.parts:
            h.update(f"{datei.relative_to(ordner).as_posix()}\0".encode())
            h.update(hashlib.sha256(datei.read_bytes()).digest())
    return h.hexdigest()


def _texte_pruefen(manifest: Manifest, texte: Any) -> None:
    """vol.Invalid oder ValueError, wenn sich die Texte nicht benutzen lassen."""
    if not texte:
        raise ValueError("texte.json: keine Sprache")
    for sprache, text in _TEXTE(texte).items():
        for wert in manifest.werte:
            name = text.get("namen", text.get("werte", {})).get(wert.key, "")
            felder = {f for _, f, _, _ in Formatter().parse(name) if f is not None}
            if wert.je and felder - {wert.je}:
                raise ValueError(f"texte.json: {sprache}, {wert.key}: {name}")


def _lesen(datei: Path, erweiterung: bool) -> Art:
    """Ein Modul von der Platte lesen, ohne seinen Programmcode auszuführen."""
    ordner = datei.parent
    traeger = ordner.parent.name
    paket = f"{PAKET}.module.{ordner.name}"
    if erweiterung:
        paket = f"{ERWEITERUNGSPAKET}.{traeger.replace('.', '_')}"
    art = Art(traeger if erweiterung else ordner.name, ordner, paket, erweiterung)
    try:
        art.roh = datei.read_text("utf-8")
        art.manifest = Manifest.lesen(json.loads(art.roh))
        art.id = art.manifest.id
        art.texte = json.loads((ordner / "texte.json").read_text("utf-8"))
        _texte_pruefen(art.manifest, art.texte)
        if erweiterung:
            art.pruefsumme = pruefsumme(ordner)
            if funde := verstoesse(ordner, paket):
                art.problem = Grund("vertrag", ("; ".join(funde[:3]),))
            if art.manifest.einbindung != "untereintrag":
                raise ValueError("einbindung: eine Erweiterung wird immer angedockt")
        if not passt(art.manifest.schnittstelle):
            art.problem = Grund(
                "schnittstelle", (art.manifest.schnittstelle, SCHNITTSTELLE)
            )
    except Exception as fehler:  # noqa: BLE001 - trifft sonst alle anderen Module
        art.problem = Grund("manifest", (f"{fehler}"[:200] or repr(fehler),))
    return art


def _abhaengigkeiten_pruefen(arten: dict[str, Art]) -> None:
    """Versionen vergleichen, Kreise finden und festlegen, wer vor wem drankommt."""
    wege: dict[str, set[str]] = {}
    for art in arten.values():
        if art.problem or not art.manifest:
            continue
        for name, braucht in art.manifest.abhaengigkeiten.items():
            anderes = arten.get(name)
            if not anderes or not anderes.manifest:
                continue  # fehlt; ob das ein Problem ist, zeigt sich beim Andocken
            if braucht.pflicht and nummer(anderes.manifest.version) < nummer(
                braucht.ab
            ):
                art.problem = Grund(
                    "abhaengigkeit_alt", (name, braucht.ab, anderes.manifest.version)
                )
        wege[art.id] = {n for n in art.manifest.abhaengigkeiten if n in arten}
    while True:
        try:
            reihe = list(TopologicalSorter(wege).static_order())
            break
        except CycleError as fehler:
            kreis = fehler.args[1]
            for name in set(kreis):
                arten[name].problem = Grund("kreis", (" → ".join(kreis),))
                wege.pop(name, None)
            wege = {k: v - set(kreis) for k, v in wege.items()}
    for name in reihe:
        if wege.get(name):
            arten[name].stufe = 1 + max(arten[n].stufe for n in wege[name])


def mitgelieferte() -> list[Art]:
    """Module aus module/, in ihrer Reihenfolge. Blockiert."""
    alle = [_lesen(d, False) for d in sorted(MITGELIEFERT.glob("*/modul.json"))]
    return sorted(alle, key=lambda a: a.manifest.reihe if a.manifest else 999)


def suchen() -> dict[str, Art]:
    """Alle Module, die es auf der Platte gibt. Blockiert."""
    funde = mitgelieferte()
    funde += [
        _lesen(d, True)
        for d in sorted(ERWEITERUNGEN.glob(f"*/{UNTERORDNER}/modul.json"))
        if d.parent.parent != SYSTEMPULS
    ]
    arten: dict[str, Art] = {}
    schluessel: dict[str, str] = {}
    for art in funde:
        if art.id in arten:
            # Mitgelieferte stehen vorn, eine Erweiterung kann also keins davon ersetzen
            art.problem = Grund("doppelt", (art.id, arten[art.id].herkunft))
            art.id = f"{art.id}@{art.herkunft}"
        elif art.manifest and not art.problem:
            for key in _eigene_schluessel(art.manifest):
                if schluessel.setdefault(key, art.id) != art.id:
                    art.problem = Grund("schluessel", (key, schluessel[key]))
        arten[art.id] = art
    _abhaengigkeiten_pruefen(arten)
    return arten


def _eigene_schluessel(manifest: Manifest) -> list[str]:
    """Was in der Speicherdatei und in den Optionen nur einem Modul gehören darf."""
    optionen = manifest.einstellungen if manifest.einbindung == "einstellung" else ()
    return [f"speicher.{k}" for k in manifest.speicher] + [
        f"optionen.{e.key}" for e in optionen
    ]


# --- Programmcode laden ------------------------------------------------------


def _importieren(art: Art) -> type[Modul]:
    """Blockiert und gehört in den Import-Faden von Home Assistant."""
    if (art.ordner / "modul.json").read_text("utf-8") != art.roh:
        # Ein Update liegt schon da, Home Assistant wurde aber noch nicht neu gestartet
        raise ModulFehler("neustart_noetig")
    if art.erweiterung and pruefsumme(art.ordner) != art.pruefsumme:
        raise ModulFehler("geaendert")
    try:
        if art.erweiterung:
            _paket_anlegen(art)
        klasse = getattr(importlib.import_module(f"{art.paket}.modul"), "MODUL", None)
    except (Exception, SystemExit) as fehler:
        _LOGGER.exception("Modul %s lässt sich nicht laden", art.id)
        text = f"{type(fehler).__name__}: {fehler}"
        raise ModulFehler("laden", text[:200]) from fehler
    if not isinstance(klasse, type) or not issubclass(klasse, Modul):
        raise ModulFehler("laden", "modul.py: MODUL = <Klasse> fehlt")
    return klasse


def _paket_anlegen(art: Art) -> None:
    """Den Ordner einer Erweiterung als eigenes Paket bekannt machen."""
    if art.paket in sys.modules:
        return
    _bytecode_loeschen(art)  # gehört nicht zur Prüfsumme und liefe sonst ungeprüft
    oben = sys.modules.setdefault(ERWEITERUNGSPAKET, ModuleType(ERWEITERUNGSPAKET))
    oben.__path__ = []
    anfang = art.ordner / "__init__.py"
    paket = ModuleType(art.paket)
    paket.__path__ = [str(art.ordner)]
    sys.modules[art.paket] = paket
    if anfang.exists():
        spec = spec_from_file_location(
            art.paket, anfang, submodule_search_locations=[str(art.ordner)]
        )
        assert spec and spec.loader
        paket.__spec__, paket.__file__ = spec, str(anfang)
        try:
            spec.loader.exec_module(paket)
        except BaseException:
            del sys.modules[art.paket]
            raise


def _bytecode_loeschen(art: Art) -> None:
    for ordner in list(art.ordner.rglob("__pycache__")):
        shutil.rmtree(ordner, ignore_errors=True)
    importlib.invalidate_caches()


def _vergessen(art: Art) -> dict[str, Any]:
    """Den geladenen Programmcode eines Moduls aus Python entfernen. Gibt ihn zurück."""
    alt = {
        name: sys.modules.pop(name)
        for name in list(sys.modules)
        if name == art.paket or name.startswith(f"{art.paket}.")
    }
    # Python erkennt eine geänderte Datei nur an Zeit und Größe. Stimmt beides zufällig
    # überein, liefe die alte Fassung weiter
    _bytecode_loeschen(art)
    return alt


class Verzeichnis:
    """Alle bekannten Module. Eins je Home Assistant, es übersteht das Neuladen."""

    def __init__(self, hass: HomeAssistant, arten: dict[str, Art]) -> None:
        self._hass = hass
        self.arten = arten
        self._fragen: dict[tuple[str, ...], asyncio.Task[Any]] = {}

    @classmethod
    async def anlegen(cls, hass: HomeAssistant) -> Verzeichnis:
        return cls(hass, await hass.async_add_executor_job(suchen))

    async def nachsehen(self) -> None:
        """Noch einmal suchen, etwa weil gerade eine Erweiterung installiert wurde.

        Mitgelieferte Module bleiben dabei, wie sie sind: Sie gehören zu dem Programmcode,
        der gerade läuft. Ein Update von Systempuls gilt erst nach einem Neustart.
        """
        neu = await self._hass.async_add_executor_job(suchen)
        for name, art in list(neu.items()):
            alt = self.arten.get(name)
            gleich = alt and (alt.pruefsumme, alt.ordner) == (
                art.pruefsumme,
                art.ordner,
            )
            if alt and (gleich or not art.erweiterung):
                alt.problem, alt.stufe = art.problem, art.stufe
                neu[name] = alt
        self.arten = neu

    async def klasse(
        self, art: Art, freigaben: Mapping[str, str] | None = None
    ) -> type[Modul]:
        """Der Programmcode eines Moduls. ModulFehler, wenn er sich nicht laden lässt.

        Nur hier und in ersetzen() wird Programmcode geladen, und das nie ungefragt: Von
        einer Erweiterung läuft nur, was der Nutzer in genau dieser Fassung zugelassen hat.
        """
        if art.problem:
            raise ModulFehler(art.problem.code, *art.problem.werte)
        if art.erweiterung and (freigaben or {}).get(art.id) != art.pruefsumme:
            raise ModulFehler("freigabe", art.herkunft, art.pruefsumme)
        if art.klasse is None:
            art.klasse = await self._hass.async_add_import_executor_job(
                _importieren, art
            )
        return art.klasse

    async def fragen(
        self, art: Art, freigaben: Mapping[str, str] | None, was: str, *angaben: Any
    ) -> Any:
        """Etwas wissen wollen, ohne dass das Modul läuft: ziele(), kann() und so weiter.

        Das kann blockieren und hängen. Fragt inzwischen noch jemand dasselbe, warten beide
        auf dieselbe Antwort. TimeoutError, wenn sie nicht kommt.
        """
        klasse = await self.klasse(art, freigaben)
        ort = (art.id, was, *map(str, angaben))
        frage = self._fragen.get(ort)
        if frage is None or frage.done():
            frage = self._fragen[ort] = self._hass.async_create_background_task(
                im_faden(self._hass, ort, getattr(klasse, was), *angaben),
                f"{DOMAIN} {art.id}: {was}",
            )
        async with asyncio.timeout(NACHFRAGEN):
            return await asyncio.shield(frage)

    async def ersetzen(self, art: Art) -> type[Modul]:
        """Neue Fassung einer Erweiterung laden, ohne Home Assistant neu zu starten.

        Das geht nur, weil niemand außer dem Main etwas von einem Modul in der Hand hat und
        der es vorher gestoppt hat. Misslingt es, ist danach wieder die alte da.
        """

        def tauschen() -> type[Modul]:
            alt = _vergessen(art)
            try:
                return _importieren(art)
            except BaseException:
                _vergessen(art)
                sys.modules.update(alt)
                raise

        if art.problem:
            raise ModulFehler(art.problem.code, *art.problem.werte)
        art.klasse = await self._hass.async_add_import_executor_job(tauschen)
        return art.klasse


def platzhalter(name: str) -> Art:
    """Für ein angedocktes Modul, das es nicht mehr gibt."""
    return replace(
        Art(name, Path(name), "", True), problem=Grund("fehlt", (name,)), roh=""
    )
