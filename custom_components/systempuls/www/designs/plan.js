/** Blaupause: jedes Bauteil als Einzelteilzeichnung. Bemaßt und schraffiert ist maßstäblich, was belegt ist. */
const HAND = "SP Architects Daughter";

export const schriften = [[HAND, "architects-daughter.woff2", {}, "ext"]];

export const stil = `
.plan{--strich:#e9f1ff;--fein:#a9c4ee;padding:clamp(10px,2cqw,26px);background-color:#17498c;background-image:
  linear-gradient(#ffffff1f 1px,#0000 1px),linear-gradient(90deg,#ffffff1f 1px,#0000 1px),
  linear-gradient(#ffffff0d 1px,#0000 1px),linear-gradient(90deg,#ffffff0d 1px,#0000 1px),
  radial-gradient(120% 90% at 30% 20%,#2360ad66,#0d346b88);
  background-size:100px 100px,100px 100px,20px 20px,20px 20px,100% 100%;color:var(--strich);
  font:400 18px/1.35 "${HAND}","Segoe Print","Comic Sans MS",cursive}
.plan .rahmen{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,max(290px,23cqw)),1fr));min-height:calc(var(--sp-hoehe,0px) - clamp(20px,4cqw,52px));
  border:2.5px solid var(--strich)}
.plan .teil{display:flex;flex-direction:column;padding:14px 18px 10px;box-shadow:0 0 0 .5px #a9c4ee88}
.plan .teil h3{font:inherit;font-size:19px}
.plan svg{flex:1;display:block;width:100%;min-height:190px;max-height:270px;fill:none;stroke:var(--strich);stroke-width:2;stroke-linejoin:round;stroke-linecap:round;overflow:visible}
.plan svg text{fill:var(--strich);stroke:none;font:400 17px "${HAND}","Segoe Print",cursive;text-anchor:middle}
.plan .fein{stroke:var(--fein);stroke-width:1.2}
.plan .mass{stroke-width:1.3}
.plan .gross{font-size:25px}
.plan [data-stufe="1"]{--strich:#ffe37a}.plan [data-stufe="2"]{--strich:#ffb09a}
.plan .schrift{grid-column:-2/-1;display:grid;grid-template-columns:fit-content(48%) 1fr;align-self:end;margin:clamp(10px,2cqw,22px);border:2px solid var(--strich);font-size:17px;background:#17498c}
.plan .schrift>*{padding:5px 10px;border-bottom:1px solid var(--fein)}.plan .schrift>*:nth-last-child(-n+2){border-bottom:0}
.plan .schrift>:nth-child(odd){color:var(--fein);border-right:1px solid var(--fein)}.plan .schrift>:nth-child(even){overflow-wrap:anywhere}
.plan .muster{display:block;height:100%;min-height:20px;border:1.5px solid var(--strich);background:repeating-linear-gradient(-45deg,var(--strich) 0 2.5px,#0000 2.5px 9px)}
.plan .schrift .name{font-size:22px;line-height:1.2}
`;

