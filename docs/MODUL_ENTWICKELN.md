# Ein Modul für Systempuls entwickeln

Ein Modul misst oder tut etwas, der Main kümmert sich um den Rest: Dialoge, Entitäten, Zeitlimits, Neustarts, Speichern, Verwaltungsseite. Am Main und an anderen Modulen ändert sich dafür nichts.

Eine fertige Vorlage liegt in `beispiel/`. Am schnellsten geht es, sie zu kopieren und umzubauen.

## Wohin damit?

| | Mitgeliefertes Modul | Erweiterung |
|---|---|---|
| Ordner | `custom_components/systempuls/module/<id>/` | `custom_components/<name>/systempuls/` |
| Kommt mit | jedem Update von Systempuls | einer eigenen kleinen Integration, etwa über HACS |
| Übersteht ein Update von Systempuls | ja, ist ja Teil davon | ja, liegt in einem eigenen Ordner |
| Freigabe durch den Nutzer | nein | ja, einmal je Fassung |
| Import | `from ...gemeinsam import Modul` | `from custom_components.systempuls.gemeinsam import Modul` |

Wer nicht am Projekt Systempuls selbst arbeitet, baut immer eine Erweiterung. In den Ordner von Systempuls Kopiertes wäre nach dem nächsten Update weg.

## Die drei Dateien

### modul.json: was das Modul ist

Das kleinste gültige Beispiel:

```json
{
  "id": "wuerfel",
  "version": "1.0.0",
  "datum": "2026-12-31",
  "schnittstelle": "1.0",
  "werte": [{"key": "zahl", "symbol": "mdi:dice-5"}]
}
```

| Feld | Bedeutung |
|---|---|
| `id` | Eindeutig, nur kleine Buchstaben und Ziffern. Bleibt für immer gleich |
| `version`, `datum` | Eigene Version des Moduls und ihr Datum (JJJJ-MM-TT) |
| `schnittstelle` | Gegen welche Schnittstelle es gebaut ist, siehe unten |
| `werte` | Was sich als Entität anlegen lässt, siehe unten |
| `einstellungen` | Felder im Dialog, siehe unten |
| `ziel` | Wenn sich der Nutzer aussucht, woran das Modul hängt (Laufwerk, Gerät). `{"feld": "platte"}` nennt den Namen, unter dem die Wahl gespeichert wird. `"aenderbar": true` erlaubt, sie später zu ändern |
| `mehrfach` | `true`: lässt sich je Ziel einmal andocken |
| `zwei_messungen` | `true`: Manche Werte gibt es erst ab der zweiten Abfrage (Raten). Der Main fragt dann nach 5 Sekunden noch einmal |
| `aktionen` | Namen von Knöpfen auf der Verwaltungsseite |
| `speicher` | Schlüssel, unter denen sich das Modul etwas merkt. Keine zwei Module dürfen denselben haben, am besten steht die ID davor |
| `abhaengigkeiten` | Was es von anderen Modulen braucht, siehe unten |
| `ressourcen` | Nur zur Anzeige: was es liest |
| `einbindung` | Nur für mitgelieferte Module. Eine Erweiterung lässt es weg |
| `reihe` | Kleinere Zahlen stehen weiter oben, Vorgabe 100 |
| `nicht_aufzeichnen` | Attribute, die nicht in die Datenbank sollen |

Unbekannte Felder sind ein Fehler, damit Tippfehler auffallen.

**Ein Wert** hat mindestens `key`. Dazu nach Bedarf: `einheit`, `anzeige_einheit` (Home Assistant rechnet um), `klasse` (`device_class` wie `temperature`), `stellen` (Nachkommastellen), `symbol`, `standard: false` (nicht von Anfang an angehakt), `binaer: true` (an/aus, liefert `true` oder `false`), `attribute` (Namen von Zusatzangaben), `je` (je Teil eine Entität, siehe unten). `statistik` ist `messwert` (Vorgabe), `zaehler` (läuft nur hoch, darf aber wieder bei 0 anfangen) oder `keine`. **Text statt Zahl geht nur mit `"statistik": "keine"` und ohne Einheit, Klasse und Stellen.**

