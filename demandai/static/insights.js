/* DemandAI – «Что если», ассортимент ABC/XYZ, карточка товара и быстрый поиск. Использует функции из app.js. */
"use strict";

// ------------------------------------------------------------------ «Что если»
VIEWS.scenario = async (at) => {
  const filters = await typeFilters("w", { products: true }), promo = promoKnown();
  $("#content").innerHTML = `
    ${pageHead("Что если изменить цену", "Двигайте ползунки и сразу увидите спрос и выручку", `<div class="chips">${filters}${chip("w-h", "Горизонт", optList([[7, "7 дней"], [14, "14 дней"], [30, "30 дней"]], 30))}</div>`)}
    <div class="bento">
      <section class="block lav s4 col"><h3>Цена</h3>
        <div class="slider-val" id="w-pv" style="margin:12px 0 14px">0 %</div>
        <input type="range" id="w-price" min="-30" max="30" step="1" value="-10" aria-label="Изменение цены в процентах">
        <div class="scale" style="margin-top:9px"><span>−30 %</span><span>0</span><span>+30 %</span></div>
        <div class="${promo ? "" : "hidden"}"><h3 style="margin-top:28px">Акция</h3><div class="small muted" id="w-promo-t" style="margin:4px 0 12px">без акции</div>
        <input type="range" id="w-promo" min="0" max="30" step="1" value="0" aria-label="Сколько дней идёт акция">
        <div class="scale" style="margin-top:9px"><span>нет</span><span id="w-pmax">30 дней</span></div></div>
        ${promo ? "" : `<div class="small muted" style="margin-top:28px">Акции в этих данных отдельно не отмечены, поэтому сценарий считается только по цене</div>`}
        <div class="chips" style="margin-top:26px" id="w-presets">${[[-10, 0, "Скидка 10 %"], [0, 7, "Акция на неделю"], [-15, 14, "Распродажа"], [5, 0, "Цена +5 %"]].filter((x) => promo || !x[1]).map(([p, d, n]) => `<button class="btn sm" data-p="${p}" data-d="${d}">${n}</button>`).join("")}<button class="btn sm ghost" data-p="0" data-d="0">Сбросить</button></div></section>
      <div class="s8 stack" id="w-res"><div class="skeleton" style="flex:1;min-height:300px"></div></div>
      <section class="block s7 col"><div class="card-head"><h3>Спрос по дням, шт</h3>${legend([ink().neutral, "как сейчас"], [ink().fc, "сценарий"])}</div><div class="chart fill" id="ch-w"></div></section>
      <section class="block s5"><div class="card-head"><h3>Выручка при разной цене</h3><span class="sub">полоса – диапазон 95 %</span></div><div class="chart sm" id="ch-c"></div></section>
      <section class="block s12"><div class="card-head"><h3>Что изменится по товарам</h3><span class="sub" id="w-ts"></span></div><div class="table-wrap" id="w-table"></div></section>
    </div>
    <div class="callout">${ic("info")}<div id="w-note"></div></div>`;
  const pid = at.q.get("product"); if (pid) $("#w-prod").value = pid;
  let seq = 0, timer;
  // без прогноза графики и таблица сценария пустые, поэтому скрыты
  const rest = (on) => ["ch-w", "ch-c", "w-table", "w-note"].forEach((id) => $(`#${id}`).closest(".block, .callout").classList.toggle("hidden", !on));
  const label = () => {
    const p = +$("#w-price").value, d = +$("#w-promo").value;
    $("#w-pv").textContent = p ? pct0(p) : "как сейчас";
    $("#w-promo-t").textContent = d ? `первые ${d} ${plural(d, "день", "дня", "дней")}` : "без акции";
  };
  const load = async () => {
    const my = ++seq;
    const body = { ...scopeBody("w"), product_id: +$("#w-prod").value || null, price_pct: +$("#w-price").value, promo_days: +$("#w-promo").value, horizon: +$("#w-h").value };
    let r;
    try { r = await api("/analytics/scenario", { method: "POST", body }); }
    catch (e) { if (my === seq && $("#w-res")) { rest(false); $("#w-res").innerHTML = `<div class="card col" style="flex:1;justify-content:center;align-items:center;gap:14px">${empty(esc(e.message), "alert")}${can("manager", "analyst") ? `<a class="btn primary" href="#forecast">Открыть прогноз${ic("arrow")}</a>` : ""}</div>`; } return; }
    if (my !== seq || !$("#w-res")) return;
    rest(true); draw(r);
  };
  const soon = () => { label(); clearTimeout(timer); timer = setTimeout(load, 160); };
  ["w-price", "w-promo"].forEach((id) => $(`#${id}`).addEventListener("input", soon));
  $("#w-h").addEventListener("change", () => { const h = $("#w-h").value; $("#w-promo").max = h; $("#w-pmax").textContent = `${h} дней`; soon(); });
  $("#w-prod").addEventListener("change", load);
  bindTypeFilters("w", load);
  $$("#w-presets button").forEach((b) => b.onclick = () => { $("#w-price").value = b.dataset.p; $("#w-promo").value = b.dataset.d; soon(); });

  function draw(r) {
    const T = r.totals, K = ink(), idle = !r.price_pct && !r.promo_days, up = T.revenue_pct >= 0;
    const range = ([a, b]) => `от ${pct0(a)} до ${pct0(b)}`;
    const s = r.shortage, more = s.scenario - s.base, dq = T.units_new - T.units;
    const vs = (a, b, f) => idle ? `<div class="muted" style="margin-top:auto;padding-top:20px">Измените цену или добавьте акцию, и здесь появится сравнение.</div>`
      : `<div class="vs" style="margin-top:auto;padding-top:20px"><div class="was"><span>сейчас</span><i style="width:${a / Math.max(a, b, 1e-9) * 100}%"></i><b>${f(a)}</b></div><div><span>станет</span><i style="width:${b / Math.max(a, b, 1e-9) * 100}%"></i><b>${f(b)}</b></div></div>`;
    $("#w-res").innerHTML = `<div class="grid g2" style="flex:1">
        <section class="block ${idle ? "" : up ? "lime" : "coral"} col"><h3>Выручка</h3><div class="slider-val" style="margin:12px 0 6px">${idle ? money(T.revenue) : pct0(T.revenue_pct)}</div>
          <div class="small muted">${idle ? `за ${r.horizon} дней по прогнозу` : `${range(T.revenue_range)}, скорее всего`}</div>${vs(T.revenue, T.revenue_new, (v) => `${fmt(v)}&nbsp;${cur()}`)}</section>
        <section class="block ink col"><h3>Спрос</h3><div class="slider-val" style="margin:12px 0 6px">${idle ? `${fshort(T.units)} шт` : pct0(T.units_pct)}</div>
          <div class="small muted">${idle ? `за ${r.horizon} дней по прогнозу` : `${range(T.units_range)}, скорее всего`}</div>${vs(T.units, T.units_new, (v) => `${fmt(v)}&nbsp;шт`)}</section></div>
      <section class="block row between ${s.stock_known ? "hidden" : ""}"><div style="flex:1;min-width:240px"><h3>Сколько товара понадобится</h3><div class="muted" style="margin-top:4px">По прогнозу за ${r.horizon} дней купят ${fmt(T.units)} шт${idle ? "" : `, в сценарии ${fmt(T.units_new)} шт`}. Остатков на складе в этих данных нет, поэтому сравнить с запасом нельзя.</div></div>
        ${idle || Math.abs(dq) < 1 ? "" : `<div style="text-align:right"><div class="num-big">${dq > 0 ? "+" : "−"}${fmt(Math.abs(dq))} шт</div><div class="small muted">${dq > 0 ? "добавить к заказу" : "убрать из заказа"}</div></div>`}</section>
      <section class="block row between ${s.stock_known ? "" : "hidden"}"><div style="flex:1;min-width:240px"><h3>Хватит ли товара</h3><div class="muted" style="margin-top:4px">${s.base ? `Без нового заказа за ${r.horizon} дней закончатся ${s.base} из ${s.series} позиций. ` : "Запаса хватает на все позиции. "}${idle ? "" : more > 0 ? `В сценарии ещё ${more}.` : more < 0 ? `В сценарии на ${-more} меньше.` : "Сценарий этого не меняет."}</div></div>
        ${s.extra_units > 0 ? `<div style="text-align:right"><div class="num-big">+${fmt(s.extra_units)} шт</div><div class="small muted">заказать дополнительно</div></div>` : ""}</section>`;
    chart($("#ch-w"), { tooltip: { trigger: "axis", valueFormatter: (v) => fmt(v, 1) + " шт" }, grid: { left: 4, right: 14, top: 14, bottom: 4, containLabel: true },
      xAxis: { type: "category", data: r.daily.dates, boundaryGap: false, axisLabel: { formatter: (v) => fday(v), hideOverlap: true } }, yAxis: { type: "value", axisLabel: { formatter: (v) => fshort(v) } },
      series: [{ name: "Сценарий", type: "line", showSymbol: false, data: r.daily.scenario, itemStyle: { color: K.fc }, lineStyle: { width: 2.8, color: K.fc }, z: 3 },
        { name: "Как сейчас", type: "line", showSymbol: false, data: r.daily.base, itemStyle: { color: K.neutral }, lineStyle: { width: 2.2, color: K.neutral } }] });
    const c = r.curve, near = c.price.reduce((a, p, i) => Math.abs(p - r.price_pct) < Math.abs(c.price[a] - r.price_pct) ? i : a, 0);
    chart($("#ch-c"), { tooltip: { trigger: "axis", formatter: (p) => { const i = p[0].dataIndex; return `Цена ${pct0(c.price[i])}<br>Выручка: <b>${pct0(c.revenue[i])}</b> (${pct0(c.low[i])} … ${pct0(c.high[i])})<br>Спрос: <b>${pct0(c.demand[i])}</b>`; } },
      grid: { left: 4, right: 24, top: 14, bottom: 4, containLabel: true },
      xAxis: { type: "category", data: c.price, boundaryGap: false, axisLabel: { formatter: (v) => pct0(+v), hideOverlap: true } }, yAxis: { type: "value", axisLabel: { formatter: (v) => pct0(v) } },
      series: [{ type: "line", stack: "b", symbol: "none", lineStyle: { opacity: 0 }, data: c.low, silent: true, stackStrategy: "all" }, { type: "line", stack: "b", symbol: "none", lineStyle: { opacity: 0 }, areaStyle: { color: K.fact, opacity: .16 }, data: c.high.map((v, i) => +(v - c.low[i]).toFixed(2)), silent: true, stackStrategy: "all" },
        { type: "line", data: c.revenue, itemStyle: { color: K.fact }, lineStyle: { width: 2.8, color: K.fact }, showSymbol: true, symbolSize: (v, p) => p.dataIndex === near ? 14 : 0 }] });
    $("#w-ts").textContent = `самые заметные изменения за ${r.horizon} дней`;
    $("#w-table").innerHTML = `<table><thead><tr><th>Товар</th><th class="num">Спрос сейчас, шт</th><th class="num">В сценарии, шт</th><th class="num">Выручка сейчас</th><th class="num">В сценарии</th><th class="num">Разница, ${cur()}</th></tr></thead><tbody>
      ${r.products.map((p) => `<tr class="clickable" data-p="${p.product_id}"><td><b>${esc(p.product)}</b> <span class="small muted">${esc(p.sku)}</span></td><td class="num">${fmt(p.pred)}</td><td class="num">${fmt(p.q1)}</td><td class="num">${fmt(p.r0)}</td><td class="num">${fmt(p.r1)}</td><td class="num"><b class="${p.delta < -.5 ? "bad" : p.delta > .5 ? "ok" : ""}">${p.delta > 0 ? "+" : p.delta < 0 ? "−" : ""}${fmt(Math.abs(p.delta))}</b></td></tr>`).join("")}</tbody></table>`;
    $$("#w-table tr[data-p]").forEach((tr) => tr.onclick = () => openProduct(tr.dataset.p));
    const e = r.effects, [lo, hi] = e.price_seen;
    $("#w-note").innerHTML = e.ok ? `<b>Откуда цифры.</b> Влияние цены${promo ? " и акций" : ""} посчитано по ${fmt(e.weeks)} неделям реальных продаж: при росте цены на 10 % спрос ${e.price < 0 ? "падает" : "растёт"} примерно на ${fmt(Math.abs((1.1 ** e.price - 1) * 100), 1)} %, ${promo ? `а акция меняет его на ${pct0(e.promo_pct)}` : "акции отдельно не учитываются"}. Обычно цены менялись от ${pct0(lo)} до ${pct0(hi)}${r.price_pct < lo || r.price_pct > hi ? ", <b>выбранное изменение больше, поэтому результат приблизительный</b>" : ""}. Это выручка, а не прибыль: закупочных цен в данных нет.`
      : "В истории мало изменений цены, поэтому оценить реакцию покупателей нельзя: спрос в сценарии равен прогнозу.";
  }
  label(); await load();
};

