# Modul netzwerk

Zeigt, was über einen Netzwerkanschluss läuft: wie schnell er gerade empfängt und sendet, wie viel es
seit dem Start des Rechners war und wie viel Prozent der Leitung das sind. Man dockt es an den Namen des
Anschlusses an, etwa `end0`.

| | |
|---|---|
| **Version** | siehe Versionshistorie, die gültige steht in `modul.json` |
| **Schnittstelle** | 1.0 |
| **Andocken** | mehrfach, je Anschluss |

**Dateien:** `modul.json` (Manifest), `texte.json` (Texte in 44 Sprachen), `modul.py` (alles andere:
Anschlüsse suchen, messen, Auskunft für die Fehlersuche). Tests: `tests/module/netzwerk/`

## Eingänge und Ausgänge

- **Liest:** `/proc/net/dev` (Zähler), `/proc/net/route` (Weg ins Internet, nur für Auswahl und
  Fehlersuche) und unter `/sys/class/net/<Name>` die Dateien `speed` (Linkgeschwindigkeit) und `ifindex`
  (Nummer des Anschlusses). Gibt es dort auch `device`, steckt eine echte Karte dahinter. Geschrieben
  wird nirgends.
- **Liefert:** Empfangen und Senden in Mbit/s und in Prozent der Linkgeschwindigkeit, beides auch als
  Summe in MiB, dazu die Linkgeschwindigkeit in Mbit/s. Empfangen und Senden gibt es erst ab der zweiten
  Messung, Prozent nur, wenn der Anschluss seine Geschwindigkeit nennt. Vollständig in `modul.json`
- **Für die Fehlersuche:** Nummer und Tempo so, wie der Kernel sie bei der letzten Abfrage nannte, und
  ob der Anschluss gerade der Weg ins Internet ist. Nur für das Letzte liest es dann zwei Dateien aus
  `/proc`.
- **Dienste für andere Module:** keine
- **Ereignisse:** keine
- **Speichert:** nichts

## Abhängigkeiten

Keine.

## Konfiguration

Der Nutzer wählt den Anschluss und danach die Werte. Vorgeschlagen wird der Weg ins Internet, angehakt
sind Empfangen und Senden, beides auch gesamt. Die Werte lassen sich später ändern, der Anschluss nicht:
Dafür dockt man ein neues Modul an.

## Ressourcenbedarf

Eine Abfrage je Intervall (Vorgabe 30 Sekunden), nach dem Start dazu eine nach 5 Sekunden. Jeder
angedockte Anschluss liest für sich, jeder in einem eigenen Faden. Auf dem Testrechner dauert eine
Abfrage rund 0,05 ms.

## Worauf achten

- **Reihenfolge in `lesen()` nicht umstellen.** Der alte Zählerstand kommt ganz am Anfang heraus: Bricht
  die Abfrage danach ab, fehlt die nächste Rate, sonst wäre sie über die Lücke hinweg falsch. Die
  Uhrzeit gehört zu den Zählern und wird direkt nach ihnen genommen.
- **Gleicher Name, anderer Anschluss:** Ein VPN oder USB-Adapter kommt unter dem alten Namen mit einem
  anderen Zähler wieder. Gerechnet wird nur, wenn auch die Nummer aus `ifindex` dieselbe ist, denn die
  vergibt Linux jedes Mal neu. Ohne sie standen dort bis zu 39.200 Mbit/s.
- **Springt ein Zähler zurück**, fehlt die Rate einmal, auch wenn es nur einer von beiden war. Negativ
  wird sie nie.
- **In `speed` steht nicht immer ein Tempo.** WLAN und virtuelle Karten geben beim Lesen einen Fehler
  oder -1, ein getrenntes Kabel auch. Es zählt nur eine Zahl über 0. Sonst fehlen die Prozentwerte, die
  Raten bleiben.
