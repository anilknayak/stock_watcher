"use strict";

const $ = (selector) => document.querySelector(selector);

// All text goes through textContent, so headlines and names can never inject markup.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, props);
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

let currentUser = null;  // set when the deployed app requires Google sign-in

async function api(path, options = {}) {
  const headers = options.body ? { "Content-Type": "application/json" } : {};
  if (currentUser) headers.Authorization = `Bearer ${await currentUser.getIdToken()}`;
  const response = await fetch("/api" + path, { ...options, headers });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Request failed");
  }
  return data;
}

let toastTimer;
function toast(message) {
  $("#toast").textContent = message;
  $("#toast").classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $("#toast").classList.remove("show"), 3500);
}

const pct = (v) => v === null || v === undefined
  ? el("span", { className: "muted", textContent: "—" })
  : el("span", { className: v >= 0 ? "up" : "down", textContent: `${v >= 0 ? "+" : ""}${v.toFixed(2)}%` });
const money = (v) => (v === null || v === undefined ? "—" : v.toFixed(2));
const face = (label) => ({ positive: "😊", negative: "😟", neutral: "😐" })[label];
const headlineLink = (item) => el("a", {
  href: item.link, target: "_blank", rel: "noopener noreferrer", textContent: item.title,
});

function table(headers, rows) {
  return el("div", { className: "table-wrap" }, el("table", {},
    el("thead", {}, el("tr", {}, ...headers.map(([text, num]) =>
      el("th", { textContent: text, className: num ? "num" : "" })))),
    el("tbody", {}, ...rows)));
}
const td = (content, num) => el("td", { className: num ? "num" : "" }, content);

function openAnalysis(id) {
  state.selected = id;
  location.hash = "analyse";
}

const state = { companies: [], selected: null };

async function loadCompanies() {
  state.companies = await api("/companies");
}

// ---------- Entry ----------

async function addCompany(body, button) {
  if (button) button.disabled = true;
  try {
    const company = await api("/companies", { method: "POST", body: JSON.stringify(body) });
    toast(`Added ${company.name} (${company.sector})`);
    await loadCompanies();
    renderStocks();
  } catch (error) {
    toast(error.message);
    if (button) button.disabled = false;
  }
}

$("#search-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = $("#search-input").value.trim();
  const box = $("#search-results");
  box.replaceChildren(el("p", { className: "muted", textContent: "Searching…" }));
  let results = [];
  let failure = null;
  try {
    results = await api(`/search?q=${encodeURIComponent(query)}`);
  } catch (error) {
    failure = error.message;
  }
  const rows = results.map((r) => {
    const button = el("button", { textContent: "Add" });
    button.onclick = () => addCompany({ symbol: r.symbol }, button);
    return el("tr", {}, td(el("strong", { textContent: r.symbol })), td(r.name),
      td(r.sector || "—"), td(r.exchange), td(button));
  });
  const privateButton = el("button", { className: "ghost", textContent: `Add “${query}” as a private company (not listed on a stock exchange)` });
  privateButton.onclick = () => addCompany({ name: query }, privateButton);
  box.replaceChildren(
    failure ? el("p", { className: "down", textContent: failure })
      : rows.length ? table([["Ticker"], ["Company"], ["Sector"], ["Exchange"], [""]], rows)
        : el("p", { className: "muted", textContent: "No listed company matched." }),
    privateButton);
});

function renderStocks() {
  const rows = state.companies.map((c) => {
    const remove = el("button", { className: "ghost", textContent: "Remove" });
    remove.onclick = async (event) => {
      event.stopPropagation();
      if (!confirm(`Remove ${c.name} from your list?`)) return;
      await api(`/companies/${c.id}`, { method: "DELETE" });
      await loadCompanies();
      renderStocks();
    };
    const row = el("tr", { className: "clickable", title: "Open analysis" },
      td(el("strong", { textContent: c.symbol || "Private" })), td(c.name), td(c.sector),
      td(c.industry || "—"), td(money(c.price), true), td(pct(c.day_change), true),
      td(pct(c.month_change), true), td(pct(c.year_change), true), td(remove));
    row.onclick = () => openAnalysis(c.id);
    return row;
  });
  $("#stock-table").replaceChildren(rows.length
    ? table([["Ticker"], ["Company"], ["Sector"], ["Industry"], ["Price", true], ["1 day", true], ["1 month", true], ["1 year", true], [""]], rows)
    : el("p", { className: "muted", textContent: "No stocks yet. Search above to add your first one." }));
}

