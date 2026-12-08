const CARD_VERSION = "0.1.0";
const DOMAIN = "wake_core";
const CARD_TAG = "wake-core-card";
const EDITOR_TAG = "wake-core-card-editor";
const REFRESH_MS = 30000;

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const PRESETS = {
  once: [],
  daily: DAYS,
  weekdays: DAYS.slice(0, 5),
  weekend: ["sat", "sun"],
};
const DEFAULTS = {
  days: PRESETS.weekdays,
  time: "07:00",
  ring_duration: 180,
  repeat_interval: 0,
  snooze_minutes: 9,
  max_attempts: 10,
  media_content_type: "music",
  volume: 50,
};

const STRINGS = {
  en: {
    title: "Alarms",
    add: "Add alarm",
    empty: "No alarms",
    edit: "Edit",
    once: "One-time",
    daily: "Every day",
    weekdays: "Mon–Fri",
    weekend: "Weekend",
    days: { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" },
    ringing: "Ringing · attempt {n}",
    snoozedUntil: "Snoozed until {time}",
    skipped: "Skipped: {v}",
    skipNextOn: "Next occurrence skipped",
    inTime: "in {v}",
    lessThanMinute: "<1 min",
    unavailable: "Unavailable",
    snooze: "Snooze",
    dismiss: "Dismiss",
    newTitle: "New alarm",
    editTitle: "Edit alarm",
    name: "Name",
    time: "Time",
    repeat: "Repeat",
    days_group: "Days",
    date: "Date (optional)",
    advanced: "Advanced",
    ringMin: "Ring duration (min)",
    gapMin: "Pause after timeout (min, 0 = none)",
    snoozeMin: "Snooze (min)",
    maxAttempts: "Max attempts",
    tag: "Tag",
    sound: "Sound",
    player: "Media player",
    none: "none",
    mediaId: "Media content id",
    mediaType: "Content type",
    volume: "Volume",
    volumeKeep: "Don't change",
    skipNext: "Skip next",
    save: "Save",
    cancel: "Cancel",
    delete: "Delete",
    confirmDelete: "Delete this alarm?",
    errRequired: "This field is required",
    errNumber: "Enter a valid value",
    errRange: "Enter a value from {min} to {max}",
    errPast: "Date is in the past",
    edTitle: "Title",
    edTag: "Tag filter (show only alarms with this tag)",
    edShowAdd: "Show add button",
  },
  pl: {
    title: "Budziki",
    add: "Dodaj budzik",
    empty: "Brak budzików",
    edit: "Edytuj",
    once: "Jednorazowo",
    daily: "Codziennie",
    weekdays: "Pn–Pt",
    weekend: "Weekend",
    days: { mon: "Pn", tue: "Wt", wed: "Śr", thu: "Cz", fri: "Pt", sat: "So", sun: "Nd" },
    ringing: "Dzwoni · próba {n}",
    snoozedUntil: "Drzemka do {time}",
    skipped: "Pominięty: {v}",
    skipNextOn: "Następny pominięty",
    inTime: "za {v}",
    lessThanMinute: "<1 min",
    unavailable: "Niedostępny",
    snooze: "Drzemka",
    dismiss: "Wyłącz",
    newTitle: "Nowy budzik",
    editTitle: "Edytuj budzik",
    name: "Nazwa",
    time: "Godzina",
    repeat: "Powtarzanie",
    days_group: "Dni",
    date: "Data (opcjonalnie)",
    advanced: "Zaawansowane",
    ringMin: "Czas dzwonienia (min)",
    gapMin: "Przerwa po timeoucie (min, 0 = bez przerwy)",
    snoozeMin: "Drzemka (min)",
    maxAttempts: "Maks. liczba prób",
    tag: "Tag",
    sound: "Dźwięk",
    player: "Odtwarzacz",
    none: "brak",
    mediaId: "Media content id",
    mediaType: "Typ",
    volume: "Głośność",
    volumeKeep: "Bez zmiany",
    skipNext: "Pomiń następny",
    save: "Zapisz",
    cancel: "Anuluj",
    delete: "Usuń",
    confirmDelete: "Usunąć ten budzik?",
    errRequired: "To pole jest wymagane",
    errNumber: "Podaj poprawną wartość",
    errRange: "Podaj wartość od {min} do {max}",
    errPast: "Data w przeszłości",
    edTitle: "Tytuł",
    edTag: "Filtr tagu (pokaż tylko budziki z tym tagiem)",
    edShowAdd: "Pokaż przycisk dodawania",
  },
};

const langOf = (hass) => hass?.locale?.language ?? hass?.language ?? "en";
const timeZoneOf = (hass) => (hass?.locale?.time_zone === "local" ? undefined : hass?.config?.time_zone);
const alarmName = (a) => a.name ?? a.friendly_name;
const stringsFor = (lang) => (lang.toLowerCase().startsWith("pl") ? STRINGS.pl : STRINGS.en);

function makeI18n(lang, timeZone) {
  const pl = lang.toLowerCase().startsWith("pl");
  const hourCycle = pl ? "h23" : undefined;
  const hour = pl ? "2-digit" : "numeric";
  const timeFmt = new Intl.DateTimeFormat(lang, { hour, minute: "2-digit", hourCycle });
  const instantTimeFmt = new Intl.DateTimeFormat(lang, { hour, minute: "2-digit", hourCycle, timeZone });
  const dateFmt = new Intl.DateTimeFormat(lang, { day: "numeric", month: "short" });
  const weekdayFmt = new Intl.DateTimeFormat(lang, { weekday: "short", timeZone });
  const stampFmt = new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone,
  });
  const weekdayLongFmt = new Intl.DateTimeFormat(lang, { weekday: "long" });
  return {
    t: stringsFor(lang),
    time: (d) => timeFmt.format(d),
    timeAt: (d) => instantTimeFmt.format(d),
    date: (d) => dateFmt.format(d),
    weekday: (d) => weekdayFmt.format(d),
    weekdayLong: (d) => weekdayLongFmt.format(d),
    nowStamp: () => {
      const p = Object.fromEntries(stampFmt.formatToParts(new Date()).map((x) => [x.type, x.value]));
      return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
    },
  };
}

