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
 *
 * "Vieherasia" recommends lures, flies and nets for one location:
 *   type: custom:kalavahti-lure-card
 *   entity: sensor.mokki_viehesuositus  # any Kalavahti sensor of the location
 *   method: casting       # optional: casting, fly, trolling, net, ice_fishing or ice_net
 *   species: kuha         # optional: kuha, hauki, ahven, siika, made or kirjolohi
 *   show_why: true        # optional: reasons open at first
 *   title: Vieherasia     # optional
 */
const CARD_VERSION = "1.7.0";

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

// Drawing again loses the keyboard focus. ha-card shows its content only after
// its own drawing, so the new button cannot take the focus before that.
const refocus = (root, selector) => requestAnimationFrame(() => root.querySelector(selector)?.focus());

// Sunrise and sunset at the fishing place, from the lure sensor.
const sunLine = (st, f) => {
  const a = st?.attributes || {};
  let text = "";
  if (a.sunrise && a.sunset) {
    text = `<span>🌅 Aurinko nousee <b>${escapeHtml(f.time(a.sunrise))}</b></span><span>🌇 laskee <b>${escapeHtml(f.time(a.sunset))}</b></span>`;
  } else if (a.sun_up_all_day != null) {
    text = a.sun_up_all_day ? "<span>☀️ Yötön yö, aurinko ei laske tänään</span>" : "<span>🌌 Kaamos, aurinko ei nouse tänään</span>";
  }
  return text && `<div class="sun" style="display:flex;flex-wrap:wrap;gap:2px 16px">${text}</div>`;
};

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
    else if (key === "lure") out.lure = st;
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
    refocus(this.shadowRoot, ".bite");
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
      body = `${bite}${sunLine(out.lure, f)}${fish}${ice}${restr}<h3>Rauhoitettu tänään</h3><ul>${prot}</ul>${sizes}${next}${notes}`;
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
        .sun { margin-top: 8px; }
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

