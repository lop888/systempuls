/**
 * Systempuls-Board: Seite in der Seitenleiste und Karte für eigene Dashboards.
 *
 * Diese Datei holt die Werte aus Home Assistant und gibt sie an eines der Designs
 * in designs/ weiter. Geladen wird nur das gewählte Design, nichts kommt von außen.
 *
 * Texte stehen als t("Deutsch", "English") im Code. Alle anderen Sprachen liegen in
 * sprachen/ und haben den englischen Text als Schlüssel; was dort fehlt, bleibt englisch.
 *
 * Ein eigenes Design: Datei in designs/ anlegen und den Namen unten in DESIGNS, in
 * const.py (BOARD_DESIGNS) und in translations/ eintragen. Sie exportiert
 *   stil       CSS als Text
 *   schriften  [[Name, Datei in schriften/, Eigenschaften, "ext kyr"], ...] (darf fehlen);
 *              ext und kyr heißt: weitere Zeichen stehen in Datei-ext und Datei-kyr
 *   bauen(el, d, api)  füllt el und gibt eine Funktion zurück, die bei neuen
 *                      Werten mit d aufgerufen wird
 * Was in d steht, zeigt lies(), die Helfer in api stehen in _api().
 */
const HIER = import.meta.url;

/** Adresse einer mitgelieferten Datei, mit derselben Versionsangabe wie diese hier. */
function adresse(pfad) {
  const url = new URL(pfad, HIER);
  url.search = new URL(HIER).search;
  return url.href;
}

const DESIGNS = {
  klar: ["Klar", "Plain"],
  vital: ["Vitalmonitor", "Vital signs"],
  armaturen: ["Armaturenbrett", "Car dials"],
  tafel: ["Abfahrtstafel", "Departure board"],
  plan: ["Blaupause", "Blueprint"],
  zeitung: ["Zeitung", "Newspaper"],
  terminal: ["Terminal", "Terminal"],
  aquarium: ["Aquarium", "Aquarium"],
};

// Ab wann ein Wert auffällt: [auffällig, kritisch]
const GRENZEN = {
  cpu: [80, 95],
  ram: [85, 95],
  temperatur: [75, 90],
  datentraeger: [85, 95],
  netzwerk: [80, 95],
};

const MBIT = {
  "bit/s": 1e-6, "kbit/s": 1e-3, "Mbit/s": 1, "Gbit/s": 1e3,
  "B/s": 8e-6, "kB/s": 8e-3, "MB/s": 8, "GB/s": 8e3,
  "KiB/s": 0.008192, "MiB/s": 8.388608, "GiB/s": 8589.934592,
};
const GIB = {
  B: 2 ** -30, kB: 1e3 / 2 ** 30, MB: 1e6 / 2 ** 30, GB: 1e9 / 2 ** 30, TB: 1e12 / 2 ** 30,
  KiB: 2 ** -20, MiB: 2 ** -10, GiB: 1, TiB: 1024,
};

// --- Sprache ----------------------------------------------------------------

const SPRACHEN = ("bg bs ca cs cy da el es es-419 et eu fi fr fy ga gl gsw hr hu hy is it ka lb lt lv mk nb nl nn " +
  "pl pt ro ru sk sl sq sr sr-Latn sv tr uk").split(" ");
const woerter = new Map();
const bestellt = new Map(); // damit Seite, Ansicht und Karte dieselbe Datei nicht mehrfach holen

/** Eingestellte Sprache; wo es noch kein hass gibt, die der Seite. */
const sprachcode = (hass) => hass?.locale?.language || hass?.language || document.documentElement.lang || navigator.language;

function sprache(hass) {
  const code = sprachcode(hass);
  return [code, code.split("-")[0]].find((x) => ["de", "en", ...SPRACHEN].includes(x)) ?? "en";
}

/** Wörterbuch der eingestellten Sprache laden. Ohne geht es auf Englisch weiter. */
async function woerterbuch(hass) {
  const s = sprache(hass);
  if (!SPRACHEN.includes(s) || woerter.has(s)) return;
  const laden = async () => globalThis.SYSTEMPULS_SPRACHEN?.[s] ?? (await fetch(adresse(`sprachen/${s}.json`))).json();
  if (!bestellt.has(s)) bestellt.set(s, laden().catch(() => null));
  const buch = await bestellt.get(s);
  if (buch) woerter.set(s, buch);
  else bestellt.delete(s); // beim nächsten Aufbau noch einmal versuchen
}

