# Von 0.3.9 auf 0.4.0 und zurück

## Update

1. Backup von Home Assistant anlegen.
2. Systempuls aktualisieren (HACS oder Ordner `custom_components/systempuls` ganz ersetzen, nicht darüberkopieren).
3. Home Assistant neu starten.

Mehr ist nicht zu tun. Es bleibt alles, wie es war: Module, Haken, Entitäten mit eigenen Namen, Automationen, Dashboards, Board und der 7-Tage-Verlauf. Eintrag und Speicherdatei behalten ihr Format, es wird nichts umgewandelt.

**Neu ist:** Das Zahnrad bei Systempuls öffnet jetzt die Modulverwaltung statt des kleinen Dialogs. Abfrageintervall und Board stehen dort.

## Zurück auf 0.3.9

1. Auf der Verwaltungsseite alle **Erweiterungen entfernen**. 0.3.9 kennt sie nicht und startet sonst nicht. Deaktivieren reicht nicht.
2. Den Ordner `custom_components/systempuls` durch den von 0.3.9 ersetzen.
3. Home Assistant neu starten.

Module, Entitäten und Verlauf sind danach wieder da. Deaktivierte Module laufen wieder, denn 0.3.9 kennt kein Deaktivieren.

**Schon zurück, und Systempuls startet wegen einer Erweiterung nicht?** In Home Assistant unter Einstellungen → Geräte & Dienste → Systempuls den Untereintrag der Erweiterung über das Menü löschen und neu laden.

## Wo was liegt

| Was | Wo | Ab 0.4.0 |
|---|---|---|
| Module, Haken, Ziele | Eintrag in Home Assistant, Untereinträge | unverändert |
| Intervall, Board | Optionen des Eintrags | unverändert |
| Deaktivierte Module | Optionen, `deaktiviert` | neu, nur wenn etwas deaktiviert ist |
| Freigegebene Erweiterungen | Optionen, `freigaben` | neu, nur wenn es welche gibt |
| 7-Tage-Verlauf, „Unsauber beendet“ | `.storage/systempuls.<Nummer>` | unverändert |

## Kleine Unterschiede

- Wer „Laufzeit“ erst nach einem Absturz andockt, sieht „Unsauber beendet“ auf „aus“. Bis 0.3.9 wurde das auch ohne das Modul mitgeschrieben.
- Kommt ein Modul dazu oder ändert sich ein Haken, laufen die anderen Module weiter. Vorher startete alles neu, und Raten fehlten kurz.

Geprüft wird beides mit `tests_extern/umstieg.py` in einem echten Home Assistant: 0.3.9 einrichten, aktualisieren, benutzen, zurückgehen, Stromausfall, wieder aktualisieren.
