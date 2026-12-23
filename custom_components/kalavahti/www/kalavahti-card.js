/*
 * Kalavahti card — bundled with the Kalavahti integration.
 * Installed and updated together with the integration; no separate resource.
 *
 *   type: custom:kalavahti-card
 *   entity: sensor.mokki_rauhoitetut_lajit_tanaan   # any Kalavahti sensor of the location
 *   title: Mökki          # optional, defaults to the location name
 *   show_sizes: true      # optional
 *   show_bite: true       # optional: bite index, 48 h forecast and solunar
 *   show_species: true    # optional: own index for kuha, hauki and ahven
 *   show_ice: true        # optional: measured ice thickness
 *   show_restrictions: true  # optional: restriction areas from kalastusrajoitus.fi
 *
 * "Minne tänään?" compares all fishing spots:
 *   type: custom:kalavahti-compare-card
 *   species: all          # optional: all, kuha, hauki or ahven
 *   title: Minne tänään?  # optional
 */
const CARD_VERSION = "1.4.0";

// Dates, times and numbers follow the user's Home Assistant settings
// (Profile > language, number, time and date format, time zone).
const formatter = (hass) => {
  const locale = hass.locale || {};
  const lang = locale.language || hass.language || "fi";
  const timeZone = locale.time_zone === "server" ? hass.config?.time_zone : undefined;
  const base = (setting) => (setting === "system" ? undefined : lang);
  const hour12 = { 12: true, 24: false }[locale.time_format];
  const numberLang = {
    comma_decimal: "en-US", decimal_comma: "de", space_comma: "fr", quote_decimal: "de-CH", system: undefined,
  };
  const numLang = locale.number_format in numberLang ? numberLang[locale.number_format] : lang;
  const dayKey = (d) => d.toLocaleDateString("en-CA", { timeZone });
  return {
    // Calendar date, e.g. "2027-05-31"; noon avoids any time zone shift.
    date(iso) {
      if (!iso) return "";
      const d = new Date(`${String(iso).slice(0, 10)}T12:00:00`);
      const opts = { day: "numeric", month: "numeric", year: "numeric" };
      const parts = new Intl.DateTimeFormat(base(locale.date_format), opts).formatToParts(d);
      const order = { DMY: ["day", "month", "year"], MDY: ["month", "day", "year"], YMD: ["year", "month", "day"] }[locale.date_format];
      if (!order) return parts.map((p) => p.value).join("");
      const get = (type) => parts.find((p) => p.type === type).value;
      const sep = parts.find((p) => p.type === "literal")?.value || ".";
      return order.map(get).join(sep);
    },
    time(iso) {
      if (!iso) return "";
      const opts = { hour: hour12 === true ? "numeric" : "2-digit", minute: "2-digit", timeZone };
      if (hour12 !== undefined) opts.hourCycle = hour12 ? "h12" : "h23";
      return new Date(iso).toLocaleTimeString(base(locale.time_format), opts);
    },
    // Date of a moment in the user's time zone, for comparing days.
    day: (iso) => dayKey(iso ? new Date(iso) : new Date()),
    moment(iso) {
      return `${this.date(this.day(iso))} ${this.time(iso)}`;
    },
    num(value) {
      const n = Number(value);
      if (value === null || value === undefined || value === "" || Number.isNaN(n)) return String(value ?? "");
      return n.toLocaleString(numLang, { maximumFractionDigits: 1, useGrouping: locale.number_format !== "none" });
    },
  };
};

const FACTORS = {
  pressure: "Ilmanpaineen muutos",
  solunar: "Kuu (solunar)",
  wind: "Tuuli",
  light: "Valo",
  water: "Veden lämpötila",
  air: "Ilman lämpötila",
};
const MODE_FACTORS = {
  open_water: ["pressure", "solunar", "wind", "light", "water"],
  ice: ["pressure", "solunar", "light", "air", "wind"],
};

const FORM_LABELS = {
  entity: "Kalapaikka (mikä tahansa paikan Kalavahti-sensori)",
  title: "Otsikko (oletuksena paikan nimi)",
  show_bite: "Näytä syönti-indeksi",
  show_species: "Näytä kuhan, hauen ja ahvenen indeksit",
  show_ice: "Näytä jäänpaksuus",
  show_restrictions: "Näytä rajoitusalueet",
  show_sizes: "Näytä alamitat",
};

