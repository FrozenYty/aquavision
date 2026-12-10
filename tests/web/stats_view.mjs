import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import {
  correctionsView,
  qualityView,
  siteDetail,
  siteView,
  speciesView,
  trendView,
} from "../../web/static/js/stats.js";
import {
  renderSiteHeatmap,
  renderSpeciesDonut,
  renderTotalBars,
  renderTrendLine,
} from "../../web/static/js/charts.js";

class Element {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.style = {}; this.children = []; }
  setAttribute(key, value) { this.attrs[key] = value; }
  append(...children) { this.children.push(...children); }
  replaceChildren() { this.children = []; }
}
globalThis.document = { createElementNS: (_, tag) => new Element(tag) };
const data = (basis, total, count, share) => ({ basis, total, days: 7,
  items: [{ class_code: "holothurian", count, share }] });
const reviewed = speciesView(data("reviewed", 6, 4, .6667));
const raw = speciesView(data("raw", 8, 5, .625));
assert.deepEqual([reviewed.total, raw.total], [6, 8]);
assert.match(reviewed.caption, /复核后结果/);
assert.match(raw.caption, /原始识别结果/);
const root = new Element("div");
renderSpeciesDonut(root, reviewed.rows, reviewed.total);
assert.ok(root.children[0].children.some((e) => e.textContent === "6"));
assert.ok(root.children[0].children.some((e) => e.textContent?.includes("66.7%")));
const trend = trendView({ days: 4, items: [0, 40, 50, 0].map((frames) => ({ frames })) });
assert.deepEqual(trend.rows.map((row) => row.changeText), ["—", "—", "+25.0%", "-100.0%"]);
const corrections = correctionsView({ total: 9, modified: 6, added: 2, rejected: 1 });
renderTotalBars(root, corrections.bars);
const bars = root.children[0].children.filter((e) => e.attrs["data-key"]);
assert.equal(bars.length, 3);
assert.equal(bars[0].attrs.height / bars[1].attrs.height, 3);
assert.match(qualityView({ total: 10, rejected: 2, rate: .123 }).caption, /12.3%/);
assert.ok([
  speciesView({ basis: "raw", total: 0, items: [] }),
  trendView({ items: [{ frames: 0 }] }),
  qualityView({ total: 0, rejected: 0, rate: 0 }),
  correctionsView({ total: 0, modified: 0, added: 0, rejected: 0 }),
].every((view) => view.empty));

// Count axes are whole numbers: a maximum of 1 stepped by 0.2 and printed labels
// like "0.6000000000000001". Both count charts must label with integers.
const axisLabels = (root) =>
  root.children[0].children
    .filter((element) => element.tag === "text" && element.attrs["text-anchor"] === "end")
    .map((element) => element.textContent);
renderTotalBars(root, qualityView({ total: 1, rejected: 0, rate: 0 }).bars);
let countLabels = axisLabels(root);
assert.ok(countLabels.length >= 2, `count axis drew ${countLabels.length} labels`);
assert.ok(
  countLabels.every((label) => /^\d+$/.test(label)),
  `fractional count axis: ${countLabels}`,
);

renderTrendLine(root, [
  { date: "2026-11-01", frames: 1 },
  { date: "2026-11-02", frames: 1 },
]);
countLabels = axisLabels(root);
assert.ok(
  countLabels.every((label) => /^\d+$/.test(label)),
  `fractional trend axis: ${countLabels}`,
);

// Fewer than two days cannot be drawn: the line divides by rows.length - 1, which
// was NaN for a one-day response.
const oneDay = trendView({ days: 1, items: [{ date: "2026-11-01", frames: 5 }] });
assert.equal(oneDay.empty, true);
assert.match(oneDay.emptyText, /数据不足两天，画不出趋势/);
const quietOneDay = trendView({ days: 1, items: [{ date: "2026-11-01", frames: 0 }] });
assert.equal(quietOneDay.empty, true);
assert.match(quietOneDay.emptyText, /没有采集任何帧/, "a zero-frame period keeps its no-capture message");