// ---------- Sectors ----------

let dialogSector = null;
let dialogPeriod = "1y";
let leaderRequest = 0;

function renderSectors() {
  const groups = Map.groupBy
    ? Map.groupBy(state.companies, (c) => c.sector)
    : state.companies.reduce((m, c) => m.set(c.sector, [...(m.get(c.sector) || []), c]), new Map());
  const cards = [...groups].sort(([a], [b]) => a.localeCompare(b)).map(([sector, list]) => {
    const known = [...$("#sector-select").options].some((o) => o.value === sector);
    const search = el("button", { className: "ghost", textContent: "🔍 Top performers", hidden: !known });
    search.onclick = () => openSectorDialog(sector);
    const changes = list.map((c) => c.year_change).filter((v) => v !== null);
    const average = changes.length ? changes.reduce((a, b) => a + b, 0) / changes.length : null;
    const rows = [...list].sort((a, b) => (b.year_change ?? -Infinity) - (a.year_change ?? -Infinity)).map((c) => {
      const row = el("tr", { className: "clickable" }, td(el("strong", { textContent: c.symbol || "Private" })),
        td(c.name), td(money(c.price), true), td(pct(c.month_change), true), td(pct(c.year_change), true));
      row.onclick = () => openAnalysis(c.id);
      return row;
    });
    return el("div", { className: "card" },
      el("div", { className: "row between wrap" },
        el("h2", {}, `${sector} (${list.length}) · avg 1 year `, pct(average)), search),
      table([["Ticker"], ["Company"], ["Price", true], ["1 month", true], ["1 year", true]], rows));
  });
  $("#sector-groups").replaceChildren(...(cards.length ? cards
    : [el("p", { className: "muted", textContent: "Your list is empty. Search a sector above to get suggestions." })]));
}

function openSectorDialog(sector) {
  dialogSector = sector;
  $("#dialog-title").textContent = `High performers · ${sector}`;
  if (!$("#sector-dialog").open) $("#sector-dialog").showModal();
  loadLeaders();
}

async function loadLeaders() {
  const request = ++leaderRequest;
  $("#period-buttons").replaceChildren(...["1m", "3m", "6m", "1y"].map((p) => {
    const button = el("button", { className: "chip" + (p === dialogPeriod ? " on" : ""), textContent: p });
    button.onclick = () => { dialogPeriod = p; loadLeaders(); };
    return button;
  }));
  $("#add-selected").disabled = true;
  $("#leader-list").replaceChildren(el("p", { className: "muted", textContent: "Ranking the sector… the first search can take up to a minute." }));
  let leaders;
  try {
    leaders = await api(`/sectors/leaders?sector=${encodeURIComponent(dialogSector)}&period=${dialogPeriod}`);
  } catch (error) {
    if (request === leaderRequest) $("#leader-list").replaceChildren(el("p", { className: "down", textContent: error.message }));
    return;
  }
  if (request !== leaderRequest) return;
  const rows = leaders.map((c) => {
    const box = el("input", { type: "checkbox", value: c.symbol, disabled: c.in_list, checked: c.in_list, ariaLabel: `Select ${c.symbol}` });
    box.onchange = () => {
      $("#add-selected").disabled = !document.querySelector("#leader-list input:checked:not(:disabled)");
    };
    return el("tr", {}, td(box), td(el("strong", { textContent: c.symbol })),
      td(c.in_list ? `${c.name} (in your list)` : c.name),
      td(c.market_cap ? `$${(c.market_cap / 1e9).toFixed(1)}B` : "—", true),
      td(money(c.price), true), td(pct(c.change), true));
  });
  $("#leader-list").replaceChildren(rows.length
    ? table([[""], ["Ticker"], ["Company"], ["Market cap", true], ["Price", true], [dialogPeriod, true]], rows)
    : el("p", { className: "muted", textContent: "No results." }));
}

