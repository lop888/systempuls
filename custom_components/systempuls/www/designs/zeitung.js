/** Zeitung: "Der Systembote" berichtet. Schlagzeilen und Texte richten sich nach den Werten. */
const SATZ = "SP Old Standard";
const FRAKTUR = "SP Unifraktur";

export const schriften = [
  [SATZ, "old-standard-400.woff2", { weight: "400" }, "ext kyr"],
  [SATZ, "old-standard-700.woff2", { weight: "700" }, "ext kyr"],
  [SATZ, "old-standard-400-kursiv.woff2", { weight: "400", style: "italic" }, "ext kyr"],
  [FRAKTUR, "unifrakturcook.woff2", {}],
];

export const stil = `
.zeitung{--tinte:#1a1917;color:var(--tinte);font:400 clamp(18px,1.25cqw,23px)/1.4 "${SATZ}","Times New Roman",serif;padding:clamp(16px,3.2cqw,46px);
  background:radial-gradient(130% 80% at 50% 0,#e6e4de,#d3d1ca);hyphens:auto}
.zeitung .kopf{text-align:center}
.zeitung .kopf h2{font:400 clamp(min(50px,14cqw),10cqw,128px)/1.02 "${FRAKTUR}","${SATZ}",serif;padding-bottom:clamp(6px,1cqw,14px)}
.zeitung .kopf .schlicht{font-family:"${SATZ}",serif;font-weight:700;font-size:clamp(38px,7.6cqw,98px);line-height:1.15}
.zeitung .leiste{display:flex;flex-wrap:wrap;justify-content:space-between;gap:0 24px;padding:5px 2px;font-size:17px;
  border-top:3px solid;border-bottom:1px solid;box-shadow:0 -6px 0 -5px var(--tinte)}
.zeitung h3{font-weight:700;line-height:1.06;hyphens:manual;text-wrap:balance}
.zeitung .aufmacher{display:grid;grid-template-columns:minmax(0,1.75fr) minmax(0,1fr);grid-template-rows:auto auto 1fr;gap:4px clamp(20px,3cqw,42px);padding:clamp(14px,2cqw,26px) 0;border-bottom:1px solid}
.zeitung .aufmacher h3{font-size:clamp(38px,6.2cqw,84px);letter-spacing:-.015em}
.zeitung .unter{font-style:italic;font-size:clamp(20px,2.2cqw,28px);line-height:1.25;padding-bottom:14px}
.zeitung .text:has(p+p){columns:2 230px;column-gap:clamp(18px,2.4cqw,32px)}
.zeitung p+p{text-indent:1.3em}
.zeitung .text p:first-child::first-letter{float:left;font-weight:700;font-size:3.45em;line-height:.8;padding:.06em .09em 0 0}
.zeitung figure{grid-area:1/2/4/3;align-self:start}.zeitung figure svg{display:block;width:100%;border:1px solid}
.zeitung figcaption{font-style:italic;font-size:16px;line-height:1.3;padding-top:5px}
.zeitung .spalten{columns:3 270px;column-gap:clamp(24px,3.4cqw,48px);column-rule:1px solid #1a191788;padding-top:18px}
.zeitung article{break-inside:avoid;padding-bottom:14px;margin-bottom:14px;border-bottom:1px solid #1a191788}
.zeitung article h3{font-size:27px;padding-bottom:5px}
.zeitung .kasten{margin-bottom:22px;border:2px solid;outline:1px solid;outline-offset:-6px;padding:16px 18px 14px;text-align:center}
.zeitung .kasten h3{font-size:30px}.zeitung .kasten .zahl{font-weight:700;font-size:44px;line-height:1.15;padding-top:4px}.zeitung .kasten p{text-indent:0}
.zeitung table{width:100%;border-collapse:collapse}.zeitung td,.zeitung th{padding:2px 0;font-weight:400;text-align:left;border-bottom:1px dotted}
.zeitung td+td,.zeitung th+th{text-align:right;padding-left:10px}.zeitung th{font-style:italic}.zeitung tr:last-child td{border-bottom:0}
.zeitung .kurve{display:block;width:100%;height:74px;overflow:visible;margin:4px 0 2px}
.zeitung [data-id]:hover{text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:3px}
@container (max-width:680px){
  .zeitung .aufmacher{grid-template-columns:minmax(0,1fr);grid-template-rows:none}.zeitung figure{grid-area:3/1;max-width:340px;margin:0 auto 10px}
  .zeitung .leiste{justify-content:center;text-align:center}
}
`;

