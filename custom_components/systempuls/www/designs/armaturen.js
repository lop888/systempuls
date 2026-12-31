/** Armaturenbrett: Rundinstrumente in Nussholz. Pfeile am Skalenrand zeigen Max und Min der letzten 7 Tage. */
const BARLOW = "SP Barlow Condensed";

export const schriften = [
  [BARLOW, "barlow-condensed-500.woff2", { weight: "500" }, "ext"],
  [BARLOW, "barlow-condensed-700.woff2", { weight: "700" }, "ext"],
];

export const stil = `
.armaturen{--creme:#f1e6cb;--zeiger:#f0502a;padding:clamp(14px,3cqw,40px);display:grid;align-content:center;color:var(--creme);
  font:500 17px/1.2 "${BARLOW}","Arial Narrow",sans-serif;background-color:#5a3018;background-image:
  linear-gradient(180deg,#0000 0 62%,#1c0a0299),
  repeating-linear-gradient(91.2deg,#2d130766 0 2px,#0000 3px 13px,#7d4a2744 14px 17px,#0000 19px 41px),
  repeating-linear-gradient(88.9deg,#36180a55 0 5px,#0000 9px 67px,#8a553033 70px 76px,#0000 80px 131px),
  linear-gradient(97deg,#6d3c1f,#4b2612 38%,#6a3a1e 71%,#47230f)}
.armaturen .haube{width:100%;max-width:1320px;margin:0 auto;border-radius:clamp(24px,7cqw,90px) clamp(24px,7cqw,90px) 26px 26px;padding:clamp(16px,3cqw,38px);
  background:linear-gradient(#26221f,#14110f 22%,#0e0c0b);box-shadow:0 -3px 0 #51463e,0 22px 34px #0009,inset 0 2px 0 #4a423c}
.armaturen .reihe{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,var(--mitte,.6fr)) minmax(0,1fr);gap:clamp(10px,2.4cqw,32px);align-items:center}
.armaturen .allein{grid-template-columns:minmax(0,1fr);max-width:380px;margin:0 auto}
.armaturen .allein:has(.klein){grid-template-columns:minmax(0,1fr) minmax(0,var(--mitte));max-width:640px}
.armaturen .haube:has(.allein){width:fit-content;min-width:min(100%,560px)}
.armaturen .klein{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:clamp(10px,1.6cqw,20px)}
.armaturen svg{display:block;width:100%;overflow:visible}
.armaturen .instrument{display:grid;justify-items:center;gap:2px}
.armaturen .nadel{transition:transform 1.4s cubic-bezier(.3,1.5,.5,1)}
.armaturen text{fill:var(--creme);font-family:inherit;text-anchor:middle}
.armaturen .leiste{display:flex;flex-wrap:wrap;justify-content:center;gap:14px clamp(16px,3.4cqw,46px);margin-top:clamp(16px,2.6cqw,32px)}
.armaturen .lampe{display:grid;justify-items:center;gap:6px;width:74px;text-align:center;font-size:15px;line-height:1.1;color:#b7a98c}
.armaturen .lampe svg{width:42px;height:42px;padding:9px;border-radius:50%;background:radial-gradient(#201c19,#0a0908);box-shadow:0 0 0 2px #4d453e,inset 0 2px 5px #000;
  fill:none;stroke:#4f463c;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.armaturen .lampe[data-an]{color:var(--creme)}
.armaturen .lampe[data-an] svg{stroke:#fff;background:radial-gradient(var(--licht),color-mix(in srgb,var(--licht) 45%,#000))}
.armaturen .zaehler{display:flex;flex-wrap:wrap;justify-content:center;gap:12px clamp(18px,4cqw,56px);margin-top:clamp(18px,2.6cqw,30px)}
.armaturen .zaehler div{display:flex;align-items:center;gap:12px;font-size:17px}
.armaturen .ziffern{display:inline-flex;padding:3px;border-radius:5px;background:#000;box-shadow:0 0 0 2px #4d453e}
.armaturen .ziffern i{width:.72em;padding:3px 0;font:700 27px/1 "${BARLOW}","Arial Narrow",sans-serif;text-align:center;
  background:linear-gradient(#0c0b0a,#38332f 48%,#0c0b0a);border-right:1px solid #000}
.armaturen .ziffern .zehntel{color:#1a1512;background:linear-gradient(#a89c82,#f6ecd4 48%,#a89c82)}
.armaturen .hinweis{margin-top:clamp(14px,2cqw,24px);text-align:center;font-size:19px;color:#f2a530}
@container (max-width:720px){
  .armaturen{align-content:start}.armaturen .leiste{display:grid;grid-template-columns:repeat(3,74px)}
  .armaturen .reihe:not(.allein){grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
  .armaturen .reihe:not(.allein)>.klein{grid-column:1/-1;order:3;grid-template-columns:repeat(var(--m),minmax(0,1fr))}
}
@container (max-width:430px){.armaturen .reihe:not(.allein){grid-template-columns:minmax(0,1fr)}.armaturen .reihe:not(.allein)>.instrument{padding:0 6cqw}}
`;

