const SDK = "https://www.gstatic.com/firebasejs/12.6.0";
const SECTORS = [
  "Technology", "Communication Services", "Consumer Cyclical", "Consumer Defensive", "Energy",
  "Utilities", "Financial Services", "Healthcare", "Industrials", "Basic Materials", "Real Estate",
];
const LOCAL = ["localhost", "127.0.0.1"].includes(location.hostname);
const TICKER = /^[A-Z0-9^][A-Z0-9.\-=]{0,19}$/;

let fs = null;  // the Firestore SDK
let database = null;

// ---------- Data ----------

const ref = (...path) => fs.doc(database, ...path);
const readAll = async (name) =>
  (await fs.getDocs(fs.collection(database, name))).docs.map((d) => ({ ...d.data(), id: d.id }));

// Results saved by the refresh job: one JSON string per document.
async function readResult(collection, id) {
  const snapshot = await fs.getDoc(ref(collection, id));
  return snapshot.exists() ? JSON.parse(snapshot.data().json) : null;
}

const WAITING = "Waiting for the next data refresh. New additions get data when the refresh job next runs.";

const $ = (selector) => document.querySelector(selector);

// All text goes through textContent, so headlines and names can never inject markup.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, props);
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
  return node;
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
  const companies = await readAll("companies");
  await Promise.all(companies.map(async (c) => {
    const data = await readResult("analysis", c.id);
    c.price = data?.candles.at(-1)?.close ?? null;
    c.day_change = data?.day_change ?? null;
    c.month_change = data?.changes["1m"] ?? null;
    c.year_change = data?.changes["1y"] ?? null;
  }));
  state.companies = companies.sort((a, b) => a.name.localeCompare(b.name));
}

// ---------- Entry ----------

const companyId = (key) => encodeURIComponent(key).replaceAll(".", "%2E");

async function createCompany({ symbol = null, name, sector }) {
  const key = symbol || name.toUpperCase();
  const target = ref("companies", companyId(key));
  if ((await fs.getDoc(target)).exists()) throw new Error(`${name} is already in your list`);
  await fs.setDoc(target, {
    key, symbol, name, sector, industry: "", exchange: "", currency: "", is_private: symbol ? 0 : 1,
  });
}

async function addCompany(company, button) {
  if (button) button.disabled = true;
  try {
    await createCompany(company);
    toast(`Added ${company.name}`);
    await loadCompanies();
    renderStocks();
  } catch (error) {
    toast(error.message);
    if (button) button.disabled = false;
  }
}

let directory = null;

$("#search-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = $("#search-input").value.trim();
  const box = $("#search-results");
  directory ??= await readResult("meta", "directory");
  const needle = query.toLowerCase();
  const symbol = query.toUpperCase();
  const results = (directory || [])
    .filter((c) => c.symbol.toLowerCase() === needle || c.name.toLowerCase().includes(needle))
    .sort((a, b) => (b.symbol === symbol) - (a.symbol === symbol))
    .slice(0, 10);
  const rows = results.map((r) => {
    const button = el("button", { textContent: "Add" });
    button.onclick = () => addCompany(r, button);
    return el("tr", {}, td(el("strong", { textContent: r.symbol })), td(r.name), td(r.sector), td(button));
  });
  const extra = [];
  if (TICKER.test(symbol) && !results.some((r) => r.symbol === symbol)) {
    const button = el("button", { className: "ghost", textContent: `Add “${symbol}” as a ticker (details arrive with the next refresh)` });
    button.onclick = () => addCompany({ symbol, name: symbol, sector: "Pending" }, button);
    extra.push(button);
  }
  const privateButton = el("button", { className: "ghost", textContent: `Add “${query}” as a private company (not listed on a stock exchange)` });
  privateButton.onclick = () => addCompany({ name: query, sector: "Private" }, privateButton);
  box.replaceChildren(
    rows.length ? table([["Ticker"], ["Company"], ["Sector"], [""]], rows)
      : el("p", { className: "muted", textContent: directory
        ? "Not in the list of large US companies."
        : "The company list is built by the first data refresh." }),
    ...extra, privateButton);
});

