# Changelog

Neueste Version oben.

## 0.4.0 – 2026-12-31

Systempuls besteht jetzt aus einem Main und eigenständigen Modulen. Module, Entitäten, eigene Namen,
Automationen, Dashboards und 7-Tage-Werte bleiben erhalten, umstellen muss man nichts. Der Weg zurück
steht in [Update und Rückweg](docs/MIGRATION.md).

**Neu: Modulverwaltung**

- Das Zahnrad bei Systempuls öffnet eine Übersicht aller Module mit Version, Datum, Zustand und
  Kompatibilität. Dort lassen sie sich hinzufügen, einrichten, deaktivieren, neu starten, prüfen und
  entfernen. Abfrageintervall und Board stehen ebenfalls dort.
- Ein deaktiviertes Modul misst nicht mehr, behält aber Entitäten und Daten.

**Neu: Erweiterungen**

- Weitere Module lassen sich über den Marketplace oder HACS installieren und überstehen Updates von
  Systempuls. Vor dem ersten Start und nach jeder Änderung ihrer Dateien fragt Systempuls um Erlaubnis.
- [Anleitung](docs/MODUL_ENTWICKELN.md) und Vorlage für eigene Module.

**Besser: Störungen bleiben unter sich**

- Ein Programmfehler in einem Modul nahm bisher alle Werte mit. Jetzt fällt nur dieses Modul aus,
  startet von allein neu und wird nach mehreren Versuchen unter „Reparaturen“ gemeldet.
- Wer einen Haken ändert oder ein Modul hinzufügt, startet nur noch dieses neu. Die Werte „pro
  Sekunde“ der anderen setzen dabei nicht mehr aus.
- Die Diagnose lässt sich jetzt herunterladen.

## 0.3.9 – 2026-12-30

Module, Entitäten und 7-Tage-Werte bleiben erhalten. Seiten mit dem Board, die beim Update offen
waren, danach einmal neu laden. Was geprüft wurde, steht im [Testbericht](TESTBERICHT.md).

**Behoben: Zwei gleiche Platten wurden vertauscht**

- Linux nummeriert NVMe bei jedem Start des Rechners neu. Waren zwei angedockt, konnte ein Modul danach
  die Temperatur der anderen zeigen, auch im 7-Tage-Max. Außerhalb von Home Assistant OS konnte das mit
  einem USB-Stick auch SATA-Platten treffen. Jetzt zählt, wo die Platte steckt. Angedockte Module stellt
  das Update selbst um, dabei gilt die Platte, die das Modul gerade zeigt. Haben sich Werte schon
  vermischt, verschwinden sie nach 7 Tagen.
- Die Auswahl nennt bei gleichen Platten jetzt auch das Modell.

**Behoben: Home Assistant ist abgestürzt, und das Board merkt es nicht**

- War Home Assistant nicht mehr zu erreichen, zeigte das Board weiter die letzten Werte und „Keine
  Alarme“, der Puls schlug weiter, und die Uhr blieb stehen. Jetzt steht dort nach 5 Sekunden „kein
  Signal“, und die Uhr geht richtig.

**Behoben: Seite in der Seitenleiste**

- Beim Scrollen verschwand die Kopfzeile mit Menü und Design-Auswahl. Jetzt bleibt sie stehen.
- War die Seitenleiste immer ausgeblendet, fehlte am PC und auf großen Tablets der Menüknopf.
- Auf Handys mit Kerbe war die Seite etwas zu hoch und ließ sich unnötig scrollen.

**Behoben: Karte im eigenen Dashboard**

- Hatte die Karte eine feste Höhe, lag sie auf den nächsten Karten. Jetzt bleibt sie in ihrem Feld, und
  was nicht hineinpasst, lässt sich darin scrollen.

**Behoben: CPU-Kurve in Terminal und Zeitung**

- Nach einem Wechsel zu einer anderen Ansicht und zurück stand für die Zeit dazwischen eine gerade Linie
  da. Jetzt holt sich die Kurve die echten Werte.
