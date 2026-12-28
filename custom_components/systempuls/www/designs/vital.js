/** Vitalmonitor: der Puls des Rechners. Farben je Kanal wie an echten Überwachungsmonitoren. */

export const stil = `
.vital{--gruen:#4fe26c;--blau:#3cc8f0;--gelb:#f3dc45;--rot:#ff8391;--lila:#c9b2ff;--grau:#93a1a6;
  display:flex;flex-direction:column;background:#000;color:#e8eef0;font:500 16px/1.3 "Helvetica Neue",Arial,sans-serif}
.vital .kopf{display:flex;flex-wrap:wrap;align-items:center;gap:4px 20px;padding:10px clamp(14px,2.4cqw,28px);background:#16252c}
.vital .kopf b{font-size:19px;font-weight:600}.vital .kopf time{margin-left:auto;font-size:19px}
.vital .alarm{padding:6px 14px;border-radius:3px;color:var(--grau);background:#0b1519}
.vital .alarm[data-stufe="1"]{background:var(--gelb);color:#151200;font-weight:600}
.vital .alarm[data-stufe="2"]{background:#ff3b4e;color:#fff;font-weight:600}
.vital .kanal{flex:1 1 0;display:grid;grid-template-columns:minmax(0,1fr) clamp(138px,27cqw,330px);min-height:clamp(112px,17cqw,190px);
  border-bottom:1px solid #1d2b31;color:var(--k)}
.vital .kanal>div{position:relative}
.vital canvas{position:absolute;inset:0;width:100%;height:100%}
.vital .titel{position:absolute;left:clamp(14px,2.4cqw,28px);top:10px;font-size:15px}
.vital .wert{display:flex;flex-direction:column;justify-content:center;padding:8px clamp(12px,2cqw,28px);border-left:1px solid #1d2b31}
.vital .wert small{font-size:15px;font-weight:500;color:var(--grau)}
.vital .gross{font-size:clamp(44px,9cqw,104px);line-height:1.16;font-weight:600;letter-spacing:-.03em;white-space:nowrap}
.vital .gross.paar{font-size:clamp(25px,5.2cqw,62px);line-height:1.25}
.vital .herz{display:inline-block;width:.8em;height:.8em;margin-right:.35em;background:currentColor;opacity:.25;
  clip-path:path("M8 14 1.6 7.6A3.9 3.9 0 0 1 7.1 2.1L8 3l.9-.9a3.9 3.9 0 0 1 5.5 5.5z");width:16px;height:16px;vertical-align:-2px}
.vital .unten{display:flex;flex-wrap:wrap;background:#1d2b31;gap:1px}
.vital .feld{flex:1 1 204px;min-width:min-content;display:flex;gap:12px;align-items:center;background:#000;padding:14px clamp(14px,2.4cqw,28px);color:var(--k)}
.vital .feld small{display:block;overflow-wrap:anywhere;color:var(--grau);font-size:15px}
.vital .feld b{display:block;font-size:34px;line-height:1.1;font-weight:600;letter-spacing:-.02em;white-space:nowrap}
.vital .grenzen{margin-left:auto;font-size:15px;line-height:1.35;text-align:right;color:var(--grau)}
.vital .beutel{flex:none;width:38px;height:62px}
@container (max-width:479px){.vital .feld{flex-basis:calc(50% - 1px);gap:9px;padding:12px}.vital .feld b{font-size:29px}}
`;

const glocke = (x, mitte, breite, hoehe) => hoehe * Math.exp(-(((x - mitte) / breite) ** 2));
const herz = (p) =>
  glocke(p, 0.17, 0.028, 0.13) - glocke(p, 0.27, 0.011, 0.14) + glocke(p, 0.3, 0.015, 1) -
  glocke(p, 0.332, 0.013, 0.26) + glocke(p, 0.52, 0.05, 0.27);
const welle = (p) => glocke(p, 0.24, 0.09, 1.08) + glocke(p, 0.5, 0.12, 0.5) - 0.12;
const atem = (p) => 0.5 - 0.5 * Math.cos(2 * Math.PI * (p < 0.4 ? p / 0.8 : 0.5 + (p - 0.4) / 1.2));