/** Der Rechner als Holzstich, je nach Lage schlafend, wach, im Stress, verletzt oder unerkannt. */
function zeichnung(s, art) {
  const p = (d, mehr = {}) => s("path", { d, ...mehr });
  const k = (cx, cy, r, mehr = {}) => s("circle", { cx, cy, r, ...mehr });
  const linien = (n, f) => p(Array.from({ length: n }, (_, i) => f(i)).join(""), { "stroke-width": 1 });
  const voll = { fill: "var(--tinte)" };
  const papier = { fill: "#dddbd4" };
  const gesicht = {
    schlaf: [p("M136 128q10 9 20 0M176 128q10 9 20 0"), p("M158 152q8 6 16 0"),
      p("M118 78C130 30 190 14 236 44q-6 12-12 14Q206 44 196 78z", papier), k(236, 52, 10, papier), p("M114 72h90v14h-90z", papier),
      linien(9, (i) => `M${132 + i * 8} ${72 - i * 2}l${10 + i}-${18 + (i % 3) * 5}`),
      ...[[228, 104, 15], [248, 80, 20], [272, 50, 27]].map(([x, y, g]) => p(`M${x} ${y}h${g}l-${g} ${g}h${g}`, { "stroke-width": 3 }))],
    wach: [k(146, 126, 9, papier), k(186, 126, 9, papier), k(148, 127, 4, voll), k(188, 127, 4, voll), p("M144 148q22 20 44 0"), p("M136 110l18-3M178 107l18 3"),
      p("M226 146q26-6 34-34", { "stroke-width": 5 }), p("M246 78h42v40h-42z", papier), linien(5, (i) => `M252 ${86 + i * 6}h${i % 2 ? 22 : 30}`), p("M106 150q-22 8-24 30", { "stroke-width": 5 })],
    stress: [k(146, 124, 12, papier), k(186, 124, 12, papier), k(146, 126, 3, voll), k(186, 126, 3, voll), p("M134 102l20 8M198 102l-20 8", { "stroke-width": 3 }),
      s("ellipse", { cx: 166, cy: 155, rx: 13, ry: 9, ...voll }), ...[[112, 96], [222, 92], [230, 122]].map(([x, y]) => p(`M${x} ${y}q-9 13 0 16q9-3 0-16z`, papier)),
      ...[130, 166, 202].map((x) => p(`M${x} 62q-9-10 0-19t0-19`, { "stroke-width": 2.4 })), p("M226 150q28-2 30-38M106 150q-28-2-30-38", { "stroke-width": 5 })],
    verletzt: [p("M138 120l14 14m0-14l-14 14"), k(186, 127, 9, papier), k(186, 128, 4, voll), p("M146 156q20-14 40 0"),
      p("M108 92l116-22v16l-116 22z", papier), p("M146 74h24v10h10v0M152 74v28m12-30v28", { "stroke-width": 1 }), p("M226 170h34q12 0 12 14v8M272 192v10M264 202h18v22h-18zM268 224v10M278 224v10")],
    fehlt: [s("text", { x: 166, y: 168, "font-size": 92, "font-weight": 700, "text-anchor": "middle", stroke: "none", ...voll, text: "?" })],
  }[art];
  return s("svg", { viewBox: "0 0 330 270", fill: "none", stroke: "var(--tinte)", "stroke-width": 2.2, "stroke-linecap": "round", "stroke-linejoin": "round", role: "img" },
    linien(34, (i) => `M0 ${8 + i * 6.2}h330`), s("rect", { x: 104, y: 76, width: 124, height: 162, stroke: "none", ...papier }), p("M228 82l26-10v148l-26 12z", papier),
    linien(24, (i) => `M229 ${88 + i * 6}l25-9`), linien(12, (i) => `M${106 + i * 2} 80v152`),
    p("M0 236h330v34H0z", papier), linien(9, (i) => `M0 ${238 + i * 4}h330`), p("M96 240q70 12 172-8l-20-4z", voll),
    s("rect", { x: 104, y: 76, width: 124, height: 162, rx: 4 }), p("M112 176h108M112 184h108M112 192h108", { "stroke-width": 1.2 }), k(208, 214, 7), k(208, 214, 2, voll), p("M120 210h54M120 218h40"),
    p("M118 238v8h20v-8M194 238v8h20v-8", papier), ...gesicht);
}

