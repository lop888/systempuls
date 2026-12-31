/** Terminal: alles ist Text auf einer Bernstein-Röhre. Die Zeilen passen sich der Breite an. */
const VT = "SP VT323";

export const schriften = [[VT, "vt323.woff2", {}, "ext"]];

export const stil = `
.terminal{position:relative;background:radial-gradient(110% 90% at 50% 45%,#2b1a04,#120a01 78%);color:#ffb338;padding:clamp(14px,3.4cqw,44px)}
.terminal::after{content:"";position:absolute;inset:0;pointer-events:none;
  background:repeating-linear-gradient(#0000 0 2px,#00000040 2px 3px),radial-gradient(120% 100% at 50% 50%,#0000 62%,#000a)}
.terminal pre{font:400 clamp(18px,2.05cqw,28px)/1.12 "${VT}","Courier New",monospace;white-space:pre;overflow:hidden;text-shadow:0 0 6px #ff9a1f77}
.terminal .fremd{font:400 clamp(12px,1.36cqw,18px)/1.4 ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace}
.terminal i{font-style:normal;color:#a86a12}.terminal b{font-weight:400;color:#ffe2a6}
.terminal u{text-decoration:none;background:#ffb338;color:#1a0f02;text-shadow:none}
.terminal .messen{position:absolute;top:0;left:0;visibility:hidden}
@media (prefers-reduced-motion:no-preference){.terminal .zeiger{animation:sp-blinken 1.1s steps(1) infinite}}
@keyframes sp-blinken{50%{opacity:0}}
`;

