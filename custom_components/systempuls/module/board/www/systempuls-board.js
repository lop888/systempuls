/**
 * Systempuls-Board: Seite in der Seitenleiste und Karte für eigene Dashboards.
 *
 * Diese Datei holt die Werte aus Home Assistant und gibt sie an eines der Designs
 * in designs/ weiter. Geladen wird nur das gewählte Design, nichts kommt von außen.
 *
 * Texte stehen als t("Deutsch", "English") im Code. Alle anderen Sprachen liegen in
 * sprachen/ und haben den englischen Text als Schlüssel; was dort fehlt, bleibt englisch.
 *
 * Ein eigenes Design: Datei in designs/ anlegen und den Namen unten in DESIGNS und einen
 * Ordner höher in modul.py (DESIGNS), modul.json und texte.json eintragen. Sie exportiert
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
  bit: 2 ** -33, kbit: 1e3 / 2 ** 33, Mbit: 1e6 / 2 ** 33, Gbit: 1e9 / 2 ** 33,
  B: 2 ** -30, kB: 1e3 / 2 ** 30, MB: 1e6 / 2 ** 30, GB: 1e9 / 2 ** 30, TB: 1e12 / 2 ** 30, PB: 1e15 / 2 ** 30,
  KiB: 2 ** -20, MiB: 2 ** -10, GiB: 1, TiB: 1024, PiB: 2 ** 20,
};
const STUNDEN = { ms: 1 / 36e5, s: 1 / 3600, min: 1 / 60, h: 1, d: 24, w: 168 };
// Skalen und Grenzen gelten in °C. In den USA zeigt Home Assistant °F, das wären sonst lauter Hitzealarme
const CELSIUS = { "°F": (v) => (v - 32) / 1.8, K: (v) => v - 273.15 };
const VON_CELSIUS = { "°F": (v) => v * 1.8 + 32, K: (v) => v + 273.15 };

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

/** Sprache für Wörter, die der Browser schreibt ("3 Tage", "Mittwoch"): Sie sollen zu den Texten daneben passen. */
function wortsprache(hass) {
  const [code, texte] = [sprachcode(hass), sprache(hass)];
  return code.split("-")[0] === texte.split("-")[0] ? code : texte;
}

/** Uhrzeit mit AM und PM? Soll das die Sprache oder der Browser entscheiden, probiert es auch Home Assistant so aus. */
function mitAmPm(hass) {
  const wahl = hass.locale?.time_format;
  if (wahl === "12" || wahl === "24") return wahl === "12";
  return new Date(2023, 0, 1, 22).toLocaleString(wahl === "system" ? undefined : sprachcode(hass)).includes("10");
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
  // Solange Home Assistant hochfährt, fehlen die Entitäten ganz: genauso behandeln wie "nicht verfügbar"
  const s = hass.states[eintrag.entity_id] ?? { state: "unavailable", attributes: {} };
  const ok = !hass.getrennt && s.state !== "unavailable" && s.state !== "unknown";
  const einheit = s.attributes.unit_of_measurement || "";
  const text = ok ? hass.formatEntityState(s) : "–";
  const ohneEinheit = einheit && text.endsWith(einheit) ? text.slice(0, -einheit.length).trim() : text;
  const n = Number(s.state);
  return {
    id: eintrag.entity_id,
    ok,
    v: !ok ? null : Number.isNaN(n) ? s.state : CELSIUS[einheit]?.(n) ?? n,
    text,
    zahl: ohneEinheit,
    einheit,
    name: s.attributes.friendly_name || eintrag.entity_id,
    attr: s.attributes,
  };
}

// Kennungen wie "hwmon:coretemp:Package id 0". Welche davon die CPU sind, muss zu CPU_FUEHLER im Modul temperatur passen
const FUEHLER = [
  [/Package|Tctl|Tdie|x86_pkg|zenpower|cpu[-_ ]?thermal|soc|^thermal:cpu|k10temp:temp/i, () => "CPU"],
  [/Core \d+/, ([kern]) => kern],
  [/nvme/i, () => "NVMe"],
  [/drivetemp/i, () => "SATA"],
  [/acpitz/i, () => "Mainboard"],
];

/** "/config" statt "Datenträger /config", "CPU" statt "Temperatur coretemp · Package id 0". Eigene Namen bleiben. */
function titel(geraet, modul) {
  const text = geraet?.model || geraet?.name || "";
  const eigen = geraet?.name_by_user;
  // "Server Netzwerk eno1" ist nur ein anderer Vorsatz, "Internet (eno1)" ein eigener Name
  if (eigen && !(text && eigen.endsWith(text))) return eigen;
  // Woran das Modul hängt: "/config", "enp1s0" oder "hwmon:coretemp:Package id 0"
  const kennung = geraet?.hw_version || "";
  const fuehler = modul === "temperatur" && kennung.split("@")[0];
  const teil = fuehler ? fuehler.replace(/^[^:]*:/, "").replace(":", " · ") : kennung;
  const ab = teil ? text.lastIndexOf(` ${teil}`) + 1 : 0;
  // Dahinter steht höchstens noch das Gerät, etwa "(01:00.0)". Alles andere ist ein eigener Titel des Moduls
  if (!ab || !/^( \(.*\))?$/.test(text.slice(ab + teil.length))) return text;
  for (const [muster, name] of fuehler ? FUEHLER : []) {
    const fund = muster.exec(fuehler);
    if (fund) return name(fund);
  }
  return text.slice(ab);
}

