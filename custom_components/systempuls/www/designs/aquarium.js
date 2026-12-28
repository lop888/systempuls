/**
 * Aquarium: jeder Fisch ein Prozessorkern, der Wasserstand ist der verfügbare RAM, Pflanzen wachsen mit
 * dem belegten Platz, Luftblasen sind Netzwerkverkehr. Was sich wie bewegt, steht darunter in Zahlen.
 */
export const stil = `
.aquarium{display:flex;flex-direction:column;background:linear-gradient(#0b1a24,#122833);color:#e6f4f2;
  font:400 16px/1.35 ui-rounded,"SF Pro Rounded","Nunito",var(--ha-font-family-body,Roboto),sans-serif}
.aquarium .becken{position:relative;flex:1;min-height:clamp(330px,52cqw,600px);margin:clamp(10px,1.8cqw,24px) clamp(10px,2.2cqw,30px) 0;
  border:clamp(5px,.7cqw,9px) solid #05090c;border-radius:6px 6px 0 0;background:#1c3a47;overflow:hidden;box-shadow:0 18px 60px #1fa5b433}
.aquarium .becken>svg{position:absolute;inset:0;width:100%;height:100%;display:block}
.aquarium .schrank{margin:0 clamp(4px,1.4cqw,18px);padding:clamp(12px,1.8cqw,22px);border-radius:4px 4px 0 0;
  background:linear-gradient(#263b43,#1a2b32);box-shadow:inset 0 2px 0 #46616a;
  display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,210px),1fr));gap:12px clamp(14px,2cqw,28px)}
.aquarium .schild{display:grid;grid-template-columns:38px 1fr;column-gap:12px;align-content:start;align-items:center}
.aquarium .schild svg{grid-row:1/4;width:38px;height:38px;overflow:visible}
.aquarium .schild b{font-weight:600;font-size:21px;line-height:1.2}
.aquarium .schild span{color:#a9c6c8;font-size:15px}
.aquarium .hinweis{grid-column:1/-1;color:#ffd166}
.aquarium .schild[data-stufe="1"] b{color:#ffd166}.aquarium .schild[data-stufe="2"] b{color:#ff9d8a}
@container (max-width:560px){.aquarium .schrank{grid-template-columns:repeat(2,minmax(0,1fr))}.aquarium .schild{grid-template-columns:30px 1fr;column-gap:9px}
  .aquarium .schild svg{width:30px;height:30px}.aquarium .schild b{font-size:18px}.aquarium .schild span{font-size:14px;overflow-wrap:anywhere}}
`;

