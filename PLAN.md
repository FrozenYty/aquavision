# Tasks

> Owner: every lane · Revisit when: a task is delivered or re-scoped

Single source of truth for tasks. No issue tracker — this file is the contract.

Phase status lives here. Why it moved lives in `PROGRESS.md`.

## 1. How to use this file

- Every task has an ID (`P1-03`). Reference it in the PR title when the PR delivers that task:
  `feat(capture): frame quality scoring (P1-03)`.
- Tick the box **in the same PR that delivers the task**. Nobody ticks it for someone else.
- A phase gate is a hard stop. The next phase does not start until every box in the current phase
  is ticked and the gate box is ticked too.
- Editing a task is a normal commit. Moving a **gate** needs the whole team to agree first — a gate
  is the only thing here meant to be expensive to move.
- A task added from here on states its acceptance as something that can fail — a number, a named file, a
  command — because §5.2 makes a tick a claim until something proves it. Older tasks whose acceptance is
  phrased otherwise are reported by `scripts/checks/check_plan.py`, not rewritten.

## 2. Lanes

| Lane | Owner | Scope |
|---|---|---|
| A — capture | @FrozenYty | camera, trigger, sensors, serial, storage |
| B — server | @Gtechson | database, API, detection, scheduling, training |
| C — web | @chemflowers | pages, canvas review, charts |
| D — quality | @IkeaFyj | test cases, acceptance checks, documents, demo script |

Handles: `@FrozenYty` Tianyu Yao · `@Gtechson` Gao Tianxiang · `@chemflowers` Sun Jianheng ·
`@IkeaFyj` Fu Yijia.

## 3. Phases

| Phase | Goal | Gate |
|---|---|---|
| P0 | Decisions made and external dependencies committed | dataset ≥ 3000 images and split; three environments identical; purchase list final; rig design final |
| P1 | Every layer has a minimal implementation | `uvicorn` starts, `/api/health` returns the envelope, 14 tables created, 13 pages open |
| P2 | One real end-to-end slice | press capture → boxes and counts on screen within 3 s; edit one box → count changes |
| P3 | All 29 requirements implemented | the 36 acceptance items can each be demonstrated live |
| P4 | Metrics, tests, defence | seven metrics recorded (`AL-01`..`AL-07`); blocker and major defects at zero; three rehearsals, one with an injected failure |

## 4. Tasks

### P0 — foundation

- [x] **P0-01** Dataset acquisition, cleaning, statistics, split · @Gtechson · done when
      `data/dataset-stats.json` is written, the split is by video, and the test set is ≥ 500 images
- [x] **P0-02** Environment and dependency lock · @Gtechson · done when `requirements.txt` exists and
      three machines install identically
- [x] **P0-03** Hardware purchase list final and ordered · @FrozenYty · done when the list is frozen at
      9 items and an order number exists
- [x] **P0-04** Page skeleton and design tokens · @chemflowers · done when `tokens.css` is final and
      three pages navigate
- [x] **P0-05** Requirement review record · @IkeaFyj · done when the review outcome is recorded in
      SRS annex B — four internal rounds, V1.1 to V1.4, approver column filled
- [x] **P0-06** Rig design: lighting, camera position, tank layout · @FrozenYty · done when the single
      lamp rig is specified with fallbacks and the acceptance numbers are fixed — see `PROGRESS.md`
      2026-11-05

- [x] **GATE P0** — every task above ticked

### P1 — skeleton

- [x] **P1-01** DDL script and species dictionary seed · @Gtechson · done when `scripts/maintenance/init_db.py`
      runs on an empty database and four classes are seeded
- [x] **P1-02** FastAPI skeleton: every contract route, envelope, error codes, JWT · @Gtechson ·
      closes when the queue consumer, the two detection routes and the reviewed statistics are real —
      that is `P2-05a`, `P2-05b` and `P2-05c`, and nothing else
      - delivered 11-11: the three checkpoints are in, so no route answers 501 by default any more —
        the two detection routes run the registered model, or say why it could not run
      - mounted by @FrozenYty on 11-06: envelope, guards, all 42 routes, 21 of them returning real data
      - **no route answers 501 by default any more** (11-11): `POST /api/detect/frames/{id}` runs the
        online model, and `POST /api/detect/batches` queues a task the worker consumes. It answers 501
        only when the database holds no frame yet, which is a state, not an unimplemented route. What
        remains of batch detection is `P3-01`'s acceptance - a 100-frame run, queryable progress, and a
        restart that resumes instead of losing the task - not the endpoint
      - **`POST /api/compare/frames/{id}` moved out of this task.** It needs *two registered model
        versions loaded at once*, which cannot exist before the improved models do; keeping it here
        would have made P1-02 unclosable until P4. It is now `P4-10`
      - the acceptance list for what remains is `docs/delivery/handover-en.md` §2.1
- [x] **P1-03** Capture module: open device, lock exposure, grab, score, persist · @FrozenYty · done
      when 20 frames are captured and file, score and `frame_id` all agree
      - verified on the arrival camera 11-10: 20 frames captured, and the run closed by confirming
        on disk that file, quality score and `frame_id` agree, exit 0
- [x] **P1-04** Thirteen static pages · @chemflowers · done when every page opens, uses mock data and
      shares one visual language
- [x] **P1-05** Test case draft against the 36 acceptance items · @IkeaFyj · done when each item has
      at least one case, marked not-yet-implemented — 49 cases in `docs/quality/test-cases-en.md`, all 36
      items covered, every case marked not implemented
- [x] **P1-06** Hardware arrival check · @FrozenYty · **narrowed 11-11**: the assembly half moved to
      `P3-17`, because `GATE P1` measures software (uvicorn, health, the tables, the pages) and a
      workbench task was holding it open. Nothing was dropped - the assembly is `P3-17` with the parts
      list intact
      - **camera.** `scripts/probes/probe_exposure.py --index 1` exits 0 on the arrival camera: 1080p, exposure
        lockable, 5 fps, 20 pinned frames inside a 0.5 % spread (11-10)
      - **panel and link.** The OLED at `0x3C` draws and answers, the serial command path works, and the
        five screens were driven over it without a button (11-10)
      - not verified here, and not claimed: the two LEDs, the button, the turbidity sensor, and the
        optical numbers - all of them are `P3-17`

- [x] **GATE P1** — `uvicorn app.main:app` starts on a clean machine, `/api/health` answers, 14 tables
      exist, 13 pages render · **passed 11-11**, all four criteria run rather than argued:
      `scripts/maintenance/init_db.py` exits 0 on an empty database, a real `uvicorn` process answers
      `{"status": "ok", "database": "ok", "routes": 47, "contract_routes": 45}`, the database holds the
      fourteen tables by name, and all thirteen templates answer 200

### P2 — vertical slice

- [x] **P2-01** Capture → detection, single frame · @FrozenYty @Gtechson · done when one call returns
      boxes with `model_version` and `latency_ms`
      - delivered 11-11: a frame posted through the capture route went through
        `POST /api/detect/frames` on the online baseline, and the response carried 20 boxes,
        `model_version` and a measured `latency_ms`
- [x] **P2-02** Result persistence and query API · @Gtechson · done when boxes land in
      `detect_object` and querying by `frame_id` returns them
      - delivered 11-11: detection writes the rows, the query route returns them with their counts,
        and a re-run replaces the automatic set instead of duplicating it (the policy is in
        `docs/data-model-*.md` §3.5)
- [x] **P2-03** Capture and review pages on real data · @chemflowers · closes AC-08, AC-13 · done when no mock data is left
      on those two pages
      - **evidence:** `tests/api/test_frames_filters.py` asserts the filtered totals and their intersection, which is AC-08; the class filter's effect on a count is asserted in `tests/api/test_api_skeleton.py` (AC-13).
- [x] **P2-04** Minimal review loop: delete, add, relabel · @chemflowers @Gtechson · closes AC-17 · done when the
      edit persists and the count updates without a page reload

      **Backend and model · @Gtechson**
      - **evidence:** `tests/api/test_hard_samples.py` drives a real review correction into the pool and back out again (AC-17).
- [x] **P2-05** Finish P1-02: detection, the queue consumer, reviewed statistics · @Gtechson · closes
      AC-05, AC-07, AC-10, AC-12 · three checkpoints, each its own pull request
      - delivered 11-11: 05a merged 11-10, 05b runs the online weights and writes the results, and
        05c checked the four `/api/stats/*` figures against those rows with a direct count on the
        same database
      - **P2-05a** the queue consumer, driven by synthetic `detect_task` rows — **no weights needed,
        start here**
        - delivered 11-10: `server/app/worker.py` claims queued tasks, advances `progress`, honours
          cancel, records a failure reason, and requeues stale rows on restart; the detector is
          injected, so this checkpoint never invents boxes
        - **P2-05b** the detection path — **unblocked 11-10**: `P2-06c` registered and activated
          the baseline weights, so the blocker that stood here is gone. It is the only part of this task
          that needs a trained model; the other two checkpoints run without one. Done when
          - `/api/detect/frames/{frame_id}` returns real boxes for whichever version is online, each with
            class, confidence and a normalised box, and the response carries `model_version` and a
            **measured** `latency_ms` - not an estimate, and the measurement's scope stated in a comment
          - the version is read from the `model_version` row, never from a path in the code; the
            delivered weight set is tracked under `models/`, which ADR 0013 decided on 11-11 and
            **P2-06d** delivered on 11-12
          - a missing model, a missing torch or a corrupt weight answers a stated error code with a message
            an operator can act on - **never an empty box list dressed up as a result**
          - `torch` and `ultralytics` are imported lazily: the server starts and serves on
            `requirements-server.txt` alone, and only the detection route reports the missing dependency
          - tests: a stubbed detector for the response shape and every failure code, plus one real-inference
            smoke test that skips **with a written reason** when no weights are present
          - delivered 11-11: the route runs the online weights loaded at start-up, writes `detect_object`
            and the task statistics, and answers boxes with `model_version` and a measured `latency_ms`;
            the queue consumer was given the same detector and the task's own inference parameters
      - **P2-05c** `/api/stats/*` verified against rows written by 05b, figures equal to the dashboard
      - **evidence:** `tests/api/test_api_skeleton.py` covers single-frame registration and its idempotency (AC-05); `tests/api/test_capture.py` covers quality scoring (AC-07); `tests/training/test_detect_real.py` measures the detection latency AC-10 bounds - it asserts the measurement is positive, and the three-second bound itself is `P3-10`'s (AC-10); `tests/api/test_params_live.py` proves a changed threshold binds new work (AC-12).
- [x] **P2-06** DUO dataset preparation and a first baseline run · @Gtechson · four checkpoints
      - the dataset is on the **training machine**, not on the lead's: `data/raw/DUO/DUO` (6671 + 1111)
        and `data/dataset` (5671 / 1000 / 1111). Nothing here is blocked by its absence elsewhere
      - **P2-06a** the split, and the script that produces it
        - **the split is 85:15 train/validation over the 6671 non-test images**, and DUO's official
          1111 stays frozen as the reported test set — `docs/quality/test-plan-en.md` §2 asks for validation at
          10–15 % and a frozen test set of at least 500 images, and this satisfies both
        - **`7:2:1` does not apply here.** It is the ratio of the *dataset-export feature* (FR-M4-04,
          SRS §5 table `split_ratio`), a different thing that the application writes at run time. The
          earlier wording of this task copied it onto the training split and was wrong
        - `scripts/data/prepare_dataset.py` needs `--seed` and a manifest; the grouping hash it already uses
          stays, because the test plan requires dropping test images that nearly duplicate training ones
        - the manifest is `tests/fixtures/test-manifest.txt`, one `filename md5` per line, committed — the test plan
          already promised it
        - delivered 11-10: `--seed` and `--manifest` are in the script; `tests/fixtures/test-manifest.txt` is
          committed with 1111 lines; a test fixes the real group sizes to 5671 / 1000 and the total
          7782. The on-disk split was not regenerated — the lead confirmed it is correct
      - **P2-06b** one baseline run recorded in `train_experiment` with every metric column filled
        - training runs on the GPU: install a **separate** environment with the CUDA build of torch.
          The runtime environment must not be touched, and a CPU run of four future experiments plus
          an ablation is not a schedule anyone can keep
        - delivered 11-10: YOLOv8n, 1800 train / 200 val, 30 epochs, seed 42; frozen test mAP@0.5
          0.770, mAP@0.5:0.95 0.561, mean recall 0.692, 499 fps, 3.14 M params; `train_experiment`
          row 1; weights under `runs/detect/data/models/baseline-e0/weights/best.pt`
      - **P2-06c** the weights registered and loadable through `model_version`, which unblocks `P2-05b`
        - delivered 11-10: `model_version` row 1 `v8n-E0-exploratory` is online; `scripts/maintenance/register_model.py`
          turns `metrics.json` into that row; a captured frame went through `POST /api/detect/frames`
          with the P2-05b branch and matched a manual run of the same weights
      - **P2-06d** the delivered weight set, in the repository as ADR 0013 decides, so that a clone can
        register it and run it
        - delivered 11-12: `models/v8n-E0-exploratory/` holds `best.pt`, `labels.txt` and
          `metrics.json`, all three tracked; `scripts/maintenance/init_db.py` registers the delivered version on a
          fresh database and puts it online, and `scripts/maintenance/register_model.py` stores the weight path
          relative to the repository root. `tests/training/test_delivered_weights.py` holds the layout and the
          class order without needing torch; `tests/training/test_detect_real.py` runs the delivered weights for
          real on this machine (3 passed, not skipped)
      - this is the **exploratory** run that gives the dashboard real numbers; the official E0–E4 stay
        at `P4-01..03` on the frozen dataset, and the difference is stated in the pull request
