# Testbericht 0.3.9

Stand 30.12.2026. Anlass war eine erneute Durchsicht von 0.3.8, diesmal vor allem des Boards in der echten Oberfläche von Home Assistant.
Dabei kamen 16 Fehler und sieben Kleinigkeiten (17 bis 23) zusammen, die in den Runden davor übersehen wurden. **Alle 23 sind an 0.3.8 nachgestellt
und in 0.3.9 behoben.** Die Befunde der Runden davor bleiben behoben, dazu gibt es den
[Testbericht zu 0.3.8](https://github.com/lop888/systempuls/blob/v0.3.8/TESTBERICHT.md).

## Stand je Fehler

| | Was war | Ursache | Behebung |
|---|---|---|---|
| **1** | Home Assistant ist abgestürzt, das Board zeigt weiter Puls und „Keine Alarme“ | Das Board fragte nie, ob die Verbindung noch steht | Nach 5 Sekunden ohne Verbindung gilt kein Wert mehr: „HA-Server: kein Signal“. Die Uhr läuft weiter. Kommt Home Assistant wieder, baut sich das Board neu auf |
| **2** | Zwei gleiche NVMe sind nach einem Neustart des Rechners vertauscht | Die Kennung enthielt „nvme0“, und das vergibt Linux bei jedem Start danach, welche zuerst fertig ist. SATA-Adressen verschieben sich mit einem USB-Stick | In der Kennung steht die PCI-Adresse, bei SATA dazu der Anschluss. Alte Kennungen und ihr 7-Tage-Verlauf ziehen beim ersten Start um |
| **3** | Kein Menüknopf, wenn die Seitenleiste immer ausgeblendet ist | Geprüft wurde nur, ob das Fenster schmal ist | Dieselben Regeln wie auf den Seiten von Home Assistant, auch für den Kioskmodus |
| **4** | Die Kopfzeile verschwindet beim Scrollen | Sie klebte an einem Element, das gar nicht scrollt | Sie klebt am Fenster, mit Schatten wie bei Home Assistant |
| **5** | Karte mit fester Höhe liegt auf den nächsten | Das Board kannte nur seine eigene Höhe | Es hält sich an die vorgegebene und lässt sich darin scrollen |
| **6** | Erfundene gerade Linie in der CPU-Kurve | Beim Wechsel der Ansicht bleibt es dasselbe Element, es bekommt nur so lange keine Werte | War es länger als 10 Sekunden weg, holt es die Aufzeichnung neu |
| **7** | Fühler ohne Messwert steht nicht im Log | Jeder Fehler beim Lesen wurde verschluckt | Beginn und Ende je einmal, mit Ursache: Lesefehler, unbrauchbarer Wert, nicht gefunden oder mehrere gleiche |
| **8** | Zahlen stehen auf Hebräisch rückwärts | Das Board erbte die Laufrichtung von Home Assistant | Es läuft immer von links nach rechts, wie alle seine Sprachen. Wörter wie „3 days“ passen zum Text daneben |
| **9** | Abfahrtstafel: Pfeil fehlt bei langen Namen | 15 Klappen, abgeschnitten wurde hinten | Gekürzt wird der Name, Pfeil und „Max 7 T“ bleiben |
| **10** | 12-Stunden-Anzeige und Zeitzone ignoriert | Beides war fest eingestellt | Beides kommt aus dem Benutzerprofil, auch das Datum der Zeitung |
| **11** | Seite auf Handys mit Kerbe zu hoch | Der Rand oben und unten zählte doppelt | Er wird abgezogen |
| **12** | Ältere AMD und manche ARM heißen nicht „CPU“ | Das Board hatte eine eigene, kürzere Liste als die Messung | Beide stimmen überein, ein Test hält das fest |
| **13** | Eigener Modulname ist nach einem Fühlerwechsel weg | Der Titel wurde immer neu gesetzt | Nur noch, wenn er der automatische war |
| **14** | „38.9 °C“ und technische Kennungen in der Auswahl | Der Dialog kennt das Zahlenformat nicht, und derselbe Fühler heißt mal mit und mal ohne Gerät | Ganze Grad in der Einheit der Anlage. Der angedockte Fühler wird wiedererkannt und hat immer einen Namen |
| **15** | „Zeitpunkt“ und „Stunden mit Daten“ in jeder Sprache deutsch | Die Übersetzung fehlte | In allen 44 Sprachen ergänzt. Die Schlüssel der Attribute bleiben gleich |
| **16** | Terminal verliert die Stelle der Tastatur | Jeder Messwert ersetzte alle Zeilen | Vorhandene Zeilen bekommen nur neuen Text |
| **17** | Home Assistant war zweimal in einer Stunde aus, die CPU-Kurve zeigt nur die letzte Lücke | Das Board kannte nur den letzten Start | Es liest auch die früheren Starts aus der Aufzeichnung |
| **18** | Ein Prozessorkern, den es nicht mehr gibt, bleibt als „nicht verfügbar“ stehen | Gelöscht wurde nur, was abgewählt ist | Beim Start fällt auch weg, was im Rechner nicht mehr steckt. Abgeschaltete Kerne bleiben |
| **19** | Die Einrichtung nimmt Leerzeichen als Namen | Home Assistant fängt nur ein ganz leeres Feld ab, Systempuls prüfte nichts | Leerzeichen am Rand fallen weg. Bleibt nichts übrig, steht am Feld „Bitte einen Namen eingeben.“ |
| **20** | Ohne `/proc/uptime` fehlt auch „HA gestartet“ | Beides wurde in einem Zug gelesen | Jede Hälfte für sich, mit eigener Meldung im Log |
| **21** | Gleichnamige Ordner heißen im Armaturenbrett gleich, längere auch auf der Abfahrtstafel | Dort stand nur der letzte Ordner | So viel vom Pfad, wie es zum Unterscheiden braucht: „media/backup“. Reicht der Platz nicht, fehlt die Mitte statt des Endes |
| **22** | Nach einem Netzabbruch fehlt einem Design die Schrift bis zum Neuladen | Auch ein gescheiterter Abruf galt als erledigt | Er wird wiederholt, beim Neuverbinden oder nach 30 Sekunden |
| **23** | In °F steht in der Blaupause „max 159,8“ neben einer Skala bis 100, im Armaturenbrett passt die Skala auch nicht | Die Skalen waren fest in °C beschriftet | Sie tragen die Einheit des Werts daneben |

Geändert sind `quelle.py` (2, 7, 18, 20), `__init__.py` (2, 18), `coordinator.py` (2), `config_flow.py` (13, 14, 19), `translations/` (15, 19) und das
Board in `www/` (1 bis 6, 8 bis 12, 16, 17, 21 bis 23).

| | Tests dazu |
|---|---|
| **1** | `test_home_assistant_ist_abgestuerzt` in allen Designs, `test_ohne_verbindung_laeuft_die_uhr_weiter`, `test_verstecktes_board_wird_nicht_geleert`, `test_ohne_verbindung_steht_die_kurve` |
| **2** | `test_gleiche_platten_nach_einem_neustart`, `test_gleiche_platten_sind_erkennbar`, `test_kennungen_von_frueher`, `test_woran_ein_geraet_steckt`, `test_zwei_nvme_nach_dem_update`, `test_umzug_trifft_auf_ein_neues_modul`, `test_gleiche_fuehler_unterscheidbar`, `test_gleiche_platten_in_jedem_design` |
| **3** | `test_menueknopf_ohne_seitenleiste` |
| **4, 11** | `test_kopfzeile_bleibt_beim_scrollen`, `test_seite_fuellt_auch_ein_handy_mit_kerbe` |
| **5** | `test_karte_mit_fester_hoehe`, `test_karte_ohne_feste_hoehe_scrollt_nicht` |
| **6** | `test_kurve_nach_einem_ansichtswechsel` |
| **7** | `test_fuehler_ohne_messwert_steht_im_log` mit sechs Ausfällen |
| **8** | `test_andere_sprachen_sehen_aus_wie_englisch` auf Hebräisch und Japanisch |
| **9** | `test_tafel_kuerzt_nur_den_namen` |
| **10** | `test_uhrzeit_wie_im_benutzerprofil`, `test_zeitung_kennt_das_datum_der_zeitzone` |
| **12** | `test_jede_cpu_heisst_auch_so`, zu jedem Eintrag aus `quelle.py` mindestens eine echte Kennung |
| **13** | `test_eigener_name_bleibt_bei_anderem_fuehler` |
| **14** | `test_auswahl_in_fahrenheit`, `test_auswahl_nennt_keine_kennung`, `test_doppelter_fuehler_bleibt_aenderbar` |
| **15** | `test_zusatzangaben_haben_einen_namen`, `test_alle_werte_haben_namen` |
| **16** | `test_tastatur_bleibt_an_ihrer_stelle` in allen Designs, `test_klick_waehrend_ein_wert_kommt` |
| **17** | `test_zwei_ausfaelle_in_einer_stunde` |
| **18** | `test_kern_gibt_es_nicht_mehr` |
| **19** | `test_einrichtung_ohne_namen` |
| **20** | `test_laufzeit_halb_lesbar` |
| **21** | `test_gleichnamige_ordner`, `test_gekuerzte_namen_bleiben_verschieden` |
| **22** | `test_schrift_kommt_nach` |
| **23** | `test_skala_in_der_einheit_des_werts` in °C, °F und K |

## Ergebnis je Testlauf

Ausgangsstand war Version 0.3.8, wie sie auf GitHub liegt.

| Testlauf | 0.3.8 | 0.3.9 |
|---|---|---|
| Neue Tests in dieser Version | 51 von 162 (1) | **162 von 162** |
| Python-Suite 0.3.9, Home Assistant 2026.12.4 | | **482 von 482** |
| Python-Suite 0.3.9, Home Assistant 2026.12.3 | | **482 von 482** |
| Python-Suite 0.3.9, Home Assistant 2026.10.4 | | **482 von 482** |
| Python-Suite 0.3.9, Home Assistant 2026.8.0 | | **482 von 482** |
| Browser-Suite 0.3.9, alle acht Designs | | **423 von 423** |
| Mitgelieferte Suiten von 0.3.8, unverändert | 743 von 743 | **694 von 743** (2) |
| `Zusatztests.py` aus dem Prüfbericht zu 0.3.7 | 8 von 8 | **8 von 8** |
| 1.400 zufällige Rechner: Auswahl, Module und 29.000 Abfragen mit 0.3.8 verglichen | | **kein Unterschied** |
| 60.000 Messungen im Verlauf mit 0.3.8 verglichen, auch die Speicherdatei | | **kein Unterschied** |
| Board mit 0.3.8 verglichen, 24-Stunden-Anzeige: 44 Sprachen in 8 Designs und 240 Mal Zufallswerte | | **derselbe Text** |
| Board mit 0.3.8 verglichen: 8 Designs in 3 Breiten als Bild | | **Punkt für Punkt gleich** |
| 1.216 Mal Design, Breite und Sprache ohne feste Höhe: Steht etwas über? | | **nein** |
| `ruff` 0.17.8 | keine Hinweise | **keine Hinweise** |
| `hassfest` 2026.12.4 | keine Hinweise | **keine Hinweise** |

(1) Die 51 halten fest, was sich nicht ändern sollte.

(2) Die 49 anderen erwarten, was sich absichtlich geändert hat: einer die Schreibweise „38.9 °C“, einer eine Uhr, die ohne Verbindung stehen bleibt,
drei, dass ohne `/proc/uptime` auch „HA gestartet“ fehlt, und 44, je Sprache einer, halten die neuen Attributnamen für doppelte Namen von Entitäten.

Die Python-Suite meldet „1 skipped“: Das ist die Browser-Suite, sie läuft getrennt.

## Umgebungen

**Echter Kernel.** Eine virtuelle Maschine mit zwei NVMe, zwei SATA-Platten und einem USB-Stick, je Kernel zehnmal gestartet. In jedem Start wurden beide
Versionen gefragt, welche Platte hinter welcher Kennung steckt:

| | NVMe mit 0.3.8 | SATA mit 0.3.8 | beide mit 0.3.9 |
|---|---|---|---|
| Linux 6.18.58, das Original aus Home Assistant OS 18.4 | immer gleich (3) | immer gleich | **immer gleich** |
| Linux 7.0, Ubuntu | 3 von 10 vertauscht | 3 von 10 verschoben | **immer gleich** |
| Linux 6.8, Ubuntu | 3 von 10 vertauscht | immer gleich | **immer gleich** |

(3) In einer Runde davor war es auch mit diesem Kernel 1 von 10. Der Treiber sucht in allen drei absichtlich gleichzeitig. Die Fühler der SATA-Platten
gibt es in der virtuellen Maschine nicht, verglichen ist dort die Adresse.

Dieselben drei Kernel mit vier und mit zwei Prozessorkernen: Für einen weggenommenen Kern gibt es keinen Ordner unter `/sys/devices/system/cpu` mehr, für
einen nur abgeschalteten schon. Daran unterscheidet Systempuls die beiden.

**Echte Oberfläche** von Home Assistant 2026.12.3 und 2026.8.0, der ältesten unterstützten Version, mit einem nachgebauten Rechner:

| | 0.3.8 | 0.3.9 |
|---|---|---|
| Home Assistant abgeschossen, Board offen | nach 2 Minuten „Keine Alarme“, Puls 59, Uhr steht | nach 6 Sekunden **„HA-Server: kein Signal“**, Uhr läuft. Nach dem Neustart kommen die Werte von selbst |
| Kopfzeile nach dem Scrollen | weg | **bleibt**, auf dem Handy auch mit Kerbe |
| Seite auf einem Handy mit Kerbe | 81 Pixel zu hoch | **genau so hoch wie der Bildschirm** |
| Seitenleiste immer ausgeblendet | kein Menüknopf | **Menüknopf da** |
| Karte mit fester Höhe | liegt auf der nächsten | **bleibt in ihrem Feld**, auch im Karteneditor |
| CPU 3 Minuten auf 90 %, während eine andere Ansicht offen ist | gerade Linie | **Berg in der Kurve** |
| Hebräisch | „85:91“ | **richtig herum** |
| Englisch mit 12 Stunden und der Zeitzone von Home Assistant (Berlin), Browser in New York | um 19:17 Uhr „13:17“ | um 21:12 Uhr **„9:12 PM“** |
| Home Assistant zweimal für 3 Minuten abgeschossen, dieselbe Aufzeichnung mit beiden Boards | nur die zweite Lücke | **beide Lücken** |
| Vier Kerne, danach zwei, danach wieder vier | zwei Entitäten bleiben „nicht verfügbar“ | **weg und wieder da**, auch mit eigenem Namen und eigener Entitäts-ID |
| `/proc/uptime` im Betrieb weg | die ganze Laufzeit fehlt | **nur „Rechner gestartet“ fehlt**, im Log steht es einmal |
| Anlage bei offenem Board auf °F umgestellt | Skala bis 100 neben „121,3 °F“ | **32 bis 212** |
| Vier SATA-Platten, zwei NVMe, zwei Ordner „backup“, PC und Handy | zweimal „backup“ | **jeder Name nur einmal**, in allen Designs |
| Schrift beim Öffnen gesperrt, danach wieder erreichbar | fehlt bis zum Neuladen | **nach 30 Sekunden da**, nach einem Verbindungsabbruch sofort |
| Drei Leerzeichen als Name (2026.8.0, Deutsch und Französisch) | wird angenommen, die Entitäten heißen dann nur `sensor.cpu_auslastung` | **Hinweis am Feld** |

**Umstieg** in einem laufenden Home Assistant mit zwei NVMe: Mit 0.3.8 zeigte das Modul „nvme0“ nach vertauschten Nummern 44 statt 33 °C. Nach dem
Update blieben Module, Titel, Entitäts-IDs und Verlauf gleich, und beim nächsten Tausch der Nummern änderte sich nichts mehr. Zurück auf 0.3.8 fehlt bei
gleichen Platten „Aktuell“, bis man sie im Modul neu auswählt, alles andere läuft. Wieder auf 0.3.9 ist auch das zurück.

## Aufwand

| | Dateizugriffe je Abfrage | Rechenzeit je Abfrage | Anteil an einem Kern bei 30 s |
|---|---|---|---|
| 12 SATA-Platten angedockt | 228 → **384** | 8,8 → **11,2 ms** | 0,029 → **0,037 %** |
| 2 NVMe und CPU angedockt, ohne SATA | 21 → **21** | 0,65 → **0,69 ms** | 0,002 → **0,002 %** |

Mehr braucht nur die Adresse der SATA-Platten, denn der Anschluss steht in einer eigenen Datei. Sie liegt im Kernel, die Platte wird dafür nicht geweckt.

## Was gleich geblieben ist

Speicherformat, Einstellungen, Entitäten, Schlüssel der Attribute und die Kennungen aller Fühler außer denen gleicher NVMe und SATA-Platten.

## Bewusst so

Entscheidungen und Grenzen, die beim Prüfen wie Fehler aussehen können. Neu in dieser Version:

- **Die Adresse gehört zum Steckplatz, nicht zur Platte.** Wer eine Platte umsteckt oder austauscht, misst mit demselben Modul weiter an der
  alten Stelle. So war es auch bisher. Die Seriennummer stünde sonst in Home Assistant und auf jedem Bildschirmfoto.
- **Umzug der alten Kennungen:** Es gilt, welche Platte beim ersten Start mit 0.3.9 gerade „nvme0“ heißt. Home Assistant startet beim Update neu,
  der Rechner nicht, es ist also die, die das Modul kurz davor gezeigt hat. Der Titel des Moduls bleibt, auch wenn darin „(nvme0)“ steht. Er
  ist jetzt ein Name wie jeder andere.
- **Andere Nummern von Linux bleiben, wie sie sind:** SATA-Platten an einem SAS-Controller und Fühler auf RAM-Riegeln, auch hier nur bei
  mehreren gleichen. Vergibt Linux dort nach einem Start des Rechners andere, fehlt der Wert meist, und im Log steht „nicht gefunden“. Bei zwei
  SAS-Controllern kann er auch von einer anderen Platte stammen.
- **Ohne Verbindung stehen die letzten Werte noch 5 Sekunden da.** Sonst flackerte das Board bei jedem kurzen Aussetzer im WLAN. Solange die
  Seite im Hintergrund liegt, läuft die Frist nicht, denn dort trennt Home Assistant nach 5 Minuten selbst. Fällt der ganze Rechner aus,
  merkt das der Browser erst mit der nächsten Prüfung von Home Assistant, nach höchstens 45 Sekunden.
- **War die Karte weniger als 10 Sekunden weg**, holt sie ihre Kurve nicht neu. Mehr als ein Messwert kann dann nicht fehlen.
- **Ganze Grad in der Fühlerauswahl:** Ob Komma oder Punkt, steht im Benutzerprofil, und das kennt der Dialog nicht.
- **Abgeschaltete Prozessorkerne** behalten ihre Entität als „nicht verfügbar“, denn die Lücke soll man sehen. Ob es einen Kern noch gibt, prüft
  Systempuls beim Start und beim Neuladen, nicht im laufenden Betrieb.
- **Lücken in der CPU-Kurve** erkennt das Board an „HA gestartet“. Ist der Wert nicht angehakt, zieht es den letzten Messwert durch. Voreingestellt
  ist er.

Schon länger so:

- **Reihenfolge beim belegten Anteil:** „Belegt Prozent“, dann 100 minus „Frei Prozent“ (beim RAM
  „Verfügbar Prozent“), dann das Attribut `belegt_prozent`, dann die Rechnung aus belegt und frei, beim
  RAM auch mit „gesamt“. Es gilt der erste, der gerade einen Messwert hat. Ein eigener Prozentwert geht
  dem Attribut also immer vor, denn das könnte älter sein. Das Attribut zählt nur, solange die Menge, an
  der es hängt, selbst einen Messwert hat.
- **Laufwerke ohne bekannten Anteil:** Dort steht weiter „/config: – %“. Mit „gesamt“ wird nicht
  gerechnet, weil manche Dateisysteme einen Teil zurückhalten.
- **Durchschnitt der Kerne:** Ausgeblendete Kerne zählen mit, auch bei der Frage, ob die CPU noch
  antwortet. In Home Assistant deaktivierte kann das Board nicht sehen. Eine Kurve der letzten Stunde
  gibt es dafür nicht. Das Terminal zeigt nur die sichtbaren Kerne selbst.
- **Ausgeblendete „Auslastung“:** Sie bleibt auch auf dem Board weg, und die Kerne ersetzen sie nicht.
  Misst dann von den sichtbaren CPU-Werten keiner mehr, heißt es „CPU: kein Signal“.
- **CPU-Auslastung und Zählerreset:** M01 betrifft nur Netzwerk und Datenträger. Die Zähler der CPU
  beginnen erst mit einem Neustart des Rechners von vorn, und dann startet auch Home Assistant neu.
- **Mehrere Änderungen während des Neuladens:** Jede löst danach ein eigenes Neuladen aus. Eine einzelne
  Änderung im normalen Betrieb lädt wie bisher genau einmal neu.
- **Netzwerk warnt nur mit „Empfangen Prozent“ oder „Senden Prozent“.** Beide sind nicht voreingestellt.
  So steht es in der README.
- **Nach einer Lücke fehlen die Werte „pro Sekunde“ einmal ein Intervall lang**, auch wenn dasselbe
  Laufwerk zurückkommt. Die zweite Messung nach 5 Sekunden gibt es nur nach einem Start und nach einer
  Änderung am Modul.
- **„Gelesen gesamt“ springt**, wenn am selben Pfad ein anderes Laufwerk mit höherem Zählerstand steckt.
  Die Langzeitstatistik zählt den Unterschied dann mit.
- **Gleichnamige Laufwerke** erkennt die Integration an einer Nummer, die Linux ab 5.15 vergibt. Auf
  älteren Kerneln fällt ein Tausch zwischen zwei Abfragen nicht auf.
- **Uhr zurückgestellt:** Wie Min und Max zustande kamen, weiß Systempuls nur für die laufende und die vorige Stunde, und nur bis zum nächsten
  Neustart. Springt die Uhr weiter zurück, kann bis zu eine Stunde lang ein Extremwert fehlen. Bei einem Sprung in eine frühere Stunde fehlt
  außerdem die älteste der 168, denn die ist dann schon gelöscht. Bis zu 168 Stunden aus der Zukunft bleiben zusätzlich gespeichert.
- **Nicht jeder angehakte Wert kommt aufs Board.** Von einem Laufwerk mit nur „Gesamt“ oder „Lesen“ und
  vom RAM mit nur „Gesamt“ oder „Frei“ meldet es nur den Ausfall. Der Vitalmonitor hat Platz für einen
  Netzwerkanschluss, die Abfahrtstafel für zwei, die Zeitung für drei. Gewarnt wird für alle.
- **Armaturenbrett und Aquarium** zeigen Warnungen als Lampe oder Farbe, nicht als Text. Text gibt es
  dort nur, wenn etwas nicht antwortet.
- **Übereinander eingehängte Laufwerke:** Was obenauf liegt, folgt aus der Reihenfolge in `/proc/self/mounts`. Falsch ist die nur,
  wenn jemand ein älteres Laufwerk mit `mount --move` über ein neueres schiebt oder mit `mount --beneath` eins darunter. Unter
  systemd lehnte der Kernel das Verschieben ab. Wo es geht, hängen die Dialoge trotzdem nicht mehr.
- **Laufwerk oder Fühler, der nicht antwortet:** Die Dialoge warten bis zu 10 Sekunden, denn eine schlafende Platte braucht manchmal so lange.
  Alle werden zugleich gefragt, höchstens 16. Ist dieselbe Platte mehrfach eingehängt, geht es bei ihr der Reihe nach bis zum ersten Ort, der
  antwortet. So bleibt ein Ort in einem toten Netzlaufwerk unberührt, wenn sie woanders zu sehen ist. Hängt ein Laufwerk schon beim Suchen
  und ein anderes erst beim Lesen, sind es zweimal 10 Sekunden. Für die laufende Abfrage gilt wie bisher die Grenze von 5 Sekunden.
- **Abbrechen lässt sich ein hängender Zugriff nicht.** Von den Dialogen bleibt je Laufwerk und Fühler höchstens einer übrig, bis die Störung
  endet. Hängt er länger als 5 Minuten, darf der nächste Dialog einen neuen versuchen. Von der laufenden Abfrage bleibt einer übrig, bei
  CPU-Fühlern zwei, und jedes Neuladen versucht es einmal neu. Sie laufen in eigenen Fäden und halten nichts anderes auf.
- **Hängt einer von zwei gleichen Fühlern**, zeigt die Auswahl den anderen gleich mit Gerät, zum Beispiel „nvme · Composite (01:00.0)“. Ohne das
  Gerät wäre seine Kennung nicht mehr eindeutig, sobald der erste wieder misst.
- **„Internet“ steht nicht am VPN**, wenn es nur 0.0.0.0/1 und 128.0.0.0/1 über die Standardroute legt, obwohl der Verkehr dann hindurchgeht.
  Er läuft außerdem über den Anschluss dahinter, und der ist auch ohne VPN da. Setzt ein VPN selbst die bevorzugte Standardroute, steht es
  am VPN. Ohne IPv4 steht es nirgends.
- **Load:** Die drei Werte und „Load Prozent“ fehlen zusammen, auch wenn nur einer davon nicht zu lesen ist.
- **Verdecktes Laufwerk:** Es gilt wie ein ausgehängtes. Seine Werte fehlen, im Log steht dazu nichts.
- **Jedes Laufwerk, jeder Anschluss und jeder Fühler liest für sich**, und doppelte Namen zählt `count()`. Warum, steht in den
  Testberichten zu 0.3.6 bis 0.3.8.
- **CPU-Fühler nach einem Treiberwechsel:** Hat er danach eine andere Nummer, findet ihn erst die nächste Abfrage. So lange fehlen die
  Messungen dazwischen. Kommt er unter derselben Nummer wieder, geht es sofort weiter. Unbemerkt bliebe nur ein Wechsel hin und zurück
  innerhalb einer einzigen Messung, also in weniger als einer Millisekunde.
- **Gleiche Fühler ohne Gerät dahinter**, etwa zwei Thermalzonen derselben Art, unterscheidet nur ihre Nummer. Tauschen sie die, fällt
  es nicht auf. Das gilt für die Abfrage und die Messungen dazwischen gleich.
- **„Modul hinzufügen“ zeigt auch Laufwerke, die da sind, aber gerade keine Werte liefern.** Wer so eines wählt, erfährt es im nächsten
  Schritt. Nur bei der ersten Einrichtung sucht Systempuls selbst aus.
- **Defekte Zeile bei CPU und RAM:** Trifft sie einen Wert, der gebraucht wird, fehlt das Modul für diese Abfrage ganz. Sonst
  stünde dort etwas Falsches, etwa ein Kern zu wenig oder ein voller Swap.

## Nicht geprüft

- Ein echter Rechner mit zwei NVMe oder mehreren SATA-Platten. Die Kernel sind echt, die Platten nachgebaut.
- Ein echtes Handy mit Kerbe und die App von Home Assistant. Kerbe und untere Leiste sind im Browser nachgestellt.
- Eine echte virtuelle Maschine mit Home Assistant, der Kerne weggenommen werden. Der Kernel ist echt, Home Assistant bekam die Kerne nachgestellt.
- Safari und Firefox. Alle Bilder und Messungen stammen aus Chromium.
- Das Board in Home Assistant 2026.10.4 in der echten Oberfläche. Der Aufbau der Seite ist dort derselbe wie in den beiden geprüften Versionen.
- Echte Geräte mit Raspberry Pi oder AMD und ein echtes NAS.
- NFS, SMB und eine sterbende NVMe in virtuellen Maschinen. Das lief zuletzt mit 0.3.6 und 0.3.8, der Code dafür ist unverändert.
- Windows, denn dort läuft Systempuls nicht.
- Die Texte in den 43 Sprachen außer Deutsch durch Muttersprachler. Neu dazugekommen sind vier je Sprache: die Namen der Attribute und der Hinweis auf
  den fehlenden Namen. Dessen Wortlaut folgt der Oberfläche von Home Assistant, wo es ihn dort schon gibt.

## Selbst nachprüfen

Die Befehle stehen in der [README](README.md#entwicklung-und-tests).
