/*
 * Atomberg Home cards for Home Assistant (unofficial).
 *
 * custom:atomberg-purifier-card, custom:atomberg-fan-card, custom:atomberg-lock-card
 * Loaded automatically by the atomberg_home integration. Config:
 *   type: custom:atomberg-purifier-card
 *   device: <Home Assistant device id>   # optional: first matching device if left out
 *   name: Kitchen purifier                # optional
 */

const DOMAIN = "atomberg_home";

const STYLE = `
  :host { display: block; }
  ha-card {
    --ab-bg: #15171a;
    --ab-panel: #1d2024;
    --ab-line: rgba(255,255,255,0.08);
    --ab-text: #f2f2f0;
    --ab-dim: rgba(242,242,240,0.62);
    --ab-faint: rgba(242,242,240,0.38);
    --ab-gold: #e7b54a;
    --ab-teal: #7fd1d8;
    --ab-red: #ff7a6b;
    background: var(--ab-bg);
    color: var(--ab-text);
    border-radius: 28px;
    border: 1px solid rgba(255,255,255,0.06);
    padding: var(--ab-pad, 22px) var(--ab-pad, 22px) 18px;
    overflow: hidden;
    container-type: inline-size;
    font-family: var(--ha-font-family-body, Roboto, system-ui, sans-serif);
  }
  .head { display: flex; align-items: center; gap: 14px; }
  .badge {
    width: 46px; height: 46px; border-radius: 50%; flex: none;
    border: 1px solid rgba(231,181,74,0.45);
    display: grid; place-items: center; color: var(--ab-gold);
  }
  .badge ha-icon { --mdc-icon-size: 22px; }
  .titles { flex: 1; min-width: 0; }
  .over { font-size: 10.5px; letter-spacing: 0.22em; text-transform: uppercase; color: var(--ab-dim); font-weight: 600; }
  .name { font-size: 24px; font-weight: 500; margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .pill { font-size: 12px; color: var(--ab-teal); display: flex; align-items: center; gap: 6px; white-space: nowrap; }
  .pill::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
  .pill.off { color: var(--ab-red); }
  .tabs { display: flex; gap: 26px; margin: 22px 0 0; border-bottom: 1px solid var(--ab-line); }
  .tab { background: none; border: 0; color: var(--ab-dim); font: inherit; font-size: 15px; padding: 0 0 12px; cursor: pointer; position: relative; }
  .tab.on { color: var(--ab-text); }
  .tab.on::after { content: ""; position: absolute; left: 0; right: 0; bottom: -1px; height: 2px; background: var(--ab-gold); border-radius: 2px; }
  .hero { position: relative; display: grid; place-items: center; padding: 18px 0 8px; }
  .hero .side { position: absolute; left: 0; top: 24px; writing-mode: vertical-rl; font-size: 9.5px; letter-spacing: 0.3em; color: var(--ab-faint); text-transform: uppercase; }
  .hero .model { position: absolute; right: 0; bottom: 16px; font-size: 10.5px; letter-spacing: 0.2em; color: var(--ab-dim); text-transform: uppercase; }
  .tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 10px; }
  .tile { background: var(--ab-panel); border: 1px solid var(--ab-line); border-radius: 18px; padding: 16px; cursor: pointer; min-width: 0; }
  .tile .lbl { font-size: 13px; color: var(--ab-dim); }
  .tile .val { font-size: 36px; font-weight: 300; margin: 8px 0 6px; line-height: 1; }
  .tile .val small { font-size: 12px; color: var(--ab-dim); margin-left: 4px; font-weight: 400; }
  .tile .sub { font-size: 12px; color: var(--ab-dim); }
  .teal { color: var(--ab-teal); }
  .gold { color: var(--ab-gold); }
  .row { display: flex; align-items: center; gap: 14px; padding: 16px 2px; border-top: 1px solid var(--ab-line); }
  .row.click { cursor: pointer; }
  .row .ic { color: var(--ab-gold); --mdc-icon-size: 22px; }
  .row .txt { flex: 1; min-width: 0; }
  .row .k { font-size: 12.5px; color: var(--ab-dim); }
  .row .v { font-size: 15.5px; margin-top: 2px; }
  .row .chev { color: var(--ab-dim); }
  .foot { display: flex; align-items: center; justify-content: space-between; padding-top: 14px; border-top: 1px solid var(--ab-line); font-size: 12px; color: var(--ab-dim); line-height: 1.5; }
  .btn { background: transparent; border: 1px solid var(--ab-line); color: var(--ab-text); border-radius: 999px; padding: 9px 16px; font: inherit; font-size: 13px; cursor: pointer; display: inline-flex; gap: 8px; align-items: center; }
  .btn ha-icon { --mdc-icon-size: 16px; }
  .btn.warn { border-color: rgba(231,181,74,0.6); color: var(--ab-gold); }
  .btn:disabled { opacity: 0.4; cursor: default; }
  .sec { font-size: 10.5px; letter-spacing: 0.22em; text-transform: uppercase; color: var(--ab-dim); margin: 20px 0 10px; font-weight: 600; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .chip { background: var(--ab-panel); border: 1px solid var(--ab-line); color: var(--ab-text); border-radius: 999px; padding: 8px 13px; font: inherit; font-size: 13px; cursor: pointer; }
  .chip.on { border-color: var(--ab-gold); color: var(--ab-gold); background: rgba(231,181,74,0.08); }
  .chip:disabled { opacity: 0.4; cursor: default; }
  .toggle { display: flex; align-items: center; justify-content: space-between; padding: 13px 2px; border-top: 1px solid var(--ab-line); gap: 12px; }
  .toggle .k { font-size: 14.5px; }
  .toggle .h { font-size: 12px; color: var(--ab-dim); margin-top: 2px; }
  .sw { width: 44px; height: 26px; border-radius: 13px; background: #34383e; border: 0; position: relative; cursor: pointer; flex: none; transition: background .2s; }
  .sw::after { content: ""; position: absolute; top: 3px; left: 3px; width: 20px; height: 20px; border-radius: 50%; background: #c9c9c6; transition: transform .2s, background .2s; }
  .sw.on { background: rgba(231,181,74,0.35); }
  .sw.on::after { transform: translateX(18px); background: var(--ab-gold); }
  .sw:disabled { opacity: 0.4; cursor: default; }
  input[type=range] { width: 100%; accent-color: var(--ab-gold); }
  .rangehead { display: flex; justify-content: space-between; font-size: 14px; margin-bottom: 6px; }
  .bars { display: grid; gap: 12px; }
  .bar .top { display: flex; justify-content: space-between; font-size: 13.5px; margin-bottom: 6px; }
  .bar .track { height: 6px; border-radius: 3px; background: #2b2f34; overflow: hidden; }
  .bar .fill { height: 100%; border-radius: 3px; background: var(--ab-teal); }
  .bar.low .fill { background: var(--ab-gold); }
  .bar.crit .fill { background: var(--ab-red); }
  .bar.low .pct { color: var(--ab-gold); }
  .bar.crit .pct { color: var(--ab-red); }
  .stats { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .stat { background: var(--ab-panel); border: 1px solid var(--ab-line); border-radius: 16px; padding: 14px; }
  .stat .lbl { font-size: 12px; color: var(--ab-dim); }
  .stat .val { font-size: 22px; font-weight: 300; margin-top: 6px; }
  .stat .val small { font-size: 12px; color: var(--ab-dim); margin-left: 3px; }
  .ok { color: var(--ab-teal); }
  .bad { color: var(--ab-red); }
  .tagline { text-align: center; font-size: 10px; letter-spacing: 0.3em; color: var(--ab-faint); margin-top: 14px; text-transform: uppercase; }
  .empty { padding: 24px 0; color: var(--ab-dim); font-size: 14px; line-height: 1.5; }
  .water { transition: transform 1.8s cubic-bezier(.3,.7,.2,1); }
  .wave { animation: wave 6s linear infinite; }
  .wave.b { animation-duration: 9s; animation-direction: reverse; opacity: .55; }
  .filling .wave { animation-duration: 2.2s; }
  .filling .wave.b { animation-duration: 3.4s; }
  .bubble { opacity: 0; }
  .filling .bubble { animation: rise 2.6s ease-in infinite; }
  .filling .bubble:nth-child(2) { animation-delay: .9s; }
  .filling .bubble:nth-child(3) { animation-delay: 1.7s; }
  @keyframes wave { to { transform: translateX(-140px); } }
  @keyframes rise { 0% { opacity: 0; transform: translateY(0); } 20% { opacity: .7; } 100% { opacity: 0; transform: translateY(-90px); } }
  .hero svg [data-more], .hero svg [data-open] { cursor: pointer; }
  .inflow { stroke-dasharray: 3 7; opacity: 0; }
  .filling .inflow { opacity: 1; animation: flow .8s linear infinite; }
  @keyframes flow { to { stroke-dashoffset: -10; } }
  .internals { animation: openup .45s cubic-bezier(.2,.8,.2,1) both; transform-box: fill-box; transform-origin: center; }
  .cart-fill { animation: grow 1.1s .15s cubic-bezier(.2,.8,.2,1) both; transform-box: fill-box; transform-origin: bottom; }
  @keyframes openup { from { opacity: 0; transform: scale(.92); } to { opacity: 1; transform: none; } }
  @keyframes grow { from { transform: scaleY(0); } to { transform: scaleY(1); } }
  .fanspin { transform-origin: 100px 100px; animation: spin var(--spin, 0s) linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .art { display: block; width: 100%; height: auto; max-width: var(--art-max, 300px); }
  .art.pur { --art-max: 340px; min-width: 220px; }
  .art.fan { --art-max: 220px; }
  .art.lock { --art-max: 170px; }
  .ov { display: grid; grid-template-columns: minmax(0, 1fr); }
  .ovbody { min-width: 0; }
  @container (min-width: 640px) {
    .ov { grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr); gap: 28px; align-items: center; }
    .ov .tiles { margin-top: 0; }
    .art.pur { --art-max: 400px; }
    .hero .side { display: none; }
  }
  @container (max-width: 380px) {
    .hero .side { display: none; }
    .tabs { gap: 18px; }
    .tile { padding: 12px; border-radius: 14px; }
    .tile .val { font-size: 28px; }
    .name { font-size: 20px; }
  }
  @container (max-width: 300px) {
    .tiles { grid-template-columns: 1fr; }
  }
  @media (prefers-reduced-motion: reduce) { .fanspin, .wave, .bubble, .inflow, .internals, .cart-fill { animation: none !important; } .water { transition: none; } }
`;

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const UNAVAILABLE = ["unavailable", "unknown", undefined, null, ""];

