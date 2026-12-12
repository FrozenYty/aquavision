# API contract

> Chinese version: [api-contract-zh.md](api-contract-zh.md). This file is the source of truth.

> Owner: @Gtechson · Revisit when: an endpoint or a field changes

## 1. Conventions

- Base path: `/api`. All endpoints return JSON.
- Methods follow REST: `GET` reads, `POST` creates or acts, `PATCH` updates, `DELETE` removes.
- Field names are `snake_case` in both JSON and the database.
- Identifiers are integers (`BIGINT`) unless stated otherwise.

## 2. Response envelope

Every response, success or failure:

```json
{ "code": 0, "message": "ok", "data": { }, "request_id": "req-7f3a" }
```

- `code` — `0` on success; non-zero means failure.
- `message` — human readable, Chinese, safe to show directly in the UI.
- `data` — the payload, `null` on failure.
- `request_id` — present on every response, echoed in server logs.

## 3. Error codes

| Range | Meaning | Example |
|---|---|---|
| `400xx` | Invalid request | `40001` missing parameter; `40002` invalid parameter |
| `401xx` | Not authenticated | `40101` token expired; `40102` not signed in |
| `403xx` | Not permitted | `40301` role cannot access |
| `404xx` | Not found | `40401` frame does not exist |
| `409xx` | State conflict | `40901` task already running |
| `500xx` | Server error | `50001` internal error |
| `501xx` | Mounted but not implemented | `50100` route not implemented |

Never return a bare HTTP 500 with a stack trace. Wrap it as `50001` and log the detail.

## 4. Authentication

`POST /api/auth/login` returns a JWT. Send it as `Authorization: Bearer <token>`.

The login response also sets an **HttpOnly `av_token` cookie**. A safe method (`GET`, `HEAD`) may present the token through that cookie, which is how a page's own `<img src>` and CSS backgrounds - requests the browser makes without a way to add a header - are authorised for `GET /api/frames/{frame_id}/image`. A state-changing request is never satisfied by the cookie alone: it still needs the header, so a cross-site form post cannot ride it. The token never travels in a query string.

- Token lifetime: 8 hours; no refresh token for this project.
- Roles: `observer`, `analyst`, `algo`, `admin`.
- Permissions are enforced server-side; hiding a menu item is presentation only.

## 5. Pagination and time

```
GET /api/frames?page=1&size=24&site=A3&start=2026-11-01&end=2026-11-03
```

```json
{ "items": [], "total": 412, "page": 1, "size": 24 }
```

- `size` defaults to 24, maximum 100.
- All timestamps are ISO 8601 with offset, stored in UTC, rendered in the local zone.
- Date filters are `start` and `end`, inclusive on both ends, interpreted in the server time zone. They are not named `from`/`to` because `from` is a reserved word in Python, and the parameter name is what appears in the generated OpenAPI document.

## 6. REST endpoints

Every route names the requirement it serves, and inherits that requirement's priority from SRS
Table 3-1. Scope questions are therefore answered by reading the SRS, not by counting rows here:
the number of routes is a consequence, not a target.

