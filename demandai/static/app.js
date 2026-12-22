/* DemandAI – клиентская часть (одностраничное приложение без сборки, vanilla JS + ECharts). */
"use strict";

const API = "/api/v1";
const state = { token: localStorage.getItem("token"), user: null, charts: [], cache: {} };

const ROLE_NAMES = { admin: "Администратор", analyst: "Аналитик данных", manager: "Менеджер по закупкам", executive: "Руководитель" };
const PAGES = [
  { id: "dashboard", title: "Дашборд KPI", icon: "dashboard", group: "Аналитика", roles: ["manager", "analyst", "executive"] },
  { id: "forecast", title: "Прогноз спроса", icon: "trend", group: "Аналитика", roles: ["manager", "analyst", "executive"] },
  { id: "purchases", title: "Закупки", icon: "cart", group: "Аналитика", roles: ["manager", "executive"] },
  { id: "reports", title: "Отчёты", icon: "file", group: "Аналитика", roles: ["manager", "analyst", "executive"] },
  { id: "data", title: "Данные", icon: "database", group: "Данные и ИИ", roles: ["analyst"] },
  { id: "models", title: "ИИ-модели", icon: "cpu", group: "Данные и ИИ", roles: ["analyst"] },
  { id: "admin", title: "Администрирование", icon: "shield", group: "Система", roles: ["admin"] },
  { id: "profile", title: "Профиль", icon: "user", group: "Система", roles: ["admin", "manager", "analyst", "executive"] },
];

// ------------------------------------------------------------------ иконки (контурные, 24×24)
const ICONS = {
  trend: '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  cart: '<circle cx="9" cy="20" r="1.4"/><circle cx="18" cy="20" r="1.4"/><path d="M2 3h3l2.6 12.4a2 2 0 0 0 2 1.6h8.2a2 2 0 0 0 2-1.5L21 8H6"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8.5-8 9.5C7.5 20.5 4 17 4 12V6z"/><path d="M9 12l2 2 4-4"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1.2-3.4 3.6-5 6.5-5s5.3 1.6 6.5 5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 15c1.8.6 3 2.2 3.5 5"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 21h4"/>',
  logout: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 17l-5-5 5-5M5 12h11"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2"/>',
  coins: '<ellipse cx="9" cy="7" rx="6" ry="3"/><path d="M3 7v4c0 1.7 2.7 3 6 3s6-1.3 6-3V7"/><path d="M9 14v3c0 1.7 2.7 3 6 3s6-1.3 6-3v-4c0-1.6-2.4-2.9-5.5-3"/>',
  box: '<path d="M21 8l-9-5-9 5 9 5z"/><path d="M3 8v8l9 5 9-5V8M12 13v8"/>',
  alert: '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.6-4.5L3 9"/><path d="M3 4v5h5M4 13a8 8 0 0 0 14.6 4.5L21 15"/><path d="M21 20v-5h-5"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
  download: '<path d="M12 4v12M7 11l5 5 5-5"/><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
  send: '<path d="M21 3L10 14"/><path d="M21 3l-7 18-4-7-7-4z"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h.01"/>',
  play: '<path d="M7 4.5v15l12-7.5z"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3M15 8l2 2"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  inbox: '<path d="M3 13l3-8h12l3 8v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"/><path d="M3 13h5l1.5 3h5L16 13h5"/>',
  layers: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
  store: '<path d="M4 10v10h16V10"/><path d="M2.5 10L5 4h14l2.5 6z"/><path d="M10 20v-6h4v6"/>',
  sliders: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
  server: '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
  plug: '<path d="M9 2v5M15 2v5M6 7h12v4a6 6 0 0 1-12 0z"/><path d="M12 17v5"/>',
};
const ic = (name, cls = "") => `<svg class="i ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ""}</svg>`;
function hydrateIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((el) => {
    if (el.dataset.iconDone) return;
    el.insertAdjacentHTML("afterbegin", ic(el.dataset.icon));
    el.dataset.iconDone = "1";
  });
}

// ------------------------------------------------------------------ тема и палитра графиков
// Категориальная палитра проверена валидатором (светлая – на #ffffff, тёмная – на #17211f).
const PALETTE = {
  light: ["#0e8f7c", "#e0961a", "#4a7bd8", "#e2684e", "#8b68cf", "#5f9a2f", "#d2608f", "#1795c2"],
  dark: ["#1f9f8b", "#c98a1c", "#5b8ae0", "#e06f55", "#9a7be0", "#6fa33c", "#d86a99", "#2b9cc6"],
};
const TYPE_SLOT = { grocery: 0, electronics: 2, clothing: 6 };      // цвет закреплён за типом магазина
const theme = () => document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
const pal = () => PALETTE[theme()];
const INK = {
  light: { text: "#1b2b28", text2: "#55655f", text3: "#7b8a85", line: "#e3eae7", surface: "#ffffff", neutral: "#6d7d78", accent: "#0c7a6a", bad: "#bb3f35" },
  dark: { text: "#e4ece9", text2: "#a3b3ad", text3: "#7e8f89", line: "#24322e", surface: "#17211f", neutral: "#a3b3ad", accent: "#6fcdb6", bad: "#f08d80" },
};
const ink = () => INK[theme()];

function registerThemes() {
  for (const t of ["light", "dark"]) {
    const k = INK[t];
    const axis = { axisLine: { lineStyle: { color: k.line } }, axisTick: { show: false }, axisLabel: { color: k.text2 },
      splitLine: { lineStyle: { color: k.line } }, nameTextStyle: { color: k.text3 } };
    echarts.registerTheme(`dai-${t}`, {
      color: PALETTE[t], backgroundColor: "transparent",
      textStyle: { fontFamily: "Onest, system-ui, -apple-system, Segoe UI, Roboto, sans-serif", color: k.text2 },
      legend: { textStyle: { color: k.text2 }, icon: "roundRect", itemWidth: 12, itemHeight: 8, itemGap: 16 },
      tooltip: { backgroundColor: k.surface, borderColor: k.line, borderWidth: 1, textStyle: { color: k.text, fontSize: 12.5 },
        extraCssText: "border-radius:10px;box-shadow:0 10px 30px -10px rgba(0,0,0,.35);padding:8px 12px;" },
      categoryAxis: { ...axis, splitLine: { show: false } }, valueAxis: { ...axis, axisLine: { show: false } }, timeAxis: axis,
      dataZoom: { borderColor: "transparent", backgroundColor: "transparent", fillerColor: t === "dark" ? "rgba(111,205,182,.12)" : "rgba(12,122,106,.08)",
        dataBackground: { lineStyle: { color: k.text3 }, areaStyle: { color: k.line } },
        selectedDataBackground: { lineStyle: { color: k.accent, opacity: .6 }, areaStyle: { color: k.accent, opacity: .15 } }, handleStyle: { color: k.surface, borderColor: k.text3 },
        moveHandleStyle: { color: k.line }, textStyle: { color: k.text3 } },
      line: { symbol: "circle", symbolSize: 8, lineStyle: { width: 2 } },
      bar: { itemStyle: { borderRadius: [4, 4, 0, 0] } },
    });
  }
}
registerThemes();

function setTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  localStorage.setItem("theme", t);
  paintThemeToggles();
  if (state.user) route(true); else heroChart();
}
function paintThemeToggles() {
  document.querySelectorAll(".theme-toggle").forEach((b) => { b.innerHTML = ic(theme() === "dark" ? "sun" : "moon"); b.title = theme() === "dark" ? "Светлая тема" : "Тёмная тема"; });
}
document.querySelectorAll(".theme-toggle").forEach((b) => b.addEventListener("click", () => setTheme(theme() === "dark" ? "light" : "dark")));

// ------------------------------------------------------------------ утилиты
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n, d = 0) => (n === null || n === undefined || Number.isNaN(n)) ? "–" : Number(n).toLocaleString("ru-RU", { maximumFractionDigits: d, minimumFractionDigits: 0 });
const fshort = (n) => {
  if (n === null || n === undefined) return "–";
  const a = Math.abs(n);
  if (a >= 1e9) return fmt(n / 1e9, 1) + " млрд";
  if (a >= 1e6) return fmt(n / 1e6, 1) + " млн";
  if (a >= 1e4) return fmt(n / 1e3, 0) + " тыс.";
  return fmt(n, 1);
};
const fdate = (s) => s ? new Date(s).toLocaleDateString("ru-RU") : "–";
const fdt = (s) => s ? new Date(s).toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "–";
const fday = (s) => new Date(s).toLocaleDateString("ru-RU", { day: "numeric", month: "short" });
const STATUS = { new: "новая", approved: "утверждена", rejected: "отклонена", sent: "передана в ERP", done: "готово", running: "выполняется", queued: "в очереди", error: "ошибка", ok: "успешно" };
const pill = (s, text) => `<span class="pill ${esc(s)}">${esc(text || STATUS[s] || s)}</span>`;
const typeColor = (code) => {
  const i = (state.cache.storeTypes || []).findIndex((t) => t.code === code);
  return pal()[TYPE_SLOT[code] ?? (i >= 0 ? i % 8 : 6)];
};
const typeTag = (code, name) => code ? `<span class="tag" style="color:${typeColor(code)};background:color-mix(in srgb, ${typeColor(code)} 13%, transparent)">${esc(name || code)}</span>` : "";
const empty = (text, icon = "inbox") => `<div class="empty">${ic(icon)}${text}</div>`;
const pageHead = (title, sub, actions = "") => `<div class="page-head"><div class="titles"><h2>${title}</h2>${sub ? `<p>${sub}</p>` : ""}</div>${actions}</div>`;
const initials = (s) => String(s || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
const opts = (items, label, emptyLabel) => (emptyLabel ? `<option value="">${emptyLabel}</option>` : "") + items.map((i) => `<option value="${i.id}">${esc(label(i))}</option>`).join("");
const can = (...roles) => roles.includes(state.user?.role);

function toast(msg, ms = 3500) {
  const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden");
  t.style.animation = "none"; void t.offsetWidth; t.style.animation = "";
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add("hidden"), ms);
}

async function api(path, { method = "GET", body, form, raw } = {}) {
  const headers = {};
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  const res = await fetch(API + path, { method, headers, body: payload });
  if (res.status === 401 && state.token) { logout(); throw new Error("Сессия истекла, войдите снова"); }
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch (_) { /* */ }
    throw new Error(msg);
  }
  if (raw) return res;
  return res.headers.get("content-type")?.includes("json") ? res.json() : res.text();
}

async function download(path, fallbackName) {
  try {
    const res = await api(path, { raw: true });
    const blob = await res.blob();
    const cd = res.headers.get("content-disposition") || "";
    const name = (cd.match(/filename="([^"]+)"/) || [])[1] || fallbackName;
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    toast(`Файл ${name} сохранён`);
  } catch (e) { toast(e.message); }
}

// Кнопки экспорта в виде сегмента: XLSX | PDF | CSV
const exportBtns = (attrs, formats = ["xlsx", "pdf", "csv"]) =>
  `<div class="seg" title="Экспорт">${formats.map((f) => `<button type="button" ${attrs} data-fmt="${f}">${f.toUpperCase()}</button>`).join("")}</div>`;

// Сегментный переключатель
function seg(id, items, value) {
  return `<div class="seg" id="${id}">${items.map(([v, l]) => `<button type="button" data-v="${v}" class="${v === value ? "on" : ""}">${l}</button>`).join("")}</div>`;
}
function bindSeg(id, onChange) {
  const el = $("#" + id); if (!el) return;
  el.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-v]"); if (!b) return;
    el.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
    onChange(b.dataset.v);
  });
}
const segVal = (id) => $(`#${id} button.on`)?.dataset.v;