$("#sector-search").onclick = () => openSectorDialog($("#sector-select").value);
$("#dialog-close").onclick = () => $("#sector-dialog").close();
$("#add-selected").onclick = async () => {
  const symbols = [...document.querySelectorAll("#leader-list input:checked:not(:disabled)")].map((b) => b.value);
  $("#add-selected").disabled = true;
  const failed = [];
  for (const symbol of symbols) {
    try {
      await api("/companies", { method: "POST", body: JSON.stringify({ symbol }) });
    } catch {
      failed.push(symbol);
    }
  }
  $("#sector-dialog").close();
  await loadCompanies();
  renderSectors();
  toast(failed.length ? `Could not add: ${failed.join(", ")}` : `Added ${symbols.length} stock(s)`);
};

// ---------- Analyse ----------

const charts = [];
let analysisRequest = 0;

function chartOptions() {
  const style = getComputedStyle(document.documentElement);
  const color = (name) => style.getPropertyValue(name).trim();
  return {
    autoSize: true,
    // Leave the mouse wheel to the page; drag to pan and pinch to zoom still work.
    handleScroll: { mouseWheel: false },
    handleScale: { mouseWheel: false },
    layout: { background: { color: "transparent" }, textColor: color("--muted") },
    grid: { vertLines: { color: color("--line") }, horzLines: { color: color("--line") } },
    rightPriceScale: { borderVisible: false },
    timeScale: { borderVisible: false },
  };
}

function newChart(selector) {
  const chart = LightweightCharts.createChart($(selector), chartOptions());
  charts.push(chart);
  return chart;
}

function clearAnalysis() {
  while (charts.length) charts.pop().remove();
  document.querySelectorAll(".news-markers").forEach((layer) => layer.remove());
  for (const id of ["#summary", "#pattern-list", "#event-detail", "#event-list", "#news-counts", "#news-list", "#dependency-table"]) {
    $(id).replaceChildren();
  }
  $("#dependency-chart").hidden = true;
}

let lineSeries = null;