// Ein Modul kommt nur aufs Board, wenn mindestens einer dieser Werte angehakt ist
const WICHTIG = {
  ram: ["belegt_prozent", "belegt", "verfuegbar_prozent", "verfuegbar"],
  temperatur: ["aktuell", "max_7_tage"],
  datentraeger: ["belegt_prozent", "belegt", "frei_prozent", "frei"],
  netzwerk: ["empfangen", "senden", "empfangen_prozent", "senden_prozent", "empfangen_gesamt", "gesendet_gesamt"],
};
const zeigbar = (modul, o) => WICHTIG[modul].some((art) => o[art]);

/** Das Wichtigste nach vorn: CPU-Fühler, Systemplatte, echter Netzwerkanschluss. Umbenennen ändert daran nichts. */
function rang(modul, kennung) {
  // Einzelne Kerne und Chiplets der CPU kommen nach ihr, aber vor allem anderen
  if (modul === "temperatur") return FUEHLER[0][0].test(kennung.split("@")[0]) ? 0 : /:(coretemp|k10temp):/.test(kennung) ? 0.5 : 1;
  if (modul === "datentraeger") return ["/config", "/data", "/"].includes(kennung) ? 0 : 1;
  return /^(en|eth|wl)[^.]*$/.test(kennung) ? 0 : 1; // mit Punkt ist es ein VLAN auf einem davon
}

/** Gleiche Kurznamen bekommen einen Zusatz: "NVMe 01:00.0" und "NVMe 04:00.0", "SATA 1" und "SATA 2", "CPU 0" und "CPU 1". */
function unterscheiden(alle) {
  for (const name of new Set(alle.map((f) => f.name))) {
    const gleich = alle.filter((f) => f.name === name);
    if (gleich.length < 2) continue;
    // Das Gerät steht im Titel, "nvme · Composite (01:00.0)", und in der Kennung. Fehlt es, zählt der Messkanal
    const geraete = gleich.map((f) => (name !== f.titel && /\(([^()]+)\)$/.exec(f.titel)?.[1]) || f.kennung.split("@")[1]?.replace(/^0000:/, ""));
    const kanaele = gleich.map((f) => f.kennung.split("@")[0].split(":").pop().replace("Package id ", ""));
    // "00:17.0-ata-2" ist der zweite Anschluss eines SATA-Controllers. Welcher das ist, zählt nur, wenn es mehrere gibt
    const ata = geraete.map((g) => /^(.+)-ata-(.+)$/.exec(g));
    const mehrere = new Set(ata.filter(Boolean).map(([, controller]) => controller)).size > 1;
    const orte = geraete.map((g, i) => (ata[i] ? (mehrere ? `${ata[i][1]}-` : "") + ata[i][2] : g));
    let zusatz = orte.map((ort, i) => ort || kanaele[i]);
    if (new Set(zusatz).size < zusatz.length) zusatz = orte.map((ort, i) => [ort, kanaele[i]].filter(Boolean).join(" "));
    gleich.forEach((f, i) => (f.name = `${name} ${zusatz[i]}`));
  }
}

/** Zahl in Mbit/s bzw. GiB, egal welche Einheit jemand in HA eingestellt hat. */
const mbit = (w) => (w?.ok && w.einheit !== "%" ? w.v * (MBIT[w.einheit] ?? 1) : null);
const gib = (w) => (w?.ok ? w.v * (GIB[w.einheit] ?? 1) : null);

/** Belegter Anteil in Prozent, auch wenn nur eine Menge angehakt ist. null: Er lässt sich nicht sagen. */
const anteil = (o) => (o.belegt_prozent ? o.belegt_prozent.v : o.anteil) ?? null;

/** Prozentwert, den es nicht als Entität gibt oder der dort gerade fehlt. Antippen öffnet die Quelle. */
function errechnet(hass, quelle, v) {
  const text = prozent(hass, v, 1);
  return { ...quelle, ok: v != null, v, einheit: "%", text, zahl: text.replace(/\s?%$/, "") };
}

