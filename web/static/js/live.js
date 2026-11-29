// The capture page's live feed. One interface, three sources, and every figure on the page — picture,
// boxes, quality, strip, latency — comes from the same stream of updates, never a second source:
//
//   mock     the prototype: grab a frame from the mock every few seconds (?mock=1);
//   socket   /ws/capture as api-contract §7 describes it;
//   polling  the newest frame of the session over REST, when the socket cannot open or dies while
//            the session is running.
//
// An update is { frame_id, captured_at, image_url, quality, components, boxes, latency_ms, age_ms };
// any field may be missing, and the page draws what arrives.

import * as api from "./api.js";
import { clearSession, toLogin } from "./api.js";

const SOCKET_TIMEOUT_MS = 3000;
const POLL_MS = 1000;
const MOCK_GRAB_MS = 3000; // one frame every three seconds reads as live without rushing the demo
const MOCK_LATENCY_MS = 2000; // the prototype's latency figure moves every two seconds (prototype §3)

function socketUrl() {
  const scheme = location.protocol === "https:" ? "wss:" : "ws:";
  // The token is not in the URL (api-contract §7): the first message on the socket carries it.
  return `${scheme}//${location.host}/ws/capture`;
}

// Frame ids start with the capture time (YYYYMMDDTHHMMSS-…), so they order as strings.
const newer = (a, b) => !b || a > b;

function mockFeed(sessionId, onUpdate) {
  const grab = async () => {
    const frame = await api.grabFrame(sessionId);
    const { items } = await api.getObjects(frame.frame_id);
    onUpdate({
      frame_id: frame.frame_id,
      captured_at: frame.captured_at,
      image_url: frame.image_url,
      quality: frame.quality,
      components: frame.quality_components ?? frame.quality,
      boxes: items,
    });
  };
  const latency = () => onUpdate({ latency_ms: 110 + Math.floor(Math.random() * 50) });
  latency();
  const timers = [setInterval(grab, MOCK_GRAB_MS), setInterval(latency, MOCK_LATENCY_MS)];
  grab();
  return () => timers.forEach(clearInterval);
}

function pollingFeed(sessionId, onUpdate, onError) {
  let shown = null;
  let stopped = false;
  let timer = null;
  const tick = async () => {
    try {
      const { items } = await api.listFrames({ session: sessionId, page: 1, size: 1 });
      const frame = items[0];
      if (frame && frame.frame_id !== shown) {
        shown = frame.frame_id;
        const { items: boxes } = await api.getObjects(frame.frame_id);
        onUpdate({
          frame_id: frame.frame_id,
          captured_at: frame.captured_at,
          image_url: frame.image_url ?? null,
          quality: frame.quality,
          boxes,
        });
      }
      // Polling carries no server latency; the page shows how old the newest frame is instead.
      if (frame) onUpdate({ age_ms: Date.now() - Date.parse(frame.captured_at) });
    } catch (err) {
      onError(err);
    }
    if (!stopped) timer = setTimeout(tick, POLL_MS);
  };
  tick();
  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}

// Resolves to a stop function once the server has accepted the token (auth_ok) and the session has
// been started; rejects when that does not happen in time, so the caller falls back to polling. A
// close after auth_ok is the camera or the server going away, not the operator: the feed it started
// hands over to the poll loop instead of stopping. A close the client caused carries no fallback.
function socketFeed(sessionId, onUpdate, onState, onError) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(socketUrl());
    ws.binaryType = "blob";
    let header = null; // the `frame` message immediately before a JPEG (api-contract §7)
    let shownFrame = null;
    let lastUrl = null;
    let authed = false;
    let stopping = false;
    let stopPolling = null; // set when a close after auth_ok hands the feed to the poll loop
    // Closing the page is deliberate; a poll started in the document that is going away would be
    // pointless at best, so it is not a fallback.
    const onPageHide = () => { stopping = true; ws.close(); };
    if (typeof window !== "undefined") window.addEventListener("pagehide", onPageHide);
    const timeout = setTimeout(() => {
      ws.close();
      reject(new Error("socket timeout"));
    }, SOCKET_TIMEOUT_MS);

    ws.onopen = () => {
      ws.send(JSON.stringify({ type: "auth", token: localStorage.getItem("av_token") ?? "" }));
    };
    ws.onerror = () => {
      clearTimeout(timeout);
      reject(new Error("socket error"));
    };
    // 4401: the token was refused. Not a socket problem, so the user is sent to sign in again.
    ws.onclose = (event) => {
      if (event.code === 4401) {
        clearSession();
        toLogin();
        return;
      }
      // 4408: no auth message within five seconds. This client sends it at once, so this means a stall.
      if (event.code === 4408) return onState("auth_timeout");
      // After auth_ok a close is the camera or the server going away, not the operator, and the page
      // still wants frames: the poll loop the timeout path uses takes over, and the status says so.
      // A close this client caused - stop pressed, page hiding - leaves `stopping` set and is skipped.
      if (authed && !stopping && !stopPolling) {
        stopPolling = pollingFeed(sessionId, onUpdate, onError);
        onState("polling");
      }
    };

    ws.onmessage = (event) => {
      if (event.data instanceof Blob) {
        if (lastUrl) URL.revokeObjectURL(lastUrl);
        lastUrl = URL.createObjectURL(event.data);
        onUpdate({ image_url: lastUrl, frame_id: header?.frame_id, captured_at: header?.captured_at, quality: header?.quality, boxes: [] });
        shownFrame = header?.frame_id ?? shownFrame;
        header = null;
        return;
      }
      const msg = JSON.parse(event.data);
      if (msg.type === "auth_ok") {
        authed = true;
        clearTimeout(timeout);
        ws.send(JSON.stringify({ type: "start", session_id: sessionId, fps: 10, detect_interval_ms: 300 }));
        resolve(() => {
          stopping = true;
          stopPolling?.();
          if (typeof window !== "undefined") window.removeEventListener("pagehide", onPageHide);
          if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "stop" }));
          ws.close();
          if (lastUrl) URL.revokeObjectURL(lastUrl);
        });
        return;
      }
      if (msg.type === "frame") header = msg;
      // §8: a result for a frame older than the one on screen is dropped, never queued.
      if (msg.type === "detect" && !newer(shownFrame ?? "", msg.frame_id)) {
        onUpdate({ frame_id: msg.frame_id, boxes: msg.boxes, latency_ms: msg.latency_ms, quality: msg.quality });
      }
      if (msg.type === "status") onState("status", msg);
    };
  });
}

// Starts the right feed for the session. onState(kind, detail) reports "mock", "socket", "polling",
// "status" and "auth_timeout"; the returned promise resolves to a function that stops the feed.
export async function openFeed(sessionId, onUpdate, onState, onError) {
  if (api.USE_MOCK) {
    onState("mock");
    return mockFeed(sessionId, onUpdate);
  }
  try {
    const stop = await socketFeed(sessionId, onUpdate, onState, onError);
    onState("socket");
    return stop;
  } catch {
    onState("polling");
    return pollingFeed(sessionId, onUpdate, onError);
  }
}
