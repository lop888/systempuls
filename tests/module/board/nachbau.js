// Nachgestelltes Home Assistant für test_board_browser.py: gerade so viel, wie das Board braucht.
window.warte = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * hass-Objekt aus Geräten und Werten [Gerät, Wert, Zustand, Einheit, Attribute]; Zustand null: Entität noch nicht da.
 * Mehrere Kerne heißen "cpu_auslastung_kern-0", "cpu_auslastung_kern-1" und so weiter.
 */
window.nachbau = (geraete, werte, mehr = {}) => {
  const [entities, states, devices] = [{}, {}, {}];
  for (const [id, g] of Object.entries(geraete)) {
    devices[id] = { via_device_id: id === "haupt" ? null : "haupt", ...g };
  }
  for (const [geraet, art, state, unit, mehr] of werte) {
    const entity_id = `sensor.${geraet}_${art}`;
    entities[entity_id] = { entity_id, platform: "systempuls", translation_key: art.replace(/-\d+$/, ""), device_id: geraet };
    // Solange ein Wert fehlt, lässt Home Assistant auch seine Attribute weg
    const attributes = { friendly_name: art, ...(unit && { unit_of_measurement: unit }), ...(state !== "unavailable" && mehr) };
    if (state !== null) states[entity_id] = { entity_id, state: String(state), attributes };
  }
  const zahl = (x) => x.toLocaleString("de", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return {
    entities,
    devices,
    states,
    language: "de",
    locale: { language: "de", number_format: "language" },
    connected: true,
    formatEntityState: (s) =>
      Number.isNaN(Number(s.state))
        ? s.state
        : `${zahl(Number(s.state))} ${s.attributes.unit_of_measurement || ""}`.trim(),
    ...mehr,
  };
};

/** Ein Board mit diesem Design auf die leere Seite setzen und warten, bis es steht. */
window.baue = async (design, hass) => {
  document.body.replaceChildren();
  const el = document.createElement("systempuls-ansicht");
  el.style.cssText = "display:block;width:1100px";
  document.body.append(el);
  el.design = design;
  el.hass = hass;
  const fertig = () => el._gebaut || el.shadowRoot.querySelector("p[style]");
  for (let i = 0; i < 300 && !fertig(); i++) await warte(10);
  await setzen(el);
  return el;
};

/** Kurz warten und die Uhr des Boards einmal ticken lassen; vorher hat die Kurve noch keinen Messwert. */
window.setzen = async (el) => {
  await warte(60);
  el._aktualisieren();
};

/** Sichtbarer Text; auf der Abfahrtstafel das, was die Klappen am Ende zeigen. */
window.texte = (el) => {
  const erg = [];
  const lies = (n) => {
    for (const x of n.childNodes) {
      if (x.nodeType === 3) erg.push(x.textContent.trim());
      if (x.nodeType !== 1 || x.localName === "style" || x.hasAttribute("hidden")) continue;
      if (x.classList.contains("messen")) continue;
      if (el.design === "tafel" && x.classList.contains("feld")) {
        erg.push([...x.querySelectorAll("b")].map((b) => b.ziel ?? " ").join("").trim());
      } else lies(x);
    }
  };
  lies(el.shadowRoot);
  return erg.filter(Boolean);
};

/**
 * Terminal mit einer Stunde Verlauf. Home Assistant war von vor 30 bis vor 20 Minuten aus,
 * das Board blieb dabei offen. Gibt die unterste Zeile der Kurve vorher und nachher zurück.
 */
window.ausfallInDerKurve = async (geraete, werte) => {
  const jetzt = Date.now();
  let aus = null;
  let abfragen = 0;
  const callWS = async (frage) => {
    abfragen++;
    const erg = [];
    for (let min = 60; min > 0; min -= 0.5) {
      if (!aus || min > aus[0] || min <= aus[1]) erg.push({ lu: jetzt / 1000 - min * 60, s: "50" });
    }
    return { [frage.entity_ids[0]]: erg };
  };
  const register = nachbau(geraete, werte, { callWS });
  const seit = (minuten, connected) => {
    const start = new Date(jetzt - minuten * 60e3).toISOString();
    const neu = werte.map((w) => (w[1] === "laufzeit_ha_start" ? [w[0], w[1], start] : w));
    return { ...register, connected, states: nachbau(geraete, neu).states };
  };
  const el = await baue("terminal", seit(300, true));
  const kurve = () => {
    const zeilen = el.shadowRoot.querySelector("pre:not(.messen)").textContent.split("\n");
    return zeilen[zeilen.findIndex((z) => z.includes("CPU-LAST")) + 5].slice(6);
  };
  const vorher = kurve();
  aus = [30, 20];
  el.hass = seit(300, false);
  el.hass = seit(20, true);
  await warte(120);
  return { vorher, nachher: kurve(), abfragen };
};
