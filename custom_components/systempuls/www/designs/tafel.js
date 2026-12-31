/** Abfahrtstafel: jeder Wert eine Zeile, jeder Buchstabe eine Klappe. Fehlende Werte fallen aus. */
const BARLOW = "SP Barlow Condensed";

export const schriften = [
  [BARLOW, "barlow-condensed-500.woff2", { weight: "500" }, "ext"],
  [BARLOW, "barlow-condensed-700.woff2", { weight: "700" }, "ext"],
];

export const stil = `
.tafel{--k:clamp(15px,2.15cqw,29px);--h:1.5;--s:1.22;display:flex;flex-direction:column;background:#0e4a56;color:#fff;
  font:500 18px/1.2 "${BARLOW}","Arial Narrow",sans-serif}
.tafel .kopf{display:flex;flex-wrap:wrap;align-items:center;gap:8px 28px;padding:clamp(14px,2cqw,26px) clamp(14px,3cqw,40px)}
.tafel h2{font-size:clamp(34px,5cqw,62px);font-weight:700;line-height:1}
.tafel .ort{font-size:clamp(18px,2.2cqw,28px);opacity:.85}
.tafel .uhr{margin-left:auto;--k:clamp(26px,3.4cqw,44px)}
.tafel .brett{flex:1;padding:clamp(10px,1.8cqw,24px) clamp(10px,3cqw,40px) clamp(16px,2.4cqw,34px);background:linear-gradient(#22262a,#14171a)}
.tafel .zeile{display:grid;grid-template-columns:max-content max-content max-content 1fr;column-gap:clamp(10px,2cqw,30px);
  align-items:center;width:max-content;max-width:100%;margin:0 auto;padding:clamp(3px,.45cqw,6px) 0}
.tafel .titel{color:#9fb4b9;padding-bottom:6px;font-size:clamp(15px,1.5cqw,19px)}
.tafel .titel span{width:calc((var(--k)*.78 + 1px)*var(--n))}.tafel .titel span:first-child{width:calc(var(--k)*2.9)}
.tafel .linie{display:grid;place-items:center;width:calc(var(--k)*2.9);height:calc(var(--k)*var(--h));border-radius:3px;
  background:var(--l);color:#fff;font-weight:700;font-size:calc(var(--k)*.92)}
.tafel .feld{display:flex;gap:1px}
.tafel .feld i{position:relative;display:grid;place-content:center;overflow:hidden;width:calc(var(--k)*.78);height:calc(var(--k)*var(--h));border-radius:2px;
  background:linear-gradient(#31363b 0 47%,#050607 47% 52%,#262a2e 52%);color:#f6f2e4;
  font:500 calc(var(--k)*var(--s))/calc(var(--k)*var(--h)) "${BARLOW}","Arial Narrow",sans-serif}
.tafel .feld b{display:block;font:inherit;transform:scaleX(var(--e,1))}
.tafel .feld i::after{content:"";position:absolute;inset:calc(50% - 1px) 0 auto;height:2px;background:#0b0d0ecc}
.tafel .hinweis i{color:#ffd23c}.tafel [data-stufe="2"] .hinweis i,.tafel .aus .hinweis i{color:#ff8372}
.tafel .aus .wert i{color:#7d8489}
.tafel .laufband{padding:12px clamp(14px,3cqw,40px);background:#ffd23c;color:#12210f;font-size:clamp(18px,1.9cqw,24px)}
@container (max-width:760px){
  .tafel .hinweis,.tafel .titel .h{display:none}
  .tafel{--k:clamp(10px,3.4cqw,26px);--h:1.95;--s:1.34}.tafel .feld i::after{height:1px;background:#0b0d0e99}
  .tafel .zeile{column-gap:2cqw;grid-template-columns:max-content max-content max-content}
}
`;

const REIHE = " ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÜ0123456789,.:%°/-";
const LINIEN = { cpu: ["CPU", "#c4382b"], ram: ["RAM", "#2d6fb7"], temperatur: ["TMP", "#b0610f"], datentraeger: ["HDD", "#6a4fa3"], netzwerk: ["NET", "#23804a"], laufzeit: ["UP", "#5c666b"] };