- War Home Assistant zweimal in einer Stunde aus, fehlte die erste Lücke. Jetzt sieht man beide.

**Behoben: Sprache und Uhrzeit**

- In Sprachen, die von rechts nach links laufen, standen Zahlen rückwärts da: Auf Hebräisch wurde aus
  19:58 ein 85:91.
- In Sprachen, die es im Board nicht gibt, mischte sich Englisch mit Wörtern wie „3 日“. Jetzt steht dort
  alles auf Englisch.
- Uhrzeiten standen immer mit 24 Stunden und in der Zeitzone des Browsers da. Jetzt gilt beides, wie es
  im Benutzerprofil eingestellt ist.
- Zusatzangaben wie „Zeitpunkt“ und „Stunden mit Daten“ standen in jeder Sprache auf Deutsch da.

**Behoben: Temperaturfühler**

- Misst ein Fühler nichts Lesbares mehr oder verschwindet er, steht das jetzt im Log, einmal je Ausfall
  und mit der Ursache.
- Wer im Modul einen anderen Fühler wählte, verlor den eigenen Namen des Moduls.
- In der Auswahl stand auf Deutsch „38.9 °C“ und manchmal nur eine technische Kennung. Jetzt stehen dort
  ganze Grad in der Einheit der Anlage und immer ein Name.
- Auf dem Board heißen auch ältere AMD-Prozessoren und mehr ARM-Rechner „CPU“ und stehen vorn. Das
  Aquarium zeigte dort eventuell die Temperatur der NVMe.

**Behoben: Einrichtung, Kerne und Laufzeit**

- Bei der Einrichtung galten auch Leerzeichen als Name. Jetzt fragt der Dialog nach.
- Hat der Rechner einen Prozessorkern weniger, etwa eine verkleinerte virtuelle Maschine, blieb dessen
  Entität für immer „nicht verfügbar“. Jetzt verschwindet sie mit dem nächsten Start von Home Assistant.
  Kommt der Kern zurück, ist sie wieder da, auch mit eigenem Namen. Ist er nur abgeschaltet, bleibt sie
  stehen.
- Ließ sich die Laufzeit des Rechners nicht lesen, fehlte auch „HA gestartet“.

**Behoben: Einzelne Designs**

- Abfahrtstafel: Bei langen Namen fehlte der Pfeil, Empfangen und Senden sahen gleich aus.
- Armaturenbrett: `/media/backup` und `/share/backup` hießen dort beide „backup“. Auf der Abfahrtstafel
  ging es längeren Pfaden genauso. Jetzt steht so viel vom Pfad da, wie es zum Unterscheiden braucht.
- Abfahrtstafel und Terminal: Sähen zwei gekürzte Namen gleich aus, fehlt jetzt die Mitte statt des
  Endes, zum Beispiel „enx0…4c680001“.
- Blaupause und Armaturenbrett: Zeigt Home Assistant °F an, gilt das jetzt auch für die Skala. Bisher
  stand dort „max 159,8“ neben einer Skala bis 100.
- Terminal: Wer mit der Tastatur bedient, verlor mit jedem neuen Wert seine Stelle.
- Brach beim Öffnen die Verbindung ab, fehlte einem Design seine Schrift, bis man die Seite neu lud. Jetzt
  kommt sie von selbst nach.

**Gut zu wissen, falls es zurückgehen soll:** Auf 0.3.8 müssen zwei gleiche Platten im Modul einmal neu
ausgewählt werden. Alles andere läuft dort weiter.

## 0.3.8 – 2026-12-30

Module, Entitäten und 7-Tage-Werte bleiben erhalten. Am Board hat sich nichts geändert. Was geprüft
wurde, steht im [Testbericht](TESTBERICHT.md).

**Behoben: Ein Temperaturfühler antwortet nicht mehr**

Das kommt zum Beispiel vor, wenn eine NVMe stirbt.