**Je Teil eine Entität:** Mit `"je": "unterordner"` liefert das Modul für diesen Wert `{Teil: Messwert}`, etwa `{"backups": 1200, "media": 300}`. Damit die Entitäten verschieden heißen, gehört in texte.json `"namen": {"groesse": "Größe {unterordner}"}` dazu. Kommt im Betrieb ein Teil dazu, legt der Main die Entität an. Verschwindet einer, bleibt sie als „nicht verfügbar“ stehen, bis der Nutzer sie löscht.

**Eine Einstellung** hat `key`, `art` (`zahl`, `text`, `schalter`, `auswahl`) und `vorgabe`. Bei Zahlen gehen `min`, `max`, `schritt`, `einheit`, bei einer Auswahl gehört `optionen` dazu. Der Main prüft jede Eingabe dagegen. Im Modul steht sie in `self.einstellungen`.

### texte.json: wie es heißt

Je Sprache ein Block, `en` sollte dabei sein. Fehlt eine Sprache, gilt Englisch.

```json
{
  "de": {
    "name": "Würfel",
    "werte": {"zahl": "Augenzahl"},
    "einstellungen": {"seiten": {"name": "Seiten", "hilfe": "Wie viele Seiten der Würfel hat"}},
    "aktionen": {"werfen": "Noch einmal werfen"},
    "ereignisse": {"sechs": "Eine Sechs"},
    "texte": {"glueck": "Schon {n} Sechsen"}
  }
}
```

Weitere Schlüssel: `ziel` (Beschriftung der Auswahl), `hinweis` (Satz über dem Dialog), `fehler`, `pruefpunkte` (Namen im Selbsttest), `namen` (wenn eine Entität anders heißen soll als ihr Haken), bei einer Auswahl `einstellungen.<key>.optionen`. Unter `texte` steht, was das Modul selbst mit `self.main.text("glueck", n=3)` holt.

Mitgelieferte Module brauchen alle 44 Sprachen, dazu `modul` und `hinzufuegen`. Danach `python3 -I tools/texte.py` laufen lassen.

### modul.py: was es tut

```python
import random

from custom_components.systempuls.gemeinsam import Modul


class Wuerfel(Modul):
    def lesen(self):
        return {"zahl": random.randint(1, 6)}


MODUL = Wuerfel
```

Weitere eigene Dateien importiert man relativ, etwa `from .rechnen import summe`. Das `__init__.py` der Integration drumherum führt Systempuls nicht aus.

Mehr braucht es oft nicht. Alles andere hat eine brauchbare Vorgabe und lässt sich überschreiben:

| Methode | Wann | Zu beachten |
|---|---|---|
| `__init__(main, ziel, einstellungen)` | initialisieren | nur merken, nichts anfangen |
| `starten()` | einmal je Start | höchstens 30 s. Gespeichertes übernehmen, Takte anlegen |
| `lesen()` | bei jeder Abfrage | darf blockieren, läuft in einem eigenen Faden. `None` heißt „kein Messwert“ |
| `daten_abfragen()` | statt `lesen()` | für Geräte im Netz, mit `self.main.sitzung()`, und für Module, die nur mit den Werten anderer rechnen. Höchstens 5 s, mit `ZEITLIMIT_ABFRAGE = …` bis zu 15. So lange warten die anderen Module mit |
| `daten_bereitstellen(gemessen)` | nach jeder Abfrage | macht daraus, was angezeigt wird, auch mit Attributen: `Daten(werte, attribute)`. Bei `None` ist die Abfrage gescheitert |
| `daten_empfangen(lieferung)` | neue Werte eines anderen Moduls | nur mit `abhaengigkeiten` |
| `ereignis_empfangen(von, name, daten)` | Ereignis eines anderen Moduls | nur mit `abhaengigkeiten` |
| `konfigurieren(einstellungen)` | der Nutzer hat etwas geändert | `True`: übernommen, dafür `self.einstellungen = einstellungen` setzen. `False` (Vorgabe): Der Main startet das Modul neu |
| `status_abfragen()` | nach jeder Abfrage | `None` oder ein Satz, was nur eingeschränkt geht. Fehlt mehrmals hintereinander ein angehakter Wert, steht dort stattdessen, welcher |
| `selbsttest()` | auf Knopfdruck | Liste von `Pruefpunkt(name, gut, text)`. Ändert nichts |
| `diagnose()` | auf Knopfdruck | einfache Werte für die Fehlersuche, nichts Persönliches |
| `ansicht()` | solange die Seite offen ist | Liste aus `Status`, `Hinweis`, `Tabelle`, `Diagramm` |
| `aktion(name)` | Knopf gedrückt | höchstens 30 s, gibt auf Wunsch einen Satz zurück. Die Entitäten ziehen mit der nächsten Abfrage nach |
| `stoppen()` | vor jedem Ende | höchstens 10 s. Letzten Stand sichern |
| `entfernen()` | nach `stoppen()`, wenn es abgedockt wird | der Main löscht Gespeichertes selbst |

