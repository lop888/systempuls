# Modul datentraeger

Zeigt, wie voll ein Laufwerk ist und wie viel es gerade liest und schreibt. Man dockt es an den Ort an,
an dem das Laufwerk eingehängt ist, etwa `/config`. Zur Wahl stehen nur Laufwerke, die im eigenen
Rechner stecken, keine Netzlaufwerke.

| | |
|---|---|
| **Version** | siehe Versionshistorie, die gültige steht in `modul.json` |
| **Schnittstelle** | 1.0 |
| **Andocken** | mehrfach, je Laufwerk |

**Dateien:** `modul.json` (Manifest), `texte.json` (Texte in 44 Sprachen), `modul.py` (alles andere:
Laufwerke suchen, messen, Auskunft für die Fehlersuche). Tests: `tests/module/datentraeger/`

## Eingänge und Ausgänge

- **Liest:** `/proc/self/mounts` (was wo eingehängt ist), `/proc/diskstats` (Zähler) und die Datei
  `diskseq` unter `/sys/class/block` (Nummer, die ein Laufwerk beim Anstecken bekommt). Nach der
  Belegung fragt es das Laufwerk selbst, mit `statvfs` und `stat`. Geschrieben wird nirgends.
- **Liefert:** gesamt, belegt und frei in MiB, die beiden letzten auch in Prozent. Dazu Lesen und
  Schreiben in MiB/s, beides auch als Summe seit dem Start des Rechners, und die Auslastung, also den
  Anteil der Zeit, in der das Laufwerk beschäftigt war. Lesen, Schreiben und Auslastung gibt es erst ab
  der zweiten Messung. Vollständig in `modul.json`
- **Für die Fehlersuche:** Gerät, Dateisystem und Name in `/proc/diskstats`, wie die letzte Abfrage sie
  vorfand. Ist alles leer, sah sie dort kein lokales Laufwerk. Fehlt nur der Name, gibt es keinen
  Durchsatz, oder das Laufwerk antwortet nicht.
- **Dienste für andere Module:** keine
- **Ereignisse:** keine
- **Speichert:** nichts

## Abhängigkeiten

Keine.

## Konfiguration

Der Nutzer wählt das Laufwerk und danach die Werte. Vorgeschlagen wird `/config`, das Laufwerk von Home
Assistant, angehakt ist alles zur Belegung. Die Werte lassen sich später ändern, das Laufwerk nicht:
Dafür dockt man ein neues Modul an.

## Ressourcenbedarf

Eine Abfrage je Intervall (Vorgabe 30 Sekunden), nach dem Start dazu eine nach 5 Sekunden. Jedes
angedockte Laufwerk liest für sich, jedes in einem eigenen Faden. Auf dem Testrechner dauert eine
Abfrage rund 0,2 ms. Länger braucht nur ein Laufwerk, das erst aufwachen muss.

Dialoge fragen alle Laufwerke zugleich, höchstens 16, und warten je Schritt höchstens 10 Sekunden.

## Worauf achten

- **Ein Laufwerk kann hängen**, etwa eine sterbende Platte oder eine in einem Ordner eines toten
  Netzlaufwerks. Dann kommt der Zugriff nicht zurück, und abbrechen lässt er sich auch nicht. Deshalb
  fasst `lesen()` nur das eigene Laufwerk an, `ziele()` jedes nur über `mit_frist()` und `diagnose()`
  gar keins.
- **Reihenfolge in `lesen()` nicht umstellen.** Der alte Zählerstand kommt ganz am Anfang heraus: Bricht
  die Abfrage danach ab, fehlt die nächste Rate, sonst wäre sie über die Lücke hinweg falsch. Die
  Uhrzeit gehört zu den Zählern und wird direkt vor ihnen genommen. Nach `statvfs` wäre es zu spät: Hing
  das Laufwerk dort zehn Minuten, standen danach einmal 21 statt 1 MiB/s da.
- **Es zählt, was obenauf liegt.** Spätere Zeilen in `/proc/self/mounts` liegen über früheren, deshalb
  wird es von hinten gelesen. Liegt ein Netzlaufwerk über einem lokalen, am selben Ort oder eine Ebene
  höher, träfe jeder Zugriff das Netzlaufwerk und hinge mit dessen Server. Das verdeckte gilt deshalb
  als ausgehängt. Nur die Wurzel `/` verdeckt nichts, ihre Zeile steht oft erst hinter anderen.
- **Pfade so trennen, wie der Kernel sie schreibt:** Zeilen nur am Umbruch, Felder nur am Leerzeichen.
  Er maskiert dort nur Leerzeichen, Tab, Umbruch und Backslash. `splitlines()` und `split()` ohne Angabe
  trennen auch an anderen Zeichen und zerlegen manchen Ordnernamen.