// ------------------------------------------------------------------ ассортимент ABC/XYZ
const CLS_COLOR = { AX: "#d2f26b", AY: "#dff597", AZ: "#ffe59a", BX: "#cfc5ff", BY: "#ddd6ff", BZ: "#e9e4ff", CX: "#e3e1ec", CY: "#ffe3d9", CZ: "#ffc6b4" };
const clsTag = (c) => `<span class="cls" style="background:${CLS_COLOR[c] || "#e3e1ec"}">${esc(c)}</span>`;

VIEWS.assortment = async () => {
  const filters = await typeFilters("a");
  $("#content").innerHTML = `
    ${pageHead("Ассортимент", "Кто приносит деньги и кто продаётся ровно", `<div class="chips">${chip("a-days", "Период", periodOpts([[90, "90 дней"], [182, "Полгода"], [365, "Год"], [730, "Два года"]], 365))}${chip("a-level", "Что считать", optList([["product", "Товары по сети"], ["series", "Товар в каждом магазине"]]), oneStore())}${filters}</div>`)}
    <div class="bento"><section class="block s8"><div class="card-head"><h3>Девять групп</h3><span class="sub">нажмите группу, чтобы увидеть её товары</span></div><div class="matrix" id="a-matrix"></div></section>
      <section class="block lav s4 col" id="a-advice"></section></div>
    <section class="block"><div class="card-head"><h3 id="a-title">Все товары</h3>${exportBtns('data-aexp="1"')}</div><div class="table-wrap" style="max-height:720px" id="a-table"></div></section>`;
  let data = null, sel = null, seq = 0;
  const load = async () => {
    const my = ++seq, r = await api(`/analytics/assortment?${typeParams("a", new URLSearchParams({ days: $("#a-days").value, level: $("#a-level").value }))}`);
    if (my !== seq) return;
    data = r; sel = null; paint();
  };
  const paint = () => {
    const { items, matrix, limits } = data;
    if (!items.length) { $("#a-matrix").innerHTML = ""; $("#a-advice").innerHTML = ""; $("#a-table").innerHTML = empty("Под выбранные фильтры продаж нет", "layers"); return; }
    const [x1, x2] = limits.xyz, X = [["X", `ровно, до ${x1} %`], ["Y", `колеблется, до ${x2} %`], ["Z", `рывками, больше ${x2} %`]], A = [["A", "80 % выручки"], ["B", "ещё 15 %"], ["C", "последние 5 %"]];
    $("#a-matrix").innerHTML = `<div></div>${X.map(([c, t]) => `<div class="ax x"><b>${c}</b><span>${t}</span></div>`).join("")}` + A.map(([a, t]) => `<div class="ax"><b>${a}</b><span>${t}</span></div>` + X.map(([x]) => {
      const c = a + x, m = matrix[c]; return `<button type="button" class="cell ${sel === c ? "on" : ""}" data-c="${c}" style="background:${CLS_COLOR[c]}"><div class="n">${m.count}</div><span>${m.count ? `${fmt(m.share, 1)} % выручки` : "пусто"}</span></button>`; }).join("")).join("");
    $$("#a-matrix .cell").forEach((b) => b.onclick = () => { sel = sel === b.dataset.c ? null : b.dataset.c; paint(); });
    const m = sel && matrix[sel], share = (f) => items.filter(f).length;
    $("#a-advice").innerHTML = sel ? `<div class="row mid" style="gap:12px">${clsTag(sel)}<h3>${m.count} ${plural(m.count, "позиция", "позиции", "позиций")}</h3></div><p style="font-size:17px;line-height:1.5;margin-top:16px">${m.advice}</p><button class="btn sm" id="a-reset" style="margin-top:auto;align-self:flex-start">Показать все группы</button>`
      : `<h3>Главное</h3><div class="num-big" style="margin:14px 0 6px">${share((i) => i.abc === "A")} из ${items.length}</div><p class="muted">позиций дают 80 % выручки. За ними нужно следить в первую очередь.</p>
        <div class="num-big" style="margin:22px 0 6px">${matrix.CZ.count}</div><p class="muted">${plural(matrix.CZ.count, "позиция", "позиции", "позиций")} в группе CZ: продаются редко и рывками, это кандидаты на вывод.</p>
        <div class="click" id="a-lead" role="link" tabindex="0" style="margin-top:auto;padding-top:20px;cursor:pointer"><div class="muted">Больше всего денег приносит</div><b style="font:600 20px/1.3 var(--display);letter-spacing:-.035em">${esc(items[0].product)}</b><div class="muted">${esc(items[0].sku)} · ${fmt(items[0].share, 1)} % выручки</div></div>`;
    const lead = $("#a-lead"); if (lead) { lead.onclick = () => openProduct(items[0].product_id, items[0].store_id); lead.onkeydown = (e) => e.key === "Enter" && lead.onclick(); }
    const reset = $("#a-reset"); if (reset) reset.onclick = () => { sel = null; paint(); };
    const list = sel ? items.filter((i) => i.cls === sel) : items, bySeries = $("#a-level").value === "series";
    $("#a-title").textContent = sel ? `Группа ${sel}: ${list.length}` : `Все позиции: ${list.length}`;
    $("#a-table").innerHTML = list.length ? `<table><thead><tr><th>Группа</th><th>Товар</th>${bySeries ? "<th>Магазин</th>" : "<th>Категория</th>"}<th>Последние недели</th><th class="num">Выручка, ${cur()}</th><th class="num">Доля</th><th class="num">Продано, шт</th><th class="num" title="Стандартное отклонение недельных продаж к среднему">Колебания</th></tr></thead><tbody>
      ${list.map((i) => `<tr class="clickable" data-p="${i.product_id}" data-s="${i.store_id || ""}"><td>${clsTag(i.cls)}</td><td><b>${esc(i.product)}</b><div class="small muted">${esc(i.sku)}</div></td><td>${bySeries ? storeLabel(i.store_id, i.store) : esc(i.category)}</td><td>${svgSpark(i.weekly)}</td>
        <td class="num"><b>${fmt(i.revenue)}</b></td><td class="num">${fmt(i.share, 1)} %</td><td class="num">${fmt(i.units)}</td><td class="num">${i.cv === null ? "–" : `${fmt(i.cv)} %`}</td></tr>`).join("")}</tbody></table>` : empty("В этой группе пусто", "layers");
    $$("#a-table tr[data-p]").forEach((tr) => tr.onclick = () => openProduct(tr.dataset.p, tr.dataset.s));
  };
  ["a-days", "a-level"].forEach((id) => $(`#${id}`).addEventListener("change", load));
  bindTypeFilters("a", load);
  $$("button[data-aexp]").forEach((b) => b.onclick = () => download(`/analytics/assortment?${typeParams("a", new URLSearchParams({ days: $("#a-days").value, level: $("#a-level").value, format: b.dataset.fmt }))}`, `assortment.${b.dataset.fmt}`));
  await load();
};