const SPECIES_NAMES = { kuha: "Kuha", hauki: "Hauki", ahven: "Ahven" };
const RATING_WORDS = { poor: "Huono", fair: "Kohtalainen", good: "Hyvä", excellent: "Erinomainen" };

const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[c]);

const scoreColor = (v) => v >= 70 ? "var(--success-color, #2e7d32)" : v >= 50 ? "#7cb342"
  : v >= 30 ? "var(--warning-color, #f9a825)" : "var(--error-color, #c62828)";

const missing = (st) => !st || st.state === "unavailable" || st.state === "unknown";

// A location's sensors, found through the device they share.
const sensorsOf = (hass, deviceId) => {
  const out = { species: {} };
  const ids = [];
  for (const [id, ent] of Object.entries(hass.entities || {})) {
    if (ent.platform !== "kalavahti" || ent.device_id !== deviceId) continue;
    ids.push(id);
    const st = hass.states[id];
    if (!st) continue;
    // The key also works when the sensor is unavailable and has no attributes.
    const a = st.attributes;
    const key = ent.translation_key || "";
    if (id.startsWith("binary_sensor.")) out.restriction = st;
    else if (key === "bite_index" || "forecast" in a) out.bite = st;
    else if (key.startsWith("bite_index_")) out.species[key.slice("bite_index_".length)] = st;
    else if (key === "ice_thickness" || "weak_ice" in a) out.ice = st;
    else if (key === "water_temperature" || "station" in a) out.water = st;
    else if ("species" in a) out.protected = st;
    else if ("sizes" in a) out.sizes = st;
    else if (a.device_class === "date") out.next = st;
  }
  return { out, ids };
};

// Home Assistant sets hass on every state change in the whole system.
// Draw again only when something the card shows has changed.
const unchanged = (old, hass, ids) => old && old.entities === hass.entities && old.devices === hass.devices
  && old.locale === hass.locale && old.language === hass.language
  && ids.every((id) => old.states[id] === hass.states[id]);

// Home Assistant replaces window.customElements while it starts. This file can
// load before that, and a card defined too early is lost ("Custom element
// doesn't exist"). So wait until Home Assistant's own element is defined.
const defineCard = (name, cls, waited = 0) => {
  if (!window.customElements.get("home-assistant") && waited < 5000) {
    setTimeout(() => defineCard(name, cls, waited + 20), 20);
  } else if (!window.customElements.get(name)) {
    window.customElements.define(name, cls);
  }
};