Für die Einrichtung ruft der Main Klassenmethoden, ohne dass das Modul läuft: `ziele()`, `zielname(ziel)`, `kann(ziel)`, `teile(wert)`, `ziele_umziehen(ziele)`. Die Vorgabe von `kann()` misst einmal und bietet nur Werte an, die dabei etwas geliefert haben. **Kann `lesen()` allein nichts liefern**, etwa weil es auf Daten eines anderen Moduls wartet, muss `kann()` selbst sagen, was es gibt. Das gilt auch für Raten, die erst mit der zweiten Messung da sind.

**Geht etwas nicht,** wirf in `lesen()` einen `OSError` mit einem Satz, den der Nutzer versteht: `raise OSError("Der Ordner media ist weg")`. Er steht dann als „Nicht lesbar: …“ auf der Seite, und die nächste Abfrage versucht es wieder. `stoerung()` ist für Teile gedacht, die ausfallen, während der Rest weiterläuft.

**Dauert das Messen länger als ein paar Sekunden,** mach es nicht in der Abfrage: Leg in `starten()` mit `regelmaessig()` einen eigenen Takt an, der mit `im_faden()` misst und das Ergebnis im Modul ablegt. `daten_abfragen()` gibt dann nur noch das letzte Ergebnis zurück und hält niemanden auf.

## Was der Main anbietet

Über `self.main`, vollständig beschrieben in `gemeinsam/modul.py` (Klasse `Umgebung`):

- **Arbeiten:** `im_faden(funktion, …)`, `regelmaessig(sekunden, tun)`, `spaeter(sekunden, tun)`, `sitzung()`
- **Merken:** `gespeichert`, `sichern(inhalt, nach)`, `sofort_sichern(inhalt)`, `unbrauchbar()`. Der Inhalt ist immer `{Schlüssel aus "speicher": was du willst}`
- **Melden:** `stoerung(was, grund)`, `ereignis_melden(name, …)`
- **Andere Module:** `dienst_anbieten(name, funktion)`, `dienst_rufen(modul, name, …)`
- **Oberfläche:** `dateien_ausliefern()`, `skript_laden(adresse)`, `seite_anmelden(…)`, `text(schluessel, …)`, `ortszeit(zeitstempel)`
- **Angaben:** `angehakt`, `intervall`, `sprache`

Alles, was ein Modul hierüber anlegt, räumt der Main beim Stoppen weg.

Dazu gibt es fertige Helfer: `gemeinsam/linux.py` liest `/proc` und `/sys` (in Tests mit `WURZEL` umlenkbar), `gemeinsam/raten.py` rechnet Zähler in Raten um, `gemeinsam/frist.py` begrenzt einzelne Zugriffe. Auch sie gehören zur Schnittstelle.

## Mit anderen Modulen reden