function chart(el, option) {
  if (!el) return null;
  const old = echarts.getInstanceByDom(el); if (old) { old.dispose(); state.charts = state.charts.filter((c) => c !== old); }
  const c = echarts.init(el, `dai-${theme()}`);
  c.setOption({ animationDuration: 500, animationEasing: "cubicOut", ...option });
  state.charts.push(c); return c;
}
function disposeCharts() { state.charts.forEach((c) => c.isDisposed() || c.dispose()); state.charts = []; }
let resizeT;
window.addEventListener("resize", () => { clearTimeout(resizeT); resizeT = setTimeout(() => state.charts.forEach((c) => c.isDisposed() || c.resize()), 120); });

function modal(html, onMount) {
  $("#modal-body").innerHTML = html; $("#modal").classList.remove("hidden");
  hydrateIcons($("#modal-body"));
  onMount && onMount($("#modal-body"));
  const first = $("#modal-body input, #modal-body select"); first && first.focus();
}
const closeModal = () => $("#modal").classList.add("hidden");
window.closeModal = closeModal;
$("#modal").addEventListener("click", (e) => { if (e.target.id === "modal" || e.target.closest("[data-close]")) closeModal(); });
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  closeModal(); $("#notif-panel").classList.add("hidden"); closeSidebar();
});
function confirmModal(title, text, okLabel, danger = false) {
  return new Promise((resolve) => {
    modal(`<h3>${title}</h3><p class="muted" style="margin:0">${text}</p>
      <div class="row" style="justify-content:flex-end"><button class="btn" data-close>Отмена</button><button class="btn ${danger ? "danger" : "primary"}" id="cm-ok">${okLabel}</button></div>`, (m) => {
      $("#cm-ok", m).onclick = () => { closeModal(); resolve(true); };
      $$("[data-close]", m).forEach((b) => b.addEventListener("click", () => resolve(false)));
    });
  });
}

async function lookups() {
  if (!state.cache.stores) {
    [state.cache.stores, state.cache.categories, state.cache.products, state.cache.storeTypes] = await Promise.all([api("/stores"), api("/categories"), api("/products"), api("/store-types")]);
    state.cache.dataset = (await api("/data/stats")).dataset || {};
  }
  return state.cache;
}
// Валюта и источник данных берутся из настроек загруженного набора
const cur = () => state.cache.dataset?.currency || "₸";
const datasetNote = () => {
  const d = state.cache.dataset || {};
  if (!d.name) return "";
  const name = /^https:\/\//.test(d.url || "") ? `<a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.name)}</a>` : esc(d.name);
  return `<div class="small muted">Данные: ${name}${d.license ? ` · лицензия ${esc(d.license)}` : ""}${d.note ? ` · ${esc(d.note)}` : ""}</div>`;
};
const typeCodeByName = (name) => (state.cache.storeTypes || []).find((t) => t.name === name)?.code;
const storeByName = (name) => (state.cache.stores || []).find((s) => s.name === name);

// Связанные фильтры «тип магазина → магазин → категория (→ товар)»
async function typeFilters(prefix, { allStores = "Все магазины", products = false } = {}) {
  const c = await lookups();
  return `<label>Тип магазина<select id="${prefix}-type"><option value="">Все типы</option>${c.storeTypes.map((t) => `<option value="${t.code}">${esc(t.name)}</option>`).join("")}</select></label>
    <label>Магазин<select id="${prefix}-store">${opts(c.stores, (s) => s.name, allStores)}</select></label>
    <label>Категория<select id="${prefix}-cat">${opts(c.categories, (x) => x.name, "Все категории")}</select></label>
    ${products ? `<label>Товар (SKU)<select id="${prefix}-prod">${opts(c.products, (p) => `${p.sku} – ${p.name}`, "Все товары")}</select></label>` : ""}`;
}
function bindTypeFilters(prefix, onChange, { allStores = "Все магазины" } = {}) {
  const sel = (n) => $(`#${prefix}-${n}`);
  const refillProducts = async () => {
    if (!sel("prod")) return;
    const q = new URLSearchParams();
    if (sel("type").value) q.set("store_type", sel("type").value);
    if (sel("cat").value) q.set("category_id", sel("cat").value);
    const list = await api(`/products?${q}`);
    sel("prod").innerHTML = opts(list, (p) => `${p.sku} – ${p.name}`, "Все товары");
  };
  sel("type").addEventListener("change", async () => {
    const t = sel("type").value;
    const { stores } = await lookups();
    sel("store").innerHTML = opts(stores.filter((s) => !t || s.store_type === t), (s) => s.name, allStores);
    const cats = await api(`/categories${t ? `?store_type=${t}` : ""}`);
    sel("cat").innerHTML = opts(cats, (x) => x.name, "Все категории");
    await refillProducts();
    onChange && onChange();
  });
  sel("store").addEventListener("change", () => onChange && onChange());
  sel("cat").addEventListener("change", async () => { await refillProducts(); onChange && onChange(); });
}
function typeParams(prefix, q) {
  for (const [n, k] of [["type", "store_type"], ["store", "store_id"], ["cat", "category_id"]]) {
    const v = $(`#${prefix}-${n}`)?.value; if (v) q.set(k, v);
  }
  return q;
}

// ------------------------------------------------------------------ страница входа
function heroChart() {
  const el = $("#hero-chart");
  if (!el || $("#login-view").classList.contains("hidden") || getComputedStyle(el).display === "none") return;
  const n = 60, h = 40, hist = [], fc = [], lo = [], hi = [];
  for (let i = 0; i < n; i++) {
    const v = 50 + 12 * Math.sin(i / 3.2) + i * 0.35 + 6 * Math.sin(i * 1.7);
    if (i < h) { hist.push(+v.toFixed(1)); fc.push(null); lo.push(null); hi.push(null); }
    else { hist.push(null); fc.push(+(v - 2 * Math.sin(i * 1.7)).toFixed(1)); const w = 4 + (i - h) * 0.5; lo.push(+(fc[i] - w).toFixed(1)); hi.push(+(2 * w).toFixed(1)); }
  }
  fc[h - 1] = hist[h - 1];
  const old = echarts.getInstanceByDom(el); old && old.dispose();
  const c = echarts.init(el);
  c.setOption({
    animationDuration: 1400, grid: { left: 0, right: 0, top: 6, bottom: 0 },
    xAxis: { type: "category", show: false, data: hist.map((_, i) => i), boundaryGap: false }, yAxis: { type: "value", show: false, min: 20 },
    series: [
      { type: "line", data: lo, stack: "b", symbol: "none", lineStyle: { opacity: 0 } },
      { type: "line", data: hi, stack: "b", symbol: "none", lineStyle: { opacity: 0 }, areaStyle: { color: "rgba(255,255,255,.18)" } },
      { type: "line", data: hist, symbol: "none", smooth: true, lineStyle: { color: "rgba(255,255,255,.9)", width: 2 } },
      { type: "line", data: fc, symbol: "none", smooth: true, lineStyle: { color: "#8fe0c8", width: 2.5, type: [6, 4] } },
    ],
  });
  window.addEventListener("resize", () => c.isDisposed() || c.resize());
}

async function login(e) {
  e.preventDefault();
  const f = new FormData(e.target);
  const btn = e.target.querySelector("button[type=submit]");
  btn.disabled = true; btn.textContent = "Вход…";
  try {
    const r = await api("/auth/login", { method: "POST", body: { username: f.get("username"), password: f.get("password") } });
    state.token = r.access_token; localStorage.setItem("token", r.access_token);
    $("#login-error").textContent = "";
    await start();
  } catch (err) { $("#login-error").textContent = err.message; }
  btn.disabled = false; btn.textContent = "Войти";
}
function logout() {
  if (state.token) api("/auth/logout", { method: "POST" }).catch(() => {});
  state.token = null; state.user = null; state.cache = {}; localStorage.removeItem("token");
  disposeCharts(); clearInterval(state.poll);
  $("#app-view").classList.add("hidden"); $("#login-view").classList.remove("hidden");
  heroChart();
}
$("#login-form").addEventListener("submit", login);
$$(".demo-users button").forEach((b) => b.addEventListener("click", () => {
  const f = $("#login-form"); f.username.value = b.dataset.u; f.password.value = b.dataset.p;
  f.requestSubmit ? f.requestSubmit() : f.dispatchEvent(new Event("submit", { cancelable: true }));
}));
$("#logout-btn").addEventListener("click", logout);

const closeSidebar = () => { $("#sidebar").classList.remove("open"); $("#backdrop").classList.add("hidden"); };
$("#menu-toggle").addEventListener("click", () => { const open = $("#sidebar").classList.toggle("open"); $("#backdrop").classList.toggle("hidden", !open); });
$("#backdrop").addEventListener("click", closeSidebar);

$("#forgot-link").addEventListener("click", (e) => {
  e.preventDefault();
  modal(`<h3>${ic("lock")} Восстановление пароля</h3>
    <label>Логин<input id="fp-user"></label><button class="btn" id="fp-send">${ic("send")}Получить код на почту</button>
    <label>Код из письма<input id="fp-token"></label><label>Новый пароль<input id="fp-pass" type="password"></label>
    <div class="row" style="justify-content:flex-end"><button class="btn" data-close>Закрыть</button><button class="btn primary" id="fp-reset">Сменить пароль</button></div>
    <div id="fp-msg" class="small muted"></div>`, (m) => {
    $("#fp-send", m).onclick = async () => {
      try {
        const r = await api("/auth/forgot", { method: "POST", body: { username: $("#fp-user", m).value } });
        $("#fp-msg", m).textContent = r.message + (r.dev_token ? `. SMTP не настроен – код: ${r.dev_token}` : "");
        if (r.dev_token) $("#fp-token", m).value = r.dev_token;
      } catch (err) { $("#fp-msg", m).textContent = err.message; }
    };
    $("#fp-reset", m).onclick = async () => {
      try { await api("/auth/reset", { method: "POST", body: { token: $("#fp-token", m).value, new_password: $("#fp-pass", m).value } }); closeModal(); toast("Пароль изменён"); }
      catch (err) { $("#fp-msg", m).textContent = err.message; }
    };
  });
});

// ------------------------------------------------------------------ каркас приложения
function paintUser() {
  const name = state.user.full_name || state.user.username;
  $("#user-name").textContent = name;
  $("#user-role").textContent = ROLE_NAMES[state.user.role];
  $("#user-avatar").textContent = initials(name);
}

async function start() {
  try { state.user = await api("/auth/me"); } catch (_) { return logout(); }
  $("#login-view").classList.add("hidden"); $("#app-view").classList.remove("hidden");
  paintUser();
  const pages = PAGES.filter((p) => p.roles.includes(state.user.role));
  let nav = `<div class="brand"><span class="brand-mark">${ic("trend")}</span><div>DemandAI<small>прогнозирование спроса</small></div></div>`;
  let group = null;
  for (const p of pages) {
    if (p.group !== group) { group = p.group; nav += `<div class="nav-label">${group}</div>`; }
    nav += `<a href="#${p.id}" data-page="${p.id}">${ic(p.icon)}<span>${p.title}</span></a>`;
  }
  nav += `<div class="side-foot" id="side-foot"><b>${ic("cpu")} ИИ-модель</b><span>…</span></div>`;
  nav += `<div class="small muted" style="padding:8px 12px 0">${esc($("#app-version")?.textContent || "")}</div>`;
  $("#sidebar").innerHTML = nav;
  $$("#sidebar a").forEach((a) => a.addEventListener("click", closeSidebar));
  if (!pages.find((p) => "#" + p.id === location.hash)) location.hash = pages[0].id;
  route(); loadNotifications(); loadSideFoot();
}
async function loadSideFoot() {
  const el = $("#side-foot"); if (!el) return;
  if (!can("analyst", "manager", "executive")) { el.innerHTML = `<b>${ic("server")} Сервер</b><span>Роль: ${ROLE_NAMES[state.user.role]}</span>`; return; }
  try {
    const list = await api("/models");
    const a = list.find((m) => m.is_active);
    el.innerHTML = a ? `<b>Активная модель</b>${esc(a.name)}<br>WAPE ${fmt(a.wape, 1)} % · обучена ${fdate(a.created_at)}` : `<b>Активная модель</b>не обучена`;
  } catch (_) { el.classList.add("hidden"); }
}
window.addEventListener("hashchange", () => route());