| Method | Path | Purpose | Requirement | Priority |
|---|---|---|---|---|
| POST | `/api/auth/login` | Obtain a token | FR-M1-01 | P0 |
| GET | `/api/auth/me` | Current user and role | FR-M1-01 | P0 |
| GET | `/api/users` | Accounts | FR-M1-03 | P1 |
| POST | `/api/users` | Create an account | FR-M1-03 | P1 |
| POST | `/api/users/{id}/status` | Disable or restore an account | FR-M1-03 | P1 |
| POST | `/api/users/{id}/reset-password` | Reset a password | FR-M1-03 | P1 |
| GET | `/api/logs` | Operation log | FR-M1-04 | P1 |
| GET | `/api/cameras` | Enumerate usable cameras | FR-M2-01 | P0 |
| POST | `/api/capture/sessions` | Open a capture session | FR-M2-01 | P0 |
| GET | `/api/capture/sessions` | List capture sessions | FR-M2-04 | P1 |
| POST | `/api/capture/sessions/{id}/frames` | Grab one frame | FR-M2-01 | P0 |
| POST | `/api/capture/sessions/{id}/close` | Close the session | FR-M2-01 | P0 |
| GET | `/api/frames` | Query frames | FR-M2-04 | P1 |
| GET | `/api/stats/quality` | Quality rejection rate | FR-M2-03 | P0 |
| POST | `/api/detect/frames/{frame_id}` | Detect on one frame | FR-M3-01 | P0 |
| POST | `/api/detect/batches` | Start a batch task | FR-M3-02 | P0 |
| GET | `/api/tasks` | List detection tasks | FR-M3-02 | P0 |
| GET | `/api/tasks/{task_id}` | Task progress | FR-M3-02 | P0 |
| POST | `/api/tasks/{id}/cancel` | Cancel a task | FR-M3-02 | P0 |
| POST | `/api/tasks/{id}/retry` | Retry a failed task | FR-M3-02 | P0 |
| GET | `/api/frames/{frame_id}` | Frame detail | FR-M3-04 | P0 |
| GET | `/api/frames/{frame_id}/image` | The stored JPEG for one frame | FR-M3-04 | P0 |
| GET | `/api/frames/{frame_id}/objects` | Detection boxes | FR-M3-04 | P0 |
| POST | `/api/review/frames/{frame_id}` | Submit a review | FR-M4-01 | P0 |
| GET | `/api/review/frames/{frame_id}/versions` | Review version history | FR-M4-02 | P1 |
| POST | `/api/review/frames/{frame_id}/rollback` | Roll back to a review version | FR-M4-02 | P1 |
| GET | `/api/hard-samples` | Hard-example pool | FR-M4-03 | P1 |
| DELETE | `/api/hard-samples/{frame_id}` | Remove a hard example | FR-M4-03 | P1 |
| POST | `/api/feedback/false-positive` | Mark a box as a false positive and keep its crop as a negative candidate | FR-M4-03 | P1 |
| GET | `/api/datasets` | Dataset snapshots | FR-M4-04 | P1 |
| POST | `/api/datasets` | Export a dataset snapshot | FR-M4-04 | P1 |
| GET | `/api/stats/corrections` | Review correction distribution | FR-M4-02 | P1 |
| GET | `/api/stats/species` | Species composition | FR-M5-01 | P1 |
| GET | `/api/stats/sites` | Site distribution: day-by-site heat map and ranking | FR-M5-02 | P1 |
| GET | `/api/stats/trend` | Daily capture volume | FR-M5-03 | P2 |
| GET | `/api/reports/preview` | Preview report figures for a period | FR-M5-04 | P1 |
| GET | `/api/reports` | Report history | FR-M5-04 | P1 |
| POST | `/api/reports` | Generate a report | FR-M5-04 | P1 |
| GET | `/api/reports/{report_code}/file` | Download a generated report as Markdown | FR-M5-04 | P1 |
| GET | `/api/models` | Model versions | FR-M6-01 | P0 |
| POST | `/api/models/{id}/activate` | Switch the online model | FR-M6-02 | P1 |
| GET | `/api/experiments` | Training experiments | FR-M6-03 | P0 |
| POST | `/api/compare/frames/{frame_id}` | Baseline vs improved, same frame | FR-M6-03 | P0 |
| GET | `/api/species` | Species dictionary and thresholds | FR-M6-04 | P0 |
| PATCH | `/api/species/{class_code}` | Update a species threshold | FR-M6-04 | P0 |
| GET | `/api/params` | System parameters | FR-M7-01 | P1 |
| PATCH | `/api/params` | Update system parameters | FR-M7-01 | P1 |
| POST | `/api/demo/reset` | Reset business data for a rehearsal | FR-M7-01 | P1 |
| GET | `/api/monitor` | Runtime monitoring | FR-M8-01 | P1 |
| POST | `/api/rig/connect` | Request a fresh BLE rig connection after a failed attempt | FR-M2-01 | P1 |
| POST | `/api/rig/disconnect` | Drop the BLE rig link explicitly; the same link can be reconnected | FR-M2-01 | P1 |
| POST | `/api/rig/ready` | Return the panel to its idle screen after a page-triggered photo | FR-M2-01 | P1 |
| GET | `/api/messages` | In-app messages | FR-M8-02 | P2 |
| POST | `/api/messages/{id}/read` | Mark a message read | FR-M8-02 | P2 |

