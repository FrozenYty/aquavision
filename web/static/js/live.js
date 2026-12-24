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

// The socket sends auth_ok only after it has opened the UVC camera. DirectShow can take 1.5-3 s on
// this rig, and a transient retry can take a little longer; the old 3 s limit made a healthy camera
// look like "实时连接超时" and fell back to polling before the first frame. Keep the timeout for a
// dead socket, but give the camera room to open.
const SOCKET_TIMEOUT_MS = 15000;
const POLL_MS = 1000;
const MOCK_GRAB_MS = 3000; // one frame every three seconds reads as live without rushing the demo
const MOCK_LATENCY_MS = 2000; // the prototype's latency figure moves every two seconds (prototype §3)

function socketUrl() {
  const scheme = location.protocol === "https:" ? "wss:" : "ws:";
  // The token is not in the URL (api-contract §7): the first message on the socket carries it.
  return `${scheme}//${location.host}/ws/capture`;
}

function mockFeed(sessionId, onUpdate, onError) {
  let stopped = false;
  const grab = async () => {
    try {
      const frame = await api.grabFrame(sessionId);
      const { items } = await api.getObjects(frame.frame_id);
      if (stopped) return;
      onUpdate({
        frame_id: frame.frame_id,
        captured_at: frame.captured_at,
        image_url: frame.image_url,
        quality: frame.quality,
        width: frame.width, height: frame.height, roi: frame.roi,
        components: frame.quality_components ?? frame.quality,
        boxes: items,
      });
    } catch (error) {
      if (!stopped) onError(error);
    }
  };
  const latency = () => onUpdate({ latency_ms: 110 + Math.floor(Math.random() * 50) });
  latency();
  const timers = [setInterval(grab, MOCK_GRAB_MS), setInterval(latency, MOCK_LATENCY_MS)];
  grab();
  return () => { stopped = true; timers.forEach(clearInterval); };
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
        const { items: boxes, roi } = await api.getObjects(frame.frame_id);
        if (stopped) return;
        shown = frame.frame_id;
        onUpdate({
          frame_id: frame.frame_id,
          captured_at: frame.captured_at,
          image_url: frame.image_url ?? null,
          quality: frame.quality,
          components: frame.quality_components,
          width: frame.width, height: frame.height, roi: roi ?? frame.roi,
          boxes,
        });
      }
      // Polling carries no server latency; the page shows how old the newest frame is instead.
      if (frame && !stopped) onUpdate({ age_ms: Date.now() - Date.parse(frame.captured_at) });
    } catch (err) {
      if (!stopped) onError(err);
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
function socketFeed(sessionId, onUpdate, onState, onError, signal) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(socketUrl());
    ws.binaryType = "blob";
    let header = null;
    let shownFrame = null;
    let lastUrl = null;
    let authed = false;
    let stopping = false;
    let stopPolling;
    let timer = setTimeout(() => {
      reject(new Error("实时连接超时"));
      stop();
    }, SOCKET_TIMEOUT_MS);

    const stop = () => {
      if (stopping) return;
      stopping = true;
      clearTimeout(timer);
      stopPolling?.();
      signal?.removeEventListener("abort", stop);
      if (!signal && typeof window !== "undefined") window.removeEventListener("pagehide", stop);
      if (ws.readyState === WebSocket.OPEN && authed) ws.send(JSON.stringify({ type: "stop" }));
      ws.close();
      if (lastUrl) URL.revokeObjectURL(lastUrl);
      reject(signal?.reason);
    };
    if (signal) signal.addEventListener("abort", stop, { once: true });
    else if (typeof window !== "undefined") window.addEventListener("pagehide", stop);

    ws.onopen = () => {
      ws.send(JSON.stringify({ type: "auth", token: localStorage.getItem("av_token") ?? "" }));
    };
    // Browsers report a close after a socket error; the close carries the code and reason.
    ws.onclose = (event) => {
      clearTimeout(timer);
      if (stopping) return;
      const error = new Error(event.reason || "实时连接已断开");
      if (event.code === 4401 || event.code === 4408) {
        error.auth = true;
        reject(error);
        stop();
        if (event.code === 4401) {
          clearSession();
          toLogin();
        }
        if (authed) onState("failed", error);
        return;
      }
      if (!authed) {
        reject(error);
        stop();
        return;
      }
      if (!stopPolling) {
        onState("polling", error);
        stopPolling = pollingFeed(sessionId, onUpdate, onError);
      }
    };

    ws.onmessage = (event) => {
      if (stopping) return;
      if (event.data instanceof Blob) {
        if (!header || !event.data.size) return;
        clearTimeout(timer);
        if (lastUrl) URL.revokeObjectURL(lastUrl);
        lastUrl = URL.createObjectURL(event.data);
        onUpdate({
          live: true,
          image_url: lastUrl, frame_id: header.frame_id, captured_at: header.captured_at,
          quality: header.quality, components: header.quality_components ?? header.components,
          width: header.width, height: header.height, roi: header.roi, boxes: [],
        });
        shownFrame = header.frame_id;
        header = null;
        return;
      }
      let msg;
      try { msg = JSON.parse(event.data); }
      catch { onError(new Error("实时连接返回了无效消息，请重试")); return; }
      if (msg.type === "auth_ok" && !authed) {
        authed = true;
        clearTimeout(timer);
        timer = setTimeout(() => ws.close(), SOCKET_TIMEOUT_MS);
        ws.send(JSON.stringify({ type: "start", session_id: sessionId, fps: 5, detect_interval_ms: 300, detect: false }));
        resolve(stop);
        return;
      }
      if (msg.type === "frame") header = msg;
      if (msg.type === "detect" && msg.frame_id === shownFrame) {
        onUpdate({ frame_id: msg.frame_id, boxes: msg.boxes, latency_ms: msg.latency_ms, quality: msg.quality, roi: msg.roi });
      }
      if (msg.type === "status") onState("status", msg);
    };
  });
}

export async function openFeed(sessionId, onUpdate, onState, onError, signal) {
  if (api.USE_MOCK) {
    onState("mock");
    return mockFeed(sessionId, onUpdate, onError);
  }
  try {
    const stop = await socketFeed(sessionId, onUpdate, onState, onError, signal);
    if (!signal?.aborted) onState("socket");
    return stop;
  } catch (error) {
    if (signal?.aborted || error?.auth) throw error;
    onState("polling", error);
    return pollingFeed(sessionId, onUpdate, onError);
  }
}