function route(keepScroll = false) {
  if (!state.user) return;
  const id = location.hash.slice(1);
  const page = PAGES.find((p) => p.id === id && p.roles.includes(state.user.role));
  if (!page) return;
  $$(".sidebar a").forEach((a) => a.classList.toggle("active", a.dataset.page === id));
  $("#page-title").textContent = page.title;
  document.title = `${page.title} – DemandAI`;
  closeSidebar();
  disposeCharts(); clearInterval(state.poll);
  const y = window.scrollY;
  const content = $("#content");
  if (!keepScroll) {
    content.innerHTML = `<div class="skeleton" style="height:56px;width:40%"></div><div class="kpis">${'<div class="skeleton" style="height:118px"></div>'.repeat(4)}</div><div class="skeleton" style="height:320px"></div>`;
  }
  VIEWS[id]().then(() => {
    hydrateIcons(content);
    content.classList.remove("enter"); void content.offsetWidth; if (!keepScroll) content.classList.add("enter");
    if (keepScroll) window.scrollTo(0, y); else window.scrollTo(0, 0);
  }).catch((e) => { content.innerHTML = `<div class="card">${empty(esc(e.message), "alert")}</div>`; });
}

// ------------------------------------------------------------------ уведомления
async function loadNotifications() {
  try {
    const list = await api("/notifications");
    const unread = list.filter((n) => !n.is_read).length;
    $("#notif-count").textContent = unread > 9 ? "9+" : unread; $("#notif-count").classList.toggle("hidden", !unread);
    $("#notif-panel").innerHTML = `<h3>Уведомления</h3>` + (list.length ? list.map((n) =>
      `<div class="notif-item ${n.is_read ? "read" : ""}"><span class="dot"></span><div>${esc(n.message)}<div class="small muted">${fdt(n.created_at)}</div></div></div>`).join("") : empty("Нет уведомлений", "bell"));
    state.notifs = list;
  } catch (_) { /* */ }
}
$("#notif-btn").addEventListener("click", async (e) => {
  e.stopPropagation();
  const p = $("#notif-panel"); p.classList.toggle("hidden");
  if (!p.classList.contains("hidden")) {
    for (const n of (state.notifs || []).filter((x) => !x.is_read)) await api(`/notifications/${n.id}/read`, { method: "POST" }).catch(() => {});
    setTimeout(loadNotifications, 600);
  }
});
document.addEventListener("click", (e) => { const p = $("#notif-panel"); if (!p.classList.contains("hidden") && !p.contains(e.target)) p.classList.add("hidden"); });
setInterval(() => state.user && loadNotifications(), 30000);

// ------------------------------------------------------------------ строительные блоки страниц
function kpiTile({ label, value, icon, tone = "", delta = null, invert = false, unit = " %", note = "", spark = null, id = "" }) {
  let d = "";
  if (delta !== null && delta !== undefined) {
    const good = (invert ? -delta : delta) >= 0;
    d = `<span class="delta ${good ? "up" : "down"}">${delta > 0 ? "▲" : delta < 0 ? "▼" : "•"} ${fmt(Math.abs(delta), 1)}${invert ? " п.п." : unit}</span><span>к пред. периоду</span>`;
  }
  return `<div class="card kpi">
    <div class="top"><span class="ico ${tone}">${ic(icon)}</span><span class="l">${label}</span></div>
    <div class="v">${value}</div><div class="d">${d}${note ? `<span>${note}</span>` : ""}</div>${spark ? `<div class="spark" id="${id}"></div>` : ""}</div>`;
}

function sparkline(el, data, color) {
  if (!el || !data?.length) return;
  chart(el, {
    animation: false, grid: { left: 0, right: 0, top: 2, bottom: 2 },
    xAxis: { type: "category", show: false, boundaryGap: false, data: data.map((_, i) => i) }, yAxis: { type: "value", show: false, scale: true },
    series: [{ type: "line", data, symbol: "none", smooth: 0.3, lineStyle: { width: 1.6, color },
      areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: color + "40" }, { offset: 1, color: color + "00" }]) } }],
  });
}
// Недельное сглаживание для спарклайнов (дневной шум мешает увидеть тренд)
const weekly = (arr) => { const out = []; for (let i = 0; i < arr.length; i += 7) out.push(arr.slice(i, i + 7).reduce((a, b) => a + (b || 0), 0)); return out; };

// Горизонтальные столбцы с подписью значения на конце
function hbar(el, items, { color, colors, unit = "", digits = 0, labelWidth = 120 } = {}) {
  const rows = [...items].reverse();
  const k = ink();
  labelWidth = Math.min(labelWidth, Math.max(70, Math.round((el?.clientWidth || 400) * 0.32)));
  return chart(el, {
    grid: { left: 8, right: 84, top: 4, bottom: 4, containLabel: true },
    tooltip: { trigger: "item", formatter: (p) => `${esc(p.name)}<br><b>${fmt(p.value, digits)}${unit}</b>` },
    xAxis: { type: "value", show: false },
    yAxis: { type: "category", data: rows.map((r) => r.name), axisLine: { show: false }, axisLabel: { color: k.text2, width: labelWidth, overflow: "truncate" } },
    series: [{ type: "bar", barMaxWidth: 18, barCategoryGap: "35%",
      data: rows.map((r, i) => ({ value: r.value, itemStyle: { color: colors ? colors[rows.length - 1 - i] : (color || pal()[0]), borderRadius: [0, 4, 4, 0] } })),
      label: { show: true, position: "right", color: k.text2, formatter: (p) => (Math.abs(p.value) >= 1e5 ? fshort(p.value) : fmt(p.value, digits)) + unit } }],
  });
}

// ------------------------------------------------------------------ страницы
const VIEWS = {};