`GET /api/stats/sites` counts boxes over the same `days` window and `basis` as the other
statistics routes and returns one payload, `{ basis, days, dates, sites, matrix, total }`:
`dates` lists the local calendar days oldest first, `matrix` holds `{ point_code, date, count }`
for the days that have boxes, and `sites` ranks `{ point_code, count, share }` as the row sum of
the matrix - so the heat map and the ranking cannot disagree (FR-M5-02, AC-20). A window with
no boxes answers `total: 0` with empty `sites` and `matrix`, which the page draws as an empty
state rather than a blank chart.

### Frame object

```json
{
  "frame_id": "20261103T193012-0042",
  "image_url": "/api/frames/20261103T193012-0042/image",
  "session_id": "s-a3-001",
  "point_code": "A3",
  "captured_at": "2026-11-03T19:30:12.418+08:00",
  "quality": { "score": 66, "verdict": "ok" },
  "is_retake": false,
  "width": 1920, "height": 1080
}
```

`image_url` is the path of the stored JPEG, not an absolute host: `GET /api/frames/{frame_id}/image`
serves those bytes with `Content-Type: image/jpeg`. The Frame object is what both `GET /api/frames`
(the list) and `GET /api/frames/{frame_id}` (the detail) return, so both payloads carry the field,
and a page works on whatever host answers it.

The three components behind the score — sharpness, brightness, colour cast — are returned by
`POST /api/capture/sessions/{id}/frames` in `quality_components` and are **not stored**: the frame table
keeps the score and the verdict, which is what every later decision reads. They are a diagnostic of the
moment, not a property of the image.