// ------------------------------------------------------------------ карточка товара
VIEWS.product = async (at) => {
  const c = await lookups(), pid = +at.args[0], sid = +at.q.get("store") || null;
  const d = await api(`/analytics/products/${pid}${sid ? `?store_id=${sid}` : ""}`);
  const p = d.product, K = ink();
  document.title = `${p.name} – DemandAI`;
  const inStores = d.stores ? d.stores.map((s) => s.store_id) : [];
  $("#content").innerHTML = `<div class="page-head"><div class="titles"><div class="row mid" style="gap:10px;margin-bottom:8px"><button class="btn sm" id="p-back">${ic("back")}Назад</button><span class="pill">${esc(p.sku)}</span>${p.category ? `<span class="pill">${esc(p.category)}</span>` : ""}${d.class ? clsTag(d.class.code) : ""}</div><h2>${esc(p.name)}</h2></div>
      <div class="chips">${chip("p-prod", "Товар", c.products.map((x) => `<option value="${x.id}" ${x.id === pid ? "selected" : ""}>${esc(productOpt(x))}</option>`).join(""))}
        ${chip("p-store", "Магазин", `<option value="">Вся сеть</option>` + c.stores.filter((s) => inStores.includes(s.id) || s.id === sid).map((s) => `<option value="${s.id}" ${s.id === sid ? "selected" : ""}>${esc(storeOpt(s))}</option>`).join(""), oneStore())}</div></div><div id="p-body" class="stack"></div>`;
  $("#p-back").onclick = () => history.length > 1 ? history.back() : (location.hash = "#assortment");
  $("#p-prod").onchange = (e) => openProduct(e.target.value);
  $("#p-store").onchange = (e) => openProduct(pid, e.target.value);
  if (d.empty) { $("#p-body").innerHTML = `<div class="card">${empty("Продаж этого товара нет", "box")}</div>`; return; }
  const k = d.cards, W = d.weekly, months = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"], days = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
  const known = d.season.map((v, i) => [v, i]).filter(([v]) => v !== null), peak = known.length ? known.reduce((a, b) => b[0] > a[0] ? b : a) : null;
  const best = d.weekday.indexOf(Math.max(...d.weekday));
  const low = k.days_left !== null && k.days_left < 9;
  $("#p-body").innerHTML = `<div class="bento">
    <section class="block lav s8"><div class="card-head"><h3>Продажи и прогноз по дням, шт</h3>${legend([K.fact, "продажи"], [K.fc, "прогноз"])}</div>
      <div class="hero-nums"><div><div class="num-big">${fmt(k.units)} шт</div><div class="small">за ${k.days} дней${k.units_change === null ? "" : `, ${pct0(k.units_change)} к прошлым ${k.days}`}</div></div>${k.horizon ? `<div><div class="num-big">${fmt(k.forecast)} шт</div><div class="small">ожидается за ${k.horizon} дней</div></div>` : ""}</div>
      <div class="chart" id="ch-p" style="height:300px;margin-top:8px"></div></section>
    <div class="s4 stack">
      ${k.stock_known ? "" : `<section class="block lime col" style="flex:1"><h3>Продажи в день</h3><div class="num-big" style="margin:12px 0 4px">${fmt(k.per_day, 1)} шт</div><div class="muted">в среднем за ${k.days} дней. Остатков на складе в этих данных нет</div></section>`}
      <section class="block ${low ? "coral" : "lime"} col ${k.stock_known ? "" : "hidden"}" style="flex:1"><h3>Остаток</h3><div class="num-big" style="margin:12px 0 4px">${k.stock === null ? "нет данных" : `${fmt(k.stock)} шт`}</div><div class="muted">${k.days_left === null ? "" : k.stock <= 0 ? "товар закончился" : `хватит примерно на ${fmt(k.days_left)} ${plural(Math.round(k.days_left), "день", "дня", "дней")}`}</div></section>
      <section class="block ink col" style="flex:1"><h3>Цена</h3><div class="num-big" style="margin:12px 0 4px">${fmt(k.price, 2)} ${cur()}</div><div class="muted">${k.price_min !== null && k.price_min !== k.price_max ? `за ${k.days} дней от ${fmt(k.price_min, 2)} до ${fmt(k.price_max, 2)}` : `за ${k.days} дней не менялась`}. Выручка ${money(k.revenue)}</div>
        <a class="btn primary wide" href="#scenario?product=${pid}" style="margin-top:16px">Проверить другую цену${ic("arrow")}</a></section></div>
    ${d.class ? `<section class="block s12 row mid" style="gap:16px">${clsTag(d.class.code)}<div style="flex:1;min-width:240px"><b style="font-weight:600">${esc(d.class.advice)}</b><div class="small muted">${fmt(d.class.share, 1)} % выручки за ${d.class.days >= 360 ? "год" : `${d.class.days} дней`}, недельные продажи колеблются на ${fmt(d.class.cv)} %${d.effects.ok && promoKnown() ? `. Акции в этой категории меняют спрос на ${pct0(d.effects.promo_pct)}` : ""}</div></div></section>` : ""}
    <section class="block s6"><div class="card-head"><h3>Продажи по неделям, шт</h3>${legend([K.fact, "обычная неделя"], [PASTEL_PROMO(), promoKnown() ? "была акция" : "была скидка"])}</div><div class="chart xs" id="ch-pw"></div></section>
    <section class="block s6"><div class="card-head"><h3>Средняя цена по неделям, ${cur()}</h3></div><div class="chart xs" id="ch-pp"></div></section>
    <section class="block s7 ${peak ? "" : "hidden"}"><div class="card-head"><h3>Сезон</h3><span class="sub">${peak ? `пик: ${["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"][peak[1]]}. 100 % – обычный месяц` : ""}</span></div><div class="chart xs" id="ch-ps"></div></section>
    <section class="block ${peak ? "s5" : "s12"}"><div class="card-head"><h3>Дни недели</h3><span class="sub">100 % – обычный день</span></div><div class="chart xs" id="ch-pd"></div></section>
    <section class="block s12 ${oneStore() ? "hidden" : ""}"><div class="card-head"><h3>По магазинам</h3><span class="sub">за ${k.days} дней</span></div><div class="table-wrap"><table><thead><tr><th>Магазин</th><th>Продажи по неделям</th><th class="num">Продано, шт</th><th class="num">Выручка, ${cur()}</th><th class="num">Остаток</th><th class="num">Хватит</th></tr></thead><tbody>
      ${d.stores.map((s) => `<tr class="clickable ${s.store_id === sid ? "sel" : ""}" data-s="${s.store_id}"><td><div class="row mid" style="gap:12px;flex-wrap:nowrap">${typeBadge(s.store_type, s.store_type_name)}<div><b>${storeLabel(s.store_id, s.store)}</b><div class="small muted">${esc(s.store_type_name.toLowerCase())}</div></div></div></td><td>${svgSpark(s.weekly)}</td><td class="num">${fmt(s.units)}</td><td class="num">${fmt(s.revenue)}</td><td class="num">${fmt(s.stock)}</td>
        <td class="num"><b class="${s.days_left !== null && s.days_left < (s.lead || 2) + 7 ? "bad" : ""}">${s.days_left === null ? "–" : daysText(s.stock, s.days_left)}</b></td></tr>`).join("")}</tbody></table></div></section></div>`;
  $$("#p-body tr[data-s]").forEach((tr) => tr.onclick = () => openProduct(pid, +tr.dataset.s === sid ? null : tr.dataset.s));
  forecastChart($("#ch-p"), { hist: d.history, dates: d.forecast.dates, pred: d.forecast.pred, bands: d.forecast.pred.length ? [[d.forecast.lower, d.forecast.upper, "80 %", .2]] : [] });
  const weekAxis = { type: "category", data: W.dates, axisLabel: { formatter: (v) => new Date(v).toLocaleDateString("ru-RU", { month: "short", year: "2-digit" }), hideOverlap: true, interval: Math.max(1, Math.ceil(W.dates.length / 9)) } };
  chart($("#ch-pw"), { tooltip: { trigger: "axis", axisPointer: { type: "none" }, formatter: (x) => `${fday(x[0].axisValue)} – ${fday(addDays(x[0].axisValue, 6))}${W.promo[x[0].dataIndex] ? (promoKnown() ? ", акция" : ", скидка") : ""}<br><b>${fmt(x[0].value)} шт</b>` }, grid: { left: 4, right: 22, top: 10, bottom: 4, containLabel: true }, xAxis: weekAxis, yAxis: { type: "value", splitNumber: 3 },
    series: [{ type: "bar", barWidth: "72%", data: W.quantity.map((v, i) => ({ value: v, itemStyle: { color: W.promo[i] ? PASTEL_PROMO() : K.fact, borderRadius: 3 } })) }] });
  chart($("#ch-pp"), { tooltip: { trigger: "axis", formatter: (x) => `${fday(x[0].axisValue)} – ${fday(addDays(x[0].axisValue, 6))}<br><b>${fmt(x[0].value, 2)} ${cur()}</b>` }, grid: { left: 4, right: 26, top: 10, bottom: 4, containLabel: true }, xAxis: { ...weekAxis, boundaryGap: false }, yAxis: { type: "value", splitNumber: 3, scale: true, axisLabel: { formatter: (v) => fmt(v, 2) } },
    series: [{ type: "line", step: "middle", showSymbol: false, data: W.price, itemStyle: { color: K.fact }, lineStyle: { color: K.fact, width: 2.4 } }] });
  const idx = (el, names, vals, top) => chart(el, { tooltip: { trigger: "item", formatter: (x) => `${x.name}: <b>${fmt(x.value)} %</b>` }, grid: { left: 0, right: 0, top: 24, bottom: 26, containLabel: false }, xAxis: { type: "category", data: names, axisLine: { show: false } }, yAxis: { type: "value", show: false, max: Math.max(...vals.filter((v) => v !== null), 100) * 1.05 },
    series: [{ type: "bar", barWidth: "68%", data: vals.map((v, i) => ({ value: v, itemStyle: { color: i === top ? K.fact : K.ramp[theme() === "dark" ? 3 : 2], borderRadius: 11 } })), label: { show: true, position: "top", color: K.text2, formatter: (x) => x.value === null || x.value === undefined ? "" : fmt(x.value) } }] });
  if (peak) idx($("#ch-ps"), months, d.season, peak[1]);
  idx($("#ch-pd"), days, d.weekday, best);
};
// В наборах интернет-магазинов нет отметки об акциях: скидкой считается цена заметно ниже обычной
const promoKnown = () => state.cache.dataset?.promo_known !== false;
const PASTEL_PROMO = () => pal()[3];

