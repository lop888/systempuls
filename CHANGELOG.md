# Changelog

Neueste Version oben.

## 0.2.2 – 2026-12-22

**Behoben**

- Antwortete ein Laufwerk oder Fühler nicht mehr, blieben alle Werte unbemerkt auf dem letzten Stand
  stehen. Jetzt sind nach 5 Sekunden nur dessen Werte „nicht verfügbar“, alle anderen laufen weiter.
- Gemessen werden nur noch angedockte Fühler. Bisher wurde jeder gefundene Fühler abgelesen, was
  manche Festplatten am Einschlafen hindert.
- Wurde kurz nach einer Abfrage von Hand oder per Automation aktualisiert, fehlten die Raten von
  Netzwerk und Laufwerk bis zur nächsten Abfrage.
- Temperaturfühler mit gleichem Namen werden jetzt alle angeboten, auch wenn ein Chip zwei Fühler
  gleich nennt.
- Verschwindet ein Fühler während der Auswahl, kommt ein Hinweis statt eines unbekannten Fehlers.

**Geändert**

- Laufzeiten zeigen zwei Nachkommastellen. Kurz nach einem Start stand dort sonst „0,0 Tage“.

## 0.2.1 – 2026-12-22

Erste Version auf GitHub.

**Behoben**

- Laufwerke mit Umlauten im Namen (z. B. `/media/Müllers Platte`) wurden nicht angeboten.
- Manche CPU-Treiber melden statt des Takts einen Text. Dadurch war das ganze Modul CPU nicht lesbar.
- Fällt von zwei gleichen Temperaturfühlern (z. B. zwei NVMe) einer aus, bleibt der andere lesbar.
- Wurde die Einrichtung mittendrin abgebrochen (Seite neu geladen), ließ sie sich erst nach einem
  Neustart von Home Assistant wieder öffnen.

**Neu**

- Module und Entitäten heißen auf Installationen, die nicht deutsch eingestellt sind, englisch.
- Eigenes Symbol, Links zu Anleitung und Fehlermeldung.
- Mindestversion Home Assistant 2026.8.

## 0.2.0 – 2026-12-22 (nicht veröffentlicht)

- Modul **Datenträger:** Belegung, Lesen und Schreiben, Gesamtzähler und Auslastung je Laufwerk.
- Modul **Netzwerk:** Empfangen und Senden, Gesamtzähler, Linkgeschwindigkeit und Auslastung je
  Anschluss.

## 0.1.0 – 2026-12-22 (nicht veröffentlicht)

- Erste Fassung mit den Modulen RAM, CPU, Temperatur (samt Max/Min 7 Tage) und Laufzeit, jeder Wert
  einzeln wählbar.