/** {0}, {1} … werden durch die angehängten Werte ersetzt. */
function uebersetze(hass, de, en, ...werte) {
  const s = sprache(hass);
  const text = s === "de" ? de : woerter.get(s)?.[en] ?? en;
  return text.replace(/\{(\d)\}/g, (platz, i) => werte[i] ?? platz);
}

/** Zahlenformat aus dem Benutzerprofil von Home Assistant. */
function zahlenformat(hass) {
  const fest = { comma_decimal: "en", decimal_comma: "de", space_comma: "fr", quote_decimal: "de-CH", none: "en", system: undefined };
  const wahl = hass.locale?.number_format;
  return wahl in fest ? fest[wahl] : sprachcode(hass);
}

// --- Werte -----------------------------------------------------------------

const zahl = (hass, v, stellen = 0) =>
  v == null
    ? "–"
    : new Intl.NumberFormat(zahlenformat(hass), {
        minimumFractionDigits: stellen,
        maximumFractionDigits: stellen,
        useGrouping: hass.locale?.number_format !== "none",
      }).format(v);
/** "24 %" oder "24%", so wie Home Assistant es in der jeweiligen Sprache schreibt. */
const prozent = (hass, v, stellen) =>
  v == null ? "–" : `${zahl(hass, v, stellen)}${/^(cs|de|fi|fr|sk|sv)/.test(sprachcode(hass)) ? " " : ""}%`;

function wert(hass, eintrag) {
  const s = hass.states[eintrag.entity_id];
  if (!s) return null;
  const ok = s.state !== "unavailable" && s.state !== "unknown";
  const einheit = s.attributes.unit_of_measurement || "";
  const text = ok ? hass.formatEntityState(s) : "–";
  const ohneEinheit = einheit && text.endsWith(einheit) ? text.slice(0, -einheit.length).trim() : text;
  const n = Number(s.state);
  return {
    id: eintrag.entity_id,
    ok,
    v: !ok ? null : Number.isNaN(n) ? s.state : n,
    text,
    zahl: ohneEinheit,
    einheit,
    name: s.attributes.friendly_name || eintrag.entity_id,
    attr: s.attributes,
  };
}

const FUEHLER = [
  [/Package|Tctl|x86_pkg|zenpower|cpu[-_ ]?thermal|soc/i, () => "CPU"],
  [/Core \d+/, ([kern]) => kern],
  [/nvme/i, () => "NVMe"],
  [/drivetemp/i, () => "SATA"],
  [/acpitz/i, () => "Mainboard"],
];

/** "/config" statt "Datenträger /config", "CPU" statt "coretemp · Package id 0". Eigene Namen bleiben. */
function titel(geraet, modul) {
  const text = geraet?.name_by_user || geraet?.model || geraet?.name || "";
  // Woran das Modul hängt: "/config", "enp1s0" oder "hwmon:coretemp:Package id 0"
  let teile = [geraet?.hw_version || ""];
  if (modul === "temperatur") teile = teile[0].replace(/@.*/, "").split(":").slice(1);
  if (!teile[0] || !teile.every((x) => text.includes(x))) return text;
  for (const [muster, name] of modul === "temperatur" ? FUEHLER : []) {
    const fund = muster.exec(text);
    if (fund) return name(fund);
  }
  return text.slice(text.indexOf(teile[0]));
}

// Ein Modul kommt nur aufs Board, wenn mindestens einer dieser Werte angehakt ist
const WICHTIG = {
  ram: ["belegt_prozent", "belegt", "verfuegbar_prozent", "verfuegbar"],
  temperatur: ["aktuell", "max_7_tage"],
  datentraeger: ["belegt_prozent", "belegt", "frei_prozent", "frei"],
  netzwerk: ["empfangen", "senden", "empfangen_gesamt", "gesendet_gesamt"],
};
const zeigbar = (modul, o) => WICHTIG[modul].some((art) => o[art]);

