/* DemandAI – клиентская часть (одностраничное приложение без сборки, vanilla JS + ECharts).
   Здесь каркас и основные страницы; «Что если», ассортимент, карточка товара и поиск – в insights.js. */
"use strict";

const API = "/api/v1";
const state = { token: localStorage.getItem("token"), user: null, charts: [], cache: {}, nav: 0, sectors: [], sector: null };

const ROLE_NAMES = { admin: "Администратор", analyst: "Аналитик данных", manager: "Менеджер по закупкам", executive: "Руководитель" };
const VIEWERS = ["manager", "analyst", "executive"];
// hidden – страницы, которых нет в меню; parent – какой пункт меню при этом подсвечен
const PAGES = [
  { id: "dashboard", title: "Обзор", icon: "dashboard", roles: VIEWERS },
  { id: "forecast", title: "Прогноз", icon: "trend", roles: VIEWERS },
  { id: "purchases", title: "Закупки", icon: "cart", roles: ["manager", "executive"] },
  { id: "scenario", title: "Что если", icon: "split", roles: VIEWERS },
  { id: "assortment", title: "Ассортимент", icon: "layers", roles: VIEWERS },
  { id: "reports", title: "Отчёты", icon: "file", roles: VIEWERS },
  { id: "data", title: "Данные", icon: "database", roles: ["analyst"] },
  { id: "models", title: "Модели", icon: "cpu", roles: ["analyst"] },
  { id: "admin", title: "Администрирование", icon: "shield", roles: ["admin"] },
  { id: "product", title: "Карточка товара", icon: "tag", roles: VIEWERS, hidden: true, parent: "assortment" },
  { id: "profile", title: "Профиль", icon: "user", roles: ["admin", ...VIEWERS], hidden: true },
];

// ------------------------------------------------------------------ иконки (контурные, 24×24)
const ICONS = {
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
  split: '<path d="M12 21v-7M12 14L5 7M12 14l7-7"/><path d="M5 12V7h5M14 7h5v5"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  back: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
  more: '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
  tag: '<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.2"/>',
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
  phone: '<rect x="6.5" y="2.5" width="11" height="19" rx="2.6"/><path d="M10.5 18.5h3"/>',
  drop: '<path d="M12 3s6.5 6.6 6.5 11.3A6.5 6.5 0 0 1 12 21a6.5 6.5 0 0 1-6.5-6.7C5.5 9.6 12 3 12 3z"/><path d="M9 14.8a3 3 0 0 0 2.6 2.7"/>',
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
// Категориальная палитра проверена валидатором: светлая – на #ffffff, тёмная – на #211f2b.
const PALETTE = {
  light: ["#6a51e0", "#dc4e1a", "#1f9d74", "#b87c00", "#2f86d6", "#cf4a93", "#6f8a12", "#b05ad0"],
  dark: ["#8b76f0", "#e5663c", "#26a07a", "#c08a1a", "#3f8fdc", "#d45c9e", "#7d9a2a", "#b56fd6"],
};
const TYPE_SLOT = { grocery: 2, electronics: 4, clothing: 5 };      // цвет закреплён за типом магазина
const TYPE_ORDER = [0, 2, 3, 4, 5, 6, 7];                           // коралловый занят прогнозом
const theme = () => document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
const pal = () => PALETTE[theme()];
// fact и fc: во всём интерфейсе продажи фиолетовые, прогноз коралловый
const INK = {
  light: { text: "#1b1a24", text2: "#625f72", text3: "#7f7c91", line: "#e9e7f1", surface: "#ffffff", neutral: "#8b879c", bad: "#b3421c", fact: "#6a51e0", fc: "#d5431a", onLav: "#4b4472", lavLine: "#c3b8f7",
    ramp: ["#f0edff", "#ddd6ff", "#c3b8fb", "#a596f3", "#8470e8", "#6a51e0", "#4a35b5"] },
  dark: { text: "#f2f0f9", text2: "#b0acc2", text3: "#8d899f", line: "#322f40", surface: "#211f2b", neutral: "#8d899f", bad: "#ff9d7f", fact: "#8f7cf5", fc: "#ee6d42", onLav: "#bdb3f2", lavLine: "#443c78",
    ramp: ["#2b2839", "#383158", "#4a3f7d", "#5f50a5", "#7763cd", "#947ff5", "#b9abff"] },
};
const ink = () => INK[theme()];

function registerThemes() {
  for (const t of ["light", "dark"]) {
    const k = INK[t];
    const axis = { axisLine: { lineStyle: { color: k.line } }, axisTick: { show: false }, axisLabel: { color: k.text2 },
      splitLine: { lineStyle: { color: k.line } }, nameTextStyle: { color: k.text2 } };
    echarts.registerTheme(`dai-${t}`, {
      color: PALETTE[t], backgroundColor: "transparent",
      textStyle: { fontFamily: "Onest, system-ui, -apple-system, Segoe UI, Roboto, sans-serif", color: k.text2 },
      legend: { textStyle: { color: k.text2 }, icon: "roundRect", itemWidth: 11, itemHeight: 11, itemGap: 18, pageIconColor: k.text2, pageTextStyle: { color: k.text2 } },
      tooltip: { backgroundColor: k.surface, borderWidth: 0, textStyle: { color: k.text, fontSize: 13 },
        extraCssText: "border-radius:16px;box-shadow:0 14px 40px -12px rgba(20,15,50,.45);padding:11px 15px;" },
      categoryAxis: { ...axis, splitLine: { show: false } }, valueAxis: { ...axis, axisLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: (v) => fmt(v, 2) } }, timeAxis: axis,
      line: { symbol: "circle", symbolSize: 8, lineStyle: { width: 2.2 } },
      bar: { itemStyle: { borderRadius: [6, 6, 0, 0] } },
    });
  }
}
registerThemes();

function setTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  localStorage.setItem("theme", t);
  paintThemeToggles();
  if (state.user) { paintUser(); route(true); } else heroChart();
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
  return fmt(n, a >= 1e3 ? 0 : 1);
};
const fdate = (s) => s ? new Date(s).toLocaleDateString("ru-RU") : "–";
const fdt = (s) => s ? new Date(s).toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "–";
const fday = (s) => new Date(s).toLocaleDateString("ru-RU", { day: "numeric", month: "short" });
const STATUS = { new: "новая", approved: "утверждена", rejected: "отклонена", sent: "передана в ERP", done: "готово", running: "выполняется", queued: "в очереди", error: "ошибка", ok: "успешно" };
const pill = (s, text) => `<span class="pill ${esc(s)}">${esc(text || STATUS[s] || s)}</span>`;
const typeColor = (code) => {
  const i = (state.cache.storeTypes || []).findIndex((t) => t.code === code);
  return pal()[TYPE_SLOT[code] ?? TYPE_ORDER[Math.max(i, 0) % TYPE_ORDER.length]];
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

// keep: ответ нужен и после перехода на другую страницу
async function api(path, { method = "GET", body, form, raw, keep = false } = {}) {
  const nav = state.nav;
  const headers = {};
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (state.sector) headers["X-Sector"] = state.sector;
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
  const data = await (res.headers.get("content-type")?.includes("json") ? res.json() : res.text());
  if (method === "GET" && !keep && nav !== state.nav) throw Object.assign(new Error("Страница закрыта"), { stale: true });
  return data;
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
  `<div class="seg" title="Скачать">${formats.map((f) => `<button type="button" ${attrs} data-fmt="${f}">${f.toUpperCase()}</button>`).join("")}</div>`;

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
  state.charts.push(c); chartSizes && chartSizes.observe(el); return c;
}
// Блоки растягиваются вслед за соседними, поэтому график следит за своим размером сам
const chartSizes = window.ResizeObserver ? new ResizeObserver((list) => requestAnimationFrame(() => list.forEach(({ target: el }) => {
  const c = echarts.getInstanceByDom(el);
  if (!c || c.isDisposed()) return chartSizes.unobserve(el);
  if (el.clientWidth && (Math.abs(c.getWidth() - el.clientWidth) > 1 || Math.abs(c.getHeight() - el.clientHeight) > 1)) c.resize();
}))) : null;
function disposeCharts() { state.charts.forEach((c) => { if (c.isDisposed()) return; chartSizes && chartSizes.unobserve(c.getDom()); c.dispose(); }); state.charts = []; state.onResize = null; }
let resizeT;
window.addEventListener("resize", () => { clearTimeout(resizeT); resizeT = setTimeout(() => { state.charts.forEach((c) => c.isDisposed() || c.resize()); state.onResize && state.onResize(); if (!state.user) heroChart(); }, 120); });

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
  closeModal(); closePopovers();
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
    const [stores, categories, products, storeTypes, stats] = await Promise.all([api("/stores"), api("/categories"), api("/products"), api("/store-types"), api("/data/stats")]);
    Object.assign(state.cache, { stores, categories, products, storeTypes, dataset: stats.dataset || {} });
  }
  return state.cache;
}
// Валюта и источник данных берутся из настроек загруженного набора
const cur = () => state.cache.dataset?.currency || "₸";
const money = (v) => `${fshort(v)}\u00a0${cur()}`;
const datasetNote = () => {
  const d = state.cache.dataset || {};
  if (!d.name) return "";
  const name = /^https:\/\//.test(d.url || "") ? `<a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.name)}</a>` : esc(d.name);
  return `<div class="small muted">Данные: ${name}${d.license ? ` · лицензия: ${esc(d.license)}` : ""}${d.note ? ` · ${esc(d.note)}` : ""}${d.currency_note ? ` · ${esc(d.currency_note)}` : ""}</div>`;
};
// Суммы в узких колонках: 1 234 567 ₸, а от десяти миллионов – 12,3 млн ₸
const moneyRow = (v) => Math.abs(v) >= 1e7 ? money(v) : `${fmt(v)}\u00a0${cur()}`;
const oneStore = () => (state.cache.stores || []).length < 2;
const typeCodeByName = (name) => (state.cache.storeTypes || []).find((t) => t.name === name)?.code;
const storeByName = (name) => (state.cache.stores || []).find((s) => s.name === name);
const storeById = (id) => (state.cache.stores || []).find((s) => s.id === id);
const productById = (id) => (state.cache.products || []).find((p) => p.id === id);
const storeCode = (id) => storeById(id)?.code || "";
// «Радуга · S0020»: название и код магазина рядом
const storeLabel = (id, name) => { const s = storeById(id); const n = s?.name || name || ""; return esc(n) + (s && !n.includes(s.code) ? ` <span class="muted nowrap">${esc(s.code)}</span>` : ""); };
const openProduct = (pid, sid) => { location.hash = `#product/${pid}${sid ? `?store=${sid}` : ""}`; };

// Фильтры-капсулы: подпись видна программам чтения с экрана и во всплывающей подсказке
const chip = (id, label, options, hide = false) => `<label title="${label}" class="${hide ? "hidden" : ""}"><span class="sr">${label}</span><select id="${id}">${options}</select></label>`;
const optList = (pairs, value) => pairs.map(([v, l]) => `<option value="${v}" ${String(v) === String(value) ? "selected" : ""}>${l}</option>`).join("");
// Период не может быть длиннее истории направления: у новых наборов данных всего 5–7 месяцев
const historyDays = () => { const s = state.sectors.find((x) => x.code === state.sector); return s?.date_from ? Math.round((new Date(s.date_to) - new Date(s.date_from)) / 864e5) + 1 : 0; };
function periodOpts(list, value) {
  const n = historyDays(), fit = n ? list.filter(([d]) => d <= n) : [...list];
  if (n && n < list[list.length - 1][0] && n > (fit.length ? fit[fit.length - 1][0] : 0) + 14) fit.push([n, "Всё время"]);
  return optList(fit, fit.some(([d]) => d === value) ? value : fit[fit.length - 1]?.[0]);
}
const productOpt = (p) => `${p.name} (${p.sku})`;
const storeOpt = (s) => s.name.includes(s.code) ? s.name : `${s.name} (${s.code})`;