// Fische schauen nach rechts und sind etwa 70 breit: [Rumpf, Schwanz, Flossen, Zeichnung], Farben als Klassen
const ARTEN = [
  { // Salmler
    rumpf: "M36 1C28-9 10-12-6-9L-24-3v6L-6 10C10 13 28 10 36 1z", schwanz: "M0 0L-17-12Q-12 0-17 12z", ansatz: -22,
    flossen: ["M2-10L-8-19-10-9z", "M0 10l-9 8-3-9z"], farben: ["#d9e6df", "#e9f2ec88", "#ff5a4e"],
    muster: ["M34-1C20-7 0-7-20-1L-20-3C0-10 20-10 34-1z|#38d6ff", "M6 3C-4 3-14 2-24 1v2l18 7C0 11 4 11 8 10z|#ff4f43"],
  },
  { // Skalar
    rumpf: "M34 0C26-15 10-25-6-20-16-14-22-6-25 0c3 6 9 14 19 20C10 25 26 15 34 0z", schwanz: "M0 0L-15-13Q-11 0-15 13z", ansatz: -23,
    flossen: ["M4-22C-4-34-14-46-27-52c3 13 6 25 9 38z", "M4 22C-4 34-14 46-27 52c3-13 6-25 9-38z"], farben: ["#f3e7b4", "#ead98f", "#e8cf78"],
    muster: ["M12-22q5 22 0 44l-6 1q5-23 0-46z|#3a3a34", "M-8-19q4 19 0 38l-5-3q4-16 0-32z|#3a3a34", "M27-8q3 8 0 16l-3 3q3-11 0-22z|#3a3a34"],
  },
  { // Guppy
    rumpf: "M32 0C26-7 14-9 2-8L-18-3v6L2 8C14 9 26 7 32 0z", schwanz: "M2 0C-8-20-26-26-38-20-32-10-32 10-38 20-26 26-8 20 2 0z", ansatz: -17,
    flossen: ["M6-8C0-18-10-20-18-17-12-14-8-11-6-7z"], farben: ["#bcd7d0", "#ff9e3d", "#ffbe5c"],
    muster: ["M4-7C-4-7-12-5-18-3v6c6 2 14 4 22 4 4-4 4-10 0-14z|#5a7df0"],
  },
  { // Goldfisch
    rumpf: "M36 2C30-13 12-19-4-14-14-10-21-4-24 0c5 7 14 15 30 15C22 15 32 10 36 2z", schwanz: "M2 0C-8-16-20-24-34-21-28-12-24-4-24 0c0 4-2 12-9 23C-20 24-8 15 2 0z", ansatz: -21,
    flossen: ["M12-16C4-28-8-28-16-23-12-18-10-15-8-12z", "M4 14c-5 9-12 11-18 9 3-4 5-8 7-11z"], farben: ["#ff8a2a", "#ffb055", "#ffa040"],
    muster: ["M34 5C24 13 6 15-8 10 6 20 28 16 34 5z|#ffd9a0"],
  },
];

const SYMBOL = {
  fisch: ["M35 20c-5-8-15-11-23-5L4 9q3 11 0 22l8-6c8 6 18 3 23-5z|#ff9a3c", "M28 17.5a1.6 1.6 0 1 0 .1 0z|#12222b"],
  wasser: ["M4 14q5-5 10 0t10 0 10 0v20H4z|#35b8c4", "M4 14q5-5 10 0t10 0 10 0v5q-5 5-10 0t-10 0-10 0z|#a8f0ee"],
  pflanze: ["M17 36C15 24 19 16 16 4c6 8 6 20 5 32z|#62c36b", "M15 36C11 28 11 22 5 14c9 4 13 12 13 22z|#3f9d56", "M22 36c0-10 3-16 10-21-3 8-5 12-6 21z|#8fd97b"],
  rein: ["M12 30a6 6 0 1 0 .1 0zM24 18a5 5 0 1 0 .1 0zM15 9a3.6 3.6 0 1 0 .1 0z|#bdf3ff"],
  raus: ["M26 30a6 6 0 1 0 .1 0zM14 18a5 5 0 1 0 .1 0zM24 9a3.6 3.6 0 1 0 .1 0z|#ffe2a8"],
  thermo: ["M16 6a4 4 0 0 1 8 0v17a8 8 0 1 1-8 0z|#e9f4f4", "M18.5 14h3v13h-3zM20 24.500a5 5 0 1 0 .1 0z|#ff6b57"],
  schnecke: ["M3 33c2-4 6-4 10-4h16c4 0 5-6 5-12l3 1c1 8-1 15-8 15z|#8f7255", "M17 9a10.500 10.500 0 1 0 .1 0z|#a8593c", "M17 14a6 6 0 1 0 .1 0z|#e0a06f", "M17 18a2.500 2.500 0 1 0 .1 0z|#a8593c"],
  wrack: ["M3 22l31 5-5 8H9z|#8a6a4c", "M14 23L18 5l3 1-3 18zM19 9l12 6-14 3z|#b9a489"],
};

