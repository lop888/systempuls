# Testbericht 0.4.0

Stand 31.12.2026. Anlass ist der Umbau von einem Block auf einen Main mit eigenständigen Modulen. Dieser Bericht sagt, was geprüft wurde, was dabei gefunden wurde und was **nicht** geprüft ist. Den Bericht zur Version davor gibt es [hier](https://github.com/lop888/systempuls/blob/v0.3.9/TESTBERICHT.md).

## Ergebnis je Testlauf

| Testlauf | Ergebnis |
|---|---|
| Alle Tests mit Home Assistant 2026.12.4 | **1089 von 1089** |
| Alle Tests mit Home Assistant 2026.12.3 | **1089 von 1089** |
| Alle Tests mit Home Assistant 2026.10.4 | **1089 von 1089** |
| Alle Tests mit Home Assistant 2026.8.0 | **1089 von 1089** |
| Board im echten Browser, alle Designs | **423 von 423** |
| Verwaltungsseite im echten Browser | **4 von 4** |
| Umstieg 0.3.9 → 0.4.0 → 0.3.9 in einem echten Home Assistant | **21 von 21** |
| Bestand gegen 0.3.9: 56 Entitäten, Dialoge, Zustände, Speicher, Board, Texte | **8 von 8 gleich** |
| Vergleichslauf alt gegen neu, je 3.000 zufällige Schritte für alle sechs Messmodule | **0 Abweichungen** |
| hassfest, die Prüfung von Home Assistant selbst | **keine Beanstandung** |

## Die 20 Pflichtprüfungen

Jeder Test trägt die Nummer der Pflichtprüfung, zu der er gehört (`@pytest.mark.pflicht`).

| Nr | Prüfung | Tests | Wo |
|---|---|---|---|
| 1 | Einzelne Module | 7 | `test_einzeln.py`: jedes Modul allein, ohne die anderen. Dazu die Tests in `tests/module/<id>/` |
| 2 | Main ohne Module | 2 | `test_ohne_module`, `test_mit_modulen_aber_keins_angedockt` |
| 3 | Registrierung | 36 | `test_verzeichnis.py`, darunter 30 Arten unbrauchbarer Module |
| 4 | Aktivieren und Deaktivieren | 3 | `test_deaktiviert_bleibt_deaktiviert` auch nach Neustart |
| 5 | Entfernen im Betrieb | 2 | auch mitten in einer Messung |
| 6 | Fehlerhafte Konfiguration | 24 | `test_eingaben.py`, `test_fenster.py` |
| 7 | Fehlende Abhängigkeiten | 3 | auch Abhängigkeiten im Kreis |
| 8 | Inkompatible Versionen | 6 | Schnittstelle und Modulversion |
| 9 | Doppelte IDs | 2 | Module und Speicherschlüssel |
| 10 | Ausfall eines Moduls | 13 | in jedem Messmodul ein Programmfehler, die anderen laufen weiter |
| 11 | Blockierte Module | 2 | auch wenn sich der Zugriff nicht abbrechen lässt |
| 12 | Zeitüberschreitungen | 5 | Start, Stopp, Abfrage, Dienst |
| 13 | Neustart bei laufenden Aufgaben | 2 | |
| 14 | Wartende Aufgaben bei Ausfall eines Empfängers | 6 | |
| 15 | Ungültige Rückmeldungen | 25 | `test_eingaben.py` |
| 16 | Mehrfaches Starten und Beenden | 2 | dazu 18 Zufallsläufe in `test_gp2.py` |
| 17 | Ressourcenfreigabe | 9 | Fäden, Aufgaben, Taktgeber, Seiten, Objekte |
| 18 | Migration | 3 | dazu `tests_extern/umstieg.py` |
| 19 | Rückkehr zur alten Version | – | `tests_extern/umstieg.py` in einem echten Home Assistant, auch nach Stromausfall und mit noch angedockter Erweiterung |
| 20 | Zusammenspiel | 3 | alle Module zusammen, Werte noch in derselben Runde beim Empfänger |

**Architektur:** `tests/test_aufbau.py` prüft bei jedem Lauf, dass der Main kein Modul beim Namen nennt, Module nichts voneinander und nichts aus dem Main importieren und jedes seine Texte, Tests und seinen Steckbrief hat.

**Zuordnung:** `tools/module.py --tests` sagt nach einer Änderung, welche Tests nötig sind, und `--erlaubt`, ob eine Änderung nur ihr eigenes Modul berührt.

## Erweiterbarkeitstest

Main und Module wurden eingefroren und per Prüfsumme gesichert. Dann bauten nacheinander zwei Entwickler (KI-Agenten) je ein neues Modul. Sie hatten nur die Anleitung und durften den Main und die anderen Module nicht lesen.

| | Durchgang 1 | Durchgang 2 |
|---|---|---|
| Modul | Belastungsampel, rechnet mit Werten von RAM und CPU | Ordnergröße, misst selbst, mehrfach andockbar, bekommt Werte vom Datenträger |
| Bis es im Main lief | gut 4 Minuten | rund 2 Minuten, beim ersten Versuch |
| Fremde Dateien geändert | keine | keine, Prüfsumme vorher und nachher gleich |
| Eigene Prüfungen | 38 bestanden | 36 bestanden |
| Ergebnis | **nicht bestanden** | **bestanden** |

**Warum der erste Durchgang nicht zählt:** Der Entwickler musste im Main nachlesen. Wird ein Modul deaktiviert, erfuhren seine Abnehmer nichts davon und rechneten mit dem letzten Wert weiter. Ein Modul, das nur rechnet, bekam außerdem keinen Takt. Beides war ein Mangel des Main, kein Sonderfall der Ampel. Behoben wurde die Ursache, danach begann der Test mit einem anderen Entwickler und einem anderen Modul von vorn.

Nach Durchgang 2 wurden die Benachrichtigung zwischen Modulen und die Anleitung noch einmal verbessert. Die Ordnergröße läuft damit weiter, 35 ihrer 36 Prüfungen bestehen unverändert. Die eine erwartet, dass ein Wert sofort verschwindet, jetzt geschieht das mit der nächsten Abfrage.

Die Ampel liegt als Vorlage in `beispiel/`. Sie wurde zusätzlich im echten Home Assistant im Browser bedient: freigeben, hinzufügen, einrichten, prüfen, Zähler zurücksetzen, deaktivieren, aktivieren, entfernen. Danach war nichts mehr von ihr da.

## Gefundene und behobene Fehler

Wer etwas geschrieben hat, hat es nicht selbst abgenommen. Jeder Befund wurde zuerst mit einem Test nachgestellt.

### Erste Gegenprüfung des Main: 32 Befunde (16 hoch, 10 mittel, 6 niedrig)

Die wichtigsten, jeweils mit Tests in `tests/gegenpruefung/`:

| Was war | Jetzt |
|---|---|
| Ein entferntes Modul lief im Hintergrund weiter | Es wird zuerst ganz beendet |
| Ein Modul, das von einem anderen abhängt, blieb für immer auf „Wartet“ | Es zieht nach, sobald das andere läuft |
| Der gespeicherte Verlauf eines Geräts landete nach einem Wechsel beim neuen | Jedes Ziel hat sein eigenes Fach |
| Ein einzelnes Modul konnte Speichern, Laden, Entitäten oder die Abfrage aller anhalten | Jeder Aufruf hat ein Zeitlimit und trifft nur sein Modul |
| Auf drei Wegen lief Programmcode einer Erweiterung schon vor der Freigabe | Geladen wird nur, was in der Prüfsumme steckt, und erst danach |
| `sys.exit()` in einem Modul beendete Home Assistant | Es gilt als Programmfehler dieses Moduls |
| Die Verwaltungsseite verlor beim Aktualisieren angefangene Eingaben | Eingaben bleiben stehen |

### Umzug der alten Tests: 4 Befunde

| Was war | Jetzt |
|---|---|
| Beim Neuladen sprang eine offene Board-Seite weg | Sie bleibt stehen, unverändertes wird nicht neu angemeldet |
| Beim Umzug alter Fühlerkennungen stand der Verlauf bis zu 5 Minuten nur im Arbeitsspeicher. Nach einem Absturz konnten zwei Platten vertauscht sein | Gespeichert wird sofort |
| Ein hängender CPU-Fühler hielt das Neuladen 5 Sekunden auf | höchstens eine halbe |
| Ein leerer Eintrag im Verlauf wurde stillschweigend übergangen | Er wird gemeldet und aufgehoben |

### Zweite Gegenprüfung: 11 Befunde (5 mittel, 6 niedrig)

Sie galt den Behebungen selbst. Fünf betrafen Module, die Werte anderer brauchen: In vier Abläufen erfuhren sie nichts vom Ende des anderen, eine Zusatzabfrage zählte eine Messung doppelt, und beim Wechsel des Ziels konnte ein alter Wert unter neuem Namen stehen. Statt einzelner Flicken gibt es dafür jetzt eine einzige Stelle: Wo sich der Zustand eines Moduls ändert, wird auch gemeldet, dass nichts mehr kommt. Die übrigen sechs betrafen Seiten von Modulen beim Neustart, einen Neustart während einer langsamen Messung und das Speichern bei einem Abbruch.

### Aus 0.3.9 mitgebracht

Behoben: Eine Fühlerdatei mit mehr als 310 Ziffern brachte die Messung zum Absturz (nachgestellt, in der Praxis unwahrscheinlich).

### Fehler, die absichtlich eingebaut wurden

Zur Probe, ob die Tests überhaupt etwas merken, wurden in Kopien Fehler eingebaut:

| Bereich | eingebaut | gefunden |
|---|---|---|
| RAM, CPU, Laufzeit, Board | 55 | 55 |
| Datenträger, Netzwerk | 45 | 45, drei davon erst mit zusätzlichen Tests |
| Temperatur | 54 | 53, der letzte hat keine Wirkung |
| Belastungsampel | 16 | 16 |
| Umgezogene Tests | 24 | 23, den letzten findet `test_bestand.py` |

## Aufwand im Vergleich

Gemessen auf demselben nachgestellten Rechner mit sechs Modulen, Median aus fünf Läufen. Angegeben ist Rechenzeit.

| | 0.3.9 | 0.4.0 |
|---|---|---|
| Einrichten | 55 ms | 81 ms |
| Neu laden | 20 ms | 41 ms |
| Eine Abfrage aller Module | 5,8 ms | 11,1 ms |
| Einen Haken ändern | 19 ms | 2,9 ms |
| Fäden je Abfrage | 6 | 6 |
| Zusätzlicher Arbeitsspeicher nach 1.200 Abfragen | 0,3 bis 0,5 MB | 0,4 bis 0,5 MB, wächst nicht weiter |
| Python-Dateien, Zeilen | 11, rund 2.400 | 46, rund 6.800 |
| Größe des Ordners | 1,7 MB | 2,4 MB |

Eine Abfrage kostet also doppelt so viel, bei 30 Sekunden Abstand rund 0,04 % eines Kerns. Dafür wird jede Antwort geprüft und jedes Modul einzeln überwacht. Der Code ist fast dreimal so lang. Der Zuwachs steckt im Main, die Module selbst sind kurz.

## Was anders ist als in 0.3.9

- „Unsauber beendet“ steht auf „aus“, wenn „Laufzeit“ erst nach einem Absturz angedockt wird.
- Scheitert die erste Abfrage, gilt Systempuls trotzdem als geladen. Das Modul steht auf „Gestört“ und versucht es weiter.
- Lesefehler im Einrichtungsdialog stehen nicht mehr im Log.

## Nicht geprüft und bekannte Grenzen

- **Echte Hardware:** Alle Läufe fanden auf nachgestellter Hardware oder in einer virtuellen Maschine statt. In der Installation des Autors lief 0.4.0 noch nicht.
- **Dauerbetrieb** über Tage.
- **HACS und Marketplace:** Installation und Update einer Erweiterung auf diesem Weg.
- **Übersetzungen:** Die neuen Texte sind maschinell übersetzt und von keinem Muttersprachler gelesen. Am unsichersten sind Armenisch, Georgisch, Friesisch, Irisch, Walisisch, Baskisch, Luxemburgisch und Schweizerdeutsch.
- **Erweiterungen sind nicht abgeschottet.** Freigegebener Code hat alle Rechte von Home Assistant.
- Hängt ein Modul, warten die anderen in dieser einen Abfrage bis zu 5 Sekunden mit, bei Modulen mit eigener Frist bis zu 15.
- Wird ein Backup eingespielt, meldet „Unsauber beendet“ fälschlich einen Absturz. Das war schon in 0.3.9 so.