export function bauen(el, d, { t, klein, h, s, knopf, zahl, anteil, lage, fluss, takt, seit, dauer, datum, ende }) {
  const kanaele = [];
  const uhr = h("time");
  const alarm = h("span", { class: "alarm" });
  const wach = h("span", { style: "color:var(--grau)" });
  el.append(h("div", { class: "kopf" }, h("b", { "data-w": "name" }), wach, alarm, uhr));

  const kanal = (farbe, titel, inhalt, form, frequenz, hoehe) => {
    const bild = h("canvas");
    const reihe = h("div", { class: "kanal", style: `--k:var(--${farbe})` },
      h("div", {}, bild, h("span", { class: "titel", text: titel })), h("div", { class: "wert" }, ...inhalt));
    el.append(reihe);
    const k = { bild, form, frequenz, hoehe, farbe, x: 0, phase: 0, y: null, hz: 0, amp: 0 };
    kanaele.push(k);
    return k;
  };

  const schlag = h("i", { class: "herz" });
  const puls = h("span");
  if (d.cpu.auslastung) {
    kanal("gruen", t("CPU-Last", "CPU load"), [
      h("div", { class: "gross", "data-w": "cpu.auslastung", "data-f": "zahl" }), h("small", {}, "%, ", schlag, puls),
    ], herz, (x) => (x.cpu.auslastung?.ok ? (46 + x.cpu.auslastung.v * 1.3) / 60 : null), () => 1).herz = true;
  }
  // Ohne Gesamtmenge gibt es kein Prozent, dann eben die Menge
  const art = ["verfuegbar_prozent", "verfuegbar", "belegt"].find((a) => d.ram[a]);
  if (art) {
    const dazu = art === "verfuegbar_prozent" && d.ram.verfuegbar;
    kanal("blau", art === "belegt" ? t("RAM belegt", "RAM used") : t("RAM verfügbar", "RAM available"), [
      h("div", { class: "gross", "data-w": `ram.${art}`, "data-f": "zahl" }),
      h("small", {}, d.ram[art].einheit, dazu && ", ", dazu && h("span", { "data-w": "ram.verfuegbar" }))],
    welle, (x) => (x.ram[art]?.ok ? 0.95 : null), (x) => 0.3 + (x.ram.verfuegbar_prozent?.v ?? 50) / 143);
  }
  const netz = d.netzwerk.findIndex((n) => n.rein || n.raus); // Platz ist nur für einen Anschluss
  const raten = [["rein", " ↓"], ["raus", " ↑"]].filter(([a]) => d.netzwerk[netz]?.[a]);
  const ziffern = raten.map(([a]) => knopf(h("span"), d.netzwerk[netz][a]));
  if (raten.length) {
    const da = (x) => raten.some(([a]) => x.netzwerk[netz][a]?.ok);
    const summe = (x) => raten.reduce((n, [a]) => n + fluss(x.netzwerk[netz][a]), 0);
    const stark = (x) => Math.min(1, Math.log10(1 + summe(x) * 9) / 4); // 0,1 bis 1000 Mbit/s
    // Jeder Wert hat in Home Assistant seine eigene Einheit; gleiche stehen nur einmal da
    const einheiten = raten.map(([a]) => d.netzwerk[netz][a].einheit);
    const gleich = new Set(einheiten).size === 1;
    kanal("gelb", `${t("Netzwerk", "Network")} ${d.netzwerk[netz].name}`, [
      ...raten.map(([, pfeil], i) => h("div", { class: "gross paar" }, ziffern[i], pfeil, !gleich && h("small", { text: ` ${einheiten[i]}` }))),
      gleich && h("small", { text: einheiten[0] })],
    atem, (x) => (da(x) ? 0.18 + stark(x) * 0.6 : null), (x) => 0.2 + stark(x) * 0.8);
  }

  const unten = h("div", { class: "unten" });
  d.temperatur.forEach((f, i) => f.aktuell && unten.append(h("div", { class: "feld", style: "--k:var(--rot)" },
    h("div", {}, h("small", { text: `Temp. ${f.name}` }), h("b", { "data-w": `temperatur.${i}.aktuell` })),
    f.max_7_tage && f.min_7_tage && h("div", { class: "grenzen", title: `${t("Max 7 Tage", "Max 7 days")} / ${t("Min 7 Tage", "Min 7 days")}` },
      h("span", { "data-w": `temperatur.${i}.max_7_tage`, "data-f": "zahl" }), h("br"), h("span", { "data-w": `temperatur.${i}.min_7_tage`, "data-f": "zahl" })))));
  // Laufwerke hängen als Infusionsbeutel: gefüllt ist, was noch frei ist
  const beutel = d.datentraeger.map((p, i) => {
    const da = ["frei_prozent", "frei", "belegt"].find((a) => p[a]);
    const pegel = s("rect", { x: 0, y: 0, width: 38, height: 62, fill: "var(--lila)" });
    const id = `sp-beutel-${i}`;
    unten.append(h("div", { class: "feld", style: "--k:var(--lila)" },
      s("svg", { class: "beutel", viewBox: "0 0 38 62", fill: "none", stroke: "var(--lila)", "stroke-width": 2 },
        s("clipPath", { id }, s("path", { d: "M8 11h22q4 0 4 5v25q0 9-9 9H13q-9 0-9-9V16q0-5 4-5z" })),
        s("g", { "clip-path": `url(#${id})`, stroke: "none", opacity: 0.75 }, pegel),
        s("path", { d: "M8 11h22q4 0 4 5v25q0 9-9 9H13q-9 0-9-9V16q0-5 4-5zM19 11V6m-4 0a4 4 0 0 1 8 0M19 50v12" })),
      h("div", {}, h("small", { text: `${p.name} ${klein(da === "belegt" ? t("Belegt", "Used") : t("Frei", "Free"))}` }),
        h("b", { "data-w": `datentraeger.${i}.${da}` }))));
    return pegel;
  });
  if (d.cpu.load_1) {
    unten.append(h("div", { class: "feld", style: "--k:#e8eef0" }, h("div", {}, h("small", { text: "Load 1 min" }), h("b", { "data-w": "cpu.load_1" }))));
  }
  if (unten.children.length) el.append(unten);

  const groesse = new ResizeObserver(() => {
    const dichte = Math.min(2, devicePixelRatio || 1);
    for (const k of kanaele) {
      const [b, hoch] = [k.bild.clientWidth, k.bild.clientHeight];
      if (!b || (k.b === b && k.hoch === hoch)) continue;
      Object.assign(k, { b, hoch, x: 0, y: null });
      k.bild.width = b * dichte;
      k.bild.height = hoch * dichte;
      k.stift = k.bild.getContext("2d");
      k.stift.scale(dichte, dichte);
      k.stift.strokeStyle = getComputedStyle(k.bild).color;
      k.stift.lineWidth = 2.2;
      k.stift.lineJoin = "round";
      vorzeichnen(k);
    }
  });
  kanaele.forEach((k) => groesse.observe(k.bild));
  ende(() => groesse.disconnect());

  const hoehe = (k) => {
    const [gipfel, grund] = [k.hoch * 0.24 + 12, k.hoch * 0.86];
    const v = k.hz ? k.form(k.phase) * k.amp : 0;
    return grund - (grund - gipfel) * (0.16 + v * 0.84);
  };
  /** dx Punkte weiterzeichnen; vor dem Strahl bleibt wie am echten Gerät eine Lücke. */
  const zeichnen = (k, dx, sek) => {
    const schritte = Math.max(1, Math.ceil(dx / 0.6));
    for (let i = 0; i < schritte; i++) {
      const alt = k.phase;
      k.phase = (k.phase + ((k.hz || 0) * sek) / schritte) % 1;
      if (k.herz && alt < 0.3 && k.phase >= 0.3) k.schlag = 1;
      const x = k.x + dx / schritte;
      const y = hoehe(k);
      k.stift.clearRect(x - 0.5, 0, 14, k.hoch);
      if (k.y !== null) {
        k.stift.beginPath();
        k.stift.moveTo(k.x, k.y);
        k.stift.lineTo(x, y);
        k.stift.stroke();
      }
      k.x = x;
      k.y = y;
      if (k.x > k.b) Object.assign(k, { x: 0, y: null });
    }
  };
  const TEMPO = 90; // Punkte je Sekunde
  function vorzeichnen(k) {
    if (k.hz === 0 && k.bereit === undefined) return;
    zeichnen(k, k.b * 0.985, (k.b * 0.985) / TEMPO);
  }
  takt((sek) => {
    for (const k of kanaele) {
      if (!k.stift || !sek) continue;
      zeichnen(k, TEMPO * sek, sek);
      if (k.herz) {
        k.schlag = Math.max(0, (k.schlag || 0) - sek * 3.5);
        schlag.style.opacity = 0.25 + 0.75 * k.schlag;
      }
    }
  });

  return (neu) => {
    for (const k of kanaele) {
      const erst = k.bereit === undefined;
      k.bereit = true;
      k.hz = k.frequenz(neu) ?? 0;
      k.amp = k.hoehe(neu);
      if (erst && k.stift) vorzeichnen(k);
    }
    raten.forEach(([a], i) => {
      const w = neu.netzwerk[netz][a];
      ziffern[i].textContent = w?.v >= 100 ? zahl(w.v) : w?.zahl ?? "–"; // große Zahlen ohne Nachkommastellen
    });
    const hz = kanaele.find((k) => k.herz)?.hz;
    puls.textContent = hz ? Math.round(hz * 60) : t("kein Signal", "no signal");
    neu.datentraeger.forEach((p, i) => beutel[i]?.setAttribute("y", 11 + (39 * (anteil(p) ?? 100)) / 100));
    uhr.textContent = datum(Date.now(), { hour: "2-digit", minute: "2-digit" });
    const ms = seit(neu, "rechner") ?? seit(neu, "ha");
    wach.textContent = ms == null ? "" : `${t("Laufzeit", "Uptime")}: ${dauer(ms)}`;
    alarm.dataset.stufe = neu.stufe;
    alarm.textContent = lage(neu, t("Keine Alarme", "No alarms"));
  };
}