// Мини-график ряда в таблице: серым – продажи до прогноза, цветом – прогноз. У каждого ряда своя шкала.
function rowSpark(hist, pred) {
  const all = [...hist, ...pred]; if (all.length < 2) return "";
  const W = 150, H = 34, top = Math.max(...all, 1e-9), n = all.length - 1;
  const pts = (arr, from) => arr.map((v, i) => `${((from + i) / n * W).toFixed(1)},${(H - 2 - v / top * (H - 4)).toFixed(1)}`).join(" ");
  const from = Math.max(hist.length - 1, 0);
  return `<svg class="row-spark" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true">
    <polyline points="${pts(hist, 0)}" style="stroke:${ink().neutral}"/><polyline points="${pts([...hist.slice(-1), ...pred], from)}" style="stroke:${pal()[0]};stroke-width:1.8"/></svg>`;
}
const signed = (v) => v === null || v === undefined ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${fmt(Math.abs(v))} %`;

// Что именно прогнозировали: «Ноутбуки · Техника «Алматы Mega»» – чтобы запросы в истории различались
function requestScope(r) {
  const c = state.cache, by = (list, id) => (list || []).find((x) => x.id === id)?.name;
  const what = r.product_ids?.length ? r.product_ids.map((id) => by(c.products, id)).filter(Boolean).join(", ") : by(c.categories, r.category_id) || "Все товары";
  const where = by(c.stores, r.store_id) || (c.storeTypes || []).find((t) => t.code === r.store_type)?.name || "вся сеть";
  return `${what} · ${where}`;
}

VIEWS.dashboard = async () => {
  $("#content").innerHTML = `
    ${pageHead("Дашборд ключевых показателей", "Продажи, точность прогноза и состояние запасов", `<button class="btn" id="k-export">${ic("download")}PDF-отчёт</button>`)}
    <div class="card toolbar">
      <label>Период<select id="k-days"><option value="30">30 дней</option><option value="90" selected>90 дней</option><option value="180">180 дней</option><option value="365">365 дней</option></select></label>
      ${await typeFilters("k", { allStores: "Вся сеть" })}
    </div>
    <div id="k-body" style="display:flex;flex-direction:column;gap:18px"></div>
    ${datasetNote()}`;
  const load = async () => {
    disposeCharts();
    const q = typeParams("k", new URLSearchParams({ days: $("#k-days").value }));
    const k = await api(`/reports/kpi?${q}`);
    if (k.empty) { $("#k-body").innerHTML = `<div class="card">${empty("Нет данных. Аналитик должен загрузить продажи.", "database")}</div>`; return; }
    const c = k.cards, P = pal();
    const totalRev = k.top_products.reduce((a, t) => a + t.revenue, 0) || 1;
    $("#k-body").innerHTML = `
      <div class="kpis dash">
        ${kpiTile({ label: `Выручка, ${cur()}`, value: fshort(c.revenue), icon: "coins", delta: c.revenue_change, spark: true, id: "sp-rev" })}
        ${kpiTile({ label: "Продано, ед.", value: fshort(c.units), icon: "box", tone: "c2", delta: c.units_change, spark: true, id: "sp-qty" })}
        ${kpiTile({ label: "Точность за неделю", value: c.forecast_accuracy === null ? "–" : fmt(c.forecast_accuracy, 1) + " %", icon: "target", tone: "c3", note: `${esc(c.active_model || "модель не обучена")}${c.model_wape !== null ? ` · WAPE по дням ${fmt(c.model_wape, 1)} %` : ""}` })}
        ${kpiTile({ label: "Уровень дефицита", value: c.stockout_rate === null ? "–" : fmt(c.stockout_rate, 2) + " %", icon: "alert", tone: "c4", delta: c.stockout_change, invert: true })}
        ${kpiTile({ label: "Оборачиваемость запасов", value: fmt(c.inventory_turnover, 1), icon: "refresh", tone: "c5", note: `запас ≈ ${fmt(c.days_of_supply, 1)} дн. продаж` })}
        ${kpiTile({ label: "Рекомендации к заказу", value: fmt(c.recommendations_open), icon: "cart", tone: "c6", note: `утверждено ${fmt(c.recommendations_approved)}${c.realized_mape !== null ? ` · факт. MAPE ${fmt(c.realized_mape, 1)} %` : ""}` })}
      </div>
      <div class="card"><div class="card-head"><h3>Продажи по дням</h3>${seg("k-metric", [["revenue", `Выручка, ${cur()}`], ["quantity", "Количество, ед."]], "revenue")}</div><div class="chart" id="ch-daily"></div></div>
      <div class="grid g2">
        <div class="card"><div class="card-head"><h3>Выручка по типам магазинов, ${cur()}</h3></div><div class="chart xs" id="ch-type"></div></div>
        <div class="card"><div class="card-head"><h3>Топ-10 категорий по выручке, ${cur()}</h3></div><div class="chart xs" id="ch-cat"></div></div>
      </div>
      <div class="grid g2">
        <div class="card"><div class="card-head"><h3>Продажи по магазинам, ед.</h3><span class="sub">Цвет – тип магазина</span></div><div class="chart sm" id="ch-store"></div></div>
        <div class="card"><div class="card-head"><h3>Дефицит по магазинам, % дней без остатка</h3></div><div class="chart sm" id="ch-so"></div></div>
      </div>
      <div class="card"><div class="card-head"><h3>Топ-10 товаров по выручке</h3></div><div class="table-wrap"><table><thead><tr><th>#</th><th>SKU</th><th>Товар</th><th class="num">Продано, ед.</th><th class="num">Выручка, ${cur()}</th><th style="width:22%">Доля в топ-10</th></tr></thead>
        <tbody>${k.top_products.map((t, i) => `<tr><td class="muted">${i + 1}</td><td><code>${esc(t.sku)}</code></td><td>${esc(t.product)}</td><td class="num">${fmt(t.quantity)}</td><td class="num"><b>${fmt(t.revenue)}</b></td>
          <td><div class="share"><span style="width:${(t.revenue / totalRev * 100).toFixed(1)}%"></span></div></td></tr>`).join("")}</tbody></table></div></div>`;

    sparkline($("#sp-rev"), weekly(k.daily.revenue), "#8fe0c8");
    sparkline($("#sp-qty"), weekly(k.daily.quantity), P[1]);

    const daily = (metric) => {
      const color = metric === "revenue" ? P[0] : P[1];
      const unit = metric === "revenue" ? ` ${cur()}` : " ед.";
      chart($("#ch-daily"), {
        tooltip: { trigger: "axis", axisPointer: { type: "line", lineStyle: { color: ink().text3, type: [4, 4] } },
          formatter: (ps) => `${fdate(ps[0].axisValue)}<br><b>${fmt(ps[0].value)}${unit}</b>` },
        grid: { left: 8, right: 16, top: 16, bottom: 56, containLabel: true },
        xAxis: { type: "category", data: k.daily.dates, boundaryGap: false, axisLabel: { formatter: (v) => fday(v) } },
        yAxis: { type: "value", axisLabel: { formatter: (v) => fshort(v) } },
        dataZoom: [{ type: "inside" }, { type: "slider", height: 22, bottom: 8 }],
        series: [{ name: metric, type: "line", showSymbol: false, data: k.daily[metric], lineStyle: { width: 2, color }, itemStyle: { color },
          areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: color + "33" }, { offset: 1, color: color + "00" }]) } }],
      });
    };
    daily("revenue");
    bindSeg("k-metric", daily);

    hbar($("#ch-type"), k.by_store_type.sort((a, b) => b.revenue - a.revenue).map((x) => ({ name: x.store_type, value: x.revenue })),
      { colors: k.by_store_type.map((x) => typeColor(typeCodeByName(x.store_type))), unit: ` ${cur()}` });
    hbar($("#ch-cat"), k.by_category.sort((a, b) => b.revenue - a.revenue).slice(0, 10).map((x) => ({ name: x.category, value: x.revenue })), { color: P[0], unit: ` ${cur()}` });
    const st = k.by_store.sort((a, b) => b.quantity - a.quantity);
    hbar($("#ch-store"), st.map((x) => ({ name: x.store, value: x.quantity })), { colors: st.map((x) => typeColor(storeByName(x.store)?.store_type)), labelWidth: 160 });
    const so = k.stockout_by_store.sort((a, b) => b.stockout_rate - a.stockout_rate);
    hbar($("#ch-so"), so.map((x) => ({ name: x.store, value: x.stockout_rate })), { color: ink().bad, unit: " %", digits: 1, labelWidth: 160 });
  };
  $("#k-days").addEventListener("change", load);
  bindTypeFilters("k", load, { allStores: "Вся сеть" });
  $("#k-export").onclick = () => download(`/reports/kpi?${typeParams("k", new URLSearchParams({ format: "pdf" }))}`, "kpi.pdf");
  await load();
};

VIEWS.forecast = async () => {
  const [models] = await Promise.all([api("/models"), lookups()]);
  const canMake = can("manager", "analyst");
  $("#content").innerHTML = `
    ${pageHead("Прогноз спроса", "Прогноз на 7–90 дней с интервалами 80 % и 95 %")}
    ${canMake ? `<div class="card"><div class="toolbar">
      ${await typeFilters("f", { allStores: "Вся сеть", products: true })}
      <label>Горизонт, дней<select id="f-h"><option>7</option><option>14</option><option selected>30</option><option>90</option></select></label>
      <label>Модель<select id="f-model">${opts(models, (m) => `${m.name}${m.is_active ? " (активная)" : ""} · WAPE ${fmt(m.wape, 1)} %`, "Активная модель")}</select></label>
      <button class="btn primary" id="f-run">${ic("play")}Построить прогноз</button></div></div>` : ""}
    <div class="grid g-side">
      <div class="card" id="f-result">${empty(`Выберите прогноз из списка${canMake ? " или постройте новый" : ""}.`, "trend")}</div>
      <div class="card"><div class="card-head"><h3>История запросов</h3></div><div class="table-wrap" id="f-list" style="max-height:640px"></div></div>
    </div>`;
  const loadList = async (selectId) => {
    const list = await api("/forecasts");
    $("#f-list").innerHTML = list.length ? `<table><tbody>${list.map((r) => `<tr class="clickable" data-id="${r.id}"><td class="req"><div class="req-top"><b>№${r.id}</b><span class="small muted">${fdt(r.created_at)}</span>${pill(r.status)}</div>
      <b>${esc(requestScope(r))}</b><div class="small muted">${r.horizon_days} дн. · ${esc(r.model || "")}</div></td></tr>`).join("")}</tbody></table>` : empty("Пока нет прогнозов", "inbox");
    $$("#f-list tr[data-id]").forEach((tr) => tr.onclick = () => showForecast(+tr.dataset.id));
    if (selectId || list[0]) await showForecast(selectId || list[0].id);
  };
  if (canMake) {
    bindTypeFilters("f", null, { allStores: "Вся сеть" });
    $("#f-run").onclick = async () => {
      const btn = $("#f-run"); btn.disabled = true; btn.innerHTML = `${ic("clock")}Расчёт…`;
      try {
        const body = { horizon_days: +$("#f-h").value, store_type: $("#f-type").value || null, store_id: +$("#f-store").value || null, category_id: +$("#f-cat").value || null, model_id: +$("#f-model").value || null, product_ids: $("#f-prod").value ? [+$("#f-prod").value] : null };
        const r = await api("/forecasts", { method: "POST", body });
        toast(`Прогноз №${r.id} построен за ${r.duration_sec} с`); await loadList(r.id); loadNotifications();
      } catch (e) { toast(e.message, 6000); }
      btn.disabled = false; btn.innerHTML = `${ic("play")}Построить прогноз`;
    };
  }
  await loadList();
};

async function showForecast(id, productId, storeId) {
  $$("#f-list tr").forEach((tr) => tr.classList.toggle("sel", +tr.dataset.id === id));
  const q = new URLSearchParams(); if (productId) q.set("product_id", productId); if (storeId) q.set("store_id", storeId);
  const f = await api(`/forecasts/${id}?${q}`);
  disposeCharts();
  const r = f.request, P = pal(), K = ink();
  const sel = productId ? f.series.find((s) => s.product_id === productId && s.store_id === storeId) : null;
  const tot = f.series.reduce((a, s) => a + (s.total_pred || 0), 0);
  const ch = (s, none) => s.change_pct ?? none;
  const order = { up: (a, b) => ch(b, -1e9) - ch(a, -1e9), down: (a, b) => ch(a, 1e9) - ch(b, 1e9), qty: (a, b) => b.total_pred - a.total_pred }[state.fcSort];
  const sorted = order ? [...f.series].sort(order) : f.series;
  $("#f-result").innerHTML = `
    <div class="card-head"><h3>Прогноз №${r.id} · ${r.horizon_days} дн. с ${fdate(r.start_date)}</h3>${exportBtns('data-exp="1"')}
      <span class="sub">${esc(requestScope(r))} · ${esc(r.model || "")} · рядов: ${f.series.length} · итого ${fmt(tot)} ед.</span></div>
    <div class="callout" style="margin-bottom:8px">${ic("info")}<div>${sel ? `Ряд: <b>${esc(sel.sku)} ${esc(sel.product)}</b> · ${esc(sel.store)} · <a href="#" id="f-all">показать сумму по всем рядам</a>` : f.series.length > 1 ? "Показана сумма по всем рядам запроса, различия товаров в ней сглажены. Нажмите строку таблицы ниже, чтобы увидеть отдельный товар." : "Показан единственный ряд запроса."}</div></div>
    <div class="chart" id="ch-fc"></div>
    ${f.backtest ? `<div class="card-head" style="margin-top:14px"><h3>Прогноз и факт на отложенном периоде</h3>
        <span class="sub">WAPE ${fmt(f.backtest.wape, 1)} % · MAPE ${fmt(f.backtest.mape, 1)} % · MAE ${fmt(f.backtest.mae, 1)} · RMSE ${fmt(f.backtest.rmse, 1)} (дни дефицита исключены)</span></div>
      <div class="chart sm" id="ch-bt"></div>` : ""}
    <div class="card-head" style="margin-top:14px"><h3>Итог по товарам за горизонт</h3><span class="sub">серая линия – продажи до прогноза, цветная – прогноз</span>
      <label class="sort">Сортировка<select id="f-sort"><option value="sku">по артикулу</option><option value="up">сначала рост</option><option value="down">сначала спад</option><option value="qty">по объёму</option></select></label></div>
    <div class="table-wrap"><table><thead><tr><th>SKU</th><th>Товар</th><th>Магазин</th><th>Динамика</th><th class="num" title="Средний дневной прогноз к средним дневным продажам за столько же дней до прогноза">К прошлому периоду</th><th class="num">Прогноз, ед.</th><th class="num">95 % интервал</th></tr></thead><tbody id="f-rows">
    ${sorted.map((s) => `<tr class="clickable ${sel && s === sel ? "sel" : ""}" data-p="${s.product_id}" data-s="${s.store_id}"><td><code>${esc(s.sku)}</code></td><td>${esc(s.product)}</td><td>${esc(s.store)}</td>
      <td>${rowSpark(s.history, s.daily)}</td><td class="num">${signed(s.change_pct)}</td>
      <td class="num"><b>${fmt(s.total_pred)}</b></td><td class="num muted">${fmt(s.total_lower_95)} – ${fmt(s.total_upper_95)}</td></tr>`).join("")}
    </tbody></table></div>`;
  hydrateIcons($("#f-result"));
  $$("#f-result button[data-exp]").forEach((b) => b.onclick = () => download(`/forecasts/${id}/export?format=${b.dataset.fmt}`, `forecast_${id}.${b.dataset.fmt}`));
  $$("#f-result tr[data-p]").forEach((tr) => tr.onclick = () => showForecast(id, +tr.dataset.p, +tr.dataset.s));
  $("#f-sort").value = state.fcSort || "sku";
  $("#f-sort").onchange = (e) => { state.fcSort = e.target.value; showForecast(id, productId, storeId); };
  if (productId) $("#f-result").scrollIntoView({ block: "start", behavior: "smooth" });
  const all = $("#f-all"); if (all) all.onclick = (e) => { e.preventDefault(); showForecast(id); };

  const c = f.chart, h = f.history;
  const dates = [...h.dates, ...c.dates];
  const n = h.dates.length;
  const pad = (arr) => [...Array(n).fill(null), ...arr];
  const band = (lo, hi, name, alpha) => [
    { name, type: "line", stack: name, data: pad(lo), lineStyle: { opacity: 0 }, symbol: "none", itemStyle: { color: P[0], opacity: alpha * 3 }, tooltip: { show: false } },
    { name, type: "line", stack: name, data: pad(hi.map((v, i) => +(v - lo[i]).toFixed(2))), lineStyle: { opacity: 0 }, symbol: "none", itemStyle: { color: P[0] }, areaStyle: { color: P[0], opacity: alpha }, tooltip: { show: false } }];
  const fcLine = pad(c.pred); if (n) fcLine[n - 1] = h.quantity[n - 1];
  chart($("#ch-fc"), {
    tooltip: { trigger: "axis", formatter: (ps) => {
      const i = ps[0].dataIndex, j = i - n;
      let s = `<b>${fdate(dates[i])}</b>`;
      const fact = i < n ? h.quantity[i] : c.actual[j];
      if (fact !== null && fact !== undefined) s += `<br>Факт: <b>${fmt(fact, 1)}</b>`;
      if (j >= 0) s += `<br>Прогноз: <b>${fmt(c.pred[j], 1)}</b><br><span style="color:${K.text2}">80 %: ${fmt(c.lower_80[j], 1)} – ${fmt(c.upper_80[j], 1)}<br>95 %: ${fmt(c.lower_95[j], 1)} – ${fmt(c.upper_95[j], 1)}</span>`;
      return s;
    } },
    legend: { data: ["Факт", "Прогноз", "Интервал 80 %", "Интервал 95 %"], top: 0 },
    grid: { left: 8, right: 16, top: 36, bottom: 56, containLabel: true }, dataZoom: [{ type: "inside", start: 40 }, { type: "slider", start: 40, height: 22, bottom: 8 }],
    xAxis: { type: "category", data: dates, boundaryGap: false, axisLabel: { formatter: (v) => fday(v) } }, yAxis: { type: "value", name: "ед." },
    series: [...band(c.lower_95, c.upper_95, "Интервал 95 %", 0.12), ...band(c.lower_80, c.upper_80, "Интервал 80 %", 0.22),
      { name: "Факт", type: "line", showSymbol: false, data: [...h.quantity, ...c.actual], itemStyle: { color: K.neutral }, lineStyle: { width: 1.6, color: K.neutral } },
      { name: "Прогноз", type: "line", showSymbol: false, data: fcLine, itemStyle: { color: P[0] }, lineStyle: { width: 2.5, color: P[0] },
        markLine: n ? { symbol: "none", silent: true, lineStyle: { color: K.text3, type: [4, 4] }, label: { formatter: "начало прогноза", color: K.text2, position: "insideEndTop" }, data: [{ xAxis: n - 1 }] } : undefined }],
  });
  if (f.backtest) {
    const bt = f.backtest, d0 = new Date(bt.start);
    const bd = bt.actual.map((_, i) => new Date(d0.getTime() + i * 864e5).toISOString().slice(0, 10));
    chart($("#ch-bt"), { tooltip: { trigger: "axis", valueFormatter: (v) => fmt(v, 1) }, legend: { top: 0 }, grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
      xAxis: { type: "category", data: bd, boundaryGap: false, axisLabel: { formatter: (v) => fday(v) } }, yAxis: { type: "value" },
      series: [{ name: "Факт", type: "line", showSymbol: false, data: bt.actual, itemStyle: { color: K.neutral }, lineStyle: { width: 1.6, color: K.neutral } },
        { name: "Прогноз модели", type: "line", showSymbol: false, data: bt.pred, itemStyle: { color: P[1] }, lineStyle: { width: 2, color: P[1] } }] });
  }
}

VIEWS.purchases = async () => {
  const canEdit = can("manager");
  const repl = canEdit ? await api("/models/settings/replenishment") : null;
  $("#content").innerHTML = `
    ${pageHead("Рекомендации по закупкам", "Что, сколько и когда заказать по последнему прогнозу",
      `<div class="row">${exportBtns('data-rexp="1"', ["xlsx", "pdf"])}${canEdit ? `<button class="btn primary" id="r-send">${ic("send")}Передать утверждённые в ERP</button>` : ""}</div>`)}
    <div class="card toolbar">
      ${await typeFilters("r")}
      <label>Статус<select id="r-status"><option value="">Все</option><option value="new">Новые</option><option value="approved">Утверждённые</option><option value="rejected">Отклонённые</option><option value="sent">Переданные</option></select></label>
    </div>
    <div class="kpis" id="r-kpis"></div>
    <div class="callout">${ic("info")}<div>Расчёт: <b>заказ = спрос за период покрытия + страховой запас − текущий остаток</b>, с округлением до кратности упаковки.
      Страховой запас = z(уровень сервиса) × σ прогноза за срок поставки. Для скоропортящихся товаров период покрытия ограничен сроком годности.
      ${canEdit ? `<div class="row" style="margin-top:10px"><label>Уровень сервиса<input id="r-sl" type="number" step="0.01" min="0.5" max="0.999" value="${repl.service_level}"></label>
      <label>Срок поставки по умолчанию, дн.<input id="r-lt" type="number" min="1" value="${repl.default_lead_time}"></label><button class="btn" id="r-save">${ic("check")}Сохранить для новых прогнозов</button></div>` : ""}</div></div>
    <div class="card"><div class="card-head"><h3>Позиции</h3><span class="sub" id="r-head"></span></div><div class="table-wrap" style="max-height:620px" id="r-table"></div></div>`;
  let current = [];
  const load = async () => {
    const q = typeParams("r", new URLSearchParams());
    q.delete("category_id");
    if ($("#r-status").value) q.set("status", $("#r-status").value);
    const [r] = await Promise.all([api(`/recommendations?${q}`), lookups()]);
    const cat = $("#r-cat").value ? $("#r-cat").selectedOptions[0].textContent : null;
    current = cat ? r.items.filter((x) => x.category === cat) : r.items; state.recReq = r.request_id;
    const cnt = (s) => current.filter((x) => x.status === s).length;
    $("#r-kpis").innerHTML =
      kpiTile({ label: "Позиций к заказу", value: fmt(current.length), icon: "cart", note: r.request_id ? `по прогнозу №${r.request_id}` : "" }) +
      kpiTile({ label: "Всего к заказу, ед.", value: fshort(current.reduce((a, x) => a + (x.final_qty || 0), 0)), icon: "box", tone: "c2" }) +
      kpiTile({ label: "Ожидают решения", value: fmt(cnt("new")), icon: "clock", tone: "c6" }) +
      kpiTile({ label: "Утверждено / передано", value: `${fmt(cnt("approved"))} / ${fmt(cnt("sent"))}`, icon: "check", tone: "c3" });
    $("#r-head").textContent = r.request_id ? `По прогнозу №${r.request_id}. Позиций: ${current.length}` : "";
    if (!current.length) { $("#r-table").innerHTML = empty(r.request_id ? "Нет позиций под выбранные фильтры" : "Нет рекомендаций – постройте прогноз", "cart"); return; }
    $("#r-table").innerHTML = `<table><thead><tr><th>Дата заказа</th><th>SKU</th><th>Товар</th><th>Магазин</th><th class="num">Остаток</th><th class="num">Спрос</th><th class="num">Страх. запас</th><th class="num">Рекомендовано</th><th class="num">К заказу</th><th>Статус</th>${canEdit ? "<th></th>" : ""}</tr></thead><tbody>
      ${current.map((x) => { const s = storeByName(x.store); return `<tr data-id="${x.id}"><td>${fdate(x.order_date)}</td><td><code>${esc(x.sku)}</code></td><td>${esc(x.product)}</td>
        <td>${esc(x.store)}<div>${typeTag(s?.store_type, s?.store_type_name)}</div></td>
        <td class="num">${fmt(x.current_stock)}</td><td class="num" title="за ${x.coverage_days} дн.">${fmt(x.forecast_demand)}</td><td class="num">${fmt(x.safety_stock)}</td><td class="num">${fmt(x.recommended_qty)}</td>
        <td class="num">${canEdit && x.status !== "sent" ? `<input class="qty-input" type="number" min="0" value="${x.final_qty}">` : `<b>${fmt(x.final_qty)}</b>`}</td><td>${pill(x.status)}</td>
        ${canEdit ? `<td style="white-space:nowrap">${x.status !== "sent" ? `<button class="btn sm ok-btn" data-act="approved" title="Утвердить">${ic("check")}</button> <button class="btn sm danger" data-act="rejected" title="Отклонить">${ic("x")}</button>` : ""}</td>` : ""}</tr>`; }).join("")}</tbody></table>`;
    if (canEdit) {
      $$("#r-table tr[data-id]").forEach((tr) => {
        const id = +tr.dataset.id;
        tr.querySelectorAll("button[data-act]").forEach((b) => b.onclick = async () => {
          const inp = tr.querySelector("input");
          try { await api(`/recommendations/${id}`, { method: "PATCH", body: { status: b.dataset.act, final_qty: inp ? +inp.value : undefined } }); await load(); }
          catch (e) { toast(e.message); }
        });
        const inp = tr.querySelector("input");
        if (inp) inp.onchange = async () => { try { await api(`/recommendations/${id}`, { method: "PATCH", body: { final_qty: +inp.value } }); toast("Количество сохранено"); } catch (e) { toast(e.message); } };
      });
    }
  };
  $("#r-status").addEventListener("change", load);
  bindTypeFilters("r", load);
  $$("button[data-rexp]").forEach((b) => b.onclick = () => download(`/reports/recommendations?format=${b.dataset.fmt}${state.recReq ? "&request_id=" + state.recReq : ""}`, `recommendations.${b.dataset.fmt}`));
  if (canEdit) {
    $("#r-send").onclick = async () => {
      const ids = current.filter((x) => x.status === "approved").map((x) => x.id);
      if (!ids.length) return toast("Сначала утвердите позиции (✓)");
      if (!await confirmModal("Передать заказы в ERP?", `Будет передано утверждённых позиций: <b>${ids.length}</b>.`, "Передать")) return;
      try { const r = await api("/recommendations/send", { method: "POST", body: { ids } }); toast(`Передано позиций: ${r.sent} → ${r.target}`, 6000); await load(); }
      catch (e) { toast(e.message); }
    };
    $("#r-save").onclick = async () => {
      try { await api("/models/settings/replenishment", { method: "PUT", body: { service_level: +$("#r-sl").value, default_lead_time: +$("#r-lt").value } }); toast("Сохранено"); }
      catch (e) { toast(e.message); }
    };
  }
  await load();
};

VIEWS.data = async () => {
  $("#content").innerHTML = `
    ${pageHead("Данные", "Загрузка продаж и справочников, внешние факторы, контроль качества")}
    <div class="kpis" id="d-stats"></div>
    <div class="grid g2">
      <div class="card"><div class="card-head"><h3>Загрузка файла</h3><span class="sub">CSV или XLSX, до 50 МБ</span></div>
        <label class="dropzone" id="d-drop">${ic("upload")}<b id="d-fname">Перетащите файл сюда</b><div class="small">или нажмите, чтобы выбрать</div><input type="file" id="d-file" accept=".csv,.xlsx,.xls"></label>
        <div class="row" style="margin-top:12px"><label>Тип данных<select id="d-type"><option value="">Определить автоматически</option><option value="sales">Продажи</option><option value="products">Товары</option><option value="stores">Магазины</option><option value="external">Внешние факторы</option></select></label>
          <button class="btn primary" id="d-upload">${ic("upload")}Загрузить</button></div>
        <p class="small muted">Продажи: date, sku, store, quantity [, revenue, stock_left, is_promo, price]. Товары: sku, name [, category, unit, price, shelf_life, lead_time_days, pack_size].
        Магазины: code, name [, city, region, store_type]. Внешние факторы: date, region [, temperature, precipitation, is_holiday]. Допускаются русские названия колонок (дата, артикул, магазин, количество…).</p>
        <pre id="d-result" class="hidden"></pre></div>
      <div class="card"><div class="card-head"><h3>Внешние факторы</h3></div>
        <p class="small muted" style="margin-top:0">Праздники берутся из производственного календаря (библиотека holidays), погода – из открытого API Open-Meteo (нужен интернет, ключ не требуется).</p>
        <div class="row"><button class="btn" id="d-hol">${ic("calendar")}Обновить праздники</button><button class="btn" id="d-weather">${ic("refresh")}Праздники + погода</button></div>
        <div id="d-ext" class="small muted" style="margin-top:8px"></div></div>
    </div>
    <div class="card"><div class="card-head"><h3>Контроль качества данных</h3></div><div id="d-quality">${'<div class="skeleton"></div>'}</div></div>
    <div class="card"><div class="card-head"><h3>Журнал загрузок</h3></div><div class="table-wrap" id="d-log"></div></div>`;
  const loadAll = async () => {
    const [st, log, q] = await Promise.all([api("/data/stats"), api("/data/imports"), api("/data/quality")]);
    $("#d-stats").innerHTML =
      kpiTile({ label: "Записей продаж", value: fmt(st.sales_rows), icon: "database" }) +
      kpiTile({ label: "Период данных", value: `<span style="font-size:18px">${fdate(st.date_from)} – ${fdate(st.date_to)}</span>`, icon: "calendar", tone: "c5" }) +
      kpiTile({ label: "Товаров", value: fmt(st.products), icon: "box", tone: "c2" }) +
      kpiTile({ label: "Магазинов", value: fmt(st.stores), icon: "store", tone: "c3" });
    $("#d-log").innerHTML = log.length ? `<table><thead><tr><th>Дата</th><th>Источник</th><th>Тип</th><th class="num">Строк</th><th class="num">Загружено</th><th class="num">Отклонено</th><th>Статус</th><th>Сообщение</th></tr></thead><tbody>
      ${log.map((l) => `<tr><td>${fdt(l.created_at)}</td><td>${esc(l.source)}</td><td>${esc(l.data_type)}</td><td class="num">${fmt(l.rows_total)}</td><td class="num">${fmt(l.rows_loaded)}</td><td class="num ${l.rows_rejected ? "warn" : ""}">${fmt(l.rows_rejected)}</td><td>${pill(l.status)}</td><td class="small">${esc(l.message || "")}</td></tr>`).join("")}</tbody></table>` : empty("Загрузок ещё не было");
    const s = q.summary || {};
    const qt = (label, v, icon, warnIf = true) => `<div class="card kpi"><div class="top"><span class="ico ${v && warnIf ? "c6" : "c3"}">${ic(v && warnIf ? icon : "check")}</span><span class="l">${label}</span></div><div class="v">${fmt(v)}</div></div>`;
    $("#d-quality").innerHTML = q.rows ? `<div class="kpis">
        ${qt("Рядов товар × магазин", q.series, "layers", false)}${qt("Пропуски значений", s.missing_values, "alert")}${qt("Пропущенные дни", s.gap_days, "calendar")}
        ${qt("Выбросы (робастный z > 5)", s.outliers, "alert")}${qt("Дни без продаж", s.zero_sales_days, "inbox", false)}${qt("Дубликаты в БД", s.duplicates, "layers")}</div>
      <div class="table-wrap" style="margin-top:14px"><table><thead><tr><th>SKU</th><th>Магазин</th><th>Замечания</th></tr></thead><tbody>
      ${q.issues.map((i) => `<tr><td><code>${esc(i.sku)}</code></td><td>${esc(i.store)}</td><td>${esc(i.problems.join("; "))}</td></tr>`).join("") || `<tr><td colspan=3>${empty("Замечаний нет", "check")}</td></tr>`}</tbody></table></div>` : empty("Нет данных", "database");
  };
  const drop = $("#d-drop"), file = $("#d-file");
  const showName = () => { $("#d-fname").textContent = file.files[0] ? file.files[0].name : "Перетащите файл сюда"; };
  file.addEventListener("change", showName);
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => { if (e.dataTransfer.files.length) { file.files = e.dataTransfer.files; showName(); } });
  $("#d-upload").onclick = async () => {
    const f = file.files[0]; if (!f) return toast("Выберите файл");
    const fd = new FormData(); fd.append("file", f); if ($("#d-type").value) fd.append("data_type", $("#d-type").value);
    $("#d-upload").disabled = true;
    try { const r = await api("/data/import", { method: "POST", form: fd }); $("#d-result").classList.remove("hidden"); $("#d-result").textContent = JSON.stringify(r, null, 2); state.cache = {}; toast("Файл загружен"); await loadAll(); }
    catch (e) { toast(e.message, 6000); }
    $("#d-upload").disabled = false;
  };
  const ext = async (w) => { $("#d-ext").textContent = "Загрузка…"; try { const r = await api(`/data/external/refresh?weather=${w}`, { method: "POST" }); $("#d-ext").textContent = `Праздничных записей: ${r.holidays}, погодных: ${r.weather}`; } catch (e) { $("#d-ext").textContent = e.message; } };
  $("#d-hol").onclick = () => ext(false); $("#d-weather").onclick = () => ext(true);
  await loadAll();
};

VIEWS.models = async () => {
  const [algos, feats, sched] = await Promise.all([api("/models/algorithms"), api("/models/settings/features"), api("/models/settings/schedule"), lookups()]);
  const days = { mon: "понедельник", tue: "вторник", wed: "среда", thu: "четверг", fri: "пятница", sat: "суббота", sun: "воскресенье" };
  const FEAT = { calendar: "календарь", holidays: "праздники", promo: "промоакции", price: "цена", weather: "погода" };
  $("#content").innerHTML = `
    ${pageHead("ИИ-модели", "Обучение, сравнение по MAPE/WAPE/MAE/RMSE и выбор активной модели")}
    <div class="grid g2">
      <div class="card"><div class="card-head"><h3>Сравнение моделей</h3>${seg("m-metric", [["pct", "MAPE / WAPE, %"], ["abs", "MAE / RMSE, ед."]], "pct")}<span class="sub">Последняя версия каждого алгоритма, меньше – лучше</span></div><div class="chart" id="ch-cmp" style="height:390px"></div></div>
      <div class="card"><div class="card-head"><h3>Обучение модели</h3></div>
        <div class="row"><label>Алгоритм<select id="m-algo">${Object.entries(algos).map(([k, v]) => `<option value="${k}">${v.name}</option>`).join("")}</select></label>
          <label class="check"><input type="checkbox" id="m-act"> активировать, если лучше</label></div>
        <label style="margin-top:10px">Гиперпараметры (JSON)<textarea id="m-hp" rows="5" spellcheck="false" style="font-family:ui-monospace,Consolas,monospace;font-size:12.5px"></textarea></label>
        <div class="row" style="margin-top:10px"><button class="btn primary" id="m-train">${ic("play")}Запустить обучение</button><span class="small muted" style="flex:1;min-width:200px">Идёт в фоне: LightGBM ≈ 2 с, Prophet ≈ 10 с, LSTM ≈ 20–40 с на демо-данных.</span></div>
        <div class="card-head" style="margin-top:14px"><h3>Задачи обучения</h3></div><div class="table-wrap" id="m-jobs" style="max-height:200px"></div></div>
    </div>
    <div class="card"><div class="card-head"><h3>Реестр моделей</h3><span class="sub">Нажмите строку, чтобы открыть карточку модели. * MAPE по рядам с регулярным спросом</span></div><div class="table-wrap" id="m-reg"></div></div>
    <div class="card hidden" id="m-detail"></div>
    <div class="grid g2">
      <div class="card"><div class="card-head"><h3>Настройка признаков</h3></div>
        <div class="row"><label>Лаги, дней (через запятую)<input id="ft-lags" value="${feats.lags.join(", ")}"></label><label>Окна скользящего среднего<input id="ft-win" value="${feats.rolling_windows.join(", ")}"></label></div>
        <div class="checks">${Object.entries(FEAT).map(([k, v]) => `<label class="check"><input type="checkbox" id="ft-${k}" ${feats[k] ? "checked" : ""}> ${v}</label>`).join("")}</div>
        <button class="btn" id="ft-save" style="margin-top:12px">${ic("check")}Сохранить (применится при следующем обучении)</button></div>
      <div class="card"><div class="card-head"><h3>Автоматическое переобучение</h3></div>
        <div class="row"><label class="check" style="flex:0 0 auto"><input type="checkbox" id="sc-on" ${sched.enabled ? "checked" : ""}> включено</label>
          <label>День недели<select id="sc-day">${Object.entries(days).map(([k, v]) => `<option value="${k}" ${k === sched.day_of_week ? "selected" : ""}>${v}</option>`).join("")}</select></label>
          <label>Час (UTC)<input id="sc-h" type="number" min="0" max="23" value="${sched.hour}"></label></div>
        <div class="checks">${Object.entries(algos).map(([k, v]) => `<label class="check"><input type="checkbox" class="sc-algo" value="${k}" ${sched.algorithms.includes(k) ? "checked" : ""}> ${v.name}</label>`).join("")}</div>
        <p class="small muted">Следующий запуск: ${esc(sched.status?.next_runs?.weekly_retrain || "планировщик выключен")}. Новая версия активируется, если её WAPE меньше текущей.</p>
        <button class="btn" id="sc-save">${ic("check")}Сохранить расписание</button></div>
    </div>`;
  const setHp = () => { $("#m-hp").value = JSON.stringify(algos[$("#m-algo").value].defaults, null, 1); };
  $("#m-algo").onchange = setHp; setHp();
  const loadJobs = async () => {
    const jobs = await api("/models/jobs");
    $("#m-jobs").innerHTML = jobs.length ? `<table><tbody>${jobs.map((j) => `<tr><td><b>#${j.id}</b> ${esc(j.algorithm)}<div class="small muted">${fdt(j.created_at)} · ${esc(j.trigger)}</div></td><td>${pill(j.status)}</td><td class="small">${esc(j.message || "")}</td></tr>`).join("")}</tbody></table>` : empty("Задач пока не было", "clock");
    return jobs.some((j) => j.status === "running" || j.status === "queued");
  };
  let L = [];
  const drawCmp = (mode) => {
    const keys = mode === "abs" ? ["mae", "rmse"] : ["mape", "wape"];
    const P = pal();
    chart($("#ch-cmp"), {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v) => fmt(v, 2) + (mode === "abs" ? "" : " %") },
      legend: { top: 0 }, grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
      xAxis: { type: "category", data: L.map((m) => m.name.replace(/ v\d+$/, "")) }, yAxis: { type: "value" },
      series: keys.map((k, i) => ({ name: k.toUpperCase(), type: "bar", barMaxWidth: 34, barGap: "12%", itemStyle: { color: P[i === 0 ? 0 : 2] },
        label: { show: true, position: "top", color: ink().text2, formatter: (p) => fmt(p.value, 1) }, data: L.map((m) => m[k]) })),
    });
  };
  const loadReg = async () => {
    const list = await api("/models");
    const best = Math.min(...list.map((m) => m.wape ?? Infinity));
    $("#m-reg").innerHTML = `<table><thead><tr><th>Модель</th><th class="num">MAPE*, %</th><th class="num">WAPE, %</th><th class="num">WAPE за неделю, %</th><th class="num">RMSE</th><th class="num">MAE</th><th>Набор данных</th><th>Создана</th><th></th></tr></thead><tbody>
      ${list.map((m) => `<tr class="clickable" data-id="${m.id}"><td><b>${esc(m.name)}</b> ${m.is_active ? pill("ok", "активная") : ""}</td>
        <td class="num">${fmt(m.mape, 2)}</td><td class="num">${m.wape === best ? `<b class="ok">${fmt(m.wape, 2)}</b>` : fmt(m.wape, 2)}</td><td class="num">${fmt(m.wape_week, 2)}</td><td class="num">${fmt(m.rmse, 2)}</td><td class="num">${fmt(m.mae, 2)}</td>
        <td class="small muted">${esc(m.dataset_ref || "")}</td><td class="small">${fdt(m.created_at)}</td><td>${m.is_active ? "" : `<button class="btn sm" data-act="${m.id}">Активировать</button>`}</td></tr>`).join("")}</tbody></table>`;
    $$("#m-reg button[data-act]").forEach((b) => b.onclick = async (e) => { e.stopPropagation(); await api(`/models/${b.dataset.act}/activate`, { method: "PATCH" }); toast("Модель активирована"); loadReg(); loadSideFoot(); });
    $$("#m-reg tr[data-id]").forEach((tr) => tr.onclick = () => showModel(+tr.dataset.id));
    const latest = {}; list.forEach((m) => { if (!latest[m.algorithm]) latest[m.algorithm] = m; });
    L = Object.values(latest);
    drawCmp(segVal("m-metric") || "pct");
  };
  bindSeg("m-metric", drawCmp);
  const showModel = async (id) => {
    $$("#m-reg tr[data-id]").forEach((tr) => tr.classList.toggle("sel", +tr.dataset.id === id));
    const m = await api(`/models/${id}`);
    const { products, stores, storeTypes } = await lookups();
    const pn = Object.fromEntries(products.map((p) => [p.id, p.sku])), sn = Object.fromEntries(stores.map((s) => [s.id, s.code]));
    const d = $("#m-detail"); d.classList.remove("hidden");
    const tile = (label, v, icon, tone) => `<div class="card kpi"><div class="top"><span class="ico ${tone}">${ic(icon)}</span><span class="l">${label}</span></div><div class="v">${v}</div></div>`;
    d.innerHTML = `<div class="card-head"><h3>${esc(m.name)}</h3>${m.is_active ? pill("ok", "активная") : ""}<button class="btn sm ghost" id="m-close">${ic("x")}</button>
        <span class="sub">Обучение ${fmt(m.train_seconds, 1)} с · данные до ${fdate(m.trained_until)} · ${esc(m.dataset_ref)}</span></div>
      <div class="kpis">${tile("MAPE*, %", fmt(m.mape, 1), "target", "c3")}${tile("WAPE, %", fmt(m.wape, 1), "layers", "")}${tile("WAPE за неделю, %", fmt(m.wape_week, 1), "calendar", "c5")}${tile("MAE, ед.", fmt(m.mae, 2), "trend", "c5")}${tile("RMSE, ед.", fmt(m.rmse, 2), "trend", "c2")}</div>
      ${m.baseline ? `<div class="small muted" style="margin-top:10px">Для сравнения, наивный прогноз (среднее по дню недели за 4 недели): MAPE ${fmt(m.baseline.mape, 1)} %, WAPE ${fmt(m.baseline.wape, 1)} %, за неделю ${fmt(m.baseline.wape_week, 1)} %, MAE ${fmt(m.baseline.mae, 2)}</div>` : ""}
      ${m.by_store_type ? `<div class="card-head" style="margin-top:16px"><h3>По типам магазинов</h3><span class="sub">MAPE по рядам с регулярным спросом (${m.regular_series}); для редкого спроса (${m.rare_series}) ориентируйтесь на MAE (п. 4.3 ТЗ)</span></div>
        <div class="kpis">${Object.entries(m.by_store_type).map(([t, v]) => `<div class="card kpi"><div class="top">${typeTag(t, storeTypes.find((x) => x.code === t)?.name || t)}</div>
          <div class="v">${fmt(v.wape, 1)} %</div><div class="d"><span>WAPE · за неделю ${fmt(v.wape_week, 1)} % · MAPE ${fmt(v.mape, 1)} % · MAE ${fmt(v.mae, 1)} · RMSE ${fmt(v.rmse, 1)}</span></div></div>`).join("")}</div>` : ""}
      <div class="grid g2" style="margin-top:16px"><div><div class="card-head"><h3>Метрики по рядам</h3></div><div class="table-wrap" style="max-height:320px"><table><thead><tr><th>SKU</th><th>Магазин</th><th class="num">MAPE</th><th class="num">MAE</th><th>Спрос</th></tr></thead><tbody>
      ${(m.per_series || []).map((r) => `<tr><td><code>${esc(pn[r.product_id])}</code></td><td>${esc(sn[r.store_id])}</td><td class="num ${r.mape > 15 && r.regular !== false ? "warn" : ""}">${r.regular === false ? '<span class="muted">' + fmt(r.mape, 1) + "</span>" : fmt(r.mape, 1)}</td><td class="num">${fmt(r.mae, 1)}</td><td class="small">${r.regular === false ? "редкий (MAE)" : "регулярный"}</td></tr>`).join("")}</tbody></table></div></div>
      <div>${m.feature_importance ? `<div class="card-head"><h3>Важность признаков, %</h3></div><div class="chart sm" id="ch-fi"></div>` : `<div class="card-head"><h3>Гиперпараметры</h3></div>`}
        <pre style="margin-top:10px">${esc(JSON.stringify(m.hyperparams, null, 1))}</pre></div></div>`;
    $("#m-close").onclick = () => d.classList.add("hidden");
    if (m.feature_importance) {
      const fi = Object.entries(m.feature_importance).slice(0, 12).map(([name, value]) => ({ name, value }));
      hbar($("#ch-fi"), fi, { color: pal()[0], digits: 1, labelWidth: 110 });
    }
    d.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  $("#m-train").onclick = async () => {
    let hp; try { hp = JSON.parse($("#m-hp").value || "{}"); } catch (_) { return toast("Гиперпараметры: некорректный JSON"); }
    try { const r = await api("/models/train", { method: "POST", body: { algorithm: $("#m-algo").value, hyperparams: hp, activate_if_better: $("#m-act").checked } }); toast(`Задача #${r.job_id} запущена`); await loadJobs(); poll(); }
    catch (e) { toast(e.message); }
  };
  const poll = () => { clearInterval(state.poll); state.poll = setInterval(async () => { const busy = await loadJobs(); if (!busy) { clearInterval(state.poll); loadReg(); loadNotifications(); loadSideFoot(); } }, 2500); };
  $("#ft-save").onclick = async () => {
    const nums = (s) => s.split(/[,; ]+/).filter(Boolean).map(Number);
    const body = { lags: nums($("#ft-lags").value), rolling_windows: nums($("#ft-win").value) };
    Object.keys(FEAT).forEach((k) => body[k] = $(`#ft-${k}`).checked);
    try { await api("/models/settings/features", { method: "PUT", body }); toast("Признаки сохранены"); } catch (e) { toast(e.message); }
  };
  $("#sc-save").onclick = async () => {
    const body = { enabled: $("#sc-on").checked, day_of_week: $("#sc-day").value, hour: +$("#sc-h").value, minute: 0, algorithms: $$(".sc-algo:checked").map((x) => x.value) };
    try { await api("/models/settings/schedule", { method: "PUT", body }); toast("Расписание сохранено"); } catch (e) { toast(e.message); }
  };
  if (await loadJobs()) poll();
  await loadReg();
};

