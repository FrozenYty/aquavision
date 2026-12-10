import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createFeedbackControl, mountCaptureSupport, renderBoxFeedback } from "../../web/static/js/capture-support.js";

class Form {
  button = { disabled: false };
  output = { textContent: "" };
  point = { value: "" };
  fields = {};
  handlers = {};

  querySelector(selector) {
    return { button: this.button, output: this.output, '[name="point_code"]': this.point }[selector];
  }

  addEventListener(type, handler) { this.handlers[type] = handler; }
  submit(fields) {
    this.fields = fields;
    return this.handlers.submit({ preventDefault() {} });
  }
}

globalThis.document = {
  createElement() {
    const form = new Form();
    return { querySelector: () => form, append(...children) { this.children = children; } };
  },
};
globalThis.FormData = class {
  constructor(form) { this.fields = form.fields; }
  get(name) { return this.fields[name]; }
};
globalThis.localStorage = { getItem: () => "test-token" };

const box = Object.freeze({ object_id: 7, class_code: "chlamys" });
const form = createFeedbackControl("frame-1", box).querySelector("form");
let request;
let result = { status: 405, json: async () => ({ detail: "Method Not Allowed" }) };
globalThis.fetch = async (url, options) => {
  request = [url, options];
  return result;
};

await form.submit({ reason: "  rock  " });
assert.equal(request[0], "/api/feedback/false-positive");
assert.equal(request[1].method, "POST");
assert.equal(request[1].headers.Authorization, "Bearer test-token");
assert.deepEqual(JSON.parse(request[1].body), {
  frame_id: "frame-1", object_id: 7, class_code: "chlamys", reason: "rock",
});
assert.match(form.output.textContent, /接口未就绪/);
assert.equal(form.button.disabled, false);

result = {
  status: 404,
  json: async () => ({ code: 40401, message: "target is absent", request_id: "fixture" }),
};
await form.submit({ reason: "rock" });
assert.equal(form.output.textContent, "target is absent");

result = { status: 200, json: async () => ({ code: 0, data: { accepted: true } }) };
await form.submit({ reason: "rock" });
assert.equal(form.output.textContent, "已加入负样本候选");
assert.equal(form.button.disabled, true);
assert.deepEqual(box, { object_id: 7, class_code: "chlamys" });

const rig = { replaceChildren(...rows) { this.rows = rows; } };
renderBoxFeedback(rig, "rig-frame", [box, { object_id: 8, class_code: "asterias" }]);
assert.equal(rig.rows.length, 2);
const second = rig.rows[1].children[1].querySelector("form");
await second.submit({ reason: "reflection" });
assert.deepEqual(JSON.parse(request[1].body), {
  frame_id: "rig-frame", object_id: 8, class_code: "asterias", reason: "reflection",
});
for (const [page, hook] of [
  ["capture", 'renderBoxFeedback($("rig-feedback"), latest.frame_id, boxes)'],
  ["result-detail", "createFeedbackControl(frame.frame_id, box)"],
]) {
  const html = readFileSync(new URL("../../web/templates/" + page + ".html", import.meta.url), "utf8");
  assert.ok(html.includes(hook), page + " must connect box feedback to its actual frame");
}

const tank = new Form();
const clip = new Form();
const panel = { querySelector: (selector) => selector === "#tank-capture" ? tank : clip };
mountCaptureSupport(panel, { pointCode: () => "A3", endpoints: {} });
assert.equal(tank.point.value, "A3");
assert.equal(tank.output.textContent, "接口未就绪");
assert.equal(clip.output.textContent, "接口未就绪");
await tank.submit({ frame_count: "2", point_code: "A3", note: "bench" });
assert.equal(tank.output.textContent, "接口未就绪");
assert.equal(tank.fields.note, "bench");
await clip.submit({ clip: "clip-1", manual_count: "3", note: "bench" });
assert.equal(clip.output.textContent, "接口未就绪");
assert.equal(clip.fields.manual_count, "3");

let saved;
mountCaptureSupport(panel, {
  pointCode: () => "A3",
  endpoints: {
    async captureTankFrames(body) {
      assert.deepEqual(body, { frame_count: 3, point_code: "A3", note: "bench" });
      return { captured_count: 2, width: 640, height: 480, quality: { score: 0 } };
    },
    async saveCountAnnotation(body) { saved = body; },
  },
});
await tank.submit({ frame_count: "3", point_code: "A3", note: "bench" });
assert.match(tank.output.textContent, /2 \/ 3.*640×480.*质量分 0/);
await clip.submit({ clip: "clip-1", manual_count: "", note: "bench" });
assert.equal(saved, undefined, "empty manual count may never turn into zero");
await clip.submit({ clip: "clip-1", manual_count: "0", note: "bench" });
assert.deepEqual(saved, { clip: "clip-1", manual_count: 0, note: "bench" });
assert.equal(clip.output.textContent, "人工计数已保存");
clip.handlers.input();
assert.equal(clip.output.textContent, "有未保存的更改");
