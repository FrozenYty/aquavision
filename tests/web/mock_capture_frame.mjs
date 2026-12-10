// P3-36: the mock capture page draws a live frame, and the invitation only when none exists.
//
// The figure of the capture page (docs/figures/traceability/p03-capture.png) shows a running
// session: a frame from the mock with its boxes, the quality ring, the strip and the session
// row. This drives the real capture page script, the real live.js and the real mock API in
// Node - only the DOM and the clock are replaced - so the promise the page makes in its empty
// state ("click 连接摄像头 and the picture and recognition results appear frame by frame") is a
// behaviour a test can fail, not a claim in a comment.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

// ---- a browser-shaped environment ---------------------------------------------------------
const REPO = new URL("../..", import.meta.url);
const PAGE = new URL("../../web/templates/capture.html", import.meta.url);
const HTML = readFileSync(PAGE, "utf8");

// The mock is opt-in per tab and api.js reads the flag at import time: set it before importing.
const tab = new Map([["av_mock", "1"]]);
globalThis.sessionStorage = {
  getItem: (key) => tab.get(key) ?? null,
  setItem: (key, value) => tab.set(key, String(value)),
  removeItem: (key) => tab.delete(key),
};
const local = new Map();
globalThis.localStorage = {
  getItem: (key) => local.get(key) ?? null,
  setItem: (key, value) => local.set(key, String(value)),
  removeItem: (key) => local.delete(key),
};
globalThis.location = {
  protocol: "http:", host: "127.0.0.1:8000", search: "?mock=1",
  pathname: "/templates/capture.html", href: "",
};
globalThis.window = { confirm: () => true, addEventListener() {}, removeEventListener() {} };

// The mock's own network delay (150 ms) stays real so the page is exercised asynchronously;
// the page's long timers (the 5 s slow-answer hint, the rig poll) are held instead of firing.
const realSetTimeout = globalThis.setTimeout.bind(globalThis);
const heldTimers = [];
globalThis.setTimeout = (fn, ms, ...args) => {
  if (ms >= 5000) { heldTimers.push(fn); return heldTimers.length; }
  return realSetTimeout(fn, ms, ...args);
};
globalThis.clearTimeout = () => {};
const intervals = [];
let intervalId = 0;
globalThis.setInterval = (fn, ms) => { intervals.push({ fn, ms }); return ++intervalId; };
globalThis.clearInterval = () => {};

class Element {
  constructor(id = "", tagName = "DIV") {
    this.id = id;
    this.tagName = tagName;
    this.innerHTML = "";
    this.textContent = "";
    this.value = "";
    this.className = "";
    this.hidden = false;
    this.disabled = false;
    this.children = [];
    this.dataset = {};
    this.style = {};
    this.classList = { add() {}, remove() {}, toggle() {} };
  }

  get lastElementChild() { return this.children.at(-1) ?? null; }

  addEventListener() {}
  querySelector(selector) {
    if (selector === ".av-ring-value") return (this._ring ??= new Element());
    if (selector === ".av-empty") return this._empty ?? null;
    return null;
  }
  querySelectorAll() { return []; }
  closest() { return null; }
  setAttribute(name, value) { this[name] = value; }
  remove() { this.removed = true; }
  insertAdjacentHTML(_where, html) {
    (this.inserted ??= []).push(html);
    this.children.push(new Element());
  }
  append(child) { this.children.push(child); }
  focus() {}
  checkValidity() { return true; }
}

const elements = new Map();
const $ = (id) => {
  if (!elements.has(id)) elements.set(id, new Element(id));
  return elements.get(id);
};
globalThis.document = {
  getElementById: $,
  createElement: () => new Element(),
  querySelector: () => null,
  querySelectorAll: () => [],
  body: new Element("body"),
};

const wait = (ms) => new Promise((resolve) => realSetTimeout(resolve, ms));

async function until(predicate, what, timeoutMs = 5000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (predicate()) return;
    await wait(5);
  }
  throw new Error(`timed out waiting for ${what}`);
}

// ---- run the page's own script -------------------------------------------------------------
const bindings = {
  document: globalThis.document,
  location: globalThis.location,
  window: globalThis.window,
  Element,
  URLSearchParams,
  AbortController,
  structuredClone,
  setTimeout: globalThis.setTimeout,
  clearTimeout: globalThis.clearTimeout,
  setInterval: globalThis.setInterval,
  clearInterval: globalThis.clearInterval,
  renderShell() {},
};
const pageUrl = PAGE;
let source = HTML.match(/<script type="module">([\s\S]*?)<\/script>/)[1];
for (const [statement, names, url] of [...source.matchAll(/import\s+([\s\S]*?)\s+from\s+"([^"]+)";/g)]) {
  source = source.replace(statement, "");
  if (url.endsWith("layout.js")) continue;
  if (url.endsWith("capture-support.js")) {
      Object.assign(bindings, { mountCaptureSupport() {}, renderBoxFeedback() {} });
      continue;
    }
  const module = await import(new URL(url, pageUrl));
  const namespace = names.trim();
  if (namespace.startsWith("*")) bindings[namespace.split(/\s+/).at(-1)] = module;
  else {
    for (const name of namespace.replace(/[{}]/g, "").split(",").map((part) => part.trim()).filter(Boolean)) {
      bindings[name] = module[name];
    }
  }
}
runInNewContext(source, bindings, { filename: "capture.html" });
$("site").value = "A3"; // the template's first <option>, which a real select starts on