VIEWS.reports = async () => {
  $("#content").innerHTML = `
    ${pageHead("Отчёты", "Сводные продажи за период и выгрузка в XLSX, PDF, CSV")}
    <div class="card"><div class="card-head"><h3>Сводный отчёт по продажам</h3>${exportBtns('data-t="sales"')}</div>
      <div class="toolbar"><label>Группировка<select id="s-group"><option value="category">по категориям</option><option value="store_type">по типам магазинов</option><option value="store">по магазинам</option><option value="product">по товарам</option></select></label>
        <label>Период<select id="s-period"><option value="M">месяц</option><option value="Q">квартал</option><option value="W">неделя</option><option value="Y">год</option></select></label>
        <label>С<input type="date" id="s-from"></label><label>По<input type="date" id="s-to"></label>
        ${await typeFilters("s")}
        <button class="btn primary" id="s-run">${ic("refresh")}Показать</button></div>
      <div class="chart" id="ch-sum" style="margin-top:12px"></div><div class="table-wrap" id="s-table"></div></div>
    <div class="grid g3">
      ${[["kpi", "Ключевые показатели (KPI)", "dashboard", ""], ["recommendations", "Рекомендации по закупкам", "cart", "c2"], ["models", "Сравнение ИИ-моделей", "cpu", "c5"]].map(([t, n, icon, tone]) =>
        `<div class="card kpi"><div class="top"><span class="ico ${tone}">${ic(icon)}</span><span class="l" style="font-size:14px;color:var(--text)">${n}</span></div>${exportBtns(`data-t="${t}"`)}</div>`).join("")}
    </div>`;
  const params = () => {
    const q = new URLSearchParams({ group_by: $("#s-group").value, period: $("#s-period").value });
    if ($("#s-from").value) q.set("date_from", $("#s-from").value);
    if ($("#s-to").value) q.set("date_to", $("#s-to").value);
    return typeParams("s", q);
  };
  const run = async () => {
    const r = await api(`/reports/summary?${params()}`);
    $("#s-table").innerHTML = r.rows.length ? `<table><thead><tr>${r.columns.map((c, i) => `<th class="${i > 1 ? "num" : ""}">${esc(c)}</th>`).join("")}</tr></thead><tbody>
      ${r.rows.map((row) => `<tr>${row.map((v, i) => `<td class="${i > 1 ? "num" : ""}">${i > 1 ? fmt(v) : esc(v)}</td>`).join("")}</tr>`).join("")}</tbody></table>` : empty("Нет продаж за выбранный период");
    const periods = [...new Set(r.rows.map((x) => x[0]))];
    // Не больше 7 групп на графике (по выручке), остальные – в «Другие»
    const totals = {}; r.rows.forEach((x) => { totals[x[1]] = (totals[x[1]] || 0) + (x[3] || 0); });
    const ranked = Object.keys(totals).sort((a, b) => totals[b] - totals[a]);
    const shown = ranked.length > 8 ? ranked.slice(0, 7) : ranked;
    const groups = ranked.length > 8 ? [...shown, "Другие"] : shown;
    const byType = $("#s-group").value === "store_type";
    const P = pal(), K = ink();
    const val = (p, g) => g === "Другие"
      ? r.rows.filter((x) => x[0] === p && !shown.includes(x[1])).reduce((a, x) => a + (x[3] || 0), 0)
      : (r.rows.find((x) => x[0] === p && x[1] === g) || [])[3] ?? 0;
    // Цвет следует за группой, а не за её местом: для типов магазинов – закреплённый цвет типа
    const color = (g, i) => g === "Другие" ? K.text3 : byType ? typeColor(typeCodeByName(g)) : P[i % 8];
    chart($("#ch-sum"), {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v) => fmt(v) + ` ${cur()}` },
      legend: { type: "scroll", top: 0 }, grid: { left: 8, right: 16, top: 40, bottom: 8, containLabel: true },
      xAxis: { type: "category", data: periods }, yAxis: { type: "value", name: `Выручка, ${cur()}`, axisLabel: { formatter: (v) => fshort(v) } },
      series: groups.map((g, i) => ({ name: g, type: "bar", stack: "s", barMaxWidth: 44, itemStyle: { color: color(g, i), borderColor: K.surface, borderWidth: 1, borderRadius: i === groups.length - 1 ? [4, 4, 0, 0] : 0 },
        emphasis: { focus: "series" }, data: periods.map((p) => val(p, g)) })),
    });
  };
  $("#s-run").onclick = run;
  bindTypeFilters("s", run);
  $$("button[data-t]").forEach((b) => b.onclick = () => {
    const q = b.dataset.t === "sales" ? params() : new URLSearchParams(); q.set("format", b.dataset.fmt);
    download(`/reports/${b.dataset.t}?${q}`, `${b.dataset.t}.${b.dataset.fmt}`);
  });
  await run();
};