**Input limits (`P3-26`).** `POST /api/capture/sessions/{id}/frames` refuses each of these with `40002`
and a sentence naming the limit: a request body over 8 MiB (read from `Content-Length`, before the body is
parsed), a decoded frame over 4 MiB, an image wider or taller than 1920×1080 - the acquisition chain the
SRS declares - and a point code or session id that is not a plain name (letters, digits, `_`, `-`, no `..`
and no path separator, because both end up in the stored file's path). The numbers are declared once, in
`server/app/routers/capture.py`.

### Detection box

```json
{
  "object_id": 10231,
  "class_code": "holothurian",
  "confidence": 0.87,
  "x": 0.41, "y": 0.52, "w": 0.12, "h": 0.09,
  "is_manual": 0,
  "review_status": 0
}
```

- `object_id` — primary key of `detect_object`; the review page needs a stable handle to edit a box.
- `is_manual` — `0` detected, `1` drawn by a reviewer.
- `review_status` — `0` pending, `1` confirmed, `2` modified, `3` rejected.

### Batch task

```
POST /api/detect/batches
{ "asset_count": 100 }                    // automatic: the next 100 eligible frames
{ "frame_ids": ["20261103T193012-0042", "20261103T193015-0043"] }   // selection: exactly these
```

The body carries one of the two forms. `asset_count` asks the queue for that many frames: the server
takes the undetected frames the quality gate accepted, skips frames another task already owns, and
walks them in queue order. `frame_ids` names the frames one by one - the image browser's checkboxes
send it - and the task's work list is exactly that list, in the order given, with duplicates dropped.
`asset_count` may travel beside `frame_ids` (the browser sends it as a convenience count); when a
selection is present the recorded count is the number of frames assigned, not the number asked for. A
body with neither answers `40001`.

A selection is all-or-nothing: every frame listed must pass the same queue rules the automatic form
applies, and one that is unknown, refused by the quality gate (`quality_flag = 1`), already detected,
or already owned by another task refuses the whole request with `40002` and a message naming the
frame and the reason. An empty list answers `40002` as well. The selection is never silently shrunk:
the operator ticked those frames, and a job that ran a different set would be a different job.

### Review submission

```
POST /api/review/frames/{frame_id}
{ "objects": [ <Detection box> ], "note": "rock read as a sea cucumber, removed" }

→ { "version_no": 2, "object_count": 11, "hard_sample": true }
```

The request carries the full corrected set, not a diff: the reviewer's canvas is the authority, and a
diff would have to be merged against a version that may have moved on. `hard_sample` says whether the
frame entered the hard-example pool (FR-M4-03).

Each object in `objects` carries `object_id` (optional; omit it for a box drawn in review),
`class_code`, `confidence`, `x`, `y`, `w` and `h`; `is_manual` and `review_status` are set by the
server and are not read from the request. The response also reports `frame_id`, `rejected` (boxes
removed by this review), `added` (boxes drawn by hand) and the submitted `note`.

Coordinates are normalised to `0..1`, relative to the image, origin at the top-left corner.

### Review versions and rollback

```
GET /api/review/frames/{frame_id}/versions

→ {
  "frame_id": "20261103T193012-0042",
  "items": [
    {
      "log_id": 87,
      "action": "submit",
      "created_at": "2026-11-03T19:34:10+00:00",
      "author": "Gao Tianxiang",
      "before_count": 12,
      "after_count": 11
    }
  ]
}
```

`items` is newest first, one entry per `submit` or `rollback`. `before_count` and `after_count` are
parsed from the box lists stored with the entry, not recomputed from the frame's current boxes:
`before_count` counts every box stored at that moment (boxes already rejected earlier included), and
`after_count` counts the accepted set after the action. `author` is the display name, and is `null`
only for a row written by an automated action. A frame with no reviews answers an empty `items`; a
frame that does not exist answers `40401`.

```
POST /api/review/frames/{frame_id}/rollback
{ "log_id": 87 }

→ { "log_id": 87, "frame_id": "20261103T193012-0042", "version_no": 4, "object_count": 11,
    "hard_sample": true, "rejected": 2, "added": 1 }
```

Rollback restores the box set recorded as that entry's `after_value` as a **new** version; history is
never deleted or rewritten. Boxes in the frame but not in the target set are marked
`review_status = 3` (rejected) rather than removed; boxes in the target set with no current row are
added as manual boxes with `review_status = 2`. The action appends a `rollback` entry to the timeline
with its own before and after lists, and the response mirrors a review submission plus the `log_id`
it replayed. The roles are the same as a submission (`analyst`, `algo`, `admin`); reading the timeline
is open to every signed-in user. A `log_id` that does not exist answers `40401`; one that belongs to
another frame, or a target set equal to the current set, answers `40901` without writing anything.

### False-positive feedback

```
POST /api/feedback/false-positive
{ "frame_id": "20261103T193012-0042", "object_id": 4711, "class_code": "strongylocentrotus",
  "reason": "the door hinge, not an urchin" }

→ { "frame_id": "20261103T193012-0042", "object_id": 4711, "class_code": "strongylocentrotus",
    "review_status": 3, "candidate": "negatives/false-positive/20261103T193012-0042/4711.jpg",
    "already": false }
```

The operator's judgement about one box. The box is **not deleted**: `review_status` becomes `3`, the
same rejected state a review writes, so it leaves the reviewed statistics and the hard-example pool
while staying queryable. The crop is the box plus ten percent of its longer side on each side, clipped
to the frame, written under `data/negatives/false-positive/<frame_id>/<object_id>.jpg` with a `.json`
sidecar carrying the reason, the box, the source image and the author; `candidate` is that path
relative to the data root. Repeating a request for a box already rejected answers the same payload
with `already: true` and writes nothing. A frame or box that does not exist answers `40401`; a box
that belongs to another frame, a `class_code` that disagrees with it, or a blank reason answers
`40002`. Any signed-in user may submit; the control lives on the capture page.

### Dataset snapshot

```json
{
  "dataset_id": 3,
  "snapshot_name": "DS-V3",
  "split_ratio": "7:2:1",
  "seed": 42,
  "frame_count": 7782,
  "status": "ready",
  "created_at": "2026-11-06T15:40:00+00:00"
}
```

`status` is `building`, `ready` or `archived`. The per-frame membership lives in `dataset_item`, not in
the response: a snapshot with seven thousand frames is not a payload. The list and the export response
also carry `splits` with the per-split frame counts; the export response adds `groups` and
`manifest_path`.

### Report

Generation may include the returned `preview_token`; if figures, period, basis or model changed, it answers 40901 without writing a report, so the page refreshes the preview before retrying.

`GET /api/reports/preview` takes the same period and `basis` as generation, requires sign-in, and returns `{ preview_token, period_start, period_end, basis, model_version, figures: { frames, rejected, rate, species: [{ name, count, share }] } }`. It uses the generation query without writing a file or history row.

`POST /api/reports` accepts `period_start` and `period_end` as `YYYY-MM-DD` dates (whole days in `AV_TIMEZONE`, inclusive), or existing offset-aware ISO timestamps (exact instants). The response remains offset-aware timestamps. For an instant period the lower bound is inclusive and the upper exclusive - the same half-open window the dashboard counts - while a whole-day period still covers both named days.

`GET /api/reports` returns the archive, newest first. Besides `page` and `size` it takes four optional filters, which combine: `from` and `to` (`YYYY-MM-DD`, whole days in `AV_TIMEZONE`, inclusive) select the reports whose period **overlaps** the range - `period_end` is on or after the `from` day's start, and `period_start` is on or before the `to` day's end - plus `template` (`standard` or `brief`) and `basis` (`reviewed` or `raw`). `total` counts the filtered set, not the archive, and `page`/`size` walk that set. The overlap is decided on the stored UTC instants, so a report whose period ends just after local midnight still belongs to its own operating day; the page therefore sends what the operator chose instead of fetching every page and filtering in the browser.

```json
{
  "report_id": 12,
  "report_code": "RP261106-001",
  "period_start": "2026-11-01T00:00:00+08:00",
  "period_end": "2026-11-30T23:59:59+08:00",
  "template": "standard",
  "basis": "reviewed",
  "model_version_id": 3,
  "status": "ready",
  "error_msg": null,
  "file_path": "reports/RP261106-001.md",
  "created_at": "2026-11-06T15:41:00+00:00"
}
```

`GET /api/reports/{report_code}/file` answers the stored Markdown itself as a download: `text/markdown`, `Content-Disposition: attachment` with filename `<report_code>.md`. Serving the document rather than regenerating it is what makes a downloaded report the one its figures were checked against, and it is the only route whose response is not the JSON envelope of §2. A report whose `status` is not `ready` cannot have a document: `generating` answers `40901` (the file is being written; retry later), and `failed` answers `40401` naming the recorded `error_msg`. An unknown code is `40401`; a stored `file_path` that leaves the data directory is refused with `40401` rather than served, and a file missing from disk answers `40401` instead of a server error.

### Compare (baseline vs improved)

`POST /api/compare/frames/{frame_id}` runs two registered `model_version` rows on one stored frame:
the online baseline the process loaded at start-up, and the improved version named in the request. It
stores nothing - a comparison is an observation, not a result set - and answers with both box lists:

```json
{
  "frame_id": "20261103T193012-0042",
  "conf_threshold": 0.5,
  "baseline": {
    "model_version_id": 1, "version_name": "v8n-E0-exploratory",
    "map50": 0.77, "fps": 42.0, "latency_ms": 312,
    "boxes": [
      { "class_code": "holothurian", "confidence": 0.91, "x": 0.10, "y": 0.12, "w": 0.20, "h": 0.18 }
    ],
    "counts": { "holothurian": 1 }
  },
  "improved": {
    "model_version_id": 3, "version_name": "v8n-E1",
    "map50": 0.83, "fps": 39.0, "latency_ms": 289,
    "boxes": [
      { "class_code": "holothurian", "confidence": 0.93, "x": 0.10, "y": 0.12, "w": 0.20, "h": 0.18 }
    ],
    "counts": { "holothurian": 1 }
  }
}
```

The request body is `{ "improved_model_id": 3 }`. It may be omitted only while exactly one
non-baseline version is registered; with none the route answers `50100`, and with several it answers
`40002` naming `improved_model_id` - it does not choose a model nobody asked for. Naming the baseline
as the improved version is refused with `40002`.

A compared box is the detection box above without `object_id`, `is_manual` and `review_status`: it was
never stored, so it has no row and no review state, and inventing those fields would be a lie. Both
sides run on the same decoded frame with the same per-class floors in force (FR-M6-04); `map50` and
`fps` come from the registered row and are `null` when not recorded.

Failures never fall back to one model. A frame that never came through capture is `40401`, an unknown
version is `40401`, a baseline or improved version that cannot be loaded is `50100` with the loader's
own sentence, and a detector that raises is `50001`. Nothing is written and no partial result is
returned.

### Parameters

```json
{
  "retention_days": 30,
  "max_concurrency": 2,
  "detect_interval_ms": 300,
  "quality_threshold": 60,
  "camera_index": 0
}
```

`PATCH` takes any subset of these keys and returns `{ "params": { ... }, "changed": { ... } }`:
`params` is the full set, and `changed` names each key that changed with its before and after value.
Every change is also written to the audit log (AC-27).

### Demo reset

```
POST /api/demo/reset        (administrator only; the deployment must set AV_DEMO_ENABLED=1)

→ {
  "deleted": {
    "detect_object": 34, "detect_task_item": 20, "detect_task": 2, "report": 1,
    "dataset_item": 12, "dataset": 1, "train_experiment": 3, "sys_message": 4,
    "sys_log": 57, "media_asset": 12
  },
  "frame_files_removed": 12,
  "model_online": "v8n-E0-exploratory"
}
```

One call returns the system to the state a rehearsal starts from. The business rows are deleted in
foreign-key-safe order and the files under `<AV_DATA_DIR>/frames/` are removed with them; every table
touched reports its count, so an operator can see the reset instead of trusting a boolean. Two things
are deliberately kept: `model_version` (a rehearsal with no online model would answer "model weights
not registered" on its first capture) and `species_dict` (detection checks the model's class order
against it). `sys_user` and `sys_param` stay as well - deleting the caller's account mid-request would
be a lockout, not a reset.

The route is administrator-only. When `AV_DEMO_ENABLED` is off it answers `40401` with the message
"demo mode is not enabled", not `403`: a data-destroying endpoint does not need to be discoverable.
`model_online` is the version name left online, or `null` when no model is registered.

## 7. WebSocket protocol

`/ws/capture` — one connection per browser tab.

**Authentication.** The first message on every connection must be
`{"type": "auth", "token": "<JWT>"}`. The server answers `{"type": "auth_ok"}`. A missing, invalid or
expired token closes the socket with `4401`; no `auth` message within five seconds closes it with
`4408`. The token never travels in the query string — query strings leak into access logs and
referrers. A connection from another machine is refused at the handshake, before any message is
exchanged: FR-M1-02 keeps the capture surface local, and this socket streams the camera.

| Direction | Type | Payload |
|---|---|---|
| client → server | `auth` | `{ "token": "<JWT>" }` — must be the first message |
| server → client | `auth_ok` | `{}` |
| client → server | `start` | `{ "session_id": "...", "fps": 10, "detect_interval_ms": 300 }` |
| server → client | `frame` | `{ "frame_id": "...", "captured_at": "...", "quality": { "score": 66, "verdict": "ok" } }` |
| server → client | *binary* | one JPEG per message, the image of the `frame` message immediately before it |
| server → client | `detect` | `{ "frame_id": "...", "boxes": [], "latency_ms": 128, "model_version": "...", "conf_threshold": 0.4 }` |
| server → client | `status` | `{ "fps": 9.8, "queue": 0, "model": "v8n-e3" }` |
| client → server | `stop` | `{}` |

**Frame correlation.** A binary message and the `frame` message immediately before it form one frame
unit; the binary carries no id of its own. Results are correlated to frames by `frame_id`, never by
the order in which frames or results arrive. The quality score rides on the `frame` message, in the
same shape as the frame object in §6.

**No capture source.** After accepting the token, a server that cannot capture closes the socket with
`1011` and a reason instead of synthesising frames. That close is sent before `auth_ok`, so a client
waiting for authentication takes its REST polling path and the capture page reports that the live feed
is unavailable.

## 8. Frame and result alignment

- The server assigns `frame_id` at capture time and includes it in every result.
- The client keeps a small map of `frame_id → boxes` and renders a box set only if a newer
  frame has not arrived.
- **Stale results are dropped.** A box set for a frame older than the newest displayed frame is
  discarded, not queued.
- `latency_ms` is measured from frame capture to result construction on the server.

## 9. Versioning

- Breaking changes bump the path: `/api/v2/...`. Within v1, fields may be added, never removed
  or renamed.
- Every detection response names the model version behind it — `model_version_id` on a task,
  `model_version` on the socket's `detect` message — so a result can be reproduced later.