- Die Einrichtung und der Dialog für Temperaturfühler gingen erst auf, wenn die Störung vorbei war,
  auch wenn man nur RAM wollte. Jetzt warten sie höchstens 10 Sekunden und zeigen alle Fühler, die
  antworten.
- Ab Linux 6.18, also mit Home Assistant OS 18, fielen mit der NVMe auch alle anderen Temperaturen
  aus, sogar die der CPU. Jetzt fehlt nur ihre eigene.
- Bei mehreren CPU-Fühlern wurden auch die anderen zwischen zwei Abfragen nicht mehr gemessen. Kurze
  Lastspitzen fehlten dann im Max.
- Jedes Neuladen von Systempuls belegte dauerhaft einen der 64 Plätze, die sich alle Integrationen
  teilen. Nach gut 60 Mal stand ganz Home Assistant still. Ein hängendes Laufwerk hatte dieselbe
  Folge. Auch das Beenden von Home Assistant dauerte eine halbe Minute länger.

**Behoben: Netzwerk**

- Manche VPN, zum Beispiel OpenVPN, legen zwei halbe Routen über die normale. Die Einrichtung hielt
  dann das VPN für den Anschluss ins Internet und schlug es vor. Jetzt zählt nur die echte
  Standardroute, bei mehreren die bevorzugte. Ist keine eindeutig, steht „Internet“ an keinem
  Anschluss.

**Behoben: CPU**

- Ließ sich der Load nicht lesen, fiel das ganze Modul aus. Jetzt fehlt nur er, und im Log steht,
  warum.

**Behoben: 7-Tage-Werte**

- Stand in einer beschädigten Speicherdatei eine unmögliche Temperatur, etwa 999 °C, blieb sie 7 Tage
  lang als Max stehen. Jetzt wird die betroffene Stunde übergangen. Der alte Inhalt liegt wie bisher
  daneben in einer Datei mit der Endung `.unlesbar`.
- Wurde die Uhr in die vorige Stunde zurückgestellt, konnte dort ein Min oder Max fehlen.

## 0.3.7 – 2026-12-30

Module, Entitäten und 7-Tage-Werte bleiben erhalten. Seiten mit dem Board, die beim Update offen
waren, danach einmal neu laden. Was geprüft wurde, steht im [Testbericht](TESTBERICHT.md).

**Behoben: Fremde Temperatur bei der CPU**

- Wird der Treiber des CPU-Fühlers im laufenden Betrieb entladen, kann Linux dessen Nummer an einen
  anderen Fühler geben, zum Beispiel an den einer NVMe. Bis zur nächsten Abfrage galt dann deren
  Temperatur als die der CPU, und ein zu hoher Wert stand 7 Tage lang als Max da. Jetzt wird bei jeder
  Messung geprüft, ob es noch derselbe Fühler ist. Solange er fehlt, fehlt auch der Wert.

**Behoben: Einrichtung**

- Lieferte das erste Laufwerk oder der erste Netzwerkanschluss gerade keine Werte, entstand ein Modul
  ohne eine einzige Entität. Jetzt nimmt die Einrichtung das nächste, das funktioniert. Wer so ein
  leeres Modul hat, hakt die Werte über das Zahnrad am Modul an.
- Fiel ein gewähltes Modul aus, während der Dialog offen war, wurde es leer angelegt oder
  stillschweigend weggelassen. Jetzt sagt der Dialog Bescheid, und die Eingaben bleiben stehen.
- Antworteten mehrere Laufwerke nicht, warteten die Dialoge auf jedes einzeln. Bei zwei Laufwerken
  dauerte die Einrichtung so eine Minute. Jetzt fragen sie alle zugleich, und es bleibt bei
  10 Sekunden je Schritt.

**Behoben: Board**

- Schlug das Laden eines Designs erst fehl, als schon ein anderes gewählt war, verschwand das richtige
  vom Board. Stattdessen stand dort bis zum Neuladen der Seite „Design konnte nicht geladen werden“.
- Wurde die Sprache zweimal kurz nacheinander umgestellt, konnten die Namen der Designs in der Auswahl
  in der ersten stehen bleiben.

