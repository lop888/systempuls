/**
 * Verwaltungsseite von Systempuls: Module andocken, einrichten, schalten und prüfen.
 *
 * Sie zeigt nur, was main/fenster.py schickt, und kennt kein Modul beim Namen. Auch alle
 * Texte kommen von dort. Nichts davon wird als HTML eingesetzt, immer nur als Text.
 */

const STIL = `
  :host { display: block; color: var(--primary-text-color); }
  * { box-sizing: border-box; }
  header {
    display: flex; align-items: center; gap: 8px; height: var(--header-height, 56px);
    padding: 0 12px; background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, var(--text-primary-color, #fff));
    position: sticky; top: 0; z-index: 2;
  }
  header h1 { font-size: 20px; font-weight: 400; margin: 0; }
  header button { color: inherit; }
  button.zurueck { font-size: 22px; line-height: 1; }
  main { max-width: 1100px; margin: 0 auto; padding: 16px; }
  h2 { font-size: 18px; font-weight: 500; margin: 28px 0 10px; }
  h3 { font-size: 14px; font-weight: 500; margin: 16px 0 6px; }
  p { margin: 6px 0; line-height: 1.45; }
  .leise { color: var(--secondary-text-color); font-size: 13px; }
  .karte {
    background: var(--ha-card-background, var(--card-background-color));
    border: 1px solid var(--divider-color); border-radius: var(--ha-card-border-radius, 12px);
    overflow: hidden;
  }
  .kopf { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; padding: 12px 16px; }
  .kopf .weit { flex: 1 1 260px; }
  .kopf label { display: inline-flex; align-items: center; gap: 8px; }
  table { width: 100%; border-collapse: collapse; }
  .karte > table { table-layout: fixed; }
  .karte > table > thead th:nth-child(1) { width: 26%; }
  .karte > table > thead th:nth-child(2), .karte > table > thead th:nth-child(3) { width: 13%; }
  .schmal .karte > table > thead th:nth-child(1) { width: 50%; }
  td > button { margin: -8px 0 -8px -10px; }
  th, td { text-align: left; padding: 10px 16px; vertical-align: top; }
  th { font-size: 12px; font-weight: 500; color: var(--secondary-text-color); }
  tbody tr:not(.mehr) > * { border-top: 1px solid var(--divider-color); }
  tbody th { font-size: 14px; color: inherit; font-weight: 500; }
  td.zahl, .zahl { font-variant-numeric: tabular-nums; white-space: nowrap; }
  tr.mehr > td { padding: 0 16px 16px; }
  button {
    font: inherit; font-size: 14px; background: none; border: 0; padding: 6px 10px; min-height: 36px;
    border-radius: 8px; color: var(--primary-color); cursor: pointer;
  }
  button:hover { background: rgba(127, 127, 127, .14); }
  button:disabled { opacity: .5; cursor: default; }
  button.voll { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  button.gefahr { color: var(--error-color); }
  button.titel { color: inherit; text-align: left; padding: 0; min-height: 0; font-weight: 500; }
  button.titel:hover { background: none; text-decoration: underline; }
  :focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .knoepfe { display: flex; flex-wrap: wrap; gap: 4px; margin: 4px 0 8px -10px; }
  .zustand { display: inline-flex; align-items: baseline; gap: 8px; }
  .zustand::before {
    content: ""; width: 9px; height: 9px; border-radius: 50%; flex: none;
    background: var(--farbe, var(--disabled-text-color, #999));
  }
  .bereit { --farbe: var(--success-color, #43a047); }
  .eingeschraenkt, .startet, .endet, .wartet { --farbe: var(--warning-color, #ffa600); }
  .gestoert, .inkompatibel { --farbe: var(--error-color, #db4437); }
  .hinweis { border-left: 3px solid var(--farbe); padding: 6px 12px; margin: 8px 0; }
  .hinweis.gut { --farbe: var(--success-color, #43a047); }
  .hinweis.warnung { --farbe: var(--warning-color, #ffa600); }
  .hinweis.fehler { --farbe: var(--error-color, #db4437); }
  .spalten { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 0 32px; }
  dl { display: grid; grid-template-columns: auto auto; justify-content: space-between; gap: 4px 16px; margin: 0; }
  dt { color: var(--secondary-text-color); }
  dd { margin: 0; text-align: right; overflow-wrap: anywhere; }
  .tabelle { overflow-x: auto; }
  .tabelle th, .tabelle td { padding: 4px 12px 4px 0; }
  ul { list-style: none; margin: 0; padding: 0; }
  li { padding: 2px 0; }
  pre { margin: 0; overflow: auto; max-height: 320px; font-size: 12px; }
  details summary { cursor: pointer; padding: 6px 0; font-size: 14px; font-weight: 500; }
  svg { display: block; width: 100%; height: auto; }
  svg path { fill: none; stroke: var(--primary-color); stroke-width: 2; vector-effect: non-scaling-stroke; }
  svg line { stroke: var(--divider-color); vector-effect: non-scaling-stroke; }
  .achse { display: flex; justify-content: space-between; font-size: 12px; color: var(--secondary-text-color); }
  input, select {
    font: inherit; color: inherit; background: var(--card-background-color); min-height: 36px;
    border: 1px solid var(--divider-color); border-radius: 8px; padding: 6px 10px; max-width: 100%;
  }
  input[type="number"] { width: 100px; }
  input[type="checkbox"] { width: 20px; height: 20px; min-height: 0; margin: 0; accent-color: var(--primary-color); flex: none; }
  dialog {
    border: 0; border-radius: 16px; padding: 0; width: min(520px, calc(100vw - 32px));
    background: var(--card-background-color); color: var(--primary-text-color);
    box-shadow: 0 8px 32px rgba(0, 0, 0, .4);
  }
  dialog::backdrop { background: rgba(0, 0, 0, .5); }
  dialog form { display: flex; flex-direction: column; max-height: 85vh; }
  dialog h2 { margin: 0; padding: 20px 24px 8px; }
  dialog .inhalt { overflow-y: auto; padding: 8px 24px; }
  dialog .fuss { display: flex; justify-content: flex-end; gap: 8px; padding: 12px 24px 20px; }
  dialog .feld { display: block; margin: 12px 0; }
  dialog .feld > span { display: block; margin-bottom: 4px; }
  dialog .feld select, dialog .feld input[type="text"] { width: 100%; }
  dialog .haken { display: flex; align-items: center; gap: 12px; padding: 6px 0; }
  fieldset { border: 0; margin: 12px 0; padding: 0; }
  legend { padding: 0; margin-bottom: 4px; }
  .schmal .neben { display: none; }
  .nur-schmal { display: none; }
  .schmal .nur-schmal { display: block; }
  .schmal main { padding: 8px; }
  .schmal th, .schmal td { padding: 10px 12px; }
`;