Nie direkt, immer über den Main:

```json
"abhaengigkeiten": {
  "ram": {"pflicht": false, "ab": "0.4", "werte": ["belegt_prozent"], "ereignisse": []}
}
```

`pflicht` ist ohne Angabe `true`: Fehlt das andere Modul, wartet dieses. Mit `false` läuft es auch allein. Nach jeder Abfrage des anderen kommen die genannten Werte in `daten_empfangen()` an, noch bevor das eigene Modul selbst abgefragt wird. Dafür muss der Nutzer sie nicht angehakt haben. Welche Werte ein Modul hat, steht in seiner modul.json. Lässt es sich mehrfach andocken, sagt `lieferung.ziel`, von welchem es kommt, bei Datenträgern etwa der Einhängepunkt `/config`.

- Startet dein Modul, bekommt es sofort, was die anderen zuletzt gemessen haben.
- Hat das andere gerade keinen Messwert oder wird es deaktiviert, entfernt oder an ein anderes Ziel gehängt, kommt eine Lieferung mit leeren `werte`. Vergiss dann den alten Wert. Neu gerechnet wird mit der nächsten Abfrage.
- Startet das andere nur neu, geschieht nichts, der letzte Wert gilt so lange weiter.
- Rechnest du nur mit fremden Werten, tu das in `daten_abfragen()` und überschreib `kann()`.

Zwei Module dürfen sich nicht gegenseitig brauchen, auch nicht über Umwege.

## Was nicht geht

Der Main liest jede Python-Datei, bevor er sie lädt, und lehnt das Modul ab, wenn es

- etwas anderes importiert als die Standardbibliothek, `aiohttp`, `systempuls.gemeinsam` und eigene Dateien,
- `threading`, `multiprocessing`, `importlib`, `eval`, `exec` oder `asyncio.create_task` benutzt (dafür gibt es `im_faden`, `regelmaessig`, `spaeter`),
- eigene Dateien erst innerhalb einer Funktion importiert,
- über `self.main` etwas benutzt, das nicht zum Vertrag gehört.

Das hält die Module auseinander. Ein Schutz vor böswilligem Programmcode ist es nicht: Eine Erweiterung läuft mit allen Rechten von Home Assistant. Deshalb fragt Systempuls vorher und nach jeder Änderung der Dateien wieder.

## Was es noch nicht gibt

- **Werte, die fehlen dürfen:** Ein angehakter Wert ohne Messwert macht das Modul „Eingeschränkt“, auch wenn er zu Recht fehlt. Nimm ihn mit `"standard": false` nicht von Anfang an dazu.
- **Ziele zum Eintippen:** `ziele()` ist eine Auswahl, keine freie Eingabe.
- **Übersetzte Textwerte:** Eine Entität zeigt genau den Text, den das Modul liefert. Für Automationen ist das gut, denn er ist in jeder Sprache gleich.
- **Felder gegeneinander prüfen** (Gelb unter Rot): Der Dialog prüft jedes Feld für sich. Passt etwas nicht zusammen, sag es mit `Hinweis` in `ansicht()`.
- **Sprache:** `self.main.text()` liefert die Sprache von Home Assistant, nicht die des Betrachters.

## Wenn etwas schiefgeht

| Was passiert | Was der Main tut |
|---|---|
| `OSError`, `ValueError`, `LookupError`, `ArithmeticError`, Netzfehler | normaler Lesefehler: Werte fehlen, die nächste Abfrage versucht es wieder |
| dasselbe in `starten()` | neuer Versuch nach 10 s, 1, 5, 30 min, dann stündlich |
| jeder andere Fehler | Programmfehler: nach drei Abfragen hintereinander Neustart, nach drei Neustarts aufgegeben und unter „Reparaturen“ gemeldet |
| die Abfrage hängt | „Gestört“, sie wird nie verdoppelt und läuft weiter, sobald sie antwortet |
| falsche Werte (Text statt Zahl, unbekannter Schlüssel) | nur dieser Wert fehlt, „Eingeschränkt“ |