/**
 * Prozentwerte, die nicht angehakt sind oder gerade keinen Messwert haben, aus den übrigen Werten bilden. rest:
 * "verfuegbar" oder "frei". Für den belegten Anteil gilt das Erste, was gerade gemessen ist: "Belegt Prozent", sein
 * Gegenstück, das Attribut einer Menge, die Mengen selbst. Das Attribut könnte älter sein als ein eigener Prozentwert,
 * deshalb geht der vor. Hat die Menge keinen Messwert, zählt auch ihr Attribut nicht.
 */
function ergaenzen(hass, o, rest) {
  const andere = `${rest}_prozent`;
  let quelle = o.belegt_prozent || o[andere] || o.belegt || o[rest];
  if (!quelle) return;
  if (!o.belegt_prozent?.ok) {
    const [belegt, uebrig, gesamt] = [gib(o.belegt), gib(o[rest]), gib(o.gesamt)];
    const genau = [o.belegt, o[rest]].find((w) => w?.ok && w.attr.belegt_prozent != null);
    // Nur beim RAM folgt der Anteil auch aus "gesamt": Laufwerke halten einen Teil zurück, dort wären 83 von 100 GiB
    // nicht 83 %, sondern zum Beispiel 87,4 %
    const ganzes = rest === "verfuegbar" ? gesamt : null;
    let v = null;
    if (o[andere]?.ok) [quelle, v] = [o[andere], 100 - o[andere].v];
    else if (genau) [quelle, v] = [genau, genau.attr.belegt_prozent];
    else if (belegt != null && uebrig != null && belegt + uebrig > 0) [quelle, v] = [o.belegt, (belegt / (belegt + uebrig)) * 100];
    else if (ganzes && belegt != null) [quelle, v] = [o.belegt, (belegt / ganzes) * 100];
    else if (ganzes && uebrig != null) [quelle, v] = [o[rest], ((ganzes - uebrig) / ganzes) * 100];
    // Eine Menge allein bleibt als Menge stehen. Ihr Anteil bestimmt dann nur Balken, Farbe und Meldung
    const mehrere = o.belegt_prozent || o[andere] || [o.belegt, o[rest], o.gesamt].filter(Boolean).length > 1;
    if (mehrere && (v != null || !quelle.ok)) o.belegt_prozent = errechnet(hass, quelle, v);
    else o.anteil = v;
  }
  // Beide zusammen sind immer 100 %, also folgt daraus auch das Gegenstück
  const voll = o.belegt_prozent;
  if (voll && (!o[andere] || (voll.ok && !o[andere].ok))) o[andere] = errechnet(hass, voll, voll.ok ? 100 - voll.v : null);
}

/** Direkt nach dem Öffnen der Seite hat Home Assistant die Listen der Entitäten und Geräte noch nicht. */
const listenDa = (hass) => Boolean(hass.entities && hass.devices);

/**
 * Alles, wovon der Aufbau eines Designs abhängt. hass.entities und hass.devices sind schon dann neu, wenn irgendwo in
 * Home Assistant etwas umbenannt wird; deswegen soll das Board nicht von vorn anfangen.
 */
const abdruck = (hass) =>
  listenDa(hass) &&
  JSON.stringify(
    Object.values(hass.entities).filter((e) => e.platform === "systempuls").map((e) => {
      const geraet = hass.devices[e.device_id];
      const haupt = hass.devices[geraet?.via_device_id];
      return [
        e.entity_id, e.translation_key, e.hidden, e.display_precision, e.device_id,
        geraet?.name_by_user, geraet?.name, geraet?.model, geraet?.hw_version, haupt?.name_by_user, haupt?.name,
      ];
    }),
  );

const stufe = (modul, v) => (v == null ? 0 : v >= GRENZEN[modul][1] ? 2 : v >= GRENZEN[modul][0] ? 1 : 0);

const REIHENFOLGE = ["cpu", "ram", "temperatur", "datentraeger", "netzwerk", "laufzeit"];
// Gemerkt statt gemessen: steht auch dann noch da, wenn das Modul nichts mehr liefert
const GEMERKT = ["max_7_tage", "min_7_tage", "unsauber_beendet"];