## 0.3.6 – 2026-12-29

Module, Entitäten und 7-Tage-Werte bleiben erhalten. Am Board hat sich nur der Name eines
AMD-Fühlers geändert. Was geprüft wurde, steht im [Testbericht](TESTBERICHT.md).

**Behoben: Netzlaufwerk über einem lokalen Laufwerk**

- War ein Netzlaufwerk über einem lokalen Laufwerk eingehängt, am selben Pfad oder eine Ebene höher,
  bot Systempuls das verdeckte Laufwerk trotzdem an. Gezeigt wurde dann die Belegung des
  Netzlaufwerks mit dem Durchsatz des lokalen. Antwortete der Server nicht, hing der Dialog zum
  Hinzufügen. Jetzt zählt nur, was an einem Pfad wirklich zu sehen ist.
- Auch ein lokales Laufwerk in einem Ordner des Netzlaufwerks hält die Dialoge nicht mehr auf.
  Antwortet der Server nicht, gehen sie nach 10 Sekunden auf, und dieses Laufwerk fehlt darin.

**Behoben: CPU-Temperatur bei älteren AMD Ryzen**

- Ryzen 5 1600X, Ryzen 7 1700X, 1800X und 2700X sowie Threadripper der Reihen 1900 und 2900 zeigen
  unter „Tctl“ absichtlich 10 bis 27 °C zu viel, das ist für die Lüfter gedacht. Vorgeschlagen wird
  dort jetzt „Tdie“, die echte Temperatur, und auch dieser Fühler heißt auf dem Board „CPU“. Wer
  „Tctl“ schon angedockt hat, behält ihn und kann ihn im Modul gegen „Tdie“ tauschen.

**Behoben: Kaputte Einträge**

- Messung: Eine einzige defekte Zeile in einer Tabelle aus `/proc` ließ alles ausfallen, was darin
  steht: alle Laufwerke, alle Netzwerkanschlüsse oder den ganzen RAM. Jetzt kostet sie höchstens das,
  wozu sie gehört, zum Beispiel den Durchsatz des einen Laufwerks.
- Speicherdatei: Stunden mit führender Null oder mit einem Zeitpunkt aus einer anderen Stunde werden
  ebenfalls übergangen. Sonst konnten Max und Min 7 Tage einen Zeitpunkt in der Zukunft nennen.
  Systempuls selbst schreibt so etwas nicht, es entsteht nur durch Änderungen von Hand oder eine
  beschädigte Datei.

## 0.3.5 – 2026-12-28

Module, Entitäten und 7-Tage-Werte bleiben erhalten. Am Board hat sich nichts geändert. Was geprüft
wurde, steht im [Testbericht](TESTBERICHT.md).

**Behoben: Kaputte Speicherdatei**

- Steht in der Speicherdatei Unsinn, etwa nach einer vollen Platte, startet Systempuls trotzdem.
  Übergangen wird nur, was nicht zu lesen ist, der übrige 7-Tage-Verlauf bleibt. Der alte Inhalt liegt
  daneben in einer Datei mit der Endung `.unlesbar`, und im Log steht ein Hinweis. Bisher scheiterte in
  manchen Fällen die ganze Integration, nicht nur die Temperatur.

**Behoben: Laufwerk mit Lesefehler**

- Lässt sich ein Laufwerk nicht mehr lesen, steht das jetzt im Log, mit der Ursache, einmal je Ausfall.
  Bisher fehlten nur die Werte, ohne ein Wort dazu.

## 0.3.4 – 2026-12-28

Module, Entitäten und 7-Tage-Werte bleiben erhalten. Seiten mit dem Board, die beim Update offen
waren, danach einmal neu laden. Was geprüft wurde, steht im [Testbericht](TESTBERICHT.md).

**Behoben: Das Board widersprach sich**

- CPU: Waren nur einzelne Kerne angehakt und hatte davon nur noch ein ausgeblendeter einen Messwert,
  stand neben seiner Auslastung „CPU: kein Signal“. Jetzt kommt die Meldung erst, wenn kein Kern mehr
  misst.
