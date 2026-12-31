"""Der Vertrag zwischen Main und Modulen.

Ein Modul ist ein Ordner mit drei Dateien: modul.json (was es ist und kann), texte.json (wie
es heißt) und modul.py mit einer Klasse, die von Modul erbt und dort als MODUL steht.

Es importiert nur aus diesem Paket und aus der Standardbibliothek. Alles andere bekommt es
über self.main (siehe Umgebung). Kein Modul kennt ein anderes, keins fasst Home Assistant
selbst an. So lässt sich jedes für sich prüfen, ändern und weglassen.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar

from . import linux
from .ansicht import Element
from .frist import mit_frist

# Haupt- und Nebenversion. Kommt etwas dazu, steigt die hintere Zahl, und ältere Module
# laufen weiter. Ändert sich etwas Vorhandenes, steigt die vordere, und sie laufen nicht mehr
SCHNITTSTELLE = "1.0"

# Damit scheitert eine Messung im normalen Betrieb: Datei weg, Zeile defekt, Wert fehlt
MESSFEHLER = (OSError, ValueError, LookupError, ArithmeticError)


class Haengt(Exception):
    """Ein Zugriff von früher ist noch nicht zurück. Ein zweiter hinge genauso."""


class NichtErreichbar(Exception):
    """Den Dienst gibt es gerade nicht, oder sein Modul hat nicht rechtzeitig geantwortet."""


@dataclass(frozen=True, kw_only=True)
class Ziel:
    """Woran sich ein Modul andocken lässt: ein Laufwerk, ein Anschluss, ein Fühler."""

    name: str  # steht im Titel des Moduls
    anzeige: str | None = None  # steht in der Auswahl, wenn dort mehr stehen soll
    messwert: float | None = None  # kommt in der Auswahl in Klammern dahinter
    einheit: str | None = None  # des Messwerts; angezeigt wird die der Anlage
    rang: int = 0  # vorgeschlagen wird das kleinste, bei gleichen das erste
    auch: frozenset[str] = frozenset()  # unter diesen Kennungen kennt man es auch noch
    versteckt: bool = False  # nur anbieten, wenn es schon angedockt ist
    werte: frozenset[str] | None = None  # was es liefert, falls das schon bekannt ist


@dataclass(frozen=True)
class Daten:
    """Was ein Modul nach einer Abfrage weitergibt.

    Attribute je Wert. Heißt eines wie ein Wert des Moduls, muss es hier nicht stehen, der
    Main nimmt dann diesen.
    """

    werte: Mapping[str, Any]
    attribute: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)


@dataclass(frozen=True)
class Lieferung:
    """Was ein anderes Modul gerade gemessen hat. Ohne Werte: Es liefert im Moment nichts."""

    von: str  # ID des Moduls
    ziel: str | None  # bei mehrfach angedockten, welches
    werte: Mapping[str, Any]


@dataclass(frozen=True)
class Pruefpunkt:
    """Ein Ergebnis des Selbsttests."""

    name: str
    gut: bool
    text: str = ""


class Umgebung:
    """Was der Main einem Modul anbietet. Nur das hier benutzt ein Modul von ihm.

    Alles, was ein Modul hierüber anlegt, räumt der Main beim Stoppen selbst wieder weg.
    lesen() läuft in einem eigenen Faden, von dort gehen nur stoerung(), text() und
    ortszeit().
    """

    modul: str = ""  # eigene ID
    sprache: str = "en"  # Sprache von Home Assistant
    intervall: float = 30.0  # Sekunden zwischen zwei Abfragen
    angehakt: frozenset[str] = frozenset()  # Werte, die der Nutzer haben will
    gespeichert: Mapping[str, Any] = {}  # was das Modul zuletzt gesichert hat

    # --- Arbeiten

    async def im_faden[T](self, lies: Callable[..., T], *args: Any) -> T:
        """Etwas Blockierendes in einem eigenen Faden erledigen.

        Haengt kommt zurück, wenn von früher noch einer feststeckt. Dann nichts tun, der
        Main meldet das und versucht es weiter.
        """
        raise NotImplementedError

    def regelmaessig(
        self, sekunden: float, tun: Callable[[], Awaitable[None] | None]
    ) -> None:
        """Alle paar Sekunden etwas tun. Dauert es länger als der Abstand, fällt einer aus."""
        raise NotImplementedError

    def spaeter(
        self, sekunden: float, tun: Callable[[], Awaitable[None] | None]
    ) -> None:
        """Einmal in ein paar Sekunden."""
        raise NotImplementedError

    def sitzung(self) -> Any:
        """Die gemeinsame HTTP-Verbindung (aiohttp) für Module, die ein Gerät im Netz fragen."""
        raise NotImplementedError

    # --- Merken

    def sichern(self, inhalt: Callable[[], dict[str, Any]], nach: float = 300) -> None:
        """Den Stand bald speichern. Ein schon laufender Auftrag wird nicht verschoben."""
        raise NotImplementedError

    async def sofort_sichern(self, inhalt: dict[str, Any]) -> None:
        raise NotImplementedError

    def unbrauchbar(self) -> None:
        """Vom Gespeicherten war etwas nicht zu lesen. Der Main hebt den alten Inhalt auf."""
        raise NotImplementedError

    # --- Melden

    def stoerung(self, was: str, grund: Exception | str | None) -> None:
        """Beginn (mit Grund) und Ende (None) eines Lesefehlers. Steht je einmal im Log."""
        raise NotImplementedError

    def ereignis_melden(self, name: str, **daten: Any) -> None:
        """Es ist etwas passiert. Steht im Protokoll und geht an Module, die es hören wollen."""
        raise NotImplementedError

    # --- Andere Module, immer nur über den Main

    def dienst_anbieten(self, name: str, tun: Callable[..., Awaitable[Any]]) -> None:
        """Eine Funktion, die andere Module rufen dürfen."""
        raise NotImplementedError

    async def dienst_rufen(
        self, modul: str, name: str, *, ziel: str | None = None, **angaben: Any
    ) -> Any:
        """Die Funktion eines anderen Moduls rufen. NichtErreichbar, wenn das nicht geht.

        Es muss in modul.json unter „abhaengigkeiten“ stehen. ziel sagt bei einem mehrfach
        angedockten Modul, welches gemeint ist.
        """
        raise NotImplementedError

    # --- Texte, Zeit und Oberfläche

    def text(self, schluessel: str, **werte: Any) -> str:
        """Eigener Text aus texte.json, Abschnitt „texte“, in der Sprache der Anlage."""
        raise NotImplementedError

    def ortszeit(self, zeitstempel: float) -> datetime:
        raise NotImplementedError

    async def dateien_ausliefern(self) -> str:
        """Den eigenen Ordner www/ für den Browser freigeben. Gibt die Adresse zurück."""
        raise NotImplementedError

    def skript_laden(self, adresse: str) -> None:
        """Ein JavaScript-Modul auf jeder Seite laden, etwa für eine eigene Karte."""
        raise NotImplementedError

    def seite_anmelden(
        self,
        pfad: str,
        element: str,
        adresse: str,
        *,
        titel: str | None = None,
        symbol: str | None = None,
        angaben: Mapping[str, Any] | None = None,
    ) -> None:
        """Eine eigene Seite, mit Titel auch in der Seitenleiste."""
        raise NotImplementedError


class Probe(Umgebung):
    """Umgebung für eine einzelne Messung ohne Main: Dialoge, Selbsttest, einfache Tests."""

    def stoerung(self, was: str, grund: Exception | str | None) -> None:
        pass

    def ortszeit(self, zeitstempel: float) -> datetime:
        return datetime.fromtimestamp(zeitstempel, UTC).astimezone()


class Modul:
    """Basis jedes Moduls.

    Für jedes angedockte Modul legt der Main bei jedem Start ein neues Objekt an. Ein altes
    benutzt er nie wieder. Alles hier hat eine brauchbare Vorgabe, ein Modul schreibt nur,
    was es anders braucht. Meistens ist das nur lesen().
    """

    # Braucht ein Modul andere Wartezeiten, stehen sie hier (Sekunden)
    ZEITLIMIT_ABFRAGE: ClassVar[float] = 5
    ZEITLIMIT_START: ClassVar[float] = 30

    def __init__(
        self,
        main: Umgebung,
        ziel: str | None = None,
        einstellungen: Mapping[str, Any] | None = None,
    ) -> None:
        """initialisieren: nur merken, nichts anfangen. Das kommt in starten()."""
        self.main = main
        self.ziel = ziel
        self.einstellungen = einstellungen or {}

    # --- Einrichten. Blockiert, der Main ruft es in einem eigenen Faden

    @classmethod
    def ziele(cls) -> dict[str, Ziel]:
        """Kennung -> Ziel, das wichtigste vorn. Nur für Module, die eins brauchen."""
        return {}

    @classmethod
    def zielname(cls, ziel: str) -> str:
        """So heißt ein Ziel, auch wenn es gerade nicht da ist."""
        return ziel

    @classmethod
    def kann(cls, ziel: str | None = None) -> set[str]:
        """Welche Werte es hier wirklich gibt. Vorgabe: einmal messen und nachsehen."""

        def messen() -> set[str]:
            try:
                werte = cls(Probe(), ziel).lesen()
            except MESSFEHLER:
                return set()
            return {key for key, wert in werte.items() if wert is not None}

        return mit_frist((linux.WURZEL, cls.__module__, ziel), messen, set())

    @classmethod
    def ziele_umziehen(cls, ziele: set[str]) -> dict[str, str]:
        """Kennungen von früher -> die von heute, falls sich ihr Aufbau geändert hat."""
        return {}

    @classmethod
    def teile(cls, wert: str) -> set[int]:
        """Bei einem Wert je Teil (je Kern): welche Teile es gibt. Leer: unbekannt."""
        return set()

    # --- Lebenslauf

    async def starten(self) -> None:
        """Gespeichertes übernehmen, Takte anlegen. Scheitert es, versucht es der Main neu."""

    async def stoppen(self) -> None:
        """Letzten Stand sichern. Takte und Aufgaben beendet der Main."""

    async def konfigurieren(self, einstellungen: Mapping[str, Any]) -> bool:
        """Geänderte Einstellungen im Betrieb übernehmen. False: bitte neu starten."""
        return False

    async def entfernen(self) -> None:
        """Das Modul wird abgedockt. Gespeichertes löscht der Main."""

    # --- Daten

    def lesen(self) -> dict[str, Any]:
        """Messen. Blockiert und läuft in einem eigenen Faden. None heißt: kein Messwert."""
        return {}

    async def daten_abfragen(self) -> dict[str, Any]:
        """Eine Abfrage. Wer ein Gerät im Netz fragt, schreibt das hier statt in lesen()."""
        return await self.main.im_faden(self.lesen)

    def daten_bereitstellen(self, gemessen: dict[str, Any] | None) -> Daten:
        """Aus der Messung und Gemerktem machen, was angezeigt wird. Darf nicht blockieren.

        None: Die Abfrage ist gescheitert oder hängt. Gemerktes darf trotzdem dastehen.
        """
        return Daten(gemessen or {})

    async def daten_empfangen(self, lieferung: Lieferung) -> None:
        """Neue Werte eines Moduls, von dem laut modul.json welche gebraucht werden."""

    async def ereignis_empfangen(
        self, von: str, name: str, daten: Mapping[str, Any]
    ) -> None:
        """Ein Ereignis, das laut modul.json gehört werden soll."""

    # --- Auskunft

    def status_abfragen(self) -> str | None:
        """None: alles gut. Sonst in einem Satz, was gerade nur eingeschränkt geht."""
        return None

    async def selbsttest(self) -> list[Pruefpunkt]:
        """Geht alles, was das Modul braucht? Ändert nichts. Vorgabe: einmal frisch messen."""
        kann = await self.main.im_faden(self.kann, self.ziel)
        fehlt = sorted(self.main.angehakt - kann)
        return [Pruefpunkt("messung", not fehlt, ", ".join(fehlt))]

    def diagnose(self) -> dict[str, Any]:
        """Für die Fehlersuche. Nichts Persönliches, nur einfache Werte.

        Läuft wie lesen() in einem eigenen Faden und darf auch noch einmal nachsehen.
        """
        return {}

    def ansicht(self) -> list[Element]:
        """Was die Verwaltungsseite außer den Messwerten zeigen soll. Darf nicht blockieren."""
        return []

    async def aktion(self, name: str) -> str | None:
        """Ein Knopf aus modul.json wurde gedrückt. Gibt auf Wunsch eine Antwort zurück."""
        return None
