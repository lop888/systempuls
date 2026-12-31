# Belastungsampel für Systempuls

Ein kleines Modul für [Systempuls](https://github.com/lop888/systempuls): Es nimmt die Werte von RAM und CPU und zeigt mit Grün, Gelb oder Rot, wie sehr der Rechner gefordert ist. Was es genau tut, steht im [Steckbrief](STECKBRIEF.md).

Zugleich ist es die **Kopiervorlage** für eigene Module. Der ganze Ordner taugt so, wie er ist, als eigenes GitHub-Projekt. Die Anleitung dazu ist `docs/MODUL_ENTWICKELN.md` bei Systempuls.

## Installieren

1. In HACS als benutzerdefiniertes Repository (Typ „Integration“) hinzufügen und herunterladen. Oder den Ordner `custom_components/systempuls_ampel` nach `/config/custom_components/` kopieren.
2. In Systempuls auf der Verwaltungsseite „Nachsehen“ drücken, das Modul freigeben und hinzufügen.

## Was liegt wo?

```
custom_components/systempuls_ampel/
  manifest.json         macht den Ordner zu einer Integration, damit HACS ihn kennt
  __init__.py           leer bis auf eine Beschreibung
  systempuls/           das eigentliche Modul
    modul.json          was es ist: Werte, Einstellungen, Abhängigkeiten
    texte.json          wie es heißt, je Sprache
    modul.py            was es tut
    __init__.py
tests/                  Prüfungen, kommen nicht mit zum Nutzer
hacs.json               für HACS
STECKBRIEF.md           was das Modul verspricht
```

## Ein eigenes Modul daraus machen

1. **Umbenennen.** Den Ordner `systempuls_ampel` und in `manifest.json` `domain`, `name`, `codeowners` und die beiden Adressen. In `modul.json` die `id`, sie bleibt danach für immer gleich. In `hacs.json` den Namen. In den Tests `systempuls_ampel`, `ampel` und `load_light`: So heißen die Entitäten, nach dem englischen Namen in `texte.json`.
2. **modul.json:** Werte, Einstellungen, Aktionen und Abhängigkeiten eintragen. Was man nicht braucht, fällt weg. Der Schlüssel unter `speicher` muss einmalig sein, am besten ist es die ID.
3. **texte.json:** zu jedem Schlüssel einen Namen, mindestens auf Englisch.
4. **modul.py:** Ein Modul, das selbst misst, braucht oft nur `lesen()`. Dann entfallen `kann()`, `daten_empfangen()` und `daten_abfragen()`: Die gibt es hier nur, weil die Ampel von den Werten anderer lebt.
5. **STECKBRIEF.md und README.md** anpassen, eine Lizenz dazulegen.

## Prüfen

Die Tests brauchen die Hilfen aus dem Projekt Systempuls. Deshalb liegt dieser Ordner beim Prüfen darin und heißt `beispiel`:

```
git clone https://github.com/lop888/systempuls
cd systempuls
git clone https://github.com/dein-name/systempuls_ampel beispiel   # entfällt bei der Vorlage
pip install -r requirements_test.txt
python -m pytest beispiel/tests
```

- `test_modul.py` prüft die Regeln auf dem Prüfstand, ohne Home Assistant und in Millisekunden. Damit fängt man an.
- `test_im_main.py` lässt das Modul im echten Systempuls laufen, von der Freigabe bis zum Entfernen. Dort steht auch die Prüfung, ob es den Vertrag einhält.

## Veröffentlichen

1. Neue Version in `modul.json` (`version`, `datum`), in `manifest.json` und im Steckbrief eintragen.
2. Auf GitHub ein Release mit dieser Version anlegen. HACS holt sich den Ordner unter `custom_components/` von selbst, eine ZIP-Datei ist nicht nötig.
3. Beim Nutzer erscheint nach dem Update und „Nachsehen“ der Knopf „Aktualisieren“. Weil sich Dateien geändert haben, ist das zugleich die neue Freigabe. Home Assistant muss dafür nicht neu starten.
