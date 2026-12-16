/*
 * Kalavahti card — bundled with the Kalavahti integration.
 * Installed and updated together with the integration; no separate resource.
 *
 * Minimal config:
 *   type: custom:kalavahti-card
 *   title: Mökki
 *   entities:
 *     - sensor.mokki_rauhoitetut_lajit
 */
const CARD_VERSION = "0.0.1";

class KalavahtiCard extends HTMLElement {
  setConfig(config) {
    if (!config) throw new Error("Invalid configuration");
    this._config = { title: "Kalavahti", entities: [], ...config };
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 2 + (this._config?.entities?.length || 0);
  }

  static getStubConfig(hass) {
    const entities = Object.keys(hass?.states || {})
      .filter((id) => hass.entities?.[id]?.platform === "kalavahti")
      .slice(0, 4);
    return { title: "Kalavahti", entities };
  }

  _esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[c]);
  }

  _render() {
    if (!this.shadowRoot || !this._config) return;
    const hass = this._hass;
    const rows = (this._config.entities || [])
      .map((id) => {
        const st = hass?.states?.[id];
        if (!st) return `<div class="row missing">${this._esc(id)}</div>`;
        const name = st.attributes.friendly_name || id;
        const unit = st.attributes.unit_of_measurement || "";
        return `<div class="row"><span>${this._esc(name)}</span>
          <b>${this._esc(st.state)}${unit ? " " + this._esc(unit) : ""}</b></div>`;
      })
      .join("");
    const empty = rows
      ? ""
      : `<div class="hint">Lisää Kalavahdin entiteetit kortin asetuksiin.</div>`;

    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 16px; }
        h2 { margin: 0 0 12px; font-size: 1.2em; font-weight: 500; }
        .row { display: flex; justify-content: space-between; gap: 12px; padding: 6px 0;
               border-bottom: 1px solid var(--divider-color); }
        .row:last-of-type { border-bottom: none; }
        .missing { color: var(--error-color); }
        .hint, .footer { color: var(--secondary-text-color); font-size: 0.85em; }
        .footer { margin-top: 12px; }
        a { color: var(--primary-color); }
      </style>
      <ha-card>
        <h2>🎣 ${this._esc(this._config.title)}</h2>
        ${rows}${empty}
        <div class="footer">Tarkista alueelliset rajoitukset:
          <a href="https://kalastusrajoitus.fi/" target="_blank" rel="noopener">kalastusrajoitus.fi</a>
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
    preview: false,
    documentationURL: "https://github.com/PilcQ/ha-kalavahti",
  });
  console.info(`%c KALAVAHTI-CARD %c ${CARD_VERSION} `,
    "color:white;background:#1565c0;font-weight:700", "color:#1565c0");
}
