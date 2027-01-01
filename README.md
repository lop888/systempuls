<h1>
  <a href="https://lop888.github.io/systempuls/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/lop888/systempuls/main/images/titel-dunkel.svg">
      <img src="https://raw.githubusercontent.com/lop888/systempuls/main/images/titel-hell.svg" width="100%" alt="Systempuls – Lebenszeichen für deinen Home-Assistant-Rechner">
    </picture>
  </a>
</h1>

Home-Assistant-Integration für die Lebenszeichen des Rechners, auf dem Home Assistant läuft:
**RAM, CPU, Temperatur, Datenträger, Netzwerk und Laufzeit** – fertig gerechnet, als Zahl und in
Prozent. Jeder Bereich ist ein Modul zum Andocken. In jedem Modul legt man per Haken fest, welche
Werte es überhaupt als Entität gibt.

> **Status: frühe Version (0.4.x).** Die Messung ist auf einem Intel-Rechner mit Home Assistant OS und
> in einer virtuellen Maschine erprobt. Anderes, zum Beispiel AMD oder Raspberry Pi, ist bisher nur
> mit nachgestellter Hardware getestet. Das Board ist neu. Rückmeldungen gern als
> [Issue](https://github.com/lop888/systempuls/issues).

*English summary: see [below](#english-summary).*

![Systempuls auf der Integrationsseite](images/module.png)

## Was es kann

- **Module wie Geräte:** einzeln hinzufügen, abschalten, neu starten, prüfen und entfernen, ohne dass
  die anderen etwas davon merken. Temperatur, Datenträger und Netzwerk gehen auch mehrfach, zum
  Beispiel für CPU und NVMe.
- **Erweiterbar:** weitere Module gibt es als [Erweiterung](#erweiterungen), eigene lassen sich
  [selbst entwickeln](docs/MODUL_ENTWICKELN.md).
- **Jeder Wert einzeln wählbar:** Haken setzen legt die Entität an, Haken entfernen löscht sie.
- **Nichts nachrechnen:** Mengen in GiB und in Prozent, Netzwerk in Mbit/s, als Gesamtzähler und in
  Prozent der Linkgeschwindigkeit.
- **Temperatur mit Gedächtnis:** höchster und niedrigster Wert der letzten 7 Tage mit Zeitpunkt,
  auch über Neustarts hinweg und ohne Datenbankabfrage. Bei der CPU zählen auch kurze Spitzen.
- **Unsauber beendet:** meldet nach dem Start, wenn Home Assistant vorher abgestürzt ist oder der
  Strom weg war.
- **Board auf Wunsch:** eine fertige Seite in der Seitenleiste oder eine Karte, in
  [acht Designs](#board).
- **44 Sprachen:** alle aus Europa und den USA, die Home Assistant anbietet.
  [Mehr dazu](#sprachen)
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
  der letzten Minute. Das gilt auch, wenn von Hand oder per Automation aktualisiert wird. Max und Min
  zählen jede einzelne Messung.
- **Max/Min 7 Tage:** Die Attribute nennen den Zeitpunkt und wie viele der 168 Stunden schon Daten
  haben. Wird die Uhr des Rechners zurückgestellt, zählt nur, was nach der neuen Uhrzeit schon
  gemessen war.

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
von Home Assistant und den Anschluss ins Internet. Liefert eins davon gerade keine Werte, nimmt es das
nächste, das funktioniert. Alles Weitere geht jederzeit auf der Seite der Integration:

| Was | Wo |
|---|---|
| Modul, Laufwerk, Fühler oder Anschluss ergänzen | „Modul … hinzufügen“ |
| Werte an- und abwählen | Zahnrad am Modul |
| Modul entfernen | ⋮ am Modul → Löschen |
| Alles davon, dazu abschalten, neu starten und prüfen | Zahnrad am Haupteintrag öffnet die Modulverwaltung |
| Abfrageintervall ändern, Board wählen | ebenfalls dort |

<img src="images/auswahl.png" width="420" alt="Werte im Modul CPU auswählen">

## Modulverwaltung

Das Zahnrad am Haupteintrag zeigt alle Module mit Version, Datum, Zustand und Kompatibilität. Ein Klick
auf den Namen öffnet Messwerte, Protokoll und Diagnose.

<img src="images/verwaltung.png" width="620" alt="Modulverwaltung mit geöffnetem Modul CPU">

- **Deaktivieren** hält ein Modul an. Es misst nicht mehr, seine Entitäten und Daten bleiben. Es kommt
  auch nach einem Neustart nicht von selbst zurück.
- **Eingeschränkt** heißt: Es läuft, aber einzelne Werte fehlen. **Gestört** heißt: Es kommt gerade
  nichts. Der Grund steht daneben, und Systempuls versucht es von allein weiter. Gibt es ein Modul nach
  mehreren Programmfehlern auf, steht das unter „Reparaturen“.
- **Prüfen** startet den Selbsttest des Moduls. Er ändert nichts.

### Erweiterungen

Weitere Module kommen als eigene kleine Integration über den Marketplace oder HACS und überstehen so
jedes Update von Systempuls. Nach dem Installieren in der Modulverwaltung auf **Nachsehen** drücken,
dann **Freigeben** und **Hinzufügen**. Einrichten muss man die Integration selbst nicht.

Eine Erweiterung ist fremder Programmcode mit allen Rechten von Home Assistant. Deshalb läuft sie erst
nach der Freigabe, und ändern sich ihre Dateien, fragt Systempuls wieder. Nur freigeben, wenn man der
Quelle vertraut.

## Board

Systempuls kann seine Werte auf einer eigenen Seite zeigen. Zur Wahl stehen acht Designs:

| | |
|---|---|
| ![Klar](images/board-klar.webp)<br>**Klar:** ein Blatt, eine Skala, Farben vom eigenen Theme | ![Vitalmonitor](images/board-vital.webp)<br>**Vitalmonitor:** der Puls schlägt mit der CPU-Last |
| ![Armaturenbrett](images/board-armaturen.webp)<br>**Armaturenbrett:** Pfeile am Skalenrand sind Max und Min 7 Tage | ![Abfahrtstafel](images/board-tafel.webp)<br>**Abfahrtstafel:** was nicht messbar ist, fällt aus |
| ![Blaupause](images/board-plan.webp)<br>**Blaupause:** schraffiert ist, was belegt ist | ![Zeitung](images/board-zeitung.webp)<br>**Zeitung:** Schlagzeile und Bild richten sich nach den Werten |
| ![Terminal](images/board-terminal.webp)<br>**Terminal:** unten die CPU-Last der letzten Stunde | ![Aquarium](images/board-aquarium.webp)<br>**Aquarium:** je Kern ein Fisch, der Wasserstand ist der verfügbare RAM |

**Einschalten:** Einstellungen → Geräte & Dienste → Systempuls → Zahnrad am Haupteintrag →
„Board“ → Einrichten und ein Design wählen. Danach steht „Systempuls“ in der Seitenleiste. Voreingestellt ist „Kein
Board“, dann lädt der Browser nichts davon.

- **Design wechseln:** oben rechts auf der Seite. Das gilt nur für diesen Browser, die Vorgabe für
  alle steht in den Einstellungen der Integration.
- **Als Karte im eigenen Dashboard:** Karte hinzufügen → „Nach Karte“ → „Systempuls“. Fehlt sie in der
  Auswahl oder zeigt sie kurz nach einem Start von Home Assistant „Konfigurationsfehler“, die Seite im
  Browser einmal neu laden. Bekommt sie im Layout eine feste Höhe, lässt sich der Rest darin scrollen. Mit
  „Nur als Karte“ entfällt der Eintrag in der Seitenleiste. In YAML:

  ```yaml
  type: custom:systempuls-board
  design: vital # klar, vital, armaturen, tafel, plan, zeitung, terminal oder aquarium
  ```

- **Inhalt:** das Wichtigste von dem, was in den Modulen angehakt ist. Was genau, hängt vom Design ab;
  Lesen und Schreiben eines Laufwerks zum Beispiel gibt es nur als Entität. Antippen öffnet den Verlauf
  des Werts. Sind nur die einzelnen Kerne angehakt, zählt als CPU-Last ihr Durchschnitt, auch
  ausgeblendete Kerne zählen dabei mit. Fehlt ein Messwert, bleibt die Stelle leer oder zeigt „–“.
  Antwortet ein ganzes Modul nicht oder ist Home Assistant selbst länger als 5 Sekunden nicht zu
  erreichen, steht dort „kein Signal“.
- **Farbe ab:** CPU und Netzwerk 80 %, RAM und Datenträger 85 %, Temperatur 75 °C. Kritisch ab 95 %
  oder 90 °C. Die Grenzen gelten auch, wenn Home Assistant °F anzeigt. Beim RAM reicht dafür auch
  „Belegt“ oder „Verfügbar“ in GiB, beim Datenträger „Belegt“ oder „Frei“. Beim Netzwerk muss
  „Empfangen Prozent“ oder „Senden Prozent“ angehakt sein.
- **Aufwand:** Das Board läuft im Browser und lädt nichts aus dem Internet. Bewegung ruht, solange es
  nicht zu sehen ist oder das Gerät auf reduzierte Bewegung eingestellt ist.

## Sprachen

Einstellungen und Board richten sich nach der Sprache im Benutzerprofil, die Namen der Entitäten nach
der Sprache von Home Assistant selbst. Zahlen, 12 oder 24 Stunden und die Zeitzone nimmt das Board
ebenfalls aus dem Benutzerprofil. Diese Sprachen sind dabei:

Albanisch, Armenisch, Baskisch, Bosnisch, Bulgarisch, Dänisch, Deutsch, Englisch, Estnisch, Finnisch,
Französisch, Friesisch, Galicisch, Georgisch, Griechisch, Irisch, Isländisch, Italienisch,
Katalanisch, Kroatisch, Lettisch, Litauisch, Luxemburgisch, Mazedonisch, Niederländisch, Norwegisch
(Bokmål und Nynorsk), Polnisch, Portugiesisch, Rumänisch, Russisch, Schwedisch, Schweizerdeutsch,
Serbisch (kyrillisch und lateinisch), Slowakisch, Slowenisch, Spanisch (Spanien und Amerika),
Tschechisch, Türkisch, Ukrainisch, Ungarisch und Walisisch.

In allen anderen Sprachen erscheint Systempuls auf Englisch.

> **Korrekturen willkommen.** Außer Deutsch hat Claude alle Sprachen übersetzt, Muttersprachler haben
> sie noch nicht geprüft. Wer etwas Holpriges findet, meldet es als
> [Issue](https://github.com/lop888/systempuls/issues) oder ändert es direkt: Einstellungen und
> Entitäten stehen in `translations/`, die Texte des Boards in `www/sprachen/`.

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

- CPU-Auslastung und alle Werte „pro Sekunde“ brauchen zwei Messungen. Startet das Modul, sind sie
  deshalb etwa 5 Sekunden lang „nicht verfügbar“. War ein
  Laufwerk oder Anschluss kurz weg, steckt am selben Platz jetzt ein anderer oder beginnt sein Zähler
  von vorn, fehlen dessen Werte „pro Sekunde“ einmal ein Intervall lang.
- Antwortet ein Laufwerk oder Fühler nicht mehr, sind nach 5 Sekunden nur dessen Werte „nicht
  verfügbar“. Alle anderen laufen weiter. Im Log steht einmal je Ausfall, welches es ist, und wenn es
  bekannt ist, auch die Ursache. Dialoge warten höchstens 10 Sekunden darauf, danach fehlt es dort in
  der Auswahl.
- Zwei gleiche NVMe oder SATA-Platten unterscheidet Systempuls daran, wo sie stecken: „01:00.0“ ist die
  PCI-Adresse der NVMe, „00:17.0-ata-2“ der zweite Anschluss am SATA-Controller, auf dem Board kurz
  „SATA 2“. Namen wie `nvme0` taugen dafür nicht, die vergibt Linux bei jedem Start des Rechners neu.
  Steckt man eine Platte um, misst das Modul weiter an der alten Stelle.
- Ist die Speicherdatei beschädigt, startet Systempuls trotzdem und behält, was noch zu lesen ist. Der
  alte Inhalt liegt dann in `.storage/` in einer Datei mit der Endung `.unlesbar`.
- Gemessen werden nur angedockte Fühler, und alle außer der CPU nur einmal je Abfrage. Manche
  Festplatten schlafen trotzdem nicht ein, solange ihre Temperatur
  [regelmäßig abgelesen wird](https://docs.kernel.org/hwmon/drivetemp.html). Deren Fühler dann besser
  nicht andocken.
- Die 7-Tage-Werte zählen ab dem Hinzufügen des Moduls. Nach einem Absturz können bis zu 5 Minuten
  davon fehlen.
- Gesamtzähler (Netzwerk, gelesen, geschrieben) beginnen nach einem Neustart des Rechners bei 0. Die
  Langzeitstatistik von Home Assistant rechnet das richtig weiter.
- Belegt und frei eines Laufwerks stimmen mit `df` überein. Zusammen ergeben sie oft etwas weniger
  als „gesamt“, weil manche Dateisysteme einen Teil für das System zurückhalten. Der Prozentwert
  bezieht sich deshalb auf belegt plus frei.
- „Belegt“ und „Frei“ eines Laufwerks nennen diesen Prozentwert auch als Attribut `belegt_prozent`,
  beim RAM „Belegt“ und „Verfügbar“. Das Board nimmt es, solange kein eigener Prozentwert einen
  Messwert hat. Aufgezeichnet wird das Attribut nicht.

**Umgebung**

- **Docker:** CPU, RAM und Temperatur gelten für den ganzen Rechner. Laufwerke erscheinen nur, wenn
  sie in den Container eingebunden sind, Netzwerkwerte des Rechners nur mit `network_mode: host`.
- **Virtuelle Maschine:** Sichtbar ist nur, was ihr zugeteilt ist. Temperatur und
  Linkgeschwindigkeit fehlen dort meist. Nimmt man ihr Prozessorkerne weg, verschwinden deren
  Entitäten mit dem nächsten Start von Home Assistant.

**Grenzen**

- Home Assistant kann seinen eigenen Ausfall nicht melden. „Unsauber beendet“ kommt erst mit dem
  nächsten Start. Wer sofort Bescheid wissen will, muss Home Assistant von außen überwachen.
- Nach dem Einspielen einer Sicherung steht „Unsauber beendet“ einmal auf „Problem“: Die Sicherung
  entstand im laufenden Betrieb, das Ende fehlt darin.
- Netzlaufwerke (NFS, SMB) fehlen absichtlich: Hängt der Server dahinter, würde die ganze Abfrage
  mithängen. Ist eins über einem lokalen Laufwerk eingehängt, fehlt so lange auch dieses.
- Kommt später ein zweiter gleicher Fühler dazu, etwa eine zweite NVMe, muss der bisherige im Modul
  einmal neu ausgewählt werden. Darauf weist auch das Log hin.
- Andere Rechner im Netz kann Systempuls noch nicht zeigen.

## Entfernen

Einstellungen → Geräte & Dienste → Systempuls → ⋮ am Haupteintrag → Löschen. Damit verschwinden auch
alle Entitäten und die gespeicherten 7-Tage-Werte. Danach lässt sich Systempuls im Marketplace
deinstallieren.

## Fehler melden

Bitte als [Issue](https://github.com/lop888/systempuls/issues) mit Home-Assistant-Version,
Installationsart (OS, Docker, virtuelle Maschine), Hardware und den Log-Zeilen, in denen
`systempuls` vorkommt.

## Entwicklung und Tests

Ein Main verwaltet, die Module messen. Jedes Modul liegt mit Steckbrief, Texten und Tests in seinem
eigenen Ordner, und der Main kennt keins davon beim Namen.

| | |
|---|---|
| [Aufbau](docs/AUFBAU.md) | wie alles zusammenhängt, vorher und nachher |
| [Modul entwickeln](docs/MODUL_ENTWICKELN.md) | Anleitung, dazu die Vorlage in `beispiel/` |
| [Update und Rückweg](docs/MIGRATION.md) | von 0.3.9 auf 0.4.0 und zurück |
| `custom_components/systempuls/module/*/STECKBRIEF.md` | jedes Modul im Einzelnen |

Wie ein eigenes Design fürs Board aussieht, steht am Anfang von
`module/board/www/systempuls-board.js`. Texte stehen in den `texte.json`, `translations/` erzeugt
`tools/texte.py` daraus. Fehlt irgendwo eine Übersetzung, melden das die Tests.

Die Tests laufen gegen ein echtes Home Assistant mit nachgestellter Hardware (Linux, Python 3.14):

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest
```

Das Board hat eigene Tests in einem echten Browser. Sie laufen getrennt und brauchen kein Home
Assistant:

```bash
python3 -m venv .venv-board
.venv-board/bin/pip install pytest playwright
.venv-board/bin/playwright install chromium
.venv-board/bin/python -m pytest --noconftest tests/module/board/test_board_browser.py
```

Welche Tests nach einer Änderung nötig sind, sagt
`git diff --name-only | python3 -I tools/module.py --tests`.

Version 0.4.0 ist mit Home Assistant 2026.8.0, 2026.10.4, 2026.12.3 und 2026.12.4 geprüft. Änderungen
je Version stehen im [Changelog](CHANGELOG.md), was für die aktuelle Version geprüft wurde, im
[Testbericht](TESTBERICHT.md).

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
- Optional [board](#board): a page in the sidebar or a card (`custom:systempuls-board`) in eight
  designs: plain, vital signs, car dials, departure board, blueprint, newspaper, terminal and
  aquarium. Turn it on with the gear icon of the integration. It runs in the browser and loads
  nothing from the internet.
- Each module can be disabled, restarted and tested on its own. A faulty module no longer affects the
  others. More modules can be installed as [extensions](#erweiterungen); you can also
  [write your own](docs/MODUL_ENTWICKELN.md) (German).
- Only offers what the hardware delivers. A missing value becomes unavailable, nothing is estimated.
- Reads `/proc` and `/sys` only: no extra packages, no connections to the outside.

Requires Home Assistant 2026.8 or newer on Linux (OS, Container or Core). Install it in *Settings →
Marketplace → Add from link* with this repository's URL (HACS custom repository before 2026.11), then
add the integration *Systempuls*.

Settings, entities and board come in 44 languages: every language of Europe and the USA that Home
Assistant offers. Apart from German they were translated by Claude and have not been checked by native
speakers yet. Corrections are welcome in the `texte.json` files and `module/board/www/sprachen/`.

Early version: tried on an Intel machine with Home Assistant OS and in a virtual machine; everything
else (AMD, Raspberry Pi) has only been tested with simulated hardware. Written together with Claude
(Anthropic's AI assistant). Use at your own risk.

## Lizenz

[MIT](LICENSE). Die Schriften im Board stehen unter der
[SIL Open Font License](custom_components/systempuls/module/board/www/schriften/LIZENZ.txt).