/** Das Wichtigste nach vorn: CPU-Fühler, Systemplatte, echter Netzwerkanschluss. */
function rang(modul, name) {
  if (modul === "temperatur") return name === "CPU" ? 0 : 1;
  if (modul === "datentraeger") return ["/config", "/data", "/"].includes(name) ? 0 : 1;
  return /^(en|eth|wl)/.test(name) ? 0 : 1;
}

/** Zahl in Mbit/s bzw. GiB, egal welche Einheit jemand in HA eingestellt hat. */
const mbit = (w) => (w?.ok ? w.v * (MBIT[w.einheit] ?? 1) : null);
const gib = (w) => (w?.ok ? w.v * (GIB[w.einheit] ?? 1) : null);

/** Belegter Anteil in Prozent. */
const anteil = (o) => o.belegt_prozent?.v ?? null;

/** Prozentwerte, die nicht angehakt sind, aus den übrigen Werten bilden. rest: "verfuegbar" oder "frei". */
function ergaenzen(hass, o, rest) {
  const neu = (quelle, v) => {
    const text = prozent(hass, v, 1);
    return { ...quelle, ok: v != null, v, einheit: "%", text, zahl: text.replace(/\s?%$/, "") };
  };
  const andere = `${rest}_prozent`;
  if (!o.belegt_prozent) {
    const [belegt, uebrig, gesamt] = [gib(o.belegt), gib(o[rest]), gib(o.gesamt)];
    let v = null;
    if (o[andere]) v = o[andere].ok ? 100 - o[andere].v : null;
    else if (belegt + uebrig > 0 && belegt != null && uebrig != null) v = (belegt / (belegt + uebrig)) * 100;
    else if (gesamt && (belegt ?? uebrig) != null) v = belegt != null ? (belegt / gesamt) * 100 : 100 - (uebrig / gesamt) * 100;
    if (o[andere] || [o.belegt, o[rest], o.gesamt].filter(Boolean).length > 1) o.belegt_prozent = neu(o[andere] || o.belegt || o[rest], v);
  }
  if (!o[andere] && o.belegt_prozent) o[andere] = neu(o.belegt_prozent, o.belegt_prozent.ok ? 100 - o.belegt_prozent.v : null);
}

const stufe = (modul, v) => (v == null ? 0 : v >= GRENZEN[modul][1] ? 2 : v >= GRENZEN[modul][0] ? 1 : 0);