// Связанные фильтры «тип магазина → магазин → категория (→ товар)»
async function typeFilters(prefix, { allStores = "Вся сеть", products = false } = {}) {
  const c = await lookups();
  return chip(`${prefix}-type`, "Тип магазина", optList([["", "Все типы"], ...c.storeTypes.map((t) => [t.code, esc(t.name)])]), c.storeTypes.length < 2)
    + chip(`${prefix}-store`, "Магазин", opts(c.stores, storeOpt, allStores), oneStore())
    + chip(`${prefix}-cat`, "Категория", opts(c.categories, (x) => x.name, "Все категории"))
    + (products ? chip(`${prefix}-prod`, "Товар", opts(c.products, productOpt, "Все товары")) : "");
}
function bindTypeFilters(prefix, onChange, { allStores = "Вся сеть" } = {}) {
  const sel = (n) => $(`#${prefix}-${n}`);
  const refillProducts = async () => {
    if (!sel("prod")) return;
    const q = new URLSearchParams();
    if (sel("type").value) q.set("store_type", sel("type").value);
    if (sel("cat").value) q.set("category_id", sel("cat").value);
    const list = await api(`/products?${q}`);
    sel("prod").innerHTML = opts(list, productOpt, "Все товары");
  };
  const fire = () => onChange && onChange();
  sel("type").addEventListener("change", async () => {
    const t = sel("type").value;
    const { stores } = await lookups();
    sel("store").innerHTML = opts(stores.filter((s) => !t || s.store_type === t), storeOpt, allStores);
    const cats = await api(`/categories${t ? `?store_type=${t}` : ""}`);
    sel("cat").innerHTML = opts(cats, (x) => x.name, "Все категории");
    await refillProducts();
    fire();
  });
  sel("store").addEventListener("change", fire);
  sel("cat").addEventListener("change", async () => { await refillProducts(); fire(); });
}
function typeParams(prefix, q) {
  for (const [n, k] of [["type", "store_type"], ["store", "store_id"], ["cat", "category_id"]]) {
    const v = $(`#${prefix}-${n}`)?.value; if (v) q.set(k, v);
  }
  return q;
}
const scopeBody = (prefix) => ({ store_type: $(`#${prefix}-type`).value || null, store_id: +$(`#${prefix}-store`).value || null, category_id: +$(`#${prefix}-cat`).value || null });

// ------------------------------------------------------------------ страница входа
function heroChart() {
  const el = $("#hero-chart");
  if (!el || $("#login-view").classList.contains("hidden") || getComputedStyle(el).display === "none") return;
  const k = ink(), data = [62, 71, 58, 66, 80, 74, 69, 88, 79, 84, 97, 90, 93, 104, 98, 112];
  const old = echarts.getInstanceByDom(el); old && old.dispose();
  const c = echarts.init(el);
  c.setOption({
    animationDuration: 700, animationDelay: (i) => i * 35, grid: { left: 0, right: 0, top: 4, bottom: 0 },
    xAxis: { type: "category", show: false, data: data.map((_, i) => i) }, yAxis: { type: "value", show: false },
    series: [{ type: "bar", silent: true, barWidth: "66%", data: data.map((v, i) => ({ value: v, itemStyle: { color: i < 11 ? k.fact : k.fc, borderRadius: 11 } })) }],
  });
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
  state.token = null; state.user = null; state.cache = {}; state.sector = null; state.sectors = []; localStorage.removeItem("token");
  state.nav++; disposeCharts(); clearInterval(state.poll); closePopovers(); closeModal();
  $("#app-view").classList.add("hidden"); $("#login-view").classList.remove("hidden");
  document.title = "DemandAI – прогнозирование спроса";
  heroChart();
}
$("#login-form").addEventListener("submit", login);
$$(".demo-users button").forEach((b) => b.addEventListener("click", () => {
  const f = $("#login-form"); f.username.value = b.dataset.u; f.password.value = b.dataset.p;
  f.requestSubmit ? f.requestSubmit() : f.dispatchEvent(new Event("submit", { cancelable: true }));
}));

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
const closePopovers = () => { $("#notif-panel").classList.add("hidden"); $("#user-panel").classList.add("hidden"); };
const myPages = () => PAGES.filter((p) => p.roles.includes(state.user?.role));
// ---- направления: у каждого свои данные, товары, модель и прогнозы
const SECTOR_PAGES = PAGES.filter((p) => p.id !== "admin" && p.id !== "profile").map((p) => p.id);
async function loadSectors() {
  if (!can(...VIEWERS)) { state.sectors = []; state.sector = null; return; }
  state.sectors = await api("/sectors", { keep: true });
  const by = (code) => state.sectors.find((s) => s.code === code), saved = by(state.sector) || by(localStorage.getItem("sector"));
  state.sector = (saved || state.sectors.find((s) => s.rows) || state.sectors[0]).code;
  paintSectors();
}
function paintSectors() {
  $("#sectorbar").innerHTML = state.sectors.map((s) => `<button type="button" class="sector" data-s="${s.code}" aria-pressed="${s.code === state.sector}" title="${s.rows ? `${s.products} ${plural(s.products, "товар", "товара", "товаров")}, данные с ${fdate(s.date_from)} по ${fdate(s.date_to)}` : "Данные ещё не загружены"}"><span class="ico">${ic(s.icon)}</span>${esc(s.name)}</button>`).join("");
  $$("#sectorbar .sector").forEach((b) => b.onclick = () => setSector(b.dataset.s));
}
function setSector(code) {
  if (code === state.sector || !state.sectors.some((s) => s.code === code)) return;
  state.sector = code; localStorage.setItem("sector", code);
  // номера товаров, магазинов и прогнозов у каждого направления свои
  Object.assign(state, { cache: {}, kDays: null, recReq: null });
  paintSectors(); loadModelInfo();
  const at = parseHash(), page = PAGES.find((p) => p.id === at.id) || {};
  const to = !SECTOR_PAGES.includes(at.id) ? "#dashboard" : page.hidden ? `#${page.parent}` : `#${at.id}`;
  if (location.hash === to) route(); else location.hash = to;
}
const sectorNow = () => state.sectors.find((s) => s.code === state.sector) || {};

const TAB_COUNT = 4;       // сколько разделов видно в нижней панели на телефоне, остальные – под «Ещё»

function paintUser() {
  const name = state.user.full_name || state.user.username;
  $("#user-btn").textContent = initials(name);
  const extra = myPages().filter((p) => !p.hidden).slice(TAB_COUNT);
  $("#user-panel").innerHTML = `<div class="who"><div class="avatar">${esc(initials(name))}</div><div><b>${esc(name)}</b>${name === ROLE_NAMES[state.user.role] ? "" : `<span class="small muted">${ROLE_NAMES[state.user.role]}</span>`}</div></div>
    ${extra.map((p) => `<a class="item only-mobile" href="#${p.id}" data-page="${p.id}">${ic(p.icon)}${p.title}</a>`).join("")}
    <a class="item" href="#profile">${ic("user")}Профиль и пароль</a>
    <button class="item" id="up-theme">${ic(theme() === "dark" ? "sun" : "moon")}${theme() === "dark" ? "Светлая тема" : "Тёмная тема"}</button>
    <button class="item" id="up-out">${ic("logout")}Выйти</button>
    <div class="model" id="up-model">…</div><div class="small muted" style="padding:0 4px">${esc($("#app-version")?.textContent || "")}</div>`;
  $("#up-theme").onclick = () => { closePopovers(); setTheme(theme() === "dark" ? "light" : "dark"); };
  $("#up-out").onclick = logout;
  $$("#user-panel a").forEach((a) => a.addEventListener("click", closePopovers));
  loadModelInfo();
}
async function loadModelInfo() {
  const el = $("#up-model"); if (!el) return;
  if (!can(...VIEWERS)) { el.classList.add("hidden"); return; }
  try {
    const a = (await api("/models")).find((m) => m.is_active);
    el.innerHTML = a ? `<b>${esc(a.name)}</b>активная модель направления «${esc(sectorNow().name)}», ошибка на неделю вперёд ${fmt(a.error, 1)} %, обучена ${fdate(a.created_at)}` : "<b>Модель не обучена</b>";
  } catch (_) { el.classList.add("hidden"); }
}

async function start() {
  try { state.sector = null; state.user = await api("/auth/me"); await loadSectors(); } catch (_) { return logout(); }
  $("#login-view").classList.add("hidden"); $("#app-view").classList.remove("hidden");
  const pages = myPages().filter((p) => !p.hidden);
  $("#mainnav").innerHTML = pages.map((p) => `<a href="#${p.id}" data-page="${p.id}">${p.title}</a>`).join("");
  $("#tabbar").innerHTML = pages.slice(0, TAB_COUNT).map((p) => `<a href="#${p.id}" data-page="${p.id}">${ic(p.icon)}${p.id === "admin" ? "Админ" : p.title}</a>`).join("")
    + `<button id="tab-more">${ic("more")}Ещё</button>`;
  $("#tab-more").onclick = (e) => { e.stopPropagation(); $("#notif-panel").classList.add("hidden"); $("#user-panel").classList.toggle("hidden"); };
  $("#home-link").href = `#${pages[0].id}`;
  $("#search-btn").classList.toggle("hidden", !can(...VIEWERS));
  paintUser();
  if (!myPages().find((p) => p.id === parseHash().id)) history.replaceState(null, "", `#${pages[0].id}`);
  route(); loadNotifications();
}

// Адрес страницы: #id/аргумент?параметр=значение, например #product/25?store=9
function parseHash() {
  const [path, query = ""] = location.hash.slice(1).split("?");
  const [id, ...args] = path.split("/");
  return { id, args, q: new URLSearchParams(query) };
}
window.addEventListener("hashchange", () => route());

function route(keepScroll = false) {
  if (!state.user) return;
  const at = parseHash();
  const page = PAGES.find((p) => p.id === at.id && p.roles.includes(state.user.role));
  if (!page) return;
  const nav = ++state.nav;             // ответы, пришедшие для уже закрытой страницы, отбрасываются в api()
  $$("[data-page]").forEach((a) => a.classList.toggle("active", a.dataset.page === (page.parent || page.id)));
  document.title = `${page.title} – DemandAI`;
  const bar = $("#sectorbar"), on = $('.sector[aria-pressed="true"]', bar);
  bar.classList.toggle("hidden", !state.sectors.length || !SECTOR_PAGES.includes(page.id));
  if (on) bar.scrollLeft = on.offsetLeft - bar.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2;      // на телефоне лента шире экрана
  closePopovers();
  disposeCharts(); clearInterval(state.poll);
  const y = window.scrollY;
  const content = $("#content");
  if (!keepScroll) {
    content.innerHTML = `<div class="skeleton" style="height:58px;width:42%"></div><div class="bento"><div class="skeleton s8" style="height:420px"></div><div class="skeleton s4" style="height:420px"></div></div>`;
    window.scrollTo(0, 0);
  }
  VIEWS[page.id](at).then(() => {
    if (nav !== state.nav) return;
    hydrateIcons(content);
    content.classList.remove("enter"); void content.offsetWidth; if (!keepScroll) content.classList.add("enter");
    if (keepScroll) window.scrollTo(0, y);
  }).catch((e) => { if (nav === state.nav && !e.stale) content.innerHTML = `<div class="card">${empty(esc(e.message), "alert")}</div>`; });
}

// ------------------------------------------------------------------ уведомления
async function loadNotifications() {
  try {
    const list = await api("/notifications", { keep: true });
    const unread = list.filter((n) => !n.is_read).length;
    $("#notif-count").textContent = unread > 9 ? "9+" : unread; $("#notif-count").classList.toggle("hidden", !unread);
    $("#notif-panel").innerHTML = `<h3>Уведомления</h3>` + (list.length ? list.map((n) =>
      `<div class="notif-item ${n.is_read ? "read" : ""}"><span class="dot"></span><div>${esc(n.message)}<div class="small muted">${fdt(n.created_at)}</div></div></div>`).join("") : empty("Нет уведомлений", "bell"));
    state.notifs = list;
  } catch (_) { /* */ }
}
$("#notif-btn").addEventListener("click", async (e) => {
  e.stopPropagation();
  $("#user-panel").classList.add("hidden");
  const p = $("#notif-panel"); p.classList.toggle("hidden");
  if (!p.classList.contains("hidden")) {
    for (const n of (state.notifs || []).filter((x) => !x.is_read)) await api(`/notifications/${n.id}/read`, { method: "POST" }).catch(() => {});
    setTimeout(loadNotifications, 600);
  }
});
$("#user-btn").addEventListener("click", (e) => { e.stopPropagation(); $("#notif-panel").classList.add("hidden"); $("#user-panel").classList.toggle("hidden"); });
document.addEventListener("click", (e) => { if (!e.target.closest(".popover")) closePopovers(); });
setInterval(() => state.user && loadNotifications(), 30000);