const fmt = (s, vars) => s.replace(/\{(\w+)\}/g, (_, k) => vars[k]);
const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const errMsg = (e) => e?.message || String(e);

const parseClock = (s) => {
  const [h, m] = s.split(":").map(Number);
  return new Date(2000, 0, 1, h, m);
};
const parseDate = (s) => {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, m - 1, d);
};
const normalizeTime = (s) => (s.length === 8 && s.endsWith(":00") ? s.slice(0, 5) : s);
const toMinutes = (sec) => String(+(sec / 60).toFixed(2));

const presetOf = (days) =>
  Object.keys(PRESETS).find((k) => PRESETS[k].length === days.size && PRESETS[k].every((d) => days.has(d))) ?? null;

const findAlarms = (hass) =>
  Object.values(hass.states).filter((s) => {
    if (!s.entity_id.startsWith("switch.")) return false;
    if (hass.entities) return hass.entities[s.entity_id]?.platform === DOMAIN;
    return s.attributes.alarm_id !== undefined && s.attributes.days !== undefined;
  });

const CARD_STYLE = `
  :host { display: block; }
  [hidden] { display: none !important; }
  button { font: inherit; cursor: pointer; }
  button:disabled { cursor: default; }
  :is(button, input, select, summary, .main):focus-visible {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
  }

  ha-card { display: block; padding-bottom: 8px; overflow: hidden; }
  .header { display: flex; align-items: center; justify-content: space-between; padding: 16px 16px 8px; }
  .title { margin: 0; font-size: 1.25rem; font-weight: 500; color: var(--primary-text-color); }
  .add {
    width: 40px; height: 40px; border: 0; border-radius: 50%; padding: 0;
    font-size: 1.6rem; line-height: 1;
    background: var(--primary-color); color: var(--text-primary-color, #fff);
  }

  .empty { padding: 24px 16px; text-align: center; color: var(--secondary-text-color); }
  .empty p { margin: 0 0 12px; }

  .row { position: relative; padding: 12px 16px; border-top: 1px solid var(--divider-color); }
  .row:first-child { border-top: 0; }
  .row.off .time, .row.off .name, .row.off .days { opacity: 0.55; }
  .row.unavailable { opacity: 0.45; }
  .row.ringing::before {
    content: ""; position: absolute; inset: 0; pointer-events: none;
    background: var(--primary-color); opacity: 0.12;
    animation: pulse 1.6s ease-in-out infinite;
  }
  .row.ringing > * { position: relative; }
  .row.ringing .time { color: var(--primary-color); }
  @keyframes pulse { 0%, 100% { opacity: 0.07; } 50% { opacity: 0.22; } }

  .top { display: flex; align-items: center; gap: 12px; }
  .main { flex: 1; min-width: 0; cursor: pointer; border-radius: 6px; }
  .row.unavailable .main { cursor: default; }
  .time { font-size: 2.2rem; font-weight: 300; line-height: 1.15; color: var(--primary-text-color); }
  .name { color: var(--primary-text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .days { display: flex; align-items: center; gap: 8px; font-size: 0.85rem; color: var(--secondary-text-color); }
  .chip {
    padding: 0 8px; border: 1px solid var(--divider-color); border-radius: 10px;
    font-size: 0.72rem; color: var(--secondary-text-color);
  }

  .status {
    display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 6px;
    font-size: 0.85rem; color: var(--secondary-text-color);
  }
  .row.ringing .status-text { color: var(--primary-color); font-weight: 500; }
  .status-text { flex: 1; min-width: 0; }

  .toggle {
    flex: none; position: relative; width: 46px; height: 26px; padding: 0; border: 0; border-radius: 13px;
    background: var(--divider-color); transition: background 0.2s;
  }
  .toggle .knob {
    position: absolute; top: 3px; left: 3px; width: 20px; height: 20px; border-radius: 50%;
    background: #fff; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.4); transition: transform 0.2s;
  }
  .toggle[aria-checked="true"] { background: var(--primary-color); }
  .toggle[aria-checked="true"] .knob { transform: translateX(20px); }
  .toggle:disabled { opacity: 0.5; }

  .btn {
    padding: 6px 14px; border: 1px solid var(--divider-color); border-radius: 8px;
    background: transparent; color: var(--primary-color);
  }
  .btn.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .btn.danger { color: var(--error-color); }
  .btn.danger.solid { background: var(--error-color); border-color: var(--error-color); color: #fff; }
  .btn:disabled { opacity: 0.5; }

  .overlay {
    position: fixed; inset: 0; z-index: 9999; display: flex; align-items: center; justify-content: center;
    padding: 16px; box-sizing: border-box; background: rgba(0, 0, 0, 0.5);
  }
  .dialog {
    display: flex; flex-direction: column; width: 100%; max-width: 480px; max-height: 100%;
    border-radius: var(--ha-card-border-radius, 12px);
    background: var(--card-background-color); color: var(--primary-text-color);
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.4); overflow: hidden;
  }
  .dialog form { display: flex; flex-direction: column; flex: 1; min-height: 0; }
  .dialog h3 { margin: 0; padding: 16px 16px 8px; font-size: 1.2rem; font-weight: 500; }
  .dlg-body { padding: 0 16px 8px; overflow-y: auto; }
  .field { display: block; margin: 12px 0; }
  .lbl { display: block; margin-bottom: 4px; font-size: 0.85rem; color: var(--secondary-text-color); }
  .field input[type="text"], .field input[type="number"], .field input[type="time"],
  .field input[type="date"], .field select {
    width: 100%; box-sizing: border-box; padding: 10px 12px; font: inherit;
    border: 1px solid var(--divider-color); border-radius: 8px;
    background: var(--card-background-color); color: var(--primary-text-color);
  }
  [aria-invalid="true"] { border-color: var(--error-color) !important; }
  .err { display: block; margin-top: 4px; font-size: 0.8rem; color: var(--error-color); }
  .err.general { margin: 0; padding: 0 16px 8px; }

  .chips { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
  .chip-btn {
    padding: 6px 12px; border: 1px solid var(--divider-color); border-radius: 16px;
    background: transparent; color: var(--primary-text-color);
  }
  .chip-btn.day { min-width: 40px; padding: 6px 0; }
  .chip-btn[aria-pressed="true"] {
    background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff);
  }

  details { margin: 8px 0; border-top: 1px solid var(--divider-color); }
  summary { padding: 12px 0; cursor: pointer; font-weight: 500; border-radius: 6px; }
  .check { display: flex; align-items: center; gap: 8px; margin: 8px 0; }
  .volume { display: flex; align-items: center; gap: 12px; }
  .volume input[type="range"] { flex: 1; }
  .vol-out { min-width: 3.5em; text-align: right; }
  .switch-row { display: flex; align-items: center; justify-content: space-between; margin: 12px 0; }

  .foot { border-top: 1px solid var(--divider-color); padding-top: 8px; }
  .actions { display: flex; align-items: center; gap: 8px; padding: 8px 16px 16px; }
  .spacer { flex: 1; }
  .confirm-text { flex: 1; }

  .toast {
    position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%); z-index: 10000;
    max-width: 90vw; padding: 10px 16px; border-radius: 8px;
    background: var(--error-color); color: #fff; box-shadow: 0 4px 16px rgba(0, 0, 0, 0.3);
  }

  @media (prefers-reduced-motion: reduce) {
    .row.ringing::before { animation: none; opacity: 0.14; }
    .toggle, .toggle .knob { transition: none; }
  }
`;