function lies(hass) {
  const d = {
    name: "", cpu: {}, ram: {}, laufzeit: {}, temperatur: [], datentraeger: [], netzwerk: [],
    alle: [], meldungen: [], stumm: [], offen: [], ids: [],
  };
  const t = (...x) => uebersetze(hass, ...x);
  const je = new Map();
  const module = new Map(); // jedes eingerichtete Modul mit seinen Werten, auch wenn das Board davon nichts zeigt
  const alle = Object.values(hass.entities || {}).filter((e) => e.platform === "systempuls" && e.translation_key);
  d.ids = alle.map((e) => e.entity_id);
  const eintraege = alle.filter((e) => !e.hidden)
    .sort((a, b) => a.entity_id.localeCompare(b.entity_id, undefined, { numeric: true }));
  for (const e of eintraege) {
    const [, modul, art] = /^([a-z]+)_(.+)$/.exec(e.translation_key) || [];
    if (!(modul in d)) continue;
    const w = wert(hass, e);
    const geraet = hass.devices?.[e.device_id];
    let ziel = d[modul];
    if (Array.isArray(ziel)) {
      ziel = je.get(e.device_id);
      if (!ziel) {
        ziel = { name: titel(geraet, modul), titel: geraet?.model || "", kennung: geraet?.hw_version || "" };
        je.set(e.device_id, ziel);
        d[modul].push(ziel);
      }
    }
    w.modul = modul;
    w.art = art;
    if (art === "auslastung_kern") {
      // Die Nummer steht im Namen. Einzelne Kerne können ausgeblendet, Entitäts-IDs umbenannt sein
      w.nr = Number((e.name || w.name).match(/\d+/g)?.at(-1) ?? NaN);
      (ziel.kerne_einzeln ??= []).push(w);
    } else ziel[art] = w;
    if (!module.has(ziel)) module.set(ziel, []);
    module.get(ziel).push(w);
    d.alle.push(w);
    const haupt = hass.devices?.[geraet?.via_device_id];
    if (haupt) d.name = haupt.name_by_user || haupt.name;
  }
  const kerne = d.cpu.kerne_einzeln;
  // Eigene Namen ohne oder mit doppelter Nummer: einfach durchzählen
  if (kerne && new Set(kerne.map((k) => k.nr).filter((nr) => nr >= 0)).size === kerne.length) kerne.sort((a, b) => a.nr - b.nr);
  else kerne?.forEach((k, i) => (k.nr = i));
  // "Frei" ist beim RAM fast immer wenig, weil Linux den Rest als Cache nutzt. Hier zählt "verfügbar"
  delete d.ram.frei;
  delete d.ram.frei_prozent;
  if (!zeigbar("ram", d.ram)) d.ram = {};
  ergaenzen(hass, d.ram, "verfuegbar");
  for (const p of d.datentraeger) ergaenzen(hass, p, "frei");
  // Nur die einzelnen Kerne angehakt: Ihr Durchschnitt ist die Last der CPU, auch ausgeblendete zählen dafür mit.
  // Antippen kann man die Kerne selbst
  const gibt = (key) => alle.filter((e) => e.translation_key === key);
  if (kerne && !gibt("cpu_auslastung").length) {
    const da = gibt("cpu_auslastung_kern").map((e) => wert(hass, e)).filter((k) => k.ok);
    const v = da.length ? da.reduce((summe, k) => summe + k.v, 0) / da.length : null;
    d.cpu.auslastung = { ...errechnet(hass, kerne[0], v), id: undefined };
    // Gehört damit zum Modul: Solange ein Kern misst, auch ein ausgeblendeter, heißt es nicht "kein Signal"
    module.get(d.cpu).push(d.cpu.auslastung);
  }
  for (const m of ["temperatur", "datentraeger", "netzwerk"]) {
    d[m] = d[m].filter((o) => zeigbar(m, o)).sort((a, b) => rang(m, a.kennung) - rang(m, b.kennung));
  }
  // Als Empfangen und Senden steht die Rate da oder, wenn nur der angehakt ist, ihr Anteil am Link
  for (const n of d.netzwerk) Object.assign(n, { rein: n.empfangen || n.empfangen_prozent, raus: n.senden || n.senden_prozent });
  unterscheiden(d.temperatur);
  // Einige Designs lassen bei Min und Max die Einheit weg. Das geht nur, wenn alle drei dieselbe haben
  for (const f of d.temperatur) {
    const grade = [f.aktuell, f.min_7_tage, f.max_7_tage].filter(Boolean);
    if (new Set(grade.map((w) => w.einheit)).size > 1) for (const w of grade) w.zahl = w.text;
  }
  d.leer = ![d.cpu, d.ram, d.laufzeit, d.temperatur, d.datentraeger, d.netzwerk].some((o) => Object.keys(o).length);

  const melde = (modul, name, v, w) => {
    const s = stufe(modul, v);
    if (s) d.meldungen.push({ modul, stufe: s, name, text: w?.text ?? "", id: w?.id });
  };
  /** Gemeldet wird immer der Anteil, denn um ihn geht es. "12 GiB" allein sagt nicht, ob das wenig ist. */
  const voll = (o, rest) => o.belegt_prozent || errechnet(hass, o.belegt || o[rest], anteil(o));
  melde("cpu", t("CPU-Last", "CPU load"), d.cpu.auslastung?.v, d.cpu.auslastung);
  melde("ram", "RAM", anteil(d.ram), voll(d.ram, "verfuegbar"));
  for (const f of d.temperatur) melde("temperatur", `${t("Temperatur", "Temperature")} ${f.name}`, f.aktuell?.v, f.aktuell);
  for (const p of d.datentraeger) melde("datentraeger", p.name, anteil(p), voll(p, "frei"));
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
  // Ohne Messwert ist nichts "im normalen Bereich"
  const still = [...module].filter(([, werte]) => {
    const gemessen = werte.filter((w) => !GEMERKT.includes(w.art));
    return (gemessen.length ? gemessen : werte).every((w) => !w.ok);
  });
  const platz = ([o, [{ modul }]]) => REIHENFOLGE.indexOf(modul) * 2 + rang(modul, o.kennung);
  const einzeln = { cpu: "CPU", ram: "RAM", laufzeit: t("Laufzeit", "Uptime") };
  d.stumm = still.sort((a, b) => platz(a) - platz(b)).map(([o, [{ modul }]]) =>
    modul === "temperatur" ? `${t("Temperatur", "Temperature")} ${o.name}` : einzeln[modul] ?? o.name);
  if ([...module.values()].flat().every((w) => !w.ok)) d.stumm = [d.name || "Home Assistant"];
  // Mengen ohne Anteil: Hier gibt es weder Alarm noch Entwarnung
  d.offen = [["RAM", d.ram], ...d.datentraeger.map((p) => [p.name, p])]
    .filter(([, o]) => anteil(o) == null && Object.values(o).some((w) => w?.ok)).map(([name]) => name);
  return d;
}