// ------------------------------------------------------------------ строительные блоки страниц
// tone: lav | lime | coral | ink – цвет блока; без него блок белый
function kpiTile({ label, value, tone = "", delta = null, note = "", text = false }) {
  return `<div class="block kpi ${tone}"><div class="l">${label}</div><div class="v ${text ? "text" : ""}">${value}</div>
    ${delta !== null && delta !== undefined ? `<div>${deltaTag(delta)}</div>` : ""}${note ? `<div class="d">${note}</div>` : ""}</div>`;
}
const pct0 = (v) => v === null || v === undefined ? "–" : Math.abs(v) < .5 ? "0 %" : `${v > 0 ? "+" : "−"}${fmt(Math.abs(v))} %`;
const deltaTag = (v) => v === null || v === undefined ? '<span class="delta">нет данных</span>' : `<span class="delta ${Math.abs(v) < .5 ? "" : v > 0 ? "up" : "down"}">${pct0(v)}</span>`;
const daysText = (stock, left) => stock <= 0 ? "нет" : left < 1 ? "&lt; 1 дня" : left >= 999 ? "–" : `${fmt(left, left < 10 ? 1 : 0)} дн`;
const legend = (...items) => `<span class="legend">${items.map(([color, text]) => `<span><i style="background:${color}"></i>${text}</span>`).join("")}</span>`;

const PASTEL = ["#d8d0ff", "#d2f26b", "#ffd5c8", "#cfe6ff", "#ffe59a", "#c9f0dc", "#f6cfe6"];
const typePastel = (code) => PASTEL[Math.max(0, (state.cache.storeTypes || []).findIndex((t) => t.code === code)) % PASTEL.length];
const typeBadge = (code, name) => `<div class="type-badge" style="background:${typePastel(code)}" title="${esc(name)}">${esc((name || "?")[0])}</div>`;

function svgSpark(data, { w = 150, h = 34, color = ink().fact } = {}) {
  if (!data || data.length < 2) return "";
  const top = Math.max(...data), low = Math.min(...data) * 0.8, span = top - low || 1;
  const pts = data.map((v, i) => `${(2 + i / (data.length - 1) * (w - 4)).toFixed(1)},${(h - 3 - (v - low) / span * (h - 6)).toFixed(1)}`).join(" ");
  return `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" style="display:block" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg>`;
}

// Карта «плиток»: площадь плитки пропорциональна значению (алгоритм squarified treemap)
function treemap(el, items, onClick) {
  const W = el.clientWidth, H = el.clientHeight, gap = 5, k = ink();
  const total = items.reduce((a, x) => a + x.value, 0);
  if (!total || !W) { el.innerHTML = empty("Нет продаж за период"); return; }
  const cells = items.map((x) => ({ ...x, a: x.value / total * W * H }));
  let x = 0, y = 0, w = W, h = H, i = 0;
  const worst = (row, side) => { const s = row.reduce((a, c) => a + c.a, 0); return Math.max(...row.map((c) => Math.max(side * side * c.a / (s * s), s * s / (side * side * c.a)))); };
  while (i < cells.length) {
    const side = Math.min(w, h), row = [cells[i++]];
    while (i < cells.length && worst([...row, cells[i]], side) <= worst(row, side)) row.push(cells[i++]);
    const s = row.reduce((a, c) => a + c.a, 0), t = s / side; let off = 0;
    for (const c of row) {
      const len = c.a / t;
      Object.assign(c, w >= h ? { x, y: y + off, w: t, h: len } : { x: x + off, y, w: len, h: t });
      off += len;
    }
    if (w >= h) { x += t; w -= t; } else { y += t; h -= t; }
  }
  const shades = theme() === "dark" ? ["#6a55d6", "#5d4bbd", "#5143a3", "#463b8b", "#3c3375", "#342e60"] : ["#6a51e0", "#7a64e4", "#b3a6ff", "#c6bcff", "#d5cdff", "#e4deff"];
  el.style.position = "relative";
  el.innerHTML = cells.map((c, n) => {
    const s = Math.min(shades.length - 1, Math.floor(n / 2)), dark = theme() === "dark" || s < 2;
    const bw = c.w - gap, bh = c.h - gap, withValue = bh > 52 && bw > 58, lines = Math.max(1, Math.min(4, Math.floor((bh - 18) / 17) - withValue));
    const text = bw < 62 || bh < 30 ? "" : `<b style="font-weight:600;overflow:hidden;flex:none;hyphens:auto;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:${lines}">${esc(c.name)}</b>${withValue ? `<span style="opacity:.85">${fshort(c.value)}</span>` : ""}`;
    return `<button type="button" data-i="${n}" title="${esc(c.name)}${c.code ? ` (${esc(c.code)})` : ""}: ${fmt(c.value)} ${cur()}" style="position:absolute;border:0;text-align:left;overflow:hidden;font-size:13px;line-height:1.3;padding:9px 11px;border-radius:${Math.min(16, bw / 3, bh / 3)}px;left:${c.x}px;top:${c.y}px;width:${bw}px;height:${bh}px;display:flex;flex-direction:column;justify-content:flex-start;${c.rest ? `background:${k.ramp[0]};color:${k.text2};cursor:default` : `background:${shades[s]};color:${dark ? "#fff" : "#2a2543"};cursor:pointer`}">${text}</button>`;
  }).join("");
  $$("button", el).forEach((b) => b.onclick = () => { const c = cells[+b.dataset.i]; if (!c.rest && onClick) onClick(c); });
}

function barList(el, items, onClick) {
  const top = Math.max(...items.filter((x) => !x.rest).map((x) => x.value), 1);
  el.innerHTML = items.length ? items.map((x, i) => `<div class="bar-row ${x.rest ? "" : "click"}" data-i="${i}"><div class="line"><b>${esc(x.name)}</b><span class="num">${fshort(x.value)}</span></div>
    ${x.rest ? "" : `<div class="meter flat"><i style="width:${Math.max(2, x.value / top * 100)}%"></i></div>`}</div>`).join("") : empty("Нет продаж за период");
  $$(".bar-row.click", el).forEach((r) => r.onclick = () => onClick(items[+r.dataset.i]));
}