function drawPrices(data) {
  const stat = (name, value) => el("span", { className: "chip" }, `${name} `, value);
  const last = data.candles.at(-1);
  $("#summary").replaceChildren(
    stat("Sector", data.company.sector),
    ...(last ? [
      stat("Last", `${money(last.close)} ${data.company.currency}`),
      ...Object.entries(data.changes).map(([p, v]) => stat(p, pct(v))),
      stat("RSI 14", data.rsi === null ? "—" : String(data.rsi)),
    ] : []));
  $("#price-section").hidden = !last;
  if (!last) return;

  const candles = newChart("#candle-chart");
  const series = candles.addCandlestickSeries();
  series.setData(data.candles);
  for (const [points, color] of [[data.sma20, "#e69f00"], [data.sma50, "#8e6fd8"]]) {
    candles.addLineSeries({ color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false }).setData(points);
  }
  const volume = candles.addHistogramSeries({ priceScaleId: "", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
  volume.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
  volume.setData(data.candles.map((c) => ({ time: c.time, value: c.volume, color: c.close >= c.open ? "#26a69a66" : "#ef535066" })));
  const recent = data.patterns.slice(-12);
  series.setMarkers(recent.map((p) => ({
    time: p.time,
    position: p.bias === "bearish" ? "aboveBar" : "belowBar",
    shape: p.bias === "bearish" ? "arrowDown" : p.bias === "bullish" ? "arrowUp" : "circle",
    color: p.bias === "bearish" ? "#ef5350" : p.bias === "bullish" ? "#26a69a" : "#888",
  })));
  $("#pattern-list").replaceChildren(...[...recent].reverse().map((p) =>
    el("span", { className: "chip", textContent: `${p.time} · ${p.name} (${p.bias})` })));
  candles.timeScale().fitContent();

  const line = newChart("#line-chart");
  lineSeries = line.addLineSeries({ color: "#4c7dff", lineWidth: 2 });
  lineSeries.setData(data.candles.map((c) => ({ time: c.time, value: c.close })));
  for (const key of ["low", "mid", "high"]) {
    if (!data.projection.length) break;
    line.addLineSeries({ color: key === "mid" ? "#4c7dff" : "#8892a6", lineStyle: LightweightCharts.LineStyle.Dashed, lineWidth: 1, priceLineVisible: false })
      .setData([{ time: last.time, value: last.close }, ...data.projection.map((p) => ({ time: p.time, value: p[key] }))]);
  }
  line.timeScale().fitContent();
}

function showEvent(event) {
  $("#event-detail").replaceChildren(
    el("strong", {}, `${event.time} · price `, pct(event.move),
      ` · news mood ${event.sentiment > 0 ? "positive" : "negative"} (${event.sentiment})`),
    el("div", { className: "muted small", textContent: event.agrees ? "News and price moved the same way." : "Price moved against the news mood, so something else was probably driving it." }),
    el("ul", { className: "headlines" }, ...event.headlines.map((h) =>
      el("li", {}, `${face(h.label)} `, headlineLink(h), el("span", { className: "muted small", textContent: ` ${h.source}` })))));
}

function drawEvents(events) {
  if (!lineSeries || !charts.length) return;
  // Emoji markers: an overlay positioned from chart coordinates.
  const host = $("#line-chart");
  const chart = charts[1];
  const series = lineSeries;
  const layer = el("div", { className: "news-markers", style: "position:absolute;inset:0;pointer-events:none;z-index:3;overflow:hidden" });
  host.append(layer);
  const icons = events.map((event) => {
    const icon = el("button", {
      textContent: event.sentiment > 0 ? "😊" : "😟",
      title: `${event.time}: ${event.headlines[0].title}`,
      style: "position:absolute;transform:translate(-50%,-50%);pointer-events:auto;background:none;padding:0;font-size:17px",
    });
    icon.onclick = () => showEvent(event);
    layer.append(icon);
    return { event, icon };
  });
  const close = new Map();
  for (const point of series.data()) close.set(point.time, point.value);
  let last = "";
  const place = () => {
    if (!layer.isConnected) return;
    const positions = icons.map(({ event }) => [
      chart.timeScale().timeToCoordinate(event.time), series.priceToCoordinate(close.get(event.time))]);
    const signature = JSON.stringify(positions) + host.clientWidth;
    if (signature !== last) {
      last = signature;
      const width = chart.timeScale().width();
      icons.forEach(({ event, icon }, i) => {
        const [x, y] = positions[i];
        const visible = x !== null && y !== null && x >= 0 && x <= width;
        icon.style.display = visible ? "" : "none";
        if (visible) {
          icon.style.left = `${x}px`;
          icon.style.top = `${y + (event.move >= 0 ? -16 : 16)}px`;
        }
      });
    }
    requestAnimationFrame(place);
  };
  place();

  const rows = [...events].reverse().map((event) => {
    const row = el("tr", { className: "clickable" },
      td(event.sentiment > 0 ? "😊" : "😟"), td(event.time), td(pct(event.move), true), td(event.headlines[0].title));
    row.onclick = () => showEvent(event);
    return row;
  });
  $("#event-list").replaceChildren(rows.length
    ? table([[""], ["Date"], ["Move", true], ["Top headline"]], rows)
    : el("p", { className: "muted", textContent: "No days with both a notable move and clearly positive or negative news." }));
}

function drawNews(data) {
  $("#news-counts").replaceChildren(...Object.entries(data.counts).map(([label, n]) =>
    el("span", { className: "chip", textContent: `${face(label)} ${n} ${label}` })));
  $("#news-list").replaceChildren(data.items.length
    ? table([[""], ["Date"], ["Headline"], ["Score", true]], data.items.map((i) =>
      el("tr", {}, td(face(i.label)), td(i.published.slice(0, 10)),
        td(el("span", {}, headlineLink(i), el("span", { className: "muted small", textContent: ` ${i.source}` }))),
        td(i.score.toFixed(2), true))))
    : el("p", { className: "muted", textContent: "No headlines found." }));
}

const COLORS = ["#e6550d", "#31a354", "#756bb1", "#d6409f", "#0e9aa7", "#b8860b", "#8c564b", "#6b8e23", "#dc143c", "#4682b4", "#9acd32", "#ff8c00"];

const rebase = (series) => series.map((p) => ({ time: p.time, value: (p.close / series[0].close) * 100 }));

function drawDependencies(data, company) {
  const links = data.links;
  if (!links.length) {
    $("#dependency-table").replaceChildren(el("p", { className: "muted", textContent: "No dependency links yet. Add the first one below." }));
    return;
  }
  $("#dependency-chart").hidden = false;
  const chart = newChart("#dependency-chart");
  const lines = new Map();
  const draw = (key, points, options) => {
    const series = chart.addLineSeries({ lineWidth: 2, priceLineVisible: false, ...options });
    series.setData(rebase(points));
    lines.set(key, series);
  };
  if (data.parent.length) draw("parent", data.parent, { color: "#4c7dff", lineWidth: 3, title: company.symbol });
  const shown = new Set([...links].filter((l) => l.series.length)
    .sort((a, b) => (b.change_1y ?? -Infinity) - (a.change_1y ?? -Infinity)).slice(0, 4).map((l) => l.symbol));
  const color = new Map(links.map((l, i) => [l.symbol, COLORS[i % COLORS.length]]));
  const toggle = (link, on) => {
    if (on && !lines.has(link.symbol) && link.series.length) {
      draw(link.symbol, link.series, { color: color.get(link.symbol), title: link.symbol });
    } else if (!on && lines.has(link.symbol)) {
      chart.removeSeries(lines.get(link.symbol));
      lines.delete(link.symbol);
    }
    chart.timeScale().fitContent();
  };
  const rows = links.map((l) => {
    const box = el("input", { type: "checkbox", checked: shown.has(l.symbol), disabled: !l.series.length, ariaLabel: `Chart ${l.symbol}` });
    box.style.accentColor = color.get(l.symbol);
    box.onchange = () => toggle(l, box.checked);
    const remove = el("button", { className: "ghost", textContent: "✕", title: "Remove link" });
    remove.onclick = async () => {
      if (!confirm(`Remove the link to ${l.name}?`)) return;
      await api(`/dependencies/${l.id}`, { method: "DELETE" });
      loadAnalysis();
    };
    toggle(l, box.checked);
    return el("tr", {}, td(box),
      td(el("span", {}, el("strong", { textContent: l.symbol }), el("div", { className: "muted small", textContent: l.name }))),
      td(el("span", {}, l.category, el("div", { className: "muted small", textContent: l.relationship }))),
      td(pct(l.change_1m), true), td(pct(l.change_3m), true), td(pct(l.change_1y), true),
      td(l.correlation === null ? "—" : l.correlation.toFixed(2), true),
      td(pct(l.on_good_news), true), td(pct(l.on_bad_news), true), td(remove));
  });
  chart.timeScale().fitContent();
  $("#dependency-table").replaceChildren(
    el("p", { className: "legend", textContent: `Chart is rebased to 100 one year ago. “Correlation” compares daily moves with ${company.symbol || "a listed parent (not available for private companies)"}. “Good/bad news days” is the stock's average move on days when ${company.name} news was positive or negative (needs at least 8 days). Neither one proves cause.` }),
    table([["Chart"], ["Stock"], ["Depends on it for"], ["1m", true], ["3m", true], ["1y", true], ["Correlation", true], ["Good news days", true], ["Bad news days", true], [""]], rows));
}

async function loadAnalysis() {
  const request = ++analysisRequest;
  clearAnalysis();
  lineSeries = null;
  const select = $("#company-select");
  select.replaceChildren(...state.companies.map((c) =>
    el("option", { value: c.id, textContent: c.symbol ? `${c.symbol} — ${c.name}` : `${c.name} (private)` })));
  const company = state.companies.find((c) => c.id === state.selected) || state.companies[0];
  $("#price-section").hidden = true;
  if (!company) {
    $("#analysis-status").textContent = "Add a company on the Entry page first.";
    return;
  }
  state.selected = company.id;
  select.value = company.id;

  const status = $("#analysis-status");
  status.textContent = company.symbol ? "Loading prices…" : "Private company: no share price, showing news and dependent companies.";
  const current = () => request === analysisRequest;
  const fail = (selector) => (error) => {
    if (current()) $(selector).replaceChildren(el("p", { className: "down", textContent: error.message }));
  };

  try {
    const data = await api(`/companies/${company.id}/analysis`);
    if (!current()) return;
    drawPrices(data);
    if (company.symbol) status.textContent = data.candles.length ? "" : "No price history available for this ticker.";
  } catch (error) {
    if (!current()) return;
    status.textContent = error.message;
  }

  $("#news-list").replaceChildren(el("p", { className: "muted", textContent: "Reading a year of headlines…" }));
  $("#dependency-table").replaceChildren(el("p", { className: "muted", textContent: "Loading dependent companies…" }));
  try {
    const data = await api(`/companies/${company.id}/news`);
    if (!current()) return;
    drawNews(data);
    drawEvents(data.events);
  } catch (error) {
    fail("#news-list")(error);
  }
  try {
    const data = await api(`/companies/${company.id}/dependencies`);
    if (current()) drawDependencies(data, company);
  } catch (error) {
    fail("#dependency-table")(error);
  }
}

$("#company-select").onchange = (event) => {
  state.selected = event.target.value;
  loadAnalysis();
};

$("#dependency-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.selected) return toast("Add a company first");
  const form = event.target;
  try {
    await api(`/companies/${state.selected}/dependencies`, {
      method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form))),
    });
    form.reset();
    loadAnalysis();
  } catch (error) {
    toast(error.message);
  }
});