class WakeCoreCard extends HTMLElement {
  constructor() {
    super();
    this._config = {};
    this._hass = null;
    this._lang = "en";
    this._tz = undefined;
    this._i18n = makeI18n("en");
    this._alarms = [];
    this._dlg = null;
    this._timer = null;
    this._toastTimer = null;

    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>${CARD_STYLE}</style>
      <ha-card>
        <div class="header">
          <h2 class="title"></h2>
          <button type="button" class="add" data-action="add">+</button>
        </div>
        <div class="list"></div>
      </ha-card>
      <div class="modal-root"></div>
      <div class="toast" role="alert" hidden></div>
    `;
    const root = this.shadowRoot;
    this._card = root.querySelector("ha-card");
    this._title = root.querySelector(".title");
    this._addBtn = root.querySelector(".add");
    this._list = root.querySelector(".list");
    this._modal = root.querySelector(".modal-root");
    this._toastEl = root.querySelector(".toast");

    this._card.addEventListener("click", (e) => this._onClick(e));
    this._card.addEventListener("keydown", (e) => {
      if ((e.key === "Enter" || e.key === " ") && e.target.matches(".main[data-action]")) {
        e.preventDefault();
        this._openDialog(e.target.closest(".row").dataset.id);
      }
    });
    this._modal.addEventListener("click", (e) => this._onModalClick(e));
    this._modal.addEventListener("input", (e) => this._onModalInput(e));
    this._modal.addEventListener("change", (e) => this._onModalInput(e));
    this._modal.addEventListener("submit", (e) => {
      e.preventDefault();
      this._save();
    });
    this._onKeydown = (e) => this._handleKeydown(e);
    this._renderHeader();
  }

  static getStubConfig() {
    return {};
  }

  static getConfigElement() {
    return document.createElement(EDITOR_TAG);
  }

  setConfig(config) {
    this._config = { ...config };
    this._renderHeader();
    this._renderList();
  }

  set hass(hass) {
    this._hass = hass;
    const lang = langOf(hass);
    const tz = timeZoneOf(hass);
    const i18nChanged = lang !== this._lang || tz !== this._tz;
    if (i18nChanged) {
      const langChanged = lang !== this._lang;
      this._lang = lang;
      this._tz = tz;
      this._i18n = makeI18n(lang, tz);
      if (langChanged) this._renderHeader();
    }
    const alarms = findAlarms(hass);
    if (!i18nChanged && alarms.length === this._alarms.length && alarms.every((s, i) => s === this._alarms[i])) return;
    this._alarms = alarms;
    this._renderList();
  }

  getCardSize() {
    return Math.ceil(1 + Math.max(this._visibleAlarms().length, 1) * 1.6);
  }

  connectedCallback() {
    this._timer = setInterval(() => this._updateRelative(), REFRESH_MS);
    this._updateRelative();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    clearTimeout(this._toastTimer);
    this._timer = null;
    this._closeDialog();
  }

  _renderHeader() {
    const { t } = this._i18n;
    this._title.textContent = this._config.title || t.title;
    this._addBtn.setAttribute("aria-label", t.add);
    this._addBtn.hidden = this._config.show_add === false;
  }

  _visibleAlarms() {
    const tag = this._config.tag?.trim();
    return this._alarms
      .filter((s) => !tag || s.attributes.tag === tag)
      .sort(
        (a, b) =>
          (a.attributes.time ?? "").localeCompare(b.attributes.time ?? "") ||
          (alarmName(a.attributes) ?? "").localeCompare(alarmName(b.attributes) ?? ""),
      );
  }

  _renderList() {
    const { t } = this._i18n;
    const focus = this._focusKey();
    const alarms = this._visibleAlarms();
    if (alarms.length) {
      this._list.innerHTML = alarms.map((s) => this._rowHtml(s)).join("");
    } else {
      const addBtn =
        this._config.show_add === false
          ? ""
          : `<button type="button" class="btn primary" data-action="add">${esc(t.add)}</button>`;
      this._list.innerHTML = `<div class="empty"><p>${esc(t.empty)}</p>${addBtn}</div>`;
    }
    this._restoreFocus(focus);
  }

  _rowHtml(s) {
    const i = this._i18n;
    const { t } = i;
    const a = s.attributes;
    const unavailable = s.state === "unavailable";
    const on = s.state === "on";
    const status = unavailable ? "idle" : (a.status ?? "idle");
    const name = alarmName(a) ?? a.alarm_id ?? s.entity_id;

    const classes = ["row"];
    if (unavailable) classes.push("unavailable");
    else if (!on && status === "idle") classes.push("off");
    if (status === "ringing") classes.push("ringing");

    const button = (action, label, extra = "") =>
      `<button type="button" class="btn ${extra}" data-action="${action}" aria-label="${esc(`${label}: ${name}`)}">${esc(label)}</button>`;

    let text = "";
    let rel = "";
    let buttons = "";
    if (unavailable) {
      text = t.unavailable;
    } else if (status === "ringing") {
      text = fmt(t.ringing, { n: a.attempt ?? 1 });
      buttons = button("snooze", t.snooze) + button("dismiss", t.dismiss, "primary");
    } else if (status === "snoozed") {
      text = fmt(t.snoozedUntil, { time: a.next_trigger ? i.timeAt(new Date(a.next_trigger)) : "–" });
      buttons = button("dismiss", t.dismiss, "primary");
    } else if (on && a.skip_next) {
      const d = a.skipped ? new Date(a.skipped) : null;
      text = d ? fmt(t.skipped, { v: `${i.weekday(d)} ${i.timeAt(d)}` }) : t.skipNextOn;
    } else if (on && a.next_trigger) {
      rel = a.next_trigger;
      text = this._relativeText(rel);
    }

    const statusLine =
      text || buttons
        ? `<div class="status"><span class="status-text"${rel ? ` data-rel="${esc(rel)}"` : ""}>${esc(text)}</span>${buttons}</div>`
        : "";
    const time = a.time ? i.time(parseClock(a.time)) : "";
    const tag = a.tag ? `<span class="chip">${esc(a.tag)}</span>` : "";
    const interactive = unavailable ? "" : ` role="button" tabindex="0" data-action="edit"`;

    return `
      <div class="${classes.join(" ")}" data-id="${esc(s.entity_id)}">
        <div class="top">
          <div class="main"${interactive} aria-label="${esc(`${t.edit}: ${name}, ${time}`)}">
            <div class="time">${esc(time)}</div>
            <div class="name">${esc(name)}</div>
            <div class="days"><span>${esc(this._daysLabel(a))}</span>${tag}</div>
          </div>
          <button type="button" class="toggle" role="switch" aria-checked="${on}" aria-label="${esc(name)}"
            data-action="toggle"${unavailable ? " disabled" : ""}><span class="knob"></span></button>
        </div>
        ${statusLine}
      </div>`;
  }

  _daysLabel(a) {
    const i = this._i18n;
    const { t } = i;
    const days = new Set(a.days ?? []);
    const preset = presetOf(days);
    if (preset === "once") return a.date ? `${t.once} · ${i.date(parseDate(a.date))}` : t.once;
    if (preset) return t[preset];
    return DAYS.filter((d) => days.has(d))
      .map((d) => t.days[d])
      .join(", ");
  }

  _relativeText(iso) {
    const { t } = this._i18n;
    const ms = Date.parse(iso) - Date.now();
    if (Number.isNaN(ms)) return "";
    const min = Math.max(0, Math.ceil(ms / 60000));
    if (min < 1) return fmt(t.inTime, { v: t.lessThanMinute });
    const d = Math.floor(min / 1440);
    const h = Math.floor((min % 1440) / 60);
    const m = min % 60;
    const parts = [];
    if (d) parts.push(`${d} d`);
    if (h) parts.push(`${h} h`);
    if (m && !d) parts.push(`${m} min`);
    return fmt(t.inTime, { v: parts.join(" ") });
  }

  _updateRelative() {
    this._list.querySelectorAll("[data-rel]").forEach((el) => {
      el.textContent = this._relativeText(el.dataset.rel);
    });
  }

  _focusKey() {
    const el = this.shadowRoot.activeElement;
    if (!el?.dataset?.action || this._modal.contains(el)) return null;
    return { id: el.closest(".row")?.dataset.id, action: el.dataset.action };
  }

  _restoreFocus(key) {
    if (!key) return;
    const sel = key.id
      ? `.row[data-id="${key.id}"] [data-action="${key.action}"]`
      : `[data-action="${key.action}"]`;
    this.shadowRoot.querySelector(sel)?.focus();
  }

  _toast(message) {
    this._toastEl.textContent = message;
    this._toastEl.hidden = false;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      this._toastEl.hidden = true;
    }, 6000);
  }

  _call(domain, service, data) {
    return this._hass.callService(domain, service, data).catch((e) => this._toast(errMsg(e)));
  }

  _onClick(e) {
    const action = e.target.closest("[data-action]")?.dataset.action;
    if (action === "add") {
      this._openDialog(null);
      return;
    }
    const row = e.target.closest(".row");
    if (!row || row.classList.contains("unavailable")) return;
    const id = row.dataset.id;
    const alarmId = this._hass?.states[id]?.attributes.alarm_id;
    if (action === "toggle") {
      const on = e.target.closest(".toggle").getAttribute("aria-checked") === "true";
      this._call("switch", on ? "turn_off" : "turn_on", { entity_id: id });
    } else if (action === "snooze") {
      this._call(DOMAIN, "snooze", { alarm_id: alarmId, source: "card" });
    } else if (action === "dismiss") {
      this._call(DOMAIN, "dismiss", { alarm_id: alarmId, source: "card" });
    } else {
      this._openDialog(id);
    }
  }

  _openDialog(entityId) {
    if (this._dlg || !this._hass) return;
    const state = entityId ? this._hass.states[entityId] : null;
    if (entityId && !state) return;
    const i = this._i18n;
    const { t } = i;
    const a = state?.attributes ?? {};
    const days = new Set(state ? (a.days ?? []) : DEFAULTS.days);
    this._dlg = {
      entityId,
      alarmId: a.alarm_id ?? null,
      days,
      focus: this._focusKey(),
    };

    const v = {
      name: alarmName(a) ?? "",
      time: normalizeTime(a.time ?? DEFAULTS.time),
      date: a.date ?? "",
      tag: a.tag ?? "",
      ring: toMinutes(a.ring_duration ?? DEFAULTS.ring_duration),
      gap: toMinutes(a.repeat_interval ?? DEFAULTS.repeat_interval),
      snooze: a.snooze_minutes ?? DEFAULTS.snooze_minutes,
      attempts: a.max_attempts ?? DEFAULTS.max_attempts,
      player: a.media_player ?? "",
      content: a.media_content_id ?? "",
      ctype: a.media_content_type ?? DEFAULTS.media_content_type,
      volume: a.volume ?? null,
    };

    const players = Object.values(this._hass.states)
      .filter((s) => s.entity_id.startsWith("media_player."))
      .map((s) => ({ id: s.entity_id, label: `${s.attributes.friendly_name ?? s.entity_id} (${s.entity_id})` }));
    if (v.player && !players.some((p) => p.id === v.player)) players.push({ id: v.player, label: v.player });
    players.sort((x, y) => x.label.localeCompare(y.label));
    const playerOptions = [{ id: "", label: t.none }, ...players]
      .map((p) => `<option value="${esc(p.id)}"${p.id === v.player ? " selected" : ""}>${esc(p.label)}</option>`)
      .join("");

    const errSpan = (n) => `<span class="err" id="err-${n}" data-err="${n}" hidden></span>`;
    const field = (n, label, type, value, attrs = "") =>
      `<label class="field"><span class="lbl">${esc(label)}</span>
        <input type="${type}" name="${n}" value="${esc(value)}" aria-describedby="err-${n}" ${attrs}>${errSpan(n)}</label>`;

    const presetButtons = Object.keys(PRESETS)
      .map((k) => `<button type="button" class="chip-btn" data-preset="${k}" aria-pressed="false">${esc(t[k])}</button>`)
      .join("");
    const dayButtons = DAYS.map(
      (d, n) =>
        `<button type="button" class="chip-btn day" data-day="${d}" aria-pressed="false"
          aria-label="${esc(i.weekdayLong(new Date(2024, 0, 1 + n)))}">${esc(t.days[d])}</button>`,
    ).join("");

    const skipRow = state
      ? `<div class="switch-row" data-skip-row><span id="skip-lbl">${esc(t.skipNext)}</span>
          <button type="button" class="toggle" role="switch" aria-checked="${!!a.skip_next}"
              aria-labelledby="skip-lbl" data-skip><span class="knob"></span></button></div>`
      : "";
    const deleteBtn = state
      ? `<button type="button" class="btn danger" data-act="delete">${esc(t.delete)}</button>`
      : "";

    this._modal.innerHTML = `
      <div class="overlay">
        <div class="dialog" role="dialog" aria-modal="true" aria-labelledby="dlg-title" tabindex="-1">
          <h3 id="dlg-title">${esc(state ? t.editTitle : t.newTitle)}</h3>
          <form novalidate>
            <div class="dlg-body">
              ${field("name", t.name, "text", v.name, 'autocomplete="off"')}
              ${field("time", t.time, "time", v.time)}
              <div class="field">
                <span class="lbl">${esc(t.repeat)}</span>
                <div class="chips" role="group" aria-label="${esc(t.repeat)}">${presetButtons}</div>
                <div class="chips" role="group" aria-label="${esc(t.days_group)}">${dayButtons}</div>
              </div>
              <div data-date>${field("date", t.date, "date", v.date)}</div>
              ${skipRow}
              <details>
                <summary>${esc(t.advanced)}</summary>
                ${field("ring", t.ringMin, "number", v.ring, 'min="0.02" max="120" step="any" inputmode="decimal"')}
                ${field("gap", t.gapMin, "number", v.gap, 'min="0" max="120" step="any" inputmode="decimal"')}
                ${field("snooze", t.snoozeMin, "number", v.snooze, 'min="1" max="120" step="1" inputmode="numeric"')}
                ${field("attempts", t.maxAttempts, "number", v.attempts, 'min="1" max="100" step="1" inputmode="numeric"')}
                ${field("tag", t.tag, "text", v.tag, 'autocomplete="off"')}
              </details>
              <details>
                <summary>${esc(t.sound)}</summary>
                <label class="field"><span class="lbl">${esc(t.player)}</span>
                  <select name="player">${playerOptions}</select></label>
                ${field("content", t.mediaId, "text", v.content, 'autocomplete="off"')}
                ${field("ctype", t.mediaType, "text", v.ctype, 'autocomplete="off"')}
                <div class="field">
                  <span class="lbl">${esc(t.volume)}</span>
                  <div class="volume">
                    <input type="range" name="volume" min="0" max="100" step="1" value="${v.volume ?? DEFAULTS.volume}"
                      aria-label="${esc(t.volume)}">
                    <output class="vol-out"></output>
                  </div>
                  <label class="check"><input type="checkbox" name="volumeKeep"${v.volume === null ? " checked" : ""}>
                    ${esc(t.volumeKeep)}</label>
                </div>
              </details>
            </div>
            <div class="foot">
              <div class="err general" data-err="general" role="alert" hidden></div>
              <div class="actions" data-main>
                ${deleteBtn}
                <span class="spacer"></span>
                <button type="button" class="btn" data-act="cancel">${esc(t.cancel)}</button>
                <button type="submit" class="btn primary">${esc(t.save)}</button>
              </div>
              <div class="actions" data-confirm hidden>
                <span class="confirm-text">${esc(t.confirmDelete)}</span>
                <button type="button" class="btn" data-act="delete-no">${esc(t.cancel)}</button>
                <button type="button" class="btn danger solid" data-act="delete-yes">${esc(t.delete)}</button>
              </div>
            </div>
          </form>
        </div>
      </div>`;

    this._syncRepeat();
    this._syncVolume();
    window.addEventListener("keydown", this._onKeydown);
    this._modal.querySelector('[name="name"]').focus();
  }

  _closeDialog() {
    if (!this._dlg) return;
    const { focus } = this._dlg;
    this._dlg = null;
    window.removeEventListener("keydown", this._onKeydown);
    this._modal.innerHTML = "";
    this._restoreFocus(focus);
  }

  _handleKeydown(e) {
    if (!this._dlg) return;
    if (e.key === "Escape") {
      e.preventDefault();
      this._closeDialog();
      return;
    }
    if (e.key !== "Tab") return;
    const dialog = this._modal.querySelector(".dialog");
    const items = [...dialog.querySelectorAll("button, input, select, summary")].filter(
      (el) => !el.disabled && el.offsetParent !== null,
    );
    if (!items.length) return;
    const active = this.shadowRoot.activeElement;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && (active === first || active === dialog)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && active === last) {
      e.preventDefault();
      first.focus();
    }
  }

  _field(n) {
    return this._modal.querySelector(`[name="${n}"]`);
  }

  _fieldError(n, message) {
    const el = this._modal.querySelector(`[data-err="${n}"]`);
    if (el) {
      el.textContent = message;
      el.hidden = !message;
    }
    const input = this._field(n);
    if (!input) return;
    if (message) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
  }

  _syncRepeat() {
    const { days } = this._dlg;
    const preset = presetOf(days);
    this._modal.querySelectorAll("[data-preset]").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.preset === preset));
    });
    this._modal.querySelectorAll("[data-day]").forEach((b) => {
      b.setAttribute("aria-pressed", String(days.has(b.dataset.day)));
    });
    this._modal.querySelector("[data-date]").hidden = days.size > 0;
    const skipRow = this._modal.querySelector("[data-skip-row]");
    if (skipRow) skipRow.hidden = days.size === 0;
  }

  _syncVolume() {
    const keep = this._field("volumeKeep").checked;
    const range = this._field("volume");
    range.disabled = keep;
    this._modal.querySelector(".vol-out").textContent = keep ? "–" : `${range.value}%`;
  }

  _setBusy(busy) {
    this._modal.querySelectorAll(".foot button, [data-skip]").forEach((b) => {
      b.disabled = busy;
    });
  }

  _onModalInput(e) {
    const { name } = e.target;
    if (!name) return;
    if (name === "volume" || name === "volumeKeep") this._syncVolume();
    else {
      this._fieldError(name, "");
      if (name === "player") this._fieldError("content", "");
    }
  }

  _onModalClick(e) {
    const dlg = this._dlg;
    if (!dlg) return;
    const target = e.target.closest("button");
    if (!target) return;

    if (target.dataset.preset) {
      dlg.days = new Set(PRESETS[target.dataset.preset]);
      this._syncRepeat();
    } else if (target.dataset.day) {
      const d = target.dataset.day;
      if (dlg.days.has(d)) dlg.days.delete(d);
      else dlg.days.add(d);
      this._syncRepeat();
    } else if (target.hasAttribute("data-skip")) {
      this._toggleSkip(target);
    } else if (target.dataset.act === "cancel") {
      this._closeDialog();
    } else if (target.dataset.act === "delete" || target.dataset.act === "delete-no") {
      const confirming = target.dataset.act === "delete";
      this._modal.querySelector("[data-main]").hidden = confirming;
      this._modal.querySelector("[data-confirm]").hidden = !confirming;
      this._modal
        .querySelector(confirming ? '[data-act="delete-no"]' : '[data-act="delete"]')
        .focus();
    } else if (target.dataset.act === "delete-yes") {
      this._delete();
    }
  }

  async _runInDialog(action) {
    const dlg = this._dlg;
    this._fieldError("general", "");
    this._setBusy(true);
    try {
      await action();
      return true;
    } catch (err) {
      if (this._dlg === dlg) {
        this._setBusy(false);
        this._fieldError("general", errMsg(err));
      }
      return false;
    }
  }

  async _toggleSkip(btn) {
    const dlg = this._dlg;
    const next = btn.getAttribute("aria-checked") !== "true";
    btn.setAttribute("aria-checked", String(next));
    const ok = await this._runInDialog(() =>
      this._hass.callService(DOMAIN, "skip_next", { alarm_id: dlg.alarmId, skip: next }),
    );
    if (this._dlg !== dlg) return;
    if (ok) this._setBusy(false);
    else btn.setAttribute("aria-checked", String(!next));
  }

  async _delete() {
    const dlg = this._dlg;
    const ok = await this._runInDialog(() => this._hass.callService(DOMAIN, "delete", { alarm_id: dlg.alarmId }));
    if (ok && this._dlg === dlg) this._closeDialog();
  }

  _collect() {
    const i = this._i18n;
    const { t } = i;
    const m = this._modal;
    m.querySelectorAll("[data-err]").forEach((el) => this._fieldError(el.dataset.err, ""));
    let firstBad = null;
    const fail = (n, message) => {
      this._fieldError(n, message);
      this._field(n).closest("details")?.setAttribute("open", "");
      if (!firstBad) firstBad = this._field(n);
    };
    const number = (n, min, max, { int = false, scale = 1, shown = [min, max] } = {}) => {
      const raw = this._field(n).value.trim();
      const x = Number(raw);
      if (raw === "" || !Number.isFinite(x) || (int && !Number.isInteger(x))) {
        fail(n, t.errNumber);
        return null;
      }
      const v = scale === 1 ? x : Math.round(x * scale);
      if (v < min || v > max) {
        fail(n, fmt(t.errRange, { min: shown[0], max: shown[1] }));
        return null;
      }
      return v;
    };

    const days = DAYS.filter((d) => this._dlg.days.has(d));
    const name = this._field("name").value.trim();
    const time = this._field("time").value;
    const date = days.length ? "" : this._field("date").value;
    const player = this._field("player").value;
    if (!name) fail("name", t.errRequired);
    if (!time) fail("time", t.errRequired);
    if (date && time && `${date} ${normalizeTime(time)}` < i.nowStamp()) fail("date", t.errPast);
    const ring = number("ring", 1, 7200, { scale: 60, shown: [0.02, 120] });
    const gap = number("gap", 0, 7200, { scale: 60, shown: [0, 120] });
    const snooze = number("snooze", 1, 120, { int: true });
    const attempts = number("attempts", 1, 100, { int: true });
    if (player && !this._field("content").value.trim()) fail("content", t.errRequired);
    if (firstBad) {
      firstBad.focus();
      return null;
    }

    const text = (n) => this._field(n).value.trim() || null;
    return {
      required: {
        name,
        time,
        days,
        ring_duration: ring,
        repeat_interval: gap,
        snooze_minutes: snooze,
        max_attempts: attempts,
      },
      optional: {
        date: date || null,
        tag: text("tag"),
        media_player: player || null,
        media_content_id: text("content"),
        media_content_type: text("ctype"),
        volume: this._field("volumeKeep").checked ? null : Number(this._field("volume").value),
      },
    };
  }

  async _save() {
    const dlg = this._dlg;
    if (!dlg) return;
    const form = this._collect();
    if (!form) return;
    const ok = await this._runInDialog(() => {
      if (dlg.entityId) {
        return this._hass.callService(DOMAIN, "update", { alarm_id: dlg.alarmId, ...form.required, ...form.optional });
      }
      const optional = Object.fromEntries(Object.entries(form.optional).filter(([, val]) => val !== null));
      return this._hass.callService(DOMAIN, "create", { ...form.required, ...optional });
    });
    if (ok && this._dlg === dlg) this._closeDialog();
  }
}

class WakeCoreCardEditor extends HTMLElement {
  constructor() {
    super();
    this._config = {};
    this._lang = null;
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; }
        .form { display: flex; flex-direction: column; gap: 16px; }
        label { display: block; color: var(--secondary-text-color); font-size: 0.85rem; }
        input[type="text"] {
          display: block; width: 100%; box-sizing: border-box; margin-top: 4px; padding: 10px 12px; font: inherit;
          border: 1px solid var(--divider-color); border-radius: 8px;
          background: var(--card-background-color); color: var(--primary-text-color);
        }
        input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
        .check { display: flex; align-items: center; gap: 8px; color: var(--primary-text-color); font-size: 1rem; }
      </style>
      <div class="form">
        <label><span data-l="edTitle"></span><input type="text" name="title" autocomplete="off"></label>
        <label><span data-l="edTag"></span><input type="text" name="tag" autocomplete="off"></label>
        <label class="check"><input type="checkbox" name="show_add"><span data-l="edShowAdd"></span></label>
      </div>
    `;
    this._inputs = {
      title: this.shadowRoot.querySelector('[name="title"]'),
      tag: this.shadowRoot.querySelector('[name="tag"]'),
      show_add: this.shadowRoot.querySelector('[name="show_add"]'),
    };
    this.shadowRoot.addEventListener("input", (e) => this._onChange(e));
    this.shadowRoot.addEventListener("change", (e) => this._onChange(e));
    this._applyLang("en");
  }