function lies(hass) {
  const d = {
    name: "", cpu: {}, ram: {}, laufzeit: {}, temperatur: [], datentraeger: [], netzwerk: [],
    alle: [], meldungen: [], ids: [],
  };
  const je = new Map();
  const eintraege = Object.values(hass.entities || {})
    .filter((e) => e.platform === "systempuls" && e.translation_key && !e.hidden)
    .sort((a, b) => a.entity_id.localeCompare(b.entity_id, undefined, { numeric: true }));
  for (const e of eintraege) {
    const [, modul, art] = /^([a-z]+)_(.+)$/.exec(e.translation_key) || [];
    d.ids.push(e.entity_id);
    const w = wert(hass, e);
    if (!w || !(modul in d)) continue;
    const geraet = hass.devices?.[e.device_id];
    let ziel = d[modul];
    if (Array.isArray(ziel)) {
      ziel = je.get(e.device_id);
      if (!ziel) {
        ziel = { name: titel(geraet, modul) };
        je.set(e.device_id, ziel);
        d[modul].push(ziel);
      }
    }
    w.modul = modul;
    w.art = art;
    w.ziel = Array.isArray(d[modul]) ? ziel.name : "";
    if (art === "auslastung_kern") (ziel.kerne_einzeln ??= []).push(w);
    else ziel[art] = w;
    d.alle.push(w);
    const haupt = hass.devices?.[geraet?.via_device_id];
    if (haupt) d.name = haupt.name_by_user || haupt.name;
  }
  // "Frei" ist beim RAM fast immer wenig, weil Linux den Rest als Cache nutzt. Hier zählt "verfügbar"
  delete d.ram.frei;
  delete d.ram.frei_prozent;
  if (!zeigbar("ram", d.ram)) d.ram = {};
  ergaenzen(hass, d.ram, "verfuegbar");
  for (const p of d.datentraeger) ergaenzen(hass, p, "frei");
  for (const m of ["temperatur", "datentraeger", "netzwerk"]) {
    d[m] = d[m].filter((o) => zeigbar(m, o)).sort((a, b) => rang(m, a.name) - rang(m, b.name));
  }
  d.leer = ![d.cpu, d.ram, d.laufzeit, d.temperatur, d.datentraeger, d.netzwerk].some((o) => Object.keys(o).length);

  const melde = (modul, name, v, w) => {
    const s = stufe(modul, v);
    if (s) d.meldungen.push({ modul, stufe: s, name, text: w?.text ?? "", id: w?.id });
  };
  const t = (...x) => uebersetze(hass, ...x);
  melde("cpu", t("CPU-Last", "CPU load"), d.cpu.auslastung?.v, d.cpu.auslastung);
  melde("ram", "RAM", anteil(d.ram), d.ram.belegt_prozent || d.ram.belegt);
  for (const f of d.temperatur) melde("temperatur", `${t("Temperatur", "Temperature")} ${f.name}`, f.aktuell?.v, f.aktuell);
  for (const p of d.datentraeger) melde("datentraeger", p.name, anteil(p), p.belegt_prozent || p.belegt);
  for (const n of d.netzwerk) {
    const w = [n.empfangen_prozent, n.senden_prozent].filter((x) => x?.ok).sort((a, b) => b.v - a.v)[0];
    melde("netzwerk", n.name, w?.v, w);
  }
  const unsauber = d.laufzeit.unsauber_beendet;
  if (unsauber?.v === "on") {
    d.meldungen.push({ modul: "laufzeit", stufe: 1, id: unsauber.id, name: t("Unsauber beendet", "Unclean shutdown"), text: "" });
  }
  d.meldungen.sort((a, b) => b.stufe - a.stufe);
  d.stufe = d.meldungen[0]?.stufe ?? 0;
  return d;
}

// --- Ansicht: ein Design mit Werten ----------------------------------------

const geladen = new Map();
const schriftenDa = new Set();

function lade(id) {
  if (!geladen.has(id)) geladen.set(id, globalThis.SYSTEMPULS_DESIGNS?.[id] ?? import(adresse(`designs/${id}.js`)));
  return geladen.get(id);
}

// Weitere lateinische und kyrillische Buchstaben; die lädt der Browser erst, wenn ein Text sie braucht
const ZEICHEN = {
  ext: "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+1E00-1E9F,U+1EF2-1EFF",
  kyr: "U+0301,U+0400-045F,U+0490-0491,U+2116",
};

function schriftenLaden(liste = []) {
  for (const [name, grund, eigenschaften, mehr] of liste) {
    if (schriftenDa.has(grund)) continue;
    schriftenDa.add(grund);
    for (const teil of ["", ...(mehr?.split(" ") ?? [])]) {
      const datei = teil ? grund.replace(".", `-${teil}.`) : grund;
      const quelle = globalThis.SYSTEMPULS_SCHRIFTEN?.[datei] ?? adresse(`schriften/${datei}`);
      // Schriften gelten nur für das ganze Dokument, nicht im Shadow DOM
      const schrift = new FontFace(name, `url("${quelle}")`, { display: "swap", ...eigenschaften, ...(teil && { unicodeRange: ZEICHEN[teil] }) });
      document.fonts.add(schrift);
      if (!teil) schrift.load().catch(() => {});
    }
  }
}

const NS = "http://www.w3.org/2000/svg";
function element(ns) {
  return (name, attribute = {}, ...inhalt) => {
    const el = ns ? document.createElementNS(ns, name) : document.createElement(name);
    for (const [k, v] of Object.entries(attribute)) {
      if (v == null || v === false) continue;
      if (k === "text") el.textContent = v;
      else el.setAttribute(k, v === true ? "" : v);
    }
    el.append(...inhalt.flat().filter((x) => x != null && x !== false));
    return el;
  };
}

const RUHIG = matchMedia("(prefers-reduced-motion: reduce)");

