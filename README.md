# Systempuls

Home-Assistant-Integration für die Lebenszeichen des Rechners, auf dem Home Assistant läuft:
**RAM, CPU, Temperatur, Datenträger, Netzwerk und Laufzeit** – fertig gerechnet, als Zahl und in
Prozent. Jeder Bereich ist ein Modul zum Andocken. In jedem Modul legt man per Haken fest, welche
Werte es überhaupt als Entität gibt.

> **Status: frühe Version (0.2.x).** Erprobt auf einem Intel-Rechner mit Home Assistant OS und in
> einer virtuellen Maschine. Anderes, zum Beispiel AMD oder Raspberry Pi, ist bisher nur mit
> nachgestellter Hardware getestet. Rückmeldungen gern als
> [Issue](https://github.com/lop888/systempuls/issues).

*English summary: see [below](#english-summary).*

![Systempuls auf der Integrationsseite](images/module.png)

## Was es kann

- **Module wie Geräte:** einzeln hinzufügen und wieder entfernen. Temperatur, Datenträger und
  Netzwerk gehen auch mehrfach, zum Beispiel für CPU und NVMe.
- **Jeder Wert einzeln wählbar:** Haken setzen legt die Entität an, Haken entfernen löscht sie.
- **Nichts nachrechnen:** Mengen in GiB und in Prozent, Netzwerk in Mbit/s, als Gesamtzähler und in
  Prozent der Linkgeschwindigkeit.
- **Temperatur mit Gedächtnis:** höchster und niedrigster Wert der letzten 7 Tage mit Zeitpunkt,
  auch über Neustarts hinweg und ohne Datenbankabfrage. Bei der CPU zählen auch kurze Spitzen.
- **Unsauber beendet:** meldet nach dem Start, wenn Home Assistant vorher abgestürzt ist oder der
  Strom weg war.
- **Nur, was da ist:** Was die Hardware nicht liefert, wird nicht angeboten. Fällt ein Wert aus,
  ist die Entität „nicht verfügbar“. Geschätzt wird nichts.
- **Sparsam:** eine Abfrage je Intervall für alle Module, dazwischen nur die CPU-Temperatur. Gelesen
  wird allein aus `/proc` und `/sys`. Keine Zusatzpakete, kein Zusatzdienst, keine Verbindung nach
  außen.

Viele Rohwerte liefert auch die eingebaute Integration
[Systemmonitor](https://www.home-assistant.io/integrations/systemmonitor/). Beide können
nebeneinander laufen.

## Module und Werte

**Fett** = beim Hinzufügen schon angehakt.

| Modul | Werte |
|---|---|
| **RAM** | **gesamt**, **belegt (GiB und %)**, **verfügbar (GiB und %)**, frei (GiB und %), Swap gesamt, Swap belegt (GiB und %) |
| **CPU** | **Auslastung**, Auslastung je Kern, **Load 1 min**, Load 5 min, Load 15 min, Load in Prozent der Kerne, **Kerne**, Takt |
| **Temperatur** (je Fühler) | **aktuell**, **Max 7 Tage**, **Min 7 Tage** |
| **Datenträger** (je Laufwerk) | **gesamt**, **belegt (GiB und %)**, **frei (GiB und %)**, Lesen und Schreiben (MiB/s), gelesen gesamt, geschrieben gesamt, Auslastung |
| **Netzwerk** (je Anschluss) | **Empfangen und Senden (Mbit/s)**, **empfangen gesamt**, **gesendet gesamt**, Linkgeschwindigkeit, Empfangen und Senden in Prozent davon |
| **Laufzeit** | **Rechner gestartet**, **HA gestartet**, **Unsauber beendet**, Laufzeit Rechner, Laufzeit HA |

- **RAM:** „Verfügbar“ ist der wichtige Wert. „Frei“ ist unter Linux fast immer niedrig, weil
  ungenutzter Speicher als Cache dient. „Belegt“ ist gesamt minus verfügbar.
- **Datenträger, Auslastung:** Anteil der Zeit, in der das Laufwerk beschäftigt war.
- **CPU-Temperatur:** Eine CPU springt unter Last in Sekunden um 15 °C und mehr. Ihre Fühler werden
  deshalb alle 2 Sekunden gemessen. „Aktuell“ ist der Mittelwert seit der letzten Abfrage, höchstens
  der letzten Minute. Max und Min zählen jede einzelne Messung.
- **Max/Min 7 Tage:** Die Attribute nennen den Zeitpunkt und wie viele der 168 Stunden schon Daten
  haben.

## Voraussetzungen

- Home Assistant **2026.8** oder neuer
- Linux, also Home Assistant OS, Container (Docker) oder Core

## Installation

**Marketplace (ab Home Assistant 2026.11)**

1. Einstellungen → Marketplace → **Über Link hinzufügen**
2. `https://github.com/lop888/systempuls` eintragen und **Hinzufügen** wählen. Dafür muss Home
   Assistant einmalig mit GitHub verbunden werden.
3. Systempuls öffnen und installieren. Verlangt Home Assistant danach einen Neustart, neu starten.

Direkt dorthin führt auch dieser Link:
[Systempuls im eigenen Home Assistant öffnen](https://my.home-assistant.io/redirect/hacs_repository/?owner=lop888&repository=systempuls&category=integration)

**HACS (Home Assistant 2026.8 bis 2026.10)**

HACS → ⋮ → Benutzerdefinierte Repositories → den Link von oben mit Typ *Integration* hinzufügen,
Systempuls herunterladen, Home Assistant neu starten.

**Von Hand**

Den Ordner `custom_components/systempuls` nach `/config/custom_components/` kopieren und Home
Assistant neu starten.

## Einrichtung

1. Einstellungen → Geräte & Dienste → **Integration hinzufügen** → „Systempuls“
2. Name, Abfrageintervall (10 Sekunden bis 1 Stunde, Vorgabe 30 Sekunden) und Module wählen. Der
   Name steckt später in jeder Entität, zum Beispiel `sensor.ha_server_ram_belegt`.

Für Temperatur, Datenträger und Netzwerk nimmt Systempuls dabei zuerst den CPU-Fühler, das Laufwerk
von Home Assistant und den Anschluss ins Internet. Alles Weitere geht jederzeit auf der Seite der
Integration:

| Was | Wo |
|---|---|
| Modul, Laufwerk, Fühler oder Anschluss ergänzen | „Modul … hinzufügen“ |
| Werte an- und abwählen | Zahnrad am Modul |
| Modul entfernen | ⋮ am Modul → Löschen |
| Abfrageintervall ändern | Zahnrad am Haupteintrag |

<img src="images/auswahl.png" width="420" alt="Werte im Modul CPU auswählen">

## Beispielkarte

Nur mit Karten, die Home Assistant schon mitbringt. Die Entitäten an die eigenen anpassen.

<img src="images/karte.png" width="420" alt="Beispielkarte mit CPU, RAM, Laufwerk, Temperatur, Netzwerk und Laufzeit">

<details>
<summary>YAML der Karte anzeigen</summary>

```yaml
type: vertical-stack
cards:
  - type: horizontal-stack
    cards:
      - type: gauge
        name: CPU
        entity: sensor.ha_server_cpu_auslastung
        severity:
          green: 0
          yellow: 70
          red: 90
      - type: gauge
        name: RAM
        entity: sensor.ha_server_ram_belegt_prozent
        severity:
          green: 0
          yellow: 75
          red: 90
      - type: gauge
        name: Laufwerk
        entity: sensor.ha_server_datentrager_config_belegt_prozent
        severity:
          green: 0
          yellow: 75
          red: 90
  - type: entities
    entities:
      - entity: sensor.ha_server_temperatur_coretemp_package_id_0_aktuell
        name: CPU-Temperatur
      - entity: sensor.ha_server_temperatur_coretemp_package_id_0_max_7_tage
        name: Höchster Wert in 7 Tagen
      - entity: sensor.ha_server_ram_verfugbar
        name: RAM verfügbar
      - entity: sensor.ha_server_netzwerk_enp1s0_empfangen
        name: Empfangen
      - entity: sensor.ha_server_netzwerk_enp1s0_senden
        name: Senden
      - entity: sensor.ha_server_laufzeit_rechner_gestartet
        name: Rechner gestartet
      - entity: binary_sensor.ha_server_laufzeit_unsauber_beendet
        name: Unsauber beendet
```

</details>

Die Bilder zeigen Beispielwerte.

## Gut zu wissen

**Messung**

- CPU-Auslastung und alle Werte „pro Sekunde“ brauchen zwei Messungen. Nach einem Start und nach
  jeder Änderung an einem Modul sind sie deshalb ein Intervall lang „nicht verfügbar“.
- Antwortet ein Laufwerk oder Fühler nicht mehr, sind nach 5 Sekunden nur dessen Werte „nicht
  verfügbar“. Alle anderen laufen weiter.
- Gemessen werden nur angedockte Fühler, und alle außer der CPU nur einmal je Abfrage. Manche
  Festplatten schlafen trotzdem nicht ein, solange ihre Temperatur
  [regelmäßig abgelesen wird](https://docs.kernel.org/hwmon/drivetemp.html). Deren Fühler dann besser
  nicht andocken.
- Die 7-Tage-Werte zählen ab dem Hinzufügen des Moduls. Nach einem Absturz können bis zu 5 Minuten
  davon fehlen.
- Gesamtzähler (Netzwerk, gelesen, geschrieben) beginnen nach einem Neustart des Rechners bei 0. Die
  Langzeitstatistik von Home Assistant rechnet das richtig weiter.
- Belegt und frei eines Laufwerks stimmen mit `df` überein. Zusammen ergeben sie oft etwas weniger
  als „gesamt“, weil manche Dateisysteme einen Teil für das System zurückhalten.

**Umgebung**

- **Docker:** CPU, RAM und Temperatur gelten für den ganzen Rechner. Laufwerke erscheinen nur, wenn
  sie in den Container eingebunden sind, Netzwerkwerte des Rechners nur mit `network_mode: host`.
- **Virtuelle Maschine:** Sichtbar ist nur, was ihr zugeteilt ist. Temperatur und
  Linkgeschwindigkeit fehlen dort meist.

**Grenzen**

- Home Assistant kann seinen eigenen Ausfall nicht melden. „Unsauber beendet“ kommt erst mit dem
  nächsten Start. Wer sofort Bescheid wissen will, muss Home Assistant von außen überwachen.
- Netzlaufwerke (NFS, SMB) fehlen absichtlich: Hängt der Server dahinter, würde die ganze Abfrage
  mithängen.
- Kommt später ein zweiter gleicher Fühler dazu, etwa eine zweite NVMe, muss der bisherige im Modul
  einmal neu ausgewählt werden.
- Andere Rechner im Netz und ein fertiges Dashboard gibt es noch nicht.

## Entfernen

Einstellungen → Geräte & Dienste → Systempuls → ⋮ am Haupteintrag → Löschen. Damit verschwinden auch
alle Entitäten und die gespeicherten 7-Tage-Werte. Danach lässt sich Systempuls im Marketplace
deinstallieren.

## Fehler melden

Bitte als [Issue](https://github.com/lop888/systempuls/issues) mit Home-Assistant-Version,
Installationsart (OS, Docker, virtuelle Maschine), Hardware und den Log-Zeilen, in denen
`systempuls` vorkommt.

## Entwicklung und Tests

| Datei | Aufgabe |
|---|---|
| `werte.py` | Katalog: welche Module es gibt und welche Werte sie können |
| `quelle.py` | liest `/proc` und `/sys` und rechnet |
| `coordinator.py` | eine Abfrage je Intervall für alle Module |
| `speicher.py` | 7-Tage-Verlauf aus Stundenwerten |
| `config_flow.py` | Einrichtung und Module |

Ein neuer Wert braucht einen Eintrag in `werte.py`, die Berechnung in `quelle.py` und die Namen in
`translations/`.

Die Tests laufen gegen ein echtes Home Assistant mit nachgestellter Hardware (Linux, Python 3.14):

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest
```

Geprüft mit Home Assistant 2026.8.0, 2026.10.4 und 2026.12.3. Änderungen je Version stehen im
[Changelog](CHANGELOG.md).

## Entstehung

Systempuls ist ein privates Projekt von [lop888](https://github.com/lop888) für das eigene Smart
Home. **Code, Tests und Texte wurden zusammen mit [Claude](https://claude.ai) (KI-Assistent von
Anthropic) geschrieben**; Idee, Anforderungen und Entscheidungen kamen vom Autor.

Nutzung auf eigene Verantwortung.

## English summary

**Systempuls** ("system pulse") is a Home Assistant custom integration for the vital signs of the
machine Home Assistant runs on.

- Modules for **RAM, CPU, temperature, disk, network and uptime**. Add or remove them at any time;
  temperature, disk and network can be added more than once.
- Tick the values you want in each module. Unticking a value removes its entity.
- Amounts in GiB and percent, network rates in Mbit/s, totals and percent of the link speed.
- Highest and lowest temperature of the last 7 days, without database queries. CPU sensors are read
  every 2 seconds, so short peaks count; the current value is the average since the last update.
- "Unclean shutdown" tells you after a start that Home Assistant had crashed or lost power.
- Only offers what the hardware delivers. A missing value becomes unavailable, nothing is estimated.
- Reads `/proc` and `/sys` only: no extra packages, no connections to the outside.

Requires Home Assistant 2026.8 or newer on Linux (OS, Container or Core). Install it in *Settings →
Marketplace → Add from link* with this repository's URL (HACS custom repository before 2026.11), then
add the integration *Systempuls*. The user interface is available in English and German.

Early version: tried on an Intel machine with Home Assistant OS and in a virtual machine; everything
else (AMD, Raspberry Pi) has only been tested with simulated hardware. Written together with Claude
(Anthropic's AI assistant). Use at your own risk.

## Lizenz

[MIT](LICENSE)