export function bauen(el, d, { t, klein, h, s, knopf, prozent, anteil, grad, lage, kennt, fluss, stufe, seit, dauer, datum, takt }) {
  const rahmen = h("div", { class: "rahmen" });
  el.append(rahmen);
  const neu = [];
  const p = (weg, klasse) => s("path", { d: weg, class: klasse });
  const text = (x, y, inhalt = "", mehr = {}) => s("text", { x, y, text: inhalt, ...mehr });
  /** Übersetztes Wort, das höchstens so breit wird; andere Alphabete laufen breiter. */
  const wort = (x, y, inhalt, breite) => text(x, y, inhalt, { style: `font-size:${Math.min(17, breite / inhalt.length / (/[^\0-\u024f]/.test(inhalt) ? 0.62 : 0.52)).toFixed(1)}px` });
  let nr = 0;

  const teil = (titel, modul, wieviel, ...inhalt) => {
    const feld = h("section", { class: "teil" }, h("h3", { text: `${String.fromCharCode(65 + nr++)}: ${titel}` }), s("svg", { viewBox: "0 0 320 220" }, ...inhalt));
    if (wieviel) neu.push((x) => (feld.dataset.stufe = stufe(modul, wieviel(x))));
    rahmen.append(feld);
    return feld;
  };
  /** Maßlinie von x1 bis x2 mit Pfeilen und Hilfslinien nach oben. */
  const masslinie = (y, hilfe = 14) => {
    const g = s("g", { class: "mass" }, p("", "fein"), p(""));
    return [g, (x1, x2) => {
      const eng = x2 - x1 < 22;
      const pfeil = (x, r) => `M${x} ${y}l${r * 9}-3.6v7.2z`;
      g.children[0].setAttribute("d", `M${x1} ${y - hilfe}V${y + 6}M${x2} ${y - hilfe}V${y + 6}`);
      g.children[1].setAttribute("d", eng
        ? `M${x1 - 22} ${y}H${x2 + 22}${pfeil(x1, -1)}${pfeil(x2, 1)}`
        : `M${x1} ${y}H${x2}${pfeil(x1, 1)}${pfeil(x2, -1)}`);
    }];
  };
  const schraffur = (id) => s("defs", {}, s("pattern", { id, width: 9, height: 9, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, s("path", { d: "M0 0V9", stroke: "var(--strich)", "stroke-width": 2.6 })));
  const fuell = (id, form) => { const f = s("g", { fill: `url(#${id})`, stroke: "none" }, form); return f; };

  if (d.cpu.auslastung) {
    // Lüfter dreht mit der Last, darunter die Auslastung als Maß über die Breite des Prozessors
    const fluegel = s("g", {}, ...[0, 1, 2, 3, 4, 5, 6].map((i) => s("path", { transform: `rotate(${(i * 360) / 7})`, d: "M4-11C20-24 25-41 13-55 5-57-2-55-7-51 3-38 1-22-6-10" })));
    const [linie, setze] = masslinie(184, 22);
    const wert = text(160, 206, "", { class: "gross" });
    const kerne = d.cpu.kerne || d.cpu.load_1;
    const a = teil(t("Prozessor", "Processor"), "cpu", (x) => x.cpu.auslastung?.v,
      s("rect", { x: 90, y: 14, width: 140, height: 140, rx: 5 }), s("circle", { cx: 160, cy: 84, r: 62 }), s("circle", { cx: 160, cy: 84, r: 65, class: "fein" }),
      ...[[100, 24], [220, 24], [100, 144], [220, 144]].map(([cx, cy]) => s("circle", { cx, cy, r: 4 })),
      p("M160 4V166M78 84H242", "fein"), s("g", { transform: "translate(160 84)" }, fluegel, s("circle", { r: 12 })),
      linie, wert,
      kerne && p("M206 40L262 22H308", "fein"), kerne && text(284, 16, "", { "data-w": d.cpu.kerne ? "cpu.kerne" : "cpu.load_1" }), kerne && wort(284, 40, d.cpu.kerne ? t("Kerne", "Cores") : "Load", 66));
    knopf(a, d.cpu.auslastung);
    let [winkel, tempo] = [0, 0];
    neu.push((x) => {
      const v = x.cpu.auslastung?.v;
      tempo = v == null ? 0 : 50 + v * 9;
      setze(90, 90 + 1.4 * (v ?? 0));
      wert.textContent = x.cpu.auslastung?.text ?? "–";
    });
    takt((sek) => fluegel.setAttribute("transform", `rotate(${(winkel = (winkel + tempo * sek) % 360).toFixed(1)})`));
  }

  if (Object.keys(d.ram).length) {
    const form = s("rect", { x: 20, y: 60, height: 76 });
    const [unten, setzeU] = masslinie(168, 26);
    const [oben, setzeO] = masslinie(32, -22);
    const [belegt, frei] = [text(0, 200, "", { class: "gross" }), text(0, 22)];
    const a = teil(t("Arbeitsspeicher", "Memory"), "ram", (x) => anteil(x.ram), schraffur("sp-ram"),
      fuell("sp-ram", form),
      p("M20 60H300V84a7 7 0 0 0 0 14V136H176v-9h-9v9H20V98a7 7 0 0 0 0-14z"),
      ...[34, 67, 100, 133, 178, 211, 244, 272].map((x, i) => s("rect", { x, y: 74, width: i > 6 ? 18 : 23, height: 34, fill: "#17498c" })),
      p(Array.from({ length: 17 }, (_, i) => `M${27 + i * 8} 136v-10`).join("") + Array.from({ length: 15 }, (_, i) => `M${182 + i * 8} 136v-10`).join(""), "fein"),
      unten, oben, belegt, frei);
    knopf(a, d.ram.belegt_prozent || d.ram.belegt || d.ram.verfuegbar);
    neu.push((x) => {
      const v = anteil(x.ram);
      const grenze = 20 + 2.8 * (v ?? 0);
      form.setAttribute("width", grenze - 20);
      setzeU(20, grenze);
      setzeO(grenze, 300);
      belegt.textContent = [x.ram.belegt?.text, x.ram.belegt_prozent?.text].filter(Boolean).join(" = ") || prozent(v, 1);
      belegt.setAttribute("x", Math.min(200, Math.max(110, (20 + grenze) / 2)));
      const rest = x.ram.verfuegbar || x.ram.verfuegbar_prozent;
      frei.textContent = rest ? `${klein(t("Verfügbar", "Available"))} ${rest.text}` : "";
      frei.setAttribute("x", Math.min(220, Math.max(100, (grenze + 300) / 2)));
    });
  }

  d.datentraeger.forEach((platte, i) => {
    // Plattenscheibe: der schraffierte Sektor ist belegt
    const id = `sp-hdd-${i}`;
    const sektor = p("");
    const [belegt, frei] = [text(258, 92, "", { class: "gross" }), text(258, 154)];
    const a = teil(`${t("Datenträger", "Disk")} ${platte.name}`, "datentraeger", (x) => anteil(x.datentraeger[i]), schraffur(id),
      fuell(id, sektor), s("rect", { x: 14, y: 8, width: 178, height: 204, rx: 8 }), s("circle", { cx: 102, cy: 100, r: 80 }), s("circle", { cx: 102, cy: 100, r: 24, fill: "#17498c" }), s("circle", { cx: 102, cy: 100, r: 6 }),
      p("M102 8V194M8 100H200", "fein"), s("circle", { cx: 172, cy: 192, r: 10, fill: "#17498c" }), p("M166 184L126 128l-8 2 40 60"),
      ...[[25, 19], [181, 19], [25, 201]].map(([cx, cy]) => s("circle", { cx, cy, r: 4 })),
      p("M150 66L212 98H306M160 136L212 160H306", "fein"), belegt, frei, wort(258, 118, klein(t("Belegt", "Used")), 90), wort(258, 180, klein(t("Frei", "Free")), 90));
    knopf(a, platte.belegt_prozent || platte.belegt || platte.frei);
    neu.push((x) => {
      const n = x.datentraeger[i];
      const v = anteil(n);
      const w = ((Math.min(99.9, v ?? 0) / 100) * 2 * Math.PI);
      sektor.setAttribute("d", `M102 100V20A80 80 0 ${v > 50 ? 1 : 0} 1 ${102 + 80 * Math.sin(w)} ${100 - 80 * Math.cos(w)}z`);
      belegt.textContent = (n.belegt_prozent || n.belegt)?.text ?? prozent(v, 1);
      frei.textContent = (n.frei || n.frei_prozent)?.text ?? prozent(v == null ? null : 100 - v, 1);
    });
  });

  d.temperatur.forEach((f, i) => {
    if (!f.aktuell) return;
    // Thermometer im Schnitt, Skala 0 bis 100 °C; die Klammer rechts ist die Spanne der letzten 7 Tage
    const y = (v) => 168 - 1.44 * Math.min(100, Math.max(0, v));
    const saeule = s("rect", { x: 96, width: 10, fill: "var(--strich)", stroke: "none" });
    const klammer = p("");
    const [hoch, tief] = [text(172, 0, "", { style: "text-anchor:start" }), text(172, 0, "", { style: "text-anchor:start" })];
    const spanne = f.max_7_tage && f.min_7_tage;
    const a = teil(`${t("Temperatur", "Temperature")} ${f.name}`, "temperatur", (x) => x.temperatur[i].aktuell?.v,
      p("M90 24a11 11 0 0 1 22 0V170a22 22 0 1 1-22 0z"), s("circle", { cx: 101, cy: 189, r: 14, fill: "var(--strich)", stroke: "none" }), saeule,
      p(Array.from({ length: 21 }, (_, k) => `M84 ${y(k * 5)}h${k % 5 ? -8 : -16}`).join(""), "fein"),
      ...[0, 25, 50, 75, 100].map((v) => text(50, y(v) + 6, grad(v, f.aktuell))), text(50, 10, f.aktuell.einheit || "°C"),
      text(222, 206, "", { class: "gross", "data-w": `temperatur.${i}.aktuell` }), spanne && klammer, spanne && hoch, spanne && tief);
    knopf(a, f.aktuell);
    neu.push((x) => {
      const n = x.temperatur[i];
      const v = n.aktuell?.v;
      saeule.setAttribute("y", y(v ?? 0));
      saeule.setAttribute("height", 180 - y(v ?? 0));
      if (!spanne) return;
      const [o, u] = [y(n.max_7_tage?.v ?? 0), y(n.min_7_tage?.v ?? 0)];
      klammer.setAttribute("d", `M120 ${o}h26M120 ${u}h26M136 ${o}V${u}${u - o > 20 ? `M136 ${u}l-3.6-9h7.2zM136 ${o}l-3.6 9h7.2z` : ""}`);
      hoch.textContent = `max ${n.max_7_tage?.zahl ?? "–"}`;
      tief.textContent = `min ${n.min_7_tage?.zahl ?? "–"}`;
      hoch.setAttribute("y", Math.max(18, o + 6));
      tief.setAttribute("y", Math.max(o + 26, u + 6));
    });
  });

  d.netzwerk.forEach((n, i) => {
    if (!n.rein && !n.raus) return;
    // Buchse von vorn; die Pfeile wandern, solange etwas fließt
    const rein = p("M232 66h-30M244 66h52");
    const raus = p("M202 132h30M244 132h52");
    const da = n.rein || n.raus;
    const link = text(99, 200);
    const a = teil(`${t("Netzwerk", "Network")} ${n.name}`, "netzwerk", (x) => Math.max(x.netzwerk[i].empfangen_prozent?.v ?? 0, x.netzwerk[i].senden_prozent?.v ?? 0),
      s("rect", { x: 24, y: 26, width: 150, height: 140, rx: 5 }), p("M44 44H154V112H136V130H120V146H78V130H62V112H44z"),
      p(Array.from({ length: 8 }, (_, k) => `M${61 + k * 11} 44v26`).join("")), s("rect", { x: 34, y: 150, width: 18, height: 9 }), s("rect", { x: 146, y: 150, width: 18, height: 9 }),
      p("M99 16V178M14 96H184", "fein"),
      n.rein && rein, n.rein && p("M188 66l12-5v10z"), n.rein && text(250, 50, "", { "data-w": `netzwerk.${i}.rein` }),
      n.raus && raus, n.raus && p("M308 132l-12-5v10z"), n.raus && text(250, 118, "", { "data-w": `netzwerk.${i}.raus` }),
      link);
    knopf(a, da);
    for (const pfeil of [rein, raus]) pfeil.setAttribute("stroke-dasharray", "12 8");
    let [weg, tempo] = [0, 0];
    neu.push((x) => {
      const m = Math.max(fluss(x.netzwerk[i].rein), fluss(x.netzwerk[i].raus));
      tempo = m ? 6 + 22 * Math.log10(1 + m) : 0;
      link.textContent = x.netzwerk[i].link?.ok ? x.netzwerk[i].link.text : "";
    });
    takt((sek) => {
      weg = (weg + tempo * sek) % 20;
      rein.setAttribute("stroke-dashoffset", weg);
      raus.setAttribute("stroke-dashoffset", -weg);
    });
  });

  const feld = (name, klasse = "") => { const w = h("div", { class: klasse }); schrift.append(h("div", { text: name }), w); return w; };
  const schrift = h("div", { class: "schrift" });
  const benennung = feld(t("Benennung", "Name"), "name");
  benennung.dataset.w = "name";
  const zustand = feld(t("Prüfvermerk", "Status"));
  if (kennt(d, "rechner")) {
    const w = knopf(feld(t("In Betrieb", "Uptime")), kennt(d, "rechner"));
    neu.push((x) => (w.textContent = dauer(seit(x, "rechner"))));
  }
  if (d.laufzeit.ha_start) {
    const w = knopf(feld(t("HA gestartet", "HA started")), d.laufzeit.ha_start);
    neu.push((x) => (w.textContent = datum(x.laufzeit.ha_start, { dateStyle: "medium", timeStyle: "short" })));
  }
  schrift.append(h("div", {}, h("i", { class: "muster" })), h("div", { text: klein(t("Belegt", "Used")) }));
  rahmen.append(schrift);

  return (x) => {
    neu.forEach((f) => f(x));
    zustand.textContent = lage(x, "OK");
    zustand.parentNode.dataset.stufe = x.stufe;
  };
}