export function bauen(el, d, { t, satz, gross, einheit, h, s, stufe, anteil, lage: satzZurLage, kennt, seit, dauer, datum, verlauf, prozent, sprache }) {
  el.lang = sprache;
  const absatz = (text, ...pfade) => h("p", {}, ...satz(text, ...pfade));
  const titel = (text) => h("h3", { text });
  const stumm = t("kein Signal", "no signal");
  const unbeantwortet = t("Mehrere Anfragen der Redaktion blieben unbeantwortet. Sobald wieder Zahlen eintreffen, berichten wir.", "Several requests from our newsroom went unanswered. We will report as soon as figures arrive.");
  /** Der wievielte Tag des Jahres. Gerundet, weil im Sommer eine Stunde fehlt. */
  const tag = () => {
    const heute = new Date();
    return Math.round((new Date(heute.getFullYear(), heute.getMonth(), heute.getDate()) - new Date(heute.getFullYear(), 0, 0)) / 864e5);
  };

  const nummer = h("span");
  const uhrzeit = h("span");
  const aufmacher = h("div", { class: "aufmacher" });
  const spalten = h("div", { class: "spalten" });
  const name = t("Der Systembote", "The System Herald");
  el.append(h("div", { class: "kopf" }, h("h2", { class: /[^\x20-\xff’]/.test(name) && "schlicht", text: name }),
    h("div", { class: "leiste" }, nummer, uhrzeit, h("span", { text: t("Heimatzeitung für {0}", "Local paper for {0}", d.name || "Home Assistant") }),
      h("span", { text: t("Auflage: {0}", "Circulation: {0}", d.alle.length) }))), aufmacher, spalten);

  /** Die wichtigste Nachricht des Tages: [Schlagzeile, [Unterzeile, Pfad], Absätze, Bild, Bildunterschrift] */
  const nachricht = (x) => {
    const m = x.meldungen[0];
    const i = x[m?.modul]?.findIndex?.((z) => Object.values(z).some((w) => w?.id === m.id));
    const last = [`${t("CPU-Last", "CPU load")}: {0}`, "cpu.auslastung"];
    const gedraenge = t("Bitte rücken Sie zusammen.", "Please move closer together.");
    const arbeit = t("Der Prozessor bei der Arbeit.", "The processor at work.");
    const ruhe = t("Alles ruhig im Serverschrank", "All quiet in the server cabinet");
    const luecken = x.stumm.length + x.offen.length > 0; // dann ist nicht "alles ruhig"
    const keinBild = ["fehlt", t("Kein aktuelles Bild verfügbar.", "No current picture available.")];
    if (m?.modul === "cpu") return [t("Prozessor am Anschlag", "Processor at its limit"), last, [
      t("In allen Kernen wird ohne Pause gearbeitet. Wer den Auftrag erteilt hat, blieb bis Redaktionsschluss offen.", "Every core is working without a break. Who placed the order was still unclear when we went to press."),
      t("Beobachter raten, zuerst nach laufenden Sicherungen, Importen und frisch installierten Apps zu sehen. Hält die Lage länger an, lohnt ein Blick ins Protokoll.", "Observers suggest checking running backups, imports and newly installed apps first. If it goes on, the log is worth a look.")],
      "stress", t("Der Prozessor heute. Um ein Foto zu bitten, wagte niemand.", "The processor today. Nobody dared to ask for a photo.")];
    if (m?.modul === "ram") return [t("Der Speicher wird knapp", "Memory is running short"),
      x.ram.verfuegbar ? [`${t("RAM verfügbar", "RAM available")}: {0}`, "ram.verfuegbar"] : [`${t("RAM belegt", "RAM used")}: {0}`, x.ram.belegt_prozent ? "ram.belegt_prozent" : "ram.belegt"], [
      t("Zwischen den Speicherriegeln wird es eng. Anwendungen berichten von zähen Verhandlungen um die letzten freien Seiten.", "Space between the memory modules is tight. Applications report tough negotiations over the last free pages."),
      t("Wird es noch enger, beendet Linux von sich aus einzelne Programme. Wer das vermeiden will, schaut nach, welche App am meisten belegt.", "If it gets any tighter, Linux will end programs on its own. To avoid that, check which app uses the most.")],
      "stress", gedraenge];
    if (m?.modul === "temperatur") return [t("Hitzewelle im Gehäuse", "Heat wave inside the case"), [`${m.name}: {0}`, `temperatur.${i}.aktuell`], [
      t("Die Lüfter arbeiten in Sonderschicht. Der Wetterdienst rät, die Staubfilter zu prüfen und den Rechner nicht in die Sonne zu stellen.", "The fans are working overtime. The weather service recommends checking the dust filters and keeping the machine out of the sun."),
      t("Steigt die Temperatur weiter, drosselt der Prozessor von selbst sein Tempo.", "If the temperature keeps rising, the processor will slow itself down.")],
      "stress", t("Schweißtreibend: Szene von heute.", "Sweaty work: a scene from today.")];
    const menge = m?.modul === "datentraeger" && ["belegt_prozent", "belegt", "frei"].find((art) => x.datentraeger[i][art]);
    if (menge) return [t("Kein Zimmer frei auf {0}", "No vacancies on {0}", m.name), [`${menge === "frei" ? t("Frei", "Free") : t("Belegt", "Used")}: {0}`, `datentraeger.${i}.${menge}`], [
      t("Wer hier noch etwas ablegen will, muss sich beeilen. Die Verwaltung spricht von einer angespannten Lage.", "Anyone who still wants to store something here should hurry. The management speaks of a tense situation."),
      t("Abhilfe schafft meist ein Blick auf alte Sicherungen, Aufnahmen und eine zu groß gewordene Datenbank.", "Old backups, recordings and an overgrown database are usually the place to look.")],
      "stress", gedraenge];
    if (m?.modul === "netzwerk") return [t("Stau auf {0}", "Traffic jam on {0}", m.name), [`${t("Auslastung", "Usage")}: {0}`, `netzwerk.${i}.${["empfangen_prozent", "senden_prozent"].find((art) => x.netzwerk[i][art]?.id === m.id)}`], [
      t("Auf der Hauptverkehrsader geht es nur noch langsam voran. Ortskundige werden gebeten, große Übertragungen auf die Nacht zu verschieben.", "Things are moving slowly on the main road. Locals are asked to postpone large transfers until the night.")],
      "stress", gedraenge];
    if (m?.modul === "laufzeit") return [t("Wer hat den Stecker gezogen?", "Who pulled the plug?"), [t("Home Assistant wurde zuletzt nicht ordentlich beendet", "Home Assistant was not shut down properly last time")], [
      t("Der Betrieb brach ohne jede Vorwarnung ab. Ob Stromausfall, Absturz oder ein beherzter Griff zum Netzschalter, ist nicht bekannt.", "Operations stopped without any warning. Whether it was a power cut, a crash or a bold hand on the power switch is not known."),
      t("Zeugen werden gebeten, sich im Protokoll zu melden.", "Witnesses are asked to report to the log.")],
      "verletzt", t("Das Opfer ist wohlauf.", "The victim is doing fine.")];
    const v = x.cpu.auslastung?.v;
    if (x.cpu.auslastung && v == null) return [t("Der Prozessor schweigt", "The processor is silent"), [gross(stumm)], [unbeantwortet], ...keinBild];
    if (v == null && luecken) return [satzZurLage(x, ""), [""], [unbeantwortet], ...keinBild];
    if (v == null) return [ruhe, [satzZurLage(x, t("Alles im normalen Bereich.", "Everything is within the normal range."))], [
      t("Manchmal ist keine Nachricht die beste Nachricht.", "Sometimes no news is the best news.")], "schlaf", arbeit];
    if (v < 10) return [tag() % 2 && !luecken ? ruhe : t("Prozessor langweilt sich", "Processor is bored"),
      [t("Bei {0} Auslastung bleibt viel Zeit für ein Nickerchen", "At {0} load there is plenty of time for a nap"), "cpu.auslastung"], [
        t("Es war einer dieser Tage, an denen der Prozessor kaum gebraucht wurde. Aus dem Umfeld der Kerne heißt es, man habe die Zeit genutzt, um Strom zu sparen.", "It was one of those days when the processor was hardly needed. Sources close to the cores say they used the time to save power."),
        t("Wer jetzt etwas Größeres vorhat, etwa eine Sicherung oder ein Update, findet offene Türen. Für die nächsten Stunden rechnen Fachleute mit wenig Änderung.", "Anyone planning something bigger, such as a backup or an update, will find open doors. Experts expect little change over the next few hours.")],
      "schlaf", arbeit];
    return [v < 50 ? t("Reger Betrieb im Prozessor", "Busy day at the processor") : t("Viel zu tun, alles im Griff", "A lot to do, all under control"), last, [
      t("In den Kernen herrscht geschäftiges Treiben. Von Überlastung könne aber keine Rede sein, heißt es aus gut informierten Kreisen.", "The cores are bustling with activity. But well-informed circles say there is no question of overload."),
      t("Für zusätzliche Aufgaben ist weiterhin Platz. Die Redaktion bleibt dran.", "There is still room for more tasks. Our newsroom will keep an eye on it.")],
      "wach", t("Der Prozessor nimmt neue Aufträge entgegen.", "The processor taking new orders.")];
  };

  /** Artikel, dessen Wortlaut sich nur ändert, wenn sich sein Schlüssel ändert. */
  const teile = [];
  const teil = (rahmen, inhalt) => {
    let alt;
    teile.push((x) => {
      const [schluessel, ...kinder] = inhalt(x);
      if (schluessel === alt) return;
      alt = schluessel;
      rahmen.replaceChildren(...kinder.flat().filter(Boolean));
    });
    return rahmen;
  };
  const artikel = (inhalt, klasse = "") => spalten.append(teil(h("article", { class: klasse }), inhalt));

  teil(aufmacher, (x) => {
    const [schlagzeile, unter, texte, bild, legende] = nachricht(x);
    // Die Schlagzeile gehört der wichtigsten Meldung. Was es sonst noch gibt, steht als letzter Absatz darunter
    const [erste, ...andere] = x.meldungen;
    const sonst = satzZurLage({ ...x, meldungen: andere, stumm: x.stumm.filter((wer) => erste || wer !== "CPU") }, "");
    if (!schlagzeile.includes(sonst)) texte.push(sonst);
    return [schlagzeile + unter + texte, titel(schlagzeile), h("div", { class: "unter" }, ...satz(...unter)),
      h("div", { class: "text" }, ...texte.map((text) => absatz(text))), h("figure", {}, zeichnung(s, bild), h("figcaption", { text: legende }))];
  });

  if (d.temperatur.some((f) => f.aktuell)) artikel((x) => {
    const grade = x.temperatur.map((f) => f.aktuell?.v).filter((v) => v != null);
    const heiss = Math.max(...grade);
    const lage = !grade.length ? gross(stumm) : heiss >= 75 ? t("Hitzewarnung", "Heat warning") : heiss >= 50 ? t("Warm", "Warm") : t("Heiter bis kühl", "Fair and cool");
    return [lage, titel(t("Das Wetter", "The weather")), h("p", { text: lage }),
      ...x.temperatur.flatMap((f, i) => f.aktuell ? [h("div", { class: "zahl", "data-w": `temperatur.${i}.aktuell` }), h("p", { text: f.name }),
        f.max_7_tage && f.min_7_tage && absatz(t("7 Tage: {0} bis {1}", "7 days: {0} to {1}"), `temperatur.${i}.min_7_tage:zahl`, `temperatur.${i}.max_7_tage`)] : [])];
  }, "kasten");

  if (Object.keys(d.ram).length) artikel((x) => {
    const v = anteil(x.ram);
    const lage = x.offen.includes("RAM") ? "RAM" : v == null ? `RAM: ${stumm}` : stufe("ram", v) ? t("Der Speicher wird knapp", "Memory is running short") : v < 50 ? t("Viel Luft im Speicher", "Plenty of room in memory") : t("Speicher gut gebucht", "Memory well booked");
    const { gesamt, verfuegbar, belegt_prozent, belegt } = x.ram;
    return [lage, titel(lage),
      verfuegbar && (gesamt ? absatz(t("Von {0} Arbeitsspeicher stehen {1} zur Verfügung.", "Of {0} of memory, {1} are available."), "ram.gesamt", "ram.verfuegbar") : absatz(`${t("RAM verfügbar", "RAM available")}: {0}`, "ram.verfuegbar")),
      (belegt_prozent || belegt) && absatz(`${t("Belegt", "Used")}: {0}`, belegt_prozent ? "ram.belegt_prozent" : "ram.belegt")];
  });

  d.datentraeger.forEach((p, i) => artikel((x) => {
    const n = x.datentraeger[i];
    const voll = anteil(n);
    const eng = stufe("datentraeger", voll) > 0;
    const frei = n.frei ? "frei" : n.frei_prozent && "frei_prozent";
    if (![n.frei, n.frei_prozent, n.belegt, n.belegt_prozent].some((w) => w?.ok)) {
      return ["weg", titel(`${n.name}: ${stumm}`), absatz(unbeantwortet)];
    }
    return [voll == null ? "offen" : eng, titel(voll == null ? n.name : eng ? t("Wohnungsnot", "Housing shortage") : t("Zu vermieten", "To let")),
      frei && h("div", { class: "zahl", "data-w": `datentraeger.${i}.${frei}` }),
      h("p", { text: !frei ? n.name : eng ? t("sind auf {0} noch zu haben. Bewerber stehen Schlange.", "is all that is left on {0}. Applicants are queuing up.", n.name) : t("in ruhiger Lage auf {0}, sofort bezugsfrei.", "in a quiet spot on {0}, available now.", n.name) }),
      (n.belegt_prozent || n.belegt) && absatz(`${t("Belegt", "Used")}: {0}`, `datentraeger.${i}.${n.belegt_prozent ? "belegt_prozent" : "belegt"}`)];
  }, "kasten"));

  if (d.netzwerk.some((n) => n.rein || n.raus)) artikel((x) => {
    const voll = x.netzwerk.some((n) => stufe("netzwerk", Math.max(n.empfangen_prozent?.v ?? 0, n.senden_prozent?.v ?? 0)));
    const still = (n) => !n.rein?.ok && !n.raus?.ok;
    const lage = voll ? t("Verkehr: Stau", "Traffic: congestion") : x.netzwerk.every(still) ? `${t("Netzwerk", "Network")}: ${stumm}` : t("Verkehr: freie Fahrt", "Traffic: all clear");
    const zeilen = x.netzwerk.slice(0, 3).map((n) => (n.rein || n.raus) && `${n.name}: ${still(n) ? stumm : [
      n.rein && t("{0} stadteinwärts", "{0} inbound"), n.raus && t("{0} stadtauswärts", "{0} outbound").replace("{0}", "{1}")].filter(Boolean).join(", ")}`);
    return [lage + zeilen, titel(lage), ...zeilen.map((z, i) => z && absatz(z, `netzwerk.${i}.rein`, `netzwerk.${i}.raus`))];
  });

  if (d.laufzeit.unsauber_beendet || kennt(d, "ha") || kennt(d, "rechner")) artikel((x) => {
    const akte = x.laufzeit.unsauber_beendet;
    const unfall = akte?.v === "on";
    const dienst = [["Home Assistant", "ha"], [t("Rechner", "Host"), "rechner"]].filter(([, wer]) => seit(x, wer) != null).map(([wen, wer]) => `${wen}: ${dauer(seit(x, wer))}`);
    const weg = !dienst.length && (kennt(x, "ha") || kennt(x, "rechner")); // "Unsauber beendet" kennt Home Assistant auch dann noch
    return [[akte?.v, ...dienst].join(), titel(t("Polizeibericht", "Police report")),
      unfall ? absatz(t("Unbekannte haben Home Assistant aus dem laufenden Betrieb gerissen. Die Ermittlungen dauern an.", "Persons unknown interrupted Home Assistant while it was running. Investigations continue.")) : akte?.ok && absatz(t("Keine Vorkommnisse.", "No incidents.")),
      ...dienst.map((text) => h("p", { text })), (weg || akte?.ok === false) && h("p", { text: `${t("Laufzeit", "Uptime")}: ${stumm}` })];
  });

  // Kurszettel mit der Kurve der letzten Stunde
  let last;
  const kurve = s("svg", { class: "kurve", viewBox: "0 0 300 74", preserveAspectRatio: "none", fill: "none", stroke: "var(--tinte)" });
  const spitze = h("span");
  const zeichneKurve = () => {
    const werte = last.lesen(60);
    const da = werte.filter((v) => v != null);
    const oben = Math.max(5, ...da) * 1.08;
    const [x, y] = [(i) => (i / 59) * 300, (v) => 72 - (v / oben) * 70];
    kurve.replaceChildren(s("path", { d: "M0 73.5H300", "vector-effect": "non-scaling-stroke" }),
      s("path", { "stroke-width": 2, "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke", d: werte.map((v, i) => (v == null ? "" : `${werte[i - 1] == null ? "M" : "L"}${x(i).toFixed(1)} ${y(v).toFixed(1)}${werte[i - 1] == null && werte[i + 1] == null ? "h.5" : ""}`)).join("") }));
    spitze.textContent = da.length ? `Max: ${prozent(Math.max(...da), 1)}` : "";
  };
  // Für den Durchschnitt der Kerne (ohne id) hat Home Assistant keinen Verlauf
  if (d.cpu.auslastung?.id) last = verlauf(d.cpu.auslastung, d.laufzeit.ha_start, zeichneKurve);
  const kurse = [["cpu.load_1", "Load 1 min"], ["cpu.load_5", "Load 5 min"], ["cpu.load_15", "Load 15 min"], ["cpu.takt", t("Takt", "Clock")], ["ram.swap_belegt_prozent", "Swap"],
    ...d.netzwerk.slice(0, 2).flatMap((n, i) => [[`netzwerk.${i}.empfangen_gesamt`, `${n.name} ↓`], [`netzwerk.${i}.gesendet_gesamt`, `${n.name} ↑`]])].filter(([pfad]) => pfad.split(".").reduce((o, k) => o?.[k], d));
  if (last || kurse.length) artikel(() => ["fest", titel(t("Börse", "Stock market")),
    ...(last ? [h("p", { text: `${t("CPU-Last", "CPU load")}, ${einheit(60, "minute", "short")}` }), kurve, h("p", {}, spitze)] : []),
    kurse.length ? h("table", {}, ...kurse.map(([pfad, text]) => h("tr", {}, h("td", { text }), h("td", {}, h("span", { "data-w": pfad }))))) : null]);

  let gemerkt;
  return (x) => {
    nummer.textContent = t("Nr. {0}", "No. {0}", tag());
    uhrzeit.textContent = datum(Date.now(), { weekday: "long", day: "numeric", month: "long", year: "numeric" });
    teile.forEach((f) => f(x));
    if (last && x.cpu.auslastung?.text !== gemerkt) last.neu(x.cpu.auslastung);
    gemerkt = x.cpu.auslastung?.text;
    if (last) zeichneKurve();
  };
}
