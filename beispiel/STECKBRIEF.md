# Steckbrief: Belastungsampel

| | |
|---|---|
| ID | `ampel` |
| Version | 1.0.0 vom 2026-12-31, Schnittstelle 1.0 |
| Art | Erweiterung, liegt in `custom_components/systempuls_ampel/systempuls/` |
| Zweck | Zeigt mit einer Farbe, wie sehr der Rechner gefordert ist |
| Liest | nichts selbst |
| Braucht | `ram.belegt_prozent` und `cpu.auslastung`, beide freiwillig, ab 0.4 |
| Speicher | `ampel`: Tag, Zähler, wann zuletzt rot |

## Werte

| Wert | Bedeutung |
|---|---|
| `belastung` | Prozent, der höhere Wert von RAM und CPU |
| `stufe` | Text: `gruen`, `gelb` oder `rot` |
| `rot` | an, solange die Stufe rot ist |
| `rot_heute` | wie oft die Ampel heute rot geworden ist |

## Einstellungen

| Einstellung | Vorgabe | Wirkung |
|---|---|---|
| `schwelle_gelb` | 70 % | ab hier gelb |
| `schwelle_rot` | 90 % | ab hier rot |
| `ruhe` | 300 s | Wird die Ampel so kurz nach dem letzten Rot wieder rot, zählt und meldet sie das nicht neu |
| `bewertung` | normal | `normal`: rot ab der zweiten Messung in Folge, bis dahin gelb. `streng`: sofort |
| `melden` | an | Ereignis `rot` auslösen. Gezählt wird auch ohne |

## Für andere Module

- Ereignis `rot` mit `belastung`
- Dienst `stand`, ohne Angaben, liefert alle vier Werte

## Regeln

- Fehlt RAM oder CPU, entscheidet der andere Wert, und das Modul ist „Eingeschränkt“. Fehlen beide, gibt es keine Werte, auch keinen Zähler.
- Wird RAM oder CPU deaktiviert oder entfernt, zählt der letzte Wert ab der nächsten Abfrage nicht mehr.
- Um Mitternacht (Ortszeit) beginnt der Zähler bei 0. Ein Rot, das über Mitternacht andauert, zählt am neuen Tag nicht.
- Neustart, Deaktivieren und Lücken beenden die Ruhe nicht. Dauern sie länger als die Ruhe, zählt ein Rot danach neu.
- Das Diagramm zeigt die letzte Stunde seit dem Start des Moduls. Wo nichts gemessen wurde, bleibt eine Lücke.