// Недельные суммы. Неполная неделя отбрасывается: у истории – в начале, у прогноза – в конце
const weekSums = (arr, fromEnd = true) => {
  const n = Math.floor(arr.length / 7) * 7, a = fromEnd ? arr.slice(arr.length - n) : arr.slice(0, n), out = [];
  for (let i = 0; i < n; i += 7) out.push(a.slice(i, i + 7).reduce((x, y) => x + (y || 0), 0));
  return out;
};
// Сколько дней в каждой неделе без данных в источнике (null в ряду)
const weekGaps = (arr) => weekSums(arr.map((v) => v === null ? 1 : 0));
const addDays = (iso, n) => { const d = new Date(`${iso}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };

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
      data: rows.map((r, i) => ({ value: r.value, itemStyle: { color: colors ? colors[rows.length - 1 - i] : (color || pal()[0]), borderRadius: 7 } })),
      label: { show: true, position: "right", color: k.text2, formatter: (p) => (Math.abs(p.value) >= 1e5 ? fshort(p.value) : fmt(p.value, digits)) + unit } }],
  });
}

// ------------------------------------------------------------------ страницы
const VIEWS = {};

// Мини-график ряда в таблице: фиолетовым – продажи до прогноза, коралловым – прогноз. У каждого ряда своя шкала.
function rowSpark(hist, pred) {
  const all = [...hist, ...pred]; if (all.length < 2) return "";
  const W = 150, H = 34, top = Math.max(...all, 1e-9), n = all.length - 1;
  const pts = (arr, from) => arr.map((v, i) => `${((from + i) / n * W).toFixed(1)},${(H - 2 - v / top * (H - 4)).toFixed(1)}`).join(" ");
  const from = Math.max(hist.length - 1, 0);
  return `<svg class="row-spark" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true">
    <polyline points="${pts(hist, 0)}" style="stroke:${ink().fact}"/><polyline points="${pts([...hist.slice(-1), ...pred], from)}" style="stroke:${ink().fc};stroke-width:2"/></svg>`;
}

// Что именно прогнозировали: «Ноутбуки · Техника «Алматы Mega»» – чтобы запросы в истории различались
function requestScope(r) {
  const c = state.cache, by = (list, id) => (list || []).find((x) => x.id === id)?.name;
  const what = r.product_ids?.length ? r.product_ids.map((id) => by(c.products, id)).filter(Boolean).join(", ") : by(c.categories, r.category_id) || "Все товары";
  if (oneStore()) return what;
  const where = by(c.stores, r.store_id) || (c.storeTypes || []).find((t) => t.code === r.store_type)?.name || "вся сеть";
  return `${what} · ${where}`;
}

VIEWS.dashboard = async (at) => {
  const filters = await typeFilters("k");
  $("#content").innerHTML = `
    <div class="page-head"><div class="titles"><h2 id="k-title">Обзор</h2><p id="k-sub"></p></div>
      <div class="chips">${chip("k-days", "Период", periodOpts([[30, "30 дней"], [90, "90 дней"], [180, "180 дней"], [365, "Год"]], state.kDays || 90))}${filters}
        <button class="cap round" id="k-export" title="Скачать отчёт в PDF">${ic("download")}</button></div></div>
    <div id="k-body" class="stack"></div>${datasetNote()}`;
  const preset = at?.q.get("store"); if (preset) $("#k-store").value = preset;
  let seq = 0;
  const load = async () => {
    const my = ++seq, days = +$("#k-days").value; state.kDays = days;
    const q = typeParams("k", new URLSearchParams({ days }));
    const [k, o] = await Promise.all([api(`/reports/kpi?${q}`), api(`/analytics/overview?${q}`)]);
    if (my !== seq) return;
    disposeCharts();
    if (k.empty || !k.daily?.dates.length) { $("#k-body").innerHTML = `<div class="card">${empty(k.empty ? "Нет данных. Аналитик должен загрузить продажи." : "Под выбранные фильтры продаж нет", "database")}</div>`; return; }
    drawDashboard(k, o, days);
  };
  $("#k-days").addEventListener("change", load);
  bindTypeFilters("k", load);
  $("#k-export").onclick = () => download(`/reports/kpi?${typeParams("k", new URLSearchParams({ format: "pdf" }))}`, "kpi.pdf");
  await load();
};

function drawDashboard(k, o, days) {
  const c = k.cards, K = ink(), ch = c.revenue_change, A = o.attention, F = o.forecast, P = k.period, single = oneStore(), stock = c.days_of_supply !== null;
  $("#k-title").textContent = ch === null ? "Выручка за период" : Math.abs(ch) < 1 ? "Выручка почти не изменилась" : `Выручка ${ch > 0 ? "выросла" : "снизилась"} на ${fmt(Math.abs(ch))} %`;
  const y = o.period.to.slice(0, 4);
  const even = P.days_with_data === P.days && P.prev_days === P.days;
  $("#k-sub").textContent = `${ch === null ? "Более ранних данных для сравнения нет" : even ? `Сравнение с прошлыми ${P.days} днями` : `Сравнение среднего дня с прошлыми ${P.prev_days < P.days * .9 ? P.prev_days : P.days} днями`}. Данные с ${fday(P.from)} по ${fday(P.to)} ${y} года`;
  const supply = c.days_of_supply, naive = o.naive_error !== null && o.naive_error !== undefined;
  $("#k-body").innerHTML = `
    <div class="bento">
      <section class="block lav s8 col"><div class="card-head"><h3>Продажи и прогноз по неделям</h3>${legend([K.fact, "продажи"], ...(P.days_with_data < P.days ? [[`color-mix(in srgb, ${K.fact} 50%, transparent)`, "есть дни без данных"]] : []), [K.fc, "прогноз ИИ"])}${seg("k-metric", [["revenue", "Выручка"], ["quantity", "Количество"]], "revenue")}</div>
        <div class="hero-nums" id="k-nums"></div><div class="chart fill" id="ch-weeks" style="min-height:280px"></div></section>
      <section class="block coral s4 col"><div class="card-head"><h3>${stock ? "Требует внимания" : "Спрос меняется"}</h3>${seg("k-att", stock ? [["out", "Закончатся"], ["exc", "Излишки"]] : [["up", "Растёт"], ["down", "Падает"]], stock ? "out" : "up")}</div>
        <div class="col grow" id="k-attn"></div></section>
      <section class="block ink s3 col"><h3>Точность на неделю вперёд</h3><div class="chart" id="ch-acc" style="height:150px;margin:auto 0"></div>
        <div class="small muted" style="text-align:center">${c.forecast_accuracy === null ? "модель не обучена" : `по каждому товару${c.accuracy_total !== null ? `, по всему спросу ${fmt(c.accuracy_total)} %` : ""}${naive ? `<br>простой расчёт по средним: ${fmt(Math.max(0, 100 - o.naive_error))} %` : ""}`}</div></section>
      ${stock ? "" : `<section class="block lime s3 col"><h3>Средняя цена продажи</h3><div class="num-big" style="margin:8px 0 10px">${fmt(c.avg_price)} ${cur()}</div><div>${c.avg_price_change === null ? "" : `<span class="delta">${pct0(c.avg_price_change)}</span> <span class="small muted">к прошлому периоду</span>`}</div>
        <div class="small muted" style="margin-top:auto;padding-top:14px">Остатков на складе в этих данных нет, поэтому запас в днях не считается</div></section>`}
      <section class="block lime s3 ${stock ? "" : "hidden"}"><h3>Запаса хватит</h3><div class="num-big" style="margin-top:8px">${supply ? `на ${fmt(supply)} ${plural(Math.round(supply), "день", "дня", "дней")}` : "нет данных"}</div>
        <div class="dots" aria-hidden="true">${Array.from({ length: 30 }, (_, i) => `<i class="${supply && i < Math.round(supply) ? "on" : ""}"></i>`).join("")}</div>
        <div class="small muted" style="margin-top:14px">товара не было ${fmt(c.stockout_rate, 1)} % дней</div></section>
      <section class="block s6"><div class="card-head"><h3>Когда покупают больше</h3><span class="sub">${theme() === "dark" ? "светлее" : "темнее"} – больше продаж</span></div><div id="k-heat"></div></section>
      <section class="block s7"><div class="card-head"><h3>${single ? "Лидеры продаж" : "Магазины"}</h3><span class="sub">выручка и изменение к прошлому периоду</span></div><div id="k-stores"></div></section>
      <section class="block s5 col"><div class="card-head"><h3>Что приносит выручку, ${cur()}</h3>${seg("k-tree", [["product", "Товары"], ["category", "Категории"]], single ? "category" : "product")}</div><div id="k-map" class="grow" style="min-height:360px"></div></section>
    </div>`;

  const weeks = (metric) => {
    const gaps = weekGaps(k.daily[metric]), hist = weekSums(k.daily[metric]), next = weekSums(F[metric].pred, false), n = hist.length, all = [...hist, ...next];
    const total = c[metric === "revenue" ? "revenue" : "units"], ahead = F[metric].pred.reduce((a, b) => a + b, 0);
    const val = (v) => metric === "revenue" ? money(v) : `${fshort(v)} шт`;
    $("#k-nums").innerHTML = `<div><div class="num-big">${val(total)}</div><div class="small">${metric === "revenue" ? "выручка" : "продано"} за ${P.days} дней</div></div>
      ${F.horizon ? `<div><div class="num-big">${val(ahead)}</div><div class="small">ожидается за следующие ${F.horizon} дней</div></div>` : `<div class="small" style="align-self:center">Прогноза по сети ещё нет: постройте его в разделе «Прогноз»</div>`}`;
    const from = (i) => addDays(o.period.to, 1 + 7 * (i - n));
    const top = Math.max(...all), [div, unit] = top >= 1e9 ? [1e9, " млрд"] : top >= 1e6 ? [1e6, " млн"] : top >= 1e4 ? [1e3, " тыс."] : [1, ""];
    chart($("#ch-weeks"), {
      grid: { left: $("#ch-weeks").clientWidth < 760 ? 22 : 10, right: 4, top: 30, bottom: 26 },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow", shadowStyle: { color: "rgba(106,81,224,.10)" } }, formatter: (p) => `${fday(from(p[0].dataIndex))} – ${fday(addDays(from(p[0].dataIndex), 6))}<br>${p[0].dataIndex < n ? "Продажи" : "Прогноз"}: <b>${val(p[0].value)}</b>${gaps[p[0].dataIndex] ? `<br>за ${gaps[p[0].dataIndex]} ${plural(gaps[p[0].dataIndex], "день", "дня", "дней")} данных нет` : ""}` },
      xAxis: { type: "category", data: all.map((_, i) => fday(from(i))), axisLine: { show: false }, axisLabel: { color: K.onLav, hideOverlap: true } }, yAxis: { type: "value", show: false },
      series: [{ type: "bar", barWidth: "66%", barMaxWidth: 46, data: all.map((v, i) => ({ value: +v.toFixed(2), itemStyle: { color: i < n ? K.fact : K.fc, opacity: gaps[i] ? .5 : 1, borderRadius: all.length > 30 ? 4 : 11 } })),
        label: { show: true, position: "top", color: K.text, fontWeight: 600, formatter: (p) => all.length <= 20 && (p.dataIndex % 4 === 0 || p.dataIndex === n) ? `${fmt(p.value / div, div < 2 || p.value / div >= 100 ? 0 : p.value / div >= 10 ? 1 : 2)}${unit}` : "" } }],
    });
  };
  weeks("revenue"); bindSeg("k-metric", weeks);

  const attn = (mode) => {
    if (!A.request_id) {
      $("#k-attn").innerHTML = `<p class="muted">Чтобы увидеть, какие товары закончатся и где лишний запас, нужен прогноз по всей сети.</p>${can("manager", "analyst") ? `<a class="btn primary wide" style="margin-top:auto" href="#forecast">Построить прогноз${ic("arrow")}</a>` : ""}`;
      return;
    }
    const out = mode === "out", list = out ? A.running_out.slice(0, 5) : A.excess.slice(0, 5);
    const n = out ? A.counts.critical + A.counts.soon : A.counts.excess;
    const lim = Math.max(...A.running_out.map((x) => x.lead + A.rules.soon), 9);
    $("#k-attn").innerHTML = `<div class="att-top"><div class="n">${n}</div><div class="small muted">${out ? `${plural(n, "позиция закончится", "позиции закончатся", "позиций закончатся")} в ближайшие ${lim} дней, если не заказать сейчас` : `${plural(n, "позиция лежит", "позиции лежат", "позиций лежат")} с запасом больше ${A.rules.excess} дней. Лишнего товара на ${money(A.extra_value)}`}</div></div>
      <div style="margin-bottom:16px">${list.map((x) => `<div class="att" data-p="${x.product_id}" data-s="${x.store_id}" role="link" tabindex="0"><div style="min-width:0"><b>${esc(x.product)}</b><div class="small muted">${esc(x.sku)} · ${esc(x.store)}, ${out ? "осталось" : "лежит"} ${fmt(x.stock)}</div></div>
        <div class="meter"><i style="width:${out ? Math.max(5, Math.min(100, x.days_left / lim * 100)) : Math.min(100, x.days_left / 180 * 100)}%"></i></div><div class="t">${daysText(x.stock, x.days_left)}</div></div>`).join("") || `<div class="small muted">${out ? "Запасов везде достаточно" : "Лишних запасов нет"}</div>`}</div>
      ${out && can("manager", "executive") ? `<a class="btn primary wide" style="margin-top:auto" href="#purchases">${can("manager") ? "Перейти к заказу" : "Смотреть закупки"}${ic("arrow")}</a>` : `<a class="btn primary wide" style="margin-top:auto" href="#scenario">${out ? "Проверить сценарий" : "Посчитать скидку"}${ic("arrow")}</a>`}`;
    $$("#k-attn .att").forEach((el) => { el.onclick = () => openProduct(el.dataset.p, el.dataset.s); el.onkeydown = (e) => e.key === "Enter" && el.onclick(); });
  };
  // без остатков на складе вместо дефицита показываем товары, спрос на которые меняется сильнее всего
  const trend = (mode) => {
    const T = o.trends, list = T[mode] || [], n = T.counts ? T.counts[mode] : 0, up = mode === "up", top = Math.max(...list.map((x) => Math.abs(x.change)), 1);
    $("#k-attn").innerHTML = `<div class="att-top"><div class="n">${n}</div><div class="small muted">${plural(n, "товар", "товара", "товаров")} из ${T.counts ? T.counts.all : 0}: по прогнозу спрос будет ${up ? "выше" : "ниже"}, чем в последние четыре недели</div></div>
      <div style="margin-bottom:16px">${list.map((x) => `<div class="att" data-p="${x.product_id}" role="link" tabindex="0"><div style="min-width:0"><b title="${esc(x.product)}">${esc(x.product)}</b><div class="small muted">${esc(x.sku)} · с ${fmt(x.was, 1)} до ${fmt(x.now, 1)} в день</div></div>
        <div class="meter"><i style="width:${Math.max(5, Math.abs(x.change) / top * 100)}%"></i></div><div class="t">${pct0(x.change)}</div></div>`).join("") || `<div class="small muted">Таких товаров нет</div>`}</div>
      <a class="btn primary wide" style="margin-top:auto" href="#forecast">Открыть прогноз${ic("arrow")}</a>`;
    $$("#k-attn .att").forEach((el) => { el.onclick = () => openProduct(el.dataset.p); el.onkeydown = (e) => e.key === "Enter" && el.onclick(); });
  };
  if (stock) { attn("out"); bindSeg("k-att", attn); } else { trend("up"); bindSeg("k-att", trend); }

  gauge($("#ch-acc"), c.forecast_accuracy);

  // тепловая карта «день недели × неделя», не больше 26 последних недель
  const by = Object.fromEntries(k.daily.dates.map((d, i) => [d, k.daily.quantity[i]]));
  const cols = Math.min(26, Math.ceil(P.days / 7)), end = P.to, wd = (new Date(`${end}T12:00:00Z`).getUTCDay() + 6) % 7, first = addDays(end, -wd - 7 * (cols - 1));
  const cells = Array.from({ length: 7 * cols }, (_, i) => { const d = addDays(first, (i % cols) * 7 + Math.floor(i / cols)); return { d, v: by[d] ?? undefined }; });
  const vals = cells.map((x) => x.v).filter((v) => v !== undefined), lo = Math.min(...vals), hi = Math.max(...vals);
  $("#k-heat").innerHTML = `<div class="heat" style="grid-template-columns:26px repeat(${cols},minmax(0,1fr))">${["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"].map((n, r) => `<span>${n}</span>` + cells.slice(r * cols, (r + 1) * cols).map((x) =>
    `<i title="${fdate(x.d)}: ${x.v === undefined ? "нет данных" : fmt(x.v) + " шт"}" style="background:${x.v === undefined ? "var(--surface-2)" : K.ramp[Math.min(6, Math.floor((x.v - lo) / (hi - lo || 1) * 7))]}"></i>`).join("")).join("")}
    <span></span>${Array.from({ length: cols }, (_, i) => `<span class="small" style="white-space:nowrap;overflow:visible">${i % Math.max(3, Math.round(cols / 5)) === 0 && i <= cols - 2 ? fday(addDays(first, i * 7)) : ""}</span>`).join("")}</div>`;

  const paintStores = (all) => {
    $("#k-stores").innerHTML = (all ? o.stores : o.stores.slice(0, 7)).map((s) => `<div class="store-row click" data-s="${s.store_id}" role="link" tabindex="0">${typeBadge(typeCodeByName(s.store_type), s.store_type)}<div style="min-width:0"><b>${esc(s.store)}</b><div class="small muted">${esc(storeCode(s.store_id))} · ${esc(s.store_type.toLowerCase())}</div></div>
      ${svgSpark(s.weekly)}<div class="r num"><b>${moneyRow(s.revenue)}</b><div class="small muted">${fmt(s.share, 1)} %</div></div><div class="r">${deltaTag(s.change)}</div></div>`).join("")
      + (!all && o.stores.length > 7 ? `<button class="btn" id="k-more" style="margin-top:10px">Показать все ${o.stores.length}</button>` : "");
    $$("#k-stores .store-row").forEach((el) => { el.onclick = () => { const s = $("#k-store"); s.value = s.value === el.dataset.s ? "" : el.dataset.s; s.dispatchEvent(new Event("change")); window.scrollTo({ top: 0, behavior: "smooth" }); }; el.onkeydown = (e) => e.key === "Enter" && el.onclick(); });
    const more = $("#k-more"); if (more) more.onclick = () => paintStores(true);
  };
  const paintLeaders = (all) => {
    $("#k-stores").innerHTML = (all ? o.products : o.products.slice(0, 7)).map((p, i) => `<div class="store-row click" data-p="${p.product_id}" role="link" tabindex="0"><div class="type-badge" style="background:${PASTEL[i % PASTEL.length]}">${i + 1}</div><div style="min-width:0"><b>${esc(p.product)}</b><div class="small muted">${esc(p.sku)} · ${esc((p.category || "").toLowerCase())}</div></div>
      ${svgSpark(p.weekly)}<div class="r num"><b>${moneyRow(p.revenue)}</b><div class="small muted">${fmt(p.share, 1)} %</div></div><div class="r">${deltaTag(p.change)}</div></div>`).join("")
      + (!all && o.products.length > 7 ? `<button class="btn" id="k-more" style="margin-top:10px">Показать все ${o.products.length}</button>` : "");
    $$("#k-stores .store-row").forEach((el) => { el.onclick = () => openProduct(el.dataset.p); el.onkeydown = (e) => e.key === "Enter" && el.onclick(); });
    const more = $("#k-more"); if (more) more.onclick = () => paintLeaders(true);
  };
  (single ? paintLeaders : paintStores)(false);

  const map = (mode) => {
    let items;
    if (mode === "category") items = [...k.by_category].sort((a, b) => b.revenue - a.revenue).map((x) => ({ name: x.category, value: x.revenue, cat: true }));
    else {
      const n = 10, top = o.products.slice(0, n), rest = o.products.slice(n);
      items = top.map((p) => ({ name: p.product, code: p.sku, value: p.revenue, id: p.product_id }));
      if (rest.length) items.push({ name: `Остальные ${rest.length}`, value: rest.reduce((a, p) => a + p.revenue, 0), rest: true });
    }
    const el = $("#k-map"), narrow = el.clientWidth < 420; el.style.minHeight = narrow ? "0" : "360px";
    (narrow ? barList : treemap)(el, items.filter((x) => x.value > 0), (x) => {
      if (x.id) return openProduct(x.id);
      const opt = [...$("#k-cat").options].find((e) => e.textContent === x.name); if (opt) { $("#k-cat").value = opt.value; $("#k-cat").dispatchEvent(new Event("change")); }
    });
  };
  map(segVal("k-tree")); bindSeg("k-tree", map);
  state.onResize = () => $("#k-map") && map(segVal("k-tree"));
}

const plural = (n, one, few, many) => { const a = Math.abs(n) % 100, b = a % 10; return a > 10 && a < 20 ? many : b === 1 ? one : b > 1 && b < 5 ? few : many; };

function gauge(el, value) {
  if (value === null || value === undefined) { el.innerHTML = `<div class="num-big" style="text-align:center;padding-top:40px">–</div>`; return; }
  chart(el, { series: [{ type: "gauge", startAngle: 180, endAngle: 0, radius: "150%", center: ["50%", "88%"], progress: { show: true, width: 20, roundCap: true, itemStyle: { color: "#d2f26b" } },
    axisLine: { roundCap: true, lineStyle: { width: 20, color: [[1, theme() === "dark" ? "#4a4662" : "#3a3850"]] } }, axisTick: { show: false }, splitLine: { show: false }, axisLabel: { show: false }, pointer: { show: false },
    detail: { offsetCenter: [0, "-14%"], fontFamily: "Unbounded, Onest", fontSize: 27, fontWeight: 600, color: "#fff", formatter: () => `${fmt(value)} %` }, data: [{ value }] }] });
}

// ------------------------------------------------------------------ прогноз
VIEWS.forecast = async () => {
  const [models, , filters] = await Promise.all([api("/models"), lookups(), typeFilters("f", { products: true })]);
  const canMake = can("manager", "analyst");
  $("#content").innerHTML = `
    ${pageHead("Прогноз спроса", canMake ? "Выберите, что считать, и нажмите «Построить»" : "Выберите готовый прогноз")}
    ${canMake ? `<div class="chips">${filters}${chip("f-h", "Горизонт", optList([[7, "7 дней"], [14, "14 дней"], [30, "30 дней"], [90, "90 дней"]], 30))}
      ${chip("f-model", "Модель", opts(models, (m) => `${m.name}, ошибка ${fmt(m.error, 1)} %`, "Лучшая модель"))}
      <button class="btn primary" id="f-run" style="min-height:44px">${ic("play")}Построить</button></div>` : ""}
    <div class="strip" id="f-list"></div>
    <div id="f-result" class="stack"><div class="card">${empty(canMake ? "Постройте первый прогноз" : "Прогнозов пока нет", "trend")}</div></div>`;
  const loadList = async (selectId) => {
    const list = await api("/forecasts");
    $("#f-list").innerHTML = list.map((r) => `<button class="req-card" data-id="${r.id}"><div class="t"><span>№${r.id} · ${r.horizon_days} дн.</span><span>${r.status === "done" ? fday(r.created_at) : pill(r.status)}</span></div><b>${esc(requestScope(r))}</b></button>`).join("");
    $$("#f-list .req-card").forEach((b) => b.onclick = () => showForecast(+b.dataset.id));
    const pick = selectId || list.find((r) => r.status === "done")?.id;
    if (pick) await showForecast(pick);
  };
  if (canMake) {
    bindTypeFilters("f", null);
    $("#f-run").onclick = async () => {
      const btn = $("#f-run"); btn.disabled = true; btn.innerHTML = `${ic("clock")}Считаю…`;
      try {
        const body = { ...scopeBody("f"), horizon_days: +$("#f-h").value, model_id: +$("#f-model").value || null, product_ids: $("#f-prod").value ? [+$("#f-prod").value] : null };
        const r = await api("/forecasts", { method: "POST", body });
        toast(`Прогноз №${r.id} построен за ${fmt(r.duration_sec, 1)} с`); await loadList(r.id); loadNotifications();
      } catch (e) { if (!e.stale) toast(e.message, 6000); }
      btn.disabled = false; btn.innerHTML = `${ic("play")}Построить`;
    };
  }
  await loadList();
};

// Линейный график «продажи → прогноз» с интервалами; используется в прогнозе и карточке товара
function forecastChart(el, { hist, dates, pred, bands, actual = [], zoom = false }) {
  const K = ink(), all = [...hist.dates, ...dates], n = hist.dates.length;
  const pad = (arr) => [...Array(n).fill(null), ...arr];
  const band = ([lo, hi, name, alpha]) => [
    { name, type: "line", stack: name, data: pad(lo), lineStyle: { opacity: 0 }, symbol: "none", tooltip: { show: false }, silent: true },
    { name, type: "line", stack: name, data: pad(hi.map((v, i) => +(v - lo[i]).toFixed(2))), lineStyle: { opacity: 0 }, symbol: "none", areaStyle: { color: K.fc, opacity: alpha }, tooltip: { show: false }, silent: true }];
  const line = pad(pred); if (n) line[n - 1] = hist.quantity[n - 1];
  chart(el, {
    tooltip: { trigger: "axis", axisPointer: { type: "line", lineStyle: { color: K.onLav, type: [4, 4] } }, formatter: (ps) => {
      const i = ps[0].dataIndex, j = i - n, fact = i < n ? hist.quantity[i] : actual[j];
      let s = `<b>${fdate(all[i])}</b>`;
      if (fact !== null && fact !== undefined) s += `<br>Продажи: <b>${fmt(fact, 1)}</b>`;
      if (j >= 0) s += `<br>Прогноз: <b>${fmt(pred[j], 1)}</b>` + bands.map(([lo, hi, name]) => `<br><span style="color:${K.text2}">${name}: ${fmt(lo[j], 1)} – ${fmt(hi[j], 1)}</span>`).join("");
      return s;
    } },
    grid: { left: 4, right: 8, top: 14, bottom: 4, containLabel: true }, dataZoom: zoom ? [{ type: "inside", start: 0 }] : undefined,
    xAxis: { type: "category", data: all, boundaryGap: false, axisLine: { lineStyle: { color: K.lavLine } }, axisLabel: { color: K.onLav, formatter: (v) => fday(v), hideOverlap: true } },
    yAxis: { type: "value", splitNumber: 4, axisLabel: { color: K.onLav, formatter: (v) => fshort(v) }, splitLine: { lineStyle: { color: K.lavLine, opacity: .6 } } },
    series: [...bands.flatMap(band),
      { name: "Продажи", type: "line", showSymbol: false, data: [...hist.quantity, ...actual], itemStyle: { color: K.fact }, lineStyle: { width: 2.2, color: K.fact } },
      { name: "Прогноз", type: "line", showSymbol: false, data: line, itemStyle: { color: K.fc }, lineStyle: { width: 2.8, color: K.fc } }],
  });
}

async function showForecast(id, productId, storeId) {
  const cards = $$("#f-list .req-card"); cards.forEach((b) => b.classList.toggle("sel", +b.dataset.id === id));
  const q = new URLSearchParams(); if (productId) q.set("product_id", productId); if (storeId) q.set("store_id", storeId);
  const f = await api(`/forecasts/${id}?${q}`);
  disposeCharts();
  const r = f.request, K = ink();
  const sel = productId ? f.series.find((s) => s.product_id === productId && s.store_id === storeId) : null;
  const total = sel ? sel.total_pred : f.series.reduce((a, s) => a + (s.total_pred || 0), 0);
  // изменение считается по среднему дню: прогноз против такого же числа дней до него
  const scope = sel ? [sel] : f.series, avg = (get) => scope.reduce((a, s) => { const x = get(s); return a + (x.length ? x.reduce((p, v) => p + v, 0) / x.length : 0); }, 0);
  const was = avg((s) => s.history), change = was > 0 ? (avg((s) => s.daily) / was - 1) * 100 : null;
  const ch = (s, none) => s.change_pct ?? none;
  const order = { up: (a, b) => ch(b, -1e9) - ch(a, -1e9), down: (a, b) => ch(a, 1e9) - ch(b, 1e9), qty: (a, b) => b.total_pred - a.total_pred }[state.fcSort];
  const sorted = order ? [...f.series].sort(order) : f.series;
  $("#f-result").innerHTML = `
    <section class="block lav"><div class="card-head"><h3>${sel ? `${esc(sel.product)} · ${storeLabel(sel.store_id, sel.store)}` : esc(requestScope(r))}</h3>${legend([K.fact, "продажи"], [K.fc, "прогноз и его вероятные границы"])}${exportBtns('data-exp="1"')}</div>
      <div class="hero-nums"><div><div class="num-big">${fmt(total)} шт</div><div class="small">за ${r.horizon_days} дней с ${fday(r.start_date)}</div></div>
        <div><div class="num-big">${pct0(change)}</div><div class="small">к таким же дням до прогноза</div></div>
        ${sel ? `<div style="align-self:center" class="chips"><button class="btn sm" id="f-all">${ic("back")}Все ${f.series.length} ${plural(f.series.length, "ряд", "ряда", "рядов")}</button><a class="btn sm" href="#product/${sel.product_id}?store=${sel.store_id}">Карточка товара</a></div>` : ""}</div>
      <div class="chart" id="ch-fc" style="margin-top:10px"></div></section>
    ${f.backtest ? `<section class="block"><div class="card-head"><h3>Как модель справилась на проверке</h3>${legend([K.fact, "продажи"], [K.fc, "прогноз модели"])}
        <span class="sub wide">Последние недели, которых модель не видела при обучении. Ошибка WAPE ${fmt(f.backtest.wape, 1)} %, в среднем ${fmt(f.backtest.mae, 1)} шт в день. Дни без товара не учитываются</span></div>
      <div class="chart sm" id="ch-bt"></div></section>` : ""}
    <section class="block"><div class="card-head"><h3>${oneStore() ? "По товарам" : "По товарам и магазинам"}</h3><span class="sub">нажмите строку, чтобы увидеть отдельный товар</span>
      <div class="chips">${chip("f-sort", "Сортировка", optList([["sku", "По коду"], ["qty", "По объёму"], ["up", "Сначала рост"], ["down", "Сначала спад"]], state.fcSort || "sku")).replace("<select", '<select style="background-color:var(--surface-3)"')}</div></div>
    <div class="table-wrap"><table><thead><tr><th>Товар</th>${oneStore() ? "" : "<th>Магазин</th>"}<th>Было и будет</th><th class="num">К прошлому</th><th class="num">Прогноз, шт</th><th class="num" title="Границы суммы за весь срок прогноза">Вероятные границы, шт</th></tr></thead><tbody>
    ${sorted.map((s) => `<tr class="clickable ${sel && s === sel ? "sel" : ""}" data-p="${s.product_id}" data-s="${s.store_id}"><td><b>${esc(s.product)}</b><div class="small muted">${esc(s.sku)}</div></td>${oneStore() ? "" : `<td>${storeLabel(s.store_id, s.store)}</td>`}
      <td>${rowSpark(s.history, s.daily)}</td><td class="num">${deltaTag(s.change_pct)}</td>
      <td class="num"><b>${fmt(s.total_pred)}</b></td><td class="num muted">${fmt(s.total_lower_95)} – ${fmt(s.total_upper_95)}</td></tr>`).join("")}
    </tbody></table></div></section>`;
  $$("#f-result button[data-exp]").forEach((b) => b.onclick = () => download(`/forecasts/${id}/export?format=${b.dataset.fmt}`, `forecast_${id}.${b.dataset.fmt}`));
  $$("#f-result tr[data-p]").forEach((tr) => tr.onclick = () => showForecast(id, +tr.dataset.p, +tr.dataset.s));
  $("#f-sort").onchange = (e) => { state.fcSort = e.target.value; showForecast(id, productId, storeId); };
  if (productId) window.scrollTo({ top: 0, behavior: "smooth" });
  const all = $("#f-all"); if (all) all.onclick = () => showForecast(id);
  const c = f.chart;
  forecastChart($("#ch-fc"), { hist: f.history, dates: c.dates, pred: c.pred, actual: c.actual, zoom: true,
    bands: [[c.lower_95, c.upper_95, "95 %", .13], [c.lower_80, c.upper_80, "80 %", .22]] });
  if (f.backtest) {
    const bt = f.backtest, start = String(bt.start).slice(0, 10);
    chart($("#ch-bt"), { tooltip: { trigger: "axis", valueFormatter: (v) => fmt(v, 1) }, grid: { left: 4, right: 8, top: 14, bottom: 4, containLabel: true },
      xAxis: { type: "category", data: bt.actual.map((_, i) => addDays(start, i)), boundaryGap: false, axisLabel: { formatter: (v) => fday(v) } }, yAxis: { type: "value" },
      series: [{ name: "Продажи", type: "line", showSymbol: false, data: bt.actual, itemStyle: { color: K.fact }, lineStyle: { color: K.fact } },
        { name: "Прогноз модели", type: "line", showSymbol: false, data: bt.pred, itemStyle: { color: K.fc }, lineStyle: { color: K.fc } }] });
  }
}

// ------------------------------------------------------------------ закупки
VIEWS.purchases = async () => {
  const canEdit = can("manager");
  const [filters, repl] = await Promise.all([typeFilters("r"), canEdit ? api("/models/settings/replenishment") : null]);
  $("#content").innerHTML = `
    ${pageHead("Что заказать", "Список собран по последнему прогнозу: сколько не хватает до следующей поставки",
      `<div class="chips">${filters}${chip("r-status", "Статус", optList([["", "Любой статус"], ["new", "Новые"], ["approved", "Утверждённые"], ["rejected", "Отклонённые"], ["sent", "Переданные"]]))}</div>`)}
    <div class="callout hidden" id="r-nostock">${ic("info")}<div><b>Остатков на складе в этих данных нет.</b> Заказ посчитан так, будто склад пуст. Если товар уже есть, уменьшите количество в строке или загрузите продажи с колонкой stock_left в разделе «Данные».</div></div>
    <div class="bento" id="r-top"></div>
    <section class="block"><div class="card-head"><h3>Позиции</h3><span class="sub" id="r-head"></span>${exportBtns('data-rexp="1"', ["xlsx", "pdf"])}</div><div class="table-wrap" style="max-height:760px" id="r-table"></div></section>
    <details class="card"><summary>${ic("info")}Как рассчитан заказ</summary><div class="muted">Заказ = спрос за период покрытия + страховой запас − текущий остаток, с округлением до упаковки. Страховой запас зависит от уровня сервиса и ошибки прогноза за срок поставки. Для скоропортящихся товаров период покрытия ограничен сроком годности.</div>
      ${canEdit ? `<div class="row" style="margin-top:16px"><label>Уровень сервиса<input id="r-sl" type="number" step="0.01" min="0.5" max="0.999" value="${repl.service_level}"></label>
      <label>Срок поставки по умолчанию, дней<input id="r-lt" type="number" min="1" value="${repl.default_lead_time}"></label><button class="btn" id="r-save">${ic("check")}Сохранить для новых прогнозов</button></div>` : ""}</details>`;
  let current = [];
  const patch = (id, body) => api(`/recommendations/${id}`, { method: "PATCH", body });
  const load = async () => {
    const q = typeParams("r", new URLSearchParams()); q.delete("category_id");
    if ($("#r-status").value) q.set("status", $("#r-status").value);
    const r = await api(`/recommendations?${q}`), known = r.stock_known !== false;
    $("#r-nostock").classList.toggle("hidden", known || !r.items.length);
    const cat = $("#r-cat").value ? $("#r-cat").selectedOptions[0].textContent : null;
    current = cat ? r.items.filter((x) => x.category === cat) : r.items; state.recReq = r.request_id;
    const of = (s) => current.filter((x) => x.status === s), units = (l) => l.reduce((a, x) => a + (x.final_qty || 0), 0);
    const cost = current.filter((x) => x.status !== "rejected").reduce((a, x) => a + (x.final_qty || 0) * (productById(x.product_id)?.price || 0), 0);
    const fresh = of("new").filter((x) => x.final_qty > 0), ready = of("approved").filter((x) => x.final_qty > 0);
    $("#r-top").innerHTML = `
      <section class="block coral s4 col"><h3>Ждут решения</h3><div class="att-top" style="margin:10px 0 16px"><div class="n">${fresh.length}</div><div class="small muted">${plural(fresh.length, "позиция", "позиции", "позиций")}, ${fmt(units(fresh))} шт</div></div>
        ${canEdit ? `<button class="btn primary wide" id="r-all" style="margin-top:auto" ${fresh.length ? "" : "disabled"}>Утвердить все${ic("check")}</button>` : ""}</section>
      <section class="block lime s4 col"><h3>Утверждены</h3><div class="att-top" style="margin:10px 0 16px"><div class="n">${ready.length}</div><div class="small muted">${fmt(units(ready))} шт готово к отправке, уже передано ${of("sent").length}</div></div>
        ${canEdit ? `<button class="btn primary wide" id="r-send" style="margin-top:auto" ${ready.length ? "" : "disabled"}>Передать в ERP${ic("send")}</button>` : ""}</section>
      <section class="block ink s4 col"><h3>Весь заказ</h3><div class="num-big" style="margin:14px 0 6px">${fmt(units(current.filter((x) => x.status !== "rejected")))} шт</div><div class="small muted" style="margin-top:auto">на ${money(cost)} по розничным ценам, без отклонённых позиций</div></section>`;
    $("#r-head").textContent = r.request_id ? `прогноз №${r.request_id}, показано ${current.length}` : "";
    if (!current.length) $("#r-table").innerHTML = empty(r.request_id ? "Под выбранные фильтры ничего нет" : "Рекомендаций нет: сначала постройте прогноз", "cart");
    else $("#r-table").innerHTML = `<table><thead><tr><th>Товар</th>${oneStore() ? "" : "<th>Магазин</th>"}<th>${known ? "Остаток к спросу" : "Нужно по прогнозу"}</th><th>Заказать до</th><th class="num">К заказу, шт</th><th>Статус</th>${canEdit ? "<th></th>" : ""}</tr></thead><tbody>
      ${current.map((x) => { const need = Math.ceil(x.forecast_demand + x.safety_stock), share = need > 0 ? Math.min(100, x.current_stock / need * 100) : 100, open = canEdit && x.status !== "sent"; return `<tr data-id="${x.id}"><td><a href="#product/${x.product_id}?store=${x.store_id}" style="color:inherit;text-decoration:none"><b>${esc(x.product)}</b></a><div class="small muted">${esc(x.sku)}</div></td>
        ${oneStore() ? "" : `<td>${storeLabel(x.store_id, x.store)}<div class="small muted">${esc(storeById(x.store_id)?.store_type_name?.toLowerCase() || "")}</div></td>`}
        <td title="Страховой запас ${fmt(x.safety_stock)} шт">${known ? `<div class="stock ${x.current_stock <= x.reorder_point ? "low" : ""}"><i style="width:${share.toFixed(0)}%"></i></div><span class="small muted nowrap">есть ${fmt(x.current_stock)}, нужно ${fmt(need)} на ${x.coverage_days} дн.</span>` : `<span class="nowrap">${fmt(need)} шт на ${x.coverage_days} дн.</span><div class="small muted nowrap">из них запас ${fmt(x.safety_stock)}</div>`}</td>
        <td class="nowrap">${fday(x.order_date)}</td>
        <td class="num">${open ? `<input class="qty-input" type="number" min="0" value="${x.final_qty}" aria-label="К заказу">` : `<b>${fmt(x.final_qty)}</b>`}</td><td>${pill(x.status)}</td>
        ${canEdit ? `<td class="nowrap" style="text-align:right">${open ? `<button class="btn sm sq ok-btn" data-act="approved" title="Утвердить">${ic("check")}</button> <button class="btn sm sq danger" data-act="rejected" title="Отклонить">${ic("x")}</button>` : ""}</td>` : ""}</tr>`; }).join("")}</tbody></table>`;
    if (!canEdit) return;
    $$("#r-table tr[data-id]").forEach((tr) => {
      const id = +tr.dataset.id, inp = tr.querySelector("input");
      tr.querySelectorAll("button[data-act]").forEach((b) => b.onclick = async () => {
        try { await patch(id, { status: b.dataset.act, final_qty: inp ? +inp.value : undefined }); await load(); } catch (e) { if (!e.stale) toast(e.message); }
      });
      if (inp) inp.onchange = async () => { try { await patch(id, { final_qty: +inp.value }); toast("Количество сохранено"); await load(); } catch (e) { if (!e.stale) toast(e.message); } };
    });
    $("#r-all").onclick = async () => {
      if (!await confirmModal("Утвердить все новые?", `Будет утверждено позиций: <b>${fresh.length}</b>, всего ${fmt(units(fresh))} шт. Их ещё можно будет отклонить до передачи в ERP.`, "Утвердить")) return;
      try { for (let i = 0; i < fresh.length; i += 6) await Promise.all(fresh.slice(i, i + 6).map((x) => patch(x.id, { status: "approved" }))); toast(`Утверждено позиций: ${fresh.length}`); await load(); }
      catch (e) { if (!e.stale) toast(e.message); }
    };
    $("#r-send").onclick = async () => {
      if (!await confirmModal("Передать заказы в ERP?", `Будет передано утверждённых позиций: <b>${ready.length}</b>.`, "Передать")) return;
      try { const s = await api("/recommendations/send", { method: "POST", body: { ids: ready.map((x) => x.id) } }); toast(`Передано позиций: ${s.sent} → ${s.target}`, 6000); await load(); }
      catch (e) { if (!e.stale) toast(e.message); }
    };
  };
  $("#r-status").addEventListener("change", load);
  bindTypeFilters("r", load);
  $$("button[data-rexp]").forEach((b) => b.onclick = () => download(`/reports/recommendations?format=${b.dataset.fmt}${state.recReq ? "&request_id=" + state.recReq : ""}`, `recommendations.${b.dataset.fmt}`));
  if (canEdit) $("#r-save").onclick = async () => {
    try { await api("/models/settings/replenishment", { method: "PUT", body: { service_level: +$("#r-sl").value, default_lead_time: +$("#r-lt").value } }); toast("Сохранено"); }
    catch (e) { toast(e.message); }
  };
  await load();
};

VIEWS.data = async () => {
  await lookups();
  $("#content").innerHTML = `
    ${pageHead("Данные", `Загрузка продаж и справочников, внешние факторы и проверка качества. Файлы попадут в направление «${esc(sectorNow().name)}»`)}
    <div class="bento">
      <section class="block lav s7"><div class="card-head"><h3>Загрузить файл</h3><span class="sub">CSV или XLSX, до 50 МБ</span></div>
        <label class="dropzone" id="d-drop">${ic("upload")}<b id="d-fname">Перетащите файл сюда</b><div>или нажмите, чтобы выбрать</div><input type="file" id="d-file" accept=".csv,.xlsx,.xls"></label>
        <div class="row" style="margin-top:14px"><label>Что в файле<select id="d-type"><option value="">Определить автоматически</option><option value="sales">Продажи</option><option value="products">Товары</option><option value="stores">Магазины</option><option value="external">Внешние факторы</option></select></label>
          <button class="btn primary" id="d-upload">${ic("upload")}Загрузить</button></div>
        <details style="margin-top:14px"><summary class="small" style="cursor:pointer;font-weight:600">Какие нужны колонки</summary><p class="small muted" style="margin-top:8px">Продажи: date, sku, store, quantity [, revenue, stock_left, is_promo, price]. Товары: sku, name [, category, unit, price, shelf_life, lead_time_days, pack_size].
        Магазины: code, name [, city, region, store_type]. Внешние факторы: date, region [, temperature, precipitation, is_holiday]. Допускаются русские названия колонок (дата, артикул, магазин, количество…).</p></details>
        <pre id="d-result" class="hidden" style="margin-top:12px"></pre></section>
      <div class="s5 stack" id="d-stats"></div>
    </div>
    <section class="block"><div class="card-head"><h3>Качество данных</h3></div><div id="d-quality"><div class="skeleton"></div></div></section>
    <div class="bento"><section class="block s8"><div class="card-head"><h3>Журнал загрузок</h3></div><div class="table-wrap" id="d-log"></div></section>
      <section class="block s4"><div class="card-head"><h3>Праздники и погода</h3></div>
        <p class="small muted">Праздники берутся из производственного календаря, погода из открытого сервиса Open-Meteo (нужен интернет).</p>
        <div class="stack" style="gap:8px;margin-top:14px"><button class="btn" id="d-hol">${ic("calendar")}Обновить праздники</button><button class="btn" id="d-weather">${ic("refresh")}Праздники и погоду</button></div>
        <div id="d-ext" class="small muted" style="margin-top:10px"></div></section></div>
    ${datasetNote()}`;
  const loadAll = async () => {
    const [st, log, q] = await Promise.all([api("/data/stats"), api("/data/imports"), api("/data/quality")]);
    $("#d-stats").innerHTML = kpiTile({ label: "Записей о продажах", value: fmt(st.sales_rows), tone: "ink", note: st.date_from ? `с ${fdate(st.date_from)} по ${fdate(st.date_to)}` : "" })
      + `<div class="grid" style="grid-template-columns:1fr 1fr;flex:1">${kpiTile({ label: "Товаров", value: fmt(st.products), tone: "lime" })}${kpiTile({ label: "Магазинов", value: fmt(st.stores), tone: "coral" })}</div>`;
    $("#d-log").innerHTML = log.length ? `<table><thead><tr><th>Дата</th><th>Источник</th><th>Тип</th><th class="num">Строк</th><th class="num">Загружено</th><th class="num">Отклонено</th><th>Статус</th><th>Сообщение</th></tr></thead><tbody>
      ${log.map((l) => `<tr><td>${fdt(l.created_at)}</td><td>${esc(l.source)}</td><td>${esc(l.data_type)}</td><td class="num">${fmt(l.rows_total)}</td><td class="num">${fmt(l.rows_loaded)}</td><td class="num ${l.rows_rejected ? "warn" : ""}">${fmt(l.rows_rejected)}</td><td>${pill(l.status)}</td><td class="small">${esc(l.message || "")}</td></tr>`).join("")}</tbody></table>` : empty("Загрузок ещё не было");
    const s = q.summary || {};
    const qt = (label, v, icon, warnIf = true) => `<div class="card kpi"><div class="l small muted">${label}</div><div class="v ${v && warnIf ? "warn" : ""}">${fmt(v)}</div></div>`;
    $("#d-quality").innerHTML = q.rows ? `<div class="kpis">
        ${qt("Пар «товар и магазин»", q.series, "layers", false)}${qt("Пропуски значений", s.missing_values, "alert")}${qt("Пропущенные дни", s.gap_days, "calendar")}
        ${qt("Резкие всплески", s.outliers, "alert")}${qt("Дни без продаж", s.zero_sales_days, "inbox", false)}${qt("Дубликаты", s.duplicates, "layers")}</div>
      <div class="table-wrap" style="margin-top:14px"><table><thead><tr><th>Товар</th><th>Магазин</th><th>Замечания</th></tr></thead><tbody>
      ${q.issues.map((i) => `<tr class="clickable" data-p="${i.product_id}" data-s="${i.store_id}"><td><b>${esc(i.product)}</b> <span class="muted nowrap">${esc(i.sku)}</span></td><td>${esc(i.store_name)} <span class="muted nowrap">${esc(i.store)}</span></td><td>${esc(i.problems.join("; "))}</td></tr>`).join("") || `<tr><td colspan=3>${empty("Замечаний нет", "check")}</td></tr>`}</tbody></table></div>` : empty("Нет данных", "database");
    $$("#d-quality tr[data-p]").forEach((tr) => tr.onclick = () => openProduct(tr.dataset.p, tr.dataset.s));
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
    try { const r = await api("/data/import", { method: "POST", form: fd }); $("#d-result").classList.remove("hidden"); $("#d-result").textContent = JSON.stringify(r, null, 2); state.cache = {}; toast("Файл загружен"); await Promise.all([lookups(), loadSectors()]); await loadAll(); }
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
    ${pageHead("Модели ИИ", `Направление «${esc(sectorNow().name)}». Чем меньше ошибка, тем лучше модель`)}
    <div class="kpis" id="m-top"></div>
    <div class="bento">
      <section class="block s7"><div class="card-head"><h3>Ошибки последних версий</h3>${seg("m-metric", [["pct", "На неделю вперёд, %"], ["abs", "MAE и RMSE, шт"]], "pct")}</div><div class="chart" id="ch-cmp" style="height:380px"></div></section>
      <section class="block lav s5"><div class="card-head"><h3>Обучить модель</h3></div>
        <div class="row"><label>Алгоритм<select id="m-algo">${Object.entries(algos).map(([k, v]) => `<option value="${k}">${v.name}</option>`).join("")}</select></label>
          <button class="btn primary" id="m-train">${ic("play")}Обучить</button></div>
        <label class="check" style="margin-top:14px;color:inherit"><input type="checkbox" id="m-act"> сделать активной, если окажется лучше</label>
        <details style="margin-top:14px"><summary class="small" style="cursor:pointer;font-weight:600">Гиперпараметры</summary><textarea id="m-hp" rows="6" spellcheck="false" aria-label="Гиперпараметры в JSON" style="margin-top:8px;font-family:ui-monospace,Consolas,monospace;font-size:12.5px"></textarea></details>
        <div class="card-head" style="margin:18px 0 4px"><h3>Задачи</h3><span class="sub">обучение идёт в фоне</span></div><div class="table-wrap" id="m-jobs" style="max-height:190px"></div></section>
    </div>
    <div class="card"><div class="card-head"><h3>Реестр моделей</h3><span class="sub">нажмите строку, чтобы открыть подробности. * только товары с регулярным спросом</span></div><div class="table-wrap" id="m-reg"></div></div>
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
        <p class="small muted">Следующий запуск: ${esc(sched.status?.next_runs?.weekly_retrain || "планировщик выключен")}. Обучаются все направления. Новая версия активируется, если её ошибка на неделю вперёд меньше текущей.</p>
        <button class="btn" id="sc-save">${ic("check")}Сохранить расписание</button></div>
    </div>`;
  const setHp = () => { $("#m-hp").value = JSON.stringify(algos[$("#m-algo").value].defaults, null, 1); };
  $("#m-algo").onchange = setHp; setHp();
  const loadJobs = async () => {
    const jobs = await api("/models/jobs");
    $("#m-jobs").innerHTML = jobs.length ? `<table><tbody>${jobs.map((j) => `<tr><td><b>${esc(algos[j.algorithm]?.name || j.algorithm)}</b> <span class="muted">№${j.id}</span><div class="small muted">${fdt(j.created_at)}, ${esc({ manual: "вручную", schedule: "по расписанию", api: "через API" }[j.trigger] || j.trigger)}</div></td><td>${pill(j.status)}</td><td class="small">${esc(j.message || "")}</td></tr>`).join("")}</tbody></table>` : empty("Задач пока не было", "clock");
    return jobs.some((j) => j.status === "running" || j.status === "queued");
  };
  let L = [];
  const drawCmp = (mode) => {
    const keys = mode === "abs" ? [["mae", "MAE"], ["rmse", "RMSE"]] : [["wape_7d", "по каждому товару"], ["wape_total", "по всему спросу"]];
    const P = pal();
    chart($("#ch-cmp"), {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v) => fmt(v, 2) + (mode === "abs" ? "" : " %") },
      legend: { top: 0 }, grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
      xAxis: { type: "category", data: L.map((m) => m.name.replace(/ v\d+$/, "")) }, yAxis: { type: "value" },
      series: keys.map(([k, name], i) => ({ name, type: "bar", barMaxWidth: 34, barGap: "12%", itemStyle: { color: P[i === 0 ? 0 : 2], borderRadius: 9 },
        label: { show: true, position: "top", color: ink().text2, formatter: (p) => fmt(p.value, 1) }, data: L.map((m) => m[k]) })),
    });
  };
  const loadReg = async () => {
    const list = await api("/models");
    const best = Math.min(...list.map((m) => m.error ?? Infinity));
    $("#m-reg").innerHTML = `<table><thead><tr><th>Модель</th><th class="num" title="WAPE недельных сумм, прогноз обновляется каждую неделю">На неделю вперёд, %</th><th class="num" title="То же для суммы всех товаров">По всему спросу, %</th><th class="num" title="WAPE недельных сумм, прогноз построен один раз на 4 недели">На 4 недели, %</th><th class="num">WAPE по дням, %</th><th class="num">MAPE*, %</th><th class="num">RMSE</th><th class="num">MAE</th><th>Создана</th><th></th></tr></thead><tbody>
      ${list.map((m) => `<tr class="clickable" data-id="${m.id}"><td><b>${esc(m.name)}</b> ${m.is_active ? pill("ok", "активная") : ""}</td>
        <td class="num">${m.error === best ? `<b class="ok">${fmt(m.wape_7d, 1)}</b>` : fmt(m.wape_7d, 1)}</td><td class="num">${fmt(m.wape_total, 1)}</td><td class="num">${fmt(m.wape_week, 1)}</td><td class="num">${fmt(m.wape, 1)}</td><td class="num">${fmt(m.mape, 1)}</td><td class="num">${fmt(m.rmse, 1)}</td><td class="num">${fmt(m.mae, 1)}</td>
        <td class="small">${fdt(m.created_at)}</td><td>${m.is_active ? "" : `<button class="btn sm" data-act="${m.id}">Активировать</button>`}</td></tr>`).join("")}</tbody></table>`;
    $$("#m-reg button[data-act]").forEach((b) => b.onclick = async (e) => { e.stopPropagation(); await api(`/models/${b.dataset.act}/activate`, { method: "PATCH" }); toast("Модель активирована"); loadReg(); loadModelInfo(); });
    $$("#m-reg tr[data-id]").forEach((tr) => tr.onclick = () => showModel(+tr.dataset.id));
    const latest = {}; list.forEach((m) => { if (!latest[m.algorithm]) latest[m.algorithm] = m; });
    L = Object.values(latest);
    const active = list.find((m) => m.is_active), tops = active ? [active, ...L.filter((m) => m.algorithm !== active.algorithm)] : L;
    $("#m-top").innerHTML = tops.slice(0, 4).map((m) => kpiTile({ label: `${esc(m.name)}${m.is_active ? " · активная" : ""}`, value: `${fmt(m.error, 1)} %`, tone: m.is_active ? "lime" : "", note: `ошибка на неделю вперёд по каждому товару${m.wape_total === null ? "" : `, по всему спросу ${fmt(m.wape_total, 1)} %`}` })).join("");
    drawCmp(segVal("m-metric") || "pct");
  };
  bindSeg("m-metric", drawCmp);
  const showModel = async (id) => {
    $$("#m-reg tr[data-id]").forEach((tr) => tr.classList.toggle("sel", +tr.dataset.id === id));
    const m = await api(`/models/${id}`);
    const { products, stores, storeTypes } = await lookups();
    const pn = Object.fromEntries(products.map((p) => [p.id, p])), sn = Object.fromEntries(stores.map((s) => [s.id, s.name]));
    const d = $("#m-detail"); d.classList.remove("hidden");
    const tile = (label, v) => `<div class="card kpi"><div class="l small muted">${label}</div><div class="v">${v}</div></div>`;
    d.innerHTML = `<div class="card-head"><h3>${esc(m.name)}</h3>${m.is_active ? pill("ok", "активная") : ""}<button class="icon-btn" id="m-close" title="Закрыть">${ic("x")}</button>
        <span class="sub wide">Обучение ${fmt(m.train_seconds, 1)} с · данные до ${fdate(m.trained_until)} · ${esc(m.dataset_ref)}</span></div>
      <div class="kpis">${tile("На неделю вперёд, %", fmt(m.wape_7d, 1))}${tile("По всему спросу, %", fmt(m.wape_total, 1))}${tile("На 4 недели вперёд, %", fmt(m.wape_week, 1))}${tile("WAPE по дням, %", fmt(m.wape, 1))}${tile("MAPE*, %", fmt(m.mape, 1))}${tile("MAE, шт", fmt(m.mae, 1))}${tile("RMSE, шт", fmt(m.rmse, 1))}</div>
      ${m.baseline ? `<div class="small muted" style="margin-top:10px">Для сравнения, простой расчёт (среднее по дню недели за 4 недели): на неделю вперёд ${fmt(m.baseline.wape_7d, 1)} %, по всему спросу ${fmt(m.baseline.wape_total, 1)} %, на 4 недели ${fmt(m.baseline.wape_week, 1)} %, по дням ${fmt(m.baseline.wape, 1)} %, MAPE ${fmt(m.baseline.mape, 1)} %, MAE ${fmt(m.baseline.mae, 1)} шт</div>` : ""}
      ${m.by_store_type && Object.keys(m.by_store_type).length > 1 ? `<div class="card-head" style="margin-top:16px"><h3>По типам магазинов</h3><span class="sub">MAPE по рядам с регулярным спросом (${m.regular_series}); для редкого спроса (${m.rare_series}) ориентируйтесь на MAE</span></div>
        <div class="kpis">${Object.entries(m.by_store_type).map(([t, v]) => `<div class="card kpi"><div>${typeTag(t, storeTypes.find((x) => x.code === t)?.name || t)}</div>
          <div class="v">${fmt(v.wape_7d ?? v.wape_week, 1)} %</div><div class="d"><span>на неделю вперёд · по дням ${fmt(v.wape, 1)} % · MAPE ${fmt(v.mape, 1)} % · MAE ${fmt(v.mae, 1)} · RMSE ${fmt(v.rmse, 1)}</span></div></div>`).join("")}</div>` : ""}
      <div class="grid g2" style="margin-top:16px"><div><div class="card-head"><h3>Метрики по рядам</h3></div><div class="table-wrap" style="max-height:320px"><table><thead><tr><th>Товар</th><th>Магазин</th><th class="num">MAPE</th><th class="num">MAE</th><th>Спрос</th></tr></thead><tbody>
      ${(m.per_series || []).map((r) => `<tr><td>${esc(pn[r.product_id]?.name)} <span class="muted small">${esc(pn[r.product_id]?.sku)}</span></td><td>${esc(sn[r.store_id])}</td><td class="num ${r.mape > 15 && r.regular !== false ? "warn" : ""}">${r.regular === false ? '<span class="muted">' + fmt(r.mape, 1) + "</span>" : fmt(r.mape, 1)}</td><td class="num">${fmt(r.mae, 1)}</td><td class="small">${r.regular === false ? "редкий (MAE)" : "регулярный"}</td></tr>`).join("")}</tbody></table></div></div>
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
  const poll = () => { clearInterval(state.poll); state.poll = setInterval(async () => { const busy = await loadJobs(); if (!busy) { clearInterval(state.poll); loadReg(); loadNotifications(); loadModelInfo(); } }, 2500); };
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
  const filters = await typeFilters("s");
  const FILES = [["sales", "Продажи за период", "с выбранными фильтрами"], ["kpi", "Ключевые показатели", "за последние 90 дней"], ["recommendations", "Что заказать", "по последнему прогнозу"], ["assortment", "Ассортимент ABC/XYZ", historyDays() && historyDays() < 360 ? "за всё время" : "за год"], ["models", "Сравнение моделей", "ошибки всех версий"]];
  $("#content").innerHTML = `
    ${pageHead("Отчёты", oneStore() ? "Продажи в разрезе категорий и товаров" : "Продажи в разрезе категорий, магазинов и товаров", `<div class="chips">
      ${chip("s-group", "Группировка", optList([["category", "По категориям"], ...(state.cache.storeTypes.length > 1 ? [["store_type", "По типам магазинов"]] : []), ...(oneStore() ? [] : [["store", "По магазинам"]]), ["product", "По товарам"]]))}
      ${chip("s-period", "Шаг", optList([["W", "Недели"], ["M", "Месяцы"], ["Q", "Кварталы"], ["Y", "Годы"]], "M"))}${filters}</div>`)}
    <div class="bento">
      <section class="block s8 col"><div class="card-head"><h3>Выручка, ${cur()}</h3><div class="row mid" style="gap:8px"><input type="date" id="s-from" aria-label="С даты" style="width:155px"><span class="muted">–</span><input type="date" id="s-to" aria-label="По дату" style="width:155px"></div></div><div class="chart fill" id="ch-sum" style="min-height:400px"></div></section>
      <section class="block ink s4"><div class="card-head"><h3>Скачать</h3></div>${FILES.map(([id, n, d]) => `<div style="border-top:1px solid var(--line);padding:13px 0"><div class="row between" style="gap:8px"><div><b style="font-weight:600">${n}</b><div class="small muted">${d}</div></div><div class="row" style="gap:6px">${["xlsx", "pdf", "csv"].map((f) => `<button class="btn sm" style="background:var(--ink-2);color:#fff;padding:5px 11px" data-t="${id}" data-fmt="${f}">${f.toUpperCase()}</button>`).join("")}</div></div></div>`).join("")}</section>
    </div>
    <section class="block"><div class="card-head"><h3>Таблица</h3></div><div class="table-wrap" id="s-table"></div></section>`;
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
      xAxis: { type: "category", data: periods }, yAxis: { type: "value", axisLabel: { formatter: (v) => fshort(v) } },
      series: groups.map((g, i) => ({ name: g, type: "bar", stack: "s", barMaxWidth: 46, itemStyle: { color: color(g, i), borderColor: K.surface, borderWidth: 1.5, borderRadius: 5 },
        emphasis: { focus: "series" }, data: periods.map((p) => val(p, g)) })),
    });
  };
  ["s-group", "s-period", "s-from", "s-to"].forEach((id) => $(`#${id}`).addEventListener("change", run));
  bindTypeFilters("s", run);
  $$("button[data-t]").forEach((b) => b.onclick = () => {
    const q = b.dataset.t === "sales" ? params() : new URLSearchParams(); q.set("format", b.dataset.fmt);
    if (b.dataset.t === "assortment") return download(`/analytics/assortment?${q}`, `assortment.${b.dataset.fmt}`);
    download(`/reports/${b.dataset.t}?${q}`, `${b.dataset.t}.${b.dataset.fmt}`);
  });
  await run();
};