/** Ein Element bauen. Eigenschaften mit „on“ vorn sind Ereignisse, der Rest Attribute. */
function el(name, angaben = {}, ...kinder) {
  const e = document.createElement(name);
  for (const [k, wert] of Object.entries(angaben)) {
    if (wert === undefined || wert === null || wert === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), wert);
    else if (k === "value" || k === "checked") e[k] = wert;
    else e.setAttribute(k, wert === true ? "" : wert);
  }
  e.append(...kinder.flat().filter((x) => x !== undefined && x !== null && x !== false));
  return e;
}

/** „Version {0} vom {1}“ mit Werten füllen. */
const fuelle = (text, ...werte) => text.replace(/\{(\d)\}/g, (_, nr) => werte[nr] ?? "");

class SystempulsVerwaltung extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._stand = undefined; // undefined: noch nichts da, null: Systempuls nicht geladen
    this._texte = {};
    this._offen = null; // Platz, dessen Einzelheiten offen sind
    this._einzel = null;
    this._ergebnisse = {}; // Platz -> Antwort auf Prüfen, Aktion oder Diagnose
    this._zellen = []; // [Entität, Element], damit Messwerte ohne Neuaufbau weiterlaufen
    this._kopf = el("header");
    this._inhalt = el("main");
    this._meldung = el("div", { role: "status", class: "leise" });
    this._rahmen = el("div", {}, this._kopf, this._inhalt);
    this.shadowRoot.append(el("style", {}, STIL), this._rahmen);
  }

  set hass(hass) {
    const vorher = this._hass;
    this._hass = hass;
    if (!vorher || vorher.connection !== hass.connection || vorher.language !== hass.language) {
      this._verbinden();
    } else if (vorher.states !== hass.states) {
      this._werteZeigen();
    }
  }

  set narrow(schmal) {
    this._rahmen.classList.toggle("schmal", Boolean(schmal));
  }

  connectedCallback() {
    if (this._hass && !this._abo) this._verbinden();
  }

  disconnectedCallback() {
    this._trennen("_abo");
    this._trennen("_einzelabo");
  }

  // --- Verbindung zum Main

  _trennen(name) {
    const abo = this[name];
    this[name] = null;
    if (abo) abo.then((ende) => ende()).catch(() => {});
  }

  _abonnieren(name, angaben, empfangen) {
    this._trennen(name);
    const abo = this._hass.connection.subscribeMessage(
      (stand) => {
        if (this[name] === abo) empfangen(stand);
      },
      { sprache: this._hass.language, ...angaben },
    );
    this[name] = abo;
    abo.catch((fehler) => {
      this._sagen(fehler.message);
      if (!this._stand) this._zeichnen();
    });
  }

  _verbinden() {
    this._abonnieren("_abo", { type: "systempuls/uebersicht" }, (stand) => {
      if (stand) this._texte = stand.texte;
      this._stand = stand;
      this._zeichnen();
    });
    if (this._offen) this._einzelnOeffnen(this._offen);
  }

  _fragen(type, angaben = {}) {
    return this._hass.callWS({ type, sprache: this._hass.language, ...angaben });
  }

  async _tun(was, angaben = {}, danach = this._texte.erledigt) {
    this._sagen("");
    this._beschaeftigt = true;
    this._sperren();
    try {
      const antwort = await this._fragen("systempuls/tun", { was, ...angaben });
      this._sagen(danach);
      return antwort;
    } catch (fehler) {
      this._sagen(fehler.message);
      return undefined;
    } finally {
      this._beschaeftigt = false;
      this._sperren();
    }
  }

  _sperren() {
    for (const knopf of this._inhalt.querySelectorAll("button[data-tut]")) {
      knopf.disabled = this._beschaeftigt;
    }
  }

  _sagen(text) {
    this._meldung.textContent = text || "";
  }

  // --- Seite

  _zeichnen() {
    const t = this._texte;
    const fokus = this.shadowRoot.activeElement?.dataset?.id;
    this._kopf.replaceChildren(
      el("button", { "aria-label": t.zurueck || "", class: "zurueck", onclick: () => this._zurueck() }, "←"),
      el("h1", {}, t.titel || "Systempuls"),
    );
    if (!this._stand) {
      this._inhalt.replaceChildren(el("p", {}, this._stand === null ? t.nicht_geladen || "" : ""), this._meldung);
      return;
    }
    const { main, angedockt, verfuegbar } = this._stand;
    this._inhalt.replaceChildren(
      this._hauptteil(main),
      el("h2", {}, t.angedockt),
      angedockt.length
        ? this._tabelle(angedockt.flatMap((m) => this._zeileAngedockt(m)))
        : el("p", {}, t.nichts_angedockt),
      el("h2", {}, t.verfuegbar),
      verfuegbar.length
        ? this._tabelle(verfuegbar.map((m) => this._zeileVerfuegbar(m)))
        : el("p", {}, t.nichts_verfuegbar),
      el("p", { class: "leise" }, t.erweiterungen_hilfe),
    );
    this._einzelnZeichnen();
    this._sperren();
    if (fokus) this.shadowRoot.querySelector(`[data-id="${CSS.escape(fokus)}"]`)?.focus();
  }

  _zurueck() {
    if (history.length > 1) history.back();
    else location.assign("/config/integrations/integration/systempuls");
  }

  _hauptteil(main) {
    const t = this._texte;
    // Bleibt dasselbe Element, sonst wäre beim nächsten Stand weg, was gerade getippt wird
    const feld = this._intervall ??= el("input", {
      type: "number", min: main.min, max: main.max, "data-id": "intervall",
      onchange: () => {
        const sekunden = Math.round(Number(feld.value));
        if (feld.checkValidity() && sekunden !== this._stand.main.intervall) {
          this._tun("intervall", { sekunden }, this._texte.gespeichert);
        }
      },
    });
    if (feld.value === "" || Number(feld.value) === this._intervallVorher) feld.value = main.intervall;
    this._intervallVorher = main.intervall;
    return el("section", { class: "karte kopf" },
      el("div", { class: "weit" },
        el("div", {}, fuelle(t.kopf, main.version, this._datum(main.datum), main.schnittstelle)),
        this._meldung),
      el("label", {}, t.abfrage, feld, t.sekunden),
      this._knopf(t.nachsehen, "nachsehen", () => this._tun("nachsehen")));
  }

  _knopf(text, id, onclick, klasse = "") {
    return el("button", { type: "button", class: klasse, "data-id": id, "data-tut": true, onclick }, text);
  }

  _tabelle(zeilen) {
    const t = this._texte;
    return el("div", { class: "karte" }, el("table", {},
      el("thead", {}, el("tr", {},
        el("th", { scope: "col" }, t.modul),
        el("th", { scope: "col", class: "neben" }, t.version),
        el("th", { scope: "col", class: "neben" }, t.datum),
        el("th", { scope: "col" }, t.zustand),
        el("th", { scope: "col", class: "neben" }, t.kompatibilitaet))),
      el("tbody", {}, zeilen)));
  }

  /** Was in jeder Zeile gleich ist: Name mit Herkunft, Version, Datum, Kompatibilität. */
  _zellen_(m, name, zustand) {
    const t = this._texte;
    const herkunft = m.herkunft ? fuelle(t.erweiterung, m.herkunft) : t.mitgeliefert;
    const passt = m.version ? (m.passt ? t.passt : t.passt_nicht) : "–";
    const fassung = m.version ? `${m.version} · ${this._datum(m.datum)} · ${passt}` : "";
    return [
      el("th", { scope: "row" }, name,
        el("div", { class: "leise" }, herkunft),
        el("div", { class: "leise nur-schmal" }, fassung)),
      el("td", { class: "zahl neben" }, m.version || "–"),
      el("td", { class: "zahl neben" }, m.datum ? this._datum(m.datum) : "–"),
      zustand,
      el("td", { class: "neben" }, passt),
    ];
  }

  _zeileAngedockt(m) {
    const t = this._texte;
    const offen = this._offen === m.platz;
    const name = el("button", {
      type: "button", class: "titel", "aria-expanded": String(offen), "data-id": `offen:${m.platz}`,
      onclick: () => this._umklappen(m.platz),
    }, m.titel);
    const zustand = el("td", {},
      el("span", { class: `zustand ${m.zustand}` }, m.zustand_text),
      m.grund && el("div", { class: "leise" }, m.grund),
      m.neu && el("div", { class: "leise" }, fuelle(t.neue_fassung, m.neu.version, this._datum(m.neu.datum))),
      (m.wartet || m.neu) && this._knopf(
        m.neu ? t.aktualisieren : t.freigeben, `freigeben:${m.platz}`,
        () => this._freigeben(m.neu || m, m.titel)));
    const zeile = el("tr", {}, this._zellen_(m, name, zustand));
    if (!offen) return [zeile];
    this._mehr = el("td", { colspan: 5 });
    return [zeile, el("tr", { class: "mehr" }, this._mehr)];
  }

  _zeileVerfuegbar(m) {
    const t = this._texte;
    const zustand = el("td", {},
      m.grund
        ? el("span", { class: "zustand inkompatibel" }, m.grund)
        : this._knopf(m.freigegeben ? t.hinzufuegen : `${t.freigeben} …`, `neu:${m.modul}`, async () => {
          if (m.freigegeben || (await this._freigeben(m, m.titel))) this._einrichten(m.modul);
        }));
    return el("tr", {}, this._zellen_(m, m.titel, zustand));
  }

  // --- Einzelheiten eines Moduls

  _umklappen(platz) {
    this._offen = this._offen === platz ? null : platz;
    this._einzel = null;
    this._ergebnisse = {};
    this._diagnoseteil = null;
    this._trennen("_einzelabo");
    if (this._offen) this._einzelnOeffnen(platz);
    this._zeichnen();
  }

  _einzelnOeffnen(platz) {
    this._abonnieren("_einzelabo", { type: "systempuls/modul", platz }, (stand) => {
      this._einzel = stand;
      this._einzelnZeichnen();
    });
  }

  _einzelnZeichnen() {
    const m = this._stand?.angedockt.find((x) => x.platz === this._offen);
    const d = this._einzel;
    if (!m || !this._mehr) return;
    if (!d || d.platz !== m.platz) {
      this._mehr.replaceChildren();
      return;
    }
    const t = this._texte;
    const fokus = this.shadowRoot.activeElement?.dataset?.id;
    this._zellen = [];
    const knoepfe = {
      einrichten: () => this._einrichten(m.modul, m.platz),
      aktivieren: () => this._tun("aktivieren", { platz: m.platz }),
      deaktivieren: () => this._tun("deaktivieren", { platz: m.platz }),
      neustarten: () => this._tun("neustarten", { platz: m.platz }),
      pruefen: () => this._pruefen(m.platz),
      entfernen: () => this._entfernen(m),
    };
    // Über el(), das lässt aus, was es nicht gibt
    this._mehr.replaceChildren(el("div", {},
      el("div", { class: "knoepfe" },
        m.kann.map((was) => this._knopf(t[was], `${was}:${m.platz}`, knoepfe[was], was === "entfernen" ? "gefahr" : "")),
        d.aktionen.map((a) => this._knopf(a.text, `aktion:${a.name}`, () => this._aktion(m.platz, a.name)))),
      this._ergebnis(m.platz),
      ...d.stoerungen.map((s) => el("div", { class: "hinweis warnung" }, s)),
      ...d.ansicht.map((e) => this._baustein(e)),
      el("div", { class: "spalten" },
        d.entitaeten.length > 0 && el("div", {}, el("h3", {}, t.messwerte), this._messwerte(d.entitaeten)),
        el("div", {},
          el("h3", {}, t.technik), this._technik(m, d.technik),
          d.abhaengigkeiten.length > 0 && [el("h3", {}, t.abhaengigkeiten), this._abhaengigkeiten(d.abhaengigkeiten)]),
        d.protokoll.length > 0 && el("div", {}, el("h3", {}, t.protokoll),
          el("ul", {}, d.protokoll.slice(0, 8).map((z) => el("li", {},
            el("span", { class: "leise zahl" }, this._zeit(z.zeit)), " ", z.text))))),
      // Auch dieses bleibt, denn jedes neue <details open> fragte das Modul noch einmal
      this._diagnoseteil ??= el("details", { ontoggle: (e) => e.target.open && this._diagnose(m.platz) },
        el("summary", {}, t.diagnose), this._diagnosefeld = el("pre")),
    ));
    this._werteZeigen();
    this._sperren();
    if (fokus) this.shadowRoot.querySelector(`[data-id="${CSS.escape(fokus)}"]`)?.focus();
  }

  _messwerte(entitaeten) {
    return el("dl", {}, entitaeten.flatMap(({ name, entitaet }) => {
      const wert = el("dd", { class: "zahl" }, "–");
      if (entitaet) this._zellen.push([entitaet, wert]);
      return [el("dt", {}, name), wert];
    }));
  }

  _werteZeigen() {
    for (const [entitaet, zelle] of this._zellen) {
      const stand = this._hass.states[entitaet];
      const text = stand ? this._hass.formatEntityState?.(stand) ?? stand.state : "–";
      if (zelle.textContent !== text) zelle.textContent = text;
    }
  }

  _technik(m, d) {
    const t = this._texte;
    const dauer = d.dauer === null ? "" : ` (${this._zahl(d.dauer * 1000, 1)} ms)`;
    const zeilen = [
      [t.seit, this._zeit(d.seit)],
      d.letzte_abfrage && [t.letzte_abfrage, this._zeit(d.letzte_abfrage) + dauer],
      d.naechster_versuch && [t.naechster_versuch, this._zeit(d.naechster_versuch)],
      [t.neustarts, this._zahl(d.neustarts)],
      m.schnittstelle && [t.braucht_schnittstelle, m.schnittstelle],
      m.pruefsumme && [t.pruefsumme, m.pruefsumme.slice(0, 16)],
      d.liest.length > 0 && [t.liest, d.liest.join(", ")],
    ];
    return el("dl", {}, zeilen.filter(Boolean).flatMap(([k, w]) => [el("dt", {}, k), el("dd", {}, w)]));
  }

  _abhaengigkeiten(alle) {
    const t = this._texte;
    return el("ul", {}, alle.map((a) => el("li", {},
      el("span", { class: `zustand ${a.zustand || ""}` },
        `${a.name}${a.ab ? ` ≥ ${a.ab}` : ""}: ${a.zustand_text || t.nicht_da} (${a.pflicht ? t.pflicht : t.freiwillig})`))));
  }

  // --- Bausteine, die ein Modul in ansicht() liefert

  _baustein(e) {
    switch (e.art) {
      case "status":
        return el("p", {}, `${e.name}: `, el("span", { class: e.stufe && `zustand ${{ gut: "bereit", warnung: "wartet", fehler: "gestoert" }[e.stufe]}` }, this._zelle(e.wert)));
      case "hinweis":
        return el("div", { class: `hinweis ${e.stufe}` }, e.text);
      case "tabelle":
        return el("div", { class: "tabelle" }, e.titel && el("h3", {}, e.titel), el("table", {},
          el("thead", {}, el("tr", {}, e.spalten.map((s) => el("th", { scope: "col" }, s)))),
          el("tbody", {}, e.zeilen.map((z) => el("tr", {}, z.map((w) => el("td", { class: typeof w === "number" && "zahl" }, this._zelle(w))))))));
      case "diagramm":
        return this._diagramm(e);
      default:
        return null; // Kommt von einem neueren Main, als diese Seite im Browser liegt
    }
  }

  _zelle(wert) {
    if (wert === null || wert === undefined) return "–";
    return typeof wert === "number" ? this._zahl(wert) : String(wert);
  }

  /** Eine Kurve. Fehlt ein Messwert, bricht sie ab und beginnt danach neu. */
  _diagramm({ titel, einheit, punkte }) {
    const t = this._texte;
    const echte = punkte.filter(([, w]) => w !== null);
    const kopf = titel && el("h3", {}, titel);
    if (echte.length < 2) return el("div", {}, kopf, el("p", { class: "leise" }, t.keine_daten));
    const zeiten = punkte.map(([z]) => z);
    const werte = echte.map(([, w]) => w);
    const [links, rechts] = [Math.min(...zeiten), Math.max(...zeiten)];
    const [tief, hoch] = [Math.min(...werte), Math.max(...werte)];
    const x = (z) => ((z - links) / (rechts - links || 1)) * 600;
    const y = (w) => 116 - ((w - tief) / (hoch - tief || 1)) * 112;
    let weg = "";
    let unterbrochen = true;
    for (const [z, w] of punkte) {
      if (w !== null) weg += `${unterbrochen ? "M" : "L"}${x(z).toFixed(1)},${y(w).toFixed(1)}`;
      unterbrochen = w === null;
    }
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    const beschriftung = `${titel}: ${t.min} ${this._zahl(tief)} ${einheit}, ${t.max} ${this._zahl(hoch)} ${einheit}`;
    for (const [k, v] of Object.entries({ viewBox: "0 0 600 120", preserveAspectRatio: "none", height: 120, role: "img", "aria-label": beschriftung })) svg.setAttribute(k, v);
    for (const hoehe of [4, 116]) {
      const linie = document.createElementNS(ns, "line");
      for (const [k, v] of Object.entries({ x1: 0, x2: 600, y1: hoehe, y2: hoehe })) linie.setAttribute(k, v);
      svg.append(linie);
    }
    const kurve = document.createElementNS(ns, "path");
    kurve.setAttribute("d", weg);
    svg.append(kurve);
    return el("div", {}, kopf,
      el("div", { class: "achse" }, `${t.max} ${this._zahl(hoch)} ${einheit}`),
      svg,
      el("div", { class: "achse" }, el("span", {}, this._zeit(links * 1000)),
        el("span", {}, `${t.min} ${this._zahl(tief)} ${einheit}`), el("span", {}, this._zeit(rechts * 1000))));
  }

  // --- Was die Knöpfe tun

  _ergebnis(platz) {
    const t = this._texte;
    const e = this._ergebnisse[platz];
    if (!e) return null;
    if (typeof e === "string") return el("div", { class: "hinweis gut" }, e);
    return el("div", { class: `hinweis ${e.every((p) => p.gut) ? "gut" : "fehler"}` },
      el("h3", {}, t.selbsttest),
      el("ul", {}, e.map((p) => el("li", {},
        el("span", { class: `zustand ${p.gut ? "bereit" : "gestoert"}` },
          `${p.name}: ${p.gut ? t.gut : t.schlecht}${p.text ? ` – ${p.text}` : ""}`)))));
  }

  async _pruefen(platz) {
    const punkte = await this._tun("pruefen", { platz }, "");
    if (punkte) this._ergebnisse[platz] = punkte;
    this._einzelnZeichnen();
  }

  async _aktion(platz, name) {
    const antwort = await this._tun("aktion", { platz, name });
    if (antwort) this._ergebnisse[platz] = antwort;
    this._einzelnZeichnen();
  }

  async _diagnose(platz) {
    try {
      const daten = await this._fragen("systempuls/diagnose", { platz });
      this._diagnosefeld.textContent = JSON.stringify(daten, null, 2);
    } catch (fehler) {
      this._diagnosefeld.textContent = fehler.message;
    }
  }

  async _entfernen(m) {
    const t = this._texte;
    if (await this._dialog(m.titel, [el("p", {}, fuelle(t.entfernen_frage, m.titel))], t.entfernen, "gefahr")) {
      this._offen = null;
      this._trennen("_einzelabo");
      await this._tun("entfernen", { platz: m.platz });
    }
  }

  /** Eine Erweiterung freigeben. Wahr, wenn der Nutzer zugestimmt und es geklappt hat. */
  async _freigeben(m, titel) {
    const t = this._texte;
    const inhalt = [
      el("p", {}, fuelle(t.freigeben_frage, titel)),
      el("dl", {}, [[t.herkunft, m.herkunft], [t.version, `${m.version} · ${this._datum(m.datum)}`], [t.pruefsumme, m.pruefsumme.slice(0, 16)]]
        .flatMap(([k, w]) => [el("dt", {}, k), el("dd", {}, w)])),
    ];
    if (!(await this._dialog(titel, inhalt, t.freigeben))) return false;
    return (await this._tun("freigeben", { name: m.modul, pruefsumme: m.pruefsumme })) !== undefined;
  }

  /** Dialog zum Andocken oder Ändern. Bei einem anderen Ziel wird er neu gefüllt. */
  async _einrichten(modul, platz = null) {
    const t = this._texte;
    let f;
    try {
      f = await this._fragen("systempuls/formular", { modul, platz });
    } catch (fehler) {
      this._sagen(fehler.message);
      return;
    }
    const inhalt = el("div");
    const fehlerfeld = el("p", { role: "alert", class: "hinweis fehler", hidden: true });
    const zeigen = (text) => {
      fehlerfeld.textContent = text || "";
      fehlerfeld.hidden = !text;
    };
    const fuellen = () => inhalt.replaceChildren(...this._formular(f, async (ziel) => {
      try {
        f = await this._fragen("systempuls/formular", { modul, platz, ziel });
        zeigen("");
        fuellen();
        inhalt.querySelector("select")?.focus();
      } catch (fehler) {
        zeigen(fehler.message);
      }
    }), fehlerfeld);
    fuellen();
    await this._dialog(f.titel, [inhalt], platz ? t.speichern : t.hinzufuegen, "voll", async () => {
      const angehakt = [...inhalt.querySelectorAll("input[name=wert]:checked")].map((x) => x.value);
      if (f.werte.length && !angehakt.length) {
        zeigen(t.keine_auswahl);
        return false;
      }
      const einstellungen = Object.fromEntries(f.einstellungen.map((e) => {
        const feld = inhalt.querySelector(`[name="einstellung:${CSS.escape(e.key)}"]`);
        const wert = e.art === "schalter" ? feld.checked : e.art === "zahl" ? Number(feld.value) : feld.value;
        return [e.key, wert];
      }));
      try {
        await this._fragen("systempuls/speichern", { modul, platz, ziel: f.ziel?.gewaehlt ?? null, werte: angehakt, einstellungen });
        this._sagen(t.gespeichert);
        return true;
      } catch (fehler) {
        zeigen(fehler.message);
        return false;
      }
    });
  }

  _formular(f, andersZiel) {
    const t = this._texte;
    const auswahl = (name, optionen, gewaehlt, geaendert) => el("select", { name, onchange: geaendert && ((e) => geaendert(e.target.value)) },
      optionen.map((o) => el("option", { value: o.wert, selected: o.wert === gewaehlt }, o.text)));
    const feld = (e) => {
      const name = `einstellung:${e.key}`;
      if (e.art === "schalter") {
        return el("label", { class: "haken" }, el("input", { type: "checkbox", name, checked: e.wert }), e.name);
      }
      const eingabe = e.art === "auswahl"
        ? auswahl(name, e.optionen, e.wert)
        : el("input", { type: e.art === "zahl" ? "number" : "text", name, value: e.wert, min: e.min, max: e.max, step: e.schritt ?? (e.art === "zahl" ? "any" : null), required: e.art === "zahl" });
      return el("label", { class: "feld" }, el("span", {}, e.name), eingabe, e.einheit && ` ${e.einheit}`, e.hilfe && el("div", { class: "leise" }, e.hilfe));
    };
    return [
      f.hinweis && el("p", { class: "leise" }, f.hinweis),
      f.ziel && el("label", { class: "feld" }, el("span", {}, f.ziel.name), auswahl("ziel", f.ziel.optionen, f.ziel.gewaehlt, andersZiel)),
      f.werte.length > 0 && el("fieldset", {}, el("legend", {}, t.werte), f.werte.map((w) => el("label", { class: "haken" },
        el("input", { type: "checkbox", name: "wert", value: w.key, checked: w.an }), w.name))),
      ...f.einstellungen.map(feld),
    ].filter(Boolean);
  }

  /** Fragt nach und wartet. Mit pruefen() bleibt der Dialog offen, bis das zustimmt. */
  _dialog(titel, inhalt, ja, klasse = "voll", pruefen = async () => true) {
    const t = this._texte;
    return new Promise((fertig) => {
      const schluss = (antwort) => {
        dialog.close();
        dialog.remove();
        fertig(antwort);
      };
      const senden = el("button", { type: "submit", class: klasse }, ja);
      const dialog = el("dialog", { "aria-label": titel, oncancel: (e) => { e.preventDefault(); schluss(false); } },
        el("form", {
          onsubmit: async (e) => {
            e.preventDefault();
            senden.disabled = true;
            if (await pruefen()) schluss(true);
            senden.disabled = false;
          },
        },
        el("h2", {}, titel),
        el("div", { class: "inhalt" }, inhalt),
        el("div", { class: "fuss" },
          el("button", { type: "button", onclick: () => schluss(false) }, t.abbrechen), senden)));
      this._rahmen.append(dialog);
      dialog.showModal();
    });
  }

  // --- Zahlen und Zeiten, wie es im Benutzerprofil steht

  _zahl(wert, stellen = 2) {
    const format = { comma_decimal: "en-US", decimal_comma: "de", space_comma: "fr", quote_decimal: "de-CH", system: undefined, none: "en-US" };
    const wahl = this._hass.locale?.number_format;
    const sprache = wahl in format ? format[wahl] : this._hass.language;
    return new Intl.NumberFormat(sprache, { maximumFractionDigits: stellen, useGrouping: wahl !== "none" }).format(wert);
  }

  _zeit(zeit) {
    return new Intl.DateTimeFormat(this._hass.language, {
      dateStyle: "short", timeStyle: "medium",
      timeZone: this._hass.locale?.time_zone === "server" ? this._hass.config.time_zone : undefined,
    }).format(new Date(zeit));
  }

  /** „2026-12-31“ in der Schreibweise der Sprache, ohne Umrechnung in eine Zeitzone. */
  _datum(tag) {
    return new Intl.DateTimeFormat(this._hass.language, { dateStyle: "medium", timeZone: "UTC" }).format(new Date(tag));
  }
}

customElements.get("systempuls-verwaltung") || customElements.define("systempuls-verwaltung", SystempulsVerwaltung);