- **„Internet“ steht am Anschluss mit der Standardroute.** Ziel und Maske müssen beide 0 sein: Manche
  VPN, etwa OpenVPN, legen `0.0.0.0/1` und `128.0.0.0/1` darüber, und das erste fängt genauso an. Bei
  mehreren zählt die kleinste Metrik. Sind zwei gleich gut, steht „Internet“ an keinem, denn es wäre
  geraten. Gesperrte Routen haben statt eines Namens ein `*`, deshalb zählen nur Anschlüsse, die auch in
  `/proc/net/dev` stehen.
- **Reihenfolge der Auswahl:** erst der Weg ins Internet, dann echte Karten, dann virtuelle, jeweils
  nach dem Alphabet. Sie entscheidet auch, was die Einrichtung andockt: das erste, das Werte liefert.
- **`lo` und `veth…` fehlen absichtlich.** `lo` ist der Rechner selbst, und Docker legt für jeden
  Container ein `veth` mit neuem Namen an.
- **Prozent mit zwei Stellen:** An einem Gigabit-Anschluss sind 1 Mbit/s nur 0,1 %. Mit einer Stelle
  stand dort fast immer 0,0.
- **Das Modul meldet selbst keine Störung.** Ist der Anschluss weg oder seine Zeile defekt, fehlen seine
  Werte, mehr nicht. Fehlt die ganze Tabelle, geht der Fehler durch bis zum Main, und der meldet ihn.
  Ohne Routentabelle steht „Internet“ nirgends, sonst ändert sich nichts.
- **Der Name ist die Kennung.** Er steht so in den Einstellungen der Nutzer.

## Empfohlene Tests

- **Nach jeder Änderung:** `pytest tests/module/netzwerk` – rund 60 Tests, 2 Sekunden
- **Soll sich an der Funktion nichts ändern:** `python tests_extern/zwilling_laufwerke_netz.py` –
  vergleicht 3.000 Schritte mit Fassung 0.3.9, gut 2 Minuten. Dafür braucht es deren Ordner.
- **Mit Home Assistant:**
  - Einrichten: Der Weg ins Internet ist vorgeschlagen. Liefert er gerade nichts, kommt der nächste
    dran.
  - Andocken: Schon angedockte fehlen in der Auswahl. Linkgeschwindigkeit und Prozent stehen nur zur
    Wahl, wenn der Anschluss sein Tempo nennt.
  - Anschluss weg und wieder da: Die Entitäten sind so lange „nicht verfügbar“. Empfangen und Senden
    kommen ein Intervall später wieder als die übrigen.
  - Zähler springt zurück: „Empfangen“ ist einmal „nicht verfügbar“, auch wenn man kurz nach einer
    Abfrage von Hand aktualisiert.

## Bekannte Grenzen

- **„Internet“ kennt nur IPv4.** Fehlt das, steht es an keinem Anschluss.
- **Legt ein VPN nur zwei halbe Routen über die normale**, bleibt „Internet“ am Anschluss dahinter,
  obwohl der Verkehr durch das VPN geht. Er läuft dann über beide.
- **Zusammenzählen geht schief:** Was Container übertragen, läuft über `hassio` oder `docker0` und noch
  einmal über den echten Anschluss.
- **In Docker** sieht man die Anschlüsse des Rechners nur mit `network_mode: host`, sonst die des
  Containers.
- **In virtuellen Maschinen** fehlt meist die Linkgeschwindigkeit und mit ihr die Prozentwerte.
- **Nach einer Lücke** fehlen Empfangen und Senden einmal ein Intervall lang.
- **Die Summen** beginnen nach einem Neustart des Rechners bei 0. Die Langzeitstatistik von Home
  Assistant rechnet richtig weiter.

## Versionshistorie

- **0.4.0 vom 31.12.2026:** Eigenes Modul, vorher in `quelle.py`. Funktion unverändert, neu ist die
  Auskunft für die Fehlersuche.