- Datenträger und RAM: War ein angehakter Prozentwert gerade nicht verfügbar, stand dort „– %“ und
  keine Warnung, obwohl „Belegt“, „Frei“ oder „Verfügbar“ den Anteil mitbrachten. Jetzt gilt dieser.
- Vitalmonitor und Blaupause: Fehlte nur „Frei Prozent“, stand bei „Frei“ ein Strich, obwohl der belegte
  Anteil bekannt war.

**Behoben: Messung**

- Netzwerk und Datenträger: Sprang ein Zähler auf null und kam die nächste Abfrage weniger als eine
  halbe Sekunde nach der letzten, galt noch einmal die alte Rate, und danach fehlte sie ein Intervall
  lang. Jetzt beginnt die Messung sofort neu.

**Behoben: Module und Einstellungen**

- Wurde etwas geändert, während Systempuls wegen einer anderen Änderung noch neu lud, ging das bis zum
  nächsten Neuladen verloren: Ein neues Modul blieb „nicht verfügbar“, neu angehakte Werte fehlten, ein
  neues Abfrageintervall galt nicht. Meist dauert das Neuladen nur Millisekunden, bei einem Laufwerk
  oder Fühler, der nicht antwortet, bis zu 5 Sekunden.

## 0.3.3 – 2026-12-28

Module, Entitäten und 7-Tage-Werte bleiben erhalten. Seiten mit dem Board, die beim Update offen
waren, danach einmal neu laden. Was geprüft wurde, steht im [Testbericht](TESTBERICHT.md).

**Behoben: Das Board gab Entwarnung, obwohl etwas war**

- Netzwerk: War nur der Anteil in Prozent angehakt, fehlte der Anschluss auf dem Board und mit ihm die
  Warnung, selbst bei 99 %.
- Datenträger: Waren nur GiB angehakt, rechnete das Board belegt durch „gesamt“. Das ist zu wenig,
  wenn das Dateisystem einen Teil zurückhält, zum Beispiel 83 statt 87,4 %. War nur „Belegt“ oder nur
  „Frei“ angehakt, warnte es gar nicht. Beim RAM genauso, wenn nur eine Menge angehakt war.
- CPU: Waren nur die einzelnen Kerne angehakt, fehlte die CPU in den meisten Designs und die Warnung in
  allen. Jetzt zählt der Durchschnitt der Kerne.
- Fielen die Laufzeit, einzeln angehakte Kerne oder ein Modul aus, dessen Werte das Board nicht zeigt
  (etwa nur Lesen und Schreiben), stand dort weiter „Alles im normalen Bereich“. Jetzt heißt es zum
  Beispiel „Laufzeit: kein Signal“, auch auf Armaturenbrett und Aquarium.
- Armaturenbrett und Aquarium: Eine volle Netzwerkleitung blieb ohne Farbe.
- Zeitung: War etwas anderes die Schlagzeile, stand eine volle CPU nirgends.

**Behoben: Messung**

- War die CPU beim Start nicht lesbar, blieben die einzelnen Kerne bis zum nächsten Neuladen „nicht
  verfügbar“. Jetzt kommen sie von selbst wieder. Auch Kerne, die im Betrieb dazukommen, erscheinen.
- Steckte am selben Pfad ein anderes Laufwerk, etwa zwei Backup-Platten im Wechsel, konnten Lesen und
  Schreiben einmal erfundene Werte von mehreren Tausend MiB/s zeigen. Ebenso bei Netzwerkanschlüssen,
  die verschwinden und wiederkommen (VPN, USB-Adapter), und nachdem ein Laufwerk eine Zeit lang nicht
  geantwortet hatte.
- CPU-Temperatur: Nach einer Aktualisierung von Hand oder per Automation zählten ältere Messungen ein
  zweites Mal mit.