class SystempulsAnsicht extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._design = "klar";
    this._takte = [];
    this._sichtbar = false;
    this.shadowRoot.addEventListener("click", (e) => this._mehr(e));
    this.shadowRoot.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") this._mehr(e);
    });
  }

  set design(id) {
    const neu = id in DESIGNS ? id : "klar";
    if (neu === this._design && this._gebaut) return;
    this._design = neu;
    if (this._hass) this._bauen();
  }

  get design() {
    return this._design;
  }

  set hass(hass) {
    const alt = this._hass;
    this._hass = hass;
    // hass wird bei jeder Änderung in ganz Home Assistant neu gesetzt
    const andere = !alt || alt.entities !== hass.entities || alt.devices !== hass.devices || alt.locale !== hass.locale;
    if (andere || this._ids?.some((id) => !alt.states[id] !== !hass.states[id])) {
      this._neu = null; // passt nicht mehr zu den neuen Werten
      this._bauen();
    } else if (this._ids?.some((id) => alt.states[id] !== hass.states[id])) {
      this._aktualisieren();
    }
  }

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    this._beobachter = new IntersectionObserver((liste) => {
      this._sichtbar = liste.at(-1).isIntersecting;
      this._schalten();
    });
    this._beobachter.observe(this);
    this._schalter = () => this._schalten();
    document.addEventListener("visibilitychange", this._schalter);
    RUHIG.addEventListener("change", this._schalter);
    this._uhr = setInterval(() => !document.hidden && this._aktualisieren(), 30000); // Laufzeiten
    if (this._hass && !this._gebaut) this._bauen();
  }

  disconnectedCallback() {
    this._beobachter.disconnect();
    document.removeEventListener("visibilitychange", this._schalter);
    RUHIG.removeEventListener("change", this._schalter);
    clearInterval(this._uhr);
    this._sichtbar = false;
    this._schalten();
  }

  /** Bewegung nur, solange man das Board sieht und Bewegung erlaubt ist. */
  _schalten() {
    const an = this._sichtbar && !document.hidden && !RUHIG.matches && this._takte.length > 0;
    if (an && !this._bild) {
      this._zuletzt = performance.now();
      const lauf = (jetzt) => {
        this._bild = requestAnimationFrame(lauf);
        const dt = jetzt - this._zuletzt;
        if (dt < 30) return; // 30 Bilder je Sekunde reichen
        this._zuletzt = jetzt;
        for (const takt of this._takte) takt(Math.min(dt, 100) / 1000, jetzt / 1000);
      };
      this._bild = requestAnimationFrame(lauf);
    } else if (!an && this._bild) {
      cancelAnimationFrame(this._bild);
      this._bild = null;
    }
  }

  async _bauen() {
    const id = this._design;
    const lauf = (this._baulauf = {});
    let design;
    try {
      [design] = await Promise.all([lade(id), woerterbuch(this._hass)]);
    } catch (fehler) {
      console.error("Systempuls: Design nicht geladen", id, fehler);
      this._hinweis("Design konnte nicht geladen werden. Bitte die Seite neu laden.", "The design could not be loaded. Please reload the page.");
      return;
    }
    if (lauf !== this._baulauf || !this._hass) return; // inzwischen anderes Design gewählt
    schriftenLaden(design.schriften);
    const d = lies(this._hass);
    this._ids = d.ids;
    this._takte = [];
    this._aufraeumen?.();
    this._aufraeumen = null;
    this._neu = null;
    if (d.leer) {
      this._hinweis(
        "Noch nichts zu zeigen. Füge in den Einstellungen bei Systempuls ein Modul hinzu oder hake dort weitere Werte an.",
        "Nothing to show yet. In the settings, add a module to Systempuls or tick more values.",
      );
      return;
    }
    const stil = document.createElement("style");
    stil.textContent = `:host{display:block;container-type:inline-size;overflow:hidden;
      border-radius:var(--sp-rundung,var(--ha-card-border-radius,12px))}
      *{box-sizing:border-box;margin:0}[hidden]{display:none!important}
      .board{min-height:var(--sp-hoehe,0px);-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums}
      [data-id]{cursor:pointer}[data-id]:focus-visible{outline:2px solid currentColor;outline-offset:3px}
      ${design.stil}`;
    const el = document.createElement("div");
    el.className = `board ${id}`;
    this.shadowRoot.replaceChildren(stil, el);
    this._el = el;
    this._werte = d;
    this._neu = design.bauen(el, d, this._api());
    this._gebaut = true;
    this._aktualisieren(d);
    this._schalten();
  }

  _hinweis(de, en) {
    const p = document.createElement("p");
    p.style.cssText = "margin:0;padding:24px;font:16px/1.5 sans-serif;color:var(--primary-text-color)";
    p.textContent = uebersetze(this._hass, de, en);
    this.shadowRoot.replaceChildren(p);
    this._gebaut = false;
  }

  /** Element mit data-w="ram.belegt" füllen; data-f="zahl" lässt die Einheit weg. */
  _fuellen(el) {
    const w = el.dataset.w.split(".").reduce((o, k) => o?.[k], this._werte);
    const text = w == null ? "" : typeof w === "object" ? w[el.dataset.f || "text"] : String(w);
    if (el.textContent !== text) el.textContent = text;
    if (w?.id) this._api_.knopf(el, w);
    return el;
  }

  _aktualisieren(d = null) {
    if (!this._neu) return;
    const werte = (this._werte = d || lies(this._hass));
    this._neu(werte);
    for (const el of this._el.querySelectorAll("[data-w]")) this._fuellen(el);
    if (RUHIG.matches) for (const takt of this._takte) takt(0, 0);
  }

  _api() {
    const hass = () => this._hass;
    const t = (...x) => uebersetze(hass(), ...x);
    const code = sprachcode(hass());
    const einheit = (v, unit, unitDisplay) => new Intl.NumberFormat(code, { style: "unit", unit, unitDisplay }).format(v);
    const h = element(null);
    // Georgisch kennt im Alltag keine Großbuchstaben, vielen Schriften fehlen sie
    const grossschreiben = (text) => (/^ka/.test(code) ? text : text.toLocaleUpperCase(code));
    this._api_ = {
      t,
      /** Übersetzter Satz mit lebenden Werten: {0} wird zum Wert von pfade[0], "ram.belegt:zahl" ohne Einheit. */
      satz: (text, ...pfade) =>
        text.split(/\{(\d)\}/).map((stueck, i) => {
          if (i % 2 === 0) return stueck;
          const [pfad, form] = pfade[stueck].split(":");
          return this._fuellen(h("span", { "data-w": pfad, "data-f": form }));
        }),
      /** Erster Buchstabe klein, für Eigenschaftswörter mitten im Text. */
      klein: (text) => text.charAt(0).toLocaleLowerCase(code) + text.slice(1),
      gross: (text) => grossschreiben(text.charAt(0)) + text.slice(1),
      /** VERSALIEN nach den Regeln der Sprache. */
      versal: grossschreiben,
      einheit,
      sprache: code,
      zahl: (v, stellen) => zahl(hass(), v, stellen),
      prozent: (v, stellen) => prozent(hass(), v, stellen),
      stufe,
      anteil,
      mbit,
      gib,
      h,
      s: element(NS),
      ruhig: () => RUHIG.matches,
      takt: (fn) => this._takte.push(fn),
      ende: (fn) => (this._aufraeumen = fn),
      /** Antippen zeigt Verlauf und Details in Home Assistant. */
      knopf: (el, w) => {
        if (!w?.id || el.dataset.id === w.id) return el;
        el.dataset.id = w.id;
        el.setAttribute("tabindex", "0");
        el.setAttribute("role", "button");
        el.setAttribute("aria-label", w.name);
        return el;
      },
      /** Millisekunden seit dem Start von "rechner" oder "ha". */
      seit: (d, wer) => {
        const start = d.laufzeit[`${wer}_start`];
        if (start?.ok) return Date.now() - Date.parse(start.v);
        const lauf = d.laufzeit[`${wer}_laufzeit`];
        const std = { min: 1 / 60, h: 1, d: 24, w: 168 }[lauf?.einheit] ?? 1;
        return lauf?.ok ? lauf.v * std * 36e5 : null;
      },
      /** "3 Tage 6 Std." in der Sprache des Benutzers */
      dauer: (ms) => {
        if (ms == null) return "–";
        const min = Math.max(0, Math.floor(ms / 6e4));
        const [tage, std] = [Math.floor(min / 1440), Math.floor((min % 1440) / 60)];
        if (tage) return `${einheit(tage, "day", "long")} ${einheit(std, "hour", "short")}`;
        return `${std ? `${einheit(std, "hour", "short")} ` : ""}${einheit(min % 60, "minute", "short")}`;
      },
      /**
       * Die letzte Stunde eines Werts, wie Home Assistant sie aufgezeichnet hat. lesen(n) gibt
       * n Mittelwerte zurück; null heißt: kein Messwert, die Stelle bleibt leer.
       */
      verlauf: (w, haStart, fertig) => {
        let punkte = [];
        const stunde = 36e5;
        const start_time = new Date(Date.now() - stunde).toISOString();
        const frage = { type: "history/history_during_period", start_time, entity_ids: [w.id], minimal_response: true, no_attributes: true };
        Promise.resolve(hass().callWS?.(frage))
          .then((antwort) => {
            const alt = (antwort?.[w.id] || []).map((z) => [z.lu * 1000, z.s === "" || Number.isNaN(Number(z.s)) ? null : Number(z.s)]);
            // Solange Home Assistant aus war, gab es keine Messung
            const an = haStart?.ok ? Date.parse(haStart.v) : 0;
            const i = alt.findLastIndex(([zeit]) => zeit < an);
            if (i >= 0 && an - alt[i][0] > 9e4) alt.splice(i + 1, 0, [alt[i][0] + 6e4, null]);
            punkte = [...alt, ...punkte];
            fertig();
          })
          .catch(() => {}); // ohne Recorder beginnt der Verlauf beim Öffnen
        return {
          neu: (x) => {
            punkte.push([Date.now(), x?.v ?? null]);
            while (punkte[1]?.[0] < Date.now() - stunde) punkte.shift();
          },
          lesen: (n) => {
            const jetzt = Date.now();
            const breite = stunde / n;
            const felder = Array.from({ length: n }, () => [0, 0]);
            punkte.forEach(([ab, v], i) => {
              if (v == null) return;
              const bis = punkte[i + 1]?.[0] ?? jetzt;
              for (let k = Math.max(0, Math.floor((ab - jetzt + stunde) / breite)); k < n; k++) {
                const anfang = jetzt - stunde + k * breite;
                if (anfang >= bis) break;
                const dauer = Math.min(bis, anfang + breite) - Math.max(ab, anfang);
                if (dauer > 0) felder[k] = [felder[k][0] + v * dauer, felder[k][1] + dauer];
              }
            });
            return felder.map(([summe, dauer]) => (dauer ? summe / dauer : null));
          },
        };
      },
      datum: (w, angaben) =>
        w == null ? "–" : new Date(typeof w === "object" ? w.v : w).toLocaleString(code, { hourCycle: "h23", ...angaben }),
    };
    return this._api_;
  }

  _mehr(e) {
    const el = e.composedPath().find((n) => n.dataset?.id);
    if (!el) return;
    e.preventDefault();
    this.dispatchEvent(
      new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: el.dataset.id } }),
    );
  }
}

