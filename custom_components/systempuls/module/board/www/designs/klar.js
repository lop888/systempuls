/** Klar: ein Blatt, eine Skala. Nimmt Farben und Schrift vom Theme in Home Assistant. */

export const stil = `
.klar{padding:clamp(20px,4cqw,48px);background:var(--ha-card-background,var(--card-background-color,#fff));
  color:var(--primary-text-color,#1b1b1b);font:16px/1.45 var(--ha-font-family-body,Roboto,"Segoe UI",sans-serif);
  --leise:var(--secondary-text-color,#666);--linie:color-mix(in srgb,currentColor 14%,transparent);--farbe:var(--primary-color,#03a9f4)}
.klar h2{font-size:clamp(28px,4.4cqw,46px);font-weight:500;letter-spacing:-.02em;line-height:1.05}
.klar h3{font-size:18px;font-weight:500;margin:clamp(28px,4cqw,44px) 0 6px}
.klar .lage{margin:6px 0 clamp(20px,3cqw,32px);color:var(--leise);font-size:18px}
.klar .lage[data-stufe="1"]{color:var(--warning-color,#b26a00)}
.klar .lage[data-stufe="2"]{color:var(--error-color,#c62828)}
.klar .zeile{display:grid;grid-template-columns:11rem minmax(0,1fr) 7rem 13rem;column-gap:20px;align-items:center;
  padding:14px 0;border-top:1px solid var(--linie)}
.klar .achse{padding:0 0 4px;border:0;color:var(--leise);font-size:13px}
.klar .achse div{grid-column:2;position:relative;height:18px}
.klar .achse span{position:absolute;white-space:nowrap;transform:translateX(-50%)}
.klar .achse span:first-child{transform:none}.klar .achse span:last-child{transform:translateX(-100%)}
.klar .balken{position:relative;height:12px;border-radius:2px;
  background:linear-gradient(90deg,transparent calc(100% - 1px),var(--linie) 0) 0/25% 100%,color-mix(in srgb,currentColor 7%,transparent)}
.klar .balken i{position:absolute;inset:0 auto 0 0;min-width:2px;border-radius:2px;background:var(--farbe);transition:width .8s,left .8s}
.klar .balken .spanne{border-radius:2px;background:color-mix(in srgb,var(--farbe) 32%,transparent)}
.klar .balken .jetzt{width:4px;top:-5px;bottom:-5px;margin-left:-2px;background:var(--farbe)}
.klar [data-stufe="1"]{--farbe:var(--warning-color,#ef8f00)}
.klar [data-stufe="2"]{--farbe:var(--error-color,#c62828)}
.klar .zahl{font-size:26px;letter-spacing:-.01em;text-align:right;white-space:nowrap}
.klar .dazu{color:var(--leise);font-size:15px}
.klar .kerne{grid-column:2;display:flex;gap:3px;height:26px;margin-top:10px}
.klar .kerne i{flex:1;max-width:28px;border-radius:2px 2px 0 0;background:linear-gradient(0deg,var(--farbe) var(--h),color-mix(in srgb,currentColor 7%,transparent) 0)}
.klar .rollen{overflow-x:auto}
.klar table{width:100%;border-collapse:collapse;font-size:16px}
.klar th{font-weight:400;font-size:14px;color:var(--leise);text-align:right;vertical-align:bottom;line-height:1.25;padding:6px 0 6px 20px}
.klar td{border-top:1px solid var(--linie);text-align:right;padding:12px 0 12px 20px;white-space:nowrap}
.klar th:first-child,.klar td:first-child{text-align:left;padding-left:0}
.klar .laufzeit{display:flex;flex-wrap:wrap;gap:6px 40px;border-top:1px solid var(--linie);padding-top:12px}
.klar .laufzeit span{color:var(--leise)}
@container (max-width:700px){
  .klar .zeile{grid-template-columns:minmax(0,1fr) auto;row-gap:8px}
  .klar .balken,.klar .kerne{grid-column:1/-1;order:3}
  .klar .dazu{grid-column:1/-1;order:4}
  .klar .achse{display:none}
  .klar thead{display:none}
  .klar tr{display:grid;grid-template-columns:1fr 1fr;gap:2px 16px;border-top:1px solid var(--linie);padding:12px 0}
  .klar td,.klar td:first-child{border:0;padding:0;text-align:left}
  .klar td:first-child{grid-column:1/-1;font-weight:500;padding-bottom:4px}
  .klar td:empty{display:none}
  .klar td::before{content:attr(data-l);display:block;white-space:normal;color:var(--leise);font-size:14px}
}`;