Die anderen Module laufen dabei weiter. Hängt eine Abfrage, warten sie in dieser Runde bis zum Zeitlimit mit, danach nicht mehr.

## Eine Erweiterung verpacken

```
custom_components/systempuls_wuerfel/
  __init__.py        leer bis auf eine Beschreibung
  manifest.json      wie bei jeder Integration, "dependencies": ["systempuls"]
  systempuls/
    modul.json  texte.json  modul.py  __init__.py  www/ (falls nötig)
```

Eingerichtet werden muss die Integration nicht. Systempuls findet den Ordner von selbst, spätestens nach „Nachsehen“ auf der Verwaltungsseite. Dort freigeben und hinzufügen. Wird das Modul entfernt, bleibt die Freigabe für genau diese Fassung bestehen.

Bei einem Update steigen `version` und `datum` in modul.json. Der Nutzer drückt dann auf „Aktualisieren“, ein Neustart von Home Assistant ist nicht nötig.

## Prüfen

Ohne Home Assistant, in Millisekunden:

```python
# So findet Python dein Modul, am besten in tests/conftest.py (siehe beispiel/)
import custom_components

custom_components.__path__ = [
    *custom_components.__path__,
    "mein_projekt/custom_components",
]

from custom_components.systempuls.gemeinsam.pruefstand import Pruefstand
from custom_components.systempuls_wuerfel.systempuls.modul import MODUL


async def test_zahl():
    stand = Pruefstand(MODUL, einstellungen={"seiten": 6}, angehakt=["zahl"])
    await stand.starten()
    daten = await stand.abfragen()
    assert 1 <= daten.werte["zahl"] <= 6
    await stand.stoppen()
```

Der Prüfstand merkt sich, was das Modul vom Main wollte: `stoerungen`, `ereignisse`, `takte` (mit `await stand.takt()` auslösen), `dienste`, `anmeldungen`, `speicherstand()`. Vorgaben und Texte (deutsch) holt er aus deinen Dateien, ein fehlender Text ist ein `KeyError`. Er prüft aber weder Eingaben noch die gelieferten Werte, das tut erst der Main. Dienste anderer Module stellt man mit `fremde_dienste[modul, name] = funktion` nach.

Ob das Modul den Vertrag einhält, sagt derselbe Prüfer, den der Main benutzt:

```python
from custom_components.systempuls.main.vertragspruefung import verstoesse

assert verstoesse(ordner, "systempuls_erweiterung.systempuls_wuerfel") == []
```

Im echten Systempuls, mit Freigeben, Andocken, Deaktivieren und Entfernen, prüft `beispiel/tests/test_im_main.py`. Die Klasse `Seite` darin schickt dieselben Befehle wie die Verwaltungsseite und lässt sich übernehmen. Sie geht von einem Modul aus, das nur einmal angedockt ist. `werkbank.uebernehmen(ordner)` legt deine fertige Erweiterung dazu. Das läuft in einer Kopie des Projekts Systempuls, denn dort liegen Werkbank und Testumgebung:

```
python -m pytest beispiel/tests
```

Was das Modul tut und was nicht, gehört in einen `STECKBRIEF.md`, Aufbau wie in `beispiel/STECKBRIEF.md`.

Bei mitgelieferten Modulen gehören dazu `tests/module/<id>/`, ein `STECKBRIEF.md` und danach `python3 -I tools/module.py --versionen`. Welche Tests nach einer Änderung nötig sind, sagt `git diff --name-only | python3 -I tools/module.py --tests`.

## Versionen der Schnittstelle

Die Schnittstelle hat zwei Zahlen, derzeit **1.0**. Kommt etwas dazu, steigt die hintere, und ältere Module laufen weiter. Ändert sich etwas Vorhandenes, steigt die vordere, und ältere Module werden als „Inkompatibel“ angezeigt statt falsch zu laufen. Ein Modul trägt die kleinste Schnittstelle ein, mit der es auskommt.