/** Map translation_key -> entity_id for one device of this integration. */
function deviceEntities(hass, deviceId) {
  const out = {};
  for (const [id, e] of Object.entries(hass.entities || {})) {
    if (e.platform === DOMAIN && e.device_id === deviceId && e.translation_key) out[e.translation_key] = id;
  }
  return out;
}

/** Atomberg devices that have an entity with this translation_key. */
function devicesWith(hass, key) {
  const ids = [];
  for (const e of Object.values(hass.entities || {})) {
    if (e.platform === DOMAIN && e.translation_key === key && e.device_id && !ids.includes(e.device_id)) ids.push(e.device_id);
  }
  return ids;
}

class AtombergBaseCard extends HTMLElement {
  static deviceKey = "";

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "overview";
    this._sig = "";
    this._armed = null;
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this.shadowRoot.addEventListener("change", (ev) => this._onChange(ev));
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "device", selector: { device: { integration: DOMAIN } } },
        { name: "name", selector: { text: {} } },
      ],
    };
  }

  static getStubConfig(hass) {
    const dev = devicesWith(hass, this.deviceKey)[0];
    return dev ? { device: dev } : {};
  }

  setConfig(config) {
    this._config = { ...(config || {}) };
    this._sig = "";
    if (this._hass) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  get deviceId() {
    return this._config?.device || devicesWith(this._hass, this.constructor.deviceKey)[0];
  }

  // --- state helpers -------------------------------------------------------
  st(key) {
    const id = this._ents?.[key];
    return id ? this._hass.states[id] : undefined;
  }
  has(key) {
    const s = this.st(key);
    return !!s && s.state !== "unavailable";
  }
  val(key) {
    const s = this.st(key);
    return s && !UNAVAILABLE.includes(s.state) ? s.state : undefined;
  }
  num(key) {
    const v = parseFloat(this.val(key));
    return Number.isFinite(v) ? v : undefined;
  }
  fmt(key, fallback = "–") {
    const s = this.st(key);
    if (!s || UNAVAILABLE.includes(s.state)) return fallback;
    return this._hass.formatEntityState ? this._hass.formatEntityState(s) : s.state;
  }
  optionLabel(key, option) {
    const s = this.st(key);
    if (s && this._hass.formatEntityState) {
      return this._hass.formatEntityState({ ...s, state: option });
    }
    return option;
  }
  call(domain, service, key, data = {}) {
    const entity_id = this._ents[key];
    if (!entity_id) return;
    this._hass.callService(domain, service, { entity_id, ...data });
  }
  more(key) {
    const entityId = this._ents[key];
    if (!entityId) return;
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
  }

  // --- rendering -----------------------------------------------------------
  _render() {
    if (!this._hass || !this._config) return;
    const dev = this.deviceId;
    this._ents = dev ? deviceEntities(this._hass, dev) : {};
    const watched = Object.values(this._ents).map((id) => {
      const s = this._hass.states[id];
      return s ? `${s.state}|${JSON.stringify(s.attributes)}` : "";
    });
    const sig = [dev, this._tab, this._armed, this._filling, this._open, JSON.stringify(this._config), ...watched].join("~");
    if (sig === this._sig) return;
    this._sig = sig;

    const device = dev ? this._hass.devices?.[dev] : undefined;
    let body;
    if (!dev || !Object.keys(this._ents).length) {
      body = `<div class="empty">No ${esc(this.constructor.kind)} found from the Atomberg Home integration. Pick one with <b>device:</b> in the card settings.</div>`;
    } else {
      body = this.body(device);
    }
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card>${body}</ha-card>`;
  }

  header(device, over, icon, tabs) {
    const name = this._config.name || device?.name_by_user || device?.name || "Atomberg";
    const online = this.val("online");
    const local = this.localSeen();
    let pill = "";
    if (online === "off") pill = `<div class="pill off">Offline</div>`;
    else if (local) pill = `<div class="pill">Local</div>`;
    else if (online === "on") pill = `<div class="pill">Cloud</div>`;
    const tabHtml = tabs
      ? `<div class="tabs">${tabs
          .map(([id, label]) => `<button class="tab ${this._tab === id ? "on" : ""}" data-tab="${id}">${label}</button>`)
          .join("")}</div>`
      : "";
    return `<div class="head">
        <div class="badge"><ha-icon icon="${icon}"></ha-icon></div>
        <div class="titles"><div class="over">${esc(over)}</div><div class="name">${esc(name)}</div></div>
        ${pill}
      </div>${tabHtml}`;
  }

  localSeen() {
    return false;
  }

  toggleRow(key, label, hint = "") {
    if (!this.st(key)) return "";
    const on = this.val(key) === "on";
    const dis = !this.has(key);
    return `<div class="toggle"><div><div class="k">${esc(label)}</div>${hint ? `<div class="h">${esc(hint)}</div>` : ""}</div>
      <button class="sw ${on ? "on" : ""}" data-toggle="${key}" ${dis ? "disabled" : ""} aria-pressed="${on}" aria-label="${esc(label)}"></button></div>`;
  }

  selectChips(key) {
    const s = this.st(key);
    if (!s) return "";
    const dis = !this.has(key);
    return `<div class="chips">${(s.attributes.options || [])
      .map(
        (o) =>
          `<button class="chip ${s.state === o ? "on" : ""}" data-select="${key}" data-option="${esc(o)}" ${dis ? "disabled" : ""}>${esc(
            this.optionLabel(key, o)
          )}</button>`
      )
      .join("")}</div>`;
  }

  _onClick(ev) {
    const t = ev.target.closest("button, [data-more], [data-open]");
    if (!t) return;
    const d = t.dataset;
    if (d.tab) {
      this._tab = d.tab;
      this._render();
    } else if (d.toggle) {
      this.call("switch", "toggle", d.toggle);
    } else if (d.select) {
      this.call("select", "select_option", d.select, { option: d.option });
    } else if (d.open) {
      this._open = !this._open;
      this._render();
    } else if (d.more) {
      this.more(d.more);
    } else if (d.press) {
      // Two taps: first arms, second presses (no accidental presses).
      if (this._armed === d.press) {
        this._armed = null;
        this.call("button", "press", d.press);
      } else {
        this._armed = d.press;
        clearTimeout(this._armTimer);
        this._armTimer = setTimeout(() => {
          this._armed = null;
          this._render();
        }, 4000);
      }
      this._render();
    } else {
      this.onAction?.(d);
    }
  }

  _onChange(ev) {
    this.onChange?.(ev.target);
  }
}

// ---------------------------------------------------------------------------
// Purifier

const FILTERS = [
  ["health_pre_filter", "Pre-filter", "PRE"],
  ["health_sediment_filter", "Inline sediment", "SED"],
  ["health_pre_carbon_filter", "Pre-carbon", "CARB"],
  ["health_ro_membrane", "RO membrane", "RO"],
  ["health_uf_membrane", "UF membrane", "UF"],
  ["health_uv_lamp", "UV lamp", "UV"],
  ["health_pump", "Pump", "PUMP"],
  ["health_alkaliser", "Alkaliser", "ALK"],
];

// Body interior used for the water: x 31..169, y 9..235.
const TANK_TOP = 9;
const TANK_H = 226;
// Measured on an Intellon W2 (2026-12-10): empty to full 8 L in 13 min 54 s,
// water flowing 16 s after the purifier reports filling.
const FILL_RATE = 0.58; // L/min
const FILL_DELAY_S = 16;
const FILL_CAP = 0.97; // the estimate stops here; the purifier says when it is full
const healthColor = (pct) =>
  pct === undefined ? "#50565d" : pct <= 10 ? "#ff7a6b" : pct <= 25 ? "#e7b54a" : "#7fd1d8";

/** The pre-filter sits on the inlet line, between the tap and the purifier. */
function preFilter(filters) {
  const f = filters.find(([k]) => k === "health_pre_filter");
  if (!f) return `<path d="M-20 176 V222" stroke="#5a6067" stroke-width="5"/>`;
  const pct = f[2];
  const v = pct === undefined ? 0 : Math.max(0, Math.min(100, pct));
  const fh = (40 * v) / 100;
  return `<g data-more="health_pre_filter" aria-label="Pre-filter ${pct === undefined ? "unknown" : Math.round(v) + "%"}">
    <rect x="-31" y="174" width="22" height="50" rx="9" fill="#101214" stroke="#4a5057"/>
    <rect class="cart-fill" x="-28" y="${221 - fh}" width="16" height="${fh}" rx="6" fill="${healthColor(pct)}" opacity=".85"/>
    <text x="11" y="203" text-anchor="middle" font-size="11" font-weight="500" fill="${pct === undefined ? "#9aa0a6" : healthColor(pct)}">${pct === undefined ? "–" : Math.round(v) + "%"}</text>
    <text x="-42" y="199" text-anchor="middle" font-size="7" letter-spacing=".5" fill="#d6d6d3" transform="rotate(-90 -42 199)">PRE-FILTER</text>
  </g>`;
}

/** The purifier opened up: one cartridge per filter, filled to its health %. */
function internals(filters) {
  const W = 24, H = 68, cols = [42, 72, 102, 132], rows = [16, 114];
  // The pre-filter is drawn outside, on the inlet line; the rest sit inside, 4 + 3.
  const carts = filters
    .filter(([k]) => k !== "health_pre_filter")
    .map(([key, short, pct], i) => {
      const x = cols[i % 4], y = rows[Math.floor(i / 4)];
      const v = pct === undefined ? 0 : Math.max(0, Math.min(100, pct));
      const color = healthColor(pct);
      const fh = ((H - 6) * v) / 100;
      return `<g data-more="${key}" aria-label="${esc(short)} ${pct === undefined ? "unknown" : Math.round(v) + "%"}">
        <rect x="${x}" y="${y}" width="${W}" height="${H}" rx="11" fill="#101214" stroke="#4a5057"/>
        <rect class="cart-fill" x="${x + 3}" y="${y + H - 3 - fh}" width="${W - 6}" height="${fh}" rx="8" fill="${color}" opacity=".85" style="animation-delay:${0.1 + i * 0.06}s"/>
        <text x="${x + W / 2}" y="${y + H + 12}" text-anchor="middle" font-size="11" font-weight="500" fill="${pct === undefined ? "#9aa0a6" : color}">${pct === undefined ? "–" : Math.round(v) + "%"}</text>
        <text x="${x + W / 2}" y="${y + H + 21}" text-anchor="middle" font-size="7" letter-spacing=".5" fill="#d6d6d3">${esc(short)}</text>
      </g>`;
    })
    .join("");
  return `<g class="internals"><rect x="34" y="12" width="132" height="220" rx="13" fill="#15171a" opacity=".72" data-open="1"/>${carts}
    <text x="100" y="228" text-anchor="middle" font-size="7" letter-spacing="1.2" fill="#9aa0a6" data-open="1">TAP TO CLOSE</text></g>`;
}

function purifierSvg(tds, filling, inTds, open, filters) {
  // Two copies of a wave, 140 px period, wide enough to slide left forever.
  const wave = (y, amp) => {
    let d = `M0 ${y}`;
    for (let i = 0; i < 6; i++) d += ` q 35 ${-amp} 70 0 t 70 0`;
    return d + ` V 260 H 0 Z`;
  };
  return `<svg class="art pur${filling ? " filling" : ""}" viewBox="-52 0 252 250" role="img" aria-label="Water purifier">
    <defs>
      <clipPath id="pbody"><rect x="31" y="9" width="138" height="226" rx="15"/></clipPath>
      <linearGradient id="pw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3fb3be" stop-opacity=".75"/><stop offset="1" stop-color="#0d4249" stop-opacity=".95"/></linearGradient>
      <linearGradient id="pb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a2e33"/><stop offset="1" stop-color="#121417"/></linearGradient>
      <linearGradient id="pt" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a2f35" stop-opacity=".92"/><stop offset="1" stop-color="#16191c" stop-opacity=".92"/></linearGradient>
      <radialGradient id="pr" cx="0.5" cy="0.4" r="0.6"><stop offset="0" stop-color="#23272c"/><stop offset="1" stop-color="#0e1012"/></radialGradient>
    </defs>
    <ellipse cx="100" cy="240" rx="70" ry="7" fill="#000" opacity="0.5"/>
    <g data-more="input_tds" aria-label="Incoming water">
      <rect x="-51" y="92" width="72" height="36" rx="18" fill="#1d2024" stroke="#33383e"/>
      <text x="-39" y="106" font-size="7.5" letter-spacing="1" fill="#b4b9be">IN</text>
      <text x="-39" y="120" font-size="14" fill="#f2f2f0">${esc(inTds)}<tspan font-size="7.5" fill="#b4b9be"> ppm</tspan></text>
      <rect x="-50" y="134" width="8" height="34" rx="2" fill="#26292d" stroke="#3a3f45"/>
      <rect x="-42" y="146" width="12" height="9" rx="2" fill="#6f757c"/>
      <rect x="-37" y="137" width="3" height="9" fill="#8d9298"/>
      <rect x="-44" y="134" width="17" height="4" rx="2" fill="#e7b54a"/>
    </g>
    <path d="M-30 150.5 H-20 V176" fill="none" stroke="#5a6067" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
    <path class="inflow" d="M-30 150.5 H-20 V176" fill="none" stroke="#9fe3ea" stroke-width="2" stroke-linecap="round"/>
    <path d="M-20 222 V228 H31" fill="none" stroke="#5a6067" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
    <path class="inflow" d="M-20 222 V228 H31" fill="none" stroke="#9fe3ea" stroke-width="2" stroke-linecap="round"/>
    ${preFilter(filters)}
    <rect x="30" y="8" width="140" height="228" rx="16" fill="url(#pb)" stroke="#3a3f45" data-open="1"/>
    <g clip-path="url(#pbody)">
      <g class="water" id="water" style="transform: translateY(${TANK_H}px)">
        <g transform="translate(0 ${TANK_TOP})">
          <path class="wave b" d="${wave(0, 5)}" fill="url(#pw)"/>
          <path class="wave" d="${wave(3, 4)}" fill="url(#pw)" stroke="#a8edf2" stroke-opacity=".55" stroke-width="1"/>
          <g><circle class="bubble" cx="70" cy="200" r="2.2" fill="#9fe3ea"/><circle class="bubble" cx="118" cy="214" r="1.6" fill="#9fe3ea"/><circle class="bubble" cx="96" cy="222" r="2.6" fill="#9fe3ea"/></g>
        </g>
      </g>
    </g>
    ${open ? internals(filters) : `<g data-open="1">
    <rect x="40" y="18" width="120" height="78" rx="9" fill="url(#pt)" stroke="#3a4046"/>
    <circle cx="100" cy="88" r="44" fill="url(#pr)" stroke="#5a6067" stroke-width="2"/>
    <circle cx="100" cy="88" r="38" fill="none" stroke="#2f3439"/>
    <text x="100" y="74" text-anchor="middle" font-size="8" letter-spacing="1.2" fill="#b4b9be">OUTPUT TDS</text>
    <text x="100" y="100" text-anchor="middle" font-size="27" fill="#f2f2f0" font-weight="300">${esc(tds)}</text>
    <text x="100" y="112" text-anchor="middle" font-size="8" fill="#b4b9be">ppm</text>
    <rect x="95" y="132" width="10" height="20" rx="4" fill="#8d9298"/>
    <circle cx="100" cy="186" r="2" fill="#e7b54a"/>
    <path d="M58 214 H142" stroke="#2f3439" stroke-width="2" stroke-linecap="round"/>
    <text x="100" y="228" text-anchor="middle" font-size="7" letter-spacing="1.2" fill="#9aa0a6">TAP TO OPEN</text>
    </g>`}
    <circle cx="31" cy="228" r="3.5" fill="#1d2024" stroke="#e7b54a" stroke-width="1.2"/>
  </svg>`;
}

class AtombergPurifierCard extends AtombergBaseCard {
  static deviceKey = "input_tds";
  static kind = "water purifier";

  static getConfigForm() {
    const form = super.getConfigForm();
    form.schema.push({ name: "tank_capacity", selector: { number: { min: 1, max: 30, step: 0.5, unit_of_measurement: "L" } } });
    form.schema.push({ name: "fill_rate", selector: { number: { min: 0.1, max: 5, step: 0.01, unit_of_measurement: "L/min" } } });
    return form;
  }

  localSeen() {
    return this.has("tank_level") || this.has("skip_flow_check");
  }

  connectedCallback() {
    this._sig = "";
    this._render();
  }

  /** A reading rounded to a whole number, or a dash. */
  whole(key) {
    const v = this.num(key);
    return v === undefined ? "–" : String(Math.round(v));
  }

  cap() {
    return Number(this._config.tank_capacity) || 8;
  }

  /** Litres per minute while filling (measured on an Intellon W2: 8 L in 13 min 54 s). */
  rate() {
    return Number(this._config.fill_rate) || FILL_RATE;
  }

  /**
   * Where the water is while the purifier fills, worked out by the card.
   * The purifier's own tank estimate can't be trusted here: after a power cut it
   * restarts at 8 L even with an empty tank, and it runs past 8 L while filling.
   * So the card starts from the level before the fill (or empty when that is
   * unknown or reads full) and adds the measured fill rate since filling began.
   * Returns { litres, fraction, remainingS } or undefined when not filling.
   */
  fillEstimate(now = Date.now()) {
    if (!this._filling) return undefined;
    const st = this.st("filling");
    const since = st ? Date.parse(st.last_changed) : NaN;
    const start = Number.isFinite(since) ? since : (this._fillSeen ??= now);
    const cap = this.cap();
    const rate = this.rate();
    const flowMin = Math.max(0, now - start - FILL_DELAY_S * 1000) / 60000;
    const reported = this.num("tank_level");
    let from = reported === undefined ? 0 : reported - rate * flowMin;
    if (from < 0 || from >= cap - 0.3) from = 0;
    const top = cap * FILL_CAP;
    const litres = Math.min(top, from + rate * flowMin);
    const toFull = Math.max(0, (cap - litres) / rate) * 60 + (now < start + FILL_DELAY_S * 1000 ? (start + FILL_DELAY_S * 1000 - now) / 1000 : 0);
    return { litres, fraction: litres / cap, rampS: Math.max(0, ((top - litres) / rate) * 60), toFullS: toFull };
  }

  /** Tank fill 0..1: tank level / capacity (Intellon: 8 L), or full when the purifier says so. */
  level() {
    const est = this.fillEstimate();
    if (est) return est.fraction;
    if (this.val("tank_full") === "on") return 1;
    const l = this.num("tank_level");
    if (l === undefined) return undefined;
    return Math.max(0, Math.min(1, l / this.cap()));
  }

  fillLabel(est) {
    if (!est) return "";
    const min = Math.ceil(est.toFullS / 60);
    return `Filling ${est.litres.toFixed(1)} L · about ${min} min to full`;
  }

  _render() {
    if (this._hass && this._config) {
      const dev = this.deviceId;
      this._ents = dev ? deviceEntities(this._hass, dev) : {};
      const lvl = this.level();
      if (this.has("filling")) {
        // The purifier says when it is purifying into the tank.
        clearTimeout(this._fillTimer);
        this._filling = this.val("filling") === "on";
      } else if (lvl !== undefined && this._lastLevel !== undefined && lvl > this._lastLevel + 0.001) {
        this._filling = true;
        clearTimeout(this._fillTimer);
        // Keep the filling look until the level stops rising for a while.
        this._fillTimer = setTimeout(() => {
          this._filling = false;
          this._sig = "";
          this._render();
        }, 90000);
      } else if (lvl !== undefined && this._lastLevel !== undefined && lvl < this._lastLevel - 0.001) {
        this._filling = false;
      }
      if (lvl !== undefined) this._lastLevel = lvl;
    }
    if (!this._filling) this._fillSeen = undefined;
    const before = this._sig;
    super._render();
    if (this._sig === before) return;
    const water = this.shadowRoot.getElementById("water");
    // Not on the page yet: animate once it is (connectedCallback).
    if (!water || !this.isConnected) return;
    const y = (f) => `translateY(${(1 - f) * TANK_H}px)`;
    const est = this.fillEstimate();
    clearInterval(this._fillTick);
    if (est) {
      // Filling: put the water where it is now, then let it rise at the real
      // fill speed (linear) until just under full. The purifier says when it is full.
      const top = FILL_CAP;
      water.style.transition = "none";
      water.style.transform = y(est.fraction);
      water.getBoundingClientRect();
      requestAnimationFrame(() => {
        water.style.transition = `transform ${est.rampS.toFixed(1)}s linear`;
        water.style.transform = y(top);
      });
      this._shownLevel = est.fraction;
      // Keep the "min to full" text current without redrawing the card.
      this._fillTick = setInterval(() => {
        const label = this.shadowRoot.getElementById("filltxt");
        const e = this.fillEstimate();
        if (label && e) label.textContent = this.fillLabel(e);
      }, 15000);
      return;
    }
    const lvl = this.level() ?? 0;
    // Start where the water was last shown (empty on first load), then rise or fall to the new level.
    const from = this._shownLevel ?? 0;
    water.style.transition = "";
    water.style.transform = y(from);
    water.getBoundingClientRect();
    requestAnimationFrame(() => {
      water.style.transform = y(lvl);
    });
    this._shownLevel = lvl;
  }

  disconnectedCallback() {
    clearInterval(this._fillTick);
  }

  body(device) {
    const head = this.header(device, "Water purifier", "mdi:water-outline", [
      ["overview", "Overview"],
      ["controls", "Controls"],
      ["insights", "Insights"],
    ]);
    const tab = this._tab === "controls" ? this.controls() : this._tab === "insights" ? this.insights() : this.overview(device);
    return `${head}${tab}`;
  }

  overview(device) {
    const out = this.whole("tank_tds");
    const model = device?.model_id || device?.model || "";
    const last = this.st("last_report");
    const lastDate = last && !UNAVAILABLE.includes(last.state) ? new Date(last.state) : null;
    const lastTxt =
      lastDate && !isNaN(lastDate)
        ? lastDate.toLocaleTimeString(this._hass.locale?.language || undefined, { hour: "numeric", minute: "2-digit" })
        : "–";
    const faults = this.faultLine();
    return `<div class="ov">
      <div class="hero">
        <div class="side">Designed around your water</div>
        ${purifierSvg(
          out,
          this._filling,
          this.whole("input_tds"),
          this._open,
          FILTERS.filter(([k]) => this.st(k)).map(([k, , short]) => [k, short, this.num(k)])
        )}
        ${model ? `<div class="model">${esc(model)}</div>` : ""}
      </div><div class="ovbody">
      <div class="tiles">
        <div class="tile" data-more="input_tds"><div class="lbl">Incoming water</div>
          <div class="val">${esc(this.whole("input_tds"))}<small>ppm</small></div><div class="sub">Input TDS</div></div>
        <div class="tile" data-more="tank_tds"><div class="lbl">Purified water</div>
          <div class="val teal">${esc(out)}<small>ppm</small></div><div class="sub">Output TDS</div></div>
      </div>
      <div style="height:12px"></div>
      <button class="row click" data-tab="controls" style="width:100%;background:none;border-left:0;border-right:0;border-bottom:0;color:inherit;font:inherit;text-align:left">
        <ha-icon class="ic" icon="mdi:creation-outline"></ha-icon>
        <div class="txt"><div class="k">Purification mode</div><div class="v">${esc(this.fmt("mode", this.fmt("current_mode")))}</div></div>
        <ha-icon class="chev" icon="mdi:chevron-right"></ha-icon>
      </button>
      ${faults}
      <div class="foot"><div>${this.localSeen() ? "Local connection" : "Cloud connection"}<br>Last report ${esc(lastTxt)}</div>
        ${
          this._filling
            ? `<div style="text-align:right">Tank<br><span class="gold" id="filltxt">${esc(this.fillLabel(this.fillEstimate()))}</span></div>`
            : this.st("tank_level")
            ? `<div style="text-align:right">Tank<br><span class="gold">${esc(this.val("tank_full") === "on" ? "Full" : this.fmt("tank_level"))}</span></div>`
            : ""
        }</div>
      </div></div>
      <div class="tagline">Local by nature</div>`;
  }

  faultLine() {
    const problems = [
      ["filter_choke", "Filter choked"],
      ["valve_fault", "Valve fault"],
      ["system_problem", "System problem"],
      ["no_water", "No inlet water"],
    ].filter(([k]) => this.val(k) === "on");
    if (!problems.length) return "";
    return `<div class="row"><ha-icon class="ic bad" icon="mdi:alert-circle-outline"></ha-icon>
      <div class="txt"><div class="k">Needs attention</div><div class="v bad">${problems.map((p) => esc(p[1])).join(", ")}</div></div></div>`;
  }

  controls() {
    const thr = this.st("tds_threshold");
    const thrVal = this.num("tds_threshold");
    return `
      <div class="sec">Purification mode</div>${this.selectChips("mode")}
      ${this.st("fallback_mode") ? `<div class="sec">Fallback mode</div>${this.selectChips("fallback_mode")}` : ""}
      ${
        thr
          ? `<div class="sec">TDS threshold</div>
        <div class="rangehead"><span>UF below, RO above</span><span class="gold" id="thrv">${thrVal ?? "–"} ppm</span></div>
        <input type="range" data-number="tds_threshold" min="${thr.attributes.min ?? 100}" max="${thr.attributes.max ?? 300}" step="${
              thr.attributes.step ?? 1
            }" value="${thrVal ?? 200}" ${this.has("tds_threshold") ? "" : "disabled"} aria-label="TDS threshold">`
          : ""
      }
      <div class="sec">Settings</div>
      ${this.toggleRow("skip_flow_check", "Skip flow check", "Local network only")}
      ${this.toggleRow("idle_sleep", "Display idle sleep")}
      ${this.toggleRow("sleep_mode", "Sleep window", this.sleepWindow())}`;
  }

  sleepWindow() {
    const a = this.val("sleep_start");
    const b = this.val("sleep_stop");
    return a && b ? `${a.slice(0, 5)} to ${b.slice(0, 5)}` : "";
  }

  insights() {
    const bars = FILTERS.filter(([k]) => this.st(k))
      .map(([k, label]) => {
        const v = this.num(k);
        const cls = v === undefined ? "" : v <= 10 ? "crit" : v <= 25 ? "low" : "";
        return `<div class="bar ${cls}" data-more="${k}"><div class="top"><span>${esc(label)}</span><span class="pct">${
          v === undefined ? "–" : `${Math.round(v)}%`
        }</span></div><div class="track"><div class="fill" style="width:${Math.max(0, Math.min(100, v ?? 0))}%"></div></div></div>`;
      })
      .join("");
    const stat = (k, label) =>
      this.st(k) ? `<div class="stat" data-more="${k}"><div class="lbl">${esc(label)}</div><div class="val">${esc(this.fmt(k))}</div></div>` : "";
    const okBad = (k, label) =>
      this.st(k) ? `<div class="stat" data-more="${k}"><div class="lbl">${esc(label)}</div><div class="val ${this.val(k) === "on" ? "bad" : "ok"}">${
        this.val(k) === "on" ? "Check" : this.val(k) === "off" ? "OK" : "–"
      }</div></div>` : "";
    return `
      ${bars ? `<div class="sec">Filter health</div><div class="bars">${bars}</div>` : ""}
      <div class="sec">Usage</div>
      <div class="stats">${stat("lifetime_consumption", "Lifetime water")}${stat("water_saved", "Water saved")}${stat("uv_runtime", "UV runtime")}${stat(
      "tank_level",
      "Tank level"
    )}</div>
      <div class="sec">Health checks</div>
      <div class="stats">${okBad("filter_choke", "Filters")}${okBad("no_water", "Inlet water")}${okBad("valve_fault", "Valve")}${okBad(
      "system_problem",
      "System"
    )}</div>`;
  }

  onChange(el) {
    if (el.dataset.number) {
      this.call("number", "set_value", el.dataset.number, { value: Number(el.value) });
    }
  }
}

// ---------------------------------------------------------------------------
// Fan

function fanSvg(on, speed) {
  const dur = on && speed ? `${(2.4 / speed).toFixed(2)}s` : "0s";
  const blade = (r) =>
    `<path transform="rotate(${r} 100 100)" d="M100 100 C 96 70, 104 30, 122 22 C 134 18, 136 34, 128 52 C 120 72, 108 88, 100 100 Z" fill="${
      on ? "#3a3f45" : "#2a2d31"
    }" stroke="#50565d"/>`;
  return `<svg class="art fan" viewBox="0 0 200 200" aria-hidden="true">
    <circle cx="100" cy="100" r="92" fill="#111315" stroke="#26292d"/>
    <g class="fanspin" style="--spin:${dur}">${blade(0)}${blade(120)}${blade(240)}</g>
    <circle cx="100" cy="100" r="20" fill="#1d2024" stroke="${on ? "#e7b54a" : "#50565d"}" stroke-width="2"/>
    <circle cx="100" cy="100" r="4" fill="${on ? "#e7b54a" : "#50565d"}"/>
  </svg>`;
}