export function bauen(el, d, { t, versal, einheit, h, knopf, takt, ruhig, stufe, anteil, ordner, kuerzen, lage, kennt, seit, dauer, uhrzeit }) {
  const klappen = new Set(); // Buchstaben, die gerade blättern
  // Breite Zeichen schmaler ziehen, damit sie auf die Klappe passen. Andere Alphabete zeigt eine breitere Systemschrift
  const stift = document.createElement("canvas").getContext("2d");
  const breiten = new Map([["%", 0.76], ["Æ", 0.81], ["Œ", 0.85], ["W", 0.91], ["m", 0.87]]);
  const breite = (zeichen, z) => {
    if (!breiten.has(zeichen)) {
      stift.font = `500 100px ${getComputedStyle(z).fontFamily}`;
      breiten.set(zeichen, zeichen < "\u0250" ? 1 : Math.min(1, 57 / stift.measureText(zeichen).width));
    }
    return breiten.get(zeichen);
  };
  const setze = (feld, text, rechts = false) => {
    const zellen = feld.querySelectorAll("b");
    const n = zellen.length;
    let neu = versal(text);
    neu = neu.length > n ? neu.slice(0, n) : rechts ? neu.padStart(n) : neu.padEnd(n);
    [...neu].forEach((zeichen, i) => {
      const z = zellen[i];
      if ((z.ziel ?? " ") === zeichen) return;
      z.ziel = zeichen;
      z.style.setProperty("--e", breite(zeichen, z));
      if (ruhig()) return void (z.textContent = zeichen);
      // Echte Klappen blättern der Reihe nach, hier höchstens zehn Schritte weit
      const ende = Math.max(0, REIHE.indexOf(zeichen));
      z.rest = 4 + Math.floor(Math.random() * 7);
      z.ort = (ende - z.rest + REIHE.length) % REIHE.length;
      klappen.add(z);
    });
  };
  const feld = (n, klasse = "") => h("div", { class: `feld ${klasse}` }, ...Array.from({ length: n }, () => h("i", {}, h("b"))));

  /** Fünfzehn Klappen: Gekürzt wird der Name. Ohne den Pfeil oder "Max" dahinter wären zwei Zeilen gleich. */
  const passend = (name, alle, ende = "") => kuerzen(versal(name), 15 - versal(ende).length, alle.map(versal)).trimEnd() + ende;

  const ort = h("span", { class: "ort" });
  // "19:58" braucht fünf Klappen, "10:58 PM" acht
  const uhr = feld(Math.max(...Array.from({ length: 24 }, (_, std) => versal(uhrzeit(std * 36e5)).length)), "uhr");
  const brett = h("div", { class: "brett" }, h("div", { class: "zeile titel" },
    ...t("Linie|Nach|Stand|Hinweis", "Line|To|Value|Remark").split("|").map((text, i) => h("span", { class: i === 3 && "h", style: [null, "--n:15", "--n:11;text-align:right", "--n:12"][i], text }))));
  const band = h("div", { class: "laufband", role: "status" });
  el.append(h("div", { class: "kopf" }, h("h2", { text: t("Abfahrt", "Departures") }), ort, uhr), brett, band);

  const zeilen = [];
  const zeile = (modul, name, w, hole, wieviel = () => null, frei = null) => {
    const [kurz, farbe] = LINIEN[modul];
    const [nach, stand, hinweis] = [feld(15), feld(11, "wert"), feld(12, "hinweis")];
    const reihe = knopf(h("div", { class: "zeile", style: `--l:${farbe}` }, h("span", { class: "linie", text: kurz }), nach, stand, hinweis), w);
    brett.append(reihe);
    zeilen.push((x) => {
      const text = hole(x);
      const s = stufe(modul, wieviel(x));
      const aus = text == null || text === "–";
      reihe.classList.toggle("aus", aus);
      reihe.dataset.stufe = s;
      setze(nach, name);
      setze(stand, aus ? "" : text.replace(/\u00a0/g, " "), true);
      setze(hinweis, aus ? t("fällt aus", "cancelled") : [frei?.(x) ?? t("planmäßig", "on time"), t("erhöht", "busy"), t("überfüllt", "crowded")][s]);
    });
  };
  // Elf Klappen für den Wert: wird es zu lang, fallen die Nachkommastellen weg
  const w = (pfad) => (x) => {
    const wert = pfad.split(".").reduce((o, k) => o?.[k], x);
    return wert?.ok && wert.text.length > 11 ? `${Math.round(wert.v)} ${wert.einheit}` : wert?.text;
  };
  const v = (pfad) => (x) => pfad.split(".").reduce((o, k) => o?.[k], x)?.v;
  // Ohne Anteil bleibt der Hinweis leer: "planmäßig" wäre geraten
  const unklar = (o) => (anteil(o) == null ? "" : null);

  if (d.cpu.auslastung) zeile("cpu", t("Auslastung", "Usage"), d.cpu.auslastung, w("cpu.auslastung"), v("cpu.auslastung"));
  if (d.cpu.load_1) zeile("cpu", "Load 1 min", d.cpu.load_1, w("cpu.load_1"));
  if (d.cpu.takt) zeile("cpu", t("Takt", "Clock"), d.cpu.takt, w("cpu.takt"));
  if (d.ram.belegt_prozent || d.ram.belegt) zeile("ram", t("Belegt", "Used"), d.ram.belegt_prozent || d.ram.belegt, w(d.ram.belegt_prozent ? "ram.belegt_prozent" : "ram.belegt"), (x) => anteil(x.ram), (x) => unklar(x.ram));
  if (d.ram.verfuegbar || d.ram.verfuegbar_prozent) zeile("ram", t("Verfügbar", "Available"), d.ram.verfuegbar || d.ram.verfuegbar_prozent, w(d.ram.verfuegbar ? "ram.verfuegbar" : "ram.verfuegbar_prozent"), (x) => anteil(x.ram), (x) => unklar(x.ram));
  const fuehler = d.temperatur.map((f) => f.name);
  d.temperatur.forEach((f, i) => {
    if (f.aktuell) zeile("temperatur", passend(f.name, fuehler), f.aktuell, w(`temperatur.${i}.aktuell`), v(`temperatur.${i}.aktuell`));
    if (f.max_7_tage && i === 0) zeile("temperatur", passend(f.name, [], ` Max ${einheit(7, "day", "narrow")}`), f.max_7_tage, w(`temperatur.${i}.max_7_tage`), v(`temperatur.${i}.max_7_tage`));
  });
  const platten = d.datentraeger.map((p) => (p.name.length > 15 ? ordner(d, p.name) : p.name));
  d.datentraeger.forEach((p, i) => {
    const art = ["belegt_prozent", "frei_prozent", "belegt", "frei"].find((a) => p[a]);
    if (art) zeile("datentraeger", passend(platten[i], platten), p[art], w(`datentraeger.${i}.${art}`), (x) => anteil(x.datentraeger[i]), (x) => unklar(x.datentraeger[i]) ?? (art.startsWith("frei") ? null : x.datentraeger[i].frei && t("Plätze frei", "seats free")));
  });
  const anschluesse = d.netzwerk.map((n) => n.name);
  d.netzwerk.map((n, i) => [n, i]).filter(([n]) => n.rein || n.raus).slice(0, 2).forEach(([n, i]) => {
    if (n.rein) zeile("netzwerk", passend(n.name, anschluesse, " ↓"), n.rein, w(`netzwerk.${i}.rein`), v(`netzwerk.${i}.empfangen_prozent`));
    if (n.raus) zeile("netzwerk", passend(n.name, anschluesse, " ↑"), n.raus, w(`netzwerk.${i}.raus`), v(`netzwerk.${i}.senden_prozent`));
  });
  for (const [wer, name] of [["rechner", t("Rechner", "Host")], ["ha", "Home Assistant"]]) {
    if (!kennt(d, wer)) continue;
    zeile("laufzeit", name, kennt(d, wer), (x) => {
      const ms = seit(x, wer);
      if (ms == null) return null;
      const min = Math.floor(ms / 6e4);
      const [tage, std] = [Math.floor(min / 1440), Math.floor((min % 1440) / 60)];
      return tage ? `${einheit(tage, "day", "narrow")} ${einheit(std, "hour", "narrow")}` : `${std}:${String(min % 60).padStart(2, "0")} h`;
    }, undefined, () => t("unterwegs", "running"));
  }

  let warten = 0;
  takt((sek) => {
    if (!klappen.size || (warten += sek) < 0.045) return;
    warten = 0;
    for (const z of klappen) {
      z.ort = (z.ort + 1) % REIHE.length;
      z.rest -= 1;
      z.textContent = z.rest > 0 ? REIHE[z.ort] : z.ziel;
      if (z.rest <= 0) klappen.delete(z);
    }
  });

  return (x) => {
    ort.textContent = t("Bahnhof {0}", "Station {0}", x.name);
    setze(uhr, uhrzeit(), true);
    zeilen.forEach((f) => f(x));
    const ms = seit(x, "rechner") ?? seit(x, "ha");
    const stoerung = lage(x, "");
    band.textContent = stoerung
      ? t("Bitte beachten Sie: {0}", "Please note: {0}", stoerung)
      : `${t("Alle Linien verkehren planmäßig.", "All lines are running on time.")}${ms == null ? "" : ` ${t("Laufzeit", "Uptime")}: ${dauer(ms)}`}`;
  };
}