// ------------------------------------------------------------------ быстрый поиск (Ctrl+K)
const Palette = {
  items: [], at: 0,
  async open() {
    if (!state.user || !can(...VIEWERS)) return;
    closePopovers();
    $("#palette").classList.remove("hidden"); $("#palette-q").value = ""; $("#palette-q").focus();
    this.show();
    try { await lookups(); this.show(); } catch (_) { /* справочники подгрузятся при следующем открытии */ }
  },
  close() { $("#palette").classList.add("hidden"); },
  // «ё» и «е», а также раскладка и регистр не должны мешать поиску
  norm: (s) => String(s || "").toLowerCase().replace(/ё/g, "е"),
  find(text) {
    const words = this.norm(text).split(/\s+/).filter(Boolean), c = state.cache;
    const score = (...f) => { const hay = f.map(this.norm); let s = 0; for (const w of words) { const i = Math.max(...hay.map((h, n) => h === w ? 5 : h.startsWith(w) ? 4 - n * .1 : h.split(/[\s-]+/).some((x) => x.startsWith(w)) ? 3 : h.includes(w) ? 1 : 0)); if (!i) return 0; s += i; } return s || 1; };
    const pick = (list, n) => list.map((x) => ({ ...x, s: score(...x.f) })).filter((x) => x.s > 0).sort((a, b) => b.s - a.s).slice(0, n);
    const pages = myPages().filter((p) => !p.hidden || p.id === "profile").map((p) => ({ group: "Разделы", icon: p.icon, title: p.title, f: [p.title], go: `#${p.id}` }));
    const sectors = state.sectors.map((s) => ({ group: "Направления", icon: s.icon, title: s.name, note: s.code === state.sector ? "сейчас открыто" : "", f: [s.name], sector: s.code }));
    const products = (c.products || []).map((p) => ({ group: "Товары", icon: "tag", title: p.name, note: p.sku, f: [p.name, p.sku], go: `#product/${p.id}` }));
    const stores = (c.stores || []).map((s) => ({ group: "Магазины", icon: "store", title: s.name, note: `${s.code} · ${s.store_type_name || ""}`, f: [s.name, s.code, s.store_type_name], go: `#dashboard?store=${s.id}` }));
    return words.length ? [...pick(products, 7), ...pick(stores, 5), ...pick(sectors, 4), ...pick(pages, 4)] : [...sectors, ...pages.slice(0, 8), ...products.slice(0, 5)];
  },
  show() {
    this.items = this.find($("#palette-q").value); this.at = 0;
    let g = "";
    $("#palette-list").innerHTML = this.items.length ? this.items.map((x, i) => `${x.group !== g ? `<div class="g">${g = x.group}</div>` : ""}<button type="button" data-i="${i}" class="${i ? "" : "on"}"><span class="ico">${ic(x.icon)}</span>${esc(x.title)}<span class="m">${esc(x.note || "")}</span></button>`).join("") : empty("Ничего не нашлось", "search");
    $$("#palette-list button").forEach((b) => { b.onclick = () => this.go(+b.dataset.i); b.onmousemove = () => this.mark(+b.dataset.i); });
  },
  mark(i) { if (!this.items.length || i === this.at) return; this.at = (i + this.items.length) % this.items.length; $$("#palette-list button").forEach((b, n) => { b.classList.toggle("on", n === this.at); if (n === this.at) b.scrollIntoView({ block: "nearest" }); }); },
  go(i) { const x = this.items[i]; if (!x) return; this.close(); if (x.sector) return setSector(x.sector); if (location.hash === x.go) route(); else location.hash = x.go; },
};
$("#search-btn").addEventListener("click", (e) => { e.stopPropagation(); Palette.open(); });
$("#palette-q").addEventListener("input", () => Palette.show());
$("#palette").addEventListener("mousedown", (e) => { if (e.target.id === "palette") Palette.close(); });
document.addEventListener("keydown", (e) => {
  const open = !$("#palette").classList.contains("hidden");
  if ((e.ctrlKey || e.metaKey) && e.code === "KeyK") { e.preventDefault(); if (open) Palette.close(); else Palette.open(); return; }   // e.code: работает и в русской раскладке
  if (!open) return;
  if (e.key === "Escape") Palette.close();
  else if (e.key === "ArrowDown") { e.preventDefault(); Palette.mark(Palette.at + 1); }
  else if (e.key === "ArrowUp") { e.preventDefault(); Palette.mark(Palette.at - 1); }
  else if (e.key === "Enter") { e.preventDefault(); Palette.go(Palette.at); }
});