VIEWS.admin = async () => {
  const [users, roles, keys, integ, health] = await Promise.all([api("/admin/users"), api("/admin/roles"), api("/admin/api-keys"), api("/admin/integrations"), api("/admin/health")]);
  const roleOpts = (sel) => roles.map((r) => `<option value="${r.code}" ${r.code === sel ? "selected" : ""}>${esc(r.name)}</option>`).join("");
  const healthRows = Object.entries(health).map(([k, v]) => `<tr><td class="muted">${esc(k)}</td><td>${typeof v === "object" ? `<code>${esc(JSON.stringify(v))}</code>` : esc(v)}</td></tr>`).join("");
  $("#content").innerHTML = `
    ${pageHead("Администрирование", "Пользователи и роли, интеграции, резервные копии, журнал аудита")}
    <div class="kpis">
      ${kpiTile({ label: "Пользователей", value: fmt(users.length), icon: "users", note: `активных ${users.filter((u) => u.is_active).length}` })}
      ${kpiTile({ label: "API-ключей активно", value: fmt(keys.filter((k) => k.is_active).length), icon: "key", tone: "c5" })}
      ${kpiTile({ label: "ERP", value: `<span style="font-size:18px">${integ.erp_url ? "API" : "выгрузка в файл"}</span>`, icon: "plug", tone: "c2" })}
      ${kpiTile({ label: "Состояние", value: `<span style="font-size:18px">${health.database === "ok" ? "работает" : "ошибка БД"}</span>`, icon: "server", tone: "c3" })}
    </div>
    <div class="card"><div class="card-head"><h3>Пользователи</h3><button class="btn primary" id="u-new">${ic("plus")}Создать пользователя</button></div>
      <div class="table-wrap"><table><thead><tr><th>Пользователь</th><th>E-mail</th><th>Роль</th><th>Статус</th><th></th></tr></thead><tbody>
      ${users.map((u) => `<tr data-id="${u.id}"><td><div style="display:flex;align-items:center;gap:10px"><div class="avatar" style="width:30px;height:30px;font-size:11.5px">${esc(initials(u.full_name || u.username))}</div><div><b>${esc(u.full_name || u.username)}</b><div class="small muted">${esc(u.username)}</div></div></div></td>
        <td>${esc(u.email || "")}</td><td><select class="u-role" style="min-width:170px">${roleOpts(u.role)}</select></td><td>${u.is_active ? pill("ok", "активен") : pill("error", "заблокирован")}</td>
        <td style="white-space:nowrap"><button class="btn sm u-block">${ic(u.is_active ? "lock" : "check")}${u.is_active ? "Заблокировать" : "Разблокировать"}</button> <button class="btn sm u-pass">${ic("key")}Пароль</button> <button class="btn sm danger u-del" title="Удалить">${ic("trash")}</button></td></tr>`).join("")}</tbody></table></div></div>
    <div class="grid g2">
      <div class="card"><div class="card-head"><h3>Интеграции</h3></div>
        <label>Адрес API ERP (POST заказов; пусто – выгрузка в файл)<input id="i-url" value="${esc(integ.erp_url)}" placeholder="https://erp.example.com/api/orders"></label>
        <label style="margin-top:10px">Токен ERP<input id="i-token" value="${esc(integ.erp_token)}"></label>
        <label class="check" style="margin-top:10px"><input type="checkbox" id="i-weather" ${integ.weather_enabled ? "checked" : ""}> загружать погоду (Open-Meteo) при обновлении факторов</label>
        <button class="btn" id="i-save" style="margin-top:12px">${ic("check")}Сохранить</button>
        <div class="card-head" style="margin-top:18px"><h3>API-ключи внешних систем</h3></div>
        <div class="table-wrap"><table><tbody>${keys.map((k) => `<tr><td>${esc(k.name)}</td><td><code>${esc(k.prefix)}…</code></td><td>${k.is_active ? pill("ok", "активен") : pill("error", "отозван")}</td><td>${k.is_active ? `<button class="btn sm danger" data-key="${k.id}">Отозвать</button>` : ""}</td></tr>`).join("") || `<tr><td>${empty("Ключей нет", "key")}</td></tr>`}</tbody></table></div>
        <div class="row" style="margin-top:10px"><label>Название системы<input id="k-name" placeholder="ERP 1С"></label><button class="btn" id="k-new">${ic("key")}Выпустить ключ</button></div></div>
      <div class="card"><div class="card-head"><h3>Состояние системы</h3></div>
        <div class="table-wrap"><table><tbody>${healthRows}</tbody></table></div>
        <div class="row" style="margin-top:12px"><button class="btn" id="b-new">${ic("download")}Создать резервную копию</button><span id="b-res" class="small"></span></div>
        <p class="small muted">Автоматически: резервная копия ежедневно в 01:00 UTC, переобучение по расписанию аналитика.</p></div>
    </div>
    <div class="card"><div class="card-head"><h3>Журнал аудита и ошибок</h3>${seg("a-level", [["", "Все"], ["error", "Только ошибки"]], "")}</div><div class="table-wrap" id="a-log"></div></div>`;
  const reload = () => route(true);
  $$("#content tr[data-id]").forEach((tr) => {
    const id = +tr.dataset.id, u = users.find((x) => x.id === id);
    const patch = async (body, msg) => { try { await api(`/admin/users/${id}`, { method: "PATCH", body }); toast(msg); reload(); } catch (e) { toast(e.message); } };
    tr.querySelector(".u-role").onchange = (e) => patch({ role: e.target.value }, "Роль изменена");
    tr.querySelector(".u-block").onclick = () => patch({ is_active: !u.is_active }, u.is_active ? "Заблокирован" : "Разблокирован");
    tr.querySelector(".u-pass").onclick = () => modal(`<h3>Новый пароль для ${esc(u.username)}</h3><label>Пароль (не короче 6 символов)<input id="np-pass" type="password"></label>
      <div class="row" style="justify-content:flex-end"><button class="btn" data-close>Отмена</button><button class="btn primary" id="np-ok">Сохранить</button></div>`, (m) => {
      $("#np-ok", m).onclick = () => { const p = $("#np-pass", m).value; if (p) { closeModal(); patch({ password: p }, "Пароль изменён"); } };
    });
    tr.querySelector(".u-del").onclick = async () => {
      if (!await confirmModal("Удалить пользователя?", `Учётная запись <b>${esc(u.username)}</b> будет удалена. Если с ней связаны данные, она будет заблокирована.`, "Удалить", true)) return;
      try { const r = await api(`/admin/users/${id}`, { method: "DELETE" }); toast(r.blocked_instead ? "Есть связанные данные – учётная запись заблокирована" : "Удалён"); reload(); } catch (e) { toast(e.message); }
    };
  });
  $("#u-new").onclick = () => modal(`<h3>Новый пользователь</h3><label>Логин<input id="n-user"></label><label>Пароль<input id="n-pass" type="password"></label>
      <label>ФИО<input id="n-name"></label><label>E-mail<input id="n-mail"></label><label>Роль<select id="n-role">${roleOpts("manager")}</select></label>
      <div class="row" style="justify-content:flex-end"><button class="btn" data-close>Отмена</button><button class="btn primary" id="n-ok">Создать</button></div>`, (m) => {
    $("#n-ok", m).onclick = async () => {
      try { await api("/admin/users", { method: "POST", body: { username: $("#n-user", m).value, password: $("#n-pass", m).value, full_name: $("#n-name", m).value, email: $("#n-mail", m).value, role: $("#n-role", m).value } }); closeModal(); toast("Создан"); reload(); }
      catch (e) { toast(e.message); }
    };
  });
  $("#i-save").onclick = async () => { try { await api("/admin/integrations", { method: "PUT", body: { erp_url: $("#i-url").value, erp_token: $("#i-token").value, weather_api: "open-meteo", weather_enabled: $("#i-weather").checked } }); toast("Сохранено"); } catch (e) { toast(e.message); } };
  $("#k-new").onclick = async () => {
    try {
      const r = await api("/admin/api-keys", { method: "POST", body: { name: $("#k-name").value || "external" } });
      modal(`<h3>${ic("key")} Ключ создан</h3><p class="small" style="margin:0">${esc(r.message)}</p><pre>${esc(r.key)}</pre><p class="small muted" style="margin:0">Передавайте в заголовке <code>X-API-Key</code>.</p>
        <div class="row" style="justify-content:flex-end"><button class="btn primary" id="kk-ok">Готово</button></div>`, (m) => { $("#kk-ok", m).onclick = () => { closeModal(); reload(); }; });
    } catch (e) { toast(e.message); }
  };
  $$("button[data-key]").forEach((b) => b.onclick = async () => { await api(`/admin/api-keys/${b.dataset.key}`, { method: "DELETE" }); reload(); });
  $("#b-new").onclick = async () => { try { const r = await api("/admin/backup", { method: "POST" }); $("#b-res").innerHTML = `Готово: <a href="#" id="b-dl">${esc(r.file)}</a>`; $("#b-dl").onclick = (e) => { e.preventDefault(); download(`/admin/backup/${r.file}`, r.file); }; } catch (e) { toast(e.message); } };
  const loadAudit = async (level = "") => {
    const log = await api(`/admin/audit?limit=300${level ? "&level=" + level : ""}`);
    $("#a-log").innerHTML = log.length ? `<table><thead><tr><th>Время</th><th>Пользователь</th><th>Действие</th><th>Подробности</th></tr></thead><tbody>
      ${log.map((a) => `<tr><td class="small">${fdt(a.created_at)}</td><td>${esc(a.username || "система")}</td><td>${a.level === "error" ? pill("error", a.action) : esc(a.action)}</td><td class="small">${esc(a.details || "")}</td></tr>`).join("")}</tbody></table>` : empty("Записей нет", "check");
  };
  bindSeg("a-level", loadAudit);
  await loadAudit();
};