// Pictures of the gear, 154 × 84, drawn with the recommended colours.
const GEAR_PICTURES = {
  jig: (a, b, c) => `<path d="M34 42 C48 24 84 26 104 40 C116 34 128 24 140 30 C134 40 134 48 140 58 C126 60 114 50 104 46 C84 58 48 60 34 42Z" fill="${a}"/><path d="M36 40 C50 26 84 28 104 40 C84 38 56 36 36 40Z" fill="${b}"/><circle cx="30" cy="42" r="11" fill="${c}"/><circle cx="27" cy="39" r="3" fill="#fff"/><path d="M34 34 C54 12 78 14 80 26" fill="none" stroke="#5f6b73" stroke-width="2.5"/>`,
  spoon: (a, b, c) => `<ellipse cx="74" cy="42" rx="48" ry="17" fill="${a}"/><path d="M28 37 C44 22 104 22 120 37 C96 32 52 32 28 37Z" fill="${b}"/><ellipse cx="70" cy="46" rx="18" ry="4" fill="${c}"/><circle cx="22" cy="42" r="4" fill="none" stroke="#5f6b73" stroke-width="2.5"/><path d="M122 42 h8 c10 0 10 16 0 16 M130 42 c10 0 10 -16 0 -16" fill="none" stroke="#5f6b73" stroke-width="2.5"/>`,
  spinner: (a, b, c) => `<path d="M18 48 H112" stroke="#5f6b73" stroke-width="2.5"/><ellipse cx="50" cy="32" rx="25" ry="11" transform="rotate(-16 50 32)" fill="${a}"/><rect x="56" y="42" width="34" height="12" rx="6" fill="${b}"/><circle cx="100" cy="48" r="6" fill="${c}"/><path d="M110 48 h8 c10 0 10 14 0 14 M118 48 c10 0 10 -14 0 -14" fill="none" stroke="#5f6b73" stroke-width="2.5"/>`,
  crankbait: (a, b, c) => `<path d="M24 42 C40 22 92 24 126 42 C92 58 40 62 24 42Z" fill="${a}"/><path d="M24 42 C40 22 92 24 126 42 C92 34 50 34 24 42Z" fill="${b}"/><path d="M50 52 C64 56 82 55 96 51 C80 60 62 60 50 52Z" fill="${c}"/><path d="M26 46 L12 60 L20 62 L34 52Z" fill="#cfd8dc" stroke="#78909c"/><circle cx="38" cy="39" r="4" fill="#fff"/><circle cx="38" cy="39" r="2" fill="#111"/><path d="M66 57 v8 c0 9 13 9 13 0 M66 65 c0 9 -13 9 -13 0 M126 42 h5 c9 0 9 13 0 13" fill="none" stroke="#5f6b73" stroke-width="2.3"/>`,
  fly: (a, b, c) => `<path d="M34 42 C70 20 112 26 142 36 C116 40 82 44 34 42Z" fill="${a}"/><path d="M34 43 C70 46 108 58 138 54 C108 40 74 38 34 43Z" fill="${b}"/><path d="M38 44 H72 C84 44 84 62 70 60" fill="none" stroke="#5f6b73" stroke-width="2.5"/><ellipse cx="34" cy="42" rx="9" ry="7" fill="${c}"/><circle cx="32" cy="40" r="2.5" fill="#fff"/>`,
  net: (a, b, c) => `<g fill="none" stroke="${a}" stroke-width="2"><path d="M14 14 L62 74 M38 14 L86 74 M62 14 L110 74 M86 14 L134 74 M110 14 L138 49 M14 44 L38 74"/><path d="M38 14 L14 44 M62 14 L14 74 M86 14 L38 74 M110 14 L62 74 M134 14 L86 74 M138 40 L110 74"/></g><path d="M10 14 H142" stroke="${b}" stroke-width="4"/><path d="M10 74 H142" stroke="${c}" stroke-width="5"/>`,
  ice_jig: (a, b, c) => `<path d="M30 42 C46 28 84 30 108 42 C84 56 46 56 30 42Z" fill="${a}"/><path d="M30 42 C46 28 84 30 108 42 C84 38 52 37 30 42Z" fill="${b}"/><path d="M106 42 L128 32 L124 42 L128 52Z" fill="${c}"/><path d="M72 32 V8 M30 42 c-14 0 -14 -14 -4 -15 M66 54 v7 c0 8 11 8 11 0 M66 61 c0 8 -11 8 -11 0" fill="none" stroke="#5f6b73" stroke-width="2.3"/><circle cx="42" cy="40" r="2.5" fill="#fff"/>`,
};
const WATER_CLASSES = {
  clear: ["Kirkas vesi", "#1f6472"],
  brown: ["Ruskehtava vesi", "#7a5326"],
  dark: ["Tumma humusvesi", "#4a2e15"],
  turbid: ["Samea vesi", "#6a6438"],
};
const METHODS = {
  casting: "Heitto", fly: "Perho", trolling: "Vetouistelu", net: "Verkko", ice_fishing: "Pilkki", ice_net: "Jääverkko",
};
const LURE_FISH = { ...SPECIES_NAMES, siika: "Siika", made: "Made", kirjolohi: "Kirjolohi" };

// "Vieherasia": which lure, fly or net suits this water and weather.
class KalavahtiLureCard extends HTMLElement {
  static heading = "Vieherasia";
  static showWhy = true;
  static css = "";