// ---------- Navigation ----------

async function route() {
  const view = ["entry", "sectors", "analyse"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "entry";
  document.querySelectorAll("main > section").forEach((s) => s.classList.toggle("active", s.id === view));
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === view));
  if (view !== "analyse") {
    analysisRequest++;
    clearAnalysis();
  }
  try {
    await loadCompanies();
  } catch (error) {
    toast(error.message);
  }
  if (view === "entry") renderStocks();
  if (view === "sectors") renderSectors();
  if (view === "analyse") loadAnalysis();
}

async function start() {
  try {
    const sectors = await api("/sectors");
    $("#sector-select").replaceChildren(...sectors.map((s) => el("option", { value: s, textContent: s })));
  } catch (error) {
    // For example a Google account that is not on the allowed list.
    $("#signin-message").textContent = error.message;
    $("#signin").hidden = false;
    $("#app").hidden = true;
    return;
  }
  $("#signin").hidden = true;
  $("#app").hidden = false;
  window.addEventListener("hashchange", route);
  route();
}

async function setUpSignIn() {
  const sdk = "https://www.gstatic.com/firebasejs/12.6.0";
  const [{ initializeApp }, auth] = await Promise.all([
    import(`${sdk}/firebase-app.js`), import(`${sdk}/firebase-auth.js`),
  ]);
  // Served automatically by Firebase Hosting for this project.
  const settings = await (await fetch("/__/firebase/init.json")).json();
  const session = auth.getAuth(initializeApp(settings));
  $("#signin-button").onclick = () => auth.signInWithPopup(session, new auth.GoogleAuthProvider())
    .catch((error) => { $("#signin-message").textContent = error.message; });
  $("#signout").onclick = async () => {
    await auth.signOut(session);
    location.reload();
  };
  let started = false;
  auth.onAuthStateChanged(session, (user) => {
    currentUser = user;
    $("#signout").hidden = !user;
    $("#signin-button").hidden = Boolean(user);
    if (user && !started) {
      started = true;
      start();
    } else if (!user) {
      $("#signin").hidden = false;
      $("#app").hidden = true;
    }
  });
}

(async () => {
  try {
    const config = await api("/config");
    $("#version").textContent = /^\d/.test(config.version) ? `v${config.version}` : config.version;
    if (config.auth) await setUpSignIn();
    else await start();
  } catch (error) {
    $("#signin-message").textContent = `Could not start the app: ${error.message}`;
    $("#signin").hidden = false;
    $("#signin-button").hidden = true;
  }
})();