export function bauen(el, d, { t, satz, klein, prozent, h, knopf, stufe, anteil, lage: satzZurLage, kennt, seit, dauer }) {
  const zeilen = [];
  const zeile = (modul, name, w, dazu, teile, fuellen) => {
    const balken = h("div", { class: "balken" }, ...teile);
    const reihe = h("div", { class: "zeile" },
      h("div", { text: name }), balken, h("div", { class: "zahl", "data-w": w }), h("div", { class: "dazu" }, ...dazu));
    zeilen.push((neu) => (reihe.dataset.stufe = stufe(modul, fuellen(neu, balken, reihe))));
    return reihe;
  };
  const mengen = (pfad, o) =>
    o.belegt && o.gesamt
      ? satz(t("{0} von {1}", "{0} of {1}"), `${pfad}.belegt${o.belegt.einheit === o.gesamt.einheit ? ":zahl" : ""}`, `${pfad}.gesamt`)
      : o.frei ? satz(t("{0} frei", "{0} free"), `${pfad}.frei`) : [];
  const belegt = (finde) => (neu, balken) => {
    const p = anteil(finde(neu));
    balken.firstChild.hidden = p == null; // kein Messwert, kein Balken
    balken.firstChild.style.width = `${p ?? 0}%`;
    return p;
  };

  const lage = h("p", { class: "lage" });
  el.append(h("h2", { "data-w": "name" }), lage);
  const skala = h("div", { class: "zeile achse" }, h("div", {}, ...[0, 25, 50, 75, 100].map((x) =>
    h("span", { style: `left:${x}%`, text: x === 100 ? `${prozent(x)} / °C` : x }))));
  const teil = [];

  if (d.cpu.auslastung) {
    const c = d.cpu;
    const reihe = zeile("cpu", "CPU", "cpu.auslastung",
      satz([c.load_1 && "Load {0}", c.kerne && `${t("Kerne", "Cores")}: {1}`].filter(Boolean).join(", "), "cpu.load_1", "cpu.kerne"),
      [h("i")],
      (neu, balken, feld) => {
        const v = neu.cpu.auslastung?.v;
        balken.firstChild.hidden = v == null;
        balken.firstChild.style.width = `${v ?? 0}%`;
        feld.querySelectorAll(".kerne i").forEach((k, i) => k.style.setProperty("--h", `${neu.cpu.kerne_einzeln?.[i]?.v ?? 0}%`));
        return v;
      });
    if (c.kerne_einzeln) reihe.append(h("div", { class: "kerne" }, ...c.kerne_einzeln.map((k) => knopf(h("i", { title: k.name }), k))));
    teil.push(reihe);
  }
  if (Object.keys(d.ram).length) {
    const art = ["belegt_prozent", "belegt", "verfuegbar"].find((a) => d.ram[a]);
    // Der Balken zeigt das Belegte. Steht daneben das Verfügbare, muss das dabeistehen
    const dazu = art === "verfuegbar" ? [klein(t("Verfügbar", "Available"))] : mengen("ram", d.ram);
    teil.push(zeile("ram", "RAM", `ram.${art}`, dazu, [h("i")], belegt((x) => x.ram)));
  }
  d.datentraeger.forEach((p, i) => {
    const pfad = `datentraeger.${i}`;
    teil.push(zeile("datentraeger", p.name, `${pfad}.${["belegt_prozent", "belegt", "frei"].find((a) => p[a])}`,
      p.frei ? satz(t("{0} frei", "{0} free"), `${pfad}.frei`) : mengen(pfad, p), [h("i")], belegt((x) => x.datentraeger[i])));
  });
  d.temperatur.forEach((f, i) => {
    const pfad = `temperatur.${i}`;
    const eines = [["max_7_tage", t("Max 7 Tage", "Max 7 days")], ["min_7_tage", t("Min 7 Tage", "Min 7 days")]].find(([art]) => f[art]);
    teil.push(zeile("temperatur", `${t("Temperatur", "Temperature")} ${f.name}`, `${pfad}.aktuell`,
      f.min_7_tage && f.max_7_tage ? satz(t("7 Tage: {0} bis {1}", "7 days: {0} to {1}"), `${pfad}.min_7_tage:zahl`, `${pfad}.max_7_tage`)
        : eines ? satz(`${eines[1]}: {0}`, `${pfad}.${eines[0]}`) : [],
      [h("i", { class: "spanne" }), h("i", { class: "jetzt" })],
      (neu, balken) => {
        const x = neu.temperatur[i];
        const [tief, hoch] = [x.min_7_tage?.v, x.max_7_tage?.v];
        const [spanne, jetzt] = balken.children;
        spanne.hidden = tief == null || hoch == null;
        const [von, bis] = [tief, hoch].map((v) => Math.min(100, Math.max(0, v)));
        spanne.style.left = `${von}%`;
        spanne.style.width = `${bis - von}%`;
        jetzt.hidden = x.aktuell?.v == null;
        jetzt.style.left = `${Math.min(100, Math.max(0, x.aktuell?.v))}%`;
        return x.aktuell?.v;
      }));
  });
  if (teil.length) el.append(skala, ...teil);

  if (d.netzwerk.length) {
    const spalten = [
      ["rein", t("Empfangen", "Receiving")], ["raus", t("Senden", "Sending")],
      ["empfangen_gesamt", t("Empfangen gesamt", "Total received")], ["gesendet_gesamt", t("Gesendet gesamt", "Total sent")],
      ["link", "Link"],
    ].filter(([art]) => d.netzwerk.some((n) => n[art]));
    el.append(h("h3", { text: t("Netzwerk", "Network") }), h("div", { class: "rollen" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", { text: t("Anschluss", "Interface") }), ...spalten.map(([, name]) => h("th", { text: name })))),
      h("tbody", {}, ...d.netzwerk.map((n, i) => h("tr", {}, h("td", { text: n.name }),
        ...spalten.map(([art, name]) => h("td", { "data-l": name }, n[art] && h("span", { "data-w": `netzwerk.${i}.${art}` })))))))));
  }

  const zeiten = [["rechner", t("Rechner", "Host")], ["ha", "Home Assistant"]]
    .filter(([wer]) => kennt(d, wer))
    .map(([wer, text]) => [wer, h("b", { style: "font-weight:500" }), text]);
  if (zeiten.length) {
    el.append(h("h3", { text: t("Laufzeit", "Uptime") }), h("div", { class: "laufzeit" }, ...zeiten.map(([wer, wo, text]) => {
      knopf(wo, kennt(d, wer));
      return h("p", {}, h("span", { text: `${text}: ` }), wo);
    })));
  }

  return (neu) => {
    zeilen.forEach((z) => z(neu));
    zeiten.forEach(([wer, wo]) => (wo.textContent = dauer(seit(neu, wer))));
    lage.dataset.stufe = neu.stufe;
    lage.textContent = satzZurLage(neu, t("Alles im normalen Bereich.", "Everything is within the normal range."));
  };
}