// --- Ansicht: ein Design mit Werten ----------------------------------------

const geladen = new Map();
const schriftenDa = new Map(); // Datei -> FontFace

function lade(id) {
  if (!geladen.has(id)) {
    const design = globalThis.SYSTEMPULS_DESIGNS?.[id] ?? import(adresse(`designs/${id}.js`));
    geladen.set(id, design);
    Promise.resolve(design).catch(() => geladen.delete(id)); // beim nächsten Aufbau noch einmal versuchen
  }
  return geladen.get(id);
}

// Weitere lateinische und kyrillische Buchstaben; die lädt der Browser erst, wenn ein Text sie braucht
const ZEICHEN = {
  ext: "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+1E00-1E9F,U+1EF2-1EFF",
  kyr: "U+0301,U+0400-045F,U+0490-0491,U+2116",
};

function schriftenLaden(liste = []) {
  for (const [name, grund, eigenschaften, mehr] of liste) {
    for (const teil of ["", ...(mehr?.split(" ") ?? [])]) {
      const datei = teil ? grund.replace(".", `-${teil}.`) : grund;
      const alt = schriftenDa.get(datei);
      if (alt && alt.status !== "error") continue;
      if (alt) document.fonts.delete(alt); // ließ sich nicht laden, etwa ohne Netz: noch einmal versuchen
      const quelle = globalThis.SYSTEMPULS_SCHRIFTEN?.[datei] ?? adresse(`schriften/${datei}`);
      // Schriften gelten nur für das ganze Dokument, nicht im Shadow DOM
      const schrift = new FontFace(name, `url("${quelle}")`, { display: "swap", ...eigenschaften, ...(teil && { unicodeRange: ZEICHEN[teil] }) });
      schriftenDa.set(datei, schrift);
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
const GEDULD = 5e3; // ms; so lange dürfen die letzten Werte ohne Verbindung noch stehen bleiben
const PAUSE = 1e4; // ms; war das Board länger nicht auf der Seite, fehlen der Kurve Messwerte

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
    if (!alt) this._getrennt = hass.connected === false; // hat noch nie etwas gezeigt, worauf man warten könnte
    this._verbindung();
    // hass wird bei jeder Änderung in ganz Home Assistant neu gesetzt
    let andere = !alt || alt.locale !== hass.locale;
    if (!alt || alt.entities !== hass.entities || alt.devices !== hass.devices) {
      const neu = abdruck(hass);
      andere ||= neu !== this._abdruck;
      this._abdruck = neu;
    }
    // Schlief das Gerät oder fehlte das WLAN, fehlt der Kurve dieses Stück: neu holen statt gerade durchziehen
    andere ||= alt.connected === false && hass.connected;
    // Einheit in Home Assistant umgestellt: Einige Designs schreiben sie nur beim Aufbau hin
    const einheit = (h, id) => h.states[id]?.attributes.unit_of_measurement;
    andere ||= this._ids?.some((id) => alt.states[id] !== hass.states[id] && einheit(alt, id) !== einheit(hass, id));
    if (andere || this._ids?.some((id) => !alt.states[id] !== !hass.states[id])) {
      this._neu = null; // passt nicht mehr zu den neuen Werten
      this._bauen();
    } else if (alt.formatEntityState !== hass.formatEntityState || this._ids?.some((id) => alt.states[id] !== hass.states[id])) {
      // Neue Werte, oder Home Assistant hat die Schreibweise nachgeliefert (Einheiten, Komma, "OK" statt "off")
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
    this._schalter = () => {
      this._verbindung();
      this._schalten();
    };
    document.addEventListener("visibilitychange", this._schalter);
    RUHIG.addEventListener("change", this._schalter);
    // Uhr und Laufzeiten. Gerade getrennt bleibt alles stehen, sonst liefe die Kurve mit dem letzten Wert weiter
    const lebt = () => !document.hidden && (this._getrennt || this._hass?.connected !== false);
    this._uhr = setInterval(() => {
      if (!lebt()) return;
      schriftenLaden(this._schriften);
      this._aktualisieren();
    }, 30000);
    this._verbindung();
    // Wechselt man im Dashboard die Ansicht und kommt zurück, ist es noch dasselbe Element. Der Kurve fehlt dann ein Stück
    if (this._hass && (!this._gebaut || Date.now() - this._weg > PAUSE)) this._bauen();
  }

  disconnectedCallback() {
    this._beobachter.disconnect();
    document.removeEventListener("visibilitychange", this._schalter);
    RUHIG.removeEventListener("change", this._schalter);
    clearInterval(this._uhr);
    this._weg = Date.now();
    this._sichtbar = false;
    this._schalter();
  }

  /**
   * Ist Home Assistant abgestürzt oder nicht mehr zu erreichen, gilt nach ein paar Sekunden kein Wert mehr. Ein kurzer
   * Aussetzer und das Aufwachen des Tablets sollen dagegen nicht jedes Mal alles leeren.
   */
  _verbindung() {
    const weg = this._hass?.connected === false;
    this._getrennt = weg && this._getrennt;
    if (weg && !this._getrennt && !document.hidden && this.isConnected) {
      this._frist ??= setTimeout(() => {
        this._frist = null;
        this._getrennt = true;
        this._aktualisieren();
      }, GEDULD);
    } else {
      clearTimeout(this._frist);
      this._frist = null;
    }
  }

  _lies() {
    return lies(this._getrennt ? { ...this._hass, getrennt: true } : this._hass);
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
    if (!listenDa(this._hass)) return; // sonst hieße es so lange, es sei noch kein Modul da
    const id = this._design;
    const lauf = (this._baulauf = {});
    let design;
    try {
      [design] = await Promise.all([lade(id), woerterbuch(this._hass)]);
    } catch (fehler) {
      console.error("Systempuls: Design nicht geladen", id, fehler);
      if (lauf !== this._baulauf) return; // inzwischen anderes Design gewählt, das bleibt stehen
      this._hinweis("Design konnte nicht geladen werden. Bitte die Seite neu laden.", "The design could not be loaded. Please reload the page.");
      return;
    }
    if (lauf !== this._baulauf || !this._hass) return; // inzwischen anderes Design gewählt
    schriftenLaden((this._schriften = design.schriften));
    const d = this._lies();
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
    // Hat die Karte im Dashboard eine feste Höhe, füllt das Board sie aus. Passt es nicht hinein, lässt es sich scrollen.
    // Alle Sprachen des Boards laufen von links nach rechts, auch wenn Home Assistant auf Hebräisch eingestellt ist
    stil.textContent = `:host{display:block;height:100%;container-type:inline-size;overflow-x:hidden;overflow-y:auto;scrollbar-width:thin;
      direction:ltr;border-radius:var(--sp-rundung,var(--ha-card-border-radius,12px))}
      *{box-sizing:border-box;margin:0}[hidden]{display:none!important}
      .board{min-height:var(--sp-hoehe,100%);-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums}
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
    this._neu = null;
    this._takte = [];
    this._schalten();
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
    const stelle = this.shadowRoot.activeElement?.dataset.id;
    const werte = (this._werte = d || this._lies());
    this._neu(werte);
    for (const el of this._el.querySelectorAll("[data-w]")) this._fuellen(el);
    // Hat das Design die Stelle neu gebaut, an der man mit der Tastatur war, geht es dort weiter
    if (stelle && !this.shadowRoot.activeElement) this._el.querySelector(`[data-id="${CSS.escape(stelle)}"]`)?.focus({ preventScroll: true });
    // Vorlesehilfen sollen nicht nur den Namen nennen, sondern auch den Wert
    const texte = new Map(werte.alle.map((w) => [w.id, `${w.name}: ${w.text}`]));
    for (const el of this._el.querySelectorAll("[data-id]")) {
      const text = texte.get(el.dataset.id);
      if (text && el.getAttribute("aria-label") !== text) el.setAttribute("aria-label", text);
    }
    if (RUHIG.matches) for (const takt of this._takte) takt(0, 0);
  }

  _api() {
    const hass = () => this._hass;
    const t = (...x) => uebersetze(hass(), ...x);
    const code = wortsprache(hass());
    const einheit = (v, unit, unitDisplay) => new Intl.NumberFormat(code, { style: "unit", unit, unitDisplay }).format(v);
    // Uhrzeiten wie im Benutzerprofil: 12 oder 24 Stunden, Zeitzone des Geräts oder die von Home Assistant
    const hourCycle = mitAmPm(hass()) ? "h12" : "h23";
    const zeitzone = () => (hass().locale?.time_zone === "server" ? hass().config?.time_zone : undefined);
    const datum = (w, angaben) => {
      const zeit = typeof w === "object" ? w?.v : w;
      return zeit == null ? "–" : new Date(zeit).toLocaleString(code, { hourCycle, timeZone: zeitzone(), ...angaben });
    };
    const h = element(null);
    // Georgisch kennt im Alltag keine Großbuchstaben, vielen Schriften fehlen sie
    const grossschreiben = (text) => (/^ka/.test(code) ? text : text.toLocaleUpperCase(code));
    /** Was nichts mehr liefert oder sich nicht beurteilen lässt: "Laufzeit: kein Signal, /data: – %". */
    const luecken = (d) => [
      d.stumm.length && `${d.stumm.join(", ")}: ${t("kein Signal", "no signal")}`, d.offen.length && `${d.offen.join(", ")}: – %`,
    ].filter(Boolean).join(", ");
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
      luecken,
      /** Satz zur Lage: Meldungen und Ausfälle, sonst der Text für "alles in Ordnung". */
      lage: (d, gut) => [...d.meldungen.map((m) => `${m.name} ${m.text}`.trim()), luecken(d)].filter(Boolean).join(", ") || gut,
      anteil,
      /** Eine Stelle auf einer Skala in °C, beschriftet in der Einheit des Werts daneben: 50 oder 122. */
      grad: (v, w) => Math.round(VON_CELSIUS[w?.einheit]?.(v) ?? v),
      /** Kürzester Rest eines Pfads, den kein anderes Laufwerk hat: "backup" oder "media/backup". Eigene Namen bleiben. */
      ordner: (d, name) => {
        const teile = name.startsWith("/") ? name.split("/") : [];
        const andere = d.datentraeger.map((p) => p.name).filter((x) => x !== name);
        for (let n = 1; n < teile.length; n++) {
          const ende = teile.slice(-n).join("/");
          if (ende && !andere.some((x) => `/${x}`.endsWith(`/${ende}`))) return ende;
        }
        return name;
      },
      /** Name in höchstens so vielen Zeichen. Fingen danach zwei gleich an, fehlt statt des Endes die Mitte: "enx0…4c680001". */
      kuerzen: (name, platz, alle = []) => {
        const z = [...name];
        const vorn = (x) => [...x].slice(0, platz).join("");
        if (z.length <= platz || alle.every((x) => x === name || vorn(x) !== vorn(name))) return vorn(name);
        return [...z.slice(0, 4), "…", ...z.slice(5 - platz)].join("");
      },
      mbit,
      gib,
      /** Wie viel fließt, nur für die Bewegung: Mbit/s, ein Anteil zählt wie an einem Gigabit-Anschluss. */
      fluss: (w) => (w?.ok && w.einheit === "%" ? w.v * 10 : mbit(w) ?? 0),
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
      /** Gibt es eine Laufzeit von "rechner" oder "ha"? Zählt auch, wenn sie gerade fehlt. */
      kennt: (d, wer) => d.laufzeit[`${wer}_start`] || d.laufzeit[`${wer}_laufzeit`],
      /**
       * Anschlüsse mit diesem Wert, die man zusammenzählen darf: Was über hassio, docker0 oder ein VLAN
       * läuft, steckt schon in der echten Netzwerkkarte.
       */
      leitungen: (d, art) => {
        const alle = d.netzwerk.filter((n) => n[art]);
        const echt = alle.filter((n) => !rang("netzwerk", n.kennung));
        return echt.length ? echt : alle;
      },
      /** Millisekunden seit dem Start von "rechner" oder "ha". */
      seit: (d, wer) => {
        const start = d.laufzeit[`${wer}_start`];
        // Geht die Uhr des Tablets nach, läge der Start sonst in der Zukunft
        if (start?.ok) return Math.max(0, Date.now() - Date.parse(start.v));
        const lauf = d.laufzeit[`${wer}_laufzeit`];
        const std = STUNDEN[lauf?.einheit] ?? 1;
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
       * n Mittelwerte zurück; null heißt: kein Messwert, die Stelle bleibt leer. haStart ist die
       * Entität "HA gestartet"; auch frühere Starts stehen in der Aufzeichnung.
       */
      verlauf: (w, haStart, fertig) => {
        let [punkte, starts] = [[], []];
        const stunde = 36e5;
        const start_time = new Date(Date.now() - stunde).toISOString();
        const entity_ids = [w.id, haStart?.id].filter(Boolean);
        const frage = { type: "history/history_during_period", start_time, entity_ids, minimal_response: true, no_attributes: true };
        Promise.resolve(hass().callWS?.(frage))
          .then((antwort) => {
            const alt = (antwort?.[w.id] || []).map((z) => [z.lu * 1000, z.s === "" || Number.isNaN(Number(z.s)) ? null : Number(z.s)]);
            punkte = [...alt, ...punkte];
            starts = (antwort?.[haStart?.id] || []).map((z) => Date.parse(z.s));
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
            // Solange Home Assistant aus war, gab es keine Messung: Der letzte Wert davor gilt noch eine Minute
            const an = [...starts, Date.parse(hass().states[haStart?.id]?.state)];
            punkte.forEach(([ab, v], i) => {
              if (v == null) return;
              let bis = punkte[i + 1]?.[0] ?? jetzt;
              if (an.some((start) => start - ab > 9e4 && bis >= start)) bis = ab + 6e4;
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
      datum,
      /** "19:58" oder "7:58 PM" */
      uhrzeit: (zeit = Date.now()) =>
        datum(zeit, { hour: hourCycle === "h12" ? "numeric" : "2-digit", minute: "2-digit" }).replace(/\s/g, " "),
      /** Der wievielte Tag des Jahres heute ist. */
      jahrestag: () => {
        const teile = new Intl.DateTimeFormat("en", { timeZone: zeitzone(), year: "numeric", month: "numeric", day: "numeric" }).formatToParts();
        const { year, month, day } = Object.fromEntries(teile.map((x) => [x.type, x.value]));
        return (Date.UTC(year, month - 1, day) - Date.UTC(year, 0, 0)) / 864e5;
      },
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
        :host{display:block;background:var(--primary-background-color);color:var(--primary-text-color)}
        header{position:sticky;top:var(--safe-area-inset-top,0px);z-index:2;display:flex;align-items:center;gap:12px;height:56px;padding:0 12px;
          box-sizing:border-box;border-bottom:var(--app-header-border-bottom,none);font:400 20px/1 var(--ha-font-family-body,Roboto,sans-serif);
          background:var(--app-header-background-color,var(--primary-color));color:var(--app-header-text-color,#fff)}
        :host([gescrollt]) header{box-shadow:var(--ha-box-shadow-s,0 2px 4px #0003)}
        /* Neben der Kerbe eines Handys: dieselbe Farbe, sonst scrollte dort der Inhalt durch */
        header::before{content:"";position:absolute;inset:calc(0px - var(--safe-area-inset-top,0px)) 0 100%;background:inherit}
        h1{flex:1;margin:0;font:inherit;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        button{display:none;width:40px;height:40px;border:0;padding:8px;background:none;color:inherit;cursor:pointer}
        :host([menue]) button{display:block}
        select{height:40px;max-width:55vw;padding:0 8px;border:1px solid currentColor;border-radius:8px;
          background:transparent;color:inherit;font:16px var(--ha-font-family-body,Roboto,sans-serif);cursor:pointer}
        option{color:#111;background:#fff}
        systempuls-ansicht{--sp-rundung:0;--sp-hoehe:calc(100dvh - 56px - var(--safe-area-inset-top,0px) - var(--safe-area-inset-bottom,0px))}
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

  connectedCallback() {
    this._scrollen = () => this.toggleAttribute("gescrollt", scrollY > 0);
    addEventListener("scroll", this._scrollen, { passive: true });
    this._scrollen();
  }

  disconnectedCallback() {
    removeEventListener("scroll", this._scrollen);
  }

  set panel(panel) {
    let design = panel.config?.design || "klar";
    // Home Assistant setzt das nach jedem Neustart erneut. Ein hier gewähltes Design bleibt dann stehen
    if (design === this._vorgabe) return;
    this._vorgabe = design;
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
    this._schmal = schmal;
    this._menueknopf();
  }

  /** Dieselben Regeln wie auf den Seiten von Home Assistant: Ohne sichtbare Seitenleiste braucht es den Knopf. */
  _menueknopf() {
    const hass = this._hass;
    const anders = hass?.kioskMode || hass?.auth?.external?.config?.hasSidebar;
    this.toggleAttribute("menue", !anders && (this._schmal || hass?.dockedSidebar === "always_hidden"));
  }

  set hass(hass) {
    this._hass = hass;
    this._menueknopf();
    if (this._sprache !== sprache(hass)) {
      this._sprache = sprache(hass);
      this.shadowRoot.querySelector("h1").textContent = "Systempuls";
      this.shadowRoot.querySelector("button").setAttribute("aria-label", hass.localize?.("ui.sidebar.sidebar_toggle") || "Menu");
      this._wahl.setAttribute("aria-label", "Design");
      woerterbuch(hass).then(() => {
        if (this._sprache !== sprache(hass)) return; // inzwischen wieder umgestellt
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