- Nach dem Zurückstellen der Uhr konnten Max und Min 7 Tage einen Zeitpunkt in der Zukunft nennen. War
  sie vorher länger als eine Woche vorgegangen, blieben beide leer, bis die falsche Uhrzeit wirklich
  erreicht war.

**Behoben: Kleinigkeiten auf dem Board**

- Vitalmonitor: War von einem Laufwerk nur „Belegt“ angehakt, blieb das Feld leer.
- Klar: War von einem Fühler nur „Max 7 Tage“ angehakt, fehlte die Zahl.
- Vitalmonitor und Abfahrtstafel: Waren Empfangen und Senden nur bei einem hinteren Anschluss angehakt,
  fehlte das Netzwerk ganz.
- Aquarium: War das Board offen, während Home Assistant hochfuhr, schwammen danach höchstens fünf
  Fische, auch bei mehr Kernen.
- Blaupause und Aquarium: Der RAM ließ sich nicht antippen, wenn davon nur „Verfügbar“ oder nur
  „Belegt“ angehakt war.

**Neu**

- „Belegt“, „Frei“ (Datenträger) und „Verfügbar“ (RAM) nennen im Attribut `belegt_prozent` den genauen
  Anteil. In der Datenbank landet es nicht.

## 0.3.2 – 2026-12-26

Module, Entitäten und 7-Tage-Werte bleiben erhalten. Seiten mit dem Board, die beim Update offen
waren, danach einmal neu laden.

**Schneller**

- CPU-Auslastung und alle Werte „pro Sekunde“ sind nach einem Start und nach jeder Änderung an einem
  Modul schon nach etwa 5 Sekunden da. Bisher fehlten sie ein ganzes Abfrageintervall lang, beim größten
  Abstand also eine Stunde.

**Behoben: Das Board zeigte etwas Falsches**

- Vitalmonitor: Hatten Empfangen und Senden verschiedene Einheiten, stand an beiden die von Empfangen.
- Wurde bei offenem Board in Home Assistant eine Einheit umgestellt, blieb im Vitalmonitor und in Klar
  die alte neben der neuen Zahl stehen.
- Terminal: War „RAM belegt“ auf MiB und „RAM gesamt“ auf GiB gestellt, stand dort „800/8,0 GiB“.
- Steht nur ein Teil der Temperaturen eines Fühlers auf °F, haben jetzt auch Min und Max ihre Einheit.
- Terminal: Waren einzelne CPU-Kerne ausgeblendet oder ihre Entitäts-IDs geändert, stimmten die
  Nummern der Kerne nicht.
- Terminal: Auf dem Handy fehlte bei langen Anschlüssen das letzte Zeichen, aus `enp0s20f0u1` wurde
  `enp0s20f0u`.
- Geht die Uhr des Tablets nach, stand auf der Abfahrtstafel kurz nach dem Start „-1 T -1H“.
- Zeitung: Der luxemburgische Titel ragte auf sehr schmalen Handys über den Rand.

## 0.3.1 – 2026-12-23

Module, Entitäten und 7-Tage-Werte bleiben erhalten. Seiten mit dem Board, die beim Update offen
waren, danach einmal neu laden.

**Behoben: Das Board zeigte etwas Falsches**

- Stehen Temperaturen in Home Assistant auf °F, meldete das Board schon bei einer kühlen CPU
  Überhitzung. Grenzen und Skalen rechnen jetzt immer in °C.
- Schlief das Tablet oder fehlte das WLAN, zog die CPU-Kurve (Terminal, Zeitung) eine erfundene gerade
  Linie durch diese Zeit. Jetzt wird das Stück nachgeholt. War Home Assistant selbst aus, bleibt eine
  Lücke.
- „Alles im normalen Bereich“ stand auch dann da, wenn ein Laufwerk oder gar nichts mehr gemessen
  wurde. Jetzt heißt es zum Beispiel „/config: kein Signal“.