// Понятные названия действий в журнале; код действия остаётся во всплывающей подсказке
const ACTIONS = {
  "auth.login": "Вход", "auth.logout": "Выход", "auth.failed": "Неудачный вход", "auth.password_changed": "Смена пароля", "auth.password_reset": "Сброс пароля", "auth.reset_requested": "Запрос на сброс пароля",
  "admin.user_create": "Создан пользователь", "admin.user_update": "Изменён пользователь", "admin.user_block": "Блокировка пользователя", "admin.user_delete": "Удалён пользователь",
  "admin.api_key_create": "Выпущен API-ключ", "admin.api_key_revoke": "Отозван API-ключ", "admin.backup": "Резервная копия", "admin.integrations": "Настройка интеграций",
  "data.import": "Загрузка файла", "data.import_erp": "Загрузка из ERP", "data.external_refresh": "Обновление праздников и погоды", "erp.send": "Заказ передан в ERP", "erp.send_failed": "Ошибка передачи в ERP",
  "forecast.create": "Новый прогноз", "model.activate": "Смена активной модели", "model.train_started": "Обучение модели", "profile.update": "Изменён профиль", "recommendation.update": "Решение по закупке", "report.export": "Выгрузка отчёта",
  "settings.features": "Настройка признаков", "settings.replenishment": "Настройка закупок", "settings.schedule": "Настройка расписания",
};