VIEWS.profile = async () => {
  const u = await api("/auth/me");
  const name = u.full_name || u.username;
  $("#content").innerHTML = `${pageHead("Профиль", "Личные данные, пароль и оформление")}
    <div class="card" style="display:flex;align-items:center;gap:16px;flex-wrap:wrap"><div class="avatar" style="width:56px;height:56px;font-size:20px;border-radius:16px">${esc(initials(name))}</div>
      <div style="flex:1;min-width:180px"><h3 style="margin:0">${esc(name)}</h3><div class="muted">${esc(u.username)} · ${esc(u.role_name)}</div></div>
      <div><div class="small muted" style="margin-bottom:4px">Тема оформления</div>${seg("p-theme", [["light", "Светлая"], ["dark", "Тёмная"]], theme())}</div></div>
    <div class="grid g2">
    <div class="card"><div class="card-head"><h3>Личные данные</h3></div>
      <label>ФИО<input id="p-name" value="${esc(u.full_name || "")}"></label><label style="margin-top:10px">E-mail (для уведомлений и восстановления пароля)<input id="p-mail" value="${esc(u.email || "")}"></label>
      <button class="btn primary" id="p-save" style="margin-top:12px">${ic("check")}Сохранить</button></div>
    <div class="card"><div class="card-head"><h3>Смена пароля</h3></div><label>Текущий пароль<input id="p-old" type="password"></label><label style="margin-top:10px">Новый пароль<input id="p-new" type="password"></label>
      <button class="btn" id="p-pass" style="margin-top:12px">${ic("lock")}Сменить пароль</button></div></div>`;
  bindSeg("p-theme", (t) => setTheme(t));
  $("#p-save").onclick = async () => { try { state.user = await api("/auth/me", { method: "PATCH", body: { full_name: $("#p-name").value, email: $("#p-mail").value } }); paintUser(); toast("Сохранено"); } catch (e) { toast(e.message); } };
  $("#p-pass").onclick = async () => { try { await api("/auth/change-password", { method: "POST", body: { old_password: $("#p-old").value, new_password: $("#p-new").value } }); toast("Пароль изменён"); } catch (e) { toast(e.message); } };
};

// ------------------------------------------------------------------ запуск
hydrateIcons();
paintThemeToggles();
if (state.token) start(); else { $("#login-view").classList.remove("hidden"); heroChart(); }