- Eine fehlende Laufzeit erschien als „01.01.1970“, „0:00 h“ oder „000000“.
- Klar: Waren je Anschluss andere Werte angehakt, standen Zahlen in der falschen Spalte.
- Armaturenbrett und Aquarium zählten den Verkehr von `hassio` und `docker0` doppelt.
- Bei zwei gleichen Laufwerken hießen beide Temperaturen nur „NVMe“ oder „SATA“. Jetzt steht der
  Gerätename dabei.
- Aus eigenen Namen wurde ein Rest: „Internet (eno1)“ hieß auf dem Board „eno1)“.
- Zeitung: Die Nummer des Tages wechselt auch, wenn die Seite über Mitternacht offen bleibt.

**Behoben: Aufbau des Boards**

- Beim Start von Home Assistant geöffnet, fehlten auch später noch ganze Abschnitte.
- Auf langsamen Leitungen hieß es beim Öffnen kurz, es sei noch kein Modul da. Danach standen bis zu
  30 Sekunden lang Zahlen ohne Einheit da.
- Das Board begann von vorn, sobald irgendwo in Home Assistant etwas umbenannt wurde.
- Ein umbenannter Anschluss oder Fühler rutschte nach hinten.
- Im privaten Fenster ging das gewählte Design bei jedem Neustart von Home Assistant verloren.
- Lange Namen liefen im Armaturenbrett in die Zahlen der Skala, lange Beschriftungen in Klar auf
  schmalen Handys über den Rand.

**Behoben: Messung**

- Ging die Uhr des Rechners einmal kurz vor, waren alle 7-Tage-Werte weg.
- „Rechner gestartet“ konnte beim Neuladen um eine Sekunde springen.

**Geändert**

- Der Knopf „Hub hinzufügen“ ist weg. Er führte nur zu der Meldung, Systempuls sei schon eingerichtet.
- Vorleseprogramme nennen auf dem Board jetzt auch den Wert, nicht nur den Namen.
- Auf Rechnern mit RK3588 wird die CPU-Temperatur jetzt auch alle 2 Sekunden gemessen.

## 0.3.0 – 2026-12-23

**Neu**

- Board auf Wunsch: eine Seite in der Seitenleiste, die alle angedockten Werte zeigt. Zur Wahl stehen
  acht Designs: Klar, Vitalmonitor, Armaturenbrett, Abfahrtstafel, Blaupause, Zeitung, Terminal und
  Aquarium. Einzuschalten am Zahnrad der Integration, voreingestellt ist „Kein Board“.
- Dieselben Designs als Karte für eigene Dashboards (`custom:systempuls-board`).
- Einstellungen, Entitäten und Board in 44 Sprachen statt nur auf Deutsch und Englisch: alle aus Europa
  und den USA, die Home Assistant anbietet.

Module, Entitäten und 7-Tage-Werte bleiben erhalten. Läuft Home Assistant in einer der neuen Sprachen,
heißen die Entitäten jetzt auch so; ihre IDs ändern sich nicht.

## 0.2.4 – 2026-12-22

Die Nummer 0.2.3 wurde übersprungen, ihr Tag enthält versehentlich noch den Stand von 0.2.2.

**Geändert**

- CPU-Fühler werden alle 2 Sekunden gemessen statt einmal je Abfrage. „Aktuell“ ist der Mittelwert
  seit der letzten Abfrage, Max und Min der letzten 7 Tage zählen jede Messung. Bisher wurden kurze
  Lastspitzen je nach Zeitpunkt immer oder nie getroffen. Alle anderen Fühler werden weiter nur
  einmal je Abfrage gemessen, damit Festplatten schlafen können.
- Fühler, die Linux doppelt meldet (zum Beispiel `acpitz` und `x86_pkg_temp`), stehen nur noch einmal
  zur Auswahl. Schon angedockte laufen weiter.
- Netzwerk in Prozent der Linkgeschwindigkeit hat zwei Nachkommastellen. An schnellen Anschlüssen
  stand dort fast immer 0,0 %.

**Behoben**

- Lief beim Ändern eines Moduls gerade eine Abfrage, konnte sie in seltenen Fällen die 7-Tage-Werte
  mit einem alten Stand überschreiben.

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
