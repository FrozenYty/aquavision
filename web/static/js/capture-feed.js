const EVENTS = ["connect", "session_opened", "socket_ready", "fallback", "stop", "stopped", "fail", "pagehide"];

export const captureTransitions = {
  disconnected: ["opening", "disconnected", "disconnected", "disconnected", "disconnected", "disconnected", "disconnected", "disconnected"],
  opening: ["opening", "opening", "live", "polling", "stopping", "opening", "failed", "stopping"],
  live: ["live", "live", "live", "polling", "stopping", "live", "failed", "stopping"],
  polling: ["polling", "polling", "polling", "polling", "stopping", "polling", "failed", "stopping"],
  stopping: ["stopping", "stopping", "stopping", "stopping", "stopping", "disconnected", "failed", "stopping"],
  failed: ["opening", "failed", "failed", "failed", "failed", "failed", "failed", "failed"],
};

export function createCaptureFeed({ openSession, closeSession, openFeed, renderState, renderFrame, renderStatus }) {
  let state = "disconnected";
  let run;

  function advance(event, detail) {
    state = captureTransitions[state][EVENTS.indexOf(event)];
    renderState(state, detail);
  }

  async function close(attempt) {
    if (!attempt.id) return;
    const id = attempt.id;
    attempt.id = null;
    try {
      await closeSession(id);
    } catch (error) {
      if (error.code !== 40401) throw error;
    }
  }

  async function stop(event = "stop") {
    const attempt = run;
    if (!attempt || attempt.controller.signal.aborted) return;
    advance(event);
    attempt.controller.abort();
    attempt.stop?.();
    try {
      await close(attempt);
      if (attempt.id === null) {
        run = null;
        advance("stopped");
      }
    } catch (error) {
      run = null;
      advance("fail", error);
    }
  }

  async function fail(attempt, error) {
    attempt.controller.abort();
    attempt.stop?.();
    let failure = error;
    try {
      await close(attempt);
    } catch (closeError) {
      failure = new Error(`${error.message} · ${closeError.message}`);
    }
    run = null;
    advance("fail", failure);
  }

  async function connect(body) {
    if (run) return;
    const attempt = { id: null, controller: new AbortController() };
    const { signal } = attempt.controller;
    run = attempt;
    advance("connect");
    try {
      const session = await openSession(body);
      attempt.id = session.session_id;
      if (signal.aborted) {
        await close(attempt);
        return;
      }
      advance("session_opened");
      attempt.stop = await openFeed(
        attempt.id,
        (update) => {
          if (signal.aborted) return;
          if (state === "opening" && update.image_url) advance("socket_ready");
          renderFrame(update);
        },
        (kind, detail) => {
          if (signal.aborted) return;
          if (kind === "polling") advance("fallback", detail);
          if (kind === "mock") advance("socket_ready");
          if (kind === "status" && state === "live") renderStatus(detail);
          if (kind === "failed") void fail(attempt, detail);
        },
        (error) => { if (!signal.aborted) renderState(state, error); },
        signal,
      );
      if (signal.aborted) attempt.stop();
    } catch (error) {
      if (!signal.aborted) await fail(attempt, error);
      else if (error !== signal.reason) console.warn("Capture cleanup failed", error);
    }
  }

  return { connect, stop, sessionId: () => run?.id ?? null };
}