await until(() => $("sessions").innerHTML.includes("s-a3-001"), "the session list");

// ---- 1. no feed started: the live view holds the invitation, not a frame --------------------
assert.match(HTML, /<div id="live" class="av-empty">点击“连接摄像头”，画面与识别结果会在这里逐帧出现。/,
  "the empty live view must invite the operator to start a session");
assert.equal($("live").innerHTML, "", "no feed has drawn anything yet");

// ---- 2. click 连接摄像头: a waiting state, then a picture with boxes ---------------------------
$("btn-open").onclick();
let sawWaiting = false;
await until(() => {
  const live = $("live").innerHTML;
  if (live.includes("等待第一帧") && live.includes("spinner-border")) sawWaiting = true;
  return live.includes("av-stage") && live.includes("av-box");
}, "the mock feed to draw the first frame");

assert.ok(sawWaiting, "a running mock feed must show 等待第一帧 instead of the start invitation");
const liveFrame = $("live").innerHTML;
assert.match(liveFrame, /<div class="av-stage"><img src="[^"]*sample-01\.jpg"/,
  "the first frame is the mock's first still");
assert.equal((liveFrame.match(/class="av-box /g) ?? []).length, 4,
  "sample-01 carries three annotations and the deliberate false positive");
assert.doesNotMatch(liveFrame, /点击“连接摄像头”/, "a drawn frame must replace the invitation");
assert.equal($("count-total").textContent, "共 4 个目标", "per-class total comes from the boxes");
assert.equal($("q-score").textContent, 86, "the first mock frame's quality score");
assert.match($("q-meters").innerHTML, /清晰度/);
assert.doesNotMatch($("q-meters").innerHTML, /未返回/, "all mock components must be drawn");
assert.doesNotMatch(HTML, /getUserMedia|btn-webcam|<video\b/, "capture only uses the server path");
assert.match($("q-verdict").innerHTML, /合格/, "a score of 86 is a pass");
assert.equal($("feed-mode").textContent, "演示数据", "the page must say the feed is demo data");
assert.match($("frame-meta").innerHTML, /2026|20\d\d[0-1]\d[0-3]\dT/, "the frame id is shown");
assert.ok($("strip").inserted?.some((html) => html.includes("av-strip-item")),
  "a fresh frame joins the recent-frame strip");

// ---- 3. the same feed keeps delivering: three seconds later, the second still --------------
const grab = intervals.find((entry) => entry.ms === 3000);
assert.ok(grab, "the mock feed must grab a frame on a sane interval (3000 ms)");
grab.fn();
await until(() => $("live").innerHTML.includes("sample-02.jpg"), "the second mock frame");
assert.equal(($("live").innerHTML.match(/class="av-box /g) ?? []).length, 11,
  "sample-02 carries eleven annotations");
assert.equal($("strip").inserted.length, 2, "two frames have joined the strip");

runInNewContext(`applyUpdate({
  frame_id: "fixture-no-components",
  quality: { score: 0, verdict: "retake" },
  boxes: [],
  roi: { filtered_count: 2 },
})`, bindings);
assert.equal($("q-score").textContent, 0, "a real zero score remains visible");
assert.equal(($("q-meters").innerHTML.match(/未返回/g) ?? []).length, 3, "old components must clear");
assert.match($("roi-note").textContent, /已按缸内区域过滤（2 个框）/);
runInNewContext(`applyUpdate({ frame_id: "fixture-no-roi", boxes: [] })`, bindings);
assert.equal($("roi-note").hidden, true, "ROI metadata from a different frame must not carry forward");

for (const code of [409, 40901]) {
  runInNewContext(`setRunning("failed", { code: ${code}, message: "Conflict" })`, bindings);
  assert.match($("feed-mode").textContent, /其他页面正在使用摄像头/);
  assert.match($("feed-mode").textContent, /断开摄像头或关闭该标签页/);
  assert.equal($("btn-open").disabled, false, "the refused tab can retry");
  assert.equal($("btn-close").disabled, true, "the refused tab has no session to close");
}
runInNewContext('setRunning("failed", { code: 503, message: "Service unavailable" })', bindings);
assert.match($("feed-mode").textContent, /Service unavailable/);

console.log("mock capture frame: waiting state, sample frame with boxes, next frame on the interval");