export function bauen(el, d, { t, versal, einheit, prozent, h, knopf, anteil, kuerzen, stufe, seit, dauer, uhrzeit, ende, verlauf }) {
  // VT323 kennt nur lateinische Buchstaben; gemischte Schriften würden die Spalten verschieben
  const fremd = /[^\0-\u024f]/.test(t("Netzwerk", "Network")) && "fremd";
  const schirm = h("pre", { class: fremd });
  const mass = h("pre", { class: `messen ${fremd || ""}`, text: "M".repeat(50) });
  el.append(schirm, mass);
  let [spalten, letzte] = [80, d];
  // Für den Durchschnitt der Kerne (ohne id) hat Home Assistant keinen Verlauf
  const last = d.cpu.auslastung?.id && verlauf(d.cpu.auslastung, d.laufzeit.ha_start, () => zeichne());

  const zeichne = () => {
    const x = letzte;
    const n = spalten;
    const eng = n < 58;
    const zeilen = [];
    // Eine Zeile besteht aus [Text, Auszeichnung, Wert zum Antippen]
    const zeile = (...teile) => zeilen.push(teile.map((teil) => (Array.isArray(teil) ? teil : [teil])));
    const links = (s, b) => String(s).slice(0, b).padEnd(b);
    const rechts = (s, b) => String(s).slice(0, b).padStart(b);
    const balken = (name, v, text, w) => {
      const angabe = ` ${text}`;
      const platz = Math.max(0, n - 9 - angabe.length);
      const voll = Math.round((platz * Math.min(100, Math.max(0, v ?? 0))) / 100);
      zeile(links(name, 7), "[", ["|".repeat(voll), stufe(w.modul, v) ? "u" : "b"], ["·".repeat(platz - voll), "i"], [angabe, "b", w], "]");
    };
    const kopf = `SYSTEMPULS  ${x.name}`;
    const zeit = uhrzeit();
    zeile([links(kopf, n - zeit.length) + zeit, "u"]);
    const oben = [];
    const ms = seit(x, "rechner") ?? seit(x, "ha");
    if (ms != null) oben.push(`${t("Laufzeit", "Uptime")} ${dauer(ms)}`);
    const load = [x.cpu.load_1, x.cpu.load_5, x.cpu.load_15].filter(Boolean).map((w) => w.text);
    if (load.length) oben.push(`Load ${load.join(" ")}`);
    if (x.cpu.takt) oben.push(x.cpu.takt.text);
    for (const o of eng ? oben : [oben.join("   ")]) if (o) zeile(o);
    zeile("");

    // Aus den Kernen errechnet (ohne id) braucht es sie hier nicht, die Kerne stehen selbst da
    if (x.cpu.auslastung?.id) balken("CPU", x.cpu.auslastung.v, x.cpu.auslastung.text, x.cpu.auslastung);
    x.cpu.kerne_einzeln?.forEach((k) => balken(rechts(`CPU${k.nr}`, 7), k.v, k.text, k));
    if (Object.keys(x.ram).length) {
      const w = x.ram.belegt_prozent || x.ram.belegt || x.ram.verfuegbar; // eines davon gibt es immer
      balken("RAM", anteil(x.ram), x.ram.belegt && x.ram.gesamt ? `${x.ram.belegt.einheit === x.ram.gesamt.einheit ? x.ram.belegt.zahl : x.ram.belegt.text}/${x.ram.gesamt.text}` : w.text, w);
    }
    if (x.ram.swap_belegt_prozent) balken("Swap", x.ram.swap_belegt_prozent.v, x.ram.swap_belegt_prozent.text, x.ram.swap_belegt_prozent);
    for (const p of x.datentraeger) {
      const w = p.frei || p.belegt_prozent || p.belegt;
      if (p.name.length > 6) zeile("", [p.name, "b"]);
      balken(p.name.length > 6 ? "" : p.name, anteil(p), p.frei ? t("{0} frei", "{0} free", p.frei.text) : w?.text ?? "", w);
    }

    if (x.temperatur.length) {
      zeile("");
      const b = eng ? 8 : 12;
      const tage = (art) => x.temperatur.some((f) => f[art]);
      const woche = versal(einheit(7, "day", "narrow").replace(/\s/, ""));
      const jetzt = versal(t("Aktuell", "Current"));
      const c = Math.max(b, jetzt.length + 1);
      // Zwei gleiche Platten unterscheiden sich erst am Ende ihres Namens. Ist noch Platz, steht er ganz da
      const namen = x.temperatur.map((f) => f.name);
      const platz = n - c - b * ["min_7_tage", "max_7_tage"].filter(tage).length;
      const a = Math.max(eng ? 12 : 18, Math.min(platz, 1 + Math.max(...namen.map((name) => name.length))));
      zeile([links(versal(t("Temperatur", "Temperature")), a) + rechts(jetzt, c) + (tage("min_7_tage") ? rechts(`MIN ${woche}`, b) : "") + (tage("max_7_tage") ? rechts(`MAX ${woche}`, b) : ""), "i"]);
      for (const f of x.temperatur) {
        zeile(links(kuerzen(f.name, a, namen), a), [rechts(f.aktuell?.text ?? "", c), "b", f.aktuell], ...["min_7_tage", "max_7_tage"].filter(tage).map((art) => [rechts(f[art]?.zahl ?? "", b), "", f[art]]));
      }
    }
    if (x.netzwerk.length) {
      const namen = x.netzwerk.map((p) => p.name);
      zeile("");
      const titel = [t("Empfangen", "Receiving"), t("Senden", "Sending"), t("Empfangen gesamt", "Total received"), t("Gesendet gesamt", "Total sent")].map(versal);
      const laengste = (liste) => Math.max(...liste.map((text) => (text ?? "").length));
      let [a, b] = [18, Math.max(17, laengste(titel) + 1)];
      if (eng) {
        // Auf dem Handy zählt jedes Zeichen: "enp0s20f0u1" und "enp0s20f0u2" sollen unterscheidbar bleiben
        b = Math.max(13, laengste(x.netzwerk.flatMap((p) => [p.rein?.text, p.raus?.text])) + 1);
        a = Math.max(8, Math.min(18, n - 2 * b, laengste(namen) + 1));
      }
      const summen = n >= a + 4 * b;
      zeile([links(versal(t("Netzwerk", "Network")), a) + titel.slice(0, summen ? 4 : 2).map((wort) => rechts(wort, b)).join(""), "i"]);
      for (const p of x.netzwerk) {
        zeile(links(kuerzen(p.name, a, namen), a), [rechts(p.rein?.text ?? "", b), "b", p.rein], [rechts(p.raus?.text ?? "", b), "b", p.raus],
          ...(summen ? [[rechts(p.empfangen_gesamt?.text ?? "", b), "", p.empfangen_gesamt], [rechts(p.gesendet_gesamt?.text ?? "", b), "", p.gesendet_gesamt]] : []));
      }
    }

    if (last) {
      const hoch = 5;
      const fenster = last.lesen(n - 6);
      const spitze = Math.ceil(Math.max(10, ...fenster) / 10) * 10;
      zeile("");
      zeile([versal(`${t("CPU-Last", "CPU load")}, ${einheit(60, "minute", "short")}`), "i"]);
      for (let r = hoch; r > 0; r--) {
        const punkte = fenster.map((v) => (v == null ? " " : v >= ((r - 0.5) / hoch) * spitze ? "#" : r === 1 ? "_" : " ")).join("");
        zeile([rechts(r === hoch ? prozent(spitze) : r === 1 ? prozent(0) : "", 5) + " ", "i"], [punkte, "b"]);
      }
    }
    zeile("");
    for (const m of x.meldungen) zeile([` ! ${m.name} ${m.text} `.trimEnd() + " ", "u"]);
    for (const name of x.stumm) zeile([` ! ${name}: ${t("kein Signal", "no signal")} `, "u"]);
    for (const name of x.offen) zeile(`${name}: – %`);
    if (![...x.meldungen, ...x.stumm, ...x.offen].length) zeile(t("Alles im normalen Bereich.", "Everything is within the normal range."));

    // Was schon dasteht, bekommt nur neuen Text. Sonst ginge mit jedem Messwert die Stelle verloren, an der man mit der
    // Tastatur steht, und ein Klick genau in dem Moment auch
    const knoten = zeilen.flatMap((teile) => [
      ...teile.map(([text, art, w]) => {
        const k = h(art || "span", { text });
        return w?.id ? knopf(k, w) : k;
      }), h("span", { text: "\n" }),
    ]);
    knoten.push(h("span", { text: `${x.name.toLowerCase().replace(/[^a-z0-9-]+/g, "-")}:~$ ` }), h("span", { class: "zeiger", text: "_" }));
    knoten.forEach((k, i) => {
      const da = schirm.children[i];
      if (!da) schirm.append(k);
      else if (da.localName !== k.localName || da.className !== k.className || da.dataset.id !== k.dataset.id) da.replaceWith(k);
      else if (da.textContent !== k.textContent) da.textContent = k.textContent;
    });
    while (schirm.children.length > knoten.length) schirm.lastChild.remove();
  };

  const breite = new ResizeObserver(() => {
    const n = Math.floor((schirm.clientWidth / mass.getBoundingClientRect().width) * 50);
    const neu = Math.max(30, Math.min(140, n || 80));
    if (neu !== spalten) {
      spalten = neu;
      zeichne();
    }
  });
  breite.observe(schirm);
  breite.observe(mass);
  ende(() => breite.disconnect());

  let gemerkt;
  return (x) => {
    letzte = x;
    const w = x.cpu.auslastung;
    if (last && w?.text !== gemerkt) last.neu(w);
    gemerkt = w?.text;
    zeichne();
  };
}