- **Dieselbe Platte ist oft mehrfach eingehängt**, in Home Assistant OS zum Beispiel unter `/config`,
  `/media` und `/share`. In der Auswahl steht sie einmal, mit dem ersten Ort, der antwortet und ein
  Ordner ist. Gefragt wird der Reihe nach und nicht zugleich: Ist sie gefunden, bleibt ein weiterer Ort
  in einem toten Netzlaufwerk unberührt.
- **Gleicher Name, anderes Laufwerk:** Zwei USB-Sticks heißen nacheinander beide `sda`. Gerechnet wird
  nur, wenn auch die `diskseq` dieselbe ist, denn die vergibt Linux bei jedem Anstecken neu. Bei einer
  Partition steht sie eine Ebene höher, beim ganzen Laufwerk.
- **In `/proc/diskstats` heißt es manchmal anders.** Bei LVM und LUKS ist `/dev/mapper/…` eingehängt,
  gezählt wird unter `dm-3`. Dann hilft die Gerätenummer.
- **Prozent wie bei `df`:** bezogen auf belegt plus frei, nicht auf gesamt. ext4 hält einen Teil zurück,
  83 von 100 GiB können deshalb schon 87 % sein. Aus belegt und gesamt lässt sich das nicht ausrechnen,
  darum tragen „Belegt“ und „Frei“ den Anteil auch als Attribut. Das hängt der Main an.
- **Ausgehängt ist keine Störung.** Dann fehlen die Werte, und im Log steht nichts. Gemeldet wird nur
  ein Laufwerk, das sich nicht lesen lässt, einmal am Anfang und einmal am Ende. Fehlt
  `/proc/self/mounts`, geht der Fehler durch bis zum Main.
- **Ohne `/proc/diskstats` oder mit einer defekten Zeile darin** fehlt höchstens der Durchsatz, die
  Belegung bleibt.
- **Der Pfad ist die Kennung.** Er steht so in den Einstellungen der Nutzer. Käme er anders geschrieben
  heraus, fänden vorhandene Module ihr Laufwerk nicht mehr.

## Empfohlene Tests

- **Nach jeder Änderung:** `pytest tests/module/datentraeger` – rund 80 Tests, 5 Sekunden
- **Soll sich an der Funktion nichts ändern:** `python tests_extern/zwilling_laufwerke_netz.py` –
  vergleicht 3.000 Schritte mit Fassung 0.3.9, gut 2 Minuten. Dafür braucht es deren Ordner.
- **Mit Home Assistant:**
  - Einrichten: `/config` ist vorgeschlagen. Liefert es gerade nichts, kommt das nächste Laufwerk dran.
  - Andocken: Schon angedockte fehlen in der Auswahl. Im zweiten Schritt stehen nur Werte, die das
    Laufwerk auch liefert.
  - Aushängen und wieder einhängen: Die Entitäten sind so lange „nicht verfügbar“. Lesen, Schreiben und
    Auslastung kommen ein Intervall später wieder als die übrigen.
  - Ein Laufwerk hängt: Nach 5 Sekunden fehlen nur dessen Werte. Dialoge gehen nach 10 Sekunden auf.
  - „Belegt“ und „Frei“ nennen `belegt_prozent` als Attribut.

## Bekannte Grenzen

- **Kein Durchsatz bei ZFS und bei btrfs auf LVM oder LUKS.** Dort passen weder Name noch Gerätenummer
  zu einer Zeile in `/proc/diskstats`. Der Dialog bietet dann nur die Belegung an.
- **Nach einer Lücke** fehlen Lesen, Schreiben und Auslastung einmal ein Intervall lang, auch wenn
  dasselbe Laufwerk zurückkommt.
- **„Gelesen gesamt“ und „Geschrieben gesamt“ springen**, wenn am selben Pfad ein anderes Laufwerk
  steckt. Die Langzeitstatistik zählt den Unterschied mit.
- **Vor Linux 5.15** gibt es keine `diskseq`. Ein Tausch gleichnamiger Laufwerke zwischen zwei Abfragen
  fällt dort nicht auf.
- **Von Hand verschobene Einhängepunkte** (`mount --move`, `mount --beneath`) stehen in
  `/proc/self/mounts` nicht in der Reihenfolge, in der sie übereinanderliegen.
- **In Docker** gibt es nur Laufwerke, die in den Container eingebunden sind.

## Versionshistorie

- **0.4.0 vom 31.12.2026:** Eigenes Modul, vorher in `quelle.py`. Funktion unverändert, neu ist die
  Auskunft für die Fehlersuche.
