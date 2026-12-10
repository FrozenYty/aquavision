import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createCaptureFeed, captureTransitions } from "../../web/static/js/capture-feed.js";
import { openFeed } from "../../web/static/js/live.js";
import { closeSession, openSession } from "../../web/static/js/api.js";

const matrix = readFileSync(new URL("../../web/static/js/capture-feed.stm.md", import.meta.url), "utf8");
const rows = matrix.split("\n").filter((line) => line.startsWith("| ")).slice(2);
assert.equal(rows.length, 6);
for (const row of rows) {
  const [state, ...cells] = row.split("|").slice(1, -1).map((cell) => cell.trim());
  assert.equal(cells.length, 8);
  assert.deepEqual(cells, captureTransitions[state]);
}

globalThis.location = { protocol: "http:", host: "localhost:8000", search: "", pathname: "/templates/capture.html" };
globalThis.localStorage = { getItem: () => "test-token" };
const flush = () => new Promise((resolve) => setImmediate(resolve));
const sockets = [];
class FakeSocket {
  static OPEN = 1;

  constructor(url) {
    this.url = url;
    this.readyState = FakeSocket.OPEN;
    this.sent = [];
    sockets.push(this);
  }

  send(message) { this.sent.push(JSON.parse(message)); }
  message(message) { this.onmessage({ data: typeof message === "string" ? message : JSON.stringify(message) }); }
  jpeg(header) {
    this.message({ type: "frame", ...header });
    this.onmessage({ data: new Blob(["fixture-jpeg"], { type: "image/jpeg" }) });
  }

  close(code = 1000, reason = "") {
    if (this.readyState === 3) return;
    this.readyState = 3;
    this.onclose({ code, reason });
  }
}

globalThis.WebSocket = FakeSocket;

const response = (code, data, message) => ({
  status: code ? 400 : 200,
  json: async () => ({ code, data, message }),
});
const requests = [];
globalThis.fetch = async (url, options) => {
  requests.push({ url, ...options });
  if (url.endsWith("/close")) return response(40401, null, "No persisted frames");
  if (url.startsWith("/api/frames?")) return response(0, { items: [] });
  if (url === "/api/capture/sessions") return response(0, { session_id: "s-fixture" });
  assert.fail(`Unexpected request: ${url}`);
};

function recorder(overrides = {}) {
  const states = [];
  const frames = [];
  const statuses = [];
  const feed = createCaptureFeed({
    openSession, closeSession, openFeed, ...overrides,
    renderState: (state, detail) => states.push([state, detail?.message]),
    renderFrame: (frame) => frames.push(frame),
    renderStatus: (status) => statuses.push(status),
  });
  return { states, frames, statuses, ...feed };
}

{
  let fail = true;
  const feed = recorder({
    openSession: async () => {
      if (fail) throw new Error("session unavailable");
      return { session_id: "s-fixture" };
    },
  });
  await feed.connect({ site: "A3" });
  assert.deepEqual(feed.states.at(-1), ["failed", "session unavailable"]);
  fail = false;
  const connecting = feed.connect({ site: "A3" });
  await flush();
  const ws = sockets.at(-1);
  assert.equal(ws.url, "ws://localhost:8000/ws/capture");
  ws.onopen();
  assert.deepEqual(ws.sent[0], { type: "auth", token: "test-token" });
  ws.message({ type: "auth_ok" });
  await connecting;
  assert.equal(feed.states.at(-1)[0], "opening");
  assert.equal(ws.sent.at(-1).session_id, "s-fixture");
  ws.jpeg({ frame_id: "first", quality: { score: 42 }, quality_components: { sharpness: 12 } });
  assert.equal(feed.states.at(-1)[0], "live");
  assert.equal(feed.frames.at(-1).components.sharpness, 12);
  ws.jpeg({ frame_id: "second", quality: { score: 70 } });
  assert.equal(feed.frames.at(-1).components, undefined);
  ws.message({ type: "detect", frame_id: "first", boxes: ["old"] });
  assert.deepEqual(feed.frames.at(-1).boxes, []);
  ws.close(1011, "camera unplugged");
  await flush();
  assert.deepEqual(feed.states.at(-1), ["polling", "camera unplugged"]);
  assert.ok(requests.some(({ url }) => url.startsWith("/api/frames?")));
  await feed.stop("pagehide");
  await feed.stop("pagehide");
  assert.equal(feed.states.at(-1)[0], "disconnected");
  const closes = requests.filter(({ url }) => url.endsWith("/close"));
  assert.equal(closes.length, 1);
  assert.equal(closes[0].keepalive, true);
}

{
  let opened = 0;
  let finish;
  let feeds = 0;
  const closed = [];
  const feed = recorder({
    openSession: () => { opened++; return new Promise((resolve) => { finish = resolve; }); },
    openFeed: () => { feeds++; },
    closeSession: async (id) => { closed.push(id); },
  });
  const connecting = feed.connect({});
  await feed.connect({});
  assert.equal(opened, 1);
  await feed.stop("pagehide");
  finish({ session_id: "late-session" });
  await connecting;
  assert.deepEqual(closed, ["late-session"]);
  assert.equal(feeds, 0);
  assert.equal(feed.states.at(-1)[0], "disconnected");
}

{
  const feed = recorder();
  const connecting = feed.connect({});
  await flush();
  const socket = sockets.at(-1);
  await feed.stop();
  await connecting;
  assert.equal(socket.readyState, 3);
  assert.equal(feed.states.at(-1)[0], "disconnected");
  assert.ok(!feed.states.some(([state]) => state === "polling"));
}

for (const [code, expected] of [[1011, "polling"], [4408, "failed"]]) {
  const feed = recorder();
  const connecting = feed.connect({});
  await flush();
  sockets.at(-1).close(code, "fixture close");
  await connecting;
  assert.deepEqual(feed.states.at(-1), [expected, "fixture close"]);
  await feed.stop();
}

{
  let owner;
  let nextSession = 0;
  const closed = [];
  globalThis.fetch = async (url) => {
    if (url === "/api/capture/sessions") {
      if (owner) return { ...response(40901, null, "Capture already owned"), status: 409 };
      owner = `s-owner-${++nextSession}`;
      return response(0, { session_id: owner });
    }
    assert.equal(url, `/api/capture/sessions/${owner}/close`);
    closed.push(owner);
    owner = undefined;
    return { ...response(40401, null, "No persisted frames"), status: 404 };
  };

  async function finishOpening(tab) {
    const opening = tab.connect({});
    await flush();
    const socket = sockets.at(-1);
    socket.message({ type: "auth_ok" });
    await opening;
    socket.jpeg({ frame_id: owner });
    assert.equal(tab.states.at(-1)[0], "live");
  }

  const first = recorder();
  const second = recorder();
  await finishOpening(first);
  const activeSockets = sockets.length;
  await second.connect({});
  assert.deepEqual(second.states.at(-1), ["failed", "Capture already owned"]);
  assert.equal(sockets.length, activeSockets, "the refused tab cannot start a second feed");
  assert.deepEqual(closed, [], "the refused tab cannot close the owner's session");

  await first.stop("pagehide");
  assert.deepEqual(closed, ["s-owner-1"]);
  await finishOpening(second);
  await second.stop();
  assert.deepEqual(closed, ["s-owner-1", "s-owner-2"]);
}