  setConfig(config) {
    this._config = { ...config };
    const { title, tag, show_add } = this._inputs;
    const nextTitle = this._config.title ?? "";
    const nextTag = this._config.tag ?? "";
    if (title.value !== nextTitle) title.value = nextTitle;
    if (tag.value !== nextTag) tag.value = nextTag;
    show_add.checked = this._config.show_add !== false;
  }

  set hass(hass) {
    const lang = langOf(hass);
    if (lang !== this._lang) this._applyLang(lang);
  }

  _applyLang(lang) {
    this._lang = lang;
    const t = stringsFor(lang);
    this.shadowRoot.querySelectorAll("[data-l]").forEach((el) => {
      el.textContent = t[el.dataset.l];
    });
    this._inputs.title.placeholder = t.title;
  }

  _onChange(e) {
    const { name } = e.target;
    if (!(name in this._inputs)) return;
    const config = { ...this._config };
    if (name === "show_add") {
      config.show_add = e.target.checked;
    } else if (e.target.value === "") {
      delete config[name];
    } else {
      config[name] = e.target.value;
    }
    this._config = config;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
  }
}

if (!customElements.get(EDITOR_TAG)) customElements.define(EDITOR_TAG, WakeCoreCardEditor);
if (!customElements.get(CARD_TAG)) customElements.define(CARD_TAG, WakeCoreCard);

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === CARD_TAG)) {
  window.customCards.push({
    type: CARD_TAG,
    name: "Wake Core",
    description: "Alarm clock card for the Wake Core integration: list, edit, snooze and dismiss alarms.",
    preview: true,
  });
}

console.info(
  `%c WAKE-CORE-CARD %c ${CARD_VERSION} `,
  "color: #fff; background: #03a9f4; font-weight: 700;",
  "color: #03a9f4; background: transparent; font-weight: 700;",
);