// Every empty state names a next step, as the other pages do.
assert.match(qualityView({ total: 0, rejected: 0, rate: 0 }).emptyText, /href="capture\.html"/);
assert.match(trendView({ days: 7, items: [] }).emptyText, /href="capture\.html"/);
assert.match(
  correctionsView({ total: 0, modified: 0, added: 0, rejected: 0 }).emptyText,
  /href="review\.html"/,
);
assert.match(
  speciesView({ basis: "reviewed", total: 0, items: [], days: 7 }).emptyText,
  /原始识别结果/,
  "the species card keeps its basis hint",
);

// The mock answers in the routers' shapes: days is echoed and applied, and cn_name
// comes from the mock's species catalog instead of repeating the class code.
globalThis.sessionStorage = { getItem: () => null, setItem() {} };
const mock = await import("../../web/static/mock/index.js");
const mockGet = async (path, query) => (await mock.handle("GET", path, { query })).data;
const mockSpecies = await mockGet("/stats/species", { days: 3 });
assert.equal(mockSpecies.days, 3);
assert.equal(
  mockSpecies.items.find((item) => item.class_code === "holothurian").cn_name,
  "海参",
);
assert.equal((await mockGet("/stats/quality", { days: 3 })).days, 3);
assert.equal((await mockGet("/stats/corrections", { days: 3 })).days, 3);
const mockTrend = await mockGet("/stats/trend", { days: 3 });
assert.equal(mockTrend.days, 3);
assert.equal(mockTrend.items.length, 3, "the trend item count follows days");

// Site distribution: the ranking is the row sum of the heat map, both are drawn in that order, and
// an empty payload is an empty state rather than a chart of nothing (FR-M5-02, AC-20).
const sitePayload = {
  basis: "reviewed",
  days: 3,
  dates: ["2026-11-04", "2026-11-05", "2026-11-06"],
  sites: [
    { point_code: "B1", count: 4, share: 0.4 },
    { point_code: "A3", count: 6, share: 0.6 },
  ],
  matrix: [
    { point_code: "A3", date: "2026-11-04", count: 2 },
    { point_code: "A3", date: "2026-11-06", count: 4 },
    { point_code: "B1", date: "2026-11-05", count: 4 },
  ],
  total: 10,
};
const sites = siteView(sitePayload);
assert.deepEqual(
  sites.rows.map((row) => [row.point_code, row.count]),
  [["A3", 6], ["B1", 4]],
);
assert.deepEqual(sites.rows[0].cells.map((cell) => cell.count), [2, 0, 4]);
assert.equal(
  sites.rows[0].cells.reduce((sum, cell) => sum + cell.count, 0),
  sites.rows[0].count,
  "a heat-map row equals its ranking total",
);
assert.equal(Math.round(sites.rows.reduce((sum, row) => sum + row.share, 0)), 1);
renderSiteHeatmap(root, sites.rows, sites.dates);
assert.equal(root.children[0].children.filter((item) => item.tag === "rect").length, 6);
const heatLabels = root.children[0].children
  .filter((item) => item.tag === "text" && item.attrs["text-anchor"] === "end")
  .map((item) => item.textContent);
assert.deepEqual(heatLabels, sites.rows.map((row) => row.point_code), "heat-map order = ranking order");
assert.match(siteDetail(sites, "A3").text, /A3.*6 框.*11\/04 2 框/);
assert.equal(siteDetail(sites, "ZZ"), null);
const emptySites = siteView({ basis: "raw", days: 3, dates: [], sites: [], matrix: [], total: 0 });
assert.equal(emptySites.empty, true);
assert.match(emptySites.emptyText, /还没有点位数据/);

// Demo mode answers the new route in the same shape, and its ranking is the matrix's row sum too.
const mockSites = await mockGet("/stats/sites", { days: 3 });
assert.equal(mockSites.days, 3);
assert.equal(mockSites.dates.length, 3);
assert.equal(
  mockSites.sites[0].count,
  Math.max(...mockSites.sites.map((site) => site.count)),
  "the demo ranking is dense-first",
);
for (const site of mockSites.sites) {
  const cells = mockSites.matrix.filter((cell) => cell.point_code === site.point_code);
  assert.equal(cells.reduce((sum, cell) => sum + cell.count, 0), site.count);
}