const SYMBOL = {
  motor: "M4 9h3l2-3h5v3h3v3h3v6h-3v2H9l-2-3H4zM1 10v7",
  heiss: "M10 4a2 2 0 0 1 4 0v9a4 4 0 1 1-4 0zM12 8v8M18 5h3M18 9h3",
  platte: "M4 5h16v14H4zM8 12a4 4 0 1 0 8 0 4 4 0 1 0-8 0M12 12l5 5",
  ram: "M3 7h18v9H3zM6 16v3M10 16v3M14 16v3M18 16v3M7 10v3M12 10v3M17 10v3",
  links: "M11 5l-8 7 8 7v-4h9V9h-9z",
  rechts: "M13 5l8 7-8 7v-4H4V9h9z",
};

export function bauen(el, d, { t, klein: kleinbuchstabe, h, s, knopf, prozent, anteil, grad, ordner, fluss, gib, luecken, stufe, kennt, leitungen, seit }) {
  const neu = [];
  const bogen = (r, a, b) => {
    const p = (w) => [Math.sin((w * Math.PI) / 180) * r, -Math.cos((w * Math.PI) / 180) * r].map((x) => x.toFixed(2)).join(" ");
    return `M${p(a)}A${r} ${r} 0 ${b - a > 180 ? 1 : 0} 1 ${p(b)}`;
  };

  /** Schriftgröße, bei der auch lange Wörter in die Breite passen. Andere Alphabete laufen breiter. */
  const passend = (text, hoechstens, breite) => {
    const fremd = /[^\0-\u024f]/.test(text);
    const laenge = [...text].reduce((n, z) => n + (fremd ? 1.44 : /[MWmw]/.test(z) ? 1.5 : /[ .,:()filrtjI1-]/.test(z) ? 0.6 : 1), 0);
    return Math.min(hoechstens, breite / laenge / 0.43).toFixed(1);
  };
  /** Rundinstrument von 0 bis 100. hole(d) liefert den Wert, text(d) die Anzeige, zusatz(d) die kleine Zeile, skala(v) die Zahl am Rand. */
  const instrument = (name, { hole, text, zusatz, w, grenze = 101, gross = false, rand, enden, skala = (v) => v }) => {
    const [von, bis] = gross ? [-130, 130] : [-118, 118];
    const winkel = (v) => von + ((bis - von) * Math.min(100, Math.max(0, v))) / 100;
    const svg = s("svg", { viewBox: "-108 -108 216 216" });
    const id = `sp-${Math.random().toString(36).slice(2, 8)}`;
    svg.append(
      s("defs", {},
        s("linearGradient", { id: `${id}c`, x1: 0, y1: 0, x2: 0.6, y2: 1 }, ...[["0", "#f7f4ee"], [".3", "#8d8880"], [".55", "#dedad2"], ["1", "#5d5852"]].map(([o, c]) => s("stop", { offset: o, "stop-color": c }))),
        s("radialGradient", { id: `${id}z` }, s("stop", { offset: 0, "stop-color": "#2b2724" }), s("stop", { offset: 1, "stop-color": "#0b0a09" })),
        s("linearGradient", { id: `${id}g`, x1: 0, y1: 0, x2: 0, y2: 1 }, s("stop", { offset: 0, "stop-color": "#fff", "stop-opacity": 0.2 }), s("stop", { offset: 1, "stop-color": "#fff", "stop-opacity": 0 }))),
      s("circle", { r: 106, fill: `url(#${id}c)` }), s("circle", { r: 98, fill: "#000" }), s("circle", { r: 96, fill: `url(#${id}z)` }));
    if (grenze < 100) svg.append(s("path", { d: bogen(84, winkel(grenze), bis), fill: "none", stroke: "#d8361d", "stroke-width": 7 }));
    for (let v = 0; v <= 100; v += gross ? 2 : 5) {
      const haupt = v % (gross ? 20 : 25) === 0;
      const mitte = v % (gross ? 10 : 25) === 0;
      svg.append(s("line", { y1: -88, y2: haupt ? -72 : mitte ? -77 : -81, stroke: "var(--creme)", "stroke-width": haupt ? 3 : 1.4, transform: `rotate(${winkel(v)})` }));
      if (haupt && (gross || enden || v % 50 === 0)) {
        const [x, y] = [Math.sin((winkel(v) * Math.PI) / 180) * 57, -Math.cos((winkel(v) * Math.PI) / 180) * 57];
        const wort = enden ? { 0: enden[0], 50: "½", 100: enden[1] }[v] : skala(v);
        if (wort != null) svg.append(s("text", { x, y: y + 7, "font-size": gross ? 20 : 21, text: wort }));
      }
    }
    const marken = rand ? [s("path", { d: "M0-88l-6-11h12z", fill: "#ff8a5c" }), s("path", { d: "M0-88l-6-11h12z", fill: "#8fc6e8" })] : [];
    const anzeige = s("text", { y: gross ? 77 : 63, "font-size": gross ? 25 : 27, "font-weight": 700 });
    const klein = zusatz && s("text", { y: gross ? 50 : 81, "font-size": 16, opacity: 0.8 });
    const nadel = s("g", { class: "nadel", style: `transform:rotate(${von}deg)` },
      s("path", { d: "M-3.4 17L-1.2-80h2.4L3.4 17z", fill: "var(--zeiger)" }), s("path", { d: "M0 17V-80h1.2L3.4 17z", fill: "#a92d10" }));
    svg.append(...marken,
      s("text", { y: gross ? 28 : 34, "font-size": passend(name, gross ? 15 : 19, gross ? 62 : enden ? 80 : 72), text: name }),
      ...(klein ? [klein] : []), anzeige, nadel, s("circle", { r: 11, fill: "#1c1917", stroke: "#5b534b", "stroke-width": 2 }),
      s("path", { d: "M-88-26A92 92 0 0 1 88-26Q0-62-88-26z", fill: `url(#${id}g)` }));
    neu.push((x) => {
      const v = hole(x);
      nadel.style.transform = `rotate(${v == null ? von - 6 : winkel(v)}deg)`;
      anzeige.textContent = text(x);
      if (klein) klein.textContent = zusatz(x) ?? "";
      marken.forEach((m, i) => {
        const r = rand(x)[i];
        m.toggleAttribute("hidden", r == null);
        if (r != null) m.setAttribute("transform", `rotate(${winkel(r)})`);
      });
    });
    return knopf(h("div", { class: "instrument" }, svg), w);
  };

  const gross = [];
  const klein = [];
  if (d.cpu.auslastung) gross.push(instrument(t("CPU-Last", "CPU load"), { gross: true, grenze: 80, w: d.cpu.auslastung, hole: (x) => x.cpu.auslastung?.v, text: (x) => x.cpu.auslastung?.text ?? "–" }));
  if (Object.keys(d.ram).length) {
    gross.push(instrument(t("RAM belegt", "RAM used"), {
      gross: true, grenze: 85, w: d.ram.belegt_prozent || d.ram.belegt || d.ram.verfuegbar, hole: (x) => anteil(x.ram),
      text: (x) => x.ram.belegt_prozent?.text ?? prozent(anteil(x.ram), 1),
      zusatz: (x) => x.ram.belegt?.text,
    }));
  }
  d.temperatur.forEach((f, i) => klein.push(instrument(f.name, { grenze: 75, w: f.aktuell || f.max_7_tage, hole: (x) => x.temperatur[i].aktuell?.v, text: (x) => x.temperatur[i].aktuell?.text ?? "–", rand: (x) => [x.temperatur[i].max_7_tage?.v, x.temperatur[i].min_7_tage?.v], skala: (v) => grad(v, f.aktuell || f.max_7_tage) })));
  d.datentraeger.forEach((p, i) => {
    const voll = (x) => anteil(x.datentraeger[i]);
    const frei = (x) => x.datentraeger[i].frei_prozent?.v ?? (voll(x) == null ? null : 100 - voll(x));
    // Ist nur die Menge angehakt, steht sie auch da; der Zeiger geht trotzdem richtig
    const nurMenge = (x) => (x.datentraeger[i].frei_prozent?.v == null ? x.datentraeger[i].frei?.text : null);
    klein.push(instrument(ordner(d, p.name), { zusatz: () => kleinbuchstabe(t("Frei", "Free")), w: p.frei || p.frei_prozent || p.belegt_prozent || p.belegt, enden: [t("L", "E"), t("V", "F")], hole: frei, text: (x) => nurMenge(x) ?? prozent(frei(x)) }));
  });

  // Neben den großen Instrumenten ist Platz für bis zu vier kleine
  const mitte = klein.splice(0, gross.length ? 4 : 0);
  const spalten = mitte.length > 2 ? 2 : 1;
  const haube = h("div", { class: "haube" });
  if (gross.length) haube.append(h("div", { class: `reihe${gross.length === 1 ? " allein" : ""}`, style: `--mitte:${spalten === 2 ? 0.92 : 0.6}fr` }, gross[0],
    mitte.length ? h("div", { class: "klein", style: `--n:${spalten};--m:${mitte.length > 3 ? 2 : mitte.length}` }, ...mitte) : null, gross[1]));
  if (klein.length) haube.append(h("div", { class: "klein", style: `--n:${Math.min(4, klein.length)};margin:${gross.length ? "20px" : 0} auto 0;max-width:${Math.min(4, klein.length) * 230}px` }, ...klein));

  const lampen = h("div", { class: "leiste" });
  const lampe = (symbol, name, licht, an, w) => {
    const l = knopf(h("div", { class: "lampe", style: `--licht:${licht}` }, s("svg", { viewBox: "0 0 24 24" }, s("path", { d: SYMBOL[symbol] })), name), w);
    lampen.append(l);
    neu.push((x) => l.toggleAttribute("data-an", !!an(x)));
    return l;
  };
  /** Pfeil: grün, solange etwas fließt; orange und rot, wenn ein Anschluss fast voll ist. */
  const pfeil = (symbol, name, art, last) => {
    if (!d.netzwerk.some((n) => n[art])) return;
    const l = lampe(symbol, name, "#23b04b", (x) => leitungen(x, art).some((n) => fluss(n[art]) >= 0.1), leitungen(d, art)[0][art]);
    neu.push((x) => l.style.setProperty("--licht", ["#23b04b", "#f29c12", "#e2321c"][Math.max(...x.netzwerk.map((n) => stufe("netzwerk", n[last]?.v)))]));
  };
  pfeil("links", t("Empfangen", "Receiving"), "rein", "empfangen_prozent");
  if (d.laufzeit.unsauber_beendet) lampe("motor", t("Unsauber beendet", "Unclean shutdown"), "#f29c12", (x) => x.laufzeit.unsauber_beendet?.v === "on", d.laufzeit.unsauber_beendet);
  if (Object.keys(d.ram).length) lampe("ram", t("RAM knapp", "RAM low"), "#e2321c", (x) => stufe("ram", anteil(x.ram)), d.ram.belegt_prozent);
  if (d.temperatur.length) lampe("heiss", t("Zu warm", "Too warm"), "#e2321c", (x) => x.temperatur.some((f) => stufe("temperatur", f.aktuell?.v)), d.temperatur[0].aktuell);
  if (d.datentraeger.length) lampe("platte", t("Platte voll", "Disk full"), "#f29c12", (x) => x.datentraeger.some((p) => stufe("datentraeger", anteil(p))), d.datentraeger[0].belegt_prozent);
  pfeil("rechts", t("Senden", "Sending"), "raus", "senden_prozent");
  if (lampen.children.length) haube.append(lampen);
  // Antwortet ein Modul nicht, gibt es dafür keine Lampe. Dann steht es als Text darunter
  const hinweis = h("p", { class: "hinweis", role: "status" });
  haube.append(hinweis);
  neu.push((x) => (hinweis.hidden = !(hinweis.textContent = luecken(x))));

  const zaehler = h("div", { class: "zaehler" });
  const rolle = (name, w, hole) => {
    const ziffern = h("span", { class: "ziffern" });
    zaehler.append(knopf(h("div", {}, h("span", { text: name }), ziffern), w));
    neu.push((x) => {
      const v = hole(x);
      const text = v == null ? "------" : String(Math.floor(v * 10)).padStart(6, "0");
      if (ziffern.dataset.v === text) return;
      ziffern.dataset.v = text;
      ziffern.replaceChildren(...[...text].map((z, i) => h("i", { class: i === text.length - 1 && "zehntel", text: z })));
    });
  };
  const summe = (art) => (x) => { const l = leitungen(x, art).map((n) => gib(n[art])).filter((v) => v != null); return l.length ? l.reduce((a, b) => a + b, 0) : null; };
  if (d.netzwerk.some((n) => n.empfangen_gesamt)) rolle(`${t("Empfangen gesamt", "Total received")} (GiB)`, leitungen(d, "empfangen_gesamt")[0].empfangen_gesamt, summe("empfangen_gesamt"));
  if (d.netzwerk.some((n) => n.gesendet_gesamt)) rolle(`${t("Gesendet gesamt", "Total sent")} (GiB)`, leitungen(d, "gesendet_gesamt")[0].gesendet_gesamt, summe("gesendet_gesamt"));
  if (kennt(d, "rechner")) rolle(`${t("Laufzeit", "Uptime")} (h)`, kennt(d, "rechner"), (x) => { const ms = seit(x, "rechner"); return ms == null ? null : ms / 36e5; });
  if (zaehler.children.length) haube.append(zaehler);
  el.append(haube);

  return (x) => neu.forEach((f) => f(x));
}