function renderStocks() {
  const rows = state.companies.map((c) => {
    const remove = el("button", { className: "ghost", textContent: "Remove" });
    remove.onclick = async (event) => {
      event.stopPropagation();
      if (!confirm(`Remove ${c.name} from your list?`)) return;
      await fs.deleteDoc(ref("companies", c.id));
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
  $("#leader-list").replaceChildren(el("p", { className: "muted", textContent: "Loading…" }));
  let leaders;
  try {
    const ranked = await readResult("sectors", dialogSector);
    if (!ranked) throw new Error("Sector rankings are built by the first data refresh of the day.");
    const owned = new Set(state.companies.map((c) => c.symbol));
    leaders = ranked[dialogPeriod].map((c) => ({ ...c, in_list: owned.has(c.symbol) }));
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
  const ranked = await readResult("sectors", dialogSector);
  $("#add-selected").disabled = true;
  const failed = [];
  for (const symbol of symbols) {
    try {
      const { name } = ranked[dialogPeriod].find((c) => c.symbol === symbol);
      await createCompany({ symbol, name, sector: dialogSector });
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
  dependencyChart = null;
  while (charts.length) charts.pop().remove();
  document.querySelectorAll(".news-markers").forEach((layer) => layer.remove());
  for (const id of ["#summary", "#pattern-list", "#event-detail", "#event-list", "#news-counts", "#news-list", "#dependency-table", "#dependency-suggestions"]) {
    $(id).replaceChildren();
  }
  $("#dependency-chart").hidden = true;
  $("#news-search").hidden = true;
}

let lineSeries = null;

function drawPrices(data) {
  const stat = (name, value) => el("span", { className: "chip" }, `${name} `, value);
  const last = data.candles.at(-1);
  $("#summary").replaceChildren(
    stat("Sector", data.company.sector),
    ...(last ? [
      stat("Last", `${money(last.close)} ${data.company.currency || ""}`),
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
  const search = $("#news-search");
  search.hidden = false;
  search.value = "";
  search.oninput = () => listNews(data.items, search.value.trim().toLowerCase());
  listNews(data.items, "");
}

function listNews(items, query) {
  const matches = items.filter((i) =>
    `${i.published.slice(0, 10)} ${i.title} ${i.source}`.toLowerCase().includes(query));
  $("#news-list").replaceChildren(matches.length
    ? table([[""], ["Date"], ["Headline"], ["Score", true]], matches.slice(0, 100).map((i) =>
      el("tr", {}, td(face(i.label)), td(i.published.slice(0, 10)),
        td(el("span", {}, headlineLink(i), el("span", { className: "muted small", textContent: ` ${i.source}` }))),
        td(i.score.toFixed(2), true))))
    : el("p", { className: "muted", textContent: "No headlines found." }),
    el("p", { className: "muted small", textContent: `Showing ${Math.min(matches.length, 100)} of ${matches.length} (${items.length} stored).` }));
}

const COLORS = ["#e6550d", "#31a354", "#756bb1", "#d6409f", "#0e9aa7", "#b8860b", "#8c564b", "#6b8e23", "#dc143c", "#4682b4", "#9acd32", "#ff8c00"];

const rebase = (series) => series.map((p) => ({ time: p.time, value: (p.close / series[0].close) * 100 }));

let dependencyChart = null;

function drawDependencies(data, company, links) {
  if (dependencyChart) {
    charts.splice(charts.indexOf(dependencyChart), 1);
    dependencyChart.remove();
    dependencyChart = null;
  }
  const stocks = data?.stocks || {};
  const monitored = [...links].sort((a, b) => a.category.localeCompare(b.category) || a.symbol.localeCompare(b.symbol));
  const owned = new Set(monitored.map((l) => l.symbol));
  const suggested = (data?.suggested || []).filter((s) => !owned.has(s.symbol));
  const color = new Map(monitored.map((l, i) => [l.symbol, COLORS[i % COLORS.length]]));
  const redraw = async () => drawDependencies(data, company,
    await readLinks(company));

  const monitor = async (suggestion, box) => {
    box.disabled = true;
    try {
      await fs.setDoc(ref("dependencies", companyId(`${company.key}|${suggestion.symbol}`)), {
        parent_key: company.key, ...suggestion, origin: "suggested",
      });
      await redraw();
    } catch (error) {
      toast(error.message);
      box.disabled = false;
    }
  };

  const picks = suggested.map((s) => {
    const box = el("input", { type: "checkbox", ariaLabel: `Monitor ${s.symbol}` });
    box.onchange = () => monitor(s, box);
    const stock = stocks[s.symbol] || {};
    return el("tr", {}, td(box),
      td(el("span", {}, el("strong", { textContent: s.symbol }), el("div", { className: "muted small", textContent: s.name }))),
      td(el("span", {}, s.category, el("div", { className: "muted small", textContent: s.relationship }))),
      td(pct(stock.change_1m), true), td(pct(stock.change_1y), true));
  });
  $("#dependency-suggestions").replaceChildren(...(picks.length ? [
    el("h3", { textContent: "Suggested: tick the ones to monitor" }),
    table([["Monitor"], ["Stock"], ["Depends on it for"], ["1m", true], ["1y", true]], picks),
  ] : []));

  const charted = monitored.filter((l) => stocks[l.symbol]?.series.length);
  $("#dependency-chart").hidden = !charted.length;
  const lines = new Map();
  const draw = (key, points, options) => {
    const series = dependencyChart.addLineSeries({ lineWidth: 2, priceLineVisible: false, ...options });
    series.setData(rebase(points));
    lines.set(key, series);
  };
  if (charted.length) {
    dependencyChart = newChart("#dependency-chart");
    if (data.parent.length) draw("parent", data.parent, { color: "#4c7dff", lineWidth: 4, title: company.symbol });
  }
  const toggle = (symbol, on) => {
    if (on && !lines.has(symbol)) {
      draw(symbol, stocks[symbol].series, { color: color.get(symbol), title: symbol });
    } else if (!on && lines.has(symbol)) {
      dependencyChart.removeSeries(lines.get(symbol));
      lines.delete(symbol);
    }
    dependencyChart.timeScale().fitContent();
  };

  const rows = monitored.map((l) => {
    const stock = stocks[l.symbol] || {};
    const ready = Boolean(stock.series?.length);
    const box = el("input", { type: "checkbox", checked: ready, disabled: !ready, ariaLabel: `Show ${l.symbol} on the chart` });
    box.style.accentColor = color.get(l.symbol);
    box.onchange = () => toggle(l.symbol, box.checked);
    if (ready) toggle(l.symbol, true);
    const remove = el("button", { className: "ghost", textContent: "✕", title: "Stop monitoring" });
    remove.onclick = async () => {
      if (!confirm(`Stop monitoring ${l.name || l.symbol}?`)) return;
      await fs.deleteDoc(ref("dependencies", l.id));
      await redraw();
    };
    return el("tr", {}, td(box),
      td(el("span", {}, el("strong", { textContent: l.symbol }), el("div", { className: "muted small", textContent: ready ? l.name : "Data after the next refresh" }))),
      td(el("span", {}, l.category, el("div", { className: "muted small", textContent: l.relationship }))),
      td(pct(stock.change_1m), true), td(pct(stock.change_3m), true), td(pct(stock.change_1y), true),
      td(stock.correlation === null || stock.correlation === undefined ? "—" : stock.correlation.toFixed(2), true),
      td(pct(stock.on_good_news), true), td(pct(stock.on_bad_news), true), td(remove));
  });
  $("#dependency-table").replaceChildren(...(rows.length ? [
    el("h3", { textContent: "Monitored" }),
    el("p", { className: "legend", textContent: `Chart is rebased to 100 one year ago${company.symbol ? `; the thick blue line is ${company.symbol}` : " (a private company has no share price line)"}. “Correlation” compares daily moves with the company. “Good/bad news days” is the stock's average move on days when ${company.name} news was positive or negative (needs at least 8 days). Neither one proves cause.` }),
    table([["Chart"], ["Stock"], ["Depends on it for"], ["1m", true], ["3m", true], ["1y", true], ["Correlation", true], ["Good news days", true], ["Bad news days", true], [""]], rows),
  ] : [el("p", { className: "muted", textContent: suggested.length
    ? "Nothing monitored yet. Tick companies below to compare them."
    : "No suggestions yet. Click Refresh data, or add a ticker below." })]));
}

const readLinks = async (company) => (await fs.getDocs(fs.query(
  fs.collection(database, "dependencies"), fs.where("parent_key", "==", company.key),
))).docs.map((d) => ({ ...d.data(), id: d.id }));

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
  status.textContent = company.symbol ? "Loading…" : "Private company: no share price, showing news and dependent companies.";
  const current = () => request === analysisRequest;
  const fail = (selector) => (error) => {
    if (current()) $(selector).replaceChildren(el("p", { className: "down", textContent: error.message }));
  };

  try {
    const data = await readResult("analysis", company.id);
    if (!current()) return;
    if (!data) {
      status.textContent = WAITING;
      return;
    }
    drawPrices({ ...data, company });
    if (company.symbol) status.textContent = data.candles.length ? "" : "No price history available for this ticker.";
  } catch (error) {
    if (current()) status.textContent = error.message;
    return;
  }

  try {
    const data = await readResult("news", company.id);
    if (!current()) return;
    if (data) {
      drawNews(data);
      drawEvents(data.events);
    }
  } catch (error) {
    fail("#news-list")(error);
  }
  try {
    const [data, links] = await Promise.all([readResult("deps", company.id), readLinks(company)]);
    if (current()) drawDependencies(data, company, links);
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
  const values = Object.fromEntries(new FormData(form));
  const symbol = values.symbol.trim().toUpperCase();
  const company = state.companies.find((c) => c.id === state.selected);
  if (!TICKER.test(symbol) || symbol === company.symbol) return toast("Enter a different, valid ticker");
  try {
    await fs.setDoc(ref("dependencies", companyId(`${company.key}|${symbol}`)), {
      parent_key: company.key, symbol, name: "", category: values.category.trim(),
      relationship: values.relationship.trim(), origin: "user",
    });
    form.reset();
    toast(`Linked ${symbol}. Its prices arrive with the next data refresh.`);
    loadAnalysis();
  } catch (error) {
    toast(error.message);
  }
});

// ---------- Refresh ----------

const WORKFLOW = "https://api.github.com/repos/anilknayak/stock_watcher/actions/workflows/refresh-data.yml/dispatches";
const TOKEN = "github-token";
let refreshTimer = null;

function refreshDone(message) {
  clearTimeout(refreshTimer);
  refreshTimer = null;
  $("#refresh").disabled = false;
  if (message) toast(message);
}

async function startRefresh() {
  if (LOCAL) return toast("Running locally: use “docker compose run --rm job”");
  const token = localStorage.getItem(TOKEN);
  if (!token) return $("#token-dialog").showModal();
  $("#refresh").disabled = true;
  try {
    const response = await fetch(WORKFLOW, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json" },
      body: JSON.stringify({ ref: "main" }),
    });
    if ([401, 403, 404].includes(response.status)) {
      localStorage.removeItem(TOKEN);
      throw new Error("GitHub refused the token. Click Refresh to enter a new one.");
    }
    if (!response.ok) throw new Error(`GitHub could not start the refresh (${response.status})`);
    toast("Refresh started. This takes a few minutes.");
    refreshTimer = setTimeout(() => refreshDone("No new data yet. Check the Actions tab on GitHub."), 15 * 60 * 1000);
  } catch (error) {
    refreshDone(error.message);
  }
}

$("#refresh").onclick = startRefresh;
$("#token-dialog").addEventListener("close", () => {
  const token = $("#token-input").value.trim();
  $("#token-input").value = "";
  if ($("#token-dialog").returnValue === "save" && token) {
    localStorage.setItem(TOKEN, token);
    startRefresh();
  }
});

// The job stamps meta/status when it finishes; redraw the open screen when that changes.
function watchRefresh() {
  let last;
  fs.onSnapshot(ref("meta", "status"), (status) => {
    const updated = status.data()?.updated?.toDate();
    $("#updated").textContent = updated ? `Data refreshed ${updated.toLocaleString()}` : "Data not refreshed yet";
    const stamp = updated?.getTime() ?? 0;
    if (last !== undefined && stamp !== last) {
      directory = null;
      refreshDone("Data updated");
      route();
    }
    last = stamp;
  });
}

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

let started = false;

async function start() {
  try {
    await loadCompanies();
  } catch (error) {
    // The database rules refuse accounts that are not on the allowed list.
    $("#signin-message").textContent = error.code === "permission-denied"
      ? "This account is not allowed to use this app." : error.message;
    $("#signin").hidden = false;
    $("#app").hidden = true;
    return;
  }
  started = true;
  $("#sector-select").replaceChildren(...SECTORS.map((s) => el("option", { value: s, textContent: s })));
  $("#signin").hidden = true;
  $("#app").hidden = false;
  window.addEventListener("hashchange", route);
  route();
  watchRefresh();
}

(async () => {
  try {
    const { version } = await (await fetch("version.json", { cache: "no-store" })).json();
    $("#version").textContent = /^\d/.test(version) ? `v${version}` : version;
    const [{ initializeApp }, auth, store] = await Promise.all(
      ["app", "auth", "firestore"].map((part) => import(`${SDK}/firebase-${part}.js`)));
    // On Firebase Hosting the project settings are served automatically.
    const settings = LOCAL
      ? { apiKey: "local", projectId: "demo-stock-watcher", authDomain: "localhost" }
      : await (await fetch("/__/firebase/init.json")).json();
    const app = initializeApp(settings);
    const session = auth.getAuth(app);
    fs = store;
    database = store.getFirestore(app);
    if (LOCAL) {
      auth.connectAuthEmulator(session, `http://${location.hostname}:9099`, { disableWarnings: true });
      store.connectFirestoreEmulator(database, location.hostname, 8080);
    }
    // Locally the emulator accepts a made-up Google account, so there is nothing to type.
    $("#signin-button").onclick = () => (LOCAL
      ? auth.signInWithCredential(session, auth.GoogleAuthProvider.credential(
        '{"sub": "local-dev", "email": "dev@example.com", "email_verified": true}'))
      : auth.signInWithPopup(session, new auth.GoogleAuthProvider())
    ).catch((error) => { $("#signin-message").textContent = error.message; });
    $("#signout").onclick = async () => {
      await auth.signOut(session);
      location.reload();
    };
    auth.onAuthStateChanged(session, (user) => {
      $("#signout").hidden = !user;
      $("#signin-button").hidden = Boolean(user);
      if (user && !started) start();
      else if (!user) {
        $("#signin").hidden = false;
        $("#app").hidden = true;
      }
    });
  } catch (error) {
    $("#signin-message").textContent = `Could not start the app: ${error.message}`;
    $("#signin").hidden = false;
    $("#signin-button").hidden = true;
  }
})();