class KalavahtiCard extends HTMLElement {
  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("Anna entity: jokin Kalavahdin sensori (esim. rauhoitetut lajit)");
    }
    this._config = { show_sizes: true, show_bite: true, show_species: true, show_ice: true, show_restrictions: true, ...config };
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("click", (ev) => {
        if (ev.target.closest?.(".bite")) this._toggle();
      });
      this.shadowRoot.addEventListener("keydown", (ev) => {
        if (!ev.target.closest?.(".bite") || !["Enter", " "].includes(ev.key)) return;
        ev.preventDefault();
        this._toggle();
      });
    }
    this._render();
  }

  _toggle() {
    this._open = !this._open;
    this._render();
    this.shadowRoot.querySelector(".bite")?.focus();
  }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    if (this._drawn && unchanged(old, hass, this._watched)) return;
    this._render();
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { filter: { integration: "kalavahti", domain: "sensor" } } } },
        { name: "title", selector: { text: {} } },
        { name: "show_bite", default: true, selector: { boolean: {} } },
        { name: "show_species", default: true, selector: { boolean: {} } },
        { name: "show_ice", default: true, selector: { boolean: {} } },
        { name: "show_restrictions", default: true, selector: { boolean: {} } },
        { name: "show_sizes", default: true, selector: { boolean: {} } },
      ],
      computeLabel: (field) => FORM_LABELS[field.name],
    };
  }

  static getStubConfig(hass) {
    const id = Object.keys(hass?.entities || {}).find(
      (e) => hass.entities[e].platform === "kalavahti" && e.startsWith("sensor."),
    );
    return { entity: id || "sensor.kalavahti" };
  }

  _siblings() {
    const deviceId = this._hass.entities?.[this._config.entity]?.device_id;
    const { out, ids } = sensorsOf(this._hass, deviceId);
    this._watched = [this._config.entity, ...ids];
    return { out, deviceId };
  }

  _esc(value) {
    return escapeHtml(value);
  }

  // "Why 72?": every factor with its reading, points and weight.
  _why(out, f) {
    const e = (v) => this._esc(v);
    const a = out.bite.attributes;
    const scores = a.scores || {};
    const weights = a.weights || {};
    const now = Date.now();
    const period = (a.solunar || []).find((p) => new Date(p.start) <= now && now <= new Date(p.end));
    const reading = {
      pressure: a.pressure_change_3h != null ? `${f.num(a.pressure_change_3h)} hPa/3 h` : "",
      solunar: period ? (period.kind === "major" ? "suuri jakso" : "pieni jakso") : "ei jaksoa nyt",
      wind: a.wind_speed != null ? `${f.num(a.wind_speed)} m/s` : "",
      light: "",
      water: a.water_temperature != null ? `${f.num(a.water_temperature)} °C` : "",
      air: a.air_temperature != null ? `${f.num(a.air_temperature)} °C` : "",
    };
    const rows = (MODE_FACTORS[a.mode] || MODE_FACTORS.open_water).map((key) => {
      if (scores[key] == null) {
        return `<li class="factor off"><span>${e(FACTORS[key])}</span><span>ei tietoa, ei mukana</span></li>`;
      }
      return `<li class="factor">
        <span>${e(FACTORS[key])}${reading[key] ? ` <small>${e(reading[key])}</small>` : ""}</span>
        <span><b>${e(scores[key])}</b>${weights[key] != null ? ` <small>paino ${e(weights[key])} %</small>` : ""}</span>
        <span class="bar"><i style="width:${Number(scores[key])}%;background:${scoreColor(scores[key])}"></i></span></li>`;
    }).join("");
    return `<div class="why"><b>Miksi ${e(out.bite.state)}?</b>
      <ul>${rows}</ul><div class="note">Indeksi on pisteiden (0–100) painotettu keskiarvo.</div></div>`;
  }

  _bite(out, f) {
    const e = (v) => this._esc(v);
    const st = out.bite;
    if (!st || st.state === "unavailable" || st.state === "unknown") {
      return `<div class="note">Syönti-indeksi ei ole saatavilla juuri nyt.</div>`;
    }
    const a = st.attributes;
    const color = scoreColor;
    const time = (iso) => f.time(iso);
    const value = Number(st.state);

    // 48 h forecast as bars
    const fc = a.forecast || [];
    const w = 288, h = 44, bw = w / Math.max(fc.length, 1);
    const bars = fc.map((p, i) => {
      const bh = Math.max(2, (p.index / 100) * h);
      return `<rect x="${(i * bw).toFixed(1)}" y="${(h - bh).toFixed(1)}" width="${(bw - 1).toFixed(1)}"
        height="${bh.toFixed(1)}" fill="${color(p.index)}"><title>${e(time(p.time))} ${e(p.index)}</title></rect>`;
    }).join("");
    const midnight = fc.findIndex((p, i) => i > 0 && f.day(p.time) !== f.day(fc[i - 1].time));
    const mark = midnight > 0 ? `<line x1="${midnight * bw}" x2="${midnight * bw}" y1="0" y2="${h}"
      stroke="var(--divider-color)" stroke-dasharray="2 2"/>` : "";

    const best = a.best_today_start
      ? `<div>⭐ Paras aika${f.day(a.best_today_start) !== f.day() ? " huomenna" : ""}: <b>${e(time(a.best_today_start))}</b> (${e(a.best_today_index)})</div>` : "";
    const next = (a.solunar || []).slice(0, 3).map((p) =>
      `<span class="chip ${p.kind}">${p.kind === "major" ? "🌕" : "🌙"} ${e(time(p.start))}–${e(time(p.end))}</span>`).join("");
    const water = out.water && !["unavailable", "unknown"].includes(out.water.state)
      ? ` · 💧 ${e(f.num(out.water.state))} °C` : "";
    const trend = a.pressure_change_3h != null
      ? ` · ${a.pressure_change_3h < 0 ? "↘" : a.pressure_change_3h > 0 ? "↗" : "→"} ${e(f.num(a.pressure_change_3h))} hPa/3 h` : "";
    const air = a.air_temperature != null ? ` · 🌡️ ${e(f.num(a.air_temperature))} °C` : "";
    const wind = a.wind_speed != null ? ` · 💨 ${e(f.num(a.wind_speed))} m/s` : "";

    return `
      <div class="bite" role="button" tabindex="0" aria-expanded="${this._open ? "true" : "false"}">
        <div class="gauge" style="--c:${color(value)};--v:${value}"><span>${e(value)}</span></div>
        <div>
          <div class="rating" style="color:${color(value)}">${e(RATING_WORDS[a.rating] || a.rating)}</div>
          <div class="meta">${a.mode === "ice" ? "Talvikalastus" : "Syönti-indeksi"}${trend}${wind}${a.mode === "ice" ? air : water}</div>
          ${best}
        </div>
        <span class="chev" aria-hidden="true">${this._open ? "▴" : "▾"}</span>
      </div>
      ${this._open ? this._why(out, f) : ""}
      <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" class="spark">${mark}${bars}</svg>
      <div class="chips">${next}</div>`;
  }

  _species(species, f) {
    const items = Object.keys(SPECIES_NAMES).filter((key) => !missing(species[key])).map((key) => {
      const st = species[key];
      const a = st.attributes;
      const tomorrow = f.day(a.best_today_start) !== f.day() ? "huomenna " : "";
      return `<div><span>${escapeHtml(SPECIES_NAMES[key])}</span>
        <b style="color:${scoreColor(Number(st.state))}">${escapeHtml(st.state)}</b>
        <small>${a.best_today_start ? `⭐ ${tomorrow}${escapeHtml(f.time(a.best_today_start))}` : ""}</small></div>`;
    }).join("");
    return items ? `<div class="fish">${items}</div>` : "";
  }

  // One reading from one hole: never shown without the warning.
  _ice(st, f) {
    if (st.state === "unavailable") return "";
    const e = (v) => this._esc(v);
    const a = st.attributes;
    const where = `${e(a.station)}, ${e(f.num(a.distance_km))} km päässä, mitattu ${e(f.date(a.measured))}`;
    const unit = a.unit_of_measurement || "cm";
    const what = a.weak_ice ? "Heikkoa jäätä: liian heikko mitattavaksi"
      : `Jäätä ${e(f.num(st.state))} ${e(unit)}${a.clear_ice_cm != null ? `, josta teräsjäätä ${e(f.num(a.clear_ice_cm))} cm` : ""}`;
    return `<div class="ice${a.weak_ice ? " weak" : ""}"><b>🧊 ${what}</b><br><small>${where}.</small><br>
      <small>Lukema ei kerro jään kantavuutta omalla paikallasi. Mittaa jää aina itse.</small></div>`;
  }

  _restrictions(st, f) {
    const e = (v) => this._esc(v);
    const link = `<a href="https://kalastusrajoitus.fi/" target="_blank" rel="noopener">kalastusrajoitus.fi</a>`;
    if (st.state === "unavailable" || st.state === "unknown") {
      return `<div class="alert unsure"><b>⚠️ Rajoitusalueita ei voitu tarkistaa</b><br>Tarkista paikka ennen kalastusta: ${link}</div>`;
    }
    const a = st.attributes;
    const item = (r) => `<li><span class="name">${r.url
      ? `<a href="${e(r.url)}" target="_blank" rel="noopener">${e(r.title)}</a>` : e(r.title)}${r.type && r.type !== r.title
      ? ` <small>${e(r.type)}</small>` : ""}${r.text ? `<br><small>${e(r.text)}</small>` : ""}</span>
      <span class="until">${(r.until || r.valid_to) ? `→ ${e(f.date(r.until || r.valid_to))}` : "koko vuoden"}</span></li>`;
    const near = a.nearby_count ? `<div class="note">📍 ${e(a.nearby_count)} rajoitusaluetta 2 km:n säteellä</div>` : "";
    const old = a.check_failed ? `<div class="alert unsure"><b>⚠️ Rajoitusalueita ei voitu tarkistaa nyt</b><br>
      Alla on viimeksi haettu tieto (${e(f.moment(a.last_checked))}). Tarkista: ${link}</div>` : "";
    if (st.state === "on") {
      return `${old}<div class="alert"><b>⚠️ Paikka on kalastusrajoitusalueella</b><ul>${(a.restrictions || []).map(item).join("")}</ul></div>${near}`;
    }
    return `${old}<div class="${a.check_failed ? "note" : "okline"}">${a.check_failed ? "" : "✅ "}Ei rajoitusalueita paikan kohdalla</div>${near}`;
  }

  _render() {
    if (!this.shadowRoot || !this._config || !this._hass) return;
    const hass = this._hass;
    const f = formatter(hass);
    this._drawn = true;
    const { out, deviceId } = this._siblings();
    const title = this._config.title || hass.devices?.[deviceId]?.name || "Kalavahti";
    const e = (v) => this._esc(v);

    let body;
    if (!out.protected) {
      body = `<div class="warn">Entiteettiä ${e(this._config.entity)} ei löydy.</div>`;
    } else {
      const species = out.protected.attributes.species || [];
      const prot = species.length
        ? species.map((s) => `
            <li title="${e(s.rule_text || s.reason)}">
              <span class="name">🚫 ${e(s.name)}${s.only ? ` <small>(${e(s.only)})</small>` : ""}</span>
              <span class="until">${s.until ? `→ ${e(f.date(s.until))}` : "koko vuoden"}</span>
            </li>`).join("")
        : `<li class="ok">✅ Ei valtakunnallisia rauhoituksia tänään</li>`;

      let sizes = "";
      if (this._config.show_sizes && out.sizes) {
        const rows = (out.sizes.attributes.sizes || []).map((s) => `
          <li title="${e(s.rule_text || "")}"><span class="name">📏 ${e(s.name)}</span>
          <span>${e(f.num(s.cm))} cm${s.note ? ` <small>${e(s.note)}</small>` : ""}</span></li>`).join("");
        sizes = `<h3>Alamitat</h3><ul>${rows}</ul>`;
      }

      const next = out.next && out.next.state && !["unavailable", "unknown"].includes(out.next.state)
        ? `<div class="next">Seuraava muutos: <b>${e(f.date(out.next.state))}</b></div>` : "";

      const notes = Object.values(out.protected.attributes.notes || {}).flat()
        .map((n) => `<div class="note">ℹ️ ${e(n)}</div>`).join("");

      const bite = this._config.show_bite && out.bite ? this._bite(out, f) : "";
      const ice = this._config.show_ice && out.ice ? this._ice(out.ice, f) : "";
      const restr = this._config.show_restrictions && out.restriction ? this._restrictions(out.restriction, f) : "";
      const fish = this._config.show_bite && this._config.show_species ? this._species(out.species, f) : "";
      body = `${bite}${fish}${ice}${restr}<h3>Rauhoitettu tänään</h3><ul>${prot}</ul>${sizes}${next}${notes}`;
    }

    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 16px; }
        h2 { margin: 0 0 8px; font-size: 1.25em; font-weight: 500; }
        h3 { margin: 12px 0 4px; font-size: 0.95em; font-weight: 500; color: var(--secondary-text-color);
             text-transform: uppercase; letter-spacing: .04em; }
        ul { list-style: none; margin: 0; padding: 0; }
        li { display: flex; justify-content: space-between; gap: 12px; padding: 5px 0;
             border-bottom: 1px solid var(--divider-color); }
        li:last-child { border-bottom: none; }
        small, .until, .note, .footer { color: var(--secondary-text-color); }
        .ok { color: var(--success-color, #2e7d32); }
        .warn { color: var(--error-color); }
        .next { margin-top: 10px; }
        .note { font-size: 0.85em; margin-top: 6px; }
        .footer { margin-top: 12px; font-size: 0.8em; }
        .bite { display: flex; gap: 14px; align-items: center; margin-bottom: 6px; }
        .bite { cursor: pointer; border-radius: 8px; }
        .bite:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 4px; }
        .chev { margin-left: auto; color: var(--secondary-text-color); }
        .why { margin: 8px 0; padding: 10px 12px; border-radius: 8px; background: var(--secondary-background-color); }
        .factor { flex-wrap: wrap; gap: 4px 12px; border-bottom: none; }
        .factor.off { color: var(--secondary-text-color); }
        .bar { flex-basis: 100%; height: 5px; border-radius: 3px; background: var(--divider-color); overflow: hidden; }
        .bar i { display: block; height: 100%; }
        .gauge { width: 56px; height: 56px; border-radius: 50%; flex: none; display: grid; place-items: center;
                 background: conic-gradient(var(--c) calc(var(--v) * 1%), var(--divider-color) 0); }
        .gauge span { width: 44px; height: 44px; border-radius: 50%; display: grid; place-items: center;
                      background: var(--card-background-color, #fff); font-weight: 600; }
        .rating { font-size: 1.15em; font-weight: 600; }
        .meta { color: var(--secondary-text-color); font-size: 0.85em; }
        .spark { width: 100%; height: 44px; display: block; margin: 6px 0 4px; }
        .chips { display: flex; flex-wrap: wrap; gap: 6px; }
        .chip { font-size: 0.8em; padding: 2px 8px; border-radius: 10px; background: var(--secondary-background-color); }
        .chip.major { font-weight: 600; }
        .alert { margin-top: 10px; padding: 8px 10px; border-radius: 8px;
                 background: rgba(198, 40, 40, 0.1); border-left: 4px solid var(--error-color, #c62828); }
        .alert li { border-bottom-color: rgba(198, 40, 40, 0.2); }
        .fish { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 10px; }
        .fish > div { display: grid; justify-items: center; padding: 6px 4px; border-radius: 8px;
                      background: var(--secondary-background-color); }
        .fish b { font-size: 1.2em; }
        .fish small { text-align: center; }
        .ice { margin-top: 10px; padding: 8px 10px; border-radius: 8px; background: var(--secondary-background-color);
               border-left: 4px solid var(--info-color, #039be5); }
        .ice.weak { border-left-color: var(--error-color, #c62828); }
        .alert.unsure { background: rgba(249, 168, 37, 0.14); border-left-color: var(--warning-color, #f9a825); }
        .okline { margin-top: 10px; color: var(--success-color, #2e7d32); }
        a { color: var(--primary-color); }
      </style>
      <ha-card>
        <h2>🎣 ${e(title)}</h2>
        ${body}
        <div class="footer">Valtakunnalliset säännöt · Tarkista alueelliset rajoitukset:
          <a href="https://kalastusrajoitus.fi/" target="_blank" rel="noopener">kalastusrajoitus.fi</a>
          · Data: Suomenkalat.fi, Open-Meteo, SYKE (CC BY 4.0)
        </div>
      </ha-card>`;
  }
}

// "Minne tänään?": every fishing spot, the best one first.
class KalavahtiCompareCard extends HTMLElement {
  setConfig(config) {
    const species = config?.species || "all";
    if (species !== "all" && !(species in SPECIES_NAMES)) {
      throw new Error("species: all, kuha, hauki tai ahven");
    }
    this._config = { ...config, species };
    this._watched = [];
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      const open = (ev) => {
        const id = ev.target.closest?.("[data-entity]")?.dataset.entity;
        if (id) this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: id }, bubbles: true, composed: true }));
        return id;
      };
      this.shadowRoot.addEventListener("click", open);
      this.shadowRoot.addEventListener("keydown", (ev) => {
        if (["Enter", " "].includes(ev.key) && open(ev)) ev.preventDefault();
      });
    }
    this._render();
  }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    if (this._drawn && unchanged(old, hass, this._watched)) return;
    this._render();
  }

  getCardSize() {
    return 3;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  static getConfigForm() {
    const options = [{ value: "all", label: "Kaikki lajit" },
      ...Object.entries(SPECIES_NAMES).map(([value, label]) => ({ value, label }))];
    return {
      schema: [
        { name: "species", default: "all", selector: { select: { mode: "dropdown", options } } },
        { name: "title", selector: { text: {} } },
      ],
      computeLabel: (field) => ({ species: "Laji", title: "Otsikko (oletuksena Minne tänään?)" })[field.name],
    };
  }

  static getStubConfig() {
    return { species: "all" };
  }

  _places() {
    const hass = this._hass;
    const kalavahti = Object.values(hass.entities || {}).filter((ent) => ent.platform === "kalavahti" && ent.device_id);
    this._watched = [];
    return [...new Set(kalavahti.map((ent) => ent.device_id))].map((deviceId) => {
      const { out, ids } = sensorsOf(hass, deviceId);
      this._watched.push(...ids);
      const device = hass.devices?.[deviceId];
      const st = this._config.species === "all" ? out.bite : out.species[this._config.species];
      const ok = !missing(st);
      return {
        name: device?.name_by_user || device?.name || "Kalavahti",
        st: ok ? st : null,
        best: ok ? Number(st.attributes.best_today_index ?? st.state) : -1,
        out,
      };
    }).sort((a, b) => b.best - a.best || a.name.localeCompare(b.name));
  }

  _render() {
    if (!this.shadowRoot || !this._config || !this._hass) return;
    this._drawn = true;
    const f = formatter(this._hass);
    const e = escapeHtml;
    const places = this._places();
    const fish = SPECIES_NAMES[this._config.species];
    const rows = places.map(({ name, st, best, out }, i) => {
      const notes = [];
      if (out.restriction?.state === "on") notes.push("⚠️ Rajoitusalueella");
      else if (out.restriction && (missing(out.restriction) || out.restriction.attributes.check_failed)) {
        notes.push("⚠️ Rajoituksia ei voitu tarkistaa");
      }
      if (out.ice?.attributes.weak_ice) notes.push("🧊 Heikkoa jäätä");
      else if (!missing(out.ice)) notes.push(`🧊 ${e(f.num(out.ice.state))}\u00a0${e(out.ice.attributes.unit_of_measurement || "cm")}`);
      const note = notes.length ? `<small>${notes.join(" · ")}</small>` : "";
      if (!st) {
        return `<li><span class="score none">–</span><span class="place"><b>${e(name)}</b><small>Indeksi ei ole saatavilla</small>${note}</span></li>`;
      }
      const a = st.attributes;
      const when = a.best_today_start
        ? `Paras aika${f.day(a.best_today_start) !== f.day() ? " huomenna" : ""} ${e(f.time(a.best_today_start))} · ` : "";
      return `<li data-entity="${e(st.entity_id)}" role="button" tabindex="0" class="${i === 0 && places.length > 1 ? "top" : ""}">
        <span class="score" style="background:${scoreColor(best)}">${e(best)}</span>
        <span class="place"><b>${i === 0 && places.length > 1 ? "⭐ " : ""}${e(name)}</b><small>${when}nyt ${e(st.state)}</small>${note}</span></li>`;
    }).join("");
    const body = places.length ? `<ul>${rows}</ul>` : `<div class="note">Kalapaikkoja ei ole vielä lisätty.</div>`;
    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 16px; }
        h2 { margin: 0 0 8px; font-size: 1.25em; font-weight: 500; }
        ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
        li { display: flex; align-items: center; gap: 12px; padding: 8px; border-radius: 8px; }
        li[data-entity] { cursor: pointer; }
        li:focus-visible { outline: 2px solid var(--primary-color); }
        li.top { background: var(--secondary-background-color); }
        .score { flex: none; width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center;
                 color: #fff; font-weight: 600; text-shadow: 0 0 3px rgba(0, 0, 0, .55); }
        .score.none { background: var(--divider-color); color: var(--secondary-text-color); text-shadow: none; }
        .place { display: grid; min-width: 0; }
        small, .note, .footer { color: var(--secondary-text-color); }
        .footer { margin-top: 10px; font-size: 0.8em; }
      </style>
      <ha-card>
        <h2>🎣 ${e(this._config.title || "Minne tänään?")}${fish ? ` <small>${e(fish)}</small>` : ""}</h2>
        ${body}
        <div class="footer">Järjestys päivän parhaan kahden tunnin syönti-indeksin mukaan. Data: Open-Meteo, SYKE (CC BY 4.0)</div>
      </ha-card>`;
  }
}

if (!(window.customCards || []).some((card) => card.type === "kalavahti-compare-card")) {
  defineCard("kalavahti-compare-card", KalavahtiCompareCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "kalavahti-compare-card",
    name: "Kalavahti: Minne tänään?",
    description: "Vertaa kaikkia kalapaikkojasi: paras paikka ja aika tänään.",
    preview: true,
    documentationURL: "https://github.com/PilcQ/ha-kalavahti",
  });
}

if (!(window.customCards || []).some((card) => card.type === "kalavahti-card")) {
  defineCard("kalavahti-card", KalavahtiCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "kalavahti-card",
    name: "Kalavahti",
    description: "Rauhoitusajat, alamitat ja syönti-indeksi omille kalapaikoille.",
    preview: true,
    documentationURL: "https://github.com/PilcQ/ha-kalavahti",
  });
  console.info(`%c KALAVAHTI-CARD %c ${CARD_VERSION} `,
    "color:white;background:#1565c0;font-weight:700", "color:#1565c0");
}