  setConfig(config) {
    if (!config?.entity) throw new Error("Anna entity: jokin paikan Kalavahti-sensori");
    if (config.method && !(config.method in METHODS)) throw new Error(`method: ${Object.keys(METHODS).join(", ")}`);
    if (config.species && !(config.species in LURE_FISH)) throw new Error(`species: ${Object.keys(LURE_FISH).join(", ")}`);
    this._config = { show_why: this.constructor.showWhy, ...config };
    this._pick = { method: config.method, fish: config.species, why: this._config.show_why };
    this._watched = [];
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("click", (ev) => {
        const key = ev.target.closest?.("[data-set]")?.dataset.set;
        if (!key) return;
        const [name, value] = key.split(":");
        if (name === "mode") this._pick.method = undefined;
        this._pick[name] = name === "why" ? !this._pick.why : name === "open" && this._pick.open === value ? "" : value;
        this._render();
        refocus(this.shadowRoot, `[data-set="${key}"]`);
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
    return 9;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  static getConfigForm() {
    const select = (options) => ({ select: { mode: "dropdown", options: Object.entries(options).map(([value, label]) => ({ value, label })) } });
    const labels = {
      entity: FORM_LABELS.entity, title: FORM_LABELS.title, method: "Pyyntitapa aluksi (valinnainen)",
      species: "Laji aluksi (valinnainen)", show_why: "Näytä perustelut heti",
    };
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { filter: { integration: "kalavahti", domain: "sensor" } } } },
        { name: "title", selector: { text: {} } },
        ...(this === KalavahtiLureCard ? [{ name: "method", selector: select(METHODS) }] : []),
        { name: "species", selector: select(LURE_FISH) },
        { name: "show_why", default: this.showWhy, selector: { boolean: {} } },
      ],
      computeLabel: (field) => labels[field.name],
    };
  }

  static getStubConfig(hass) {
    return KalavahtiCard.getStubConfig(hass);
  }

  _water(a, f) {
    const [label, color] = WATER_CLASSES[a.water_class] || ["Veden väriä ei tiedetä", "#5f6b73"];
    const facts = [
      a.water_class_chosen ? "Valittu asetuksissa" : "",
      a.colour_mg_pt != null ? `Väriluku ${f.num(a.colour_mg_pt)} mg Pt/l` : "",
      !a.water_class_chosen && a.colour_mg_pt == null && a.lake_type ? a.lake_type.replace(/ \(.*$/, "") : "",
    ].filter(Boolean).map(escapeHtml).join("<br>");
    const lake = a.lake ? `${escapeHtml(a.lake)}: ` : "";
    return `<div class="water" style="background:${color}">
      <div><b>${lake}${label}</b>${facts ? `<br><small>${facts}</small>` : ""}</div>
      ${a.secchi_m != null ? `<div class="secchi"><b>${escapeHtml(f.num(a.secchi_m))} m</b><small>näkösyvyys</small></div>` : ""}</div>`;
  }

  _alerts(out, ice) {
    const alerts = [];
    if (out.restriction?.state === "on") alerts.push("Paikka on kalastusrajoitusalueella. Tarkista, mikä pyynti on kielletty.");
    else if (out.restriction && (missing(out.restriction) || out.restriction.attributes.check_failed)) {
      alerts.push("Rajoitusalueita ei voitu tarkistaa. Tarkista paikka ennen kalastusta.");
    }
    if (ice) alerts.push(`${out.ice?.attributes.weak_ice ? "Lähimmällä asemalla on heikkoa jäätä. " : ""}Mittaa jää aina itse.`);
    return alerts.map((text) => `<div class="alert">⚠️ ${escapeHtml(text)}</div>`).join("");
  }

  _body(out, f) {
    const e = escapeHtml;
    const st = out.lure;
    if (!st) return `<div class="note">Viehesuositusta ei löydy. Valitse kortin asetuksista jokin paikan Kalavahti-sensori.</div>`;
    const a = st.attributes;
    const all = a.methods || [];
    const modes = [...new Set(all.map((m) => m.mode))];
    const wanted = this._pick.mode || all.find((m) => m.key === this._pick.method)?.mode || a.mode;
    const mode = modes.includes(wanted) ? wanted : modes[0];
    const methods = all.filter((m) => m.mode === mode);
    const method = methods.find((m) => m.key === this._pick.method) || methods[0];
    if (!method) return `${this._water(a, f)}<div class="note">Tähän paikkaan ei ole suosituksia juuri nyt.</div>`;
    // Until the user chooses, start from the species with the best index now.
    const bite = (p) => (missing(out.species[p.slug]) ? -1 : Number(out.species[p.slug].state));
    const pick = method.picks.find((p) => p.slug === this._pick.fish)
      || method.picks.reduce((best, p) => (bite(p) > bite(best) ? p : best));
    const [low, high] = pick.depth_m;
    return `${this._water(a, f)}${sunLine(st, f)}${this._modes(modes, mode)}
      <div class="seg" role="group" aria-label="Pyyntitapa">${methods.map((m) => this._button("", `method:${m.key}`, m.name, m === method)).join("")}</div>
      <div class="chips" role="group" aria-label="Laji">${method.picks.map((p) => this._button("chip", `fish:${p.slug}`, p.fish, p === pick)).join("")}</div>
      ${this._alerts(out, mode === "ice")}
      <div class="pick">
        <svg viewBox="0 0 154 84" aria-hidden="true">${(GEAR_PICTURES[pick.shape] || GEAR_PICTURES.jig)(...pick.swatches.map(e))}</svg>
        <div class="name">${e(pick.name)}</div>
        <div>${e(pick.how)}</div>
        <div class="colour">${pick.swatches.map((c) => `<i style="background:${e(c)}"></i>`).join("")}<span>${e(pick.colour)}</span></div>
        <div>Syvyys <b>${e(f.num(low))}–${e(f.num(high))} m</b></div>
        <div>${e(pick.tip)}.</div>
      </div>
      <h3>Jos ei käy, vaihda näihin</h3>
      <ol>${pick.alternatives.map((t) => `<li>${e(t)}</li>`).join("")}</ol>
      ${this._why(a)}
      ${this._notes([method], pick, f)}`;
  }

  _button(cls, key, label, on) {
    return `<button class="${cls}" data-set="${escapeHtml(key)}" aria-pressed="${on}">${escapeHtml(label)}</button>`;
  }

  _modes(modes, mode) {
    return modes.length > 1 ? `<div class="seg" role="group" aria-label="Vuodenaika">${
      this._button("", "mode:open_water", "Avovesi", mode === "open_water")}${this._button("", "mode:ice", "Jäällä", mode === "ice")}</div>` : "";
  }

  _why(a) {
    const e = escapeHtml;
    const open = Boolean(this._pick.why);
    return `<button class="link" data-set="why:" aria-expanded="${open}">${open ? "Piilota perustelut" : "Miksi juuri tämä?"}</button>
      ${open ? `<div class="why">${(a.reasons || []).map((r) => `<div><b>${e(r.title)}:</b> ${e(r.text)}</div>`).join("")}
      <small>Nyrkkisääntöjä, ei mitattua saalistietoa. Kalavahti ei tiedä, mitä lajeja vedessä elää.</small></div>` : ""}`;
  }

  _notes(methods, pick, f) {
    const notes = [...new Set(methods.map((m) => m.note).filter(Boolean))];
    return `${notes.map((note) => `<div class="alert">⚠️ ${escapeHtml(note)}</div>`).join("")}
      ${pick.min_size_cm ? `<div class="note">📏 ${escapeHtml(pick.fish)}: valtakunnallinen alamitta ${escapeHtml(f.num(pick.min_size_cm))} cm.</div>` : ""}`;
  }

  _render() {
    if (!this.shadowRoot || !this._config || !this._hass) return;
    this._drawn = true;
    const hass = this._hass;
    const deviceId = hass.entities?.[this._config.entity]?.device_id;
    const { out, ids } = sensorsOf(hass, deviceId);
    this._watched = [this._config.entity, ...ids];
    const device = hass.devices?.[deviceId];
    const title = this._config.title || `${this.constructor.heading}, ${device?.name_by_user || device?.name || "Kalavahti"}`;
    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 16px; display: grid; gap: 12px; }
        h2 { margin: 0; font-size: 1.25em; font-weight: 500; }
        h3 { margin: 0 0 -8px; font-size: 1em; font-weight: 500; }
        ol { margin: 0; padding-left: 1.4em; }
        li { padding: 3px 0; }
        button { font: inherit; cursor: pointer; min-height: 44px; border: 0; background: none; color: var(--primary-text-color); }
        button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
        .water { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 12px 14px;
                 border-radius: 10px; color: #fff; }
        .secchi { display: grid; text-align: right; flex: none; }
        .secchi b { font-size: 1.4em; line-height: 1.1; }
        .seg { display: flex; flex-wrap: wrap; gap: 4px; padding: 4px; border-radius: 10px; background: var(--secondary-background-color); }
        .seg button { flex: 1 1 auto; padding: 0 8px; border-radius: 7px; font-weight: 500; }
        .seg button[aria-pressed="true"] { background: var(--card-background-color, #fff); box-shadow: 0 1px 3px rgba(0, 0, 0, .3); }
        .chips { display: flex; flex-wrap: wrap; gap: 8px; }
        .chip { flex: 1 1 auto; padding: 0 12px; border: 1px solid var(--divider-color); border-radius: 22px; font-weight: 500; }
        .chip[aria-pressed="true"] { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
        .pick { display: grid; gap: 8px; padding: 14px; border-radius: 10px; background: var(--secondary-background-color); }
        /* Always light: the black colours must show in the dark theme too. */
        .pick svg { width: 100%; height: 116px; border-radius: 8px; background: #d5e3ea; }
        .name { font-size: 1.35em; font-weight: 700; line-height: 1.2; margin-bottom: -6px; }
        .colour { display: flex; align-items: center; gap: 4px; }
        .colour span { margin-left: 4px; }
        .colour i { width: 20px; height: 20px; flex: none; border-radius: 50%; box-shadow: inset 0 0 0 1px rgba(128, 128, 128, .6); }
        .link { justify-self: start; padding: 0; color: var(--primary-color); font-weight: 500; }
        .why { display: grid; gap: 8px; padding: 12px; border-radius: 8px; background: var(--secondary-background-color); font-size: .93em; }
        .why small, .note, .footer { color: var(--secondary-text-color); }
        .note { font-size: .9em; }
        .alert { padding: 8px 10px; border-radius: 8px; background: rgba(249, 168, 37, .16); font-size: .93em; }
        .footer { font-size: .8em; }
        a { color: var(--primary-color); }
        ${this.constructor.css}
      </style>
      <ha-card>
        <h2>🎣 ${escapeHtml(title)}</h2>
        ${this._body(out, formatter(hass))}
        <div class="footer">Tarkista paikalliset rajoitukset:
          <a href="https://kalastusrajoitus.fi/" target="_blank" rel="noopener">kalastusrajoitus.fi</a>
          · Vedenlaatu: SYKE (CC BY 4.0)</div>
      </ha-card>`;
  }
}

// Water from the surface down, per water class.
const WATER_COLUMNS = {
  clear: "#2b7a89, #1f6472 35%, #123f4d 70%, #0a2632",
  brown: "#8a5f2c, #6b4820 35%, #3f2a13 70%, #22160a",
  dark: "#8f5524, #5b3a1c 22%, #24170c 60%, #120b06",
  turbid: "#6f6a3d, #57532f 30%, #35331d 65%, #1d1c10",
};

// "Vesipatsas": the same recommendations for one species, drawn to scale by depth.
class KalavahtiDepthCard extends KalavahtiLureCard {
  static heading = "Vesipatsas";
  static showWhy = false;
  static css = `
    .column { position: relative; display: grid; gap: 10px; align-content: space-around; min-height: 400px; box-sizing: border-box;
              padding: 26px 10px 26px 118px; border-radius: 10px; overflow: hidden; color: #fff; }
    .column > i, .column > span, .column > b { position: absolute; }
    .tick { left: 8px; font-size: .85em; line-height: 1; transform: translateY(-50%); }
    .bar { width: 16px; border-radius: 8px; background: #fff; color: #212121; font-size: .8em; line-height: 18px; min-height: 18px;
           text-align: center; box-sizing: border-box; }
    .sight { left: 40px; right: 0; border-top: 2px dashed rgba(255, 255, 255, .85); }
    .bottom { left: 0; right: 0; bottom: 0; background: #8a6f45; }
    .iced { left: 0; right: 0; top: 0; height: 10px; background: #eaf4f8; }
    .gear { position: relative; display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; width: 100%; padding: 8px 10px;
            border-radius: 10px; background: var(--card-background-color, #fff); text-align: left; line-height: 1.35; }
    .gear:focus-visible { outline-color: #fff; }
    .gear svg { flex: none; width: 66px; height: 40px; border-radius: 6px; background: #d5e3ea; }
    .gear > span { flex: 1 1 120px; min-width: 0; overflow-wrap: anywhere; }
    .gear small { color: var(--secondary-text-color); }
    .gear .more { flex-basis: 100%; font-size: .93em; }
    .gear .more span { display: block; padding-top: 4px; }`;

  _body(out, f) {
    const e = escapeHtml;
    const a = out.lure?.attributes;
    if (!a) return super._body(out, f);
    const all = a.methods || [];
    const modes = [...new Set(all.map((m) => m.mode))];
    const wanted = this._pick.mode || a.mode;
    const mode = modes.includes(wanted) ? wanted : modes[0];
    const methods = all.filter((m) => m.mode === mode);
    const fish = [...new Map(methods.flatMap((m) => m.picks).map((p) => [p.slug, p])).values()];
    if (!fish.length) return super._body(out, f);
    const bite = (p) => (missing(out.species[p.slug]) ? -1 : Number(out.species[p.slug].state));
    const pick = fish.find((p) => p.slug === this._pick.fish) || fish.reduce((best, p) => (bite(p) > bite(best) ? p : best));
    const used = methods.filter((m) => m.picks.some((p) => p.slug === pick.slug));
    const gear = used.map((m) => ({ ...m.picks.find((p) => p.slug === pick.slug), key: m.key, method: m.name }))
      .sort((x, y) => x.depth_m[0] + x.depth_m[1] - y.depth_m[0] - y.depth_m[1]);

    // The picture ends a little below the deepest gear, or at the bottom of a shallow lake.
    const deepest = Math.max(...gear.map((g) => g.depth_m[1]), a.secchi_m || 0);
    const bottom = a.max_depth_m && a.max_depth_m <= deepest * 1.3 ? Math.max(a.max_depth_m, ...gear.map((g) => g.depth_m[1])) : 0;
    const scale = (bottom || deepest) * 1.08;
    const y = (m) => `${(Math.min(m, bottom || m) / scale * 100).toFixed(2)}%`;
    const step = [0.5, 1, 2, 5, 10].find((n) => (bottom || deepest) / n <= 7) || 20;
    const ticks = [];
    for (let m = step; m <= (bottom || deepest); m += step) ticks.push(`<span class="tick" style="top:${y(m)}">${e(f.num(m))} m</span>`);
    const bars = gear.map((g, i) => `<b class="bar" style="left:${42 + i * 19}px;top:${y(g.depth_m[0])};height:${
      ((g.depth_m[1] - g.depth_m[0]) / scale * 100).toFixed(2)}%">${i + 1}</b>`);
    const cards = gear.map((g, i) => {
      const open = this._pick.open === g.key;
      return `<button class="gear" data-set="open:${e(g.key)}" aria-expanded="${open}">
        <svg viewBox="0 0 154 84" aria-hidden="true">${(GEAR_PICTURES[g.shape] || GEAR_PICTURES.jig)(...g.swatches.map(e))}</svg>
        <span><small>${i + 1}. ${e(g.method)}, ${e(f.num(g.depth_m[0]))}–${e(f.num(g.depth_m[1]))} m</small><br><b>${e(g.name)}</b><br><small>${e(g.colour)}</small></span>
        ${open ? `<span class="more"><span>${e(g.how)}.</span><span>${e(g.tip)}.</span><span><b>Jos ei käy:</b> ${g.alternatives.map(e).join(". ")}.</span></span>` : ""}</button>`;
    });
    const water = WATER_COLUMNS[a.water_class] || "#50707f, #35505d 40%, #14242c";
    return `${this._water(a, f)}${sunLine(out.lure, f)}${this._modes(modes, mode)}
      <div class="chips" role="group" aria-label="Laji">${fish.map((p) => this._button("chip", `fish:${p.slug}`, p.fish, p === pick)).join("")}</div>
      ${this._alerts(out, mode === "ice")}
      <div class="column" style="background:linear-gradient(${water})">
        ${bottom ? `<i class="bottom" style="top:${y(bottom)}"></i>` : ""}
        ${mode === "ice" ? `<i class="iced"></i>` : ""}
        ${a.secchi_m != null ? `<i class="sight" style="top:${y(a.secchi_m)}"></i>` : ""}
        ${ticks.join("")}${bars.join("")}${cards.join("")}
      </div>
      <div class="note">Numeroitu palkki näyttää, millä syvyydellä väline pyytää.${
        a.secchi_m != null ? ` Katkoviiva on näkösyvyys ${e(f.num(a.secchi_m))} m.` : ""}${
        bottom ? ` Hiekka on järven syvin kohta, ${e(f.num(a.max_depth_m))} m.` : ""} Syvyydet ovat arvioita. Napauta välinettä, niin näet lisää.</div>
      ${this._why(a)}
      ${this._notes(used, pick, f)}`;
  }
}

if (!(window.customCards || []).some((card) => card.type === "kalavahti-depth-card")) {
  defineCard("kalavahti-depth-card", KalavahtiDepthCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "kalavahti-depth-card",
    name: "Kalavahti: Vesipatsas",
    description: "Millä syvyydellä viehe, perho ja verkko pyytävät, piirrettynä järven veteen.",
    preview: true,
    documentationURL: "https://github.com/PilcQ/ha-kalavahti",
  });
}

if (!(window.customCards || []).some((card) => card.type === "kalavahti-lure-card")) {
  defineCard("kalavahti-lure-card", KalavahtiLureCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "kalavahti-lure-card",
    name: "Kalavahti: Vieherasia",
    description: "Viehe, perho tai verkko veden värin, lämpötilan ja lajin mukaan.",
    preview: true,
    documentationURL: "https://github.com/PilcQ/ha-kalavahti",
  });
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
