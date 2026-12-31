# Modul ram

Liest, wie viel Arbeitsspeicher der Rechner hat, wie viel davon belegt und wie viel noch zu haben ist. Dazu
kommt der Swap, wenn einer eingerichtet ist. Jede Menge gibt es in MiB und als Anteil in Prozent.

| | |
|---|---|
| **Version** | siehe Versionshistorie, die gültige steht in `modul.json` |
| **Schnittstelle** | 1.0 |
| **Andocken** | einmal je Anlage |

**Dateien:** `modul.json` (Manifest), `texte.json` (Texte in 44 Sprachen), `modul.py` (lesen und rechnen).
Tests: `tests/module/ram/`

## Eingänge und Ausgänge

- **Liest:** `/proc/meminfo`, daraus die Zeilen MemTotal, MemFree, MemAvailable, SwapTotal und SwapFree
- **Liefert:** zehn Werte, Mengen in MiB (angezeigt werden GiB), Anteile in Prozent mit einer Stelle. Ohne Swap
  sind dessen drei Werte `None`. Vollständig in `modul.json`
- **Dienste für andere Module:** keine
- **Ereignisse:** keine
- **Speichert:** nichts

## Abhängigkeiten

Keine.

## Konfiguration

Nur welche Werte es als Entität geben soll. Vorgeschlagen sind gesamt, belegt und verfügbar, die letzten beiden
auch in Prozent. Das lässt sich jederzeit ändern. Swap steht nur zur Auswahl, wenn gerade einer eingerichtet ist.

## Ressourcenbedarf

Eine Abfrage je Intervall in einem Faden, sie öffnet eine Datei. Gemessen auf dem Testrechner: rund 0,07 ms.

## Worauf achten

- **„Belegt“ ist gesamt minus verfügbar, nicht gesamt minus frei.** „Frei“ ist unter Linux fast immer wenig, weil
  ungenutzter Speicher als Cache dient. Wer hier mit „frei“ rechnet, hat Dauerwarnungen auf dem Board.
- **Fehlt eine gebrauchte Zeile oder ist sie defekt, scheitert die ganze Messung, und zwar mit Absicht.** Der
  `KeyError` geht bis zum Main durch, der zeigt für diese Abfrage nichts an und schreibt es einmal ins Log. Ein
  `m.get("SwapFree", 0)` sähe harmlos aus und meldete einen vollen Swap.
- **Die Ausnahme ist SwapTotal:** Fehlt die Zeile oder steht dort 0, gibt es eben keinen Swap.
- **Fremde Zeilen dürfen aussehen, wie sie wollen.** Was keine Zahl hat oder kein gültiges UTF-8 ist, wird
  übergangen.
- **`/proc/meminfo` schreibt „kB“ und meint KiB.** Die Prozente entstehen aus diesen Zahlen, nicht aus den schon
  gerundeten MiB.
- **Den Namen `belegt_prozent` nicht ändern.** Er ist zugleich ein Attribut an „Belegt“ und „Verfügbar“. Das setzt
  der Main aus dem gleichnamigen Wert (`attribute` in `modul.json`), auch wenn der selbst nicht angehakt ist. Das
  Board braucht es für seine Warnung, wenn nur Mengen angehakt sind.

## Empfohlene Tests

- **Nach jeder Änderung:** `pytest tests/module/ram` – 26 Tests, 1 Sekunde
- **Gegen die alte Fassung:** `python tests_extern/zwilling_kern.py` – 3.000 zufällige Veränderungen, rund 20 Sekunden
- **Mit Home Assistant:** nur Mengen anhaken und nachsehen, ob das Attribut `belegt_prozent` dransteht und nicht in
  der Datenbank landet; Swap im Betrieb ausschalten, danach müssen seine Entitäten „nicht verfügbar“ sein

## Bekannte Grenzen

- Gemessen wird der ganze Rechner. Hat der Docker-Container von Home Assistant eine eigene Speichergrenze, steht
  die hier nicht.
- Kernel vor Linux 3.14 kennen MemAvailable nicht, dort liefert das Modul nichts.

## Versionshistorie

- **0.4.0 vom 31.12.2026:** Eigenes Modul, vorher `_ram` in `quelle.py`. Funktion unverändert.
