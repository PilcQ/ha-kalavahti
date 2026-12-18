/*
 * Kalavahti card — bundled with the Kalavahti integration.
 * Installed and updated together with the integration; no separate resource.
 *
 *   type: custom:kalavahti-card
 *   entity: sensor.mokki_rauhoitetut_lajit_tanaan   # any Kalavahti sensor of the location
 *   title: Mökki          # optional, defaults to the location name
 *   show_sizes: true      # optional
 *   show_bite: true       # optional: bite index, 48 h forecast and solunar
 *   show_restrictions: true  # optional: restriction areas from kalastusrajoitus.fi
 */
const CARD_VERSION = "1.1.2";

const fmtDate = (iso, lang) => {
  if (!iso) return "";
  const d = new Date(`${iso}T12:00:00`);
  return d.toLocaleDateString(lang || "fi", { day: "numeric", month: "numeric", year: "numeric" });
};

// Numbers in the user's locale: Finnish gets a decimal comma (-1,4 hPa).
const fmtNum = (value, lang) => {
  const n = Number(value);
  if (value === null || value === undefined || value === "" || Number.isNaN(n)) return String(value ?? "");
  return n.toLocaleString(lang || "fi", { maximumFractionDigits: 1 });
};

class KalavahtiCard extends HTMLElement {
  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("Anna entity: jokin Kalavahdin sensori (esim. rauhoitetut lajit)");
    }
    this._config = { show_sizes: true, show_bite: true, show_restrictions: true, ...config };
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 4;
  }

  static getStubConfig(hass) {
    const id = Object.keys(hass?.entities || {}).find(
      (e) => hass.entities[e].platform === "kalavahti" && e.startsWith("sensor."),
    );
    return { entity: id || "sensor.kalavahti" };
  }

  // Find the location's sensors through the device they share.
  _siblings() {
    const hass = this._hass;
    const reg = hass.entities || {};
    const deviceId = reg[this._config.entity]?.device_id;
    const out = {};
    for (const [id, ent] of Object.entries(reg)) {
      if (ent.platform !== "kalavahti" || ent.device_id !== deviceId) continue;
      const st = hass.states[id];
      if (!st) continue;
      if ("nearby_count" in st.attributes) out.restriction = st;
      else if ("forecast" in st.attributes) out.bite = st;
      else if ("station" in st.attributes) out.water = st;
      else if ("species" in st.attributes) out.protected = st;
      else if ("sizes" in st.attributes) out.sizes = st;
      else if (st.attributes.device_class === "date") out.next = st;
    }
    return { out, deviceId };
  }

  _esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[c]);
  }

  _bite(out, lang) {
    const e = (v) => this._esc(v);
    const st = out.bite;
    if (!st || st.state === "unavailable" || st.state === "unknown") {
      return `<div class="note">Syönti-indeksi ei ole saatavilla juuri nyt.</div>`;
    }
    const a = st.attributes;
    const words = { poor: "Huono", fair: "Kohtalainen", good: "Hyvä", excellent: "Erinomainen" };
    const color = (v) => v >= 70 ? "var(--success-color, #2e7d32)" : v >= 50 ? "#7cb342"
      : v >= 30 ? "var(--warning-color, #f9a825)" : "var(--error-color, #c62828)";
    const time = (iso) => iso ? new Date(iso).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" }) : "";
    const value = Number(st.state);

    // 48 h forecast as bars
    const fc = a.forecast || [];
    const w = 288, h = 44, bw = w / Math.max(fc.length, 1);
    const bars = fc.map((p, i) => {
      const bh = Math.max(2, (p.index / 100) * h);
      return `<rect x="${(i * bw).toFixed(1)}" y="${(h - bh).toFixed(1)}" width="${(bw - 1).toFixed(1)}"
        height="${bh.toFixed(1)}" fill="${color(p.index)}"><title>${e(time(p.time))} ${e(p.index)}</title></rect>`;
    }).join("");
    const midnight = fc.findIndex((p, i) => i > 0 && new Date(p.time).getHours() === 0);
    const mark = midnight > 0 ? `<line x1="${midnight * bw}" x2="${midnight * bw}" y1="0" y2="${h}"
      stroke="var(--divider-color)" stroke-dasharray="2 2"/>` : "";

    const best = a.best_today_start
      ? `<div>⭐ Paras aika: <b>${e(time(a.best_today_start))}</b> (${e(a.best_today_index)})</div>` : "";
    const next = (a.solunar || []).slice(0, 3).map((p) =>
      `<span class="chip ${p.kind}">${p.kind === "major" ? "🌕" : "🌙"} ${e(time(p.start))}–${e(time(p.end))}</span>`).join("");
    const water = out.water && out.water.state !== "unavailable"
      ? ` · 💧 ${e(fmtNum(out.water.state, lang))} °C` : "";
    const trend = a.pressure_change_3h != null
      ? ` · ${a.pressure_change_3h < 0 ? "↘" : a.pressure_change_3h > 0 ? "↗" : "→"} ${e(fmtNum(a.pressure_change_3h, lang))} hPa/3 h` : "";
    const wind = a.wind_speed != null ? ` · 💨 ${e(fmtNum(a.wind_speed, lang))} m/s` : "";

    return `
      <div class="bite">
        <div class="gauge" style="--c:${color(value)};--v:${value}"><span>${e(value)}</span></div>
        <div>
          <div class="rating" style="color:${color(value)}">${e(words[a.rating] || a.rating)}</div>
          <div class="meta">Syönti-indeksi${trend}${wind}${water}</div>
          ${best}
        </div>
      </div>
      <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" class="spark">${mark}${bars}</svg>
      <div class="chips">${next}</div>`;
  }

  _restrictions(st, lang) {
    const e = (v) => this._esc(v);
    if (st.state === "unavailable" || st.state === "unknown") return "";
    const a = st.attributes;
    const item = (r) => `<li><span class="name">${r.url
      ? `<a href="${e(r.url)}" target="_blank" rel="noopener">${e(r.title)}</a>` : e(r.title)}${r.type && r.type !== r.title
      ? ` <small>${e(r.type)}</small>` : ""}${r.text ? `<br><small>${e(r.text)}</small>` : ""}</span>
      <span class="until">${(r.until || r.valid_to) ? `→ ${e(fmtDate(r.until || r.valid_to, lang))}` : "koko vuoden"}</span></li>`;
    const near = a.nearby_count ? `<div class="note">📍 ${e(a.nearby_count)} rajoitusaluetta 2 km:n säteellä</div>` : "";
    if (st.state === "on") {
      return `<div class="alert"><b>⚠️ Paikka on kalastusrajoitusalueella</b><ul>${(a.restrictions || []).map(item).join("")}</ul></div>${near}`;
    }
    return `<div class="okline">✅ Ei rajoitusalueita paikan kohdalla</div>${near}`;
  }

  _render() {
    if (!this.shadowRoot || !this._config || !this._hass) return;
    const hass = this._hass;
    const lang = hass.locale?.language || hass.language || "fi";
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
              <span class="until">${s.until ? `→ ${e(fmtDate(s.until, lang))}` : "koko vuoden"}</span>
            </li>`).join("")
        : `<li class="ok">✅ Ei valtakunnallisia rauhoituksia tänään</li>`;

      let sizes = "";
      if (this._config.show_sizes && out.sizes) {
        const rows = (out.sizes.attributes.sizes || []).map((s) => `
          <li title="${e(s.rule_text || "")}"><span class="name">📏 ${e(s.name)}</span>
          <span>${e(fmtNum(s.cm, lang))} cm${s.note ? ` <small>${e(s.note)}</small>` : ""}</span></li>`).join("");
        sizes = `<h3>Alamitat</h3><ul>${rows}</ul>`;
      }

      const next = out.next && out.next.state && out.next.state !== "unknown"
        ? `<div class="next">Seuraava muutos: <b>${e(fmtDate(out.next.state, lang))}</b></div>` : "";

      const notes = Object.values(out.protected.attributes.notes || {}).flat()
        .map((n) => `<div class="note">ℹ️ ${e(n)}</div>`).join("");

      const bite = this._config.show_bite && out.bite ? this._bite(out, lang) : "";
      const restr = this._config.show_restrictions && out.restriction ? this._restrictions(out.restriction, lang) : "";
      body = `${bite}${restr}<h3>Rauhoitettu tänään</h3><ul>${prot}</ul>${sizes}${next}${notes}`;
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

if (!customElements.get("kalavahti-card")) {
  customElements.define("kalavahti-card", KalavahtiCard);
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