VIEWS.admin = async () => {
  const [users, roles, keys, integ, health] = await Promise.all([api("/admin/users"), api("/admin/roles"), api("/admin/api-keys"), api("/admin/integrations"), api("/admin/health")]);
  const roleOpts = (sel) => roles.map((r) => `<option value="${r.code}" ${r.code === sel ? "selected" : ""}>${esc(r.name)}</option>`).join("");
  const healthText = {
    database: ["База данных", (v) => v === "ok" ? "работает" : esc(v)], tables: ["Таблиц в базе", (v) => fmt(v)], model_artifacts_mb: ["Файлы моделей", (v) => `${fmt(v, 1)} МБ`],
    scheduler: ["Планировщик", (v) => v && v.running ? "работает" : "выключен"],
  };
  const healthRows = Object.entries(health).map(([k, v]) => {
    const [name, show] = healthText[k] || [k, (x) => typeof x === "object" ? `<code>${esc(JSON.stringify(x))}</code>` : esc(x)];
    return `<tr><td class="muted">${esc(name)}</td><td class="num"><b>${show(v)}</b></td></tr>`;
  }).join("");
  $("#content").innerHTML = `
    ${pageHead("Администрирование", "Пользователи и роли, интеграции, резервные копии, журнал аудита")}
    <div class="kpis">
      ${kpiTile({ label: "Пользователей", value: fmt(users.length), tone: "lav", note: `активных ${users.filter((u) => u.is_active).length}` })}
      ${kpiTile({ label: "Состояние", value: health.database === "ok" ? "Работает" : "Ошибка БД", tone: health.database === "ok" ? "lime" : "coral", text: true })}
      ${kpiTile({ label: "Передача заказов", value: integ.erp_url ? "ERP по API" : "Файлом", tone: "ink", text: true })}
      ${kpiTile({ label: "Активных API-ключей", value: fmt(keys.filter((k) => k.is_active).length) })}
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
        <button class="btn" id="i-save" style="margin-top:12px">${ic("check")}Сохранить</button></div>
      <div class="card"><div class="card-head"><h3>Состояние системы</h3></div>
        <div class="table-wrap"><table><tbody>${healthRows}</tbody></table></div>
        <div class="row mid" style="margin-top:12px"><button class="btn" id="b-new">${ic("download")}Создать резервную копию</button><span id="b-res" class="small"></span></div>
        <p class="small muted" style="margin-top:12px">Копия базы создаётся сама каждый день в 01:00 UTC.</p></div>
    </div>
    <div class="card"><div class="card-head"><h3>API-ключи внешних систем</h3></div>
        <div class="table-wrap"><table><tbody>${keys.map((k) => `<tr><td>${esc(k.name)}</td><td><code>${esc(k.prefix)}…</code></td><td>${k.is_active ? pill("ok", "активен") : pill("error", "отозван")}</td><td>${k.is_active ? `<button class="btn sm danger" data-key="${k.id}">Отозвать</button>` : ""}</td></tr>`).join("") || `<tr><td>${empty("Ключей нет", "key")}</td></tr>`}</tbody></table></div>
        <div class="row" style="margin-top:10px"><label>Название системы<input id="k-name" placeholder="ERP 1С"></label><button class="btn" id="k-new">${ic("key")}Выпустить ключ</button></div></div>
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
      ${log.map((a) => `<tr><td class="small">${fdt(a.created_at)}</td><td>${esc(a.username || "система")}</td><td title="${esc(a.action)}">${a.level === "error" ? pill("error", ACTIONS[a.action] || a.action) : esc(ACTIONS[a.action] || a.action)}</td><td class="small">${esc(a.details || "")}</td></tr>`).join("")}</tbody></table>` : empty("Записей нет", "check");
  };
  bindSeg("a-level", loadAudit);
  await loadAudit();
};

VIEWS.profile = async () => {
  const u = await api("/auth/me");
  const name = u.full_name || u.username;
  $("#content").innerHTML = `${pageHead("Профиль", "Личные данные, пароль и тема")}
    <section class="block lav row between"><div class="row mid" style="gap:18px"><div class="avatar" style="width:68px;height:68px;font-size:22px;background:#1b1a24;color:#d2f26b">${esc(initials(name))}</div>
      <div><div class="num-big" style="font-size:24px">${esc(name)}</div><div class="muted">${esc(u.username)} · ${esc(u.role_name)}</div></div></div>
      ${seg("p-theme", [["light", "Светлая"], ["dark", "Тёмная"]], theme())}</section>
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

// ------------------------------------------------------------------ запуск (после загрузки insights.js)
document.addEventListener("DOMContentLoaded", () => {
  hydrateIcons();
  paintThemeToggles();
  if (state.token) start(); else { $("#login-view").classList.remove("hidden"); heroChart(); }
});