// --- Karte für eigene Dashboards --------------------------------------------

class SystempulsBoard extends SystempulsAnsicht {
  static getStubConfig() {
    return { design: "klar" };
  }

  static async getConfigForm() {
    await woerterbuch();
    return {
      schema: [
        {
          name: "design",
          required: true,
          selector: {
            select: {
              mode: "dropdown",
              options: Object.entries(DESIGNS).map(([value, namen]) => ({ value, label: uebersetze(null, ...namen) })),
            },
          },
        },
      ],
      computeLabel: () => "Design",
    };
  }

  setConfig(config) {
    if (config.design && !(config.design in DESIGNS)) {
      throw new Error(`design: ${Object.keys(DESIGNS).join(", ")}`);
    }
    this.design = config.design || "klar";
  }

  getCardSize() {
    return 10;
  }

  getGridOptions() {
    return { columns: "full" };
  }
}

// --- Seite in der Seitenleiste ----------------------------------------------

const GEWAEHLT = "systempuls-design";

class SystempulsSeite extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = `
      <style>
        :host{display:block;height:100%;overflow:auto;background:var(--primary-background-color);color:var(--primary-text-color)}
        header{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:12px;height:56px;padding:0 12px;
          font:400 20px/1 var(--ha-font-family-body,Roboto,sans-serif);
          background:var(--app-header-background-color,var(--primary-color));color:var(--app-header-text-color,#fff)}
        h1{flex:1;margin:0;font:inherit;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        button{display:none;width:40px;height:40px;border:0;padding:8px;background:none;color:inherit;cursor:pointer}
        :host([schmal]) button{display:block}
        select{height:40px;max-width:55vw;padding:0 8px;border:1px solid currentColor;border-radius:8px;
          background:transparent;color:inherit;font:16px var(--ha-font-family-body,Roboto,sans-serif);cursor:pointer}
        option{color:#111;background:#fff}
        systempuls-ansicht{--sp-rundung:0;--sp-hoehe:calc(100dvh - 56px)}
      </style>
      <header>
        <button type="button"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M3 6h18v2H3zm0 5h18v2H3zm0 5h18v2H3z"/></svg></button>
        <h1></h1><select></select>
      </header>
      <systempuls-ansicht></systempuls-ansicht>`;
    const [knopf, wahl, ansicht] = ["button", "select", "systempuls-ansicht"].map((x) => this.shadowRoot.querySelector(x));
    this._ansicht = ansicht;
    this._wahl = wahl;
    knopf.addEventListener("click", () =>
      this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })),
    );
    wahl.addEventListener("change", () => {
      ansicht.design = wahl.value;
      try {
        // Nur für diesen Browser; die Vorgabe steht in den Optionen der Integration
        localStorage.setItem(GEWAEHLT, `${this._vorgabe}>${wahl.value}`);
      } catch {
        /* privates Fenster: gilt dann bis zum Neuladen */
      }
    });
  }

  set panel(panel) {
    this._vorgabe = panel.config?.design || "klar";
    let design = this._vorgabe;
    try {
      // Wird in den Optionen ein anderes Design eingestellt, gilt das wieder überall
      const [fuer, gemerkt] = (localStorage.getItem(GEWAEHLT) || "").split(">");
      if (fuer === this._vorgabe && gemerkt in DESIGNS) design = gemerkt;
    } catch {
      /* siehe oben */
    }
    this._ansicht.design = design;
    this._wahl.value = design;
  }

  set narrow(schmal) {
    this.toggleAttribute("schmal", schmal);
  }

  set hass(hass) {
    if (this._sprache !== sprache(hass)) {
      this._sprache = sprache(hass);
      this.shadowRoot.querySelector("h1").textContent = "Systempuls";
      this.shadowRoot.querySelector("button").setAttribute("aria-label", hass.localize?.("ui.sidebar.sidebar_toggle") || "Menu");
      this._wahl.setAttribute("aria-label", "Design");
      woerterbuch(hass).then(() => {
        this._wahl.replaceChildren(...Object.entries(DESIGNS).map(([id, namen]) => new Option(uebersetze(hass, ...namen), id)));
        this._wahl.value = this._ansicht.design;
      });
    }
    this._ansicht.hass = hass;
  }
}

if (!customElements.get("systempuls-ansicht")) {
  customElements.define("systempuls-ansicht", SystempulsAnsicht);
  customElements.define("systempuls-board", SystempulsBoard);
  customElements.define("systempuls-seite", SystempulsSeite);
  const karte = { type: "systempuls-board", name: "Systempuls", documentationURL: "https://github.com/lop888/systempuls#board" };
  (window.customCards ||= []).push(karte);
  woerterbuch().then(() => {
    const t = (...x) => uebersetze(null, ...x);
    const module = [t("Temperatur", "Temperature"), t("Datenträger", "Disk"), t("Netzwerk", "Network"), t("Laufzeit", "Uptime")];
    karte.description = ["RAM", "CPU", ...module].join(", ");
  });
}