export function bauen(el, d, { t, h, s, knopf, zahl, prozent, anteil, mbit, fluss, luecken, stufe, kennt, leitungen, seit, dauer, takt, ruhig, ende }) {
  const teile = (liste) => liste.map((x) => { const [weg, fill] = x.split("|"); return s("path", { d: weg, fill }); });
  const H = 560; // Höhe der Zeichnung; die Breite folgt dem Bildschirm
  const BODEN = 486;
  const RAND = 30;
  const NULL = 330; // Höhe der Marke 0 % verfügbar: auch dann bleibt den Fischen ein Rest Wasser
  const becken = h("div", { class: "becken" });
  const schrank = h("div", { class: "schrank" });
  el.append(becken, schrank);

  const frei = (x) => x.ram.verfuegbar_prozent?.v ?? (anteil(x.ram) == null ? null : 100 - anteil(x.ram));
  const PLATZ = 24; // mehr Fische passen nicht ins Becken
  const lasten = (x) => {
    const einzeln = x.cpu.kerne_einzeln?.map((k) => k.v);
    if (einzeln?.length) return einzeln.slice(0, PLATZ);
    const n = x.cpu.auslastung ? Math.min(PLATZ, x.cpu.kerne?.v || 5) : 0;
    return Array(n).fill(x.cpu.auslastung?.v ?? null);
  };
  const netz = (x, art) => { const l = leitungen(x, art).map((n) => mbit(n[art])).filter((v) => v != null); return l.length ? l.reduce((a, b) => a + b, 0) : null; };

  const laufzeit = kennt(d, "rechner") || kennt(d, "ha");
  let letzte = d;
  let szene = null;
  let zeit = 0;

  const baueSzene = (B) => {
    let z = 41; // feste Folge, damit Steine und Pflanzen beim Neuzeichnen stehen bleiben
    const r = (a = 1, b = 0) => { z = (z * 16807) % 2147483647; return b + ((a - b) * z) / 2147483647; };
    const svg = s("svg", { viewBox: `0 0 ${B} ${H}`, preserveAspectRatio: "none" });
    const verlauf = (id, ...farben) => s("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 }, ...farben.map(([o, c, a = 1]) => s("stop", { offset: o, "stop-color": c, "stop-opacity": a })));
    svg.append(s("defs", {}, verlauf("sp-tief", [0, "#54c5c4"], [0.34, "#1f8f9f"], [1, "#0a3a55"]), verlauf("sp-strahl", [0, "#eafff6", 0.34], [1, "#eafff6", 0]), verlauf("sp-sand", [0, "#e6cf9d"], [1, "#a98853"])));

    // Wasser mit bewegter Oberfläche
    const wasser = s("path", { fill: "url(#sp-tief)" });
    const spiegel = s("path", { fill: "none", stroke: "#dffaf4", "stroke-width": 3, opacity: 0.85 });
    const tiefe = s("g", {});
    const waerme = s("path", { fill: "#ff5a1f", opacity: 0 }); // je wärmer der Prozessor, desto wärmer die Farbe
    svg.append(wasser, waerme, tiefe);

    const strahlen = [0.08, 0.27, 0.46, 0.66, 0.85].map((x, i) => { const p = s("path", { fill: "url(#sp-strahl)" }); p.x = x * B; p.b = 26 + r(34); p.i = i; tiefe.append(p); return p; });
    // Hintergrund: ferne Steine und Bewuchs
    for (let x = -20; x < B; x += r(120, 60)) tiefe.append(s("ellipse", { cx: x, cy: BODEN + 12, rx: r(80, 40), ry: r(74, 26), fill: "#0d4a5d", opacity: 0.75 }));

    const wrack = s("g", { transform: `translate(${B * 0.5} ${BODEN - 22}) rotate(-9)` },
      ...teile(["M-130-6C-92 36 80 42 132-4L118-34 60-20-84-16z|#3b4038", "M-84-16L60-20 58-10-88-5z|#565c4e", "M-24-18L-34-170-26-172-10-19z|#454a40", "M-32-150L48-112-28-92z|#6f7566", "M42-20L38-96 45-96 54-20z|#454a40", "M-92 10a8 8 0 1 0 .1 0zM-52 16a8 8 0 1 0 .1 0zM-10 18a8 8 0 1 0 .1 0zM34 15a8 8 0 1 0 .1 0z|#0b3547"]));
    tiefe.append(wrack);

    // Pflanzen: ein Büschel je Datenträger, Höhe gleich belegter Platz (Beckenrand = 100 %)
    const orte = [0.13, 0.87, 0.7, 0.31, 0.5, 0.95, 0.05, 0.6];
    const farben = [["#2f8f55", "#4fb867", "#86d67a"], ["#8d3b4d", "#c0586a", "#e58b8c"], ["#1f7f6e", "#3aa88f", "#7fd3b4"], ["#6f7a26", "#99a53a", "#c8cf63"]];
    const pflanzen = d.datentraeger.slice(0, orte.length).map((_, i) => {
      const [x, farbe] = [orte[i] * B, farben[i % farben.length]];
      const halme = Array.from({ length: 9 }, (_, k) => { const p = s("path", { fill: farbe[k % 3] }); Object.assign(p, { x: x + (k - 4) * 9 + r(4, -4), lang: k === 4 ? 1 : r(0.93, 0.42), phase: r(6), b: r(7, 4) }); return p; });
      const g = s("g", {}, ...halme);
      tiefe.append(g);
      return { halme, hoehe: null, ziel: 0, i };
    });

    // Boden
    const sand = (y, w) => Array.from({ length: 13 }, (_, i) => `${i ? "L" : "M"}${(i / 12) * B} ${y + Math.sin(i * w) * 7}`).join("") + `V${H}H0z`;
    const vorn = s("g", {});
    vorn.append(s("path", { d: sand(BODEN, 1.3), fill: "url(#sp-sand)" }));
    for (let i = 0; i < B / 13; i++) vorn.append(s("circle", { cx: r(B), cy: r(H - 6, BODEN + 14), r: r(3, 1), fill: ["#8b6d3f", "#f6e6c0", "#6d5a3c"][i % 3], opacity: 0.6 }));
    for (const [x, g] of [[0.2, 1], [0.24, 0.6], [0.79, 0.9], [0.56, 0.5]]) vorn.append(s("path", { transform: `translate(${x * B} ${BODEN + 14}) scale(${g})`, d: "M-34 8C-36-14-16-30 6-26 28-24 38-8 34 8z", fill: "#5d6b6d" }), s("path", { transform: `translate(${x * B} ${BODEN + 14}) scale(${g})`, d: "M-24-8C-16-24 2-26 16-20 2-20-12-14-24-8z", fill: "#8b9a99" }));

    // Schnecke: einmal durchs Becken in 24 Stunden Laufzeit
    const schnecke = s("g", {}, s("g", { transform: "translate(-20 -34)" }, ...teile(SYMBOL.schnecke), s("path", { d: "M35 18l-3-8M37 18l3-8", stroke: "#8f7255", "stroke-width": 1.8, fill: "none" })));
    if (laufzeit) knopf(schnecke, laufzeit), vorn.append(schnecke);

    // Fische
    const schwarm = s("g", {});
    const kerne = lasten(letzte).length;
    const fische = lasten(letzte).map((_, i) => {
      const art = ARTEN[(i + (i >> 2)) % ARTEN.length];
      const [f1, f2, f3] = art.farben;
      const schwanz = s("path", { d: art.schwanz, fill: f2 });
      const korb = s("g", { transform: `translate(${art.ansatz} 0)` }, schwanz);
      const g = s("g", {}, korb, ...art.flossen.map((p) => s("path", { d: p, fill: f3 })), s("path", { d: art.rumpf, fill: f1 }), ...teile(art.muster),
        s("circle", { cx: 24, cy: -2.5, r: 3.6, fill: "#fff" }), s("circle", { cx: 25, cy: -2.5, r: 2.1, fill: "#0a1a20" }));
      knopf(g, d.cpu.kerne_einzeln?.[i] || d.cpu.auslastung);
      schwarm.append(g);
      const gross = r(1.15, 0.85) * (kerne > 12 ? 0.75 : kerne > 6 ? 1 : 1.3) * (B < 700 ? 0.75 : 1);
      return { g, schwanz, x: r(B - 60, 60), hoch: ((i * 0.618 + 0.2) % 1), dreh: i % 2 ? 1 : -1, ziel: i % 2 ? 1 : -1, phase: r(6), schlag: r(6), gross, v: 0, tempo: 0 };
    });

    // Luftblasen: links Empfangen, rechts Senden
    const quelle = (x, farbe) => {
      const stein = s("path", { transform: `translate(${x} ${BODEN + 8})`, d: "M-16 6v-9q16-7 32 0v9z", fill: "#39474b" });
      const g = s("g", {});
      vorn.append(stein);
      const blasen = Array.from({ length: 42 }, () => { const c = s("circle", { fill: farbe, "fill-opacity": 0.28, stroke: farbe, "stroke-width": 1.4 }); g.append(c); return { c, y: BODEN * r(), da: false, gr: r(7, 2), phase: r(6), v: r(105, 62) }; });
      return { g, blasen, x, rate: 0, rest: 0 };
    };
    const blasen = [["rein", 0.4, "#c9f6ff"], ["raus", 0.62, "#ffe7b8"]].filter(([a]) => d.netzwerk.some((n) => n[a])).map(([a, x, f]) => Object.assign(quelle(x * B, f), { art: a }));
    svg.append(schwarm, ...blasen.map((b) => b.g), vorn);

    svg.append(spiegel);

    // Skala am Glas und Thermometer
    const marke = (v) => NULL - ((NULL - RAND) * v) / 100;
    const skala = s("g", { fill: "#eafaf7", "font-size": 15, "text-anchor": "end", opacity: 0.85, "pointer-events": "none" },
      ...[0, 25, 50, 75, 100].flatMap((v) => [s("path", { d: `M${B - 16} ${marke(v)}h16`, stroke: "#eafaf7", "stroke-width": 2 }), s("text", { x: B - 21, y: marke(v) + 5, text: v ? `${v}` : "RAM 0" })]));
    svg.append(skala);
    const fuehler = d.temperatur.find((f) => f.aktuell);
    const saeule = s("rect", { x: 27, width: 6, rx: 3, fill: "#ff5a45" });
    const spanne = s("path", { stroke: "#ffd58a", "stroke-width": 3 });
    const grad = (v) => 262 - 1.7 * Math.min(100, Math.max(0, v));
    if (fuehler) svg.append(knopf(s("g", {}, s("rect", { x: 18, y: 78, width: 24, height: 214, rx: 12, fill: "#f4fbfa", opacity: 0.92 }), s("path", { d: Array.from({ length: 11 }, (_, i) => `M36 ${grad(i * 10)}h${i % 5 ? 3 : 6}`).join(""), stroke: "#456", "stroke-width": 1.2 }), spanne, saeule, s("circle", { cx: 30, cy: 274, r: 8.500, fill: "#ff5a45" })), fuehler.aktuell));

    becken.replaceChildren(svg);
    const an = { stand: null };
    szene = {
      B,
      kerne,
      werte: (x) => {
        const f = frei(x);
        an.ziel = f == null ? marke(100) : marke(f);
        an.stand ??= an.ziel;
        skala.toggleAttribute("hidden", f == null); // volles Becken ohne Messwert soll nicht „100 % frei“ heißen
        const ll = lasten(x);
        fische.forEach((fi, i) => { fi.tempo = ll[i] == null ? null : 12 + ll[i] * 2.1; fi.g.toggleAttribute("hidden", ll[i] == null); });
        pflanzen.forEach((p) => { p.ziel = ((anteil(x.datentraeger[p.i]) ?? 0) / 100) * (BODEN - RAND); p.hoehe ??= p.ziel; });
        for (const b of blasen) { const m = leitungen(x, b.art).reduce((summe, n) => summe + fluss(n[b.art]), 0); b.rate = m > 0.005 ? 0.7 + 1.7 * Math.log10(1 + 10 * m) : 0; b.neu ??= b.blasen.slice(0, Math.round(b.rate * 4.4)).forEach((k) => (k.da = true)) || true; }
        const warm = x.temperatur.find((n) => n.aktuell);
        const v = warm?.aktuell?.v;
        waerme.setAttribute("opacity", v == null ? 0 : Math.min(0.55, Math.max(0, (v - 45) / 75)));
        saeule.setAttribute("y", grad(v ?? 0));
        saeule.setAttribute("height", 276 - grad(v ?? 0));
        if (warm?.max_7_tage?.ok && warm.min_7_tage?.ok) spanne.setAttribute("d", `M23 ${grad(warm.max_7_tage.v)}V${grad(warm.min_7_tage.v)}`);
        wrack.toggleAttribute("hidden", x.laufzeit.unsauber_beendet?.v !== "on");
        const std = (seit(x, "rechner") ?? seit(x, "ha") ?? 0) / 36e5;
        schnecke.setAttribute("transform", `translate(${40 + (B - 90) * ((std % 24) / 24)} ${H - 22})`);
      },
      lauf: (sek) => {
        const sofort = ruhig() ? 1 : Math.min(1, sek * 1.6);
        an.stand += (an.ziel - an.stand) * sofort;
        const oben = (x) => an.stand + Math.sin(x / 74 + zeit * 1.5) * 3 + Math.sin(x / 31 - zeit * 2.1) * 1.4;
        let linie = "";
        for (let x = 0; x <= B + 20; x += 20) linie += `${x ? "L" : "M"}${x} ${oben(x).toFixed(1)}`;
        for (const p of [wasser, waerme]) p.setAttribute("d", `${linie}V${H}H0z`);
        spiegel.setAttribute("d", linie);
        for (const p of strahlen) {
          const w = Math.sin(zeit * 0.23 + p.i * 1.7) * 22;
          p.setAttribute("d", `M${p.x} ${an.stand + 4}h${p.b}L${p.x + p.b * 2.6 + 60 + w} ${BODEN}h${-p.b * 2.4}z`);
        }
        for (const p of pflanzen) {
          p.hoehe += (p.ziel - p.hoehe) * sofort;
          for (const halm of p.halme) {
            const [l, b] = [Math.max(14, p.hoehe * halm.lang), halm.b];
            const w = Math.sin(zeit * 0.9 + halm.phase) * l * 0.07;
            const spitze = BODEN + 6 - l;
            halm.setAttribute("d", `M${halm.x - b} ${BODEN + 8}C${halm.x - b - w} ${BODEN - l * 0.35} ${halm.x - b + w * 1.5} ${BODEN - l * 0.7} ${halm.x + w * 2} ${spitze}C${halm.x + b + w * 1.5} ${BODEN - l * 0.6} ${halm.x + b - w} ${BODEN - l * 0.3} ${halm.x + b} ${BODEN + 8}z`);
          }
        }
        for (const f of fische) {
          if (f.tempo == null) continue;
          f.v += (f.tempo - f.v) * Math.min(1, sek * 1.2 || 1);
          f.dreh += (f.ziel - f.dreh) * Math.min(1, sek * 4);
          f.x += f.ziel * f.v * f.gross * sek * Math.abs(f.dreh);
          f.schlag += sek * (4 + f.v * 0.09);
          const halb = 44 * f.gross;
          if (f.x > B - halb - 14) f.ziel = -1;
          if (f.x < halb + 14) f.ziel = 1;
          const [von, bis] = [an.stand + 40 * f.gross + 8, BODEN - 34 * f.gross - 8];
          const y = von + (bis - von) * f.hoch + Math.sin(zeit * 0.6 + f.phase) * Math.min(12, (bis - von) * 0.08);
          const breit = Math.abs(f.dreh) < 0.12 ? 0.12 * Math.sign(f.dreh || 1) : f.dreh;
          f.g.setAttribute("transform", `translate(${f.x.toFixed(1)} ${y.toFixed(1)}) scale(${(f.gross * breit).toFixed(3)} ${f.gross.toFixed(3)}) rotate(${(Math.sin(zeit * 0.6 + f.phase + 1.4) * 4).toFixed(1)})`);
          f.schwanz.setAttribute("transform", `scale(${(0.8 + 0.2 * Math.sin(f.schlag)).toFixed(3)} 1)`);
        }
        for (const b of blasen) {
          b.rest += b.rate * sek;
          for (const k of b.blasen) {
            if (!k.da && b.rest >= 1) { b.rest -= 1; k.da = true; k.y = BODEN - 4; }
            k.c.toggleAttribute("hidden", !k.da);
            if (!k.da) continue;
            k.y -= k.v * sek;
            const wuchs = 0.65 + 0.35 * (1 - k.y / BODEN);
            if (k.y < an.stand + 5) k.da = false;
            k.c.setAttribute("cx", (b.x + Math.sin(k.y / 26 + k.phase) * (5 + (BODEN - k.y) * 0.05)).toFixed(1));
            k.c.setAttribute("cy", k.y.toFixed(1));
            k.c.setAttribute("r", (k.gr * wuchs).toFixed(1));
          }
          b.rest = Math.min(b.rest, 3);
        }
      },
    };
    szene.werte(letzte);
    szene.lauf(0);
  };

  // Schilder am Unterschrank: was im Becken was bedeutet
  const schilder = [];
  const schild = (symbol, name, w, gross, klein = () => "", wieviel) => {
    const [b, sp] = [h("b"), h("span")];
    const kasten = knopf(h("div", { class: "schild" }, s("svg", { viewBox: "0 0 40 40" }, ...teile(SYMBOL[symbol])), h("span", { text: name }), b, sp), w);
    schrank.append(kasten);
    schilder.push((x) => {
      b.textContent = gross(x) ?? "–";
      sp.textContent = klein(x) || "";
      if (wieviel) kasten.dataset.stufe = wieviel(x);
    });
    return kasten;
  };
  if (d.cpu.auslastung) schild("fisch", `${t("Fische", "Fish")}: ${t("CPU-Last", "CPU load")}`, d.cpu.auslastung.id ? d.cpu.auslastung : d.cpu.kerne_einzeln[0], (x) => x.cpu.auslastung?.text,
    (x) => x.cpu.kerne_einzeln?.length <= PLATZ ? t("ein Fisch je Kern", "one fish per core") : (x.cpu.kerne_einzeln || x.cpu.kerne) ? `${t("Kerne", "Cores")}: ${x.cpu.kerne_einzeln?.length ?? x.cpu.kerne.text}` : "", (x) => stufe("cpu", x.cpu.auslastung?.v));
  if (Object.keys(d.ram).length) schild("wasser", `${t("Wasser", "Water")}: ${t("RAM verfügbar", "RAM available")}`, d.ram.verfuegbar || d.ram.verfuegbar_prozent || d.ram.belegt_prozent || d.ram.belegt, (x) => (x.ram.verfuegbar || x.ram.verfuegbar_prozent)?.text ?? prozent(frei(x), 1),
    (x) => x.ram.verfuegbar && frei(x) != null && (x.ram.gesamt ? t("{0} von {1}", "{0} of {1}", prozent(frei(x)), x.ram.gesamt.text) : prozent(frei(x))), (x) => stufe("ram", anteil(x.ram)));
  d.temperatur.forEach((f, i) => f.aktuell && schild("thermo", `${t("Temperatur", "Temperature")} ${f.name}`, f.aktuell, (x) => x.temperatur[i].aktuell?.text, (x) => { const n = x.temperatur[i]; return n.max_7_tage && n.min_7_tage && t("7 Tage: {0} bis {1}", "7 days: {0} to {1}", n.min_7_tage.zahl, n.max_7_tage.zahl); }, (x) => stufe("temperatur", x.temperatur[i].aktuell?.v)));
  d.datentraeger.forEach((p, i) => schild("pflanze", `${t("Pflanze", "Plant")}: ${p.name}`, p.belegt_prozent || p.belegt || p.frei, (x) => (x.datentraeger[i].belegt_prozent || x.datentraeger[i].belegt)?.text ?? prozent(anteil(x.datentraeger[i]), 1),
    (x) => [t("Belegt", "Used"), x.datentraeger[i].frei && t("{0} frei", "{0} free", x.datentraeger[i].frei.text)].filter(Boolean).join(", "), (x) => stufe("datentraeger", anteil(x.datentraeger[i]))));
  const rate = (v) => (v == null ? null : `${zahl(v, v < 10 ? 2 : 0)} Mbit/s`);
  /** Zusammenzählen lassen sich nur Raten. Gibt es keine, steht der Anschluss mit dem höchsten Anteil da. */
  const quellen = (x, art) => {
    const alle = leitungen(x, art);
    const raten = alle.filter((n) => n[art].einheit !== "%");
    return raten.length ? raten : alle.sort((a, b) => b[art].v - a[art].v).slice(0, 1);
  };
  const strom = (name, art, summe, last) => {
    if (!d.netzwerk.some((n) => n[art])) return;
    const kasten = schild(art, name, quellen(d, art)[0][art], (x) => rate(netz(x, art)) ?? quellen(x, art)[0][art].text, (x) => {
      const l = quellen(x, art);
      return l.length > 1 ? l.map((n) => n.name).join(", ") : l[0][summe] ? `${t("Gesamt", "Total")}: ${l[0][summe].text}` : l[0].name;
    }, (x) => Math.max(...x.netzwerk.map((n) => stufe("netzwerk", n[last]?.v))));
    schilder.push((x) => knopf(kasten, quellen(x, art)[0][art])); // der vollste Anschluss kann wechseln
  };
  strom(`${t("Blasen links", "Bubbles left")}: ${t("Empfangen", "Receiving")}`, "rein", "empfangen_gesamt", "empfangen_prozent");
  strom(`${t("Blasen rechts", "Bubbles right")}: ${t("Senden", "Sending")}`, "raus", "gesendet_gesamt", "senden_prozent");
  if (laufzeit) schild("schnecke", `${t("Schnecke", "Snail")}: ${t("Laufzeit", "Uptime")}`, laufzeit, (x) => dauer(seit(x, "rechner") ?? seit(x, "ha")), () => t("eine Beckenlänge am Tag", "one tank length a day"));
  if (d.laufzeit.unsauber_beendet) schild("wrack", `${t("Schiffswrack", "Shipwreck")}: ${t("Unsauber beendet", "Unclean shutdown")}`, d.laufzeit.unsauber_beendet, (x) => x.laufzeit.unsauber_beendet?.text, () => "", (x) => (x.laufzeit.unsauber_beendet?.v === "on" ? 1 : 0));

  // Zeigt kein Schild, was nicht antwortet, steht es wenigstens darunter
  const hinweis = h("p", { class: "hinweis", role: "status" });
  schrank.append(hinweis);
  schilder.push((x) => (hinweis.hidden = !(hinweis.textContent = luecken(x))));

  const messen = () => {
    const { clientWidth: b, clientHeight: ho } = becken;
    if (!b || !ho) return;
    const B = Math.round((H * b) / ho);
    // Während Home Assistant hochfährt, ist die Zahl der Kerne noch nicht bekannt
    if (!szene || Math.abs(szene.B - B) > 4 || szene.kerne < lasten(letzte).length) baueSzene(B);
  };
  const breite = new ResizeObserver(messen);
  breite.observe(becken);
  ende(() => breite.disconnect());
  takt((sek) => {
    zeit += sek;
    szene?.lauf(sek);
  });

  return (x) => {
    letzte = x;
    messen();
    szene?.werte(x);
    schilder.forEach((f) => f(x));
  };
}