class AtombergFanCard extends AtombergBaseCard {
  static deviceKey = "fan";
  static kind = "fan";

  localSeen() {
    return false;
  }

  body(device) {
    const head = this.header(device, "Ceiling fan", "mdi:ceiling-fan", [
      ["overview", "Overview"],
      ["light", "Light"],
      ["insights", "Insights"],
    ]);
    const tab = this._tab === "light" ? this.light() : this._tab === "insights" ? this.insights() : this.overview(device);
    return `${head}${tab}`;
  }

  speed() {
    const f = this.st("fan");
    const pct = f?.attributes?.percentage;
    const step = f?.attributes?.percentage_step || 100 / 6;
    return f?.state === "on" && pct ? Math.round(pct / step) : 0;
  }

  overview(device) {
    const f = this.st("fan");
    const on = f?.state === "on";
    const speed = this.speed();
    const count = Math.round(100 / (f?.attributes?.percentage_step || 100 / 6));
    const sleep = f?.attributes?.preset_mode === "sleep";
    const dis = !this.has("fan") ? "disabled" : "";
    const speeds = Array.from({ length: count }, (_, i) => i + 1)
      .map((n) => `<button class="chip ${on && speed === n && !sleep ? "on" : ""}" data-speed="${n}" ${dis}>${n}</button>`)
      .join("");
    const hasDir = (f?.attributes?.supported_features ?? 0) & 4;
    const model = device?.model_id || device?.model || "";
    return `<div class="ov">
      <div class="hero">
        <div class="side">Moves air, quietly</div>
        ${fanSvg(on, sleep ? 1 : speed)}
        ${model ? `<div class="model">${esc(model)}</div>` : ""}
      </div><div class="ovbody">
      <div class="tiles">
        <div class="tile" data-fanpower="1"><div class="lbl">Fan</div><div class="val ${on ? "gold" : ""}">${on ? "On" : "Off"}</div><div class="sub">Tap to turn ${
          on ? "off" : "on"
        }</div></div>
        <div class="tile" data-more="fan"><div class="lbl">Speed</div><div class="val teal">${on ? (sleep ? "Sleep" : speed || "–") : "–"}</div><div class="sub">of ${count}</div></div>
      </div>
      <div class="sec">Speed</div><div class="chips">${speeds}
        <button class="chip ${sleep && on ? "on" : ""}" data-sleep="1" ${dis}>Sleep</button></div>
      ${this.st("fan_timer") ? `<div class="sec">Timer</div>${this.selectChips("fan_timer")}` : ""}
      ${
        hasDir
          ? `<div class="toggle"><div><div class="k">Reverse</div><div class="h">Winter mode</div></div><button class="sw ${
              f.attributes.direction === "reverse" ? "on" : ""
            }" data-reverse="1" ${dis} aria-label="Reverse"></button></div>`
          : ""
      }
      ${this.toggleRow("buzzer", "Buzzer")}</div></div>`;
  }

  light() {
    const l = this.st("fan_light");
    if (!l) return `<div class="empty">This fan has no light.</div>`;
    const on = l.state === "on";
    const dis = !this.has("fan_light") ? "disabled" : "";
    const modes = l.attributes.supported_color_modes || [];
    const bri = l.attributes.brightness ? Math.round((l.attributes.brightness / 255) * 100) : 0;
    const k = l.attributes.color_temp_kelvin;
    const colors = [
      ["Warm", 2700],
      ["Daylight", 4000],
      ["Cool", 6500],
    ];
    return `
      <div class="hero" style="padding:26px 0 14px">
        <ha-icon icon="${on ? "mdi:lightbulb-on-outline" : "mdi:lightbulb-outline"}" style="--mdc-icon-size:72px;color:${on ? "var(--ab-gold)" : "var(--ab-faint)"}"></ha-icon>
      </div>
      <div class="toggle"><div><div class="k">Light</div></div><button class="sw ${on ? "on" : ""}" data-light="1" ${dis} aria-label="Light"></button></div>
      ${
        modes.some((m) => m !== "onoff")
          ? `<div class="sec">Brightness</div><div class="rangehead"><span></span><span class="gold">${on ? bri : 0}%</span></div>
             <input type="range" data-bri="1" min="1" max="100" value="${bri || 50}" ${dis} aria-label="Brightness">`
          : ""
      }
      ${
        modes.includes("color_temp")
          ? `<div class="sec">Colour</div><div class="chips">${colors
              .map(([n, kv]) => `<button class="chip ${on && k === kv ? "on" : ""}" data-kelvin="${kv}" ${dis}>${n}</button>`)
              .join("")}</div>`
          : ""
      }`;
  }

  insights() {
    const stat = (k, label) =>
      this.st(k) ? `<div class="stat" data-more="${k}"><div class="lbl">${esc(label)}</div><div class="val">${esc(this.fmt(k))}</div></div>` : "";
    return `<div class="sec">Usage</div><div class="stats">${stat("fan_energy", "Energy")}${stat("fan_runtime", "Runtime")}${stat(
      "timer_remaining",
      "Timer left"
    )}</div>`;
  }

  onAction(d) {
    if (d.speed) this.call("fan", "set_percentage", "fan", { percentage: Math.min(100, Math.round((Number(d.speed) * 100) / 6)) });
    else if (d.sleep) this.call("fan", "set_preset_mode", "fan", { preset_mode: "sleep" });
    else if (d.reverse) {
      const dir = this.st("fan")?.attributes?.direction === "reverse" ? "forward" : "reverse";
      this.call("fan", "set_direction", "fan", { direction: dir });
    } else if (d.light) this.call("light", "toggle", "fan_light");
    else if (d.kelvin) this.call("light", "turn_on", "fan_light", { color_temp_kelvin: Number(d.kelvin) });
  }

  _onClick(ev) {
    const tile = ev.target.closest("[data-fanpower]");
    if (tile) {
      this.call("fan", "toggle", "fan");
      return;
    }
    super._onClick(ev);
  }

  onChange(el) {
    if (el.dataset.bri) this.call("light", "turn_on", "fan_light", { brightness_pct: Number(el.value) });
  }
}

// ---------------------------------------------------------------------------
// Lock

class AtombergLockCard extends AtombergBaseCard {
  static deviceKey = "unlocks";
  static kind = "smart lock";

  body(device) {
    const head = this.header(device, "Smart lock", "mdi:lock-outline", null);
    const batt = this.num("battery");
    const r = 52;
    const c = 2 * Math.PI * r;
    const pct = batt ?? 0;
    const color = batt === undefined ? "#50565d" : batt <= 15 ? "#ff7a6b" : batt <= 30 ? "#e7b54a" : "#7fd1d8";
    const flag = (k, label) =>
      this.st(k)
        ? `<div class="stat" data-more="${k}"><div class="lbl">${esc(label)}</div><div class="val ${this.val(k) === "on" ? "gold" : ""}">${
            this.val(k) === "on" ? "On" : this.val(k) === "off" ? "Off" : "–"
          }</div></div>`
        : "";
    const stat = (k, label) =>
      this.st(k) ? `<div class="stat" data-more="${k}"><div class="lbl">${esc(label)}</div><div class="val">${esc(this.fmt(k))}</div></div>` : "";
    const armed = this._armed === "guest_pin";
    return `${head}<div class="ov">
      <div class="hero" style="padding:24px 0 10px">
        <svg class="art lock" viewBox="0 0 140 140" aria-hidden="true">
          <circle cx="70" cy="70" r="${r}" fill="none" stroke="#26292d" stroke-width="8"/>
          <circle cx="70" cy="70" r="${r}" fill="none" stroke="${color}" stroke-width="8" stroke-linecap="round"
            stroke-dasharray="${((c * pct) / 100).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 70 70)"/>
          <text x="70" y="72" text-anchor="middle" font-size="28" font-weight="300" fill="#f2f2f0">${batt === undefined ? "–" : Math.round(batt)}</text>
          <text x="70" y="90" text-anchor="middle" font-size="10" letter-spacing="1.5" fill="#b4b9be">BATTERY %</text>
        </svg>
      </div><div class="ovbody">
      <div class="stats">${stat("unlocks", "Unlocks")}${stat("battery_reported", "Battery reported")}${flag("auto_lock", "Auto-lock")}${flag(
      "passage_mode",
      "Passage mode"
    )}${flag("child_lock", "Child lock")}${stat("volume", "Volume")}</div>
      ${
        this.st("guest_pin")
          ? `<div class="foot" style="margin-top:16px"><div>One-time guest PIN<br>Shown in a notification</div>
          <button class="btn ${armed ? "warn" : ""}" data-press="guest_pin" ${this.has("guest_pin") ? "" : "disabled"}>
            <ha-icon icon="mdi:key-plus"></ha-icon>${armed ? "Tap again to create" : "Create PIN"}</button></div>`
          : ""
      }</div></div>`;
  }
}

const CARDS = [
  ["atomberg-purifier-card", AtombergPurifierCard, "Atomberg purifier", "Intellon water purifier: TDS, modes, filter health."],
  ["atomberg-fan-card", AtombergFanCard, "Atomberg fan", "Atomberg ceiling fan: speed, sleep, timer and light."],
  ["atomberg-lock-card", AtombergLockCard, "Atomberg lock", "Atomberg smart lock: battery, status and guest PINs."],
];

window.customCards = window.customCards || [];
for (const [tag, cls, name, description] of CARDS) {
  if (!customElements.get(tag)) customElements.define(tag, cls);
  if (!window.customCards.some((c) => c.type === tag)) {
    window.customCards.push({ type: tag, name: `${name} (unofficial)`, description, preview: true });
  }
}

console.info("%c ATOMBERG-CARDS ", "color:#15171a;background:#e7b54a;font-weight:700");
