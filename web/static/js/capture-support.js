import * as api from "./api.js";
import { SPECIES } from "./species.js";

const unavailable = "接口未就绪";

function errorMessage(error) {
  const missingRoute = [404, 405, 501, 40501, 50101].includes(error.code)
    || (error.code === 40401 && (!error.requestId || error.message?.startsWith("接口不存在")));
  return missingRoute ? unavailable : error.message;
}

function bindSubmission(form, submit) {
  const button = form.querySelector("button");
  const output = form.querySelector("output");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (button.disabled) return;
    button.disabled = true;
    output.textContent = "正在提交…";
    try {
      const { message, complete } = await submit(new FormData(form));
      output.textContent = message;
      if (complete) return;
    } catch (error) {
      output.textContent = errorMessage(error);
    }
    button.disabled = false;
  });
}

export function createFeedbackControl(frameId, box, request = api.request) {
  const details = document.createElement("details");
  details.innerHTML = '<summary>误报</summary>' +
    '<form class="d-grid gap-1 mt-1">' +
    '<label>误报原因<input class="form-control form-control-sm" name="reason" required maxlength="200"></label>' +
    '<button class="btn btn-sm btn-outline-primary" type="submit">提交误报</button>' +
    '<output class="small" role="status"></output></form>';
  const form = details.querySelector("form");
  if (!frameId || box.object_id == null || !box.class_code) {
    form.querySelector("button").disabled = true;
    form.querySelector("output").textContent = "该框尚无可提交的目标编号";
    return details;
  }
  bindSubmission(form, async (fields) => {
    const reason = String(fields.get("reason") ?? "").trim();
    if (!reason) return { message: "请输入误报原因。" };
    await request("POST", "/feedback/false-positive", {
      body: { frame_id: frameId, object_id: box.object_id, class_code: box.class_code, reason },
    });
    return { message: "已加入负样本候选", complete: true };
  });
  return details;
}

export function renderBoxFeedback(container, frameId, boxes) {
  container.replaceChildren(...boxes.map((box, index) => {
    const row = document.createElement("div");
    const label = document.createElement("span");
    label.textContent = (index + 1) + ". " + (SPECIES[box.class_code] ?? box.class_code);
    row.append(label, createFeedbackControl(frameId, box));
    return row;
  }));
}

export function mountCaptureSupport(container, { pointCode, endpoints = api }) {
  container.innerHTML = `<div class="row g-3">
    <div class="col-xl-6"><section class="av-card">
      <h2 class="av-card-title">缸内帧采集</h2>
      <form id="tank-capture" class="d-grid gap-2">
        <label>帧数<input class="form-control" type="number" name="frame_count" min="1" step="1" required></label>
        <label>点位<input class="form-control" name="point_code" required pattern="[A-Za-z0-9_\\-]+"></label>
        <label>备注<textarea class="form-control" name="note" rows="2"></textarea></label>
        <button class="btn btn-outline-primary" type="submit">采集缸内帧</button>
        <output class="small" role="status"></output>
      </form>
    </section></div>
    <div class="col-xl-6"><section class="av-card">
      <h2 class="av-card-title">AL-07 计数标注</h2>
      <form id="clip-count" class="d-grid gap-2">
        <label>视频或片段编号<input class="form-control" name="clip" required></label>
        <label>人工计数<input class="form-control" type="number" name="manual_count" min="0" step="1" required></label>
        <label>备注<textarea class="form-control" name="note" rows="2"></textarea></label>
        <button class="btn btn-outline-primary" type="submit">保存人工计数</button>
        <output class="small" role="status"></output>
      </form>
    </section></div>
  </div>`;
  const tank = container.querySelector("#tank-capture");
  const count = container.querySelector("#clip-count");
  tank.querySelector('[name="point_code"]').value = pointCode();
  if (!endpoints.captureTankFrames) tank.querySelector("output").textContent = unavailable;
  if (!endpoints.saveCountAnnotation) count.querySelector("output").textContent = unavailable;

  bindSubmission(tank, async (fields) => {
    if (!endpoints.captureTankFrames) return { message: unavailable };
    const requested = Number(fields.get("frame_count"));
    const point = fields.get("point_code").trim();
    if (!Number.isSafeInteger(requested) || requested < 1 || !/^[A-Za-z0-9_-]+$/.test(point)) {
      return { message: "请输入有效的帧数和点位。" };
    }
    const data = await endpoints.captureTankFrames({
      frame_count: requested, point_code: point, note: fields.get("note").trim(),
    });
    const size = data.width > 0 && data.height > 0 ? `${data.width}×${data.height}` : "未返回";
    return {
      message: `已采集 ${data.captured_count ?? "未返回"} / ${requested} 帧 · ` +
        `分辨率 ${size} · 质量分 ${data.quality?.score ?? "未返回"}`,
    };
  });

  if (endpoints.saveCountAnnotation) count.addEventListener("input", () => {
    if (!count.querySelector("button").disabled) count.querySelector("output").textContent = "有未保存的更改";
  });
  bindSubmission(count, async (fields) => {
    if (!endpoints.saveCountAnnotation) return { message: unavailable };
    const clip = fields.get("clip").trim();
    const tally = fields.get("manual_count");
    const manualCount = Number(tally);
    if (!clip || tally === "" || !Number.isSafeInteger(manualCount) || manualCount < 0) {
      return { message: "请输入片段编号和有效的人工计数。" };
    }
    await endpoints.saveCountAnnotation({
      clip, manual_count: manualCount, note: fields.get("note").trim(),
    });
    return { message: "人工计数已保存" };
  });
}