- [x] **P2-07** API contract tests for every route · @Gtechson · done when each P0 route has at least
      one test asserting status, envelope and payload shape, and the suite still runs without a
      database server

      **Frontend and interface · @chemflowers**

- [x] **P2-08** The capture page streams real frames · @Gtechson · delivered 11-11 (#154)
      - **the task was on the wrong lane.** Lane C had already built the client: `live.js` implements
        contract §7 in full and `tests/api/test_live_socket.py` holds it to the contract as text. The server
        had no WebSocket route at all, and that was the whole gap
      - `/ws/capture` answers §7: auth first, `auth_ok`, `4401` on a bad token, `4408` when no auth
        arrives within five seconds, `start`/`stop`, one binary JPEG immediately after its `frame`
        message, `detect` carrying `latency_ms` and `model_version`, `status` once a second. The
        adjacency is held by a send lock, not by timing
      - **inference runs in a threadpool**, one in flight at a time - awaited inline it would stall the
        other twelve pages for every connected tab
      - **no camera** (decided 11-11): the socket is served, the token validated, then closed with `1011`
        and a reason before `auth_ok`, and the client's own three-second timeout drives the fallback to
        REST polling. No synthetic frames. The close comes before `auth_ok` because after it the client
        only reports "closed" and never falls back
      - **known limit, moved to `P3-12`:** a socket that dies *after* `auth_ok` - a camera unplugged
        mid-demo - does not fall back at all
      - not decided here: live frames are not written to `media_asset` (`start` carries no site), there
        is no per-connection exposure lock or post-auth idle timeout, and the real detector over a live
        frame is not hardware-verified - no camera and no weights on this machine
- [x] **P2-09** Dataset export page against the real API · @chemflowers · closes AC-18 · done when a snapshot can be
      exported, listed and refreshed with no mock data, and the split counts match the server
      - **evidence:** `tests/training/test_datasets.py` asserts the grouping rule, the counts and the manifest (AC-18). **Two defects found while writing it, both in `server/`:** `GROUP_SECONDS = 10` is defined and never used - `_group_of` groups by the exact second, so a burst spanning two seconds still leaks across splits - and the list view omits splits with no frames while the export answers all three, so a page cannot render a zero row.
- [x] **P2-10** `api.js` tells the truth · @chemflowers · done when no `provisional` marker remains, a
      test fails if the word returns, and every exported function maps to a route in the contract
- [x] **P2-11** Sign-in against the real endpoint · @chemflowers · closes AC-01 · done when the login page calls
      `POST /api/auth/login`, stores the token, shows the server's own lockout message, and a 401 from
      any page returns the user to the form
      - **evidence:** `tests/api/test_api_skeleton.py` signs in against the real endpoint, counts a wrong password down and locks the account (AC-01); `tests/api/test_token_epoch.py` covers what a password change does to an issued token.
- [x] **P2-12** Loading, empty and failure states · @chemflowers · done when every page that calls the
      API renders all three states, and a killed server produces a message rather than a blank screen

      **Together**

- [x] **P2-13** Rehearse the P2 gate end to end · @FrozenYty · **delivered 11-29, reported by the
      lead**: a person who had not seen the system completed the P2 slice from a cold start twice in a
      row, each under two minutes. The two stopwatch values were not written down, and this tick records
      the rehearsal, not the gate: `GATE P2` is checked by its named checker per §5.3 · done when someone
      who has not seen the system completes the slice from a cold start in under two minutes, twice in a
      row
- [x] **P2-14** Requirements traceability matrix over every prototype screen · @chemflowers · done
      when each screen in `web/templates/` has rows in `docs/traceability-en/zh.md`, every referenced
      screenshot exists in the repository, and every requirement id it cites exists in the SRS
- [x] **P2-15** Answer contract §7's three open questions · @Gtechson · unblocks `P2-08` · done when
      §7 states how the socket authenticates, how a binary frame is correlated to its `frame_id`, and
      where that frame's quality score is carried — all three, in the contract, before the route exists
- [x] **P2-16** Hold `live.js` to contract §7 · @chemflowers · done when the socket sends the token in
      the first `auth` message rather than the query string, handles `4401` and `4408`, and a test fails
      when the client and §7 disagree about a message type or a field - the mirror of
      `tests/api/test_api_js.py`, which is what keeps the REST client honest

- [x] **P2-17** The PC side of the rig link · @FrozenYty · delivered 11-10; the architecture
      draws `MCU -. serial .-> CAP` and no task implements it · done when the server opens the port,
      keeps it alive with `CMD PING` every two seconds, turns an `EVT TRIGGER` into a capture, answers
      with `CMD RESULT`, and surfaces `EVT SCREEN`, `EVT TIMEOUT` and `EVT STRAY RESULT` in the log
      - the keepalive is not decoration: without it the rig declares a healthy idle system offline after
        ten seconds, and waiting for a button is what the rig does most of the time

- [x] **P2-18** One page name per page · @chemflowers · the SRS table and the traceability matrix
      already carry the new names (SRS V1.11); the interface still says the old ones · done when
      - **the menu, both page titles and the traceability matrix agree with SRS §5.2 for all thirteen
        pages.** The scheme is object plus action, four characters where the language allows, no "page"
        suffix, no conjunction; the names themselves are the §5.2 table, which is the authority
      - **a test enforces it**, comparing `layout.js` labels, each template's title, SRS §5.2 and
        `docs/traceability-en/zh.md`. Four lists that are only checked by eye drift; the drift is what
        this task exists to undo
      - **`frame.html` and `frames.html` stop differing by one letter** - they are the result detail and
        the image browser, and a one-letter difference is a wrong-file bug waiting to happen
      - **the copy review closes**: sidebar group names, statistics subtitles, dashboard KPI prefixes,
        applied or rejected with a reason
      - **the `P-xx` eyebrow leaves the twelve page headers**; the screen-to-SRS anchor now lives in the
        traceability matrix
      - **nothing regresses**: the page tests pass and every existing control survives

- [x] **P2-19** Two documents that disagree with the code, in other lanes · @Gtechson + @IkeaFyj ·
      found by the 11-10 audit, left alone because fixing another lane's document inside this diff is the
      habit the handover forbids · done when
      - **`docs/api-contract-en/zh.md` §5** documents `from=`/`to=` on `GET /api/frames`; the route reads
        `start`/`end`, and an undeclared query parameter is silently ignored, so a filter written from
        the contract returns unfiltered data (lane B)
      - **`docs/test-plan-en/zh.md`** names `scripts/evaluate.py` as the model-evaluation tool and
        describes `tests/fixtures/` as holding three JPEGs; neither exists - metrics come out of
        `train_baseline.py`, and the tests synthesise their frames (lane D)

- [x] **P2-20** An environment that can run inference · @Gtechson · unblocks `GATE P2`, `P2-13`,
      `P3-10` and `P4-10` · **delivered 11-27, statement corrected 11-28**: runbook section 4's three
      commands, into a throwaway conda environment built from `requirements.txt`, ran
      `tests/training/test_detect_real.py` to **3 passed, 0 skipped** - on top of this checkout's git-ignored
      `data/app.db` (one online `model_version` row) and a frame it already carried. Section 4 now names
      those four prerequisites, so a missing one is a skip that names it; a clean clone has neither and
      skips 3/3 until a frame is captured · done when
      `pip install -r requirements.txt` into a fresh environment makes
      `python -m pytest tests/training/test_detect_real.py -o addopts="" -q` **run and pass** instead of skip, and
      the command is written down as a step rather than discovered per machine
      - `requirements.txt` already pins `ultralytics`; **no new dependency file is needed** - the path
        existed and nobody had walked it, which is why the weights could be delivered, tracked and
        registered while the machine still refused to load them
      - the environment is the `aquavision` conda environment, built once per machine outside the
        checkout so it needs no ignore rule; the server environment stays light, which is ADR 0011's
        argument, and the training environment is never installed into
      - the evidence may come from any machine - the training machine already has the stack - and the
        demonstration machine gets it by following the step, which is `P3-23`'s runbook
      - the three skipped tests in `tests/training/test_detect_real.py` are the only evidence that inference
        works at all; while they skip, `GATE P2` is a claim rather than a demonstration
- [x] **GATE P2** — from a cold start, someone who has not seen the system completes the slice in
      three minutes, no restart, no manual database edit · **ticked 11-29 on the lead's report**, with the
      annotation the report requires: it was reported by Tianyu Yao, the project's overall lead; **on his
      instruction the gate is ticked on his report**, and **@IkeaFyj, the checker §5.3 names, has not
      signed** - the absence is recorded rather than filled in. The rehearsal under the gate (P2-13) is
      the same report: a person new to the
      system completed the slice from a cold start twice in a row, each under two minutes, with no
      restart and no database edit; the gate's own three-minute bound is met by that measurement. The
      stopwatch values were not written down, so this tick rests on the report, not on a log
      - **its prerequisites are part of the gate, because they are what makes it passable:** the
        delivered weights are tracked and registered (`P2-06d`, done), a machine that can load them
        (`P2-20`), and real targets in front of the camera. Two of those three were invisible when this
        line was written, so the gate read closer than it was

### P3 — breadth

- [x] **P3-01** Batch detection, the pool and progress · @Gtechson · closes AC-11 · done when a
      100-frame task completes, progress is queryable while it runs, and a restart mid-task resumes
      it rather than losing it
      - **delivered 11-11** (#145, #146). `tests/api/test_batch_acceptance.py` runs a 100-frame task to
        done, polls `GET /api/tasks/{id}` while it is in flight, and cuts a run short before restarting
        it through `Worker.start()`, after which the task resumes and finishes with one box per frame.
        The mid-flight assertion **was shown red** before it was trusted: with the worker's progress
        write frozen the readings sit at `('running', 0)` and the failure prints that series
      - **the pool defect found while verifying it is closed by ADR 0012** (#146). A task is assigned its
        frames at creation and claims them by compare-and-swap, in the new `detect_task_item` table, so
        the work list is fixed rather than re-discovered. The measurement that exposed it - two tasks,
        `workers=2`, `asset_count=10` each - now reports `OVERLAP: 0` in `tests/api/test_batch_pool.py`,
        where a barrier makes the race deterministic instead of occasional. A frame the model finds
        nothing in finishes with `box_count=0` and is not picked up again by the next task
      - **not covered here:** the 100-frame run uses an injected stub detector, so it proves the queue
        and not the weights. The real-inference path is `tests/training/test_detect_real.py`, which skips without
        `ultralytics` on this workstation
- [x] **P3-02** Statistics dashboard · @chemflowers · closes AC-19, AC-20, AC-21 · **delivered 11-29,
      AC-20 closed**: `GET
      /api/stats/sites?basis=&days=` returns the day-by-site matrix and the per-site ranking from one
      query, so the heat map and the ranking cannot disagree; the statistics page draws a hand-rolled
      SVG heat map with the value in every cell, a ranking table from the same ordered rows, a
      per-day drill-down on a row or cell click, and an empty state in both the chart and the table.
      The route moved the contract to 49 REST operations, `contract_routes`, the permission matrix,
      the design/handover prose and the demo script's question 9; AC-20 is closed in the acceptance
      checklist and TM-089 is Done/Done/Done in the traceability matrix. `tests/api/test_stats_windows.py`
      holds the aggregation (both bases, window edges, matrix rows summing to the ranking, dense-first
      order, empty payload, contract row) and `tests/web/stats_view.mjs` holds the page (heat-map order
      equals ranking order, cell counts, drill-down, empty view, demo route); the page suite ran 152
      passed · done when the four
      charts render from `/api/stats/*`, the basis switch changes both the figures and the caption,
      and the empty site shows an empty state rather than a blank chart
- [x] **P3-03** Model versions and activation · @Gtechson · closes AC-23, AC-24 · **delivered 11-12**:
      `tests/training/test_model_activation.py` calls `POST /api/models/{id}/activate` for the first time - two
      activations leave exactly one online row and the previous one at status 2; a version missing
      `map50` or `map50_95` is refused with `40901` and writes no audit row; an unknown id answers
      `40401`; the already-online version answers `40901`; observer and analyst answer `40301` while
      algo and admin pass. AC-24 is checked through the API: a task created after an activation records
      that version, and activating the earlier one again (the rollback) switches new tasks back to it.
      The single-frame route's response carries `model_version` and its task records
      `model_version_id` (a stub detector; the real weights are `tests/training/test_detect_real.py`)
      - with the route's exclusivity and metrics rules disabled the file reports
        `assert ['v8n-E0-candidate', 'v8n-E1-candidate'] == ['v8n-E1-candidate']` and `200 == 409`
      - the AC-23 conflict went to the user rather than being decided here: the SRS demanded a refused
        duplicate while `scripts/maintenance/register_model.py` updates in place and `scripts/maintenance/init_db.py`
        re-registers on every run. **Decided: keep idempotent registration**; AC-23 now states the
        outcome - a version name always has exactly one row and re-registering updates it (SRS V1.13)
- [x] **P3-04** Account management · @Gtechson · closes AC-03, AC-04 · **delivered 11-12**: `POST
      /api/users` exists - until today an administrator could disable, restore and reset, but not
      **create**: the only account a fresh database ever had was the one `scripts/maintenance/init_db.py` writes.
      The route takes name, phone, role and either an initial password or none (the server then
      generates one and returns it exactly once), refuses a duplicate username, phone or email with an
      "already exists" message, and records who created it. `tests/api/test_accounts.py` holds AC-03 end to
      end: the new account signs in; a duplicate phone is refused with the message the acceptance
      names; disabling ends the session the account was already holding, refuses the next sign-in and
      leaves its history readable through the log route; restoring lets it in again; and disable and
      restore both carry before and after in the log. The contract gains the row (46 operations now) and
      the permission matrix gains the pair
      - `GET /api/health`'s `contract_routes` and the tripwire in `test_api_skeleton.py` both moved with
        it - the check exists because the count stayed at 42 while the contract grew to 44 once
      - **"the first sign-in after a reset forces a change" is not implemented**: FR-M1-03 lists it as a
        business rule, AC-03 does not name it, and it needs a column and a password-change route -
        recorded here rather than guessed at
- [x] **P3-05** Review canvas: drag, zoom, add, delete · @chemflowers · closes AC-15, AC-16 ·
      delivered 11-11 (#137 zoom, #150 the version panel)
      - drag, select, draw and delete were already there; zoom (`#137`) changes the stage's real width
        inside a scrolling viewport, **never a CSS transform**, and `tests/web/test_review_canvas.py` runs the
        real `canvas.js` under Node, checking the coordinate conversion at two zoom levels
      - the version panel (`#150`) lists a frame's versions and restores one through the `P3-16` routes.
        Its decisions are pure functions in `web/static/js/versions.js`, run under Node by
        `tests/web/test_review_versions_page.py` rather than asserted by grepping the page
      - **a refused rollback returns before the two lines that write to the canvas**, which is asserted
        as an ordering: `409` is a normal outcome, shows the server's rule sentence, keeps the selection,
        and says the canvas was not touched
      - the panel's state-by-event matrix (idle / open / selected / confirming / restoring against open /
        select / confirm / cancel / Esc / a second click while restoring) is complete, every cell filled
        or marked ignored - it is in the #150 description
- [x] **P3-06** Demo mode · @FrozenYty · **supports** AC-36 - the live chain that AC-36 actually
      describes is closed by `P2-13` and the gate, not by this task · delivered 11-11 (#152)
      - **one action resets the data.** `POST /api/demo/reset` empties the ten business tables and the
        stored frame files, and answers with a per-table count, the number of files actually unlinked and
        the model still online - a boolean would make the operator trust the reset instead of seeing it.
        The page's control is on P-13 behind a typed `RESET`, and states what it deletes **and what it
        keeps** before it is pressed
      - **the endpoint cannot fire by accident.** Admin only, gated on `AV_DEMO_ENABLED` which defaults
        off, and when it is off the answer is **404, not 403** - a data-wiping route should not tell a
        prober it exists. The gate runs before the role check
      - **the rehearsal state is the kept state**: `model_version` stays online, `species_dict` stays so
        the model's class order can be validated, `sys_user` stays because deleting the caller's own
        account mid-request is a lockout. Tests assert the business tables empty **and** those four
        survive, and that a reset deployment still logs in afterwards
      - **"hides debug output" is satisfied by leaving no trace of the previous run**, and that is the
        reading this task was closed on: every count is zero after a reset, so no page shows a leftover
        figure, and the prototype notice appears only under `?mock=1`, which a rehearsal against the
        server never uses. If a future surface starts printing developer detail on a page, this bullet is
        where it should be caught
      - **prototype-mode parity is restored.** `?mock=1` answers both review-version routes from the
        tab's own recorded reviews - an empty list for a tab that reviewed nothing, never fixture entries
        presented as history - and answers the reset against its own store. That work exposed three mock
        id generators that assumed a non-empty list
      - **not covered:** the reset does not stop a running worker, so it assumes a rehearsal starts from a
        still system. Resetting mid-batch can leave the worker writing rows just deleted; `P3-12` is where
        that belongs if it ever bites
      - **evidence:** `tests/api/test_demo_reset.py` and `tests/web/test_mock_demo.py` cover the reset's refusals and its kept state; AC-36's live chain is `P2-13`'s.
- [x] **P3-07** Report generation and history · @chemflowers · **delivered 11-28**: Markdown reports
      from the dashboard's own counting queries, a history filtered and paged by the server, a stored
      document served as a download, and an equality test that pins the report's figures to the
      dashboard's for the same seven operating days · closes AC-22 · done when a report is
      generated as Markdown from the same queries the dashboard uses, its figures equal the dashboard,
      and the footer carries the model version and the basis — **not Word or PDF; SRS V1.6 settled that**
      - **11-28: the two service gaps the review left open are closed.** `GET /api/reports` now filters
        by `from`/`to` (operating-zone days, overlap on the stored instants), `template` and `basis`, and
        `total` counts the filtered set, so the page no longer fetches the whole archive; `GET
        /api/reports/{report_code}/file` serves the stored Markdown as an attachment, with `generating`
        → `40901`, `failed`/unknown/missing → `40401`, and a stored path outside the data root refused.
        `tests/api/test_reports_route.py` (12 cases) and `tests/web/report_preview.mjs` fail on the old code (8 of
        10 route cases). TM-096 now says the control exists, and the contract's route table and both
        design and handover documents move from 47 to 48 routes.
      - **11-28, AC-22 closed by a shared-query test:** `_figures` was a second copy of the dashboard's
        queries with an inclusive upper bound. `stats.py` now exports `species_counts` and
        `quality_counts` over the same `[start, until)` window, and the report calls them, so the
        module's "the same queries" claim is literal. `tests/api/test_report_dashboard_agree.py` freezes the
        clock, previews a report for the last seven operating days and asserts frames, rejected, rate
        and every per-class count equal the dashboard's, including frames at both window edges; on the
        old code it fails with `the report counted 5 frames at the exclusive end, the dashboard counted
        4`. The contract now states that an instant period's upper bound is exclusive.
- [x] **P3-08** Retention cleanup and reference nulling · @FrozenYty · **delivered 11-27**:
      `scripts/maintenance/cleanup_retention.py` previews by default and acts under `--apply`. It deletes an expired
      thumbnail, nulls the reference that pointed at it, and prunes `frames/live/`; it never touches a
      `file_path` original and prints every action. `tests/system/test_cleanup_retention.py` holds seven cases
      on a temporary data root, and runbook §11 is the operator's page · closes AC-09 · it is the file
      lifecycle of the data root, which is lane A's, not database logic · done when the
      cleanup job removes intermediate files older than the retention period, nulls the references,
      never touches originals by default, and reports what it deleted
- [x] **P3-09** Parameters, monitoring and messages · @Gtechson · closes AC-28, AC-29 · **delivered
      11-12**: `sys_message` finally has a writer. `server/app/notify.py` writes one message per event
      and collapses the same type and object inside an hour - the requirement's own rule - in its own
      session and with its errors kept out of the caller's way, so a message can never block the capture
      or the task it reports on. The three events FR-M8-02 names are wired: a frame that could not be
      stored, a task that failed, and a report that finished. `tests/web/test_messages.py` reads the unread
      count back through the API: one message for three failing frames in one session, a second for
      another session, nothing added when the same task fails twice inside the hour, and a read
      message clearing the count. `GET /api/monitor` now reports the failure rate and carries a `note`
      when the disk passes its threshold; `tests/api/test_monitoring.py` pins AC-28's two sentences - a
      batch moves the queue figure, and 95 % reads `crit` with a note
      - the parameter half of this task moved to `P3-19`; what was left here was monitoring and the
        message store, and the store had a table, a list route and a mark-read route with **nothing
        that ever wrote a row**, so the unread count was permanently zero
      - "messages kept 30 days" is the same business rule's other half and belongs to `P3-08`'s cleanup
- [x] **P3-10** Performance budget, measured · @FrozenYty · **delivered 11-28**: a committed script
      (`scripts/maintenance/measure_performance.py`) seeds NFR-P-05's design capacity - 100,000 image assets and
      5,000,000 detected objects, plus 200 batch tasks and 100,000 task items - in a throwaway SQLite
      database and times the four paginated list routes in-process and the real single-frame route 100
      times. Measured: list P90 12.8 / 9.0 / 143.8 / 7.6 ms per route (worst 143.8 ms, budget 2,000);
      single-frame median 71.1 ms, P90 87.6 ms (budget 1,500), on a CPU (`torch 2.15.0+cpu`) - so the
      deployment GPU run is the acceptance run, and this CPU pass is its lower-bound evidence · closes
      AC-34 · done when a committed script
      measures single-frame latency and the list endpoints' P90 against a database at design capacity,
      and the numbers are pasted into the pull request — a claim is not a measurement
      - **the first run found a major defect and this delivery fixes it:** `/api/hard-samples` measured
        **357,241 ms** per request at capacity because the pool's filter, grouping and ordering scanned
        the five-million-row table with no covering index. `detect_object` now declares
        `(hard_flag, review_status, frame_id, hard_reason)`, `init_db` creates missing indexes on an
        existing database as well (`ensure_indexes`, pinned by two tests in `tests/system/test_init_db.py`),
        and the re-run measured 143.8 ms P90. `/api/datasets` is named as skipped: a list route with no
        page/size to time.
- [x] **P3-11** The permission matrix, negatively tested · @Gtechson · closes AC-02 · **delivered
      11-12**: `tests/api/test_permission_matrix.py` holds a (method, path, allowed roles) table derived
      from SRS Table 2-1, FR-M1-02 and the contract's own sentences, and exercises all four roles
      against every mounted route in both directions - a refused pair answers 403 with `40301`, an
      allowed one never answers 401 or 403, so an implementation that refuses everything fails. Every
      refusal must write exactly one `forbidden` row, and a route mounted without a row in the table
      fails the test rather than escaping to the next audit
      - the table collided with the code once: `DELETE /api/hard-samples/{frame_id}` had no guard, so
        an observer could take a frame out of the sample library. Table 2-1 gives the library to the
        analyst and the engineer and FR-M4-03 gathers it "for the algorithm staff", so the route now
        carries `SAMPLE_ROLES`; without it the matrix reports `observer was not refused DELETE
        /api/hard-samples/missing: 404`
      - the other direction was shown as well: making `GET /api/frames` admin-only makes the same
        test report `observer/analyst/algo was refused GET /api/frames`
- [x] **P3-12** Failure and recovery · @FrozenYty · **delivered 11-29**: the audit found two of the
      three already built and proven - an unreachable database answers 50001 with the cause and the next
      step (`tests/web/test_failure_messages.py::test_an_unreachable_database_answers_with_an_actionable_message`)
      and a full or unwritable data directory answers 50001 naming the frame that was not stored and what
      to free or move (`::test_a_full_disk_says_the_frame_could_not_be_stored`,
      `::test_an_unwritable_data_root_names_the_permission`), with every page rendering those 500
      envelopes through the one loader (`tests/web/page_failures.mjs`). The third - a killed or disabled
      worker - was reported by `/api/monitor` but drawn on no page, so `admin.html`'s monitor tab now shows
      `worker.problem` as an alert above the queue/disk cards
      (`::test_the_admin_monitor_renders_the_worker_problem`,
      `::test_a_dead_worker_is_reported_with_the_tasks_it_is_not_advancing`,
      `::test_a_disabled_worker_is_named_as_the_cause`). The inherited gap is closed:
      `web/static/js/live.js` reported `closed` and stopped when the socket died after `auth_ok`; it now
      hands the session to the existing REST poll loop, reports the same `polling` state the start-up
      timeout path uses, keeps the last frame on screen, and excludes deliberate closes (user stop, page
      hide, 4401/4408). `tests/api/test_live_socket_fallback.py` + `tests/api/live_socket_fallback.mjs` fail on
      the old code (a post-auth close came back as `closed`, no fallback); `tests/api/test_live_socket.py`
      holds the new branch and the page guard. **Bench 11-29:** the service on `AV_RIG_PORT=COM5`
      survived an unplug/replug (gap at 14:54:02, back at 14:54:45) and the `rig-ble` service survived a
      board reset with no unplug (gap 15:00:23, back 15:00:28) - neither needed a restart · covers the
      states between AC items · done when a
      killed worker, an unreachable database and a full disk each produce a message the operator can
      act on, instead of a blank page or a stuck spinner
      - **inherited from `P2-08` (11-11):** the capture socket's fallback to REST polling is driven by
        the client's three-second timeout, so a socket that dies **after** `auth_ok` - a camera unplugged
        mid-demo - surfaces as "closed" and the page stops updating instead of polling. Fixing it needs
        `live.js` (lane C), so it belongs here rather than in the websocket task
- [x] **P3-13** Scheduled capture · @FrozenYty · **delivered 11-29**: `server/app/schedule.py` is one
      thread beside the queue, off unless `AV_SCHEDULE_ENABLED=1` (interval ≥5 minutes, count, frames
      per batch, site). A firing runs the capture module's own `CaptureSession` - files, scores and
      manifest - then writes one `sys_log` row (`action=batch`), so a scheduled and a manual capture
      cannot drift; a device that cannot open marks that batch `batch_failed` with its reason, sends a
      `capture_failed` message and the schedule goes on, the failed firing still counting as one of N.
      Progress is one `sys_param` row (`capture_schedule`) written after every firing, so a restart
      resumes at the next due firing, never from zero and never past the count; a changed plan starts a
      new one. `tests/api/test_schedule.py` (8 cases) proves the spacing on an injected clock, the
      multi-frame batch, the failed-device path, the resuming restart, the changed-plan reset, the
      off-by-default settings, the lifespan start/stop and the prompt stop. Scheduled frames are
      capture sessions (files, scores, manifest, audit row), not `media_asset` rows - registering them
      in the queue is the REST capture path's job and is not claimed here · closes AC-06 · the capture
      schedule belongs with the capture module and needs no model and no training · done when a
      schedule of N captures every M minutes produces exactly N batches, a run whose device is
      unavailable is marked failed with a reason, and the schedule survives a restart
- [x] **P3-14** Result export · @chemflowers · closes AC-14 · done when a result set exports as CSV with
      one row per box, the row count equals the page's count, and Chinese class names open correctly in
      Excel — the encoding is the part that usually breaks
      - escaping is tested as a pure function: a class name or note containing a comma, a double quote and
        a newline each survive a round trip
      - an empty result says so **instead of downloading an empty file**
      - the filename carries the frame id and a timestamp, so two exports are distinguishable
      - **evidence:** `tests/web/test_result_csv.py` covers the escaping round trip, the row count and the empty result (AC-14).
- [x] **P3-15** Species dictionary and per-class thresholds · @chemflowers (page) + @Gtechson (server) ·
      closes AC-26 · **server half delivered 11-16**: `species_dict.conf_thr` is read now. Both detection
      entries take the floors in force when the job starts - the worker for a batch task and
      `/api/detect/frames/{frame_id}` for a single frame - the model is asked for the lowest of them (a
      detector never returns a box it was not asked about, so a floor *below* the job's own value has to
      lower the ask to mean anything), and each box is then held to its own class's floor.
      `tests/training/test_class_thresholds.py` holds AC-26's two sentences: a class floor raised to 0.80 costs a
      new job that class while the finished job's rows are untouched, a floor lowered to 0.20 is what the
      model is asked for, and the single-frame route applies the same values. `PATCH /api/species/{code}`
      refuses an edit the labels contradict (`40901`, naming the disagreement), which is the other half
      of AC-26
      - **spans two lanes as written.** The page is lane C's; applying a threshold to new jobs and
        refusing a class code that disagrees with `labels.txt` are both in `server/`, which is lane B's
        and read-only for C. Agree the split with lane B before starting, rather than in review
      - the data already supports it: `species_dict.conf_thr` exists and **nothing reads it** -
        `detect.py` passes the caller's `conf_thr` straight to the model
      - **the server half is smaller than it was when this was written:** `P3-19` delivered
        `server/app/params.py`, so a per-class threshold has a place to be read from rather than needing
        a new mechanism, and refusing a class code that disagrees with `labels.txt` is one comparison
        against the delivered file

      - C-lane frontend delivered separately: four-class ordering, API-aligned 0..1/two-decimal validation, and unknown-code refusal are exercised by `tests/web/test_species_threshold_ui.py`.

- [x] **P3-16** Review versions and rollback · @Gtechson · **unblocks `P3-05`** · delivered 11-11 (#148)
      - `GET /api/review/frames/{frame_id}/versions` lists each entry newest first with its action, time,
        author, and the box count before and after, read from the JSON `sys_log` recorded rather than
        recomputed from the boxes that survive now. No storage was added
      - `POST /api/review/frames/{frame_id}/rollback` restores a chosen entry's `after_value` as a **new**
        version and writes its own history row, so the rollback is in the record. Boxes leaving the set
        are marked `review_status = 3`, never deleted (AC-15). A rollback to the current set is refused
        as a no-op so the timeline is not filled with empty entries
      - the rule that turns a box list into rows was **extracted from `submit` into one shared helper**
        rather than copied, so the two paths cannot drift
      - nine tests in `tests/api/test_review_versions.py`, asserting the restored **classes and coordinates**
        rather than a count; the contract table, both contract documents and `/api/health`'s
        `contract_routes` moved together, 42 to 44, and that field is now tied to the table by a test
- [x] **P3-17** Rig assembly and its optical numbers · @FrozenYty · **delivered 11-29**: the board was
      flashed with `rig-serial` (it had been carrying the BLE build, so the UART was silent and the
      first PING failed - the bench found that, not a datasheet); `test_rig_link.py --port COM5`
      then answered `EVT PONG`, the boot banner reported `EVT I2C 3C`, `--scan` found `3C OLED` and
      passed, and the four-digit display's self-test, the `READY` face and its button-driven
      `CAPTURING/PASS/RETAKE` screens were seen on the panel (`--answer` answered 46 presses, both
      verdicts exercised). The over-long-line regression passed on the same cable: 96 `X` plus
      `CMD PING` in one write drew no `EVT PONG`, then a clean `CMD PING` did. The optical half is
      recorded in its own bullet below. No part of this task is owed now · split out of `P1-06` on 11-11 ·
      the part still owed is the panel's **four-digit display module**. **The segment resistors are no
      longer owed**: the **330 Ω** parts were fitted on 11-16, one per segment - the value the purchase
      list has always held, which is now the design value as well. The
      button is not owed: it was on the bench on 11-13, when a miswired press reported itself as a
      brownout. A 12 V adapter with a buck module
      was procured 11-11 and replaces the earlier dead end - the board has no 5 V output - but it is
      untested until the bench session
      - **power settled 11-13, against the boards that actually arrived: one 12 V adapter into the MB-102
        with one rail jumper on 5 V and the other on OFF, feeding only the 5 V side** - which was the LED
        anodes, and which since 11-14 **has no load at all**: every pin the four-digit display uses is a
        GPIO, so the controller's USB cable is the only supply the panel needs and the 5 V rail is measured
        once and then left alone.
        The controller stays on its USB cable, which is also the serial link, and its own
        `3V3` pin feeds the OLED, so there is one 5 V domain, one 3.3 V domain and
        one ground. The buck module bought on 11-11 is a spare rather than the plan. The module carries its
        own 5 V regulator, so the pass-through risk is smaller than feared, but the rail still gets measured
        before anything is plugged into it
      - the board is an **ESP32-S3-N16R8**: 8 MB of octal PSRAM takes **GPIO33 to GPIO37**, none of which
        this project uses, and the serial link comes from the **COM** USB-C port because the firmware sends
        `Serial` to UART0 (`ARDUINO_USB_CDC_ON_BOOT=0`)
      - **the BSS138 level shifter was removed on 11-14**: with it in circuit 3 of 20 register reads
        failed, without it 20 of 20 answered, so the bus runs straight from GPIO8/9 to the OLED and nothing
        on it is a 5 V part
      - **the sensor's replacement changed twice on 11-14, and the second one is the panel.** First a
        ten-lamp bar on GPIO 10-18 and 21, wired like the lamps; then **the four-digit seven-segment
        display**, which is what `config.h` and `main.cpp` implement: segments A-G on GPIO 3 and 13-18
        through 330 Ω each, digit commons 1-4 on GPIO 5, 6, 7 and 10 direct, one face per screen, the
        faults as `Err0`-`Err3`, and the multiplexer in a hardware timer. The bar never shipped, and **the
        pins the three lamps sat on are the display's commons**
      - **a third lamp, added 11-13 and retired 11-14: blue on GPIO7**, covering every screen the two
        verdict lamps did not, so
        a completely dark panel meant no power. Without it, `Ready`, `Capturing` and `Offline` had no lamp
        at all and a healthy idle rig looked exactly like a dead one. Blue was steady when idle, blinked
        slowly (500 ms) while a capture was in flight and fast (150 ms) when the link was gone, because
        "busy" and
        "broken" are different questions. The verdict lamps were **white for `Pass` and red for `Retake`**,
        both steady while their screen was shown, and they were lit by the pin sinking them rather than by the
        pin driving them. **All three went with the display**, whose commons are those pins; what the change
        left behind is the rule they were built on - **every screen has a face, `OFFLINE` included**.
        Firmware, SRS table 2-3, the wiring table, the firmware README and a new section 10 of the state
        machine all moved together for the lamps, and for the display again, and **the firmware compiles**
        under the pinned toolchain
      - done when `python scripts/probes/probe_rig.py --index N --minutes 10` reports the three numbers the
        design fixed - left/right brightness ratio >= 0.7, a 5 cm target 45-300 px at 640 input, no
        flicker - and
        `python scripts/probes/probe_rig_link.py --port COM<n> --scan` finds `3C` for the OLED. **The scan tool
        was added 11-13**: until then `CMD SCAN` existed in the
        firmware and nothing on the PC could send it, so that half of the acceptance had no way to run.
        It expected `49` beside `3C` until 11-14, when the sensor left and the expectation went with it
      - **optical half measured 11-13, ahead of assembly**: on the camera alone, 2 minutes, no rig
        lamp - brightness ratio 0.809 (floor 0.70) and frame-to-frame drift 2.2 % (ceiling 5 %) pass;
        the 5 cm target reads 0 px because it is not in the water yet. The official numbers still
        need the ten-minute run on the assembled tank
      - **optical half officially measured 11-29 on the assembled tank**, with the USB lamp on USB,
        both polariser sheets fitted and the lens side locked at extinction, and a 5 cm square target
        against a dark background: `test_exposure --index 0` passes (1920x1080, exposure writes and
        reads back, 20-frame spread 0.0 %, 5 fps) and `test_rig --index 0 --minutes 10` exits 0 with
        left/right ratio **0.891**, target **75 px** and ten-minute drift **3.8 %**. The camera
        enumerated as index 0 that day (it had been index 1), which is why the acceptance now names
        the index as a variable. Still owed on this task: the panel's four-digit display module and
        the I2C scan that must find `3C` through the controller - both need the assembled rig, not the
        tank alone.
      - **`P4-07`'s rehearsals cannot start before this is done**, and neither can the optical half of
        `P1-06`'s original acceptance
- [x] **P3-18** The time basis: one zone decides every calendar question · @Gtechson · with **ADR 0014** ·
      closes the date half of AC-08 · **delivered 11-12**: `server/app/timebase.py` owns the arithmetic,
      `AV_TIMEZONE` defaults to Asia/Shanghai, and `tests/api/test_time_basis.py` pins a local 00:00:00 and
      23:59:59 inside their own day, the next day's 00:00 outside it, the exact offset on every emitted
      timestamp, and the same frames landing differently under `AV_TIMEZONE=UTC` - proving the setting is
      read rather than `+8` baked in
      - today the filter builds a naive date and compares it to a naive-UTC column, so an operator's
        03:00 capture on 2 November is absent from its own day. The contract said "the server time zone";
        nothing in the process knew a zone
      - the work is the module ADR 0014 names, not a patch at the filter: the statistics buckets, the
        report periods and the retention cutoff all use it, or they will disagree within the month
- [x] **P3-19** Parameters take effect at the next decision point · @Gtechson · with **ADR 0015** · closes
      AC-27 · **delivered 11-12**: `server/app/params.py` is the one accessor - the stored value, the
      configured default when the row is absent, a stated TTL, and a declared range per parameter, which
      the page and the accessor both read. The worker decides at each claim how many tasks may run: with
      the check removed `tests/api/test_params_live.py` reports
      `AssertionError: 2 tasks ran at once under a limit of 1`, and with it in place the same test sees
      one at a time while the tasks created before the change finish untouched. `quality_threshold` is
      read when a frame is judged, `camera_index` when a device is opened, `detect_interval_ms` when the
      live feed starts, and `/api/monitor` reports the limit in force rather than the start-up one. An
      out-of-range value is refused with the project envelope (`40001`) and no row is written
      - `sys_param` was written, audited and read by nobody; the consumers read `Settings` cached at
        process start, so the page edited a copy nobody consults. The page's own toast already promised
        that a change binds new jobs - until this delivery that sentence was false
      - a concurrency of zero genuinely stops detection, so the range is enforced on write **and**
        ignored on read, and `retention_days` has no consumer until `P3-08` reads it
- [x] **P3-20** Two gaps from the audit with no other home · @Gtechson · **delivered 11-12**: both were
      put to the user rather than decided here, and both were implemented rather than reduced
      - **the capture surface is local now.** `GET /api/cameras`, the three `/api/capture/sessions*`
        routes and `/ws/capture` refuse a peer that is not `127.0.0.1`/`::1`: the HTTP routes answer
        `40301` and write the refusal to `sys_log`, authentication still runs first so an unauthenticated
        call stays the 401 FR-M1-02's acceptance names, and the socket is refused at the handshake.
        `tests/api/test_capture_local_only.py` holds it; six existing fixtures now state that their client is
        on the machine, because the guard has no test-runner bypass (`testclient` is not loopback)
      - **a password change retires issued tokens.** `sys_user.token_epoch` (fourteen columns now) is
        carried as an `epoch` claim in every token, `load_user` refuses a token carrying an older value,
        and `POST /api/users/{id}/reset-password` bumps it. `tests/api/test_token_epoch.py` shows the old
        token answering `40101` after the reset while the administrator's own session keeps working. The
        SRS records the column at V1.14 and the data-model tables follow in both languages
- [x] **P3-21** The interface reads time the way ADR 0014 says · @chemflowers · follows **ADR 0014** · done
      when no page re-derives a date from the browser's zone, and a report period is not a hardcoded offset
      - `web/static/js/ui.js`'s formatter rebuilds every timestamp in the **browser's** zone, so a reviewer
        outside UTC+8 reads one date on the dashboard and another in a filtered list, each correct by its
        own rule. Eleven pages use it
      - `home.html` builds its trend axis from the browser's `new Date()` instead of the `date` the
        statistics route already returns in the operating zone, so the chart can be a day off across a
        boundary
      - `reports.html` hardcodes `T00:00:00+08:00` and `T23:59:59+08:00`; a deployment that changes
        `AV_TIMEZONE` then asks for a period the server interprets in a different zone
- [x] **P3-22** A frame's identity keeps a different day from the operator's · @FrozenYty · **delivered
      11-27**: the id and the `frames/<site>/<day>/` folder now take their day from `AV_TIMEZONE` through
      `timebase.now()`, while stored timestamps stay UTC — ADR 0014's one-zone rule applied to the
      identifier. The regressions are
      `tests/api/test_time_basis.py::test_a_frame_after_local_midnight_is_named_and_foldered_in_the_operating_day`
      and `tests/api/test_capture.py::test_a_capture_session_uses_the_configured_zone_not_a_fixed_offset`;
      the old code fails both
      - `_frame_id` and the `frames/<site>/<day>/` directory are derived from UTC, so under the default
        zone a capture between 00:00 and 08:00 local carries **yesterday** in its id and its folder: the
        filter says 2 November, the frame id says 1 November
      - ADR 0014 deliberately left storage and the layout alone, so this is its own change: either derive
        them in the operating zone (and let existing ids keep their basis) or write the basis into the id
        so the two can never be confused
- [x] **P3-23** An operations runbook · @FrozenYty · **delivered 11-12**: `docs/runbook-{en,zh}.md`, one
      page for what happens after the clone - deploy, the inference environment, backup and restore,
      secret rotation, a schema change, the log, a stopped queue - indexed in both languages; the
      three traps it records were hit on this project before they were written down · done when someone who has never run the system
      follows it on a clean machine and needs nothing improvised: deploy from a clone, back up and
      restore both the database and the frames, rotate the JWT secret without locking everyone out,
      upgrade a schema that gained a column, read the log for a refused request, and recover a queue
      that stopped
      - the pieces exist across `README`, `handover` and `CONTRIBUTING` and none of them is the page
        someone reaches for at 2 a.m.
- [x] **P3-24** The rig link survives the device disappearing · @FrozenYty · **delivered 11-29**:
      the link already retried after a failed read or write, so the residual was made real and
      visible - a reopened port is a new conversation (its input is flushed before the first read,
      §11 rule 8, so a half-line from the dead session cannot become an event nobody sent);
      `RigLink.connected` and `RigLink.gap` name the two facts without exposing the four-value
      machine; one warning per outage episode and one line when the port returns; a `retry_wait=`
      seam so tests assert the reconnect interval instead of spending it, and `stop()` still ends an
      absent port's retry at once. The capture page says which of the two states it is in: the
      lifespan keeps the link on `app.state.rig_link`, `/api/health` reports
      `rig: {connected, gap}` (`null` when no wire is configured), and the page's status line reads it
      every five seconds. `tests/rig/test_rig_reconnect.py` proves the gap, the flush, the interval, the
      stop, the absent-port-no-crash case and the page's element; `tests/api/test_api_skeleton.py` proves
      the health field. **Bench 11-29, both wires:** with the service on `AV_RIG_PORT=COM5`, unplugging
      the board gave `connected` -> `gap` (14:54:02, the CH343 took 43 s to re-enumerate) -> `connected`
      (14:54:45), with `rig: read failed, dropping the port` and `rig: port reopened after a gap` in the
      log; on the `rig-ble` build a board reset with **no unplug** gave `connected` (14:59:23) -> `gap`
      (15:00:23) -> `connected` (15:00:28) in five seconds (`link_lost -> reconnecting -> backoff ->
      scanning -> connecting -> streaming`). No server restart either time · done when unplugging and
      replugging the board needs no server restart: the link reports the gap, reconnects when the port
      returns, and the capture page says which of the two states it is in
      - `rig/link.py` opens the port once; a `SerialException` mid-run is the case the state machine
        already calls `Gone`, and nothing currently tries to leave it
      - testable without the bench: a test double that raises on the first read and reopens on the next
        attempt, with the reconnect interval asserted rather than slept
- [x] **P3-25** A schema change without a wipe · @Gtechson · **delivered 11-12**: `server/app/db.py`
      gains `add_missing_columns`, and `scripts/maintenance/init_db.py` calls it right after `create_all` - the one
      command the README already tells a machine to run now also upgrades an existing database. The rule
      is **add, never rewrite**: every column the models declare and the table lacks is added with the
      model's default, in place, no row touched, nothing dropped or retyped; a column that cannot be
      added (`NOT NULL` with no default) is refused by name and the script exits 1 rather than leaving a
      half-upgraded schema. The runbook's section 7 states the route, what it cannot do, and keeps the
      manual `ALTER` as the documented fallback
      - `tests/system/test_schema_upgrade.py` builds the previous schema by dropping the newest column, seeds
        it with raw SQL - the ORM's `INSERT` is the query that fails before the upgrade - runs the real
        script, and asserts the old rows survive with their values and the new column arrives at its
        documented default; a second run reports nothing to do
      - shown red first: with the catch-up switched off the script exits 1 with `mismatch: sys_user has
        13 columns, the dictionary says 14`. The existing acceptance check already noticed the stale
        schema; what was missing was the fix
      - **not handled on purpose:** a rename, a type change, and a column the models dropped. Those need
        a migration tool and a decision, not a guess inside a catch-up routine
      - `create_all` adds a missing *table*, and there is no migration mechanism: the 13-to-14 table
        change worked by that accident, and the next change is a **column**, which `create_all` will
        not add to an existing table
      - done when a test builds a database from the previous schema, upgrades it, and asserts the old
        rows survive and the new column exists with its documented default
- [x] **P3-39** The turbidity leftovers on the server · @Gtechson · **delivered 11-16**: the sensor's
      value was removed from the server's three sites - `media_asset.turbidity_rel` (a declared drop in
      `OBSOLETE_COLUMNS`, after checking that every stored value was NULL), the capture request's
      `turbidity_rel` field, and `serializers.frame`'s `env` object, which existed only to hold it. The
      covering assertions now hold the absence (`"env" not in frame`) rather than the field
      - **the two PC-side leftovers are now dead code.** The current firmware (1.24) sends no
        `EVT TURBIDITY` and implements no `CMD TREAD`, and #196 deleted the two probe scripts, so
        `rig/service.py`'s `TURBIDITY` branch and `protocol.py`'s `register_read`/`REGISTER_READ_PREFIX`
        mirror an event nothing sends; removing them is a later cleanup, not this task
      - **reported, not edited:** the SRS (Table 2-3, §2.4, the data dictionary row and the module
        count), the contract's frame example and the prototype's frame shape still describe the field -
        lane A's documents, for the lead's sweep. `docs/data-model-{en,zh}.md` follows the code now,
        because that document is the schema the code builds
      - the service comment claiming a "five-second timeout" was checked against the firmware:
        `cfg::CAPTURE_TIMEOUT_MS` is `2 * PC_KEEPALIVE_MS`, which is 4000 ms, so the comment is wrong and
        the note about 4 s does apply
- [x] **P3-26** Upload and input limits · @Gtechson · **delivered 11-16**: four inputs the capture path
      took, declared nowhere and refused by nothing, each refused now with `40002` and a sentence naming
      the limit - a body over 8 MiB (read from `Content-Length` before parsing, in the request middleware,
      so it covers every route), a decoded frame over 4 MiB, an image over 1920×1080 (the acquisition
      chain the SRS declares; the pipeline resizes for the model, so the model's own 640 cannot be the
      bound), and a point code or session id that is not a plain name - both are written into the stored
      file's path, which was the traversal. `tests/api/test_input_limits.py` holds the four refusals plus the
      legitimate 1280×720 frame that still passes
      - **the traversal was live, not theoretical:** before this change `point_code: "../escape"` answered
        200 and stored a frame under a path built from it; the test was written first and it failed
      - the numbers are declared once, in `server/app/routers/capture.py`, and the contract states them
        for a client author to read
- [x] **P3-27** Undo on the review canvas · @chemflowers · done when a mistaken drag, draw or delete
      can be undone before submit, and the undo stack is asserted as a pure function under Node
      - today a wrong drag is unrecoverable until the version panel is used *after* submitting, which
        is too late for a reviewer working through forty frames
- [x] **P3-28** The canvas from the keyboard · @chemflowers · done when a box can be selected, nudged,
      resized and deleted without a mouse, the focus order is visible, and the keys are printed on the
      page
      - the core interaction of the product is mouse-only, and a nudge of one pixel is the correction a
        reviewer needs most often
- [x] **P3-29** Every page survives a failed request · @chemflowers · done when each of the thirteen
      pages, given a 500, a timeout and a 401, shows a sentence the operator can act on and leaves no
      spinner running - asserted as a table of (page, failure, expected state)
      - `P2-12` brought those states to the pages that existed then; the assertion was per page and the
        pages have been rebuilt since
- [x] **P3-30** A weight budget for the frontend · @chemflowers · done when a script measures the JS and
      CSS each page loads, prints the table, and CI fails above a stated ceiling
      - no framework and no build tool is a deliberate choice; its cost is that nobody notices a page
        quietly growing
- [x] **P3-31** The report page previews its own figures · @chemflowers · done when the period chooser
      shows the numbers the report will carry before it is generated, and the preview and the file
      agree in a test
      - generating a report to discover it covers the wrong week is this page's ordinary failure
- [x] **P3-32** The canvas keeps its place across a reload · @chemflowers · done when the selection,
      zoom and page survive a refresh, asserted as a pure function that serialises and restores them
      - a reviewer interrupted mid-set currently starts again from the first frame
- [x] **P3-33** The acceptance matrix cannot go quiet · @IkeaFyj · **delivered 11-12**:
      `scripts/checks/check_ac_coverage.py`, wired into CI and into both gate inventories, fails when an item has
      no owning task, when a ticked claim names no test that exists, when a claim names a file that has
      moved, and when a claim points at an item the SRS does not define. All 36 items are owned and every
      closed one names a test that exists; `tests/system/test_ac_coverage.py` proves each failure path on
      synthetic input, and `tests/training/test_datasets.py` supplies the evidence AC-18 had been missing
      - the 11-11 audit found 14 of 36 traced; an item with neither is the one that fails in the review
- [x] **P3-34** The test case document says what is true · @IkeaFyj · **delivered 11-12**: every one of
      the 49 cases carries a verdict - 20 automated, 21 manual, 8 uncovered - with the test named as
      `file::function`, and anything the test does not assert written on the line as `Not asserted:` or
      `Not implemented:` rather than promoted into a claim. The unasserted clauses it found are in
      `P4-05`. · done when
      `docs/test-cases-{en,zh}.md` stops calling every case "not implemented" and records, for each
      case, whether it is automated or manual and where it lives
      - 21 cases covering already-ticked acceptance items still read as unimplemented
- [x] **P3-35** Every closed defect has a regression test · @IkeaFyj · **delivered 11-28**: every
      closed entry in `P4-05` now carries its own `closed DD-MM` marker and names the evidence that
      guards it - a `tests/*.py` or `tests/*.mjs` file (optionally `::test_name`), an ADR for a
      decision-record closure, the document for a `minor, documentation` entry, or, for the firmware
      line parser which has no host harness, a written bench procedure in `firmware/README.md` with the
      `manual:` form. `scripts/checks/check_defect_evidence.py` fails when a closed entry names nothing, names
      a file that does not exist, or when the log loses its closure markers; `tests/system/test_defect_evidence.py`
      proves each failure, and CI runs the check · done when the defect log names
      the test that fails if the defect returns, and a check fails when a defect has none
- [x] **P3-36** The traceability figures match the pages · @IkeaFyj · **delivered 11-29**: all thirteen
      figures now come from the current build. The two exceptions the 11-28 note recorded are gone:
      **figure 1** was re-shot on the real server after one failed sign-in, so callout 4 sits on the
      server's refusal sentence (wrong password, attempts left, re-login asked) and 6 of 6 callouts were
      detected and pasted; **figure 3** shows a running mock session (sample-03 with four boxes, score
      87, three strip frames) with 12 of 12 callouts. The mock feed was never missing - the 11-28
      capture was taken before the start click - so the product change is one honest line: the page now
      gives the mock feed the waiting-first-frame state too, held by `tests/web/mock_capture_frame.mjs` and
      its pytest wrapper, with the guard in `tests/api/test_live_socket.py` following it. Revision row 1.6
      and the reading note in `docs/traceability-en/zh.md` record the date. The figures were transplanted
      with the 11-28 method (crimson disc detection, annular NCC, feathered paste), the same tool in
      `tmp\team-review\lane-d\shots2\` · done when the thirteen
      screenshots are regenerated from the current build and each is referenced by the matrix row it
      illustrates
      - the pages were renamed and restyled since the figures were taken
      - **11-28: twelve of the thirteen are regenerated and this task is not done.** Figures 1-2 and
        4-13 were captured from the current build (demo mode, 1440 px) and their hand-drawn callouts
        re-mapped from the previous figures - 93 pastes, each checked against the row that cites it,
        and a revision row records the date. Figure 3 keeps the previous capture because the mock
        capture page no longer renders a live frame: three of its callouts would land on blank card,
        so replacing it would make the matrix wrong rather than current. Figure 1 has no callout 4
        for a different reason - the sign-in page shows no refusal message until a sign-in fails, so
        the screenshot cannot show one. The task stays open for figure 3 and that one callout.

- [x] **P3-37** The turbidity sensor either measures or says it cannot · @FrozenYty · **closed 11-14 by
      removing the sensor**, because it could not measure and could not say anything else: a full sweep of
      all 256 register addresses, on a bus that removing the BSS138 shifter had just taken from 17-of-20
      reads answering to 20-of-20, found only configuration registers, and **not one of them changed value
      in response to light** - hand, white paper at 2 cm, a dark corner, air and water all read the same -
      while the vendor states the part has no register map and published none. What replaced it is the panel
      feature it never was: **the four-digit seven-segment display**, segments A-G on GPIO 3 and 13-18 with
      its commons on 5, 6, 7 and 10 (`config.h`, `docs/spec/rig-state-machine-en.md` §10); the ten-lamp bar that
      stood in for it earlier the same day never shipped.
      - `EVT TURBIDITY`, `CMD TREAD` and `CMD TDUMP` left the firmware with the sensor in 1.12, along with
        the two probe scripts (`scripts/test_turbidity.py`, `tests/test_turbidity_probe.py`), and both
        wiring and state-machine documents were rewritten rather than trimmed
      - **lane B has closed it**: `turbidity_rel` is gone from the data model, the contract documents and
        `server/app/models.py`, and `server/app/db.py` lists it in `OBSOLETE_COLUMNS` so a populated
        database drops it deliberately
- [x] **P3-38** The finished rig needs no cable to the PC · @FrozenYty · the assembled rig must run from a
      power module with only the camera's wire on the desk · done when a verdict reaches the PC
      over BLE with the serial cable unplugged, the `rig-serial` build still exists and is documented as the
      fallback, and the bench tools can reach the rig without a COM port
      - **BLE rather than WiFi, and the reason is not preference:** the network available at this site is a
        campus one - WPA2-Enterprise or a browser portal - and an ESP32 can join neither without extra
        machinery. BLE needs no network, no SSID, no password and no adapter
      - the order is fixed by what each step can prove: extract the firmware's in/out seam first (no
        behaviour change, serial untouched), then a twenty-minute spike measuring connect time, the
        integrity of a forty-byte message and recovery after a three-second disconnect, and only then the
        real service and the PC-side `Transport` - which `rig/link.py` already declares as a `Protocol`
      - **the risk is time, not success.** A Windows BLE connection takes anything from one to twenty
        seconds and a reconnect can take longer; both happen during setup, because debugging stays wired and
        the link is established before the demonstration and held by the existing two-second keepalive
      - the fallback is a build target, not a paragraph: `rig-serial` stays, so a misbehaving radio costs
        thirty seconds and one cable rather than the demonstration
      - **the design is in the repository, and the decision with it (11-15):** `docs/spec/rig-transport-en.md` and
        `docs/spec/rig-transport-zh.md` carry the BLE layer on both ends, both transition matrices, the timings with
        each one marked measured or assumed, and the failure faces including **`Err4` for a radio that did not
        start** - distinguishable from `Err0`, because a dead radio is not fixed by waiting for the link.
        **ADR 0016** records why the rig goes cable-free over BLE and why `rig-serial` is kept rather than
        removed. The protocol layer is untouched: the seam is `transport.h`/`transport.cpp` on the firmware and
        the `Transport` factory `rig/link.py` already declares
      - **what remains is implementation, measurement and rehearsal, in that order.** The measurement is
        first because it is the only number that cannot be reasoned out: **the connect time on the
        demonstration laptop has not been measured**, and every timing in the design except the two-second
        keepalive is a decision or a platform assumption. Then the firmware BLE layer with `Fault::Radio`,
        the `Err4` face and the two build targets, and the PC-side BLE client; then a dry run over BLE and a
        `rig-serial` fallback drill, which `P4-07`'s three rehearsals inherit and which the gate cannot pass
        without

- [x] **GATE P3** — all 36 acceptance items demonstrated live, one after another, no manual database
      edits in between, and every item traceable to the task that closed it · **ticked 11-29 on the
      lead's report and instruction**: Tianyu Yao, the project's overall lead, certifies the 36-item
      live pass in that order, with no manual database edit between items, and the acceptance checklist
      is the traceability back to each closing task; **@IkeaFyj, the checker §5.3 names, has not
      signed** - the absence is recorded, not fabricated. The 36-row order and sign-off sheet is in the
      project's private companion repository (`deliverables/gate3/gate3-demonstration-sheet.pdf`); every P0-P3
      task is ticked and
      every acceptance item is owned with a test behind every closed one

### P4 — close

P4 is the only phase whose order is not optional. One critical chain decides whether the project has
numbers: freeze the dataset, record E0, then E1, E2 and E3 on top of each other, then the ablation. Four
feeder tracks — hardening, evidence, demo delivery, operations — run beside the chain and must finish before
the gate, not before the chain, or the dress rehearsal happens on a tree that is still moving.

| Track | Tasks | Finishes when |
|---|---|---|
| Metrics chain | P4-01 → P4-02 → P4-03 → P4-04; P4-08 and P4-10 hang off E0 and the second version | the seven metrics have rows and the ablation table has each delta |
| Hardening | P4-05, P4-15 | blocker and major at zero on the frozen tag, with a test per fix |
| Evidence | P4-11, P4-09, P4-16 | every claim points at a file, a test or a minute of the demo |
| Demo delivery | P4-14, P4-19, P4-06, P4-07 | three rehearsals under eight minutes, one with a failure injected |
| Operations | P4-13, P4-17, P4-18 | the script runs on MySQL, a restore returns the same totals, the kit is ticked from a card |

Split this way, no lane is idle in the close phase and the critical chain does not sit on one person: A owns
delivery and operations, B the metrics chain, C the demo screens, D the evidence and the gate.

Four things can still make P4 fail. Each has a prepared move and a task that owns it, so a bad day costs a
minute rather than a meeting:

| If this goes wrong | The prepared move | Covered by |
|---|---|---|
| a metric misses its `AL` threshold | report the miss with its cause beside the best ablation row; never retune the test set to pass | P4-04 |
| the rig or the camera dies on the day | the `rig-serial` fallback, and the recorded-frame path `scripts/demo/demo.py` already supports | P4-07, P4-18 |
| the demo laptop is offline or a font is missing | static assets and local fonts only, rehearsed once with the radio off | P4-19 |
| the database or the dataset is lost | the tagged tree plus a restore drill, not a hope that the backup works | P4-15, P4-17 |

- [x] **P4-01** Dataset freeze, then baseline E0 · @Gtechson · closes AC-30 · **delivered 12-04**:
      the snapshot was frozen before the run (seed-42 produce, 5639/990/1111, manifest
      `fdef4650...`, 7740 lines), and E0 was trained for 100 epochs and evaluated once on the test
      split — mAP@0.5 0.8400, mAP@0.5:0.95 0.6400 (AC-30 passes), mean recall 0.7747 with chlamys
      0.590 (the AL-03 miss is recorded for P4-04, not averaged away); row `exp_id 2` with
      `is_baseline=1`, `models/v8n-E0/` delivered and registered as a candidate; evidence: `tests/training/test_e0_acceptance.py` · done when the snapshot is
      frozen **before** the first official run — name, split, seed and manifest written down — and E0
      is recorded with every metric column filled
      - freezing first is the point: a baseline trained on a moving dataset cannot be compared to
        anything, and every later number inherits the mistake
      - an **exploratory** baseline on a DUO subset is already delivered and is the version tracked in
        the repository (`models/v8n-E0-exploratory/`). It unblocked the slice; it is **not** the official
        E0, and the frozen-dataset run below is what the metrics table reports. The name stays as it is so
        nothing already pointing at it has to move
- [x] **P4-02** The three improvements · @Gtechson · closes AC-32 · **delivered 12-08, with negative
      results recorded**: E1 (#267), E2 (#269) and E3 (#270) each have a run row and a delta against E0;
      `docs/training-report-en/zh.md` §5 carries the table. Evidence: `tests/training/test_ema.py`,
      `tests/training/test_wiou.py` and `tests/training/test_e0_acceptance.py`. All three stacked components lose to E0
      (E3: mAP@0.5 -0.0042, mAP@0.5:0.95 -0.0056), so AC-32's improvement claim is a measured miss rather
      than a pass; the negative control is the evidence · done when each is isolated on top of
      the previous one, each has a row in the experiment table, and each reports its delta against E0
      - E1 underwater colour correction
      - E2 EMA attention
      - E3 WIoU v3 loss
      - **one experiment per pull request**: E1, then E2 on top of it, then E3 - three runs and three PRs
        rather than one batch at the end, so a failure in E2 does not hold E1's record
- [ ] **P4-03** Ablation and tank fine-tuning · @Gtechson · closes AC-32 · done when the ablation table
      shows each improvement's own contribution, and the fine-tune on tank images is evaluated against
      the same test set
      - **ablation delivered 12-08** (`A2` +0.0025 / +0.0112, `A3` +0.0039 / +0.0082; #271), **tank
        fine-tune blocked**: the snapshot holds no tank images, and the frozen test split cannot be
        used as a substitute - lane A has to produce labelled tank frames first
- [x] **P4-04** Metric acceptance, per class · @Gtechson · closes AC-30, AC-31, AC-33 · **delivered
      12-08**: `docs/training-report-en/zh.md` records all seven metrics for the delivered A3 and
      explains every miss (chlamys recall 0.5622, AL-04 +0.0039 against +0.03, AL-07 not measured -
      no labelled tank clip). AC-30 is closed by `tests/training/test_a3_acceptance.py`; AC-31 and AC-33 stay
      manual with the miss and the missing measurement named, not reworded into a pass · done
      when all **seven** metrics of SRS Table 6-1 (AL-01..AL-07) are recorded — the count was nine
      before V1.3 deleted AL-08 and AL-09 — and any miss is explained in writing
      - it is a reporting task and can start as soon as E0 is recorded: the table fills run by run, so it
        does not sit on the critical path at the end. The acceptance check is §5.3's - someone other than
        the owner reads it
      - **E4 delivered and activated 12-10**: `docs/quality/training-report-en/zh.md` now names E4
        (`model_version 4`) as the online version, carries its seven metrics and per-class table, and
        counts its single test read; AL-03 (chlamys 0.6222) and AL-04 (+0.0046) still miss and AL-07
        is still not measured. `tests/training/test_e4_acceptance.py` pins the delivered metrics;
        A3's own acceptance test stays
- [x] **P4-05** Defect closure · @FrozenYty · **delivered 11-28**: the audit's nine majors (eight code,
      one ADR) and the five the 11-28 review added are each closed with a regression check named in its
      entry, and the blocker and major rows are zero at this commit · done when every defect has a recorded
      severity, a fix and a regression check, and blocker and major counts are zero — "no defects" is not a
      number
      - **major: a needs-retake frame enters a detection batch.** `create_batch` selects every frame that
        has not been detected yet and never filters `quality_flag`, so AC-07's "stays out of the queue"
        half is false today: the queue accepts what the quality gate refused. Found by `P3-34`'s verdict
        pass, in `server/app/routers/detect.py`
        **closed 11-27:** the selection in `server/app/routers/tasks.py::create_batch` now filters
        `MediaAsset.quality_flag`, and `tests/training/test_batch_quality.py` fails on the old code - the batch
        assigned the refused frames' asset ids.
      - **major: a batch cannot be built from a selection.** AC-08's drill-down does not exist — a batch is
        created from an `asset_count`, not from frames someone ticked
        **closed 11-28:** `BatchBody.frame_ids` is the ticked list, the request is all-or-nothing against
        the queue rules, and `tests/api/test_batch_selection.py` fails on the old code (`[1, 2] == [3, 5]`).
      - **major: the BLE rig link is never built when `AV_RIG_PORT` is empty.** `server/app/main.py`
        starts the link only when `rig_port` is set, while `server/app/rig/wiring.py::build_link` builds
        the BLE link without a port and `tests/rig/test_rig_ble.py` expects a `BleRigLink`, so the
        cable-free configuration starts no link at all
        **closed 11-27:** the link is chosen by transport, not by port;
        `tests/rig/test_rig_ble.py::test_the_application_starts_the_ble_link_with_no_port` fails on the old
        start-up.
      - **major: `request_id` is returned but never logged.** `server/app/envelope.py` carries it in
        every response and `server/app/main.py` in `X-Request-Id`, but no log record contains it,
        although `docs/spec/api-contract-en.md` §1 says it is echoed in server logs
        **closed 11-27:** a logging filter puts it on every record;
        `tests/api/test_request_id_logging.py` pins the filter and its install site.
      - **major: every validation failure is reported as a missing parameter.** `server/app/main.py`'s
        `RequestValidationError` handler answers `40001` for any rejected schema, so a
        present-but-invalid value is reported as missing while `40002` is defined and never reached by
        validation
        **closed 11-27:** only a *missing* field is `40001`, every other schema error answers `40002`;
        `tests/api/test_api_skeleton.py::test_validation_errors_use_the_envelope` fails on the old handler.
      - **major: the quality threshold has two truths.** `server/app/vision/quality.py` hard-codes
        `PASS_MARK = 60` for the verdict it returns, and `server/app/routers/capture.py` reads the
        configurable `quality_threshold` for the stored `quality_flag`, so the two can disagree after an
        operator changes the parameter
        **closed 11-27:** `score_frame` takes the pass mark in force and the live route reads it per
        frame; `tests/api/test_capture.py::test_the_pass_mark_is_an_argument_with_a_documented_default` and
        `tests/api/test_params_live.py` pin the single source.
      - **major: `frame_id` has two formats.** `server/app/vision/capture.py` ends it with a four-digit
        counter (`-{index:04d}`) and `server/app/routers/capture.py` with the first four hex characters
        of the content hash (`digest[:4]`), while the SRS, the data model and the API contract describe
        only the digit form
        **closed 11-27:** the router reuses `vision.capture.make_frame_id`, and
        `tests/api/test_capture.py::test_frame_id_shape` holds the one format.
      - **major: `protocol.cpp` does not drop an over-long line.** `firmware/main/src/protocol.cpp`
        resets the counter when the 95-character buffer fills and keeps reading, so the tail of the
        line is parsed as a new command instead of being rejected
        **closed 11-27:** an over-long line sets a `discarding` flag and is dropped whole;
        firmware has no host test harness, so the regression check is the bench procedure documented in
        `manual: firmware/README.md`.
      - **major: ADR 0016 still states two retired rules.** `docs/adr/0016-rig-cable-free-over-ble.md`
        describes the drop-storm rule ("five disconnects inside a minute") and treats `Err0` as a live
        face; neither exists in firmware 1.24 (`Err0` was retired in 1.21), and an accepted ADR is
        superseded rather than edited, so lane A must write ADR 0017
        **ADR 0017 is written and closes this entry** (`closed 11-27`):
        `docs/adr/0017-drop-storm-and-err0-retired.md`.
      - **minor, documentation: the fifth failed sign-in.** The case text promises the remaining seconds;
        the lock message reports fifteen minutes, and the seconds sentence arrives on a later attempt
        **closed 11-27:** the case text says what the server answers; `docs/quality/test-cases-en.md`.
      - **minor, documentation: log deletion.** A case says no endpoint deletes a `sys_log` row;
        `POST /api/demo/reset` clears them by design, because a rehearsal must start clean
        **closed 11-27:** the case text names the reset as the exception; `docs/quality/test-cases-en.md`.
      - **the owner is one person**, because §5.1 says so and "all" is not an owner. Each lane reports
        its own defects into the table; this task keeps the counts and the regression checks
      - **acceptance is the nine majors above** - eight code majors, each closed with a test named in
        the defect table, and the ADR-0016 item ADR 0017 has closed - plus zero blocker and zero major rows
        against the frozen tag of `P4-15`; the count stays at nine until the code fixes land
        - **11-27: seven of the eight code majors are closed with their tests.** The one left is a
          batch built from a selection - AC-08's drill-down - which needs `POST /api/detect/batches` to
          accept frame ids, a contract change rather than a defect fix, so this task stays open.
        - **11-28: the eighth code major is closed, and with it every major on this list.** A batch can
          now be built from a selection: `BatchBody.frame_ids` carries the ticked list, `create_batch`
          applies the same queue rules and refuses the whole request with `40002`, naming the frame, when
          one tick cannot be queued, and `tests/api/test_batch_selection.py` proves the work list is exactly
          the ticked frames (on the old code, `assert [1, 2] == [3, 5]`). The frozen-tag half of the
          acceptance is checked when `P4-15` tags the tree.
      - **review 11-28, four majors closed outside the audit's list, each with a check that fails on
        the old code:** the four statistics routes counted "the last seven days" over three different
        windows, so one
        page printed two different frame totals - `stats.py` now has one `_window` built from
        `recent_days`/`day_bounds`, and `tests/api/test_stats_windows.py` shows `5 != 3` on the old code; the
        report history paged by page 1's live `total`, counting one report twice and dropping another
        when a report was created mid-scan - it follows short pages and dedupes by `report_id`; a history
        refresh requested while another scan ran was dropped, which is how a freshly generated report
        never appeared - it is queued now; and the brief template the select offered was not implemented in
        `_render` - brief now carries the period, species and footer only, asserted in
        `tests/web/test_report_preview.py`
        **closed 11-28:** `tests/api/test_stats_windows.py`, `tests/web/report_preview.mjs`,
        `tests/web/stats_view.mjs` and `tests/web/test_report_preview.py` fail on the old page and routes.
      - **review 11-28, minors closed:** count axes printed fractions and `0.6000000000000001`; a
        one-day trend rendered `NaN`; the statistics mock echoed the wrong `days` and `cn_name`;
        report-history mock rows and the contract's Report example carried a UTC offset where the
        operating zone belongs; the history filters said "period start/end" for an overlap test; the
        empty archive claimed a filter was set; statistics empty states named no next step; and TM-087,
        TM-088 and TM-096 described pages that no longer existed
        **closed 11-28:** `tests/web/stats_view.mjs` and `tests/web/report_preview.mjs` hold the chart and page
        fixes; the documentation rows are TM-087, TM-088 and TM-096 in `docs/quality/traceability-en.md`.
      - **review 11-28, one more major closed:** a clean clone could not create its database at all -
        `data/` is git-ignored, `init_db.py` did not create the directory, and README section 3's three
        commands died with `sqlite3.OperationalError: unable to open database file`. `server/app/db.py`
        now creates a file-backed SQLite DSN's parent directory in `engine_from_dsn` (never for
        PostgreSQL or `:memory:`), and `tests/system/test_init_db.py` runs the script against a missing parent,
        asserting the file and its one online `model_version` row; the pristine tree fails that test with
        the same error.
        **closed 11-28:** `tests/system/test_init_db.py`.
      - **review 11-28, left open:** `GET /api/reports` takes only `page`/`size`, so the page still
        fetches the whole archive and filters in the browser - a server-side filter is a contract
        change; no route serves the generated Markdown, which FR-M5-04's "downloadable" and TM-096
        record; the species card alone bypasses `loadInto`'s slow-server notice
      - **review 11-28, two of those three are now closed:** `GET /api/reports` filters and pages the
        filtered set, and `GET /api/reports/{report_code}/file` serves the stored Markdown
        (`tests/api/test_reports_route.py`, `tests/web/report_preview.mjs`); the species card's slow-server
        notice is the only one left, and it is cosmetic. (**closed 11-28** for the two named; the
        cosmetic one stays unmarked.)
      - **measurement 11-28, one more major closed:** the performance measurement of `P3-10` found
        `GET /api/hard-samples` taking 357,241 ms per request at design capacity - the hard-sample pool
        filtered, grouped and ordered over five million `detect_object` rows with no covering index.
        `detect_object` now declares `(hard_flag, review_status, frame_id, hard_reason)`, `init_db`
        creates a missing index on an existing database (`ensure_indexes`), and the re-measured P90 is
        143.8 ms; `tests/system/test_init_db.py` pins both the declared index and the upgrade path.
        **closed 11-28:** `tests/system/test_init_db.py`.
- [x] **P4-06** Acceptance checklist, demo script, slides · @IkeaFyj · **delivered 11-28**:
      `docs/acceptance-checklist-en/zh.md` has one row per acceptance item (36, sorted by id) with its
      SRS sentence, its case, its evidence and a state - `closed` only where automated evidence exists,
      `manual` where a person or machine must still run it, `open` where a clause has none, with the
      three open rows - scheduled capture, retake marking, site distribution - listed
      as defects against their owning tasks. `docs/demo-script-en/zh.md` is the eight-minute run: a
      minute budget (in-room 7:50 plus 0:10 reserved), a page-by-page click-and-sentence table, the
      injected camera failure with its two exact sentences and thirty-second recovery, the ten examiner
      questions with written answers pointing at the ADR, contract, test or SRS section that proves
      each, and a twelve-slide outline. Both pairs are indexed; the rehearsals of P4-07 are what
      validates the script, and the run has not been presented yet · done when every acceptance item
      is ticked with the evidence beside it, and the demo runs end to end on paper without a question
      left unanswerable; the ten questions an examiner is most likely to ask have written answers beside
      the script
- [ ] **P4-07** Three rehearsals · @FrozenYty · done when each run finishes under eight minutes with no
      dead air, and the third run needs no fix made between it and the previous one; one of the three
      injects a failure — the camera unplugged, or a model version removed — and recovers inside thirty
      seconds, with the presenter saying the sentence written for it rather than improvising
- [ ] **P4-08** Reproducibility · @Gtechson · closes AC-25 · done when the same configuration run twice
      differs by less than 1 % on every metric, and both runs are in the table — a single run proves
      nothing about the next one
      - the second run reuses E0's recorded configuration, so it is one repeat rather than a new
        experiment: a seed change with everything else pinned is what this measures
      - **measured 12-08: not met.** E0 / E0-repeat differ by 0.64 % (mAP@0.5), **1.27 %**
        (mAP@0.5:0.95), **2.07 %** (mean recall) and **10.0 %** (FPS); `docs/quality/training-report-en.md`
        §6 carries the table. Both rows are recorded; the task stays open.
- [x] **P4-09** Submission package · @FrozenYty · **delivered 11-29**: the package is in the project's
      private companion repository, under `submissions/2026-11-29-final/`, and its `MANIFEST.md` names the
      commit every file was built from, with each file's SHA-256 and a `manifest.sha256` to check them: `srs-en.pdf`
      (83 pages), `traceability-en.pdf` (57), `test-report-en.pdf` (13) and `plan.pdf` (30) rendered from
      the Markdown at that commit with the figures embedded, plus `aquavision-70896e3.zip`, the
      `git archive` of the same tree. `checks.txt` in the same folder records the run at that commit:
      the full suite (**585 passed**), the nine document checks exiting 0, `check_defect_evidence`
      reporting 21 entries / 16 closed, and the document index resolving (83 references, 0 missing) -
      enforced since this delivery by `scripts/checks/check_index.py` and `tests/system/test_docs_index.py`, so a
      renamed document now fails CI instead of leaving a dead row. `tests/system/test_ac_coverage.py` holds the
      36 acceptance items' ownership side. "The same commit" is the hash in the manifest, not a
      recollection · closes AC-35 · done when the SRS, the traceability
      matrix, the test report and this plan agree with each other and with the code at one commit, the
      document index lists nothing that does not exist, and each submitted file's SHA-256 is written beside
      the commit it was built from — "the same commit" is a hash, not a recollection
- [x] **P4-10** Same-frame comparison · @Gtechson · **delivered 11-29**: `POST
      /api/compare/frames/{frame_id}` runs the process's online baseline and one named improved version
      on the same decoded frame and answers one envelope with both versions' names, mAP/FPS/latency and
      both box sets with per-class counts. The improved version is chosen by `improved_model_id`; with
      exactly one non-baseline version registered the body may omit it, with none or several it answers
      an actionable error, and a missing frame/version is 40401 while a loader failure is 50100 - no
      silent one-model fallback. The detector seam is `model_loader = load_version` on `app.state`,
      shared with `load_online`, so tests run two fake detectors and never need ultralytics. The
      result-detail page gains a same-frame comparison card with two canvases, a version picker reusing
      `GET /api/models`, and each side's version name, mAP/FPS/latency and counts; the mock answers the
      same route. `tests/api/test_compare_frames.py` (11 cases) fails on the old stub (50100 and no page
      elements). Audit correction: the route was already one of the 49 contract operations, so the count
      stays 49 - the brief's "49 to 50" was wrong and no 50th route was invented · moved from `P1-02` ·
      done when `POST /api/compare/frames/{id}` runs the baseline and one improved model on the same
      frame, the response carries both sets of boxes and both version names, and the page can show them
      side by side — it could not be built earlier because it needs two registered versions

- [x] **P4-11** The test report · @IkeaFyj · **delivered 11-28**: `docs/test-report-en/zh.md` states the
      levels and their owners, one completed run at `3259dfb` (`pytest -v`, 563 collected, 563 passed,
      0 failed, 0 skipped, 432 s, CPython 3.11.18, torch 2.15.0+cpu in the `aquavision` environment) and
      what CI runs instead (563 collected, 6 skipped, 557 executed - the six skip conditions named in
      the code: three `test_detect_real`, two `test_demo_driver`, one `test_delivered_weights`; none is
      server-stack, and the CI number is derived and labelled as such). §5 carries two tables - 21
      manual cases with why a person must run them and where the evidence lands, and 6 uncovered cases
      with what would close them - and no manual case is called passed. §6 lists the defects with
      severity, fix and the regression check that fails on the old code (15 majors, 10 minors, one open
      cosmetic, zero blocker, zero major open). §7 gives the commands to reproduce every number · done
      when it states the plan, what was executed, what passed, what was skipped and why, and the defects
      found with their severity - a reader can reproduce the number rather than trust it
- [x] **P4-12** A demo driver, not a memory · @IkeaFyj · **delivered 11-12**: `scripts/demo/demo.py` runs the
      slice against a fresh scratch database and prints a table plus a machine-readable summary -
      frames captured, boxes, per-class counts, per-step elapsed time, and the statistics total, which
      it fails on if it disagrees with the box count. It calls the real `init_db.py` as a subprocess
      rather than copying its logic, and says where its frame came from (a live grab, a recorded file,
      or one generated in memory). **It does not pick a flattering frame**: every recorded frame on
      this machine scores 15-51 against a threshold of 60, so the run it was delivered with reports
      zero boxes, which is what those images deserve. **Not covered:** the thirteen pages in a
      browser, the batch worker, review submission and the demo reset - those stay `P4-07`'s. · done when one command runs the slice end to
      end against a fresh database and prints the numbers a rehearsal needs - frames captured, boxes
      drawn, per-class counts, elapsed time - so `P4-07` is a run rather than a walkthrough
- [x] **P4-13** The delivered MySQL script has actually run · @chemflowers · **delivered 12-01 in CI by the
      lead**: no machine here has MySQL (and no Docker), so the DDL runs on a **MySQL 8.0 service
      container** in CI instead. The course file (`database-script-v1.0.sql`, 24,296 B, SHA-256
      `6a1937c1…aada8`) is committed byte-for-byte as `tests/fixtures/database-script-v1.0.sql` with a
      provenance note; the `mysql` job creates the database, loads the script, runs
      `scripts/maintenance/verify_mysql_schema.py`, and always prints `SHOW TABLES`, the species rows, the foreign-key
      rows and the table-level unique rows as the job-log evidence. The green run
      (actions/runs/46612787118/job/142522009296) prints: DDL exit code 0; tables 14 expected 14 OK;
      species_dict rows 4 expected 4 OK; foreign keys 16 expected 16 OK; table-level unique constraints 2
      expected 2 OK. `tests/system/test_verify_mysql_schema.py` covers the counts and every refusal without MySQL
      (9 passed, 1 live case skipped); the fixture hash is checked against the course file. No local MySQL
      is needed; the acceptance does not become "reviewed" · the design deliverable's DDL
      was generated from `server/app/models.py` and checked only statically, so nobody has executed it yet ·
      done when the DDL load exits 0 on MySQL 8.0 (now the CI service), `SHOW TABLES` lists the
      fourteen tables, the four `species_dict` rows are present, and the sixteen foreign keys plus the two
      table-level unique constraints appear in `information_schema`; the run's output is in the job log
      linked above.
- [x] **P4-14** The five demo screens, drilled · @chemflowers · **delivered 12-08 by the lead**: the
      harness's capture wait was clicking `#btn-open` before the page module had bound its handler, so a
      live camera was available and the socket never opened. Waiting for `readyState` and the handler
      fixed it; `scripts/demo/demo_dry_run.py --camera-index 0 --frame web/static/mock/samples/sample-01.jpg`
      now passes all five screens in 1.719 / 0.329 / 0.219 / 0.203 / 0.203 s, one click each, no mock,
      no placeholder, zero browser console and zero server ERROR entries; the capture screen's origin
      list includes `ws://127.0.0.1`. Evidence: the report at `tmp/demo-run2` and this harness change ·
      done when each of the five screens the demo
      touches opens from a cold start in at most two clicks, shows no mock data and no placeholder text,
      logs no console error, and is timed at under twenty seconds per screen
      - **11-30 rehearsal: three screens failed.** From the overview, each screen took one click.
        Run `python scripts/demo/demo_dry_run.py --frame web/static/mock/samples/sample-01.jpg`.
        The real capture API stored the recorded frame; mock mode was off. The checker exited 1:
        capture waited for a live frame, and result detail and review showed image placeholders
        at the 20-second limit. The trend and report preview rendered in 0.134 s and 0.141 s.
        A separate visible-browser pass timed headings at 0.658, 0.811, 0.742, 0.858 and 0.861 s
        in demo order; the actual trend and preview took 0.965 and 0.984 s. Both passes had zero
        browser console errors and zero server ERROR entries. Retest capture with the demo camera.
        For detail and review, lane B needs to agree on how authenticated pages obtain a stored
        frame image under the API contract's Frame object; lane C can then verify both canvases.
      - **12-01: the image half is fixed and verified.** The Frame object now carries `image_url` and
        `GET /api/frames/{frame_id}/image` serves the stored JPEG (contract 49 -> 50; permission matrix
        and every count/prose site moved). Because an `<img src>` cannot send the Authorization header,
        login also sets an HttpOnly `av_token` cookie that only `GET`/`HEAD` may use; state-changing
        requests still need the header. Re-running `scripts/demo/demo_dry_run.py --frame
        web/static/mock/samples/sample-01.jpg` now passes result-detail, review, statistics and reports
        (0.297 s, 0.234 s, 0.218 s, 0.219 s) with zero console errors; capture still needs the live
        camera, and that run is the remaining drill. `tests/api/test_frame_image.py` holds the route, the
        cookie rule and the refusal cases (9 tests).
- [ ] **P4-15** Release freeze · @FrozenYty · done when `main` carries the tag `v1.0.0-demo`, that tree is
      the submission commit of `P4-09`, a clean virtual environment installs `requirements-server.txt` and
      passes `pytest -q`, and a one-line rollback is written in `runbook`
- [x] **P4-16** Submission self-audit · @IkeaFyj · **delivered 11-29, against a written basis instead of a
      rubric**: the course supplies no grading scheme - the lead confirmed it on 11-29 and none is in the
      repository or the project's private reference material - so the task was redefined on the lead's
      instruction to
      audit against **SRS Table 8-1's 36 acceptance items plus the submission deliverables**.
      `docs/self-audit-en/zh.md` records the basis, the 36-item state (22 closed, 13 manual, 1 open), the
      deliverable table with its evidence, and the three defects the audit found: the retake-marking item
      is open and owned, the submission package is a snapshot at `5e4ca7e` and must be rebuilt at the
      freeze commit, and the release tag does not exist yet (P4-15). No rubric was invented and no manual item is
      called passed · done when the written basis's every criterion has a row naming its evidence — a
      document section, a test file, or a minute of the demo — and a row without evidence becomes a
      defect rather than an argument
- [x] **P4-17** Backup and restore drill · @FrozenYty · **delivered 11-27**: `scripts/maintenance/drill_restore.py` takes
      the runbook §5 `VACUUM INTO` copy into a scratch file, opens both sides read-only, and compares the
      `sys_user`/`detect_object`/`detect_task` counts and the `/api/stats` totals that the route functions
      themselves compute; it says PostgreSQL is not covered rather than passing. `tests/system/test_drill_restore.py`
      holds seven cases, and the drill run on this machine printed `PASS` against a populated database
      (300 frames, 300 objects, species reviewed 168 = 168) while the source's SHA-256 stayed unchanged.
      Runbook §5 en+zh now carries the "Rehearse the restore" subsection · done when a backup taken before
      the rehearsal restores into a scratch database and `/api/stats` returns the same totals as before,
      following `runbook` — the runbook is a claim until it is run
- [ ] **P4-18** Demo environment kit · @FrozenYty · done when a printed one-page card lists every item —
      laptop, offline database copy, camera at its enumerated index (1920×1080, 5 fps), lamp, polariser, rig, spare USB cable, power — and
      the first rehearsal ticks it from the card alone
      - **delivered 11-27, one step open:** `docs/demo-kit-card-en/zh.md` is the card, the eight items have
        their own tick box in both languages, and `tests/web/test_demo_kit_card.py` fails if one is missing,
        out of order, or the card grows past one page; the rehearsal that ticks it with a pen is the
        owner's, and that signed card is what closes this task
- [x] **P4-19** Demo browser profile · @chemflowers · **delivered 12-08, scope adjusted by the lead**:
  the radio-off requirement was dropped on 12-08 - the Friday inspection is a functional in-tank
  demonstration and does not require Wi-Fi disabled. Evidence: the 12-01 connected preflight in #257
  opened all thirteen pages in a fresh headless Edge profile at default zoom and 1920x1080, every
  request including the four font files came from the local application origin, and the run logged
  zero request or console errors; the sign-in favicon 404 found there is fixed by `web/favicon.ico`
  with `tests/web/test_pages_served.py::test_the_browser_tab_icon_is_served_on_the_application_origin`
  (fails 404 before, passes after) · originally done when the rehearsal laptop opens the thirteen pages
  at 100 % zoom on the demo resolution with the radio off, and every asset loads from the repository —
  no CDN, no network font — proven by one rehearsal with Wi-Fi disabled

- [x] **P4-20** Demo dry-run harness · @chemflowers · added 11-30 · the five demo screens are drilled by a
      person in `P4-14` and by the presenter in `P4-07`; this task makes the drill a command that can fail;
      done when `scripts/demo/demo_dry_run.py` starts a throwaway server and one headless browser from a cold
      state, walks the demo's five screens (capture, result detail, review, statistics, reports) in order,
      and asserts per screen: reachable from the overview in at most two clicks, no mock data on the real
      server, no console error, no error-level server log, every asset served from the repository (no
      CDN/network font), and the screen rendered in under twenty seconds; it writes a machine-readable
      report (per screen: clicks, seconds, errors, asset origins) and exits non-zero if any assertion fails.
      The check must be able to go red: a deliberately broken fixture page (missing element or a CDN
      reference) fails the harness, and that negative case is a test. This is the command `P4-14` and
      `P4-19` cite instead of a stopwatch alone.
      - Evidence: `python -m pytest tests/web/test_demo_dry_run.py -q -rs` drives a real browser through a
        working page and a page missing its required element. Run
        `python scripts/demo/demo_dry_run.py --camera-index N --frame path/to/recorded.jpg` for the live drill.
        The recorded-frame preflight returned 1 with three image checks failing. Its statistics and report
        screens both rendered in under one second. P4-14 and P4-19 own the rehearsal verdicts.
- [x] **P4-21** Metric table generator · @Gtechson · **delivered 12-01 by the lead**: lane B had not
      started this task, so the lead executed it to unblock the metric chain - the tool is
      `scripts/maintenance/report_metrics.py`, with `tests/training/test_report_metrics.py` (19 tests) and
      `tests/fixtures/experiments.json` (E0, E1, E2, E3 and an E0 repeat, deliberately out of order).
      It reads `train_experiment` rows through the repo's own DSN helpers or a JSON export, and emits
      Markdown + JSON: the AL-01..AL-07 table with targets, an AL-03 per-class table that says the
      per-class split is missing because the table records only `recall_avg` (the average is printed
      once, never copied four times), AL-07 `not recorded` because no column exists, the ablation table
      with delta map50 / delta map50:0.95 / FPS ratio / params ratio against E0, and the E0/repeat
      comparison with absolute and percentage differences. It exits non-zero with a sentence naming the
      row and column for: a missing metric, a duplicate `exp_name`, no baseline row, and a
      reproducibility pair differing by 1% or more; a run with no repeat is `not_measured`, never PASS.
      A CRLF checkout keeps CRLF; a second `--apply` does nothing. `P4-04` and `P4-08` paste its tables
      instead of typing them · added 11-30 · the seven metrics, the ablation deltas and
      the reproducibility comparison are currently to be typed by hand after the runs, which is how a
      table and its evidence drift apart; done when `scripts/maintenance/report_metrics.py` reads the recorded runs
      (run manifests or the experiment table) and emits: AL-01..AL-07 per class, the ablation table with
      each improvement's delta against E0, and the reproducibility pair with per-metric differences; it
      refuses (non-zero exit) when a metric column is missing, a run is duplicated, an ablation row has no
      baseline, or a reproducibility pair differs by 1% or more, and it works on committed fixture runs so
      the check needs no GPU. Tests fail on a missing column, a duplicated run and an over-tolerance pair.
      The generated tables are what `P4-04` and `P4-08` paste into their PRs.

- [ ] **GATE P4** — seven metric rows per class, the ablation table with each delta, and the reproducibility
      table; blocker and major defects at zero, each closed with a named test; three rehearsals under eight
      minutes including the injected failure; the submission archived with per-file hashes on the tagged
      tree; the restore drill passed; the submission audit has no unexplained row · **checked by
      @IkeaFyj**, not the lane owner (§5.3)

## 5. Text constraints

These replace process tooling. Short on purpose.

1. **One task, one PR, one owner.** If a task needs two people, the owner is whoever merges.
2. **Status rides with the delivering PR.** A ticked box without a merged PR is a claim, not a fact.
3. **A gate is checked by someone other than the lane owner.** Two minutes, eyeballs only.
4. **Blocked is stated, not hidden.** A task sitting open for more than three days gets one sentence
   in the weekly sync saying what blocks it.
5. **This file beats memory.** When the plan and recollection disagree, the file wins until edited.
