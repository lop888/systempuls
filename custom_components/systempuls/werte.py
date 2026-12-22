"""Katalog: welche Module es gibt und welche Werte jedes Modul kann.

Ein neuer Wert braucht einen Eintrag hier, die Berechnung in quelle.py
und die Namen in translations/.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import (
    PERCENTAGE,
    UnitOfDataRate,
    UnitOfFrequency,
    UnitOfInformation,
    UnitOfTemperature,
    UnitOfTime,
)


@dataclass(frozen=True, kw_only=True)
class Wert:
    """Ein einzeln wählbarer Wert."""

    key: str
    standard: bool = True
    icon: str | None = None
    einheit: str | None = None
    anzeige_einheit: str | None = None
    klasse: SensorDeviceClass | None = None
    verlauf: bool = True  # False: keine Langzeitstatistik (feste Werte)
    stellen: int | None = None
    je_kern: bool = False
    binaer: bool = False
    zaehler: bool = False  # läuft hoch und beginnt nach einem Neustart bei 0


@dataclass(frozen=True, kw_only=True)
class Modul:
    """Ein Modul, das als Untereintrag angedockt wird."""

    key: str
    titel: str
    titel_en: str
    mehrfach: bool = False
    ziel: bool = False  # je Untereintrag ein Laufwerk oder Anschluss
    werte: tuple[Wert, ...] = field(default_factory=tuple)


def _menge(key: str, icon: str = "mdi:memory", **kw) -> Wert:
    return Wert(
        key=key,
        icon=icon,
        einheit=UnitOfInformation.MEBIBYTES,
        anzeige_einheit=UnitOfInformation.GIBIBYTES,
        klasse=SensorDeviceClass.DATA_SIZE,
        stellen=2,
        **kw,
    )


def _prozent(key: str, icon: str = "mdi:memory", stellen: int = 1, **kw) -> Wert:
    return Wert(key=key, icon=icon, einheit=PERCENTAGE, stellen=stellen, **kw)


def _rate(key: str, icon: str, einheit: str, **kw) -> Wert:
    return Wert(
        key=key,
        icon=icon,
        einheit=einheit,
        klasse=SensorDeviceClass.DATA_RATE,
        stellen=2,
        **kw,
    )


def _grad(key: str, icon: str, **kw) -> Wert:
    return Wert(
        key=key,
        icon=icon,
        einheit=UnitOfTemperature.CELSIUS,
        klasse=SensorDeviceClass.TEMPERATURE,
        stellen=1,
        **kw,
    )


MODULE: dict[str, Modul] = {
    m.key: m
    for m in (
        Modul(
            key="ram",
            titel="RAM",
            titel_en="RAM",
            werte=(
                _menge("gesamt", verlauf=False),
                _menge("belegt"),
                _prozent("belegt_prozent"),
                _menge("verfuegbar"),
                _prozent("verfuegbar_prozent"),
                _menge("frei", standard=False),
                _prozent("frei_prozent", standard=False),
                _menge("swap_gesamt", standard=False, verlauf=False),
                _menge("swap_belegt", standard=False),
                _prozent("swap_belegt_prozent", standard=False),
            ),
        ),
        Modul(
            key="cpu",
            titel="CPU",
            titel_en="CPU",
            werte=(
                _prozent("auslastung", "mdi:cpu-64-bit"),
                _prozent(
                    "auslastung_kern", "mdi:cpu-64-bit", standard=False, je_kern=True
                ),
                Wert(key="load_1", icon="mdi:gauge", stellen=2),
                Wert(key="load_5", icon="mdi:gauge", stellen=2, standard=False),
                Wert(key="load_15", icon="mdi:gauge", stellen=2, standard=False),
                _prozent("load_prozent", "mdi:gauge", standard=False),
                Wert(key="kerne", icon="mdi:chip", verlauf=False),
                Wert(
                    key="takt",
                    icon="mdi:sine-wave",
                    einheit=UnitOfFrequency.MEGAHERTZ,
                    klasse=SensorDeviceClass.FREQUENCY,
                    stellen=0,
                    standard=False,
                ),
            ),
        ),
        Modul(
            key="temperatur",
            titel="Temperatur",
            titel_en="Temperature",
            mehrfach=True,
            werte=(
                _grad("aktuell", "mdi:thermometer"),
                _grad("max_7_tage", "mdi:thermometer-chevron-up"),
                _grad("min_7_tage", "mdi:thermometer-chevron-down"),
            ),
        ),
        Modul(
            key="datentraeger",
            titel="Datenträger",
            titel_en="Disk",
            mehrfach=True,
            ziel=True,
            werte=(
                _menge("gesamt", "mdi:harddisk", verlauf=False),
                _menge("belegt", "mdi:harddisk"),
                _prozent("belegt_prozent", "mdi:harddisk"),
                _menge("frei", "mdi:harddisk"),
                _prozent("frei_prozent", "mdi:harddisk"),
                _rate(
                    "lesen",
                    "mdi:tray-arrow-up",
                    UnitOfDataRate.MEBIBYTES_PER_SECOND,
                    standard=False,
                ),
                _rate(
                    "schreiben",
                    "mdi:tray-arrow-down",
                    UnitOfDataRate.MEBIBYTES_PER_SECOND,
                    standard=False,
                ),
                _menge(
                    "gelesen_gesamt", "mdi:tray-arrow-up", standard=False, zaehler=True
                ),
                _menge(
                    "geschrieben_gesamt",
                    "mdi:tray-arrow-down",
                    standard=False,
                    zaehler=True,
                ),
                _prozent("auslastung", "mdi:gauge", standard=False),
            ),
        ),
        Modul(
            key="netzwerk",
            titel="Netzwerk",
            titel_en="Network",
            mehrfach=True,
            ziel=True,
            werte=(
                _rate(
                    "empfangen",
                    "mdi:download-network",
                    UnitOfDataRate.MEGABITS_PER_SECOND,
                ),
                _rate(
                    "senden", "mdi:upload-network", UnitOfDataRate.MEGABITS_PER_SECOND
                ),
                _menge("empfangen_gesamt", "mdi:download-network", zaehler=True),
                _menge("gesendet_gesamt", "mdi:upload-network", zaehler=True),
                Wert(
                    key="link",
                    icon="mdi:ethernet",
                    einheit=UnitOfDataRate.MEGABITS_PER_SECOND,
                    klasse=SensorDeviceClass.DATA_RATE,
                    stellen=0,
                    verlauf=False,
                    standard=False,
                ),
                _prozent(
                    "empfangen_prozent", "mdi:download-network", 2, standard=False
                ),
                _prozent("senden_prozent", "mdi:upload-network", 2, standard=False),
            ),
        ),
        Modul(
            key="laufzeit",
            titel="Laufzeit",
            titel_en="Uptime",
            werte=(
                Wert(
                    key="rechner_start",
                    icon="mdi:power",
                    klasse=SensorDeviceClass.TIMESTAMP,
                    verlauf=False,
                ),
                Wert(
                    key="ha_start",
                    icon="mdi:home-assistant",
                    klasse=SensorDeviceClass.TIMESTAMP,
                    verlauf=False,
                ),
                Wert(
                    key="rechner_laufzeit",
                    icon="mdi:timer-outline",
                    einheit=UnitOfTime.HOURS,
                    anzeige_einheit=UnitOfTime.DAYS,
                    klasse=SensorDeviceClass.DURATION,
                    stellen=2,
                    standard=False,
                ),
                Wert(
                    key="ha_laufzeit",
                    icon="mdi:timer-outline",
                    einheit=UnitOfTime.HOURS,
                    anzeige_einheit=UnitOfTime.DAYS,
                    klasse=SensorDeviceClass.DURATION,
                    stellen=2,
                    standard=False,
                ),
                Wert(key="unsauber_beendet", binaer=True),
            ),
        ),
    )
}