// The page's own empty state, executed as the page runs it: with an empty /api/stats/sites answer the
// heat-map box and the ranking table must both carry the empty state, not a blank chart (FR-M5-02).
// Only the DOM and the network are replaced; the real api.js, ui.js and stats.js run.
const timers = new Map();
let timerId = 0;
globalThis.setTimeout = (fn, ms) => { timers.set(++timerId, { fn, ms }); return timerId; };
globalThis.clearTimeout = (id) => timers.delete(id);
const storage = () => ({ getItem: () => null, setItem() {}, removeItem() {} });
globalThis.sessionStorage = storage();
globalThis.localStorage = storage();
globalThis.location = { search: "", pathname: "/templates/stats.html", href: "" };

class PageElement {
  constructor(id = "") {
    this.id = id; this.innerHTML = ""; this.textContent = ""; this.value = "reviewed";
    this.tagName = "DIV"; this.dataset = {}; this.hidden = false;
    this.children = []; this.style = {}; this.handlers = {};
  }
  addEventListener(type, handler) { this.handlers[type] = handler; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
  closest() { return null; }
  setAttribute() {}
  append(child) { this.children.push(child); }
  replaceChildren() { this.children = []; }
}
const pageElements = new Map();
const pageGet = (id) => {
  if (!pageElements.has(id)) pageElements.set(id, new PageElement(id));
  return pageElements.get(id);
};
const pageBody = new PageElement("body");
globalThis.document = {
  getElementById: pageGet,
  body: pageBody,
  createElement: () => new PageElement(),
  querySelector: () => null,
  querySelectorAll: () => [],
  addEventListener() {},
};

const emptySitesPayload = {
  basis: "reviewed", days: 7, total: 0, sites: [], matrix: [],
  dates: ["2026-11-15", "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-21"],
};
let pageRequests = 0;
globalThis.fetch = async () => {
  pageRequests += 1;
  return {
    status: 200,
    json: async () => ({ code: 0, message: "ok", data: emptySitesPayload, request_id: "req-empty" }),
  };
};

const pageHtml = readFileSync(new URL("../../web/templates/stats.html", import.meta.url), "utf8");
let pageSource = pageHtml.match(/<script type="module">([\s\S]*?)<\/script>/)[1];
const bindings = {
  document: globalThis.document,
  location: globalThis.location,
  Element: PageElement,
  URLSearchParams,
  AbortController,
  structuredClone,
  setTimeout: globalThis.setTimeout,
  clearTimeout: globalThis.clearTimeout,
  setInterval() {},
  window: { confirm: () => true },
  FormData: class { *[Symbol.iterator]() {} },
  renderShell() {},
};
const pendingLoads = [];
const pageImports = [...pageSource.matchAll(/import\s+([\s\S]*?)\s+from\s+"([^"]+)";/g)];
for (const [statement, names, url] of pageImports) {
  pageSource = pageSource.replace(statement, "");
  if (url.endsWith("layout.js")) continue;
  const module = await import(new URL(url, new URL("../../web/templates/stats.html", import.meta.url)));
  if (names.trim().startsWith("*")) {
    bindings[names.trim().split(/\s+/).at(-1)] = module;
  } else {
    for (const name of names.replace(/[{}]/g, "").split(",").map((item) => item.trim()).filter(Boolean)) {
      bindings[name] = name === "loadInto"
        ? (...args) => {
          const promise = module.loadInto(...args);
          pendingLoads.push(promise);
          return promise;
        }
        : module[name];
    }
  }
}
runInNewContext(pageSource, bindings, { filename: "stats.html" });
await Promise.all(pendingLoads);
for (let i = 0; i < 50; i += 1) await Promise.resolve();

assert.ok(pageRequests >= 5, `the statistics page must ask for five cards, got ${pageRequests}`);
assert.match(pageGet("chart-sites").innerHTML, /还没有点位数据/);
assert.match(pageGet("rank-sites").innerHTML, /还没有点位数据/);
assert.match(pageGet("cap-sites").textContent, /点位目标密度/);
assert.equal(pageGet("site-detail").hidden, true);
