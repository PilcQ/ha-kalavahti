/*
 * Kalavahti card — bundled with the Kalavahti integration.
 * Installed and updated together with the integration; no separate resource.
 *
 *   type: custom:kalavahti-card
 *   entity: sensor.mokki_rauhoitetut_lajit_tanaan   # any Kalavahti sensor of the location
 *   title: Mökki          # optional, defaults to the location name
 *   show_sizes: true      # optional
 */
const CARD_VERSION = "0.1.0";

const fmtDate = (iso, lang) => {
  if (!iso) return "";
  const d = new Date(`${iso}T12:00:00`);
  return d.toLocaleDateString(lang || "fi", { day: "numeric", month: "numeric", year: "numeric" });
};

class KalavahtiCard extends HTMLElement {
  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("Anna entity: jokin Kalavahdin sensori (esim. rauhoitetut lajit)");
    }
    this._config = { show_sizes: true, ...config };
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
      if ("species" in st.attributes) out.protected = st;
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
          <span>${e(s.cm)} cm${s.note ? ` <small>${e(s.note)}</small>` : ""}</span></li>`).join("");
        sizes = `<h3>Alamitat</h3><ul>${rows}</ul>`;
      }

      const next = out.next && out.next.state && out.next.state !== "unknown"
        ? `<div class="next">Seuraava muutos: <b>${e(fmtDate(out.next.state, lang))}</b></div>` : "";

      const notes = Object.values(out.protected.attributes.notes || {}).flat()
        .map((n) => `<div class="note">ℹ️ ${e(n)}</div>`).join("");

      body = `<h3>Rauhoitettu tänään</h3><ul>${prot}</ul>${sizes}${next}${notes}`;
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
        a { color: var(--primary-color); }
      </style>
      <ha-card>
        <h2>🎣 ${e(title)}</h2>
        ${body}
        <div class="footer">Valtakunnalliset säännöt · Tarkista alueelliset rajoitukset:
          <a href="https://kalastusrajoitus.fi/" target="_blank" rel="noopener">kalastusrajoitus.fi</a>
          · Data: Suomenkalat.fi (CC BY 4.0)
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
