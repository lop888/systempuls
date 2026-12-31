# Modul board

Zeigt die angedockten Werte auf einer Seite in der Seitenleiste und als Karte für eigene Dashboards, in acht
Designs. Das Board läuft ganz im Browser. Dieser Teil in Python meldet es nur an und misst selbst nichts.

| | |
|---|---|
| **Version** | siehe Versionshistorie, die gültige steht in `modul.json` |
| **Schnittstelle** | 1.0 |
| **Andocken** | einmal je Anlage, als Einstellung am Zahnrad statt als eigenes Modul |

**Dateien:** `modul.json` (Manifest), `texte.json` (Texte der Einstellung in 44 Sprachen), `modul.py` (anmelden) und
`www/`: `systempuls-board.js` (Werte holen, Seite, Karte), je Design eine Datei in `designs/`, je Sprache eine in
`sprachen/`, dazu die `schriften/`. Tests: `tests/module/board/`

## Eingänge und Ausgänge

- **Liest:** nichts vom Rechner. Im Browser holt es sich die Entitäten von Systempuls und für die CPU-Kurve die
  Aufzeichnung der letzten Stunde
- **Liefert:** keine Werte. Beim Main meldet es seine Dateien, das Skript und je nach Einstellung die Seite an
- **Dienste für andere Module:** keine
- **Ereignisse:** keine
- **Speichert:** nichts. Welches Design jemand auf der Seite umstellt, merkt sich nur dessen Browser

## Abhängigkeiten

Keine Pflicht. Es zeigt, was die Module ram, cpu, temperatur, datentraeger, netzwerk und laufzeit an Entitäten
haben. Fehlt eines, fehlt sein Abschnitt.

## Konfiguration

Eine Einstellung, `board`: „aus“ (Vorgabe), eines der acht Designs oder „karte“. Bei „aus“ lädt der Browser nichts
davon, bei „karte“ gibt es keine Seite in der Seitenleiste. Ändern lässt sie sich jederzeit, das Modul startet dafür
neu.

## Ressourcenbedarf

Auf dem Rechner nichts außer dem Ausliefern der Dateien. Im Browser höchstens 30 Bilder je Sekunde, und Bewegung nur,
solange man das Board sieht und sie nicht abgeschaltet hat.

## Worauf achten

**Beim Ändern**

- **Ein neues Design steht an sechs Stellen:** als Datei in `www/designs/`, in `DESIGNS` in `systempuls-board.js`, in
  `DESIGNS` in `modul.py`, in den Optionen in `modul.json` und mit seinem Namen je Sprache in `texte.json` und in
  `www/sprachen/`. Danach `python3 -I tools/texte.py` laufen lassen. Fehlt eine, melden es die Tests.
- **Texte stehen als `t("Deutsch", "English")` im Code.** Der englische ist der Schlüssel in `www/sprachen/`. Wer ihn
  ändert, ändert ihn auch dort in allen 42 Dateien.
- **Nicht umbenennen:** die Elemente `systempuls-board` (steht in den Dashboards der Nutzer), `systempuls-seite` und
  den Seitenpfad `systempuls` (stehen in Lesezeichen und bei der Anmeldung).
- **Das Board kennt die Werte an ihrem Namen,** etwa `ram_belegt_prozent`. Wer in einem anderen Modul einen Wert
  umbenennt, muss `systempuls-board.js` mitziehen. Python merkt davon nichts.
- **Welche Fühler „CPU“ heißen,** muss zu `CPU_FUEHLER` im Modul temperatur passen. `test_jede_cpu_heisst_auch_so`
  liest die Liste dort nach.
- **Der Browser behält die Dateien lange.** Neu holt er sie erst mit einer anderen Versionsangabe hinter der Adresse
  („?v=…“), die hängt der Main an. Beim Ausprobieren deshalb den Zwischenspeicher leeren.
- **Neuladen darf die Seite nicht abmelden,** sonst springt sie weg, wenn sie jemand offen hat. Abgemeldet wird erst
  beim Ausschalten, Deaktivieren und Entfernen. Das macht der Main.
- **Nichts von außen laden.** Schriften liegen bei, ein Test sucht nach fremden Adressen.

**So gewollt, auch wenn es wie ein Fehler aussieht**

- Belegter Anteil: Es gilt der erste, der gerade misst, in dieser Reihenfolge: „Belegt Prozent“, 100 minus „Frei
  Prozent“ (beim RAM „Verfügbar Prozent“), das Attribut `belegt_prozent`, die Rechnung aus belegt und frei, beim RAM
  auch mit „gesamt“. Bei Laufwerken wird mit „gesamt“ nicht gerechnet, weil manche einen Teil zurückhalten. Dort steht
  dann „– %“.
- Ohne Verbindung bleiben die letzten Werte noch 5 Sekunden stehen, sonst flackerte alles bei jedem Aussetzer im WLAN.
  Liegt die Seite im Hintergrund, läuft diese Frist nicht.
- War die Karte weniger als 10 Sekunden weg, holt sie ihre Kurve nicht neu.
- Lücken in der CPU-Kurve erkennt das Board an „HA gestartet“. Ist der Wert nicht angehakt, zieht es den letzten
  Messwert durch.
- Sind nur die Kerne angehakt, ist ihr Durchschnitt die CPU-Last, ausgeblendete zählen mit. Ist die Auslastung selbst
  ausgeblendet, bleibt sie weg, und die Kerne ersetzen sie nicht.
- Das Netzwerk warnt nur mit „Empfangen Prozent“ oder „Senden Prozent“.
- Nicht jeder angehakte Wert kommt aufs Board, und der Platz für Anschlüsse ist je Design begrenzt. Gewarnt wird für
  alle.
- Armaturenbrett und Aquarium zeigen Warnungen als Lampe oder Farbe. Text gibt es dort nur, wenn etwas nicht
  antwortet.
- Alles läuft von links nach rechts, auch wenn Home Assistant auf Hebräisch steht.

## Empfohlene Tests

- **Nach jeder Änderung an Python oder den Texten:** `pytest tests/module/board` – 63 Tests, 2 Sekunden
- **Nach jeder Änderung in `www/`:** `python -m pytest --noconftest tests/module/board/test_board_browser.py` in einer
  Umgebung nur mit pytest und Playwright – 423 Tests, gut 4 Minuten
- **Mit Home Assistant:** alle Einstellungen durchschalten und nachsehen, ob Seite und Karte kommen und gehen; bei
  offener Seite ein Modul ändern, sie darf nicht wegspringen; ohne Oberfläche starten

## Bekannte Grenzen

- Geprüft in Chromium. Safari, Firefox und die App von Home Assistant nicht.
- Übersetzt von einer KI, außer Deutsch hat das noch niemand gegengelesen, der die Sprache spricht.
- Steht in der Einstellung ein Design, das es nicht gibt, etwa nach der Rückkehr zu einer älteren Fassung, bleibt die
  Karte, und die Seite fehlt.

## Versionshistorie

- **0.4.0 vom 31.12.2026:** Eigenes Modul, vorher `board.py`, `BOARD_DESIGNS` in `const.py` und der Ordner `www/`. Die
  Dateien für den Browser sind bis auf zwei Kommentare gleich. Das An- und Abmelden macht jetzt der Main.
