// P3-12: a socket that dies after auth_ok must fall back to the REST poll loop.
//
// The fallback used to be reachable only from the client's three-second start-up timeout: a close
// after auth_ok - a camera unplugged mid-demo - reported "closed" and the page stopped updating.
// This drives the real live.js with a fake WebSocket and the real api.js over a fake fetch, so the
// assertion is about behaviour: the close starts polling, the status is the polling one, and a close
// the client caused starts nothing.

import assert from "node:assert/strict";

globalThis.sessionStorage = { getItem: () => null, setItem() {}, removeItem() {} };
const storage = new Map([["av_token", "test-token"]]);
globalThis.localStorage = {
  getItem: (key) => storage.get(key) ?? null,
  removeItem: (key) => storage.delete(key),
};
globalThis.location = {
  protocol: "http:", host: "127.0.0.1:8000", search: "",
  pathname: "/templates/capture.html", href: "",
};

// live.js registers a page-close guard, so the document's own `pagehide` has to exist here too.
const listeners = new Map();
globalThis.window = {
  addEventListener: (type, handler) => listeners.set(type, handler),
  removeEventListener: (type) => listeners.delete(type),
};

const FRAME_ID = "20261129T140000-0001";
const requests = [];
globalThis.fetch = async (url) => {
  requests.push(String(url));
  const data = String(url).includes("/objects")
    ? { items: [] }
    : {
      total: 1,
      items: [{
        frame_id: FRAME_ID,
        captured_at: "2026-11-29T14:00:00+08:00",
        image_url: null,
        quality: { score: 71, verdict: "ok" },
      }],
    };
  return { status: 200, json: async () => ({ code: 0, message: "ok", data, request_id: "req-test" }) };
};

const sockets = [];
class FakeSocket {
  static OPEN = 1;

  constructor(url) {
    this.url = url;
    this.readyState = 0;
    this.sent = [];
    sockets.push(this);
  }

  send(data) { this.sent.push(JSON.parse(data)); }

  close() {
    if (this.readyState === 3) return;
    this.readyState = 3;
    this.onclose?.({ code: 1000, reason: "" });
  }

  open() { this.readyState = 1; this.onopen?.(); }

  message(payload) { this.onmessage?.({ data: JSON.stringify(payload) }); }

  die(code = 1011, reason = "") {
    this.readyState = 3;
    this.onclose?.({ code, reason });
  }
}
globalThis.WebSocket = FakeSocket;

const { openFeed } = await import("../../web/static/js/live.js");
const flush = () => new Promise((resolve) => setImmediate(resolve));

function record() {
  const state = [];
  const updates = [];
  const errors = [];
  return {
    state,
    updates,
    errors,
    onUpdate: (update) => updates.push(update),
    onState: (kind, detail) => state.push({ kind, detail }),
    onError: (error) => errors.push(error),
  };
}

async function handshake(sessionId, seen) {
  const feed = openFeed(sessionId, seen.onUpdate, seen.onState, seen.onError);
  const socket = sockets.at(-1);
  socket.open();
  socket.message({ type: "auth_ok" });
  return { socket, stop: await feed };
}

// ---- 1. A close after auth_ok hands the feed to polling ---------------------------------------
{
  const seen = record();
  const feed = openFeed("session-1", seen.onUpdate, seen.onState, seen.onError);
  const socket = sockets.at(-1);
  assert.equal(socket.url, "ws://127.0.0.1:8000/ws/capture");
  socket.open();
  assert.deepEqual(socket.sent[0], { type: "auth", token: "test-token" }, "auth carries the token");
  socket.message({ type: "auth_ok" });
  const stop = await feed;
  assert.equal(seen.state.at(-1).kind, "socket", "auth_ok first reports the socket feed");

  requests.length = 0;
  socket.die(1011, "camera unplugged");
  await flush();
  await flush();

  assert.deepEqual(seen.state.map(({ kind }) => kind), ["socket", "polling"],
    "a post-auth close is the polling mode, never 'closed'");
  assert.ok(
    requests.some((url) => url.startsWith("/api/frames?") && url.includes("session=session-1")),
    "the close must start the existing poll loop on the open session",
  );
  assert.ok(seen.updates.some((update) => update.frame_id === FRAME_ID),
    "polling must deliver the newest frame to the page");
  assert.equal(seen.errors.length, 0, "a clean fallback reports no error");
  assert.deepEqual(socket.sent.map(({ type }) => type), ["auth", "start"],
    "a socket that is already gone must not be asked to stop");

  stop();
  const afterStop = requests.length;
  await flush();
  assert.equal(requests.length, afterStop, "stopping the feed stops the poll loop");
}

// ---- 2. A deliberate stop does not poll ---------------------------------------------------------
{
  const seen = record();
  const { stop } = await handshake("session-2", seen);
  requests.length = 0;
  stop();
  await flush();
  assert.deepEqual(seen.state.map(({ kind }) => kind), ["socket"],
    "the operator pressed stop: no polling fallback");
  assert.equal(requests.length, 0, "a deliberate stop must not fetch frames");
}

// ---- 3. Closing the page does not poll ----------------------------------------------------------
{
  const seen = record();
  const { socket, stop } = await handshake("session-3", seen);
  requests.length = 0;
  listeners.get("pagehide")();
  await flush();
  assert.deepEqual(seen.state.map(({ kind }) => kind), ["socket"],
    "a page being closed is not a dead camera");
  assert.equal(requests.length, 0, "a page being closed must not fetch frames");
  assert.equal(socket.readyState, 3, "the page-close guard closes the socket");
  stop();
}

// ---- 4. An auth refusal still only leaves the page ----------------------------------------------
{
  // 4401 is refused before auth_ok in practice; the branch must stay ahead of the fallback so a
  // refusal, however it arrives, can never turn into a poll loop.
  const source = await import("node:fs");
  const live = source.readFileSync(new URL("../../web/static/js/live.js", import.meta.url), "utf8");
  const closeHandler = live.slice(live.indexOf("ws.onclose"), live.indexOf("ws.onmessage"));
  assert.ok(closeHandler.indexOf("4401") < closeHandler.indexOf("pollingFeed("),
    "the 4401 sign-in path must be checked before the polling fallback");
  assert.ok(closeHandler.indexOf("4408") < closeHandler.indexOf("pollingFeed("),
    "the 4408 auth-timeout path must be checked before the polling fallback");
}

console.log("live socket fallback: post-auth close polls, deliberate closes do not");
