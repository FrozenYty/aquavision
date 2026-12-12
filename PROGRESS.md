## 2026-12-12

- **The camera's geometry and quality are settings now, not copies in code.** `AV_CAMERA_WIDTH`,
  `AV_CAMERA_HEIGHT` (default 1920x1080) and `AV_FRAME_JPEG_QUALITY` (default 90) existed in
  `Settings` but nothing read them: each construction site took the module defaults, and the live
  socket encoded at a hardcoded 90. Every production path - the live feed, the rig's verdict camera
  (which now also re-opens when the geometry changes, not only the index), the scheduled capture and
  `/api/cameras` - builds the camera through `camera_from_settings`, and the rig's own JPEG encode
  uses the configured quality. The dead `camera_probe` seam #307 left behind (no caller after the
  session route stopped probing) is removed with its test fixture. Tests: the helper carries the
  settings, `/api/cameras` opens the configured geometry, and the live encoder passes the configured
  quality to OpenCV; the runbook names the three variables in both languages.

## 2026-12-11

- **The pre-registered AL-04 attempt (E5) missed its line and was not delivered.** E5 trained 250
  epochs from `yolov8n.pt` on the frozen DUO train list with every chlamys image doubled, seed 42;
  the frozen val split chose epoch 112 and the test split was read once. mAP@0.5 **0.8403**
  (E0 0.8400, so +0.0003 against the required +0.03; the pre-registered line was 0.8700),
  mAP@0.5:0.95 0.6495 (+0.0095 over E0), mean recall 0.7863 (+0.0116); chlamys recall rose to
  0.6175 (E0 0.5899, E4 0.6222) and is still below AL-03's 0.75. The run row is `exp_id 10`, the
  run directory is local (`runs/detect/runs/E5`, 309 minutes), and no retuning followed the read.
  Written up as MISS in `docs/quality/training-report-en.md` and `-zh.md`; E4 stays online, because
  a flat mAP@0.5 is not an improvement worth replacing it for.

## 2026-12-10

- **A tank polygon now decides which boxes exist.** `AV_TANK_ROI` takes normalised `x,y` points;
  empty is the whole frame, so an existing deployment changes nothing, and a box is kept when its
  **centre** is inside - a near-wall animal whose box hangs over the edge stays. The filter runs
  where boxes are made: the live socket (`app/routers/live.py`) and the detection queue
  (`app/worker.py`), the one path a stored box takes - batch jobs and the rig button both arrive
  through `create_batch` - so the statistics that count those rows inherit it. An unparsable value
  stops the app at start-up. Tests: parser and centre rule, a socket test that the door box never
  reaches the page, a queue test that `species_counts` counts only kept rows.

- **Live preview and a stored photograph are now separate actions.** Connecting the camera opens the
  live feed only; nothing is written to `media_asset`. A new `Capture` button takes the current frame,
  posts it through the existing frame route, shows its quality score, and adds it to the strip. The
  previous flow made every preview look like a capture; the page now says that preview is not saved.
- **A page-triggered photograph reaches the ESP32 panel.** The server sends `CMD SCORE <score>
  <PASS|RETAKE> <REASON>` after the frame is stored; the firmware accepts it in the idle state and
  writes the same verdict face as a physical capture, without starting a capture or firing the
  four-second capture timeout. Protocol tests cover the new line. Hardware flashing and panel
  verification remain to be done.
- **Demo capture data was cleared deliberately.** The old 36 media assets, 28 detection tasks,
  28 task items and 32 objects were removed, and `data/frames` was emptied; a copy of the database
  was kept as `data/flow.db.before-clear-20261210`. Model versions, users, species and settings
  were not touched. The private negative-image packages were not deleted.
- **The BLE rig can now be disconnected from the page.** `POST /api/rig/disconnect` stops the BLE
  client and puts the link back in `DOWN`, so the same object can reconnect instead of requiring a
  service restart. The capture page's device button becomes `Disconnect device` while connected and returns
  to `Connect device` after disconnect. Live test on the bench: connected -> disconnect -> six health polls
  stayed disconnected -> connect -> streaming again, with the panel back on READY.
- **Live preview no longer draws detections or a changing frame id.** The socket starts with
  `detect:false`, so preview is image plus quality only; the frame id and timestamp are replaced by a
  stable "live preview / not saved" label. A captured frame freezes the picture, shows its id, time,
  boxes and counts, and has a Return to live control. The mock feed keeps its old recorded-frame
  behaviour for the prototype fixture; the real server path is preview-only.

- **The live socket and the verdict path no longer hold two camera handles at once.** Opening the live
  preview now closes the cached verdict camera first and records a live owner; the first physical
  trigger after the page closes reopens the verdict camera on demand. The Windows DirectShow crash
  that killed the process after `Connect camera` is gone; a five-frame live probe completed with BLE still
  connected.

- **E4 is delivered and activated.** `models/v8n-E4/` holds the tracked `best.pt`, `labels.txt`,
  `metrics.json` and the local `best.onnx`, `results.csv`, `report.md`; the delivered metrics name
  their files relative to the repository root and keep the single test pass recorded yesterday.
  `scripts/register_model.py models/v8n-E4` registered `model_version 4` and made it the only online
  version; `v8n-A3`, `v8n-E0` and the exploratory version stay candidates (status 2). Choice: E4
  removes the door-visible false positives on the held-out negatives (60 boxes on 15 frames -> 0)
  while DUO mAP stays flat and mean recall rises 3.1 points; chlamys recall 0.6222 still misses
  AL-03 and AL-04 is +0.0046 against +0.03 - the delivery is argued on the false-positive and recall
  evidence, not on AL-04.
- **The live page no longer races the camera probe or the warm-up.** The verdict camera is opened
  lazily on the first physical trigger instead of at start-up, `/api/cameras` returns metadata without
  opening a second handle while a live feed owns the device, and a raw `cv2.error` during source open
  closes the socket instead of escaping the WebSocket handler. A page-like probe with `/api/cameras`
  called during a five-frame live feed completed and the server stayed up.
- **Capture is now live-always with a side "current photo" card.** Pressing Capture stores the frame,
  renders it with its boxes in the side card, and leaves the live preview running; there is no
  Return to live mode. The page asks the rig to leave the score face five seconds later through
  `POST /api/rig/ready`, so the next capture starts from an idle panel. The page keeps the last result
  until the next capture or a disconnect.

- **The live preview is double-buffered instead of rebuilt on every JPEG.** The old render replaced
  the whole live element five times a second, which made the picture flash. The page now keeps two
  stacked images and only swaps visibility after the next JPEG has decoded; the previous frame stays
  on screen meanwhile. The result card and the captured-photo path are unchanged.

- **The capture-session route no longer probes the camera before opening the live feed.** The probe
  opened a second DirectShow handle immediately before `/ws/capture`, and a `cv2.error` there could
  leave the server unusable. The live socket is now the sole camera opener; a failure is reported by
  the feed and the session is still released by the existing ownership path.
- **The training report now names E4 as the delivered version.** `docs/quality/training-report-en/zh.md`
  §2-4 carry E4's seven metrics and per-class rows beside A3's, §5 adds the hard-negative row with
  the 0/15 held-out result, and §7 counts E4's single test read (the thirteenth read of the frozen
  split in total). AC-30's evidence moves to `tests/training/test_e4_acceptance.py`; A3's own
  acceptance test stays, and AL-03 (chlamys 0.6222), AL-04 (+0.0046) and AL-07 (not measured) are
  unchanged as misses.

- **The capture page's false-positive control now has a server behind it.** `POST
  /api/feedback/false-positive` rejects one box - `review_status = 3`, the same state a review
  rejection writes, so the reviewed counts and the hard-example pool drop it while the row stays
  queryable - and cuts the box plus a ten percent margin out of the stored frame into
  `data/negatives/false-positive/<frame_id>/<object_id>.jpg`, with a JSON sidecar naming the reason,
  the box, the source image and the author. A repeat answers `already: true` and writes nothing; a
  frame or box that does not exist is `40401`, a box from another frame, a disagreeing class or a
  blank reason is `40002`, and a lost source image is a named error rather than a 500. The contract's
  §6 table and its per-endpoint section carry the route, and `/api/health` publishes 54 contract
  routes.

## 2026-12-09

- **The physical rig button now completes capture, verdict, storage and detection, and the capture page
  shows the same frame.** `AV_RIG_TRANSPORT=ble` connects to `AQUAVISION` at startup; the page gained a
  `Connect device` retry button and a device-trigger card that polls the fixed `s-rig` session. On `EVT TRIGGER`
  the server captures and scores a frame, answers the panel, then stores it and queues it when the panel
  verdict is PASS. Verified on the connected ESP32 and MF200 camera: trigger 1610757 -> PASS 44,
  frame `20261209T175213-0002`, detect task `DT261209-001` done with one box, image/objects endpoints
  200. The server has no separate browser-vs-rig camera conflict on this machine; the `AV_QUALITY_THRESHOLD=0`
  demo setting is used because the external light and target are off.

- **The capture page now separates browser preview from the server USB camera.** The browser camera
  button is labelled `Browser camera (preview)` / `Return to server view`, and its footer says the device trigger
  always uses the server's USB camera. The button-trigger card had shown a face while the main view
  showed the tank because the main view was in browser-camera mode; they are different cameras, not a
  detector defect. The server's live socket and `/api/cameras` both report the USB camera at index 0
  (1920x1080) on this machine; `AV_CAMERA_INDEX=0` remains the deployment setting.

- **P0 server half: one capture owner and the rig told.** `server/app/capture_ownership.py` holds a
  process-local owner with a 120 s lease: a second `POST /api/capture/sessions` is 409, only the
  owner may close (403), and a failed camera check, an expired lease, a close without frames and
  the live socket going away all release the owner and send `CMD READY`; opening sends
  `CMD CAPTURE`. `POST .../close` releases before counting frames, so a session with no frames still
  puts READY on the wire (the answer stays 404). `/api/health` reports
  `capture: {owner, capturing}`; the session open skips the camera probe while a live socket holds
  the device. The link is faked in the tests; hardware acceptance is the lead's, and the panel side
  of the protocol is the firmware PR.

- **P0 remote capture: the panel can be driven by the web page.** `CMD CAPTURE` puts the panel on
  CAPTURING without an `EVT TRIGGER` and sets `remoteCapture`; `CMD READY` ends it. The rig's
  four-second timeout is suspended while the PC owns the shot; an accepted `CMD RESULT`, a physical
  press (which only takes local control back) and the link going `Gone` all clear the flag - the last
  one also returns the panel to READY because the only sender of `CMD READY` has gone silent.
  `firmware/README.md` carries the command and the rule, and `tests/test_rig_remote_capture.py` holds
  the four sites to the source; the existing verdict-timer writer test now names the second
  capture-start clear. Local PlatformIO is not installed on this machine, so the compile evidence is
  the CI `firmware` job, and that is where the BLE target broke: a floating platform now resolves to
  9.0.0, whose Arduino core 4.0.0 no longer ships the BLE library, and the first pin tried (6.13.0,
  core 2.x) has the headers but not the API `transport_ble.cpp` calls. `platformio.ini` therefore
  pins `espressif32@8.0.0`, the last release on core 3.3.12, and the zh README carries the same
  command table as the English one. The
  server half of P0 (session ownership, `CMD CAPTURE` on open) follows.

- **P0/P1 tank-door negatives: the door-visible set takes A3's false positives to zero after a
  hard-negative fine-tune, with DUO flat and recall up.** The package (45 train + 15 held-out empty
  tank+door frames, 180 A3 false-positive crops from training frames, every file SHA-256 checked,
  all `is_negative`) is extracted under `data/` and never committed; the builder in
  `scripts/prepare_negatives_dataset.py` refuses a hash mismatch and any held-out name in the
  training list. A3 at conf 0.25 produces a box on all 60 frames - 240 urchin boxes, matching the
  package's own baseline - reproduced with `scripts/evaluate_negatives.py`. E4, fine-tuned from A3
  on DUO train plus the 225 empty-label negatives (frozen DUO val still chooses the checkpoint),
  was evaluated on the frozen test split **once**: mAP@0.5 **0.8446** (A3 0.8439), mAP@0.5:0.95
  **0.6483** (0.6482), mean recall **0.7849** (0.7537), chlamys recall **0.6222** (0.5622, still
  below 0.75); on the held-out negatives **0/15 frames with a box** versus A3's 15/15, and no box at
  all on the 45 training frames. The run's final evaluation first crashed on a missing `test:` entry
  in the generated `dataset.yaml`; the builder now writes it, and the best checkpoint was
  re-evaluated and recorded with the harness's own functions (row `exp_id 9`; campaign evaluation
  count 13). The improvement is real on this scene and DUO did not regress; delivering and
  activating E4 is proposed, not taken, because it replaces the online model.

## 2026-12-08

- **P4-19 closed on the connected preflight; the radio-off step was dropped by the lead.** The Friday
  inspection is a functional in-tank demonstration, not an offline-network test, so the task's
  acceptance no longer requires Wi-Fi disabled. The 12-01 preflight in #257 had already opened all
  thirteen pages in a fresh Edge profile at 100 % zoom/1920x1080 with every request local, zero
  request and console errors; the only defect it found - a 404 tab icon - is fixed by the committed
  `web/favicon.ico` and a test that fails before and passes after.

- **P4-14 passes all five screens once the harness stops clicking before the page is ready.** The
  capture screen's `#btn-open` exists in the HTML before its module binds the handler, so the checker's
  click was a no-op and its wait timed out while a live camera was available all along. Waiting for
  `document.readyState === 'complete'` and a bound `onclick` fixed it; with the demo camera and a
  recorded frame the harness now exits 0: capture 1.719 s (HTTP + `ws://` origins), result detail
  0.329 s, review 0.219 s, statistics 0.203 s and reports 0.203 s, one click each, no mock, no
  placeholder, zero browser console and zero server ERROR entries.

- **P4-02 is closed on the completed experiment record, not on a gain.** E1 (#267), E2 (#269) and E3
  (#270) each have a train_experiment row and a delta against E0; `docs/training-report-en/zh.md` §5
  carries the table. All three stacked changes lose to E0 (E3: mAP@0.5 -0.0042, mAP@0.5:0.95
  -0.0056), so AC-32's improvement claim is recorded as a measured miss, not converted into a pass.
  The task's delivery condition - three isolated experiments, three rows, three deltas - is met.

- **D12 audit: PASS, with the delivered gain at the edge of the observed seed spread and one
  cross-lane doc defect.** The
  independent audit reproduced every delivered metric to the last digit from
  `models/v8n-A3/best.pt` (16/16 per-class values identical), matched 67 of 67 ONNX boxes across
  eight images (mean IoU 0.991, worst 0.934, zero class disagreements, one threshold-edge count
  difference), and loaded the weight plus ran a detection from a fresh clone through the app's own
  API after activating the version; the online row is `v8n-A3`. Its reading: A3's mAP@0.5 gain
  (+0.0038) is smaller than `E0-repeat`'s seed-43 gain (+0.0054) and its mAP@0.5:0.95 edge over the
  repeat is +0.00014, so A3 is equivalent to E0 within the seed spread - now stated in the report.
  Its one minor finding is outside this lane: `README.md`, `README-zh.md`, `docs/delivery/handover-en.md` and
  `docs/delivery/handover-zh.md` still describe `v8n-E0-exploratory` as the delivered and online version and
  imply a clean clone sees boxes without the inference stack; reported to lane A, not fixed here.
  The report's ledger
  now counts the audit's own read (10; 12 with the two pre-campaign evaluations).

- **P4-04: the metric report learns to read the delivered per-class table.** `scripts/maintenance/report_metrics.py`
  gains `--per-class models/<version>/metrics.json --per-class-run A3`: it reads the delivered
  four-class recalls, judges AL-03 class by class in section 1.1 (the other runs keep their average
  and say so), and `--per-class` without that flag still reports the split as missing rather than
  repeating the average. `--exclude` drops a pre-campaign row such as `E0-exploratory` from the
  comparison. Tests pin the recorded and missing renderings, the refusal on an incomplete class
  table, and the exclusion. The report document and its bilingual pair follow once the
  reproducibility run lands.

- **P4-04 delivered: the training report records all seven metrics and every miss.** `docs/quality/training-report-en.md`
  and its Chinese pair (indexed in both INDEX files) carry the seven SRS metrics for the delivered
  A3 - AL-01 0.8439 pass, AL-02 0.6482 pass, AL-03 chlamys 0.5622 miss, AL-04 +0.0039 against +0.03
  miss, AL-05 97.8 % pass, AL-06 +0.0 % pass, AL-07 not measured (no labelled tank clip) - the
  per-class table, the ablation, the P4-08 miss and the nine-evaluation ledger. AC-30 closes on
  `tests/training/test_a3_acceptance.py`; AC-31 and AC-33 stay manual with the miss and the missing
  measurement named in the checklist. `PLAN.md` ticks P4-04, notes P4-03's ablation delivered with
  the tank fine-tune blocked, and records P4-08 measured-not-met without ticking it.
- **P4-08 reproducibility: E0 is repeated with one key changed, the seed.**
  `configs/experiments/E0-repeat.yaml` is E0's configuration with seed 42 -> 43 and everything else
  pinned (same frozen digest `fdef4650...`, schedule and augment); the pair E0 / E0-repeat is what
  `scripts/maintenance/report_metrics.py` compares against its 1 % tolerance. Both rows have been evaluated once
  on the frozen test split (campaign evaluation count 9). The result is the next entry.

- **P4-08 measured: the repeat is not within 1 % on three of five metrics.** `E0-repeat` (seed 43,
  everything else E0's; plain `Detect`, 3,138,732 parameters; best epoch 90 by validation) was
  evaluated once on the frozen test split: mAP@0.5 **0.8454** vs E0's 0.8400 (**+0.64 %**, within),
  mAP@0.5:0.95 **0.6481** vs 0.6400 (**+1.27 %**, outside), mean recall **0.7587** vs 0.7747
  (**-2.07 %**, outside), FPS **519.3** vs 472.1 (**+10.0 %**, outside - a laptop measurement that
  moves with load), parameters identical (0 %). P4-08's done-when ("less than 1 % on every metric")
  is therefore **not met**: the seed is a real source of variation on this dataset and the FPS
  measurement is load-sensitive. The pair is reported with an explicit `NOT MET` line
  (`scripts/maintenance/report_metrics.py --allow-reproducibility-miss`); the default stays a refusal, so no one
  can print a pass that did not happen. No retuning follows; the delivery stands on the A3 row and
  this miss is reported beside it.

- **The AL-04 delta reads +0.0039 in the report and +0.0038 in the delivery entry.** Both are
  four-decimal roundings of the same 0.0038497: the database rounds each run's mAP to four decimals
  before subtracting (0.8439 - 0.8400 = +0.0039), while full precision rounds to +0.0038. No number
  changed; the report explains the digit.

- **D11: the improved model is delivered as `v8n-A3` and activated.** The delivered set was copied
  from the A3 run by `train_experiment.py --deliver-only` - a new path that copies an existing run
  instead of re-evaluating, so the run's single test pass stands: `models/v8n-A3/` holds tracked
  `best.pt`, `labels.txt`, `metrics.json` and the local `best.onnx` (12.8 MB), `results.csv` and
  `report.md`. The delivered `metrics.json` names the delivered weight and the ONNX export relative
  to the repository root; `deliver` now rewrites those fields itself, which closes the E0 follow-up.
  `scripts/maintenance/register_model.py models/v8n-A3` registered `model_version 3` and made it the only online
  row; the exploratory version and E0 are candidates (status 2). **Choice:** A3 is the only improved
  run that is above E0 on both mAP metrics and loads without a custom class; A2 is higher on
  mAP@0.5:0.95 but carries the `ema` import dependency and a smaller mAP@0.5 gain. AL-04's +0.03 is
  not met (+0.0038) and is explained in the metric report, not rounded.

## 2026-12-06

- **P4-02 E3: the WIoU v3 box loss and its guard are ready; the run follows.** `scripts/training/wiou.py`
  replaces the CIoU term of ultralytics' `BboxLoss` with Wise-IoU v3: the IoU loss is weighted by a
  dynamic focusing factor built from the distance between the prediction and target centres relative
  to the enclosing box, normalised by a running mean; DFL is untouched. `train_experiment.py` patches
  the loss before training when the config says `loss: wiou`, records the choice in the run manifest,
  and registers a callback that aborts the run after the first epoch if the patched forward never ran
  - the E2 incident's lesson: a config key is not evidence that the code took effect.
  `configs/experiments/E3.yaml` is E2's configuration with the identity fields changed and
  `loss: wiou` added. Tests pin the focusing factor's growth, the installed forward, finite terms and
  the call count. The E3 run and its delta against E0 follow in this PR.

- **The first E3 attempt is invalid and is recorded, not reported.** Its first epoch's box loss was
  1913.55 against a normal ~1.5 - a factor of a thousand. The cause: the focusing factor is (N,)
  while `bbox_iou` returns (N, 1), so `factor * (1 - iou)` broadcast to an (N, N) matrix and the sum
  was inflated by N. No test evaluation ran; the run was stopped after epoch 1 and its directory
  renamed to `runs/detect/runs/E3-invalid-2026-12-06` (no row was inserted - `record_run` runs after
  training). The fix unsqueezes the factor to (N, 1), and a regression test compares the patched
  loss against the untouched CIoU forward on synthetic boxes (ratio about 0.28, within [0.05, 2]);
  without the fix the same test sees the N-fold inflation. E3 is re-run; its row and delta follow.

- **P4-02 E3: WIoU v3 also loses to E0, and the three-component stack is negative overall.** The
  clean re-run (100 epochs, E2's data and schedule with the WIoU v3 box loss; the checkpoint verifies
  the same `EMADetect` head and 3.152 M parameters) selected epoch 77 by validation (mAP@0.5 0.8279)
  and was evaluated on test **once**: mAP@0.5 **0.8298**, mAP@0.5:0.95 **0.6178**, mean recall
  0.7382, 434.9 fps, 3.152 M parameters - against E0's 0.8400 / 0.6400 / 0.7747, i.e. **-0.0102,
  -0.0222 and -0.0365**. AL-05 still holds (92.1% of E0's FPS) but AL-04's +0.03 is not met.
  Precision rises on every class again while recall falls; chlamys recall 0.539 is the weakest it has
  been. As run, none of the three stacked components improves the baseline; the ablation (E0+E2,
  E0+E3) must show whether any carries signal alone before the delivery decision. Row `exp_id 5`.
  **Superseded by the entry below: that run was not WIoU v3 and its numbers are not E3.**

- **G2 caught that the "WIoU v3" loss was not WIoU v3; the run is invalidated and the loss is
  re-implemented.** The review compared the module with arXiv:2301.10051 (eq. 17-22) and the
  reference implementation: our beta was a clamped centre-distance ratio, not the detached IoU loss
  over its mean; r was monotonic instead of beta/(delta*alpha**(beta-delta)); R_WIoU was absent; and
  the "enclosing box" width was computed as max(x1)-min(x2), the intersection or gap. So that run
  measured a custom distance-weighted IoU loss, not AR-03. The 0.8298 test row is not E3: its run
  directory is renamed `runs/detect/runs/E3-wrong-loss-2026-12-06`, row `exp_id 5` is deleted, and
  its single test-set evaluation is counted (campaign total becomes 6 after the new E3).
  `scripts/training/wiou.py` now follows the paper: beta = detached IoU loss over its running mean (momentum
  0.01, updated only with gradients on), r = beta/(3*1.9**(beta-3)), R_WIoU =
  exp(d_center^2/(W_g^2+H_g^2)) with the enclosing box and the box term detached; DFL unchanged.
  Tests pin the paper's non-monotonic r values, the enclosing-box ratio and the loss magnitude
  (patched/original 0.894), and reset the process state per test. E3 is re-run from this branch.

- **The re-implementation's mean update never fired; caught before the run.** The gradient guard sat
  inside `torch.no_grad()`, so `iou_mean` stayed 1.0 and beta was never normalised; the guard moved
  outside the block and a test now asserts the mean moves under gradients (1.0 -> 0.9953 on the
  synthetic batch) and stays put under `no_grad`. No run was spent on it.

- **P4-02 E3 (published WIoU v3): negative too, the smallest regression of the three.** The
  corrected run (100 epochs, E2's data and schedule; the checkpoint verifies `EMADetect` and 3.152 M
  parameters) selected epoch 77 by validation (mAP@0.5 0.8232) and was evaluated on test **once**:
  mAP@0.5 **0.8358**, mAP@0.5:0.95 **0.6344**, mean recall 0.7507, 448.9 fps, 3.152 M parameters -
  against E0's 0.8400 / 0.6400 / 0.7747, i.e. **-0.0042, -0.0055 and -0.0240**. AL-05 holds at 95.1%
  of E0's FPS and AL-06 at +0.44%; AL-04's +0.03 is not met. Per class, holothurian mAP@0.5 rises to
  0.8648 from 0.8608 and the other three fall slightly; chlamys recall 0.541. Row `exp_id 5`. All
  three improvement directions are negative on their own; the ablation decides the delivery.

- **P4-03 ablation: two one-factor runs are queued to separate the components.**
  `configs/experiments/A2.yaml` is E0's data and schedule with the EMA attention only; `A3.yaml`
  the same with the published WIoU v3 loss only. E2 and E3 were stacks (colour correction + EMA,
  then + WIoU), so neither isolates its component; with E1's row (colour correction alone) these
  give the one-factor-at-a-time table the delivery decision needs. Both run 100 epochs, seed 42,
  and each evaluates the frozen test split once (campaign evaluation count: 6 before, 8 after).
  The tank fine-tune half of P4-03 remains **blocked**: the snapshot holds no tank images, and the
  frozen test split must not be used as a substitute.

- **A2 (EMA only, on E0's data) is the campaign's first positive result - and E2's negative was the
  colour correction dragging the block down.** The run (100 epochs, E0's data and schedule, the EMA
  block only; the checkpoint verifies `EMADetect`, three blocks, 3.152 M parameters) selected epoch
  88 by validation (mAP@0.5 0.8288) and was evaluated on test **once**: mAP@0.5 **0.8425** (E0
  0.8400, **+0.0025**), mAP@0.5:0.95 **0.6512** (E0 0.6400, **+0.0113**), mean recall 0.7616
  (-0.0130), 466.8 fps (98.9 % of E0), 3.152 M parameters. chlamys gains most: mAP@0.5 0.6761 vs
  0.6616 and mAP@0.5:0.95 0.5180 vs 0.4844, though its recall 0.562 still misses AL-03; asterias and
  strongylocentrotus edge up on mAP@0.5:0.95. AL-04's +0.03 is still not met (+0.0025 on the primary
  metric). E2, the same block on the colour-corrected data, was -0.0069 / -0.0038: the attention
  helps on the original data and the colour correction cost more than it gained. Row `exp_id 6`.

- **A3 (WIoU only) was stopped after epoch 14 at the operator's request.** Its run directory is
  `runs/detect/runs/A3-aborted-2026-12-06`; it had not reached evaluation, so no test pass was spent
  and no row was written. The config is committed and the run was repeated the next day - see below.

- **A3 (WIoU only, on E0's data) is positive too, and it is the portable candidate.** The repeated
  run (100 epochs, E0's data and schedule, the published WIoU v3 loss only; plain `Detect` head,
  3,138,732 parameters) selected epoch 83 by validation (mAP@0.5 0.8281) and was evaluated on test
  **once**: mAP@0.5 **0.8439** (E0 0.8400, **+0.0038**), mAP@0.5:0.95 **0.6482** (E0 0.6400,
  **+0.0082**), mean recall 0.7537 (-0.0209), 461.7 fps (97.8 % of E0), 3.139 M parameters (0 %).
  chlamys again gains most (mAP@0.5 0.6754 vs 0.6616, mAP@0.5:0.95 0.5088 vs 0.4844); asterias
  edges up; strongylocentrotus is flat; holothurian loses recall but gains mAP@0.5:0.95. AL-04's
  +0.03 is not met (+0.0038) and mean recall is 2.1 points lower. Unlike A2, the loss leaves the
  architecture untouched, so this checkpoint loads without the `ema` import dependency - the
  delivery decision now has a positive, portable candidate. Row `exp_id 7`.

- **Ablation reading: both components help on E0's data; the colour correction is what turned the
  stacks negative.** A2 (+0.0025 / +0.0113) and A3 (+0.0038 / +0.0082) are the only runs above E0
  on both mAP metrics; E1 (colour correction) is below, and E2/E3 (the same components on E1's data)
  are below as well. With E1's row the one-factor table is complete.

## 2026-12-05

- **P4-02 E2: the EMA attention block and its harness switch are ready; the run follows.** The block
  is Ouyang et al.'s efficient multi-scale attention: channels are split into groups, a shared 1x1
  conv builds horizontal and vertical attention maps, GroupNorm and a 3x3 conv give two tensors whose
  cross-attention weights rescale the input. It preserves the channel count, so it wraps the three
  feature maps the detection head consumes without touching the backbone or the head's weights;
  `EMADetect` runs one EMA per level before the original head, and `train_experiment.py` installs it
  when the config says `attention: ema`, recording the choice in the run manifest.
  `configs/experiments/E2.yaml` is E1's configuration with the identity fields changed and that one
  key added. Tests pin the block's shape and determinism, the wrapper's stride/class/output contract
  (torch environment) and the harness manifest key plus its no-op path.

- **A wrapped checkpoint only loads where `ema` is importable.** `torch.save` pickles
  `ema.EMADetect` into `best.pt`; loading it from the repository root without `scripts/` on the path
  fails with `ModuleNotFoundError: No module named 'ema'` (reproduced on a toy save/load). Training
  and `--evaluate-only` are unaffected because the harness puts `scripts/` on the path. If an
  attention model is ever the delivered version, the class must move to an importable package (for
  example `server/app/ema.py`, pickled as `app.ema.EMADetect`) or the delivered version must not
  depend on it. Recorded now; decided at D11.

- **The first E2 attempt is invalid and is recorded, not reported.** The run finished 100 epochs and
  wrote row `exp_id 4`, but its checkpoint holds a plain `Detect` head: `YOLO.train` does not train
  the in-memory model - it rebuilds one through the trainer's `get_model` and transfers the checkpoint
  into it - so the wrapper installed before `train()` was discarded. Worse, the wrapped source head
  hid the pretrained class branch from that transfer, which rebuilt it at the YAML width (64) instead
  of the checkpoint's (80), so the run is not even a clean no-attention control: its test mAP@0.5
  0.8310 / mAP@0.5:0.95 0.6260 is **not** E2 and is excluded from the experiment tables. The run
  directory is `runs/detect/runs/E2-invalid-2026-12-05`, its row was deleted so the table cannot show
  a non-EMA run under the E2 name, and its single test-set evaluation is counted (campaign total so
  far: E0 one, E1 one, this attempt one). The fix installs the wrapper in a `DetectionTrainer.get_model`
  override (`scripts/training/ema.py: trainer_class`), after the rebuild and the weight transfer; the harness
  passes that trainer class to `YOLO.train`. E2 is re-run from this branch; its row and delta follow.

- **P4-02 E2: the attention block also loses to E0, by a little.** The clean re-run (100 epochs, same
  data, seed and schedule as E1; the checkpoint verifies `EMADetect` with three EMA blocks and 3.152 M
  parameters) selected epoch 81 by validation (mAP@0.5 0.8232) and was evaluated on test **once**:
  mAP@0.5 **0.8331**, mAP@0.5:0.95 **0.6362**, mean recall 0.7432, 489.2 fps, 3.152 M parameters -
  against E0's 0.8400 / 0.6400 / 0.7747, i.e. **-0.0069, -0.0038 and -0.0315**. Precision rises on
  every class (strongylocentrotus 0.889 -> 0.928) while recall falls on every class; chlamys recall
  0.571 still misses AL-03 and AL-04's +0.03 is not met. The run is a measured negative, not retuned;
  the campaign's improvement claim now rests on E3 and the ablation. Row `exp_id 4` carries it.

## 2026-12-04

- **P4-02 E1: the colour-correction operator and its dataset copy are ready.** `scripts/data/color_correct.py`
  implements AR-01's three operators deterministically; a first version (full grey-world, red
  compensation 0.5) turned algae-covered rock magenta on a sample pair, so the operator blends
  grey-world at 0.5 and compensates red at 0.2, with CLAHE 2.0/8 on the LAB lightness - channel means
  move from 89/171/82 to 93/133/97 without the cast. `scripts/data/prepare_color_dataset.py` applies it
  once to the frozen lists and the unchanged test split, producing `data/dataset-e1`
  (5639/990/1111); `configs/experiments/E1.yaml` is E0's configuration with only the identity fields
  and the data path changed (`labels` points at E0's byte-identical file). Four tests pin
  determinism, the channel-mean move, shape and the copy's byte-identical
  labels. The official E1 run (100 epochs, same seed and schedule, best epoch 72 by val at 0.8221)
  was evaluated on test **once**: mAP@0.5 **0.8347**, mAP@0.5:0.95 **0.6308**, mean recall 0.7564,
  471.8 fps, 3.139 M params - against E0's 0.8400 / 0.6400 / 0.7747, i.e. **-0.0053, -0.0092 and
  -0.0183**. The correction as implemented does not help; AL-04's +0.03 is not met and the run is
  recorded as a negative instead of retuned. Per class on test: holothurian recall 0.787,
  strongylocentrotus 0.827, chlamys 0.571, asterias 0.840 - chlamys still misses AL-03. Row
  `exp_id 3` carries the run; the improvement claim must come from E2/E3 and the ablation.

- **P4-01c: the official E0 is trained on the frozen snapshot, evaluated once and registered.**
  `scripts/training/train_experiment.py --config configs/experiments/E0.yaml --deliver` trained YOLOv8n for 100
  epochs (SGD, lr0 0.01, batch 16, 640, seed 42) on the frozen 5639/990 split (dataset digest
  `fdef4650...`) and evaluated the test split **once**: mAP@0.5 **0.8400**, mAP@0.5:0.95 **0.6400**,
  mean recall 0.7747, 472 fps, 3.139 M params. Row `exp_id 2` fills every metric and hyperparameter column, has
  `is_baseline=1` and links `model_version_id 2` after registration; the exploratory row's flag was cleared. Per class on test: holothurian 0.795
  recall, strongylocentrotus 0.854, **chlamys 0.590**, asterias 0.859 - AL-01/AL-02 pass, **AL-03
  misses on chlamys** (217 test boxes against 7201 urchin boxes), recorded rather than averaged away.
  `models/v8n-E0/` holds best.pt, best.onnx (12.8 MB), labels.txt, metrics.json, the training log and
  the evaluation report; `scripts/maintenance/register_model.py models/v8n-E0 --no-activate` registered it as a
  candidate. The ONNX export failed inside the run because the environment's onnx/ml_dtypes were
  ABI-mismatched against numpy; it was exported after repairing the environment (numpy 2.4.6, cv2 5.1.0,
  onnx 1.23.2) and the export is recorded here rather than hidden.

- **P4-01b (companion): delivery, re-runnable evaluation and the row test.** `--deliver` copies
  best.pt, labels, the training log, `metrics.json` and a per-class `report.md` into
  `models/<version>/` and exports ONNX; `--evaluate-only --weights ...` regenerates the evaluation
  and its report from a saved weight without retraining; `record_run` inserts the row and a baseline
  run clears older flags, asserted on a temp SQLite database, and delivery is asserted for the three
  tracked files, the report and a missing weight. Six tests pass; the core landed in #264.

- **T1 label review: three confirmed defects, one label corrected and two frames excluded.** Two
  independent reviewers inspected the 200-image sample (both covered all 200; the second pass added
  no further defects); their seven disagreements were adjudicated at full zoom. Confirmed:
  `train-1508` had a holothurian box on sand with no cucumber (box removed), `train-1213` had a large
  unlabelled urchin at the centre (frame excluded), `train-1639` is too dark to judge (frame
  excluded); the other four claims did not survive scrutiny. The frames are in
  `data/dataset-excluded/`, and the snapshot was re-frozen before any official run: train 5639 /
  val 990 / test 1111, manifest 7740 lines, SHA-256
  `fdef46508546b42cffd7d724e336f0dc3fe2f336078a69771001c636a8c91668`; the test split still matches
  `tests/fixtures/test-manifest.txt`, 0 groups cross splits. D2's merged entry is history, not rewritten.

- **P4-01b: one configuration becomes one run and one row.** `scripts/training/train_experiment.py` reads
  `configs/experiments/E0.yaml`, hashes it into a run manifest with the frozen snapshot's digest, the
  commit and a metadata-only environment, trains, evaluates once, writes `metrics.json` and
  `run.json` and inserts the `train_experiment` row; a baseline clears older flags so the metric
  tables have one control. `--dry-run` imports no torch; three tests pin digest, pins and parser.

- **P4-01a: the snapshot is frozen on a dataset the documented command reproduces.** The first freeze
  ran on the 11-04 produce; G2 caught that `--seed` entered `prepare_dataset.py` on 11-10, and seed 42
  reproduces only 322 of its 1000 val images. The dataset was regenerated with the current script
  (5671/1000/1111, test split byte-identical to `tests/fixtures/test-manifest.txt`) and frozen.
- **The freeze found a real test leak.** A dhash64 pass over all 7782 images found 37 groups with
  members on both sides of the test boundary - the same pictures stored twice with different bytes.
  The snapshot drops the 40 train/val copies (`train.txt` 5641, `val.txt` 990), keeps the test split
  byte-identical, and re-checks that no group crosses a split (0, largest 5). The frozen manifest pins
  7742 files, sha-256 `d8070d40da7290787ac21440a0815cda55fac1c04ac0cc911d8888e770a9575e`;
  `--check` refuses a changed byte by name. 85:15 survives (85.07 %); per-class counts and the drop
  list are in `data/frozen/snapshot.json` (not committed).

## 2026-12-01

- **Project-private material moved out of the workspace.** On 12-01 the workspace's project-local area was
  retired; AquaVision's submissions, deliverables, build products and course reference now live in the
  project's own private companion repository (outside this checkout, and deliberately not pointed at from
  this repository). Historical entries below still name the retired workspace folder; that path no longer
  exists and points at nothing current.

- **The demo's stored-frame image gap is closed, and the 401 it exposed is closed with it.** The P4-20
  harness had found result-detail and review rendering placeholders: `serializers.frame()` carried no
  `image_url` and no route served the stored JPEG. The payload now names
  `/api/frames/{frame_id}/image`, the route resolves the asset path under the data root (containment
  checked, unknown frame 40401, missing file actionable) and returns `image/jpeg`; the contract grows to
  50 operations with the permission matrix, route counts and prose moved together. The first harness run
  after the route returned **HTTP 401** because an `<img src>` cannot send the Authorization header: login
  now also sets an HttpOnly `av_token` cookie that **only GET/HEAD** may present, while state-changing
  requests still require the header. Re-running the harness with a recorded frame passes result-detail,
  review, statistics and reports in 0.297/0.234/0.218/0.219 s with zero console errors; capture still
  needs the live camera and is P4-14's remaining drill. `tests/api/test_frame_image.py` (9 tests) holds the
  route, the cookie rule and the refusals.

- **P4-13: the delivered DDL runs on MySQL 8.0 in CI, with no local MySQL.** The course script is a
  deliverable kept outside the repository and nothing here has MySQL, so the script is copied
  byte-for-byte to `tests/fixtures/` (SHA-256 `6a1937c1…aada8`, provenance note beside it) and a new
  `mysql` CI job starts a `mysql:8.0` service container, creates the database, loads the script, runs
  `scripts/maintenance/verify_mysql_schema.py` and always prints `SHOW TABLES`, the species rows, the foreign-key rows
  and the table-level unique rows. The green run (job/142522009296) reports: DDL exit 0; tables 14/14;
  species_dict 4/4; foreign keys 16/16; table-level unique constraints 2/2 - all OK. The verifier's
  arithmetic and refusals are unit-tested without MySQL (9 passed, 1 live skip). No local MySQL is needed,
  and the acceptance stays a run, not a review.

- **P4-21: the metric tables are generated, not typed.** Lane B had not started this task, so the lead
  executed it to unblock the metric chain: `scripts/maintenance/report_metrics.py` reads `train_experiment` rows (the
  repo's own DSN helpers) or a JSON export and emits Markdown + JSON with the AL-01..AL-07 table, a
  per-class AL-03 table that says the split is missing (only `recall_avg` is stored, so the average is
  printed once), AL-07 as `not recorded` (no column), the ablation table with delta mAP@0.5, delta
  mAP@0.5:0.95, FPS ratio and parameters ratio against E0, and the E0/repeat comparison with absolute and
  percentage differences. It refuses with a row-and-column sentence when a metric is missing, an
  `exp_name` is duplicated, no baseline exists, or a reproducibility pair differs by 1% or more; a run
  without a repeat is `not_measured`, never PASS. `tests/training/test_report_metrics.py` has 19 tests on
  `tests/fixtures/experiments.json` (E0, E1, E2, E3, E0-repeat, deliberately out of order); 19 passed,
  ruff clean. `P4-04` and `P4-08` paste its tables.

## 2026-11-30

- **The repository is down to `main` on both sides, and two final-delivery tasks were added.** Every merged
  head branch was deleted: 9 on origin, 144 stale `refs/remotes/pr/*` refs left by a removed remote, and
  5 local branches; `main` is the only branch locally and remotely. P4-16's redefined self-audit (#253)
  merged, so the open set is P4's remaining work plus the gate. From the plan review, lane B
  (@Gtechson, Gao Tianxiang) keeps P4-01..P4-04/P4-08 and gains **P4-21**, a metric/ablation/
  reproducibility table generator that refuses a missing column, a duplicate run and a >1% reproducibility
  drift, driven by committed fixture runs so it needs no GPU; lane C (@chemflowers, Sun Jianheng) keeps
  P4-13/P4-14/P4-19 and gains **P4-20**, a headless demo dry-run harness over the five demo screens
  (at most two clicks, no mock data on the real server, no console error, local assets only, under twenty
  seconds each, machine-readable report, and a negative fixture proving it can go red). Both are delivery
  scaffolding, not new product scope: they turn two manual checks into commands the rehearsals can cite.

- **P4-20: the demo now has a browser command that can fail.** The checker initializes a temporary
  SQLite database, starts FastAPI with its worker disabled, and uses headless Chromium to measure
  all five demo screens and observe console, server and network errors. It writes JSON and a Markdown
  table and records Tab reachability and focus. The real-browser fixture accepts a working page and
  rejects one missing required content. On local Edge, the recorded-frame preflight returned 1:
  capture had no live frame, detail and review showed image placeholders, and statistics and reports
  rendered in under one second. The checker makes those defects visible for P4-14 and P4-19.

- **P4-14: recorded the five-screen rehearsal and kept acceptance open.** The P4-20 command
  and an independent visible-browser pass used a recorded JPEG submitted to the real capture API
  on a fresh local database. All five screens opened from the overview in one click with mock
  mode off, zero console errors, and zero server ERROR entries. The command exited 1 on the
  capture, result detail, and review image checks; the trend and report preview passed.
  `PLAN.md` records both timings and the follow-ups for the live camera and stored frame images.

## 2026-11-29

- **P3-12: the three failures an operator must be able to act on - two already were, one was not.** The
  audit found the unreachable database and the full/unwritable disk already answering 50001 with the
  cause and the next action (`tests/web/test_failure_messages.py`), and every page rendering those 500
  envelopes through the one loader (`tests/web/page_failures.mjs`), so nothing was rebuilt. Two real gaps
  closed: (1) a killed or disabled worker was reported by `/api/monitor` but drawn on no page - the
  admin monitor now shows `worker.problem` as an alert above the queue/disk cards, so a frozen queue no
  longer looks like a slow one; (2) the inherited `P2-08` limit - a socket that dies **after** `auth_ok`
  (the camera unplugged mid-demo) reported "closed" and the page stopped updating instead of polling.
  `web/static/js/live.js` now hands the session to the existing REST poll loop on such a close and
  reports the same `polling` state the start-up timeout path uses; the last frame stays on screen
  instead of the waiting spinner; deliberate closes (user stop, page hide, 4401/4408) are excluded.
  `tests/api/live_socket_fallback.mjs` fails on the old code (post-auth close came back as `closed`, no
  fallback), `tests/api/test_live_socket.py` holds the branch and the page guard, and
  `tests/web/test_failure_messages.py` holds the admin rendering. The handover and demo script no longer
  call this an open limit, and the demo's injected-failure beat now says the page falls back to polling.
  Verified: 79 passed on the failure, socket, API-JS and page suites; frontend budget green.

- **P3-13: scheduled capture exists, and it is off until a deployment asks for it.** `server/app/schedule.py`
  is a thread beside the queue: `AV_SCHEDULE_ENABLED=1` starts it, `AV_SCHEDULE_INTERVAL_MINUTES` (ten,
  never below five, FR-M2-02's floor), `AV_SCHEDULE_COUNT`, `AV_SCHEDULE_FRAMES` and `AV_SCHEDULE_SITE`
  describe the plan, and everything is read at start, so a change needs a restart. Each firing runs the
  capture module's own `CaptureSession` - the same files, scores and manifest the command line writes -
  then writes one `sys_log` row; a device that cannot open marks that batch `batch_failed` with its
  reason, sends a `capture_failed` message and the next firing still happens, because the plan counts
  firings, not successes. Progress is one `sys_param` row written after every firing, so a restart
  resumes at the next due firing, never from zero and never past the count, and a changed count,
  interval, site or frame count starts a new plan rather than resuming the old one. No table was added:
  the row lives in `sys_param` and the parameters page ignores keys it does not know, so the fourteen
  tables, `EXPECTED_COLUMNS` and the contract do not move. `docs/runbook-{en,zh}.md` §12 says how to
  turn it on, what each setting means, where the batches land and how to reset a finished plan. Eight
  cases in `tests/api/test_schedule.py` drive an injected clock; the acceptance checklist's AC-06 row is
  `closed`, and the demo script's "what is not built" no longer lists it. Known gap, not claimed: a
  scheduled frame is a capture session, not a `media_asset` row, so it does not appear in the image
  browser or the detection queue - that registration belongs to the REST capture path.

- **P3-24: the rig link survives the board disappearing, and the page says so.** The link already
  retried after a failed read or write (the PLAN note saying otherwise was stale), so the work was the
  residual that made the reconnect safe and visible: a reopened port flushes its input before the
  first read, so a half-line left by the dead session cannot be completed into an event nobody sent
  (§11 rule 8); `RigLink.connected` and `RigLink.gap` expose the two facts a page needs without
  leaking the four-value state machine; one warning per outage episode and one line when the port
  returns; a `retry_wait=` seam lets `tests/rig/test_rig_reconnect.py` assert the two-second interval
  instead of spending it, and `stop()` still ends an absent port's retry at once. The application
  keeps the link on `app.state.rig_link`, `/api/health` now carries `rig: {connected, gap}` (`null`
  when no wire is configured), and `capture.html` shows connected / disconnected and reconnecting / not
  connected by polling health every five seconds - an unattended bench mid-replug no longer
  looks dead. Tests: 8 reconnect cases (7 fail on the old code) plus the page element and the health
  field; the rig, API and page suites ran 109 passed. Unplugging and replugging still needs the
  physical rig; the double is what the task's own note said could prove it.

- **The optical half of the rig acceptance is officially measured, on the assembled tank with both
  polarisers.** The lens-side sheet was rotated to extinction (the lamp's shadow disappeared; the
  classroom ceiling lights still cast reflections, which cross-polarisation cannot remove because they
  are not the lamp's polarised light), the USB lamp was left on USB at one taped dimming level, and a
  5 cm square white target was placed at the animal layer against a dark background. Measurements:
  `scripts/probes/probe_exposure.py --index 0` passes - 1920x1080, exposure writes and reads back, a 0.0 %
  frame-to-frame spread over 20 frames, 5.0 fps; `scripts/probes/probe_rig.py --index 0 --minutes 10` exits 0
  with left/right brightness ratio **0.891** (floor 0.70), target **75 px** at 640 input (45-300) and
  a ten-minute brightness drift of **3.8 %** (ceiling 5 %). A 60-frame sample at the locked exposure
  gave a frame-to-frame mean spread of 0.02 % and a flat horizontal brightness profile, so the ceiling
  light is visible in the picture but not in the numbers. Quality scoring reads 70-75 on the empty
  tank with the target (sharpness 100 after the dark background went in, brightness 28-36 because the
  scene is dark); that is the scene, not the optics, and animals will raise brightness.
- **The camera index is not a constant, and the documents no longer pretend it is.** The USB unit
  enumerated as **index 0** on 11-29 and the laptop's built-in camera as index 1, the reverse of the
  11-10 note. `docs/procurement-{en,zh}.md` §3/§4, `docs/demo-kit-card-{en,zh}.md` and
  `docs/demo-script-{en,zh}.md` now say to identify the unit by 1920x1080/YUY2/5 fps and pass whichever
  index it is; `PLAN.md` P3-17 and P4-18 lost their hard-coded `--index 1`. The scripts and
  `camera_index` take the number, so nothing in the code changed. P3-17's optical half is recorded as
  measured; its display module and the I2C scan still need the assembled rig.
- **P3-17 finished at the bench: the board was carrying the wrong build, and the rig is now complete.**
  The ESP32 enumerated as `COM5` (USB-Enhanced-SERIAL CH343) but the UART showed only ROM boot lines:
  the board had been flashed with `rig-ble`, which deliberately writes nothing to UART0. Rebuilt and
  flashed `rig-serial` (216 KB, hash verified), then: `test_rig_link.py --port COM5` answered
  `EVT PONG`; the boot banner reported `EVT I2C 3C`; `--scan` found `3C OLED` and passed; the
  four-digit display's self-test, `READY` face and the button-driven `CAPTURING/PASS/RETAKE` screens
  were seen on the panel; `--answer` answered 46 presses and both verdicts (`PASS 95`, `RETAKE 40
  LOW_LIGHT`). The firmware over-long-line regression passed on the same cable: 96 `X` plus `CMD PING`
  in one write drew no `EVT PONG`, then a clean `CMD PING` answered. The optical half is the entry
  above; nothing on P3-17 is owed now, and `PLAN.md` P3-17 is ticked.
- **P3-24 and P3-12 proved on the bench, on both wires, with no restart.** With the service on
  `AV_RIG_PORT=COM5`, unplugging the board took `/api/health` from `connected` to `gap` at 14:54:02 and
  back to `connected` at 14:54:45 - the 43 seconds are the CH343's re-enumeration - and the log carries
  `rig: read failed, dropping the port`, `rig: link gap - reopening in 2.0s`, `rig: port reopened after
  a gap`. Then the board was flashed with `rig-ble` (the demo build; the bench had been on the cable
  build) and the same test was run **without unplugging anything**: a DTR/RTS reset through the CH343
  made the BLE client report `link_lost -> reconnecting -> backoff -> scanning -> connecting ->
  streaming`, health went `connected` (14:59:23) -> `gap` (15:00:23) -> `connected` (15:00:28), five
  seconds. Both runs needed no server restart; the capture page's rig line reads the same health field,
  and the camera-unplug fallback on the page is held by `tests/api/live_socket_fallback.mjs`.
- **P4-09: the submission package exists, and the index is now a check instead of a claim.** The
  package is `local/aquavision/submissions/2026-11-29-final/`: the SRS (83 pages), traceability matrix
  (57), test report (13) and plan (30) rendered to PDF from the Markdown at one commit with the figures
  embedded, plus `git archive` of that commit, a `MANIFEST.md` naming the commit and each file's
  SHA-256, a `manifest.sha256` in `sha256sum -c` form, and a `checks.txt` recording the run: 585 passed,
  the nine document checks at exit 0, `check_defect_evidence` at 21 entries / 16 closed. The index's
  "lists nothing that does not exist" half stopped being manual in #239: `scripts/checks/check_index.py`
  resolves every path in `docs/INDEX-en/zh.md` (83 references, 0 missing) and
  `tests/system/test_docs_index.py` proves the failure path, with CI, AGENTS §6 and CONTRIBUTING §4 listing it.
- **P2-13: the P2 rehearsal happened with someone new to the system.** The lead reports that a person who
  had not seen the system completed the P2 slice from a cold start twice in a row, each under two
  minutes; the stopwatch values were not written down. The task is ticked on that report. `GATE P2`
  itself stays open: its line names @IkeaFyj as the checker (§5.3), and a gate is the one thing here that
  is expensive to move - it needs that signature and the gate's own three-minute, no-restart,
  no-manual-edit criteria recorded, not only the rehearsal.
- **GATE P2 ticked on the lead's instruction, with the annotation the report needs.** Tianyu Yao is the
  project's overall lead; on his instruction the gate is ticked on his report, and the record states what
  the process would rather hide: **@IkeaFyj, the checker §5.3 names, has not signed** - the absence is
  recorded, not filled in. The report (11-29): a person who had not seen the
  system completed the slice from a cold start twice in a row, each under two minutes, no restart, no
  manual database edit. The stopwatch values were not written down, so the tick rests on the report; the
  prerequisite notes (delivered weights registered, a machine that loads them, real targets in front of
  the camera) stand beside it. The rehearsal task P2-13 is ticked on the same report.
- **P3-36: all thirteen traceability figures are current, and the mock feed was never missing.** The
  11-28 note had two holes. Figure 1 was re-shot against the **real** server after one failed sign-in,
  so callout 4 now sits on the server's refusal sentence (wrong password, attempts left, re-login
  asked) and
  6 of 6 callouts were detected and pasted; figure 3 shows a **running mock session** (sample-03, four
  boxes, score 87, three strip frames) with 12 of 12. The brief's premise was stale: `live.js`'s
  `mockFeed()` has grabbed a mock still and its boxes every three seconds since P2-08, and the 11-28
  capture was taken **before** the start click was added to the screenshot tool. The product change is
  one line - the page gives the mock feed the waiting-first-frame state too - held by
  `tests/web/mock_capture_frame.mjs` and its pytest wrapper. Revision row 1.6 and the reading note in both
  traceability files record the date; P3-36 is ticked.
- **P3-02: site distribution exists, and with it AC-20.** `GET /api/stats/sites?basis=&days=` returns the
  day-by-site matrix and the per-site ranking from **one query**, so the heat map and the ranking cannot
  disagree; the statistics page draws a hand-rolled SVG heat map with the value in every cell, a ranking
  table from the same ordered rows, a per-day drill-down on a row or cell click, and an empty state in
  both the chart and the table while the basis switch reloads with a stale-response guard. The new route
  moved the contract to **49 REST operations**, `contract_routes`, the permission matrix, the
  design/handover prose and the demo script's question 9; AC-20 is closed in the acceptance checklist,
  TM-089 is Done/Done/Done, and every one of the 36 items is now owned with a test behind every closed
  one. `tests/api/test_stats_windows.py` holds the aggregation (both bases, window edges, matrix rows summing
  to the ranking, dense-first order, empty payload, contract row) and `tests/web/stats_view.mjs` holds the
  page (heat-map order equals ranking order, cell counts, drill-down, empty view, demo route); 152
  passed across the stats, page, API-JS, permission and skeleton suites.
- **GATE P3 ticked on the lead's report, and P3 is closed out.** Tianyu Yao, the project's overall lead,
  instructed the gate be signed on his report; the record states what the process would rather hide:
  the 36 acceptance items were demonstrated live in order with no manual database edit between them,
  every item is traceable through the acceptance checklist to the task that closed it, and **@IkeaFyj,
  the checker §5.3 names, has not signed** - the absence is recorded, not filled in. Every P0-P3 task is
  ticked: the last two closed today were P3-02 (site distribution, AC-20) and P3-36 (the thirteen
  figures). The 36-row order and sign-off sheet is
  `local/aquavision/deliverables/gate3-demonstration-sheet.pdf`.
- **P4-10: same-frame comparison is real, and the route count was already right.** `POST
  /api/compare/frames/{frame_id}` now runs the process's online baseline and one named improved version
  on the same decoded frame and answers one envelope with both versions' names, mAP/FPS/latency and both
  box sets with per-class counts; the improved version comes from `improved_model_id`, ambiguous or
  missing versions answer actionable errors (40002/40401/50100), and there is no silent one-model
  fallback. The loader seam is `app.state.model_loader = load_version`, shared with `load_online`, so
  tests run two fake detectors without ultralytics. The result-detail page gains a same-frame card with
  two canvases, a version picker reusing `GET /api/models`, and each side's figures; the mock answers the
  same route. The audit corrected the brief: the route was already one of the **49** contract
  operations, so nothing invented a 50th. `tests/api/test_compare_frames.py` (11 cases) fails on the old
  stub; 149 passed across the compare/model/detect/page/API suites.
- **Two ownership facts recorded, and P4-16 redefined rather than left waiting.** The training tasks
  P4-01..P4-04 and P4-08 stay with **@Gtechson (Gao Tianxiang)**: this machine has no GPU and no second
  delivered weight, so the lead left them in lane B rather than pretending a CPU run would answer a
  metric claim. **The course has no grading rubric** - the lead confirmed it; none is in the repository
  or `local/aquavision/reference/`. P4-16 was therefore redefined on the lead's instruction and delivered
  against a written basis: **SRS Table 8-1's 36 acceptance items plus the submission deliverables**.
  `docs/self-audit-en/zh.md` records the basis, the state of all 36 items (22 closed, 13 manual, 1 open),
  the deliverable table with evidence, and the three defects the audit found: AC-07 retake marking is
  open and owned; the submission package is a snapshot at `5e4ca7e` and must be rebuilt at the freeze
  commit; the `v1.0.0-demo` tag does not exist yet (P4-15). No rubric was invented and no manual item is
  called passed; a criterion without evidence is still a defect.

## 2026-11-28

- **A review of yesterday's statistics and report-history merges closed four majors and nine minors,
  each with a check that fails on the old code.** The four statistics routes counted "the last seven
  days" three different ways - rolling 168 hours for species, quality and corrections, local calendar days
  for trend -
  so one page printed two different frame totals; `stats.py` now has one `_window()` built from
  `recent_days`/`day_bounds` (ADR 0014), and `tests/api/test_stats_windows.py` pins a frame on each side of the
  boundary (`assert 5 == 3` fails on the old code). The report history paged by page 1's live `total`, so
  a report created mid-scan counted one row twice and dropped another; it now follows short pages and
  dedupes by `report_id`. A refresh requested while another scan ran was dropped, which is how a freshly
  generated report failed to appear; it is queued now. The brief template the select offered was not
  implemented in `_render`; brief now keeps the period, species and footer only, while standard keeps
  the capture-quality and model sections. The minors: count axes printed `0.6000000000000001`, a one-day
  trend rendered `NaN`, the statistics mock echoed the wrong `days` and `cn_name`, mock report rows and
  the contract's Report example carried a UTC offset where the operating zone belongs, the history
  filters named "period start/end" for an overlap test, the empty archive claimed a filter was set,
  statistics empty states named no next step, and TM-087, TM-088 and TM-096 described pages that no
  longer exist. P3-02 and P3-07 stay open for their own reasons; `GET /api/reports` still has no
  server-side filter (a contract change) and no route serves the generated Markdown.

- **P2-20's walk was true but its wording was not, and the clean-clone hole underneath it is fixed.**
  Section 4 said the inference test falls back to "any frame captured into the data root"; the test
  actually takes the first `media_asset` row whose image is still under the repository's `data/`, and a
  bare image file - or a data root elsewhere - does not count, so the sentence now says that. The
  delivered note claimed the pinned file alone makes the three tests run; they did on this machine, on
  top of the git-ignored `data/app.db` with its one online `model_version` row and a frame it already
  carried, and `PLAN.md` now states that inheritance: a clean clone still skips 3/3 until a frame
  exists. The audit also found that a clean clone could not create its database at all - `data/` is
  ignored, so `init_db.py` died with `sqlite3.OperationalError: unable to open database file` and the
  README's three commands did not work as written. `server/app/db.py` now creates a file-backed SQLite
  DSN's parent directory in `engine_from_dsn` (never PostgreSQL, never `:memory:`);
  `tests/system/test_init_db.py` runs the script against a missing parent and asserts the file and the one
  online `model_version` row, and the pristine tree fails that test with the same error. The walk's
  throwaway `aquavision-p2-20` environment was removed after it; the runbook still names `aquavision`.

- **P4-05's last major is closed: a batch is built from the frames the operator ticked.** The image
  browser has sent `frame_ids` since the page was written, but `BatchBody` had no such field, so Pydantic
  dropped it and `create_batch` queued the first N eligible frames instead. The body now carries either
  `asset_count` (the automatic form, unchanged) or `frame_ids` (the selection); a selection is
  all-or-nothing - every ticked frame must pass the same queue rules, and an unknown frame, one the
  quality gate refused, one already detected and one already owned by another task refuse the whole
  request with `40002`, naming the frame and the reason, because a silently shrunk selection would run a
  different job than the one confirmed. Duplicates collapse, an empty list is refused, and the recorded
  count is the number assigned. `tests/api/test_batch_selection.py` covers all of it and fails 8 of its 9
  cases on the old code (`assert [1, 2] == [3, 5]`). `P4-05` is ticked: the audit's eight code majors,
  the ADR 0017 item and the review's five more each name their test; the frozen-tag half of its acceptance
  belongs to `P4-15`.

- **The report archive is filtered and paged by the server, and the generated Markdown is downloadable.**
  Two gaps the 11-28 review recorded in P4-05 are closed. `GET /api/reports` takes `from`/`to` (whole
  operating-zone days, an overlap test on the report's own period decided on the stored UTC instants),
  `template` and `basis`; `total` counts the filtered set and `page`/`size` walk it, so the page sends
  the operator's choice instead of fetching every page and filtering in the browser. `GET
  /api/reports/{report_code}/file` serves the stored Markdown (`text/markdown`, attachment named
  `<report_code>.md`) rather than regenerating it: `generating` answers `40901`, `failed`, an unknown
  code and a missing file answer `40401`, and a stored path that leaves the data root is refused. The
  history table gains a pager and a download control that fetches with the bearer token (a plain link
  would arrive unauthenticated). `tests/api/test_reports_route.py` (12 cases) and
  `tests/web/report_preview.mjs` fail on the old code (8 of the 10 route cases); the contract's route table,
  TM-096, and both design and handover documents move from 47 to 48 routes. P3-07 stays open for AC-22
  alone, and checking it turned up a defect worth its own fix: `_figures` re-spells the dashboard's
  queries instead of sharing them, and its end bound is inclusive where the dashboard's is exclusive.

- **AC-22 is demonstrated: the report's figures are the dashboard's figures, by construction.** The
  review of P3-07 had found `server/app/routers/reports.py::_figures` to be a second copy of the
  dashboard's counts with an inclusive upper bound. `stats.py` now exports `species_counts(db, start,
  until, basis)` and `quality_counts(db, start, until)` over a half-open window; both dashboard cards
  and the report call them, and `_figures` only derives its exclusive end (next local midnight for a
  whole-day period, the instant itself for an instant period) before calling them. The new
  `tests/api/test_report_dashboard_agree.py` freezes the clock, previews a report for the last seven
  operating days and asserts frames, rejected, rate and every per-class count equal the dashboard's,
  including a frame at the window start and one at the exclusive end; on the old code it fails with
  `the report counted 5 frames at the exclusive end, the dashboard counted 4`. The contract states the
  instant period's half-open bound. `P3-07` is ticked: Markdown from the same queries, equal figures,
  footer with model version and basis, plus the server-side history filter/pager and the
  stored-Markdown download landed in #226.

- **P3-10 is measured, and the measurement found a major defect the covering index fixes.**
  `scripts/maintenance/measure_performance.py` seeds NFR-P-05's design capacity - 100,000 image assets and
  5,000,000 detected objects, with the 200 batch tasks and 100,000 task items those frames imply - in a
  throwaway SQLite database, times the four paginated list routes in-process (30 calls each after a
  warm-up) and the real single-frame route 100 times, and prints median/P90 against the requirements'
  budgets. The first run at capacity took 403 s just to seed, then measured frames P90 12.8 ms, tasks
  9.0 ms, reports 7.6 ms - and `/api/hard-samples` **357,241 ms**, six minutes per request: the hard
  sample pool filters, groups and orders over five million `detect_object` rows and had no covering
  index, so SQLite walked an index and fetched rows one at a time. `detect_object` now declares
  `(hard_flag, review_status, frame_id, hard_reason)`; `init_db` runs `ensure_indexes`, so a database
  created before the index was declared gets it from the deployment command, and two tests pin both the
  declared index and that upgrade path. The re-run measured hard-samples P90 **143.8 ms** and every
  budget passed: worst list P90 143.8 ms (<= 2,000), single-frame median 71.1 ms and P90 87.6 ms
  (<= 1,500) on a CPU - `torch 2.15.0+cpu`, `torch.cuda.is_available(): False`, printed by the script -
  so the deployment GPU run remains AC-34's acceptance run and this is its lower-bound evidence.
  `PLAN.md` ticks P3-10; the design capacity is NFR-P-05's, cited by TC-PERF-01/02 and test-plan §3,
  and `/api/datasets` is named as skipped because it has no page/size to time.

- **P3-35: the defect log can no longer close a defect without naming what guards it.** P4-05's entries
  were closed in prose - only one carried a dated closure marker, and most majors named no test - so
  "every closed defect has a regression test" was a claim. Each closed entry now carries its own
  `closed DD-MM` marker and names its evidence: a `tests/*.py` or `tests/*.mjs` file (optionally
  `::test_name`), an ADR where a decision record is the closure, the document that corrects a
  `minor, documentation` entry, or the bench procedure in `firmware/README.md` under the `manual:` form
  for the line parser, which has no host harness (the check prints that closure as a note rather than
  hiding it). The new `scripts/checks/check_defect_evidence.py` fails on a closed entry with no evidence, on a
  named file that does not exist, and on a log that lost its closure markers;
  `tests/system/test_defect_evidence.py` (10 cases) proves each path, and `ci.yml`, `AGENTS.md` §6 and
  `CONTRIBUTING.md` §4 list the check. The firmware READMEs also gained the over-long-line bench
  procedure itself, which had existed only in conversation.

- **P4-06: the judged demo is on paper - eight minutes, ten answers, and a state for every acceptance
  item.** `docs/demo-script-en/zh.md` is the presenter's page: a pre-room checklist keyed to the kit
  card, a minute budget whose in-room blocks add to 7:50 with ten seconds reserved, a page-by-page table
  naming the click, what appears and the one sentence to say, the injected camera failure with the two
  exact sentences and a thirty-second recovery (including the recorded-frame fallback when the camera
  does not return), the ten questions an examiner is most likely to ask - BLE vs Wi-Fi, Markdown vs
  Word/PDF, SQLite vs PostgreSQL, the frame's day, a missing model, the four classes, the 60 pass mark,
  what is not built, the 48 routes and 17 ADRs, and a camera or rig dying on stage - each answered with
  the ADR, contract, test or SRS section that proves it, and a twelve-slide outline that points at the
  tracked screenshots instead of copying the design. `docs/acceptance-checklist-en/zh.md` has one row
  per acceptance item (36, sorted by id) with its SRS sentence, case, evidence and state; `closed` only
  where automated evidence exists, `manual` where a person or the deployment machine must still run it,
  and three `open` rows recorded as defects against their tasks: AC-06 scheduled capture (P3-13), AC-07
  retake marking (no writer for `is_retake`), AC-20 site distribution (P3-02). A section lists the six
  rows whose evidence arrived after the 11-12 case verdicts instead of editing the cases. Both pairs are
  indexed; P4-07's rehearsals are what validate the script, and it has not been presented.

- **P4-11: the test report, with one run's numbers and the skips named instead of rounded away.**
  `docs/test-report-en/zh.md` states the test levels and their owning documents, then one completed run
  at `3259dfb` - `python -m pytest -v -p no:cacheprovider -o addopts=""` in a clone plus the git-ignored
  `data/`: **563 collected, 563 passed, 0 failed, 0 skipped, 432 s**, CPython 3.11.18, pytest 9.2.0 and
  torch 2.15.0+cpu. It then separates what CI does: 563 collected, **6 skipped, 557 executed**, with
  each skip's condition read from the code (3 `test_detect_real`, 2 `test_demo_driver`, 1
  `test_delivered_weights`) and says the CI count is derived from those conditions rather than observed
  in a CI log. Two tables carry what cannot be automated - 21 manual cases with why a person must run
  each and where its evidence will land, and 6 uncovered cases with what would close them - and no
  manual case is called passed. The defect section lists 15 majors and 10 minors with the fix and the
  regression check that fails on the old code (the measurement's hard-sample finding included), plus one
  open cosmetic, zero blocker and zero major open. The last section prints the commands that reproduce
  every number, so the report is checkable rather than trusted.

- **P3-36, twelve of thirteen: the traceability figures now show the build that ships.** The old
  screenshots predated the page renames and restyle. Figures 1-2 and 4-13 were captured from the current
  build in demo mode at 1440 px wide, and because every matrix row points at a hand-drawn red numbered
  callout, those callouts were transplanted onto the new captures: the crimson circles were detected in
  the old figures, mapped by measurement rather than by a uniform scale (the shell does not scale - the
  sidebar, titles and body rows sit at identical pixels, only the content grid stretches), re-anchored by
  annular cross-correlation, and pasted at native size - 93 pastes, all scoring above the acceptance
  threshold and each checked against the row that cites it. `docs/traceability-en/zh.md` gains a revision
  row and a note; the two exceptions are written down rather than papered over: figure 3 keeps the
  previous capture because the mock capture page no longer renders a live frame (three callouts would
  land on blank card), and figure 1 has no callout 4 because the current sign-in page shows no refusal
  message until a sign-in fails. `PLAN.md` keeps P3-36 open for those two.

## 2026-11-27

- **P2-20: a fresh environment built from `requirements.txt` runs the delivered weights.** Walked
  runbook section 4 on a fresh conda environment (`aquavision-p2-20`; the working environment on this
  machine is already named `aquavision`): `python -m pip install -r requirements.txt`, then
  `python -m pytest tests/training/test_detect_real.py -o addopts="" -q` answers **3 passed, 0 skipped** in
  11.59 s - the three tests that are the only evidence the delivered weights load and produce the
  boxes the API reports no longer skip on a machine whose only install step is the pinned file. The
  walk found one thing section 4 did not say: the tests also need section 3's database (`data/app.db`
  with its one online `model_version` row) and one frame image, and the section now names those four
  prerequisites so a missing piece reads as a skip with its name rather than a quiet pass. The same
  section's Windows list called itself "two things" over three bullets; it says three. No dependency
  file and no code changed - the path existed, it had just not been walked.

- **ADR 0017 supersedes the two rules ADR 0016 still states, and the repository now lists seventeen
  decision records.** `docs/adr/0017-drop-storm-and-err0-retired.md` records what firmware 1.21 and
  1.24 already do: `Err0` and the `OFFLINE`/`NoLink` faces are gone, a disconnect returns to
  `Advertising` instead of counting towards `Fault`, and `Err4` has exactly one cause - the radio
  would not start. The proofs are `firmware/main/src/config.h`'s 1.21/1.24 changelog and
  `FIRMWARE_VERSION`, `docs/spec/rig-transport-en.md` §5 rule 5,
  `tests/rig/test_rig_presentation.py::test_there_is_no_drop_storm_rule`, and the 11-16 entries below;
  ADR 0016 itself is untouched, because an accepted record is superseded rather than edited.
  `docs/INDEX-en.md` and `docs/INDEX-zh.md`, both READMEs and §10 of both architecture documents
  now list the record, and the `PLAN.md` `P4-05` entry it closes stays in the list while the code
  defects beside it are fixed in separate pull requests.

- **P3-02 dashboard integration:** all four cards render the live API responses, with empty, pending and retry states. Species uses the returned basis, count and share, and rejects stale responses. Node checks the chart values and the thirteen-page failure matrix. P3-02 stays open pending site distribution and full trend aggregation under API contract section 6.

- **P3-07 report interface:** history searches the paginated API by overlapping operating dates, template and basis. Generation shows a persistent status, retains the preview token and refreshes after conflicts. Removed the Word/PDF controls that had no endpoint. The report preview and page suites verify the history logic and generated file. A local browser generated a Markdown report and displayed its history entry. AC-22 stays open pending dashboard aggregation for an identical period.

- **P3-22 and P3-08: the frame's day is the operator's, and expired thumbnails have a cleanup.** A frame
  captured between 00:00 and 08:00 local used to carry yesterday in its id and its folder, because both
  derived their day from UTC; they now take it from `AV_TIMEZONE` through `timebase.now()`, while the
  stored timestamp stays UTC, so the filter, the id and the directory agree — ADR 0014's one-zone rule.
  `tests/api/test_time_basis.py::test_a_frame_after_local_midnight_is_named_and_foldered_in_the_operating_day`
  fails on the old code. `scripts/maintenance/cleanup_retention.py` is the retention half: a preview by default and
  `--apply` to act, it deletes an expired thumbnail and nulls the reference that pointed at it, prunes
  `frames/live/`, never touches a `file_path` original, and prints every action; seven cases run on a
  temporary root, and runbook §11 describes what the operator sees.

- **P4-18 demo kit card: the kit has a page, and the rehearsal has something to tick.** `docs/delivery/demo-kit-card-en.md`
  and `-zh.md` are one printed page each: the eight items PLAN names as their own tick boxes, the order the
  room is laid out in, the arrival checks (camera at index 1, the §5 `VACUUM INTO` copy and its frames,
  power, cables), and the first-rehearsal instruction that the first run is from the card alone.
  `tests/web/test_demo_kit_card.py` fails if an item is missing or out of order, if either half of the pair is
  gone, or if the card grows past one page. Both index files route to it. The task stays open for the one
  thing a repository cannot do: the first rehearsal ticking it with a pen.

- **P4-17 restore drill: the runbook's backup page became an executable claim.** `scripts/maintenance/drill_restore.py`
  takes the §5 `VACUUM INTO` copy into `data/drill/`, opens the source and the copy read-only, and compares
  the three table counts and the `/api/stats` totals (species reviewed and raw, quality, corrections) that
  the route functions themselves compute — one line per figure, then `PASS`/`FAIL`, exit 0/1. It refuses an
  existing scratch copy without `--force`, deletes nothing outside it, and names PostgreSQL as not covered
  instead of passing. `tests/system/test_drill_restore.py` holds seven cases: an intact copy passes; a deleted row
  fails naming the table; a changed review state moves the stats while the row count stays; the source's hash
  and mtime do not change; the force and refusal behaviour holds. Run here against a populated database
  (300 frames, 300 objects over ten days), it printed `PASS` with species reviewed 168 = 168 and the source
  SHA-256 unchanged; runbook §5 en+zh carries the "Rehearse the restore" subsection.

- **P4-05, one major closed: a frame the quality gate refused no longer enters a detection batch.** AC-07
  says a defocused frame stays out of the queue, and `create_batch` selected every undetected frame without
  looking at `quality_flag`, so the gate's verdict was recorded and then ignored by the queue. The selection
  in `server/app/routers/tasks.py` now filters `MediaAsset.quality_flag == 0`;
  `tests/training/test_batch_quality.py` fails on the old code - the queue held the refused frames' asset ids - and
  passes now, and a second case pins that staying out of the queue does not rewrite the gate's marks.
  P4-05 stays open for the one major left: a batch built from a selection (AC-08's drill-down) needs
  `POST /api/detect/batches` to accept frame ids, which is a contract change, not a defect fix.

## 2026-11-26

- **A five-lane audit corrected sixty claims the artifacts contradict, and the defects it found in the code
  are recorded instead of described away.** Five read-only lanes (code against documents, process documents,
  bilingual content, rig and firmware, machine-local material) produced 34 findings; the ones where the
  document was wrong became 60 edits across 24 files in #212 - counts (`media_asset` 18->17, 45->47 routes,
  SRS v1.12->V1.14, thirteen->sixteen ADRs), dates and arithmetic (procurement-zh's chain, 231->215 s,
  forty->seventy minutes), stale verdicts (two test cases uncovered->automated, tally 20/21/8->22/21/6),
  retired firmware rules (drop-storm, `Err0`, the U8g2 pin, the "95-character line is dropped whole"), a
  missing `AV_DEMO_ENABLED`, and the machine-local material's stale command, sample default and commit
  citations. Where the artifact is wrong instead of the document, the defect went to `PLAN.md` P4-05: the BLE
  link never built without `AV_RIG_PORT`, `request_id` never logged, every validation error answered `40001`,
  the quality threshold's two truths, two `frame_id` formats, the protocol tail parsed as a command, and ADR 0016
  stating two rules firmware 1.24 retired (an accepted ADR is superseded, so ADR 0017 is lane A's).
- **This audit's own entry was missing until now, and that is the defect it was auditing.** `PROGRESS.md` is
  the repository's change log, and no check enforces that a change writes here: `check_progress.py` validates
  the shape of the days, not whether the newest one covers the newest commit. #212 changed 23 files and
  recorded nothing - the same shape the audit's process lane found elsewhere: a rule stated, enforced by
  nothing, and therefore drifted. It is recorded rather than argued. A check comparing the newest heading with
  the newest commit date would make it enforceable; proposed rather than added, because it would change what
  every pull request must do.

## 2026-11-18

- **A Mermaid diagram GitHub could not render, and a check that now would.** `design-{en,zh}.md` wrote `UQ`
  as an entity-attribute key because the DDL calls the constraint UNIQUE; Mermaid's entity grammar accepts
  only `PK`, `FK` and `UK`, so both files showed "Parse error on line 6 … got 'BLOCK_STOP'" in place of the
  diagram while every check stayed green — a fenced block is not a rendered diagram. All ten keys became
  `UK`, and `scripts/checks/check_mermaid.py` now parses the `erDiagram` subset (entity headers, `<type> <name>
  [PK|FK|UK]` attributes, relationship endpoints that are declared, closed braces) and fails on anything
  GitHub would refuse; CI runs it. The other diagram types are checked only for a closed fence, because a
  hand-written parser for them would give false confidence.

- **P4 is now one critical chain with four feeders, a risk table and no idle lane.** The close phase was a
  flat list of thirteen tasks whose order lived in people's heads; stage-gate practice asks a gate to name
  its premises, and this gate's premise is the metric chain, so the tasks are grouped by track with the
  order written down — dataset freeze, E0, then E1/E2/E3, then the ablation, with reproducibility and the
  same-frame comparison hanging off the first and the second version. Lane load in P4 measured 7/4/4/1
  across B/A/D/C; six tasks were added (demo screens, release freeze, marking-scheme audit, restore drill,
  environment kit, browser profile) and the MySQL execution moved to lane C, leaving 6/7/5/3 and covering
  four risks that no task addressed: a missed metric, a dead rig, an offline laptop, a lost database. The
  phase goal also still said "nine metrics" where SRS V1.3 leaves seven; corrected to `AL-01`..`AL-07`.
  Network to the usual methodology sources was blocked (Wikipedia, Scrum.org, Wrike), so the shape
  follows Stage-Gate, Critical Chain and the Definition of Done as practised rather than as cited here.

- **A task placed after its phase gate is invisible to the gate, and it had already happened twice.** Three
  tasks sat below the gate that was supposed to wait for them: `P3-37` and `P3-38` below `GATE P3`, and the
  new `P4-13` below `GATE P4`. §1 says a phase does not start until every box in it is ticked *and the gate
  is ticked*, so a task after the gate cannot block anything. All three now sit inside their phases, and
  `scripts/checks/check_plan.py` — wired into CI — fails when a task follows a gate, when a phase has no gate, when
  a task id is duplicated or a number is skipped, or when an owner is not one of the four handles. It also
  reports, without failing, the twenty older tasks whose acceptance is phrased another way; the plan never
  mandated the words "done when".

- **The design phase has one page in the repository that says where every design answer lives.** The course
  deliverable (a Chinese outline-design document, a MySQL script, a table-design workbook and an ER diagram)
  is generated from a schema extracted out of `server/app/models.py`, but none of it belongs in a public
  repository, so the repository keeps only the knowledge: `docs/design-{en,zh}.md` maps the sixteen routers
  onto the eight business modules, lists which document owns which design question, carries the
  entity-relationship model as Mermaid (fourteen entities, sixteen keys, keys only), and names the one task
  that would prove the delivered script. Rebuilding the field list from the code also found six places where
  `docs/spec/data-model-en.md` describes something the code does not; they are recorded in design §5 and handed to that
  document's owner rather than edited from another lane. `check_bilingual`, `check_language` and
  `check_paths` pass.


- **The acceptance commands in the procurement document aimed at the wrong camera, and a failed target
  check could not say why.** Section 4 step 4 ran `python scripts/probes/probe_exposure.py` and
  `python scripts/probes/probe_rig.py` with no `--index`, so both measured index 0 - the laptop's built-in
  camera - while section 3 of the same document and the arrived unit both say the rig camera is index
  1; the second command also ran its twelve-second default instead of the ten-minute drift that step
  asks for. Both now carry `--index 1`, the ten-minute run carries `--minutes 10`, and the step says
  why. **A zero width was also five different situations wearing one number**: no bright region, a
  shape too small to count, a non-square streak, an unfilled smear and a shape past the width ceiling
  all printed as `0 px`, so the operator's next move was a guess between moving the camera, moving the
  target and cleaning the glass. `rig.target_shapes` yields each candidate with its rejection,
  `target_rejections` counts them and `target_hint` names them in the output, and
  `tests/rig/test_rig_measure.py` pins one synthetic frame per reason. **The 300 px ceiling only existed in a
  code comment**; it is now in the acceptance table of the procurement document in both languages,
  because a number that decides a pass belongs where the pass is defined. The rig module and the script
  also said "section 5" for numbers that section 6 holds.
- **The tracing-paper diffuser and the white-card reflector from 2026-11-05 are not in the build.**
  The lead checked the bench on 11-17: the lamp is used bare, so the fallback ladder's step "between
  0.5 and 0.7 adjust the reflector or move the lamp" named a part that is not on the bench. The 11-05
  entry stays as written - this log is append-only - and this entry supersedes that ladder step: between
  0.5 and 0.7 the moves are the lamp's touch-dimming level, its distance and the lens-side polariser.
  The procurement document's "second lamp" row now points here.

## 2026-11-16

- **The panel's seven segment resistors are fitted, and they are 330 Ω - the value the purchase list has held
  since it was written.** The display had been declared against 240 Ω, a part that was never in hand: the
  procurement row bought the LR1F330R lot and said in passing that the design wanted 240. The builder has now
  fitted that lot, one resistor per segment, so the fitted part and the design value are finally the same
  number. The resistor's job is now stated as what it is - holding each segment's current to what the panel
  can take, rather than hitting a target resistance - with the arithmetic beside it: the per-segment current,
  the worst instant on a common and the duty-averaged figure a pin's continuous rating actually applies to. **The
  value is not a cosmetic swap**: at 3.3 V, 240 Ω would put a common at about 38 mA against the 40 mA a GPIO is
  rated for, where 330 Ω puts it at about 28 mA - so whoever asks why 330 and not 240 finds the answer here.
- **Every document that names the value moved with it**: the procurement table, its wiring diagram and the
  pre-power-on check, the SRS hardware row, the state machine's wiring paragraph, the firmware README (the pin
  table, the commons paragraph and the panel's unverified item) and the `config.h` comment, `scripts/maintenance/draw_wiring.py`
  with `docs/figures/rig-wiring.svg` regenerated from it, and `P3-17`, where the panel's last owed part is the display
  module alone. The older entries below still read 240 Ω, because that is what was decided on those days.
- **Starting a capture now cancels the previous verdict's face timer.** The bench saw `CAP` appear and then snap
  back to `READY`: pressing inside a verdict's twelve-second window moved the screen to `Capturing`, but the
  previous verdict's timer was still counting and pulled it back. `serviceButton` clears `state.verdictAt` when a
  capture begins, `serviceVerdictTimeout` refuses to fire while no timer is armed, and `rig::invariantHolds` now
  states the rule from the other side - a capture in flight carries no verdict timer, a verdict face carries
  one - so the bug's signature is an `EVT INVARIANT` rather than a silent mis-timing.
- **A verdict face lived about one second instead of twelve, and the cause was two readings of one clock.**
  The 114-press log showed every capture completing (`CAPTURING` → `TRIGGER` → `RESULT` → `PASS`/`RETAKE` →
  `READY`) with the `READY` only ~1.4 s after the trigger. The verdict was stamped with a second `millis()`
  taken *after* the loop had already sampled `now` for the pass; when a millisecond boundary fell between the
  two, `now - verdictAt` wrapped to ~4.29e9, which is larger than any window, so `serviceVerdictTimeout`
  expired the face on the same pass it appeared. That is `CAP` appearing and snapping to `READY`, and because
  it depended on a boundary tick it clustered at some frames and not others. `protocol::poll` now takes the
  loop's own `now`, `rig::armVerdictFace` is the only stamp, `rig::verdictFaceExpired` compares a **signed**
  age (so a stamp a millisecond ahead costs a millisecond, not the whole face), and `serviceButton` remains
  the only clear. The check measures the lifetime on a virtual clock through the real predicate: 12 000 ms
  for the loop's stamp, 12 001 ms for a stamp one millisecond ahead under the signed comparison (0 ms under
  the old unsigned one), still up at 11 s and gone by 13 s. `FIRMWARE_VERSION` is `1.22`.
- **The drop-storm rule is deleted, and `Err4` now has exactly one cause: the radio would not start.** The
  rule could not fire - noticing a rude disconnect takes the link supervision timeout, about twenty seconds,
  so five never fit the one-minute window - and the polite disconnects that do arrive instantly were the ones
  the rule deliberately excluded. Widening the window was rejected for a better reason than arithmetic: a
  repeated drop is almost always the far end's radio or the distance, while `Fault` says `RADIO FAULT` and is
  left only by a power cycle, so the rule promoted a transient problem at the PC into a permanent fault on
  the rig, at the moment the rig was already handling it correctly. A disconnect now returns to `Advertising`
  like any other, the panel says `WAITING`, and the judgement that a particular link is not working stays
  with the PC, which has the attempt budget and the only view of why. `dropTimes`, `dropIndex`, both
  `BLE_DROP_STORM_*` constants and the `Fault` target they reached are gone; the absence is written down in
  `docs/spec/rig-transport-en.md` §5 rule 5 so it is not reintroduced.
- **`Live` now means "a subscriber is listening", and the button reads that same condition.** A press in the
  attach-to-subscribe window used to start a capture the PC could not hear (the transport discards a write
  with no subscriber), and four seconds later the rig reported `NO REPLY` about a PC that never received
  `EVT TRIGGER` - the same species of lie as calling waiting a fault. `Live` keys on the BLE layer's
  `Streaming` (`transport::listening()`), so that window is `Pairing`: the panel draws `APP` with the
  rotation and a refused press is **visible**, which is what makes the refusal acceptable there. The rule
  written down is the one that makes it safe: **the condition that decides whether a press is accepted and
  the condition that decides which face is drawn are the same condition**, `presentation::state() == Live`.
- **A new subscription flushes the input.** The BLE layer drops its rx ring when notifications are enabled
  and the parser drops any half-received line (`protocol::flushInput()`), because a partial line left by the
  previous session must not be completed by the next session's first write into a command nobody sent.
- **`Err4` now owns `faultAt`.** `raiseFault` is the single writer of (fault, faultAt) and refuses to
  overwrite a dead radio with a later timeout, stray result or broken invariant, which used to restart the
  `Err4` blink mid-warning. The only timing in the firmware that had two writers now has one.
- **Seven documentation holes closed with the audit**: the `CMD READY` sentence no longer claims it clears
  the verdict timer; "five screens" became four in `rig-state-machine-{en,zh}.md`, `rig/link.py` and
  `AGENTS.md`; `EVT INVARIANT` is described as the verdict-timer monitor rather than a screen/link pair;
  the READMEs no longer name a version literal; `presentation.h` says `Rejected` reports nothing because the
  layer has no wire; and `Err3` is stated to be a monitor no event can reach. Also written down: a rig that
  cannot advertise stays `WAITING` rather than faulting, and the one-pass button latency is accepted.
- **`OFFLINE`, `Err0` and the `NoLink` presentation state are removed.** In BLE a link simply ends and the rig is
  available again; a client that stays connected but stops talking has the same remedy as one that never
  connected - wait. Two faces for one remedy made the operator think a step further for nothing, and `Err0`
  called "waiting" a fault. The presentation layer is now three states (`Pairing`, `Live`, `RadioFault`), an
  attached-but-silent client lands in `Live` and sees the rig's own screen, `Screen::Offline` and its drawing
  and link transitions are gone, the OLED header no longer names the link, and the matrix is 3 × 6.
- **The button is keyed on the presentation state alone.** A press is refused only while a face owns the screens
  (`Pairing`, `RadioFault`); in `Live` it captures whatever the protocol layer says, because `Gone` is an
  attached peer that has gone quiet, not "nobody". If the peer really is silent the trigger goes out and `Err1`
  arrives four seconds later - a visible answer, where the old `Gone`-keyed refusal was a silent one.
- **`Err1`-`Err4` keep their numbers and `Err0` is retired without reuse.** The changelog in `config.h` and
  `docs/spec/rig-state-machine-en.md` §11 say so, so a future fault can take the next free number without anyone
  renumbering the faces an operator has learned. `FIRMWARE_VERSION` is `1.21` (1.20 was flashed).

## 2026-11-15
- **The rehearsal is gone, and the button has one meaning again: a press captures, on the pressing edge.** The
  six-second hold, the two-second step and the nine-face walk were a second meaning for one control, and the
  press that ended a rehearsal was consumed rather than capturing - the exact ambiguity the matrix exists to
  catch. The fault faces stay; they are simply no longer performed on demand, so a bench where nothing is
  failing sees them in the serial log (`EVT TIMEOUT`, `EVT STRAY RESULT`, `EVT INVARIANT`) and `Err0` after ten
  seconds of silence. The release is not an event at all.
- **A full state × event audit then walked every cell of the matrix and found the documents wrong in four
  places.** `Ready` is a **one-way marquee** - digits 1, 2, 3, 4 and straight back to 1, 500 ms each, two
  seconds a cycle - and the wrap is deliberate, not a defect to "fix" into a bounce; four documents plus this
  log had said there-and-back. The matrix had no column for `CMD SCAN` or for the four-second capture timeout,
  which left `Capturing` with no cell for the one transition that does not need the PC. §3's claim that `SCAN`
  leaves the panel untouched was false from `Offline`, where a command is also the PC returning.
- **A no-op `CMD READY` is a broadcast, not a transition.** The firmware emits `EVT SCREEN READY`
  unconditionally, so `§8` now says "from `Ready`, or from any other screen" instead of "from any other
  screen", and the event list says so too.
- **Two behaviours the matrix has no dimension for are now written down rather than left silent.** A fault
  window outranks every screen, so a verdict arriving inside one loses its arrival sweep - eaten, not deferred;
  and a score of `-1` draws blanks and the verdict letter, never a zero, because a zero beside a timeout
  invents the number the timeout says is missing.
- **The fault codes are `Err0`-`Err3` now, four characters to the width of the panel, and all four look
  identical: they blink at one hertz.** The code is the identifier and the rhythm carries nothing, so there is
  no second rate and no special case for the link. What differs is only how long a face stays - `Err0` has no
  window, because a lost link lasts until the link comes back, while `Err1` a capture timeout, `Err2` a stray
  result and `Err3` a broken invariant clear after two seconds - and that is when it leaves, not how it looks.
  A four-character code is read well inside those two seconds, which is why the family is one character wider
  than it was.
- **A retake reads ` 40F`, not ` 40E`, and that is legibility rather than spelling.** `E` begins every fault
  code, so a score of 40 on a retake sat one glance away from an `Err` face; `F` is the left column with the
  top and middle bars, and no code contains it.
- **`READY` is a one-way marquee: 1, 2, 3, 4 and straight back to 1, 500 ms a position, two seconds a
  cycle.** No frame is dark and no frame holds more than one dash - that is structural, not tuning. **The wrap
  is deliberate**: the dash starts over at the first digit instead of turning round, so the face is a conveyor
  with a visible break, and `config.h` says not to "fix" it into a bounce. An earlier version held all four
  dashes for a second instead; the marquee replaced it. The face also cannot be taken for `OFFLINE`, which is
  a code.
- **The boot self-test is two seconds: a 700 ms sweep of the 28 segment positions at 25 ms each, then `8888`
  for 300 ms, then 1000 ms with every digit dark.** The dark phase deliberately has the largest share of the
  three, because it was the part that went by invisibly before. Sequential rather than a static row of eights,
  because a dead segment then shows as a gap at a known position instead of as a missing bar nobody can place.
  The `PASS` arrival sweep shortened to 250 ms with it.
- **Every face interval is an integer multiple of a 25 ms unit, `cfg::DISPLAY_UNIT_MS`, written as a product
  the way the keepalive rule is.** The keepalive still governs the state intervals - fault window, capture
  timeout, offline threshold, verdict - and the display unit governs the faces. **The 250 us digit period is a
  different domain**, a hardware figure in microseconds, and the 25 ms button debounce is not a face interval
  either. Two rules, two tables, and neither may drift into the other.
- **A face runs only on its own age, and that closed a real defect.** The end of the boot sequence and any
  screen change both start that age at zero, so no face inherits a phase from what was on the panel before; a
  fault's age is its phase too, so the blink starts with the fault. Without the clamp the idle cycle picked up
  wherever the self-test happened to stop, and the first dash after every power-up landed on digit 2 instead of
  digit 1.
- **The OLED and the panel share one boot clock.** The splash card is no longer a blocking delay - nothing that
  blocks can be what another screen synchronises to - so the OLED holds it until the panel's two-second
  sequence ends and the two move to `READY` together. The old 1.5 s splash number is gone with it.
- **The alphabet gained a lowercase `r` and lost three letters.** It is the digits, `A`, `C`, `E`, `F`, `P`
  and `r` - `r` admitted for `Err`, the one word the fault codes are built from, and the only lowercase letter
  drawn; `H`, `L` and `U` were theoretical, and a glyph no face displays is how the next person concludes a
  character is safe to draw.
- **Nine files moved and no pin did.** `docs/rig-state-machine-{en,zh}.md` (the event table, the matrix, the
  rules, the event list and section 10), `firmware/README.md` and `README-zh.md`, procurement section 4 and its
  acceptance table, SRS Table 2-3's display row, and `P3-17` in `PLAN.md`. `scripts/maintenance/draw_wiring.py` and
  `docs/figures/rig-wiring.svg` did not change: the segment and common pins are the same fourteen, and the drawing is
  about pins. Two more things moved with the audit: the OLED footer is `v1.13` rather than a session tally
  (there is no tally left in the state), and `CAPTURING` draws a row of six dots sharing the panel's phase,
  not three.
- **The finished rig's transport is designed, and the reason it is BLE is finally in the repository.** The
  site's network is a campus one - WPA2-Enterprise or a browser portal - and the rig can join neither without
  machinery it does not have, so BLE is the only one of the three that works rather than the better
  engineering. `docs/rig-transport-{en,zh}.md` and **ADR 0016** keep the two layers apart: the BLE layer owns
  the connection and the subscription and changes at power-up and per drop, while the protocol layer keeps
  `Alive`/`Gone` and the two-second keepalive and changes every two seconds. Merging them would force a choice
  between "reconnect" and "resume talking" that corresponds to nothing real - a PC that stops sending commands
  has not dropped the connection, and a drop does not mean the PC is dead. **The protocol layer is untouched:**
  no line, no state and no timing of it moves, and the seams used are the ones already there
  (`transport.h`/`transport.cpp`, and `rig/link.py`'s `Transport` factory).
- **Both transition matrices are written out with every cell filled**: five firmware BLE states against seven
  events, seven PC client states against ten. Three decisions are visible in the firmware table - one central
  at a time, with a second connection **rejected and reported** because two carriers feed one parser; a client
  that connects and never subscribes is dropped after ten seconds, armed by connect and disarmed by subscribe;
  and a command in `Streaming` is handled in place and changes nothing at the BLE level. On the PC side
  `Failed` exists after five attempts, because an unbounded reconnect loop makes a broken link look like a
  working one.
- **The timings say which numbers are measurements and which are not.** Scan and connect 20 s, subscription
  5 s, backoff 1, 2, 4, 8 and 16 s, five attempts, and the protocol keepalive unchanged at 2 s. **The connect
  time on this laptop has not been measured**, and the document says so plainly and marks it as the first
  thing implementation measures - every other number there is a firmware rule, arithmetic, or a decision, and
  none is reported as a stopwatch reading.
- **A dead radio gets `Err4`, and it outranks `Err0`.** Both are true at the same moment, because a dead radio
  loses the link in the ordinary way, and only one of them tells the operator what to do; `Err4` has no window,
  like `Err0`, because waiting for the link is the right response to one and the wrong response to the other.
  The panel's alphabet already covers it, and the OLED's `CHECK USB CABLE` has to become build-dependent,
  because in `rig-ble` there is no cable to check.
- **`rig-serial` survives as a build target, not as a paragraph.** A misbehaving radio must cost thirty
  seconds and one cable rather than the demonstration, which is only true while the serial build keeps
  compiling and keeps owning bench work where every wiring change is already tested.
- Files: the two documents, ADR 0016, the decision table in `docs/architecture-{en,zh}.md` with its context
  diagram's link label, both `docs/INDEX-*` (the doc map, the language pointer, the `adr/01-16` range, and a
  transport row in the change table), and `PLAN.md`'s `P3-38`, which now points at the design and names what
  remains. `firmware/`, `server/` and `web/` were not touched: the implementation is a separate change.
- **The inference environment moved out of the checkout and onto conda, on the pinned Python.**
  `P2-20` built `.venv-infer/` inside the checkout on a Python 3.13 the machine happened to have, and the
  model stack never loaded properly in it: the weights were delivered, tracked and registered while
  `ultralytics` still refused to import, which is the gap the three real-inference tests exist to show.
  The environment is now the `aquavision` conda environment on Python 3.11, holding the whole
  `requirements.txt` stack; 3.11 is the version that file and the CI workflow pin, and it is one per
  machine rather than one per checkout. The runbook, `scripts/demo/demo.py`'s usage line and
  `tests/web/test_demo_driver.py` name the environment instead of a path inside the repository; that test
  locates it through conda and **skips**, with the reason in the report, where a machine has none.
  `.venv-infer/` is left to the process that owns its deletion.
- **A third machine now decides what the two screens draw, and it reads the other two rather than joining
  them.** At power-up the rig has no central attached, the protocol layer reports `Gone` ten seconds later,
  and the panel drew `Err0` - a blinking fault face - where nothing was wrong; the first connection then
  flipped it to `READY`, which read as the press having caused something. The presentation layer owns
  exactly one thing - which face each screen draws - and its four states, six events and 24 cells are a
  table in `firmware/main/src/presentation.{h,cpp}`, compared cell by cell with the document. `Pairing` is
  the state that removes the false fault: `WAITING FOR PC` with the six-dot row on the OLED and the
  ordinary `Ready` marquee on the panel. `NoLink` keeps `OFFLINE`/`Err0` because a PC really was there and
  left; `Live` hands the glass back to the rig's own screen; `RadioFault` keeps `RADIO FAULT`/`Err4`.
- **"Waiting" is the honest label, and the alternative was a lie with a plausible face.** During a scan
  the rig cannot know that anyone is coming, so `Err0` - which means a link was lost - is a report of
  something that did not happen. The layer is a reader: the BLE and protocol matrices, the keepalive, the
  four-second timeout and every wire line are untouched; `transport.h` gained one query (`attached()`) and
  `presentation::begin` starts from the wire that actually opened. On `rig-serial` that query answers true
  always - a UART cannot see a cable - so the serial build never shows `Pairing` and keeps its old panel
  behaviour, which is the limit of that wire rather than a missing state.
- **A screen change while the presentation is not `Live` is dropped, not deferred.** The face is drawn
  over the rig's screen, the change never replays, and the transition back to `Live` paints the rig's
  current screen - the same "eaten, not deferred" choice §10 already makes for a verdict inside a fault
  window. A press while the presentation is not `Live` is refused too: during `Pairing` the protocol's boot
  grace would otherwise let a capture start with nobody attached and paint it on whichever PC arrived
  first. Nothing happens and nothing is drawn, which is what "there is nowhere to send a trigger" should
  look like.
- **The version is 1.14** because what the panel shows changed; `docs/rig-state-machine-{en,zh}.md` gained
  §11 with the states, events, matrix, face table and eight rules, and the power-up face is now described
  in `firmware/README{,-zh}.md` and `docs/rig-transport-{en,zh}.md` §10. `FIRMWARE_VERSION` carries the
  panel change in its history comment; nothing on the wire moved, and `EVT HELLO` needed no new field.
- **Verified without PlatformIO, which cannot run here.** All seven translation units were compiled
  against the framework headers with the xtensa toolchain and every one exited 0 with no diagnostics:
  `rig_state.cpp`, `presentation.cpp`, `protocol.cpp`, `screen.cpp`, `transport.cpp`, `transport_ble.cpp`,
  `main.cpp`. `tests/rig/test_rig_presentation.py` holds the documented matrix, the C++ table and an independent
  transcription to each other, checks the four faces against the document, and checks that `Pairing`'s
  face cannot reach the rig's screen; it fails on a moved cell, a swapped face or a `WAITING FOR PC` that
  stopped outranking a verdict.
- **The flashed 1.14 went to the bench, and all three findings were in the faces rather than the
  machine.** `WAITING FOR PC` at Helvetica bold 12 measures 136 px on the 128 px panel, so it ran off the
  screen; it is now bold 8, measured at 89 px - a 19 px margin either side. Bold 10 was measured at
  122 px, which fits with only 3 px either side and reads as cramped against the inverted box, so the
  smaller single line was chosen over both it and a two-line label. The sizes were measured on the host
  through the U8g2 font tables, not estimated.
- **`Pairing` and `Ready` are now two directions, not one face.** `Ready` walks digits 1, 2, 3, 4 and
  wraps; `Pairing` walks 4, 3, 2, 1 and wraps, same period and same half-second step, so the panel tells
  the two apart at a glance instead of showing one shape for two different stories. The direction is
  written down as the whole distinction in `presentation.h`, `screen.cpp` and the state machine document,
  so nobody "harmonises" them later.
- **The OLED's dot row is the panel's walk rather than a fixed six.** In `CAPTURING` the panel turns
  through six rim segments, so six dots is right; under `Pairing`'s four-position marquee it was claiming
  two stops the panel never made. The row now takes its length and its lit position from the same walk
  the panel is given - four in `Pairing`, `cfg::DISPLAY_ROTATE_STEPS` while capturing, and no row at all
  where the panel is still or blinking, because dots claim a sequence. `walk` is the one value both
  screens read, computed once per pass.
- **A host-run behaviour test now drives the real machine.** `tests/rig/test_rig_presentation_host.py`
  compiles `presentation.cpp` for the host with a minimal harness and drives all 24 cells through
  `apply()`, the four faces through `faceFor()`, and the `Pairing` walk; the source-level test could not
  see a table lookup with swapped indices, and this can. It skips, with the reason, on a machine with no
  `g++`, and runs on CI's Ubuntu runner. Each new test was shown failing under a targeted mutation of the
  thing it checks.
- **The version is 1.15, and the wire is still untouched.** The panel changed after the bench session, so
  the version moved with it; the three face fixes are in `config.h`'s history comment, and the two
  documents that describe the faces carry the measurements.
- **`P3-38` is closed on the bench.** The finished rig reached the PC over BLE with the serial cable
  pulled: twenty-five button presses with the USB unplugged each delivered a verdict, which is the
  acceptance its plan line names, so the box is ticked. `rig-serial` stays the documented fallback.
- **The reversed marquee and the four-dot row were superseded before 1.15 reached the bench.** The user
  rejected the direction as too weak a distinction - two dashes moving opposite ways look the same out of
  the corner of an eye - so the `Pairing` animation is now a **ring around the whole four-digit display**:
  twelve stops on the outer perimeter, clockwise from digit 1's top edge (four top edges, two right edges,
  four bottom edges, two left edges), one every `cfg::DISPLAY_ROTATE_MS`. A lap is exactly 3000 ms - 120
  `cfg::DISPLAY_UNIT_MS` - and the step is the `CAPTURING` rotation's, because the small ring inside the
  fourth digit and the large ring around all four are one mechanism at two scales. **The shape differs
  from `Ready`, not the heading**, which is the point the bench was making.
- **The OLED draws the same ring as a dot on the screen's border**, with the label inside it and one phase
  for both screens: `presentation::ringStep` is computed once and the panel's segment table and the OLED's
  twelve dots are both indexed by it, so they cannot disagree about the stop. `CAPTURING`'s six dots above
  the banner stay, because they are the panel's six rim segments - the small ring, not a fixed-length row.
- **A ring step moves one dot and does not redraw the frame.** The border and the label are sent once when
  the face is entered; each step erases the dot that was lit, draws the one that is now, and sends two 2x2
  tile windows. Measured on this stack with the U8g2 byte callback: **104 bytes and 12 transfers per step
  against 1184 bytes and 64 transfers for a whole frame**. The seven-segment panel runs on its own hardware
  timer and is not touched by the transfer; the check is that the ring step never calls `sendBuffer` or
  `clearBuffer` and never reaches into `displayMasks`, and it fails if either is added back.
- **The version is 1.16, because 1.15 never reached the bench** and its panel differs from this one. The
  font work is kept (Helvetica bold 8, 89 px, 19 px margin) and so is the host-side test over all 24
  cells; that test now also drives `ringStep` through the real code. Each new or changed test was shown
  failing under a targeted mutation: exchanging the matrix row index, ignoring `faceFor`'s argument,
  changing the ring step, reintroducing `sendBuffer` in the ring step, and putting the dot row back.
- **The cursor is a snake now, not a point.** One lit segment is a moving dot with no body and it lets a
  stop flash past; the `Pairing` face lights the current stop and the `cfg::DISPLAY_RING_BODY - 1` behind
  it - two segments of one digit at a corner, one segment on each of two neighbouring digits along an
  edge. The body is one named constant, not a `1` baked into the arithmetic, because the bench may ask for
  three. Every stop now stays on the glass for two steps, and the first digit's bottom no longer goes by
  in one.
- **`WAITING FOR PC` now uses the house status face.** It was a thin border with text inside, a third
  style next to `OFFLINE` and `RADIO FAULT`; it now draws the same inverted box, `AQUAVISION` on the
  header baseline, the label on the title baseline and one hint line below (`SCAN FROM PC`), with only
  the snake travelling the border as the thing this face adds. The title stays Helvetica bold 8 because
  the longer label is 89 px at 8 and 136 px at 12, while the baselines and spacing are the house's.
- **The fixed-position stall was investigated in the order asked, and both structural suspects were
  clean.** The position is `(faceAge / cfg::DISPLAY_ROTATE_MS) % 12`, computed every pass - no accumulator,
  so a late iteration catches up instead of losing a step. And the twelve-step cost table is flat: **every
  one of the twelve steps is 104 bytes and 12 transfers** against 1184/64 for a full frame, and every step
  changes the panel mask (so no stop is painted invisibly). What did turn up is a real extra full-frame
  redraw: `serviceHeartbeat` marked the state dirty in `Pairing` for a header dot that face does not draw,
  and because 1 s and the 3 s lap are commensurate that 1184-byte block landed on the same ring stop every
  lap. The heartbeat now dirties only while the presentation is `Live`; the ring is the only thing that
  repaints in `Pairing`, two small windows at a time.
- **The lookup was not put in an interrupt, and the reason is written down.** The panel is timer-driven
  because an OLED transfer blocks the loop; an ISR that waited on the I2C bus would stall the screen it
  exists to protect. The answer is the bounded 104-byte write, and the docs say so next to the cost table.
- **The version is 1.17**, because the 1.16 on the bench has the one-segment cursor and the third OLED
  style. The changed checks were shown failing under mutation: a baked body length, a ring table where two
  consecutive stops paint the same mask, an accumulated `ringStep`, a heartbeat that dirties in `Pairing`,
  a `sendBuffer` put back into the ring step, and the OLED coordinates moved off the twelve stops.
- **1.17 went to the bench and the OLED showed garbage, so the partial tile update is gone.** It was the
  only writer in this change that addressed less than a full buffer - a tile coordinate or an erase into
  an inverted area is exactly the class of mistake that produces this - and it is removed rather than
  patched. Every ring step now marks the state dirty and the loop redraws and sends the whole 128x64
  frame: 1184 bytes, 64 transfers, four steps a second. The display library sets the bus to 400 kHz (the
  SSD1306's declared clock, not the 100 kHz `Wire` default), so a frame is about 27 ms and the duty is
  about eleven percent. The panel is on its own hardware timer and is untouched either way, so the cost is
  one loop block a little longer than the button's 25 ms debounce - the press level persists, so it is
  seen one loop later rather than missed - and far inside the two-second keepalive. **A clean picture that
  lags is acceptable; a corrupted one is not** - and if a bench session shows the loop dragging, the
  number to lower is the ring's step interval, not the decision to send whole frames.
- **The OLED's moving element is now a row of twelve cells filled up to the snake's stop.** A rectangle is
  the only shape this display draws without arithmetic: the border it replaces needed corner coordinates,
  tile maths and inverted-background erasure, and each was a place to get it wrong. The house status face
  is unchanged - inverted box, `AQUAVISION`, the label, the hint line - and the row sits below the hint,
  driven by the same `presentation::ringStep` the panel's snake is, so the two cannot disagree. The row
  is kept as filled and outlined boxes only.
- **The panel body is four stops** (`DISPLAY_RING_BODY = 4`), which is the bench's answer after two, and
  it was one number to change because it was written as one. The OLED row does not read it: a row fills up
  to the head, and that is a different picture from a snake body on a ring.
- **The version is 1.18**, because the 1.17 on the bench is the corrupted one. The changed checks were
  shown failing under mutation: a ring step that does not dirty the face, a reintroduced `updateDisplayArea`,
  an OLED module that touches `displayMasks`, a baked body length in the panel loop, a ring table where
  two consecutive stops paint the same mask, and an accumulated `ringStep`.
- **The glass found a table error the test could not see.** The ring's twelve (digit, segment) pairs had
  **two entries for the fourth digit's bottom and none for the first digit's**: on the panel one position
  never appeared and another stayed lit too long. The test compared the table with a transcription of the
  same table, and a copy wrong in the same place agrees with itself. So the ring is gone, and the lesson is
  the test: for any table that survives, assert the property - twelve positions, twelve distinct pairs -
  rather than a golden copy.
- **`Pairing` is now `PAr` with a rotating fourth digit on the panel.** `P`, `A` and `r` are in the
  character set, so the word reads as PAIR - the state itself - and the fourth digit turns through the same
  six rim segments, at the same 250 ms, through the same `presentation::rotationStep` as `CAPTURING`. The
  ring table, the body constant, the twelve-stop constants and the ring tests are removed; the position is
  `1u << step`, and a bit shift has no entry to get wrong. The new check asserts six positions, six distinct
  segments, no repeats, computed from the face's age - a definition, not a copy.
- **The OLED waiting face is `OFFLINE`'s face with the words changed and no moving element.** The
  twelve-cell progress row implied progress that does not exist, and a misleading indicator is worse than
  none; `WAITING FOR PC` now comes from the same `drawStatusFace` as `OFFLINE` and `RADIO FAULT` - same
  inverted box, header, baselines and body line - and the headline is the one difference. Nothing redraws
  per step, so the only thing that could repaint it is a stray dirty flag, and the heartbeat no longer sets
  one outside `Live`.
- **The version is 1.19**, because 1.18 was built but never flashed. The changed checks were shown failing
  under mutation: a repeated rotation step (the step count changed under it), a missing `PAr` letter, a
  waiting face that draws an animation again, a rotation computed by an accumulator, and a stray panel
  access in the OLED module.
- **The panel word changed from `PAr` to `APP`** - one character in each of the first three digits; the
  fourth digit still rotates through the same six segments at the same 250 ms. It now names the PC-side
  application the operator is about to open, where `PAr` named the act of pairing. The version is **1.20**
  so the two designs cannot share an `EVT HELLO`; the docs, both READMEs and the face-table words carry the
  new word, and the word test asserts `A` plus two `P`s.
- **The waiting title is `WAITING`, and the font is the house's.** `WAITING FOR PC` was thirteen characters
  and had to be set in bold 8 to fit, so beside the seven-character `OFFLINE` at bold 12 the face read as
  empty. The cause was the character count, not the font, so the title was shortened rather than shrunk:
  the body line already says `NO LINK TO PC`, and a short title over that body is the structure `OFFLINE`
  uses. `drawStatusFace` now has one title size with no per-face font argument, so the two screens are
  identical except for their words; the check asserts the shared body line, the one font, and that every
  headline is short enough for it.
## 2026-11-14
- **The turbidity sensor is gone, and this time the decision is final.** A full sweep of all 256 register
  addresses, on the bus that removing the shifter had just proven clean, found only configuration registers
  and **not one of them changed value in response to light** - hand, white paper at 2 cm, a dark corner, air
  and water all read the same - while the vendor states the part has no register map and published none.
  `P3-37` is closed by the removal rather than by a measurement; `EVT TURBIDITY`, `CMD TREAD` and `CMD TDUMP`
  left the firmware with the sensor in 1.12, and so did the two probe scripts whose only job was to keep the
  hunt repeatable.
- **What replaced it is ten lamps on GPIO 10-18 and 21 - the score bar.** One dot sweeping out and back on
  `READY`, a bar filling one lamp at a time on `CAPTURING`, the score as a level on `PASS`/`RETAKE` (one
  lamp per ten percent; yellow up to 70, white for the top band), all ten dark on `OFFLINE`. Wired exactly
  like the three lamps - 5 V rail, its own 330 Ω, cathode on the pin, so `LOW` lights it. **The pins are not
  contiguous because 19 and 20 are the USB pair**, so `config.h` declares an explicit `PIN_BAR` array and
  the last lamp leaves from the right header.
- **Removing the BSS138 shifter took the bus from seventeen-of-twenty reads answering to twenty-of-twenty.**
  The shifter was not protecting the bus, it was corrupting it: the same twenty reads of the same register
  answered seventeen times with it in circuit and twenty times without it, and that is what the sensor's last
  weeks were spent measuring - a device that answered most of the time.
- **An I2C device with no supply still acknowledges its address.** The sensor answered `0x49` through a whole
  session in which its emitter was dark, because an unpowered part is phantom-powered through the bus
  pull-ups and its own protection diodes: enough to acknowledge, nowhere near enough to measure. So **"the
  scan found it" never proved it was powered**, and an address in a scan is not evidence that the part can do
  anything. Only a reading that moves is.
- **Both languages moved in the same commit, and the wiring picture was regenerated rather than edited.**
  The sensor and the shifter left the SRS, the data model, the procurement list, the architecture diagrams,
  the API contract, the prototype notes and the state machine together; section 5 of `procurement` now
  carries ten bar rows and section 10 of the state machine carries what each screen's bar does.
  `docs/figures/rig-wiring.svg` was rewritten by `scripts/maintenance/draw_wiring.py`, and the wiring test now holds the table,
  the drawing and `config.h` to each other for the bar's ten pins as well.
- **`EVT TURBIDITY` was `E7`, and removing it moved the two timers up one number.** `CMD SCAN` is still
  `E10` - it was `E10` when it was added and it keeps that number - and the bar's own step is `E9`, because a
  redraw in the wrong state is a visible defect and the event table is where that is written down.
- **The bench scan tool now expects one address, not two.** `scripts/probes/probe_rig_link.py --scan` reports `3C`
  as the OLED and anything else as a part this rig does not have, which is what a bus with one device on it
  should say.
- **`turbidity_rel` left the documents but not yet the database.** It is gone from the data model, the API
  contract and the SRS field dictionary, and `server/app/models.py` still declares the column - **lane B's
  to remove**, and until then `media_asset` may carry a field nothing writes.
- **Named here so it is not mistaken for done:** `firmware/README.md` and `firmware/README-zh.md` still
  describe the turbidity sensor, `EVT TURBIDITY`, `CMD TREAD` and a three-lamp panel with no bar. They
  belong to the firmware lane and were left untouched on purpose.
- **The bar never shipped; the panel is a four-digit seven-segment display, and it took the lamps' pins.**
  Segments A-G on GPIO 3 and 13-18 through 240 ohm each, digit commons 1-4 on GPIO 5, 6, 7 and 10 direct,
  button on GPIO 4, OLED unchanged on GPIO 8/9. The ten-lamp bar and the three status lamps are both gone,
  and **the lamps' three pins are the display's commons** - keeping them would have meant two panels fighting
  for one header. `config.h` is still the only place a pin is written, and the firmware is 1.13.
- **The multiplexer moved into a hardware timer, because the loop-driven one flickered.** One digit every
  250 us, about 1 kHz for the whole face. The loop only publishes which mask each digit should show, copied
  under a critical section; the handler turns one mask into GPIO register writes. The flicker was measured in
  the mechanism rather than argued about: an OLED transfer blocks the loop for 20-25 ms, and in that window a
  loop-driven panel held one digit at full duty while the other three were dark. A panel that stutters is a
  panel whose faces cannot be read, so the display no longer depends on the loop keeping up.
- **The faces are a pacing rule, not a list of numbers: what works runs steadily, what failed blinks, and
  nothing on a desk instrument exceeds about 1 Hz.** `READY` fills its four positions with one dash at 500 ms
  a step and **holds all four for a second** - filling and holding reads as breathing, filling and vanishing
  reads as a break. `CAPTURING` turns the fourth digit one segment per 250 ms, `PASS` wipes left to right
  once and then holds the score with `P`, and `RETAKE` blinks the same at 1 Hz. **`OFFLINE` is the code
  `E0`**, blinking at 0.5 Hz: losing the link is a fault, so numbering the screen is honest rather than a
  workaround, and it is deliberately slower than a retake - a warning should be quicker than a fault report.
  `E1`, `E2` and `E3` stay the three events that used to be swallowed, one keepalive each.
- **Only nine characters can be drawn: the digits and A, C, E, F, H, L, P, U.** `O` reads as `0`, `S` as
  `5`, `I` as `1`, `G` sits between `6` and `9`, and M, W, K, V, X, Y and Z cannot be formed at all - so a
  word becomes a code, which is exactly why the faults are numbered. The table in `main.cpp` holds only the
  glyphs a face actually shows, because a character nothing displays is an entry nothing can check.
- **Every interval is an integer multiple of the 2 s PC keepalive.** One keepalive is a fault face and one
  rehearsal step, two the capture timeout (**4 s, down from 5**), three the rehearsal hold, five offline
  detection, six the verdict face. They are written as products of `cfg::PC_KEEPALIVE_MS` so a keepalive
  change moves all of them together, and **a verdict outliving the link-loss threshold is the point of the
  six**: the dead link is reported before a verdict clears itself. A rehearsal makes the fault faces
  reachable at all - six seconds held from `READY` walks the eight faces at 2 s each, display-only, nothing
  on the wire - because a face nobody has ever seen is a face that fails on the day.
- **Every document that described the bar or the lamps now describes the display, in both languages.**
  `docs/rig-state-machine-{en,zh}.md` gained the faces, the pacing rule, the character rule and a timing
  table, and its transition matrix gained an `E11 verdict expired` column because a verdict clears on its
  own; `firmware/README.md` and `README-zh.md` were rewritten to the panel and to the OLED footer that
  actually exists; SRS Table 2-3's display row is the four-digit module and the status-LED row is gone;
  procurement section 5 carries the fourteen panel pins. `scripts/maintenance/draw_wiring.py` was rewritten and
  `docs/figures/rig-wiring.svg` regenerated from it rather than edited, and `tests/rig/test_wiring_document.py` now
  reads `SEGMENT_PINS` and `DIGIT_PINS` instead of the names that no longer exist.
- **The 5 V rail now has no load, and that is a consequence worth writing down.** The lamps and the bar were
  its only loads; every pin the display uses is a GPIO and the segment resistors go to those pins, so the
  controller's USB cable is the only supply the panel needs. The 12 V adapter and the MB-102 stay on the
  parts list, and the rail is measured once and then left alone.
- **P3-15 frontend half: species edits are validated and executable.** The user assigned the page and frontend validation to lane C and left job-level threshold application and labels validation with lane B. P-12 orders the real four classes, reports missing/unknown codes, and accepts 0..1 with two decimal places, matching the existing API/storage. `tests/web/test_species_threshold_ui.py` runs validation, table rendering and the real save handler under Node; a rejected save retains input and re-enables the button. A prototype-key regression was shown red. P3-15 remains open and the interface still states that detection does not read these thresholds yet.
- **P3-30: every page has a measured asset ceiling.** `scripts/checks/check_frontend_budget.py` prints raw JS/CSS bytes for all thirteen pages, including inline code and deduplicated transitive literal imports (optional mocks included), and fails above 128 KiB JS or 320 KiB CSS. CI runs the gate. `tests/web/test_frontend_budget.py` proves import cycles do not double-count and that both limits and the command failure path turn red on oversized assets; shrinking the asset restores success. Fonts and images are outside the stated budget.
- **P3-31: the report previews the chosen period before generation.** With explicit authorization for the backend addition, `GET /api/reports/preview` reuses the exact generation query without writing a file or history row. The page refreshes on period/basis changes, ignores stale answers and disables generation until the current preview succeeds. Contract pairs, mock, REST client, health route count and permission inventory moved together. `tests/web/test_report_preview.py` compares displayed numbers with the generated Markdown in both bases, and executes delayed/failing page requests under Node. The missing route was shown red first.
- **P3-21: business dates keep the server basis.** Formatting preserves the supplied wall clock, milliseconds and offset in every host zone; home trend labels use returned dates. Report presets use the operating date from the trend endpoint and submit calendar dates. With explicit cross-lane authorization, the report parser accepts whole operating dates alongside existing timestamp clients; `timebase.report_bounds` owns conversion, including daylight-saving transitions. `tests/web/test_operating_time.py` checks three host zones, the whole-day API and a 23-hour day. Reverting report parsing was shown to fail the date test.
- **P3-29: every page is exercised against three failures.** A 15-second request deadline covers both headers and body, aborts the fetch and clears its timer. Server errors name retry and administrator escalation; expired authentication directs the operator back to sign-in. `tests/web/test_page_failures.py` executes the actual thirteen page scripts, REST client and UI loader for 500, timeout and 401, checking an actionable message and no remaining spinner. The original login 500 path failed the matrix.
- **P3-32: review resumes its navigation state per tab.** Selection and zoom are restored only for the same frame and surviving object ids; the image browser resumes its page. Corrupt or obsolete saved state is discarded; unavailable browser storage shows an actionable warning. Annotation drafts are not stored. `tests/web/test_review_place.py` asserts the serialization round trip, frame isolation, stale ids and storage refusal under Node.
- **P3-28: keyboard review uses original-image pixels.** Tab/Enter selects targets, N/P cycles them, arrows move one pixel, Shift+arrows resize, and Delete removes; keyboard edits enter the same undo stack. Focus is visible and preserved across redraws, and shortcuts are printed beside the canvas. `tests/web/test_review_keyboard.py` runs geometry and selection assertions under Node; the real page-handler test also exercises move, resize and delete.
- **P3-27: pre-submit review undo is a stack.** Drag, draw, delete, relabel and confirmation keep isolated snapshots; cancelling a gesture preserves earlier history, and a server reload clears it. Node executes the pure functions and the real page handlers in `tests/web/review_history.mjs`, invoked by `tests/web/test_review_history.py`. Replacing the stack with one-step storage was demonstrated to fail.
- **Defect: the capture API accepted and echoed a sensor reading that no client sent, and stored it
  in a column nobody read.** Trigger: any authenticated client posting
  `POST /api/capture/sessions/{id}/frames` with `turbidity_rel` in the body, or reading a frame
  through `GET /api/frames` / the live socket - the field came back in `env` while the sensor it
  named was gone from the capture path. Symptom: a frame carried an environment value that was
  always NULL in the database (checked on 2026-11-16: three rows, zero non-NULL) and always zero
  in the mock, so every reader had to know the field was decorative. Fixed by removing all three
  sites; the tests that asserted the field now assert its absence.
- **Defect: `init_db.py` reported an installed database as having no online model.** Trigger:
  re-running `scripts/maintenance/init_db.py` on a database whose online version already exists - the normal
  thing to do after a schema change. Symptom: the model line printed `(candidate)` and the next
  line advised activating one, while `model_version.is_online = 1` was true in the same database.
  The state was read from this run's intention instead of from the database; it is now read back
  after registration, which is what the operator sees.
- **The turbidity sensor is not, in fact, gone from the repository - and the sweep says so**
  (task ① of 11-16). The firmware lights it every five seconds and still answers `CMD TREAD`; the
  SRS still lists it in Table 2-3 and §2.4; the contract and the prototype still show the field;
  an in-flight lane-A branch is editing `server/app/rig/protocol.py` right now. So the server's
  three dead sites were removed and the two live ones left alone: deleting a branch that mirrors a
  real firmware event is not cleanup, it is a guess. The stale documents are named in the pull
  request for the lead's sweep rather than edited inside a backend change.
- **The first declared schema drop.** `OBSOLETE_COLUMNS` in `server/app/db.py` names
  `media_asset.turbidity_rel` with its reason, and `init_db.py` drops exactly what is listed - never
  "whatever the models stopped mentioning", because that is also what a rename looks like. The
  migration ran on this machine's development database and printed
  `schema migrated: dropped media_asset.turbidity_rel`; the rows were counted before it ran.
- **One review note did not survive contact with the firmware.** The brief said the rig service's
  comment claims "five-second timeout" while the firmware waits four. The firmware constant is
  `cfg::CAPTURE_TIMEOUT_MS = 5000`, the state-machine document says five seconds, and the diagram
  says `5 s` - so the comment is correct and was left alone. A wrong correction is a change that
  has to be undone by someone else later.
- **Defect: a class threshold the operator could edit and nothing read.** Trigger: `PATCH
  /api/species/{class_code}` with a new `conf_thr`, then any detection. Symptom: the number was
  stored, audited and shown on P-12, and **no detection path consulted it** - both the worker and the
  single-frame route passed the caller's global `conf_thr` straight to the model, so AC-26's "a new
  threshold applies to new jobs" could not hold, and the page's promise was decoration of the same
  kind `P3-19` had closed for the system parameters. Found by the 11-12 audit and carried in `P4-05`
  as a major defect; the tests that prove the fix were run red first. The second half of AC-26 -
  a code that disagrees with the online model's `labels.txt` - is refused at the edit now, instead of
  being discovered when the model refuses to load.
- **The detection floor is a minimum, not the task's value, and that is deliberate.** A class floor
  below the job's own confidence can only matter if the model is asked for the lower number:
  ultralytics never returns a box it was not asked about, so asking for the task's 0.5 and filtering
  at 0.2 would have been a filter that never fired. The plain consequence is that a per-class floor
  *raises* what a job keeps and can *lower* what inference is asked for; the worker's own test now
  states that in one line, and `tests/training/test_class_thresholds.py` holds both directions.
- **Defect: the capture route built a file path from request values and took any size of body.**
  Trigger: `POST /api/capture/sessions/{id}/frames` with `point_code` or a session id carrying `..`,
  a slash, a backslash or a percent-encoded dot-dot - or with any body at all, however large. Symptom:
  before 2026-11-16 the traversal answered **200** and wrote the frame under a path built from that
  value (`docs` had always said frames live under `data/frames/<site>/<day>/<session>`), and a 9 MiB
  body was read and parsed before anything objected - `MAX_BODY_BYTES`, `MAX_FRAME_BYTES` and the
  1920×1080 ceiling now refuse each of those with `40002` and the number in the sentence, and the
  tests that prove it were run red first (`point_code: "../escape"` was accepted and stored).

## 2026-11-13

- **The folder beside the repository was renamed, because it was named for the smaller half of what it
  holds.** `aquavision-submissions` is now `aquavision-local`. What is in it is not submissions: it is the
  `srs-v1.4.docx` original and three vendor PDFs, one of which - the turbidity manual, page 10 - forbids
  disclosure without written consent. What those share is that they **cannot be committed**, and the new
  name says that instead of guessing at a category, so the next file lands there for its own reason rather
  than because it looked like a deliverable.
- **The rename broke nothing, and one sentence still had to change.** A search for the old name across the
  workspace returned no reference to it: the folder had always been described rather than addressed. The
  one live mention was a category, `CONTRIBUTING.md` section 5 calling these "submission artefacts", and it
  now names the property instead - things that cannot be committed - because section 6 forbids a local
  folder name in a shared document. The two older entries below still say "the submission folder"; they are
  left as written, since this log is append-only and this entry is where the rename lives.

- **The rig's power was settled at the bench, and the answer is two supplies with one ground.** A single
  12 V adapter into an MB-102 feeds **only the 5 V side** - the turbidity sensor's VCC, the level shifter's
  high side and the two 4.7 kOhm pull-ups. The controller keeps its USB cable, which is also the serial
  link, and its own `3V3` pin feeds the shifter's low side, the OLED and its own logic. That is one 5 V
  domain and one 3.3 V domain instead of two competing regulators, and the buck module bought on 11-11 is
  a spare rather than the plan.
- **The wiring is now in `docs/procurement-en/zh.md` section 5, with the diagram, the pin table and the
  three things to measure before the first power-on.** The first of those is not a formality: on several
  MB-102 boards the rail marked 5 V passes the input through instead of regulating it, so a 12 V adapter
  puts 12 V on a sensor specified for 4.5-5.5 V. Measure that rail with nothing connected, before anything
  is plugged into it.
- **Every pin in that table comes from `firmware/main/src/config.h`**, not from memory: GPIO4 button,
  GPIO5 and GPIO6 the two LEDs behind 330 Ohm, GPIO8 and GPIO9 the I2C pair. A wiring diagram that
  disagrees with the firmware is two defects, not one.

- **The wiring was rewritten against the boards that actually arrived, and two facts changed the design.**
  The controller is an **ESP32-S3-N16R8**, whose `R8` means 8 MB of octal PSRAM occupies **GPIO33 to
  GPIO37** - not pins this project uses, but worth writing down because they look free on the silkscreen.
  The MB-102 turned out to carry **its own 5 V and 3.3 V regulators and an OFF position on each rail
  jumper**, so the unused rail is switched OFF rather than parked at 3.3 V: two live regulators on one
  breadboard is exactly how a board's own 3.3 V ends up fighting the module's.
- **The section is now a DuPont wiring list with a colour per line, not a schematic in the abstract.** It
  names the silkscreened terminals, marks the two places where one GPIO has to fan out to two loads (SDA
  and SCL, to the OLED *and* the shifter), and gives the COM port as the one to plug into. The level
  shifter is an `HW-221` eight-channel board with `R1` to `R8` populated, so the 4.7 kOhm pull-ups may be
  unnecessary - the check is a resistance measurement from `B0` to `VCCB` with the power off, and it is
  cheaper than stacking resistors that leave the bus at 3.2 kOhm.

- **The acceptance for `P3-17` had a half with no way to run it.** `CMD SCAN` exists in the firmware
  (`protocol.cpp` walks the bus and prints `EVT I2C <address>`), and the task asks for `EVT I2C 49` - but
  **nothing on the PC could send it**: the link tool only sent `CMD PING`, and the server never sends a
  scan. `python scripts/probes/probe_rig_link.py --scan` now does, and it prints the addresses it found against the
  two this rig is built to have. Without it the bench session would have needed a serial terminal to tick
  its own acceptance.
- **A scan has no completion marker, so the tool says how long it waited.** The firmware prints one line per
  device and stops; a reader that waited too briefly and a reader that walked the whole bus look identical
  unless the window is reported. The tool also keeps pinging while it collects, because a `CMD SCAN` is a
  keepalive too and the rig goes `OFFLINE` after ten seconds of silence.
- **`CMD SCAN` was not in the state machine's event table either**, so the document now lists it as E10 with
  what it does and does not change: it refreshes the link timer like any other `CMD` line, and the panel is
  untouched.
- **The wiring table is now held to the firmware.** `tests/rig/test_wiring_document.py` compares the GPIO
  numbers in `docs/procurement-en/zh.md` section 5 against `firmware/main/src/config.h`, in both directions
  and in both languages, because a pin that moves in one place and not the other leaves a rig that is wired
  correctly and behaves as if it is not. Writing it caught its own first bug: the pattern for a pin name
  excluded digits, so `PIN_I2C_SDA` was invisible and the test failed rather than passing on an empty parse.
- **The optical half of `P3-17` was measured ahead of the assembly, on the camera alone.** Two minutes, no
  rig lamp: the left/right brightness ratio is **0.809** against a floor of 0.70, and the frame-to-frame
  brightness drift is **2.2 %** against a ceiling of 5 % - both pass. The 5 cm target reads **0 px** because
  it is not in the water yet, and the tool exits 1 for that rather than reporting a partial pass. The
  official numbers still need the ten-minute run on the assembled tank.

- **The assembly order said the wrong thing about the two status LEDs, and the wrong thing would have cost
  an hour.** It read "a button press pulses the green or yellow LED for 300 ms", which reads as: press the
  button, see a light. The firmware does no such thing - a button press emits `EVT TRIGGER` and moves the
  screen to `Capturing`; the lamp lights only when `CMD RESULT` comes back and is **refused outside that
  state** (`protocol.cpp` answers `EVT STRAY RESULT` instead). So with no PC on the link, pressing the
  button lights nothing, and the obvious conclusion at a bench is that the LED or its resistor is wrong.
  The step now says the LEDs answer a verdict rather than a button, and that silence without a PC is not a
  fault.
- **Green is `PASS`, yellow is `RETAKE`, and each is a 300 ms pulse rather than a lamp.** A steady lamp
  stops carrying information after the first second; the screen keeps the verdict visible, and
  `pulseLeds` is a flag rather than "the screen changed" so that two `PASS` results in a row still get a
  second pulse.

- **A third lamp, because two lamps left three states dark.** Green and yellow answer the last verdict, so
  `Ready`, `Capturing` and `Offline` had **no lamp at all** - a healthy idle rig and a dead one looked
  identical on the panel. The blue lamp on **GPIO7** is lit at every moment: steady when idle, a slow
  500 ms blink while a capture is in flight, and a fast 150 ms blink when the link is gone. Two rates rather
  than one, because "busy" and "broken" are different questions and one pattern would make the operator
  read the panel twice to tell them apart.
- **It is lit from the first millisecond of `setup()`, before the splash**, because proving the board has
  power is its first job: no blue at all points at the supply, not at the firmware.
- **The change moved five documents at once, which is the only reason it is trustworthy.** The SRS bill of
  materials went from two status LEDs to three, the wiring table and the firmware README gained the pin, the
  state machine gained a section listing what each lamp does in each screen, and the guard test that holds
  that table to `config.h` failed first and passed after both ends were updated - which is exactly the
  drift it exists to catch.
- **Drawing it caught a colour collision**: the wiring table had the button and the blue lamp both on
  "blue" wire. The button moved to purple; a colour convention with a duplicate is not a convention.

- **The wiring picture went into the repository, and the rule it bends was amended rather than ignored.**
  `CONTRIBUTING.md` said diagrams are Mermaid inside Markdown, never image files. Mermaid cannot show the
  order of a header's pins, and that order is what someone holding a jumper wire needs, so
  `docs/figures/rig-wiring.svg` is now the one exception - committed as **SVG, which is text**, beside
  `scripts/maintenance/draw_wiring.py`, which regenerates it. A bitmap would have been a blob nobody can review or
  rebase; a picture with no generator would have been a copy that drifts silently.
- **The exception is only defensible because it is tested.** `docs/figures/rig-wiring.svg` is the **third** copy of
  the pin numbers (with `config.h` and the wiring table), so `tests/rig/test_wiring_document.py` now parses the
  `USED` table out of the drawing script and holds it to the firmware as well. Without that, a pin could
  move in `config.h`, be fixed in the table, and still be drawn wrong - and the drawing is the copy a person
  actually wires from.
- **The local copies moved to scratch.** Once the picture lives in the repository, the loose files in the
  dated artifact folder are a second copy with no owner, so they went to `DSH_FILES/tmp/`.

- **The button was shorting the 3.3 V rail to ground, and the board said so in one line.**
  `BOD: Brownout detector was triggered` with `rst:0x3 (RTC_SW_SYS_RST)` repeated every time the key was
  pressed, once with `rst:0x1 (POWERON)` as the whole board lost power. The panel dimming first is the tell:
  the OLED sits on the same 3.3 V rail, so a rail that collapses takes the picture with it before the
  brownout detector resets the chip.
- **An `EVT TRIGGER` arriving made it look like the button worked.** It did not: the pull-up only reads LOW
  when the rail itself falls, so the firmware was reporting the brownout as a press. The firmware was
  cleared by inspection - `PIN_BUTTON` appears three times, `INPUT_PULLUP`, `digitalRead` and the constant,
  and is never driven.
- **A momentary switch is a dead short by design**, so the fault was never in the switch: it was in which
  two nodes its legs were on. Assembly section 4 step 1 now says a press must never disturb the panel, gives
  the power-off continuity check (one leg to `4`, the other to `GND`, neither on a rail; 3.3 V to ground open
  while held), and notes that a 330 Ohm series resistor turns the next such mistake into "nothing happens".

- **Dimmest-lamp problem solved by moving the lamps to the 5 V rail, at the cost of inverting the logic.**
  From 3.3 V a 2 V LED through 330 Ohm leaves under 4 mA - readable on a desk, invisible from the bench.
  From the 5 V rail the same resistor gives about 9 mA, and the pin sinks that current without ever seeing
  more than the LED's forward drop. The price is that **LOW now means lit** for all three lamps, so the
  firmware inverted them (1.3) and the wiring table, both firmware READMEs, the state machine and the
  drawing all say so.
- **A feature added without a version bump cost real time, and is now a rule.** The blue lamp went in
  without moving `FIRMWARE_VERSION`, so the board kept answering `EVT HELLO 1.1` and there was no way to
  tell from the host whether the new build was running. It is 1.3 now, and the constant carries the rule
  beside it: `EVT HELLO` exists to answer "which build is this", so behaviour that changes must move it.
- **The bench found two faults the documents had predicted but not described as symptoms.** A switch across
  the power rails raised `BOD` instead of just not working; a lamp on the wrong side of the resistor looked
  like a software bug. Both are now written as symptoms in the assembly step, with the measurement that
  separates them from a firmware fault.

- **The lamps were rebuilt as a second view of the screen instead of an event.** The first design pulsed
  green or yellow for 300 ms when a verdict arrived; on the bench that was the wrong shape twice over - a
  pulse has to be timed, so a verdict arriving while the loop was busy could be missed, and the operator
  reading the lamp from across a bench does not want to catch a flash. Now green is steady while `Pass` is
  on the screen, yellow while `Retake` is, and blue covers the rest - and **blue goes dark while a verdict
  is shown**, because two lamps saying one thing is noise.
- **The change deleted more than it added.** `LED_PULSE_MS`, `ledPassUntil`, `ledRetakeUntil`,
  `noteResult()` and the `pulseLeds` flag in the shared state all existed only to time a pulse, and the
  firmware is about 100 bytes smaller for it. A lamp driven from the screen cannot drift out of step with
  the screen; a lamp driven from a timer can.
- **Between them the three lamps cover every screen**, which was the point of the third one: a completely
  dark panel can now only mean no power.

- **The palette became white / red / blue, and the reason is accessibility as much as brightness.** Green
  was the obvious choice for `Pass` and failed on both counts: the parts on hand were too dim at 9 mA to
  read from a metre, and **red against green is the one pair a red-green colour-blind operator cannot
  separate**. Red on `Retake` because that is the signal nobody may miss; white on `Pass` because it is the
  brightest thing available at 9 mA and carries no bad news; blue on the idle lamp because an always-on lamp
  has to recede, and white there would dominate the two that matter - and bloom into a featureless blob on a
  phone camera during the demo recording.
- **The mapping costs no firmware.** The pins are named `PIN_LED_PASS`, `PIN_LED_RETAKE` and
  `PIN_LED_STATE`, so which colour is plugged into which pin is a bench decision, not a code one - swapping
  them later is two plugs, and the build does not change. What did change is that the firmware no longer
  bumps its version for this: the binary behaviour is identical from 1.4.
- **Three rounds of colour in one afternoon is a warning, not a process.** Each round was cheap because the
  colour lives in one place in the code and is named in the documents from it; had the firmware driven
  named colours instead of named roles, every round would have been a code change.

- **The turbidity read never addressed a register, which is why it was a constant zero.** The firmware called
  `Wire.requestFrom(0x49, 2)` and took whatever the sensor's pointer happened to hold. The manual's read
  sequence wants a command byte followed by a **repeated START** before the data comes back, and the firmware
  now does that (`protocol::readRegister`, one implementation shared by the periodic read and the bench probe).
- **The manual publishes no table of command bytes.** It gives the sequence, the address (`7'b100_1001` =
  0x49), the output range (1 to 16000; 14000 for a 20 mm white board) and the light wavelength, and then
  stops. So the byte this firmware uses is a **bench finding, not a quotation**, and `CMD TREAD <hex>` plus
  `scripts/test_turbidity.py` exist so the finding stays repeatable instead of becoming folklore.
- **The first sweep was wrong and looked right.** The script printed its own loop counter instead of the
  command byte the answer carried, so a lagging reply was labelled with the next request; the table came out
  off by one and entirely plausible. The fix is to match on the byte in the line, and a test now pins it.
- **Sweeping with the probe in air answers nothing.** Every command byte from 0x00 to 0x1F returned `0xFF00`,
  with two odd values (`0x6400`, `0x1500`) whose low byte is zero - consistent with a sensor that
  acknowledges every read and has no measurement to give because there is no reflecting surface in front of
  it. The sweep needs the probe against the tank wall; until then the command byte is unverified.
- **The server drops the reading, and that is lane B.** `server/app/rig/service.py:61` logs `EVT TURBIDITY`
  and discards it, while `turbidity_rel` already exists in the model, the capture API and the serialiser.
  Reported rather than changed: the field's meaning ("0 clear, 100 most turbid", per SRS) needs the raw to
  relative conversion decided by the lane that owns the data model, and the sensor's high-counts-mean-clear
  polarity makes that a sign error waiting to happen.

- **The sensor has a real register map, and it is not where the manual says - the manual does not say.** A
  full sweep of 0x00-0xFF found implemented registers clustered at 0x14, 0x15, 0x4B, 0x60-0x62, 0x64, 0x65 and
  0x70-0x73, everything else answering `0xFFFF` ("no such register"). That is a device answering questions, not
  a dead part: the earlier reading of a constant zero was the firmware reading a register that does not exist.
- **Every answer has a zero second byte, and that is the remaining defect.** `0x6400`, `0x1500`, `0x0200`,
  `0xDF00`, `0x0100`, `0x0500` - without exception. The manual puts the measurement as high as 16000, which
  needs sixteen bits, so **the second byte is not being read at all**. The sweep's own tool now separates
  "this register is unimplemented" (`0xFFFF`) from "this register holds zero", because that distinction is the
  whole question when sweeping an unknown device.
- **The manual's timing variant made no difference.** It is explicit - "note there is one STOP and two STARTs" -
  and the firmware first implemented the more common repeated-START idiom instead. Switching to STOP-then-START
  is correct per the document and changed nothing measurable; the frames are byte-identical. Recorded because a
  negative result that cost a flash cycle should not be re-run next week.
- **`CMD TDUMP` exists because two bytes were the wrong question.** Reading eight raw bytes is what showed the
  frame shape (`<one byte> 00 00 ...`) that no amount of guessing at a 16-bit value would have revealed.

- **Writing to the sensor changes nothing.** `CMD TWRITE` landed and six candidate control slots (the ones
  that read back zero: `0x60`, `0x61`, `0x62`, `0x71`, `0x72`, `0x73`) were each written `0x01`. Every write
  was acknowledged (`ack=0`) and **not one register moved**. The "write a value to start a conversion" theory
  is closed.
- **The first attempt at that measurement was wrong and looked right.** The probe cleared its input buffer
  before every request, which discarded replies that arrived quickly; the baseline then held five unread
  registers, and the diff reported those unreadings as changes. Re-run with a self-checking baseline - two
  consecutive dumps compared before anything is written - the answer was "no change" and the tool could say
  why. Second time today that a plausible table came from a broken instrument rather than from the sensor.
- **A ten-times slower clock did not produce the missing second byte**, so weak 3.3 V pull-ups do not explain
  the zero tail. It did expose something else: register `0x64` reads `0xDF` at 100 kHz and `0x00` at 10 kHz.
  Either that register is live - it is the only value ever observed to differ between two readings - or the
  faster clock corrupted it, which would mean the rising edges are marginal after all and the fault shows up
  as a wrong byte rather than a missing one. Both readings point at the same repair: **4.7 kOhm pull-ups on
  the 3.3 V side**, which the bus has never had.
- **`PLAN.md` gained `P3-37`** (the turbidity sensor either measures or says it cannot) **and `P3-38`** (the
  finished rig needs no cable to the PC, over BLE, because the site's network is a campus one that an ESP32
  cannot join). Both carry their own "done when", so neither can be closed on a feeling.

- **A white surface at 20 mm changed nothing.** The manual calibrates at `L=20mm` against a white board
  (14000 typical), so the working distance looked like the explanation for a part that ignored air, water and
  a hand alike. Twelve implemented registers, the same paper at the documented distance, **byte for byte
  identical**. The distance theory is closed with it.
- **The manual has no command table, and that is now a reading rather than a suspicion.** Its timing and
  protocol sections are figures, not text: they were extracted from the PDF and read. One is generic I2C bit
  timing (`tSU;STO`, `tHD;STA`), the other names its fields plainly - `Device (Slave) Address (7bits)`,
  `Register Address N (8bits)` - and gives no value for N. So the sweep was the only way to learn the map,
  and no further sweep will produce a command byte the document never had.
- **The manual did settle the direction I had guessed wrong.** Page 4: clear liquid reads **maximum**, and
  the value falls as turbidity rises. My "a reflective sensor must read higher with more particles" was
  wrong; the procurement document's sentence was right. Corrected in `P3-37` so the raw-to-relative mapping
  cannot be built on the wrong polarity.
- **A claim was made before it was true, and the user paid for it.** The message said a sampler had been
  started; no job had been launched, so the white paper was placed in front of a measurement that was not
  running. The re-run took two seconds. Saying "running" is a claim like any other, and this one was not
  checked.
- **The transport seam is in, and the wire did not move.** `protocol.cpp` no longer names `Serial`: every one
  of its sixteen touch points goes through `transport::`, which `transport.cpp` implements on the UART today
  and a Bluetooth service will implement later. The check that matters is that nothing observable changed -
  `EVT HELLO`, `EVT SCREEN READY`, `EVT PONG` and both `EVT I2C` addresses are byte-for-byte what they were,
  which is the only acceptance this step can have. `P3-38`'s first step is done; the radio is now a file.
- **The I2C layer is not trustworthy, and that reframes the whole turbidity hunt.** Three separate readings
  now disagree with themselves: `0x14` failed to answer three times in twenty consecutive reads; register
  `0x64` reads `0xDF` at 100 kHz and `0x00` at 10 kHz; and the periodic turbidity read reported `65280`
  before and **`512` after the same firmware was flashed at a different clock**. A value that changes with
  the clock and sometimes does not arrive at all is a physical-layer symptom, not a register-map one.
- **What that means for the conclusion drawn earlier:** "the measurement is not in the visible register map"
  was read from a bus that drops answers. It may still be true, but it is no longer **proven**, and the
  register hunt stops here until the wiring is fixed. The named defect is unchanged and specific: the BSS138
  shifter needs a pull-up on each side, and the 3.3 V side has only the ESP32's internal ~45 kOhm.
- **`I2C_CLOCK_HZ` is a config constant rather than a literal**, so the next measurement of this kind costs an
  edit instead of a search.
- **The level shifter was corrupting the bus, and removing it fixed that.** With the BSS138 in circuit,
  twenty consecutive reads of `0x14` produced **seventeen answers and three silences**, and the same register
  read `0xDF` at 100 kHz and `0x00` at 10 kHz. Wired straight to the ESP32 - sensor on 5 V, no shifter, not
  even an external pull-up - the same twenty reads answer **twenty times with one value**. The user proposed
  the shifter as the suspect; the measurement agrees with them.
- **A device that answers is not a device that is powered.** The sensor acknowledged at `0x49` throughout a
  period in which **its emitter LED was dark**. An I2C part with no supply is phantom-powered through the bus
  pull-ups and its own protection diodes: enough to acknowledge an address, nowhere near enough to drive an
  LED or take a measurement. Every "the scan found `49`, so the sensor works" in this project's history rests
  on that unstated assumption, and it is wrong.
- **The register map read on the clean bus is not the map read on the broken one**, which is the clearest
  demonstration yet that the earlier sweeps were measuring the wire: `0x00` answered `0xFF00` before and
  `512` now, `0x65` was `256` and is `0`, `0x64` was `57088` and is `0`, and **`0x70` moved from 1280 to 2560**
  - the first register ever observed to change value. Whether `0x70` is the measurement or a gain setting is
  the next question, and it can only be asked of a sensor whose emitter is actually lit.
- **Three conclusions were withdrawn in one day, all for the same reason**: the instrument was not trusted
  before the result was believed. The zero tail, the "no measurement in the register map", and the write
  probe's "no effect" were each read from a bus that dropped answers or a sensor that was not powered.
- **Register `0x00` is an echo, and the firmware had been reading it as the measurement since day one.** It
  returns whatever register was addressed before it: the periodic `EVT TURBIDITY` tracked this session's sweeps
  (`65280`, then `512`, then `2560`) instead of tracking water, and a one-off `0x00 = 15 00` in a long run was
  exactly the `0x15` read that preceded it. Read `0x70` *then* `0x00` and both answer `0A 00`. **`TURBIDITY_CMD`
  is now `0x70`** (firmware 1.11) - the only register that has held two different values across sessions
  (1280, then 2560) and whose magnitude lands inside the documented 700-16000 range.
- **`0x70` still does not answer light, and its stillness is itself evidence.** A hundred-second watch through
  four deliberate changes - hand over the probe, uncovered, a white surface at 2 cm, a dark corner - left it at
  exactly `0A 00` in all 367 samples. The manual promises repeatability within ±2 %, which at 2560 is ±51
  counts: **a real measurement cannot be bit-exact across 367 reads**, so `0x70` behaves like a latched value
  rather than a live one.
- **The bus itself is now trustworthy, which is what makes those two findings worth stating.** 3471 reads
  across thirteen registers with **zero failures** once the BSS138 shifter was out of the circuit, against
  seventeen-of-twenty successes with it in. Everything concluded before that repair was concluded about the
  wire; everything after it is about the sensor.
- **What the next measurement must settle, and it needs a meter rather than more code:** whether the module is
  powered in its own right or only phantom-powered through the bus. An I2C part with no supply still
  acknowledges its address - enough to look healthy in every scan this project has ever run - while drawing
  nowhere near the 10 mA the datasheet calls for, and driving no emitter. VCC at the pin, or the current in
  series, separates the two in thirty seconds.
- **`0x70` is latched, not live, and the last test settles it.** A white surface at the 2 cm the manual
  calibrates at, held for ten seconds inside a 150-second watch, moved nothing: `00 00` in every sample. Yet
  that same register has held **three** values across boots - 1280, 2560, and 0 - so it is written at start-up
  and never again. A measurement that only updates when the board is reset is not a measurement.
- **Everything the readable map can tell us has now been asked.** Full sweep on a corrupt bus and again on a
  clean one; writes to six zero slots; 10 kHz and 100 kHz; eight, four and two byte reads; a STOP-then-START
  sequence; hand, white paper, dark corner, air and water. The map answers and does not move. **The turbidity
  question is now the vendor's**, and the letter to `karen@e-light.com.cn` carries a much stronger case than
  it would have yesterday, because the bus it was measured on is provably clean.
- **This does not block the project, and the SRS already said so.** "When the sensor is absent the field is
  left empty, and it is excluded from statistics rather than estimated" is the specified behaviour for a sensor
  that cannot be read, and it is exactly the state this one is in. The rig computes, shows `--` on the panel
  and reports nothing, which is honest, rather than reporting a register that only updates on boot.
## 2026-11-12

- **A specification is allowed to describe behaviour that is not built; it is not allowed to contradict
  itself.** The audit had reported several "SRS says X, code does Y" items, and most of them are not
  defects - an SRS states requirements, and a requirement whose implementation is still open is what an
  open task looks like. What is a defect is the pair of places where **the SRS contradicts another
  document or the code about a decision already taken**: FR-M4-02 said only analysts and algorithm
  engineers may review while the contract and the code both allow administrators, so the SRS was
  corrected to the decision. The rest were moved into a task rather than edited away.
- **`P3-18` now carries the four gaps that had no home**, each with the evidence and the choice it needs:
  the date filters are a UTC day while the contract says the server's day; `PATCH /api/params` writes
  rows nothing reads, so AC-27's "a new concurrency limit constrains new jobs" does not hold; the capture
  endpoints are not restricted to the local process as FR-M1-02 claims; and a password change does not
  invalidate tokens as NFR-S-05 requires. **None of the four was quietly weakened to match the code** -
  a security requirement is not mine to downgrade.
- **A refusal now leaves a record.** FR-M1-02 and AC-02 require the attempt to be logged and the guard
  logged nothing; there were fourteen `SysLog` sites in the server and not one on a refusal. The guard
  writes the row and **commits before raising**, because `get_db` closes the session without committing
  and the row would vanish with the exception. The test reads the row through a fresh session after the
  response, so only a real commit satisfies it - reading it in the request's own session would have
  passed against the broken shape.
- **Failed authentication is deliberately still not logged**, and that is a decision rather than an
  omission: an unauthenticated request never reaches the role matrix, it has no `user_id` to record, and
  logging every malformed `Authorization` header would turn `sys_log` into an unbounded write sink
  reachable without credentials. If the team wants that audited it needs its own rule, not a fold-in.
- **The handover stopped describing finished work as homework.** Nine sections still instructed the
  reader to add a test, rename a page or answer a socket question for tasks that were ticked and tested -
  the document's own rule is that accepted items are deleted, but its headings had stayed. Each was
  turned into a statement of what exists, with the `PLAN.md` line or test that proves it, and the English
  side gained the thirteen-name table it had been missing. What is genuinely open stays open: `P2-13`,
  `P3-17`, the weight file, and the client-side socket fallback recorded under `P3-12`.

- **`P3-12` closed by making three failures say what the operator should do**, and the first thing it
  found was a lie in the *success* path: when OpenCV's `imwrite` returns `False` - it does not raise -
  the request answered `code: 0` and wrote a `media_asset` row pointing at an image that was never
  stored. A phantom record, not a lost frame. It is now a refusal that names the data root, and the
  partial file is removed. An unreachable database answers the project envelope naming `DB_DSN`
  instead of a bare 500 that looked like a code bug; a full or unwritable disk keeps its cause
  instead of collapsing into a generic error; and `/api/monitor` reports whether the detection worker
  is alive, so a stopped worker no longer looks like a task that is merely slow. All three reproduced
  without hardware: an engine aimed at a database path sitting inside a regular file, `ENOSPC` and
  `EACCES` injected at the write, and a `Worker` stopped with tasks left queued.

- **The audit's most expensive lesson became a check.** `check_bilingual.py` compared heading levels and
  nothing else - its own docstring said so - which is why every real defect of the 11-11 audit survived:
  a table that lost four entities, a version of Table 2-3 missing two rows, six NFR tables whose header
  row was lost in translation. They all had matching headings. The script now also compares the **shape of
  every section**: each table's row and column counts, and how many fenced code blocks it holds. Words are
  still not compared, because a translation differs by design and a check that quarrelled with prose would
  be switched off within a week.
- **It found a live defect on its first run**, and one nobody had fixed: the Chinese firmware README's
  protocol table was missing the `CMD SCAN` row the English has, and the firmware implements it. Heading
  parity had hidden it for as long as the row had been missing.
- **Proven against the past, not just the present.** Replayed against the tree as it stood before the
  audit fixes, the new comparison reports seven differences: the SRS equipment table (nine rows against
  eleven) and all six NFR tables, each one line short on the Chinese side - exactly the defects the
  auditors had found. A check is only worth its runtime if it fails on the defect it was written for.
- **The false positive is guarded too**: a pair with the same structure and completely different wording
  must report nothing, and there is a test for that, because the failure mode of a structural check is
  not missing a defect - it is crying wolf until someone turns it off.
- **"Which day is it" now has one answer, and it is a decision rather than an arithmetic patch.** The
  frame filter compared a naive date to a naive-UTC column, so an operator's 03:00 capture on 2 November
  was absent from its own day and appeared under 1 November. The tempting fix - add eight hours where the
  filter is - would have left statistics, reports, retention and the interface each computing a calendar
  boundary their own way, which is how the defect arose. **ADR 0014** fixes the shape instead: storage stays
  naive UTC, one configured zone (`AV_TIMEZONE`, Asia/Shanghai by default) answers every calendar question,
  every emitted timestamp carries its offset, and `server/app/timebase.py` is the only place the conversion
  happens. It rejected the process's local zone for the reason this repository already treats
  machine-dependence as a defect.
- **The boundary is now a test, not an intention.** A capture at local 00:00:00 and one at 23:59:59 are
  inside `start=end=<that date>`; local 00:00:00 the next day is not; and the same three frames land in
  different days under `AV_TIMEZONE=UTC`, which is what proves the setting is read rather than `+8` coded
  into a module. Against the old code the test failed on exactly the reported frames.
- **ADR 0014 says the emitted timestamps match the contract's example, and the first implementation did
  not** - it truncated to whole seconds while that example carries `.418`. At five frames a second,
  same-second frames then render as the same moment and the operator cannot tell which came first. Caught
  on review, fixed to milliseconds, and the three exact-string assertions moved with it.
- **What the change deliberately did not do, so it is tracked instead of forgotten.** The frame id and the
  `frames/<site>/<day>/` folder still derive their day from UTC, so a small-hours capture is filed under
  yesterday (`P3-22`); and the interface still reformats timestamps in the browser's zone while
  `reports.html` hardcodes `+08:00` (`P3-21`). Both are recorded with their evidence rather than folded in.
- **ADR 0015 records the second decision but implements nothing yet**: a parameter the operator can change
  takes effect at the next decision point, through one accessor with a short TTL and a declared range.
  `sys_param` is written, audited and read by nobody today, so `AC-27` is currently false - and that is now
  a task (`P3-19`) with a decision behind it rather than a bug report.
- **The delivered weights are in the repository, and a clean clone registers them by itself.** The
  exploratory baseline's three artefacts now live in `models/v8n-E0-exploratory/` - `best.pt`,
  `labels.txt`, `metrics.json`, tracked - which is the gap ADR 0013 was written to close: `models/` was
  empty, so whoever cloned the repository got the code and no model, and `P2-13` and `GATE P2` were
  waiting on a file. `scripts/maintenance/init_db.py` now registers every delivered version it finds and puts the
  only one online on a database that has none, so an install carrying nothing but this repository and
  `requirements-server.txt` reaches detection without a manual step. The restraint that keeps a script
  from doing damage: a re-run never overrides an operator's activation, and a second delivered version
  stays a candidate.
- **A registration that names this machine is not a registration.** `model_version.weight_path` is
  written relative to the repository root whenever the file sits inside it; the online row on this
  machine had carried a drive-letter path since 11-10 and would have meant nothing on anyone else's
  clone.
  `tests/training/test_delivered_weights.py` checks the three-file layout, the class order against
  `species_dict`, and that the stored path resolves to a tracked file - without torch, so it runs on
  every machine and in CI. It was shown red before it was trusted: with `models/` still empty the
  layout and clean-database tests failed, and the development-database test failed on that absolute
  path. `tests/training/test_detect_real.py`, which had been three skips on this workstation, now runs the
  delivered weights for real: **3 passed, none skipped**.
- **A parameter nobody read now has an effect, and the value in force is the operator's.** `sys_param`
  was written, audited and consulted by nobody: every consumer used `Settings`, fixed at process start,
  so the parameters page edited a copy nothing read and `AC-27` was false while the whole suite passed.
  `server/app/params.py` is now the one accessor - the stored value, the configured default when the row
  is absent, a stated two-second TTL, and a range per parameter - and the consumers call it where the
  decision is made: the worker at each claim, the capture route when it judges a frame, the camera when
  it is opened, the live feed when a session starts. The limit is a claim gate rather than a pool size,
  so lowering it stops new work at once and raising it starts more threads without a restart. The pool
  never shrinks: an idle thread costs nothing, and shrinking would have to interrupt work in progress.
- **The range is part of the decision, not a later refinement.** A concurrency of zero does not slow
  detection down, it stops it, so one declaration is read by the page - refused with the project
  envelope `40001`, and no row written - and by the accessor, which logs a stored value outside its
  range and uses the configured default instead of obeying it. `retention_days` keeps no consumer until
  `P3-08` reads it, and the pull request says so rather than calling the parameter live. Shown red
  before green: with the claim check removed the acceptance test reports "2 tasks ran at once under a
  limit of 1", and every other test in the file fails against the old behaviour - the capture verdict
  taken from the start-up setting, the range accepted silently, the cache never expiring.
- **The permission matrix is now a table in a test, and the first thing it caught was a missing guard.**
  `tests/api/test_permission_matrix.py` derives (method, path, allowed roles) from SRS Table 2-1's four
  role profiles, FR-M1-02's "algorithm and configuration endpoints are restricted to the engineer and
  administrator", and the three restrictions the contract states in words; then it points that table at
  the running application for all four roles. Both directions are asserted - a refused pair must answer
  403 with `40301`, an allowed one must answer anything but 401 or 403 - because a guard that refuses
  everything would pass the negative half alone. `DELETE /api/hard-samples/{frame_id}` had no guard at
  all: an observer could take a frame out of the sample library, which Table 2-1 gives to the analyst
  and the engineer. It now carries `SAMPLE_ROLES`, and the matrix reports that as
  `observer was not refused DELETE /api/hard-samples/missing: 404` when the guard is removed again.
- **The expectations were written before the guards were read, and that is the whole method.** A table
  generated from `require(...)` would only prove the code equals itself; this one was written from the
  documents and then collided with the code. Two drift alarms come with it: every route the application
  mounts must have a row in the table (a new endpoint without one fails the test), and every refusal
  must leave exactly one `forbidden` row in `sys_log`, which is FR-M1-02's processing step and not a
  substitute for the permission assertion. The reverse direction was shown too - guarding
  `GET /api/frames` to admin-only makes the matrix name the three roles it refuses.
- **The activation route got its first test, and it was an implementation nobody had called.**
  `POST /api/models/{id}/activate` has carried the `404`/`409`/exclusivity rules since 11-10 and no
  test ever touched it - `test_register_model.py` covers the script that writes rows, not the route
  that changes which row is live. `tests/training/test_model_activation.py` now activates through the API and
  holds the three sentences `PLAN.md` asks for: exactly one online row across two activations and a
  rollback, a version missing `map50` or `map50_95` refused with `40901` and no audit row, and every
  task carrying the version that was online when it was created - the last one asserted without torch,
  because a batch task reads the online row at creation. Shown red first: with the route's exclusivity
  and metrics rules switched off, the file reports two online rows (`assert ['v8n-E0-candidate',
  'v8n-E1-candidate'] == ['v8n-E1-candidate']`) and a metrics-less version answering `200` where `409`
  was expected.
- **AC-23 asked for something the system never did, and the user decided which half to change.** The
  SRS said "duplicate names refused"; `scripts/maintenance/register_model.py` has updated in place since P2-06c,
  its test asserts exactly that idempotency, and `scripts/maintenance/init_db.py` registers the delivered version on
  every run - so a refused duplicate would make a fresh install non-repeatable. **Decided: keep the
  idempotent registration** and make AC-23 state the outcome it actually cares about: a version name
  always has exactly one row, and registering an existing name updates it. The SRS moves to V1.13 in
  both languages with a change-record row, the traceability pair follows the document number, and
  `test_register_model.py` asserts the one-row claim rather than leaving it implied.
- **A cached parameter belonged to whichever database read it first (review finding).** The cache was
  keyed by parameter name alone, and one process can talk to more than one database - the test suite
  does, and so does a developer running it beside the application - so for up to a TTL one database's
  limit was handed to another. No error, just a wrong number: the kind that surfaces months later as
  "the limit sometimes does not apply". The key is now `(database, parameter)`, and
  `tests/api/test_params_cache_scope.py` reads 1 from one database and 7 from another with no `forget()`
  between them - red on the old key (`assert 1 == 7`), green on the new one.
- **A test that fails on someone else's machine has to say what to do (review finding).** The
  delivered-weights check of the local development database failed with "0 online versions" for anyone
  whose `data/app.db` predates the delivery - a machine state, not a defect, and one CI cannot catch
  (no local database there means skip). It now skips with the command to run when the database serves
  no model, and still fails hard when two versions are online, because that one is the defect.
- **The capture surface is local now, and it says so.** FR-M1-02 said the capture endpoints "accept
  only the local process and are never exposed" and they were ordinary JWT routes: a signed-in client
  on another machine could post frames, which is what AC-05 forbids - a frame that did not come from the
  camera in front of the tank. The guard is the loopback address, on the four capture routes and the
  live socket (refused at the handshake, not with a new close code, so the client's protocol is
  unchanged); a refusal is logged like a role refusal, and authentication still runs first, so
  FR-M1-02's own 401 example still answers 401. **The guard has no test-runner bypass**: `testclient` is
  not a loopback address, so six fixtures now declare that their client is on the machine - the suite
  was made honest rather than the guard relaxed. Shown red first: with the address check neutralised a
  remote client reads `/api/cameras` with 200.
- **A password change ends the sessions that password created.** NFR-S-05 promised it while tokens are
  stateless and `sys_user` had nothing to revoke. One INT column, `token_epoch`, is issued into every
  token as `epoch`; the guard refuses a token carrying an older number; `reset-password` bumps it; and a
  token without the claim reads as epoch 0, which is where every existing account starts, so the
  sessions issued before the column existed survive only until the next reset. Disabling an account was
  already immediate - this was the missing half. Shown red first: without the bump, the analyst's
  pre-reset token still answers `/api/auth/me` with 200.

- **The plan was audited against itself and did not pass its own rules.** `P4-05` named its owner as
  "all", while §5 of the same file says one task has one owner - a rule the file had broken in the task
  that closes defects. `P2-13` and `P4-04` carried two owners each, for the same reason. And `P3-21` and
  `P3-22`, added this morning, had been inserted under the **P4** heading: I anchored the insert on
  `P4-01` and dropped two P3 tasks into the closing phase, where nobody looking for breadth work would
  find them.
- **The most expensive gap was not a task with a wrong owner; it was work with no owner at all.** The
  weights are delivered, tracked, registered and referenced by a portable path - and this machine still
  refuses to load them, because the inference dependency is missing. `GATE P2`, the rehearsal, the
  performance measurement and the same-frame comparison all wait on that one thing, and no line in the
  plan named it. It is now `P2-20`, with the two ways to close it stated and the reason the dedicated
  environment is the better one - it keeps `requirements-server.txt` light, which is ADR 0011's argument.
- **`GATE P2` now states its own prerequisites**, so it cannot read as closer than it is: the weights
  tracked and registered, a machine that can load them, and real targets in front of the camera. Two of
  those three were invisible when the line was written.
- **The load was rebalanced without pretending a person can be in two places.** `P3-13` (scheduled
  capture) moved to lane A, because a capture schedule belongs with the capture module and needs no model.
  `P4-02` may be delivered one experiment per pull request rather than as a batch, `P4-04` can start as
  soon as E0 is recorded, and `P4-08` is one repeat of E0's configuration rather than a new experiment.
  The six training tasks stay with lane B: they are P4 work, and P4 does not run alongside P3.
- **Two claims the audit had already disproved were still standing.** `P3-06` was recorded as closing
  AC-36, though its tests cover the reset endpoint and prototype mode and not the live chain that AC-36
  describes - it now says it *supports* AC-36, which `P2-13` and the gate close. `P3-09` still listed the
  parameter behaviour in its own acceptance after `P3-19` delivered it.
- **`P4-01` now separates the two E0s.** An exploratory baseline on a DUO subset is the version tracked in
  the repository and it unblocked the slice; the official E0 is the frozen-dataset run whose numbers the
  metrics table reports. Both are real, and leaving the distinction unstated would have made the metrics
  table look like it describes the file in `models/`.
- **And the architecture document did not mention `sys_param` at all**, in either language, while
  parameters now take effect at runtime: the storage table gained the row that says where they live and
  when they are read (ADR 0015).
- **The document check caught me doing the thing it was written to prevent.** The new `P2-20` text quoted
  the Chinese error message verbatim inside an English document; `check_language.py` failed on it, and the
  line now describes the message instead of copying it.

- **The plan was topped up with work the system is actually missing, and each addition names the
  evidence that makes it necessary.** Sixteen tasks, chosen for completeness and reliability rather than
  volume, and every one carries a failable acceptance: a schema change that does not need a wipe
  (`create_all` adds a missing *table* - the 13-to-14 change worked by that accident, and the next change
  is a column, which it will not add); upload and input limits, because the capture route writes whatever
  bytes arrive into a path built partly from request values and no maximum is stated; undo and keyboard
  control on the review canvas, whose core interaction is mouse-only and whose mistaken drag is
  unrecoverable until after submit; a page-by-page failure matrix, because the states `P2-12` added were
  asserted per page and the pages have been rebuilt since; an operations runbook, a reconnecting rig link,
  a frontend weight budget, a report preview, and a canvas that keeps its place across a reload.
- **The verification lane gained the work it was always implicitly holding.** The four additions there
  are the ones the 11-11 audit proved missing: a check that fails when any of the 36 acceptance items has
  no ticked task or no test (14 of 36 were traced), the test-case document that still calls 21 already
  ticked cases unimplemented, a defect log whose entries each name the test that fails if the defect
  returns, and the thirteen traceability screenshots regenerated against the current build.
- **The three gates now name who checks them.** §5.3 says a gate is checked by someone other than the
  lane owner, and until now the gates had no owner at all - so the rule had nobody to hold. They belong
  to the verification lane as the independent reader, which is also what makes the load even.
- **Load is now level across the four lanes**: A 12, B 12, C 10, D 10. It was A 10, B 10, C 4, D 1, which
  meant two people carried three quarters of the remaining work and the frontend and verification lanes
  looked finished when they were not.
- **A test that needs hardware the runner does not have fails only where nobody is looking.** The
  first CI run of the capture-locality file failed in `Tests`: the socket test let the connection reach
  the real camera, CI has none, so the server closed with capture-unavailable before `auth_ok` and
  `receive_json` raised. The test now injects a frame source - the seam `tests/api/test_ws_capture.py`
  already uses - and the failure was reproduced locally by pointing `live.CameraSource` at a class
  that raises, which is what the runner does by simply existing. Four of the five tests in that file
  never touched a camera; the fifth did, and that was enough.
- **The last blocker on `GATE P2` was a path nobody had walked, not a missing file.** The weights were
  delivered, tracked, registered and portable, and this machine still refused to load them - because
  `ultralytics` was installed nowhere. `requirements.txt` had pinned it all along: **the environment
  already existed as a definition and had never been built.** Built tonight as `.venv-infer/`
  (`pip install -r requirements.txt` into a fresh environment), git-ignored, one per checkout, with the
  server environment left light as ADR 0011 argues and the training environment left untouched.
- **Three skipped tests became three passing ones, and then none skipped at all.** `tests/training/test_detect_real.py`
  now runs: it loads the delivered weights through the app, compares the boxes the API returns against a
  direct run of the same weights on the same image, proves the loader refuses a model whose class order
  disagrees, and proves a frame whose image is gone is an error rather than an empty result. The full
  suite in that environment: **351 passed, 0 skipped**, where the day began at 348 passed and 3 skipped.
  `GATE P2` is no longer blocked by a decision - what remains is the bench.
- **The first two attempts failed for a reason worth writing down.** `python -m venv` and then `pip`
  both died with `PermissionError` writing into a temporary directory **they had just created**. The
  cause is not this repository's file permissions: the sandbox ACL diagnosis returned `NOT_THIS_CLASS`,
  with `WRITE_DAC` and `WRITE_OWNER` both available. Python gives a temporary directory owner-only
  permissions, and the sandbox's restricted token is not that owner - so pointing `TMP` somewhere else
  changed nothing. One elevated command for the install, which is the honest ask for an operation that
  writes outside the workspace.
- **The frame the test needed did not exist either, and the reason is the demo reset.** The fixture wants
  a captured frame whose image is still under `data/`; the reset empties the business tables and the 46
  image files stayed behind as orphans, so there were zero `media_asset` rows. One frame was written back
  through the real capture route with a stored capture's bytes - the route takes the image in the request
  body, the camera is the client's job, which is what the capture page does with `getUserMedia`. The
  camera did not answer even with full access, so the script printed **which of the two paths it took**;
  a frame whose bytes came from an earlier capture is a different claim from one taken now.
- **Two task assignments were wrong and are fixed.** The inference environment is lane B's - `P0-02` was
  the environment task from the start - so `P2-20` goes back to @Gtechson and its acceptance now says the
  environment is *defined and documented*, not "installed on the demonstrator's machine". `P3-08` moved
  to lane A: it is the file lifecycle of the data root, which is lane A's, and not database logic. Load
  is level again: A 12, B 12, C 10, D 10.
- **The message store had a table, a list route and a mark-read route, and nothing that ever wrote
  a row.** `sys_message` was decorative: the unread count was permanently zero because no code path
  produced a message, while FR-M8-02 names three events (a capture failure, a job failure, a finished
  report) and states the rule that makes them bearable - the same type and object collapse into one
  message within an hour. `server/app/notify.py` is the one writer: it opens its own session, keeps
  its errors out of the caller's transaction so a message can never block the capture or the task it
  reports on, and collapses by type and object inside a named window. All three events are wired,
  and the tests read the unread count back through the API: three failing frames in one session are
  one message, another session is a second, and the same task failing twice inside the hour adds
  nothing.
- **AC-28's two sentences now have a test each.** The monitor route already reported the queue and
  the disk; nothing asserted that a batch moves the queue figure or that a disk past its threshold
  turns red, and the requirement's own acceptance also names the job failure rate, which was not
  reported at all. The route now carries `failure_rate` (of the tasks that finished, so a large
  queue cannot read as a healthy rate) and a `note` explaining a disk past its threshold;
  `tests/api/test_monitoring.py` shows 10 %/80 %/95 % reading `ok`/`warn`/`crit` with the note present
  exactly when the level is not `ok`. Messages are kept 30 days by the same business rule, and that
  cleanup is `P3-08`'s.

- **The runbook exists, and it is a record of what actually went wrong rather than a tidy sequence.**
  `docs/runbook-{en,zh}.md`, indexed in both languages: deploy from a clone, build the inference
  environment, back up and restore both halves of the state, rotate the JWT secret, survive a schema
  change, read the log, and recover a queue. Each section carries the trap rather than the happy path -
  `VACUUM INTO` instead of copying a live database, the temporary-directory permission failure that made
  `venv` fail, `YOLO_CONFIG_DIR` writing a settings directory into the repository root, and the column
  that `create_all` will not add, together with the misleading message it produces.
- **It says what it cannot cover, on purpose.** No migration mechanism, no second application process,
  no hardware, no training - each named with where that knowledge lives instead. A runbook that implies
  more than it knows is worse than a short one.
- **The acceptance record became a check instead of a promise.** `scripts/checks/check_ac_coverage.py` fails when
  an acceptance item has no owning task, when a ticked claim names no test that exists, when a claim names
  a file that has moved, and when a claim points at an item the SRS does not define. It runs in CI and is
  named in both gate inventories. **All 36 items are now owned and every closed one names a test that
  exists** - the 11-11 audit had 14 of 36 traced. Where a claim had no evidence beside it, the evidence was
  added to the claim rather than to a separate table, because that is where a reviewer looks.
- **AC-18 had no test at all, and the check forced the issue.** `P2-09` closed it with a *page*; the export
  itself was unasserted. `tests/training/test_datasets.py` now asserts the grouping rule that AC-18 exists for - a
  burst of frames must not straddle two splits - the counts, the manifest, and the three refusals.
- **Two defects fell out of writing that test.** `GROUP_SECONDS = 10` is defined in `datasets.py` and used
  nowhere: `_group_of` groups by the exact second, so a burst spanning two seconds still leaks across
  splits, which is the one thing AC-18 is about. And the list view omits splits with no frames while the
  export answers all three, so a page rendering a train/val/test table cannot show a zero row. Both are
  recorded in `P4-05`.
- **The test-case document now says what is true.** Every one of its 49 cases carries a verdict - 20
  automated, 21 manual, 8 uncovered - with the test named as `file::function`, and anything the named test
  does not assert written on the line rather than promoted into a claim. The eight uncovered cases are the
  open tasks, which is what "uncovered" should mean: no test and no feature.
- **Three more defects came out of that pass**, all recorded in `P4-05` with a severity: a needs-retake
  frame enters a detection batch because `create_batch` never filters `quality_flag`, so AC-07's "stays out
  of the queue" half is false; a batch cannot be built from a selected set of frames, so AC-08's drill-down
  does not exist; and `species_dict.conf_thr` is still read by nothing.
- **A rehearsal became a command.** `scripts/demo/demo.py` runs the slice against a fresh scratch database and
  prints a table with the numbers `P4-07` needs - frames captured, boxes, per-class counts, the statistics
  total and the elapsed time of each step - plus one machine-readable summary line the test asserts on. It
  creates the database by running the real `init_db.py` as a subprocess rather than copying its logic, so
  the driver breaks when seeding breaks.
- **It refuses to flatter the data.** Every recorded frame on this machine scores between 15 and 51 against
  a threshold of 60, so the run it was delivered with reports **zero boxes**. The driver prints which frame
  it used and why the count is what it is instead of picking a frame that looks good; a rehearsal that only
  works on chosen images is not a rehearsal.
- **What it does not cover is written down, not implied**: the thirteen pages in a browser, the batch
  worker, review submission and the demo reset stay with `P4-07`. A driver that claimed the whole
  demonstration would be the kind of claim this repository has spent the day removing.
- **An administrator could disable, restore and reset accounts, and not create one.** The only
  account a fresh database ever had was the one `scripts/maintenance/init_db.py` writes, so FR-M1-03's first verb
  - create - had no route at all. `POST /api/users` now takes name, phone, role and either an initial
  password or none; without one the server generates it and returns it exactly once, which is the
  requirement's "one-time initial password" without inventing a column to store it. A duplicate
  username, phone or email is refused with the "already exists" message AC-03 names rather than the
  500 a unique index would have produced, and the creation is logged with the operator.
- **The contract's route count is a tripwire that works.** Adding one route moved three numbers that
  exist to disagree: the contract's table, `/api/health`'s `contract_routes`, and the assertion in
  `test_api_skeleton.py` that pins the table's size - a check written because the count once stayed
  at 42 while the contract grew to 44. AC-03's own sentences are end-to-end in `tests/api/test_accounts.py`:
  the new account signs in, disabling ends the session it already held and leaves its history readable
  through the log route, restoring lets it in again, and the log carries before and after for both.
  Two business rules of FR-M1-03 are deliberately not implemented and said so in `PLAN.md`: the forced
  change after a reset, and "the built-in administrator cannot be deleted" - there is no delete route,
  and disabling the last administrator is the open question nobody has decided.
- **`create_all` adds a table and not a column, and every existing database felt it.** Adding
  `sys_user.token_epoch` in `P3-20` reached fresh databases and broke every populated one with
  `no such column` - which the application then reported as "the database is unreachable", the wrong
  diagnosis - and the fix was a hand-written `ALTER TABLE` per machine that the runbook could only
  describe as something to remember. `add_missing_columns` in `server/app/db.py` now adds what
  `create_all` cannot, called from `scripts/maintenance/init_db.py`: the one command the README already tells a
  machine to run also upgrades an existing database. The rule is add, never rewrite - a column that
  cannot be added to a table with rows is refused by name and the script exits 1, because a
  half-upgraded schema fails on the first query that selects it.
- **The test builds the previous release, not a helper's idea of it.** Dropping the newest column
  reconstructs the schema the last release had, and the fixture seeds it with raw SQL because the
  ORM's `INSERT` lists the very column the database does not have yet - the test fails before the
  upgrade for the same reason the product did. Shown red first: with the catch-up switched off the
  script exits 1 with `mismatch: sys_user has 13 columns, the dictionary says 14`, so the existing
  acceptance check had been noticing the stale schema all along; what was missing was the fix.

- **I was wrong about the camera, and the correction is more useful than the mistake.** I recorded that
  this machine has no usable camera; it does. `MF200 Camera` is present and `scripts/probes/probe_exposure.py
  --index 1` passes on it: 1920x1080 over DirectShow, exposure controllable, 0.1% frame-to-frame spread,
  5.0 fps. My error was testing index 0 - the configured default, which is the laptop camera - and
  generalising from one index.
- **Chasing it turned up a reproducible trap worth more than the original claim.** A camera that opens
  from the Anaconda environment fails from **any** virtual environment built on it, back to back in the
  same process with the same environment variables, and **with the same OpenCV files loaded from the
  conda directory**. So it is the process and not the wheel: swapping `opencv-python` for
  `opencv-python-headless` changed nothing, adding the conda DLL directories to `PATH` changed nothing,
  and a brand-new environment behaved like the old one. The two OpenCV builds do conflict when both are
  installed - one uninstall broke `cv2` entirely, because both write the same directory - but that is a
  separate defect from this one.
- **The consequence is a real constraint on the demonstration, not a footnote.** The camera works in the
  environment that has no `ultralytics`, and detection works in the environment that has no camera, so
  **no single interpreter here can both capture live and draw boxes**. `P2-13` and `GATE P2` need one, and
  the two ways to get it are a decision rather than a discovery: install the inference stack into the
  environment that can see the camera, or find the venv cause.

## 2026-11-11

- **A four-way audit ran read-only, and none of it fixed its own findings.** Four agents with disjoint
  scopes - document normalization, code-versus-documents, acceptance traceability, repository hygiene -
  reported without touching a file; five different agents then did the repairs. That separation is the
  repository's own rule, and it is what let the hygiene auditor report a gigabyte of leaked test
  directories it did not clean up itself.
- **What the audit found clean is worth recording so nobody re-derives it.** The contract's 45 route rows
  match the mounted routes one for one; the data model matches `models.py` on all 14 tables, every
  column and every type, with zero differences; no orphan documents, orphan modules or broken relative
  links across 48 files; and `.gitignore` told the truth about the tracked tree (no path both tracked and
  ignored). The `from`/`to` defect this repository once fixed stayed fixed.
- **The systemic finding is the one that matters: the checks compare headings, and every real defect was
  row-level or block-level.** Four shapes appeared - a header row lost in all six Chinese NFR tables, two
  table rows missing from the *English* SRS version of Table 2-3 while its own revision record said they
  were added, a whole page-name table present only in Chinese, and counts that silently diverged (the
  handover said four uncalled routes, the Chinese said five). Heading parity proves the pair has the same
  shape, never that it says the same thing.
- **"English is the source of truth" was not being enforced in either direction.** The report format and
  the token lifetime were corrected in Chinese and left stale in English; the uncalled-route list was the
  reverse. Whichever side a reader trusted, one language carried the wrong fact.
- **Eight blockers closed**, including the two this session itself introduced: the architecture document
  still called `/ws/capture` "planned and not yet implemented" hours after it was mounted, and three
  documents described `models/` as holding a delivered model when the directory was empty. Both were
  mine, and both are now what the code actually does.
- **A real bug came out of the documents disagreeing.** A relative `weight_path` was resolved against
  `Path.cwd()`, so detection worked from the repository root and failed from any other working directory
  - contradicting ADR 0013 and the anchor `app/db.py` already used. The fix has a test that fails on the
  old code (it did: `load_online failed from the working directory …second-working-directory`).
- **The leaked test directories were a silent `ignore_errors=True`.** `tests/tmp/` held **5,432
  directories and 1,080 MiB**, one database per test run, because the Windows handle was still open when
  the fixture tried to remove it. The fixture now disposes the engines and retries, and a directory it
  genuinely cannot remove fails the test instead of being swallowed. Measured after a full run: **0
  directories, 0 MiB**.
- **Two acceptance items that had no test now have one**: the four frame filters (AC-08 - session, site,
  quality and date range, alone and as an intersection, with the filtered total) and the hard-example
  pool (AC-17 - a correction enters it, each frame appears once, removal clears the flag and keeps the
  evidence). The contract test also gained the **reverse** direction, so a mounted route missing from the
  contract now fails; it had only ever checked the forward one.
- **One finding was held back on purpose.** The date filter compares a naive local-looking date against
  a naive-UTC column, so an operator's 03:00 local capture on 2 November falls into the 1 November filter
  and is silently absent from its own day. The contract says "server time zone". That is either a
  contract bug or a code bug, and choosing needs a decision rather than a patch - a test now pins the
  present behaviour so it cannot change by accident.

- **The delivered model now lives in the repository, and the rule that forbade it is rewritten rather
  than bypassed.** Putting a `.pt` under a directory the ignore file excludes would have been a
  contradiction the next reader would find in a `git status`. ADR 0013 records the reversal, including
  why the old rule lost: it enforced its useful half by keeping weights out and never executed the half
  that would have made them available - **zero releases, zero tags, and no download link or checksum in
  the README**, so a clean clone could not produce a model at all.
- **The layout choice was the substance, not a detail.** The data model put weights under `data/models/`,
  which is the runtime data root and moves with `AV_DATA_DIR` - a tracked artefact there is a file whose
  address is a configuration value. Delivered weights sit at the repository root instead, and
  `model_version.weight_path` stays relative so a registration made on one machine resolves on another.
  That is the one place this change deliberately departs from the data model, and the data model says so
  now.
- **The negative ignore rules were tested, not assumed.** `models/<version>/best.pt` is seen by `git`
  while a `.pt` in `data/` stays ignored; re-including a path under an excluded directory does not work
  in git, so the patterns had to be ordered and the result verified with a throwaway file.
- **Provenance is now part of the deliverable.** DUO declares **no licence of its own** - the upstream
  repository's licence field is empty and the data ships through cloud links for academic use - so the
  README states what the weights are, that they are the exploratory baseline rather than the official
  E0, that **no DUO image is redistributed here**, and how to cite the dataset. Silence would have been
  the one indefensible option.
- **What is still owed: the file itself.** No `.pt` exists yet on the development machine, so this change
  prepares the repository to receive it - the rule, the layout, the licence statement and the
  registration path are settled. `P2-13` and `GATE P2` remain blocked on a real 4-class weight file,
  which is training's to produce.

- **`GATE P1` is passed, on four criteria that were run rather than argued.** A real `uvicorn` process
  answered `/api/health` with `{"status": "ok", "database": "ok", "routes": 47, "contract_routes": 45}`;
  `scripts/maintenance/init_db.py` exited 0 against an empty database; the file held the fourteen tables by name;
  all thirteen templates answered 200. The gate had been open since the first phase while everything
  after it was built ahead of it.
- **What held it open was a workbench, not the software.** `P1-06` was "hardware arrival check **and rig
  assembly**", and the assembly needs resistors, a button and a level shifter that are not here. The task
  was narrowed to the arrival check - which is genuinely done, camera and panel and serial all verified
  on 11-10 - and the assembly became `P3-17`, keeping its parts list and its three optical numbers
  intact. Nothing was dropped to make a gate pass; a gate stopped measuring the wrong thing.
- **The 5 V dead end is gone.** The board has no 5 V output, so the turbidity sensor had nowhere to draw
  power; a 12 V adapter with a buck module was bought on 11-11 and is recorded in `P3-17` as procured but
  **untested**. The wiring is written down there too, including the common ground, because a sensor
  without one looks exactly like a dead sensor.
- **Tomorrow is a bench session, so today's deliverable is a runbook.** It orders the work by what
  unblocks what - camera first, because `GATE P2` waits on it and the capture page has its own start and
  stop controls so the slice needs no button; power next, because a wrong voltage kills parts quietly;
  then the sensor's reading direction, which has to be measured before any firmware is written about it;
  then the LEDs, the button and the optics.

- **`P2-08` is ticked, and its real shape is worth remembering.** The task said "the capture page streams
  real frames"; the page had been finished for a week and the server had no WebSocket at all. Three of
  the last four tasks I opened this session were filed against the wrong half - `P3-05`, `P3-15` and
  `P2-08` all named a frontend deliverable while the missing work sat in the backend, or the reverse.
  **Reading the task title is not reading the task**; grepping for the capability is.
- **The fallback works, and its limit is now `P3-12`'s problem.** Closing the socket before `auth_ok` is
  what makes the client fall back at all, and the close is placed there on purpose after reading
  `live.js`: after `auth_ok` a close only reports "closed". The same reading shows the gap - a camera
  unplugged mid-demo never falls back - and that needs the client, so it was moved to the failure-and-
  recovery task instead of being noted in a PR description nobody reopens.

- **`P2-08` was not a page task at all.** It was filed against lane C as "the capture page streams real
  frames", and lane C had already delivered: `live.js` implements contract §7 in full and
  `tests/api/test_live_socket.py` holds it to the contract as text. Grepping the server for `websocket`
  returned nothing. **The only missing piece was the endpoint**, and the task had been sitting on the
  wrong lane. Corrected in the plan, with the reason, so the next person who opens it does not re-derive
  it.
- **An acceptance wording let a half-answer pass.** The task said "live detections from `/ws/capture`
  (or polling if the socket is unavailable)". That "or" meant a polling-only page could tick the box, so
  it now says the socket is the required path and polling is the fallback - with a test that shows the
  fallback happening instead of the page going quiet.
- **The server keeps inference off the event loop.** Detection is synchronous CPU work; awaited inline it
  would stall every other page for each connected tab. It runs in a threadpool, one inference in flight
  at a time, and the `frame` header and its JPEG are sent under one lock so `detect` or `status` cannot
  land between them - §7's adjacency is held by the lock rather than by timing.
- **No camera, so no pictures, and the page says so.** The socket is served, the token is validated, and
  the connection closes with `1011` and a reason; the client falls back to REST polling. No synthetic
  frames were invented. Reading the client first showed why the close has to come **before** `auth_ok`:
  after `auth_ok` a close only calls `onState("closed")` and never rejects, so the fallback would not run.
- **That reading also exposed the limit of the fix.** The client's fallback is driven by its own
  three-second timeout rather than by the close, and a socket that dies **after** `auth_ok` - a camera
  unplugged mid-demo - reports "closed" and does not fall back at all. Out of this task's scope, recorded
  for `P3-12` failure and recovery rather than left to be discovered on stage.

- **`P3-06` is ticked, and one of its three clauses needed a reading rather than a claim.** "One action
  resets the data" and "leaves the system in the state a rehearsal starts from" are both evidenced by
  tests. "Hides debug output" was met by the reset leaving no trace of the previous run - every count
  returns zero, so no page shows a leftover figure - and the prototype notice is a `?mock=1` surface a
  rehearsal never uses. That interpretation is written into the task, so a future surface that starts
  printing developer detail on a page is caught by a sentence rather than by memory.
- **CI caught what my own check had not, and the cause was my ordering.** I ran the document checks and
  then edited `PROGRESS.md`, quoting the server's Chinese refusal message inside English prose. The check
  had already passed on the older state, so it proved nothing about what I committed. The lesson is not
  "be careful with quotes" - it is that **a check is only evidence about the revision it ran on**, which
  is why the progress entry now describes the reason in English instead of reproducing it.

- **Demo mode exists, and the destructive endpoint is hard to fire by accident.** `POST /api/demo/reset`
  is admin-only and gated on `AV_DEMO_ENABLED`, which defaults to off; when it is off the route answers
  **404, not 403** - a data-wiping endpoint should not tell a prober it exists. The gate runs before the
  role check, so a non-admin on a disabled deployment also gets the 404 rather than learning there is
  something behind the door.
- **The reset reports what it deleted instead of a boolean.** Per-table counts, the number of image files
  actually unlinked, and the model still online. The keep-list is deliberate and commented: `model_version`
  (a rehearsal whose first capture answers the "no model weights registered" reason is the
  opposite of rehearsal-ready),
  `species_dict` (detection validates the model's class order against it), `sys_user` and `sys_param`
  (deleting the caller's account mid-request is a lockout, not a reset).
- **A file another process still holds cannot fail a reset that has already committed** - the unlink
  count only counts what was really removed, so nothing is reported as deleted that is still on disk.
- **Prototype mode is whole again.** `?mock=1` answered neither review-version route, so the version
  panel showed a load failure there. The mock now keeps a per-tab timeline of the reviews the tab itself
  submitted and answers both routes from it - an empty list for a tab that reviewed nothing, not fixture
  entries dressed up as history. A reset makes lists empty for the first time, which exposed three id
  generators that assumed a non-empty list; they no longer produce negative ids.
- **Known boundary, recorded rather than hidden:** the reset does not stop the running worker, so it
  assumes a rehearsal starts from a still system. Resetting mid-batch can leave the worker writing rows
  it just deleted. That is outside this change; `P3-12` failure and recovery is where it belongs if it
  ever bites.

- **`P3-05` is ticked. The three tasks I opened this session around the review flow are now all closed** -
  the acceptance that exposed the pool defect, the decision that fixed it, the versions and rollback API
  it needed, and the panel that uses them.
- **A gap the panel PR flagged went to the task that owns it, not to a new one.** Prototype mode
  (`?mock=1`) is documented as running every page without a backend, and the mock does not answer the two
  new review routes, so the version panel shows a load-failure there. That is honest - it invents no
  timeline - but a documented mode that half-works is a demo liability, so the requirement sits under
  `P3-06` demo mode, whose owner is already responsible for the demo working in every mode it claims.

- **`P3-05` closes with a panel, and its decisions are tested rather than inspected.** The review page
  can now list a frame's versions and restore one; the panel's choices - how an entry reads, whether the
  restore button may act, and what a finished rollback means for the canvas - live in
  `web/static/js/versions.js` as pure functions and run under Node, the same way `canvas.js` is tested.
  Asserting a page's wiring by grepping for a string proves it contains a word, not that it behaves.
- **A refused rollback is a normal outcome and the page treats it as one.** The server answers `409` for
  a no-op or for another frame's entry; the reviewer gets a warning saying the canvas was not touched,
  the selection is kept so another version can be picked, and the code returns **before** the two lines
  that write to the canvas. That ordering is itself asserted, because "the UI must not appear to
  succeed" is a statement about sequence, not about text.
- **The panel got its own state-by-event matrix** - idle, open, selected, confirming, restoring against
  open, select, confirm, cancel, Esc and a second click while restoring. This panel deletes nothing but
  overwrites the reviewer's canvas, which is exactly the kind of action whose unstated interactions fail
  on the day.
- **Known gap, recorded not hidden:** `web/static/mock/index.js` has no versions or rollback route, so
  with `?mock=1` the panel shows its load-failure state rather than an invented timeline. That is the
  correct behaviour under the no-fabricated-data rule, but the mock needs the two routes for demo parity.

- **`P3-16` is ticked and `P3-05` is down to one thing.** The rollback API is merged, so the canvas is
  no longer waiting on the server for anything; what is left there is the version panel, and the task now
  says so instead of naming a blocker that has been cleared. The delivered box carries the evidence -
  both routes, the shared conversion helper, the nine tests - and the remaining box carries what the new
  panel itself must prove, including a state-by-event matrix of its own and the requirement that a
  refused rollback leaves the canvas untouched.
- **Two notes were rewritten in place rather than left to be discovered.** A task whose blocker is gone
  but whose text still says "blocked" costs the next reader the same investigation that found it, and the
  plan is the one document everybody reads first.

- **`P3-05` is unblocked.** Its rollback half needed an API that returns a frame's review versions and
  restores one of them, and `P3-16` delivered both. The material was already there and no storage was
  added: `review` has always written the complete before/after box list into `sys_log`, so the timeline
  is read from what was recorded rather than recomputed from whatever boxes survive now.
- **The rule that turns a box list into rows was extracted, not copied.** `submit` and the new rollback
  share one helper, so a version arriving by either path is applied identically - two copies of that
  rule is how the two paths would drift apart. Rejected boxes are still marked, never deleted (AC-15),
  and a rollback writes its own history entry, so the rollback is part of the record instead of an
  invisible correction.
- **A no-op rollback is refused rather than recorded.** Rolling back to the set the frame already has
  answers `CONFLICT` and writes nothing: an entry saying "nothing changed" pushes the versions that
  matter out of a reader's attention. The two refusal codes are distinguished on purpose - an unknown
  `log_id` is a `404`, a `log_id` belonging to another frame is a `409`.
- **A stale number that was visible to clients is fixed and now cannot drift.** `/api/health` published
  `contract_routes: 42` as a literal; the two new routes made it 44 and only the count in the test was
  moving. The field is now tied to the contract table by an assertion, which is the difference between
  fixing a number once and fixing the class of defect.

- **`P3-01` is ticked, with the evidence written next to it rather than a bare box.** Its three
  acceptance points were verified through the API on #145 and the pool defect that verification exposed
  was closed by ADR 0012 on #146, so the box now carries what proved it: the two test files, the red
  mid-flight assertion, the `OVERLAP: 0` measurement, and the one thing it does not prove - that the
  100-frame run uses an injected stub detector and the weights are a separate test.

- **The pool defect is fixed by a decision, not a patch.** ADR 0012 makes a task own its frames: a new
  table `detect_task_item` (fourteen tables), the frames assigned when the task is created, a
  compare-and-swap claim that holds no lock across inference, and a frame the model finds nothing in
  recorded as done with `box_count=0` instead of staying available forever. The measurement that opened
  this - two tasks, `workers=2`, `asset_count=10` - now reports `OVERLAP: 0`.
- **The test that proves it was made deterministic before it was trusted.** `tests/api/test_batch_pool.py`
  holds both workers at their first frame with a barrier until the second has chosen its work, so the
  race is reproduced every run rather than when the scheduler feels like it. It failed on the old code
  with `OVERLAP: 10 frame(s) were claimed by both tasks`, and passes five runs in a row after.
- **A restart no longer throws away finished frames.** `requeue_stale` returns only the interrupted
  items to pending and keeps the finished ones, so a resumed task continues where it stopped. That
  inverted the old restart test's expectations on purpose - it asserted `progress == 0` and
  `count_objects == 0`, which encoded "start over". Retry keeps the old meaning: the operator asking for
  the run again resets every item and drops the boxes. The two paths are different on purpose and the
  difference is now a comment on each.
- **A five-day-old bilingual defect was found by the sweep and fixed.** `docs/spec/srs-zh.md` Table 4-1 listed nine
  entities against the English table's thirteen - it never got the four V1.5 rows. The pair passed every
  check, because `check_bilingual.py` compares headings and never table rows. The four rows were restored
  while the table was open; the check gap itself is recorded, not papered over.
- **The selection rule is written down, with its consequences.** `create_batch` skips frames already
  detected or already owned, which is what makes the duplicate claim impossible before a worker starts.
  Two consequences are deliberate and are in ADR 0012 rather than left to be discovered: a cancelled task's
  items keep holding their frames, and a path needing already-detected frames names them instead of
  asking for the next batch - which is exactly what the same-frame comparison of `P4-10` does.
- **Known cost, no migration mechanism exists:** `create_all` adds the empty table to an existing
  development database, but tasks already queued before the upgrade own no items and finish immediately
  as zero-frame tasks.

- **The new lead's first act was to check the handover, and two of its briefs were wrong.** It said the
  review canvas still lacked zoom and told lane C to build it; zoom was delivered and tested on 11-11 by
  #137 - `canvas.js` resizes the stage's real width and never uses a CSS transform, `ZOOM_STEPS` reaches
  400%, and `test_review_canvas.py` runs the real module under Node. Sending that brief would have cost a
  day. It also assigned `P3-15` to lane B; `PLAN.md` assigns it to lane C, and the task spans both - the
  page is C's, the threshold enforcement is in `server/`.
- **`P3-01`'s three acceptance points now have automated evidence through the API, and the task stays
  open because a fourth thing is broken.** `tests/api/test_batch_acceptance.py` runs a 100-frame task to done,
  polls `GET /api/tasks/{id}` mid-flight, and cuts a run short before restarting it through
  `Worker.start()`. The mid-flight test was shown red first: with the worker's progress write frozen, the
  readings sit at `('running', 0)` and the assertion prints that series.
- **The pool duplicates work, and this was measured rather than reasoned.** Two queued tasks,
  `workers=2`, `asset_count=10` each: both finished with `obj_count=10` and **the same ten `asset_id`s**.
  `_frames_for` selects frames with no `detect_object` row, and two workers read that list before either
  writes. The cost is doubled inference and two task rows claiming the same assets. It needs a claim
  marker - a data-model decision, recorded in `P3-01` rather than patched from outside the lane.
- **`P3-05`'s other half has no task, so one was created.** The rollback needs an API that returns a
  frame's review versions and restores one of them; the review router has only the submit endpoint. The
  material is already stored - `review` writes the full before/after box list into `sys_log`, and
  `detect_object.version_no` marks a hand-drawn box - so `P3-16` is endpoints and tests, not new storage.
- **Housekeeping:** the seven remote branches that had been merged but not deleted are gone; `main` is the
  only branch on the remote.

- **A day of merged work left the status statements behind, and one of them was mine.** `P1-02` said
  "two P0 routes still answer 501" in the same task that said "no route answers 501 by default"; the
  README told a reader detection was not built; the test plan declared the end-to-end chain impossible;
  and the handover listed four things to do that had all been delivered the same morning. `P2-05b`,
  `P2-05a`, `P2-05c` and the AC-10 guard closed them, and the documents that describe the project's
  current ability were the last to find out.
- **The batch route was misdescribed in three documents at once.** `/api/detect/batches` answers 501 only
  when the database holds no frame; with a frame it queues a task the worker consumes, which its tests
  assert with `code == 0`. What is actually missing is `P3-01`'s acceptance - a hundred frames, progress
  while it runs, a restart that resumes - so the endpoint was blamed for a gap in its acceptance.
- **A wrong conclusion was corrected where it was written, not where it was convenient.** A PR claimed
  `requirements-server.txt` does not exist and asked for the plan line to be fixed. It exists at the root
  since #123 (blob `bae8fd82`, one commit, no deletion). The correction is a comment on that PR with the
  three pieces of evidence, so the review record no longer teaches the next reader something false.

- **The traceability matrix was reviewed row by row before it goes to review, and it was behind the code.**
  Seventeen elements still read "in progress" though the server had gained their routes; each was checked on
  the real server today and moved to done: batch detection, cancel and retry; every review-canvas element at
  200% zoom, with the stored boxes matching the page after a reload; hard-sample removal; and account
  disable, restore and password reset, with sign-in refused and then accepted accordingly. Two elements SRS
  §5.2 lists but the pages lack had no row at all, which made P-07 read as finished: recent jobs on P-02 and
  version compare and rollback on P-07 (blocked on lane B). The UT column now says which elements a test
  actually runs. The first history entry claimed 108 rows for version 1.0, which had 106; the history now
  records each version from git.
- **`P3-14` done: the result detail page exports its boxes as CSV.** One row per box listed on the page,
  the server's field names as the header plus a Chinese class name and review status, UTF-8 with a byte-order
  mark and CRLF so Excel reads the Chinese. Escaping is a pure function in `web/static/js/csv.js`, and
  `tests/web/test_result_csv.py` writes with it under Node and reads back with Python's `csv` module: a comma, a
  quote, a newline and Chinese all survive. An empty result says so and makes no file; the filename carries the
  frame id and a UTC time, and a demo export is marked `-mock`. Checked on the real server: 4 rows, 4 objects
  from the API, ids in the same order. The last criterion, Chinese class names opening correctly in Excel,
  was checked by opening a real-data export in Excel, so `P3-14` is ticked.
- **`P3-05` in part: the review canvas zooms, and every gesture has a defined answer to every event.** Zoom
  (50% to 400%, buttons, keys, Ctrl + wheel at the pointer) changes the stage's real width inside a scrolling
  viewport, never a CSS transform, so one tested function, `toImageCoords`, converts pointer positions at any
  zoom and scroll. `tests/web/test_review_canvas.py` runs that geometry under Node. Checked in the browser: at 400%
  a dragged box moves exactly with the pointer, a box drawn at 50% matches the dragged rectangle, a box dragged
  off the picture stops at its edge, Esc mid-drag puts the box back, and a press before the picture has loaded
  draws nothing (the first try drew on a 16 px broken-image strip, which is why readiness is now checked).
  Not ticked: two versions and a rollback between them need routes the server does not have (lane B).
- **The task board and the briefs now say the same thing.** `P2-05b` still carried "blocked until the
  weights arrive" a day after the weights were registered and activated, which is exactly how a team loses
  a day waiting for a door that is open. The blocker is cleared in writing, and the checkpoint now has its
  own acceptance: real boxes for the online version, a measured `latency_ms`, the version read from the
  database rather than a path in the code, lazy `torch` imports so the server still serves without the
  training stack, and an error code with a message instead of an empty box list dressed up as a result.
- **`P3-05` and `P3-14` were stated as outcomes nobody could check.** Both now name the work that is
  actually missing: zoom is the one canvas gesture that does not exist, and scaling must move picture and
  boxes together through one tested coordinate function rather than a CSS transform that leaves clicks
  wrong. Export gains the three things that break CSV - comma, quote and newline escaping, an empty result
  that says so instead of downloading an empty file, and a filename that distinguishes two exports.
- **Delegation has a rule in `AGENTS.md` §7, and deliberately no roster.** The rule is the part that holds
  for anyone: split along two axes - the lane says where an agent may write, the task type says how the
  work is done and what finished means - and keep finding separate from fixing, because an agent that
  both audits and repairs has no reason to report what it would rather not touch. **Who the helpers are
  and what they are called is a working detail of one session's setup, not a rule of this repository**, so
  the roster stays out of the file the other members' assistants read. It was written in and then cut
  back out the same morning on the owner's instruction.
- **`P2-05c` checked every `/api/stats/*` figure against the rows `P2-05b` wrote, and the four routes
  the dashboard reads agree with the database.** A batch task on the real weights ran two desk frames
  and two DUO test frames to `done` at progress 100 with `obj_count` 20; rejecting one box through the
  review route moved the reviewed basis to 19 while raw stayed 20, `corrections.rejected` became 1,
  and `quality` and `trend` equalled the frame counts. Each figure was compared with a direct SQL count
  on the same database, and the page reads exactly these four routes (`stats.html` through `api.js`).
  The numbers a person sees are the rows, not a fixture.
- **`P2-02` closes the result loop: one automatic set per frame, and it comes back by `frame_id`.**
  Re-running detection replaces the previous automatic boxes instead of appending a second set — every
  statistic would count a duplicate twice — and keeps the boxes a reviewer drew, which the model
  cannot reproduce. The policy is now stated in `docs/data-model-*.md` §3.5 and pinned by tests:
  detecting twice leaves one set, a hand-drawn box survives the re-run, and
  `GET /api/frames/{frame_id}/objects` returns exactly the rows detection wrote, counts included.
  Checked on the scratch server as well: 20 boxes stored, the query returned the same 20 object ids,
  and a second run left the count at 20 with a new task row.
- **`P2-05b` runs the online weights for real, and the single-frame route no longer answers 501.**
  The model comes from the `model_version` row with `is_online = 1` and is loaded once at start-up; no
  weight path appears in the code. A frame posted through the capture route went through
  `POST /api/detect/frames` end to end: 20 boxes, `model_version` `v8n-E0-exploratory`, a measured
  `latency_ms` of 2816 ms (CPU runtime, a 3840×2160 test image), the rows in `detect_object`, and the
  task row `done` with `obj_count` 20 and the model version that produced it. The boxes equal a
  direct ultralytics run of the same weights on the same image, compared at the precision the columns
  keep — that comparison is now `tests/training/test_detect_real.py`, which skips with a written reason when
  the database, the weights or torch are absent.
- **The latency is measured, not estimated.** The timer covers what the route does with the image:
  handing it to the model, pre-processing, inference and NMS. Contract §8's capture-to-result
  definition describes the live socket, where the capture is part of the same call; here the frame is
  already on disk, and the difference is written where the call is made.
- **Every way the model can fail to run is a stated refusal.** No online row, two online rows, a
  missing weight file, an unreadable file, torch absent and a class order that disagrees with
  `species_dict`: each produces a sentence the operator can act on, and the route answers 501 with it.
  A frame that never came through capture is 404 in the handler (AC-10), and a runtime failure is 500
  with a `failed` task row carrying the reason. Nothing invents a box — including ultralytics' own
  habit of answering a missing image with an empty result, which the detector refuses instead.
- **The server still starts without torch.** The import lives inside the loading function, so a
  machine without the training stack serves every other route and only detection answers with the
  reason. The class order is verified against `species_dict` at load time (data model §3.6), and a
  mismatch refuses to run rather than mislabelling every box.

## 2026-11-10

- **Three documents were audited against the code and thirty-odd claims were false.** The rig documents
  contradicted the firmware in eighteen places - the state diagram still drew `boot -> Offline` after the
  firmware had started booting into `Ready`, `EVT SCREEN` was documented as reporting every screen change
  while the capture timeout emitted only `EVT TIMEOUT`, and the protocol table was missing `CMD RESULT`'s
  score clamp, the `UNKNOWN` reason token and `EVT INVARIANT`. The API contract documented query parameters
  and request fields the routes do not read; the architecture document said "four concerns" above a table
  of five. All fixed against the source, none against another document.
- **One of those was a protocol hole, and the fix went into the firmware rather than the prose.** The
  capture timeout changed the screen to `RETAKE` without emitting `EVT SCREEN`, so "every screen change is
  reported" was false. `serviceCaptureTimeout` now sends `EVT TIMEOUT` and then `EVT SCREEN RETAKE -1`; the
  documents say so. Documenting an exception would have been cheaper and would have made the protocol
  unlearnable - a client could never tell whether a missing `EVT SCREEN` meant "no change" or "this one
  does not report".
- **`CMD SCAN` exists because the boot scan was the only look at the bus.** The turbidity bring-up went
  three rounds of "rescan and see" that each cost a power cycle and a race against the boot window. One
  command that rescans on demand makes a wiring change testable in a second. It is in both firmware
  READMEs, and it is what made the last two hours of diagnostics possible.
- **The turbidity sensor was not found, and the reason is power, not code.** The I2C scan answers nothing
  at any address: the sensor is a 4.5-5.5 V part, the board has no 5 V output (its `5Vin` is an input), and
  the 12 V module on hand needs a supply nobody has. `readTurbidity` returns -1, the firmware shows `-----`
  and sends no `EVT TURBIDITY`, which is the designed behaviour: a plausible wrong number is worse than a
  visible gap. Next step is a USB charger and a spare cable, not a code change.
- **Two code docstrings were lying about the system they describe.** `detect.py` blamed a missing weight
  file for the 501 when a version is registered and online - the missing piece is the detection path
  (P2-05b) - and `system.py` claimed `PATCH /api/params` answers 501 for want of a parameter table, which
  now exists and which the endpoint writes to. The README said the same stale thing in both languages.
- **`models.py` said "the nine tables" above thirteen, and the capture route filed frames flat.** The
  documented layout is `data/frames/<site>/<YYYYMMDD>/<session>/`; the API writer dropped site and session
  and put thousands of frames from different sessions in one folder. Fixed to match the data model.

- **The PC and the board talked to each other for the first time, and the keepalive lifecycle was
  observed on the panel rather than argued from the source.** On one open port: keepalives held `READY`;
  thirteen seconds of silence produced `EVT SCREEN OFFLINE`; the next keepalive raised `EVT SCREEN READY`
  again. Then the real server, with `AV_RIG_PORT=COM5`, opened the port, logged the rig's `READY`, and on
  a button press took `EVT TRIGGER`, failed to find a camera, stayed silent - and five seconds later the
  rig's own `EVT TIMEOUT` arrived. That is the failure path working as designed: no invented score, the
  silence is answered by the firmware's timeout.
- **Opening the serial port resets the board, and that is now written down in both firmware READMEs.**
  DTR and RTS feed the bridge chip's auto-reset circuit, so every program that opens `COM5` restarts the
  sketch. It looks like a fault the first time - the log begins with the ROM banner - and it changes how
  the keepalive has to be tested: on a port held open, not by reconnecting, because the boot and the
  ten-second link timer start together.
- **A hardware feature whose logs are invisible is a hardware feature nobody can debug.** The server's
  own loggers emitted nothing: uvicorn configures `uvicorn.*` and leaves the root alone, and without a
  root handler every `app.rig` INFO line was dropped. `rig: link configured on COM5`, `rig: port open`,
  `rig: screen READY` and the capture failure now appear in the terminal. One `basicConfig` in
  `create_app`, and the difference between "the link is running" and "the link never started" stopped
  being invisible.

- **A filename is as unportable as a path.** The hardware reference listed the three vendor PDFs by
  filename - `esp32-s3-wroom-1.pdf` and two more - and those files are on the lead's disk, not in the
  repository. A reader who cannot open a document gains nothing from knowing what somebody else called it.
  The table now names the kind of document (manufacturer datasheet, module datasheet, sensor manual rev A3)
  and says what each settled; the paragraph says the copies are held by the hardware lead.
- **`firmware/README.md` has a Chinese counterpart** (`firmware/README-zh.md`), and the pairing is
  enforced: `check_bilingual.py` used to know only about `docs/*-en/zh` and the root README, so a second
  README could drift unpaired forever. It now pairs the firmware one too - and said `MISSING` on the first
  run, because the file it demands did not exist yet. A check that fails before the work is written is the
  only kind worth adding after it.

- **The hardware reference described a folder that exists on one machine only.** It said the three vendor
  PDFs are kept "in the submission folder's `datasheets/` directory", which is a location on the lead's
  disk and meaningless to anyone reading the public repository. It now says the documents are not in the
  repository, why they cannot be, and that the hardware lead provides copies on request - no folder, no
  drive, no machine.
- **`check_paths.py` cannot catch that class of defect, and now that is known rather than assumed.** The
  check matches path *syntax* - a drive letter, a UNC share, a home directory - and `datasheets/` has
  none: character for character it is a relative reference, indistinguishable from `docs/`. The defect is
  reachability, not syntax, so no regex finds it; a reviewer has to ask whether the name resolves inside
  the repository. The older dated entry above still describes the folder, and stays: `PROGRESS.md` is
  append-only, so the correction is this sentence, not an edit to history.
- **`P2-17` is finished rather than merely working.** The two unused helpers in `link.py` are gone; the
  wiring now has an end-to-end test (settings -> link -> trigger -> keepalive -> `CMD RESULT`) instead of
  three modules tested in isolation; and `scripts/probes/probe_rig_link.py` is the bench tool an operator runs
  first, in the shape of `test_exposure.py` and `test_rig.py` - it prints every line the board says, pings
  every two seconds, and exits 0 only on a real `EVT PONG`.
- **The wiring test found a setting that lied.** Every field in `config.py` carries an explicit
  `validation_alias`, and with `extra="ignore"` a constructor call by field name - `Settings(rig_port=...)`
  - was accepted and then discarded, leaving the default. The link would silently never start for anyone
  who built settings that way. `populate_by_name=True` makes the name mean what it says; the test that
  caught it stays as the regression.
- **A leftover I created is now cleaned.** Five `pytest-cache-files-*` directories had been left in the
  project root by earlier runs under a sandbox that then refused to read them, and they made
  `ruff format --check .` crash rather than report. Removed, and the check passes again.

- **Hard samples: the quality badge no longer sits on top of the source badge.** The thumbnail rule put
  every badge inside a card in the top-right corner, so the quality badge in the meta line landed on the
  source badge. The rule now applies only to a badge placed directly on the card; the image browser, whose
  quality badge is meant for the corner, is unchanged. Figure 8 of the traceability matrix is recaptured.
- **`P2-18` done: one page, one name.** The menu, every page title and heading, and the traceability matrix
  now use the SRS §5.2 names, and `tests/web/test_page_names.py` compares the four lists page by page (shown
  failing on five planted mismatches, then passing). `frames.html` and `frame.html` became
  `image-browser.html` and `result-detail.html`, and a test refuses template names one character apart. The
  `P-xx` eyebrow left the page headers; the shell now finds the current page by its menu link. The copy
  review's three open items are closed: the group names and statistics subtitles applied, the current-model
  label applied, and the "today" prefix rejected because two of those cards are not daily figures against the
  real server.
- **The rig link now has its PC half (P2-17), written from a state matrix rather than from intuition.**
  `server/app/rig/` holds the protocol grammar as pure functions, a link that owns the port
  (DOWN / OPENING / OPEN / STOPPING against start, opened, open failed, read failed, write failed stop,
  keepalive tick and line in), and a service that answers a trigger with the same quality gate the rest
  of the product uses. The matrix is §9 of `docs/rig-state-machine-en/zh.md`.
- **The matrix paid for itself on the first run.** The initial link set the *global* stop event when a
  write failed, which ended the reader thread for good: one unlucky write and the rig link never came
  back. The test that caught it is `test_a_failed_write_takes_the_link_down_and_it_recovers`, and the
  fix was to give each connection its own event instead of borrowing the shutdown one.
- **A failed capture sends nothing at all.** No invented score, no error message the rig would have to
  learn - the firmware's five-second timeout turns the silence into `RETAKE / NO REPLY`, which is what
  actually happened. The two halves agree about the verdict because they run the same scoring code.
- **Port, baud and keepalive are settings** (`AV_RIG_PORT`, `AV_RIG_BAUD`, `AV_RIG_KEEPALIVE_SECONDS`),
  and an empty port means no link: a developer's machine, CI and every machine that is not at the rig run
  without a board and are not in a degraded state. `pyserial` is installed by `requirements-server.txt`.
- **The state-matrix rule is now a working principle** (`AGENTS.md` §4, principle 8): hardware behaviour is specified
  as the product of its states and events before it is coded, because the pairs nobody writes down are
  where the demo fails.

- **A decision stopped being true, so it was replaced rather than left standing.** ADR 0007 said `pytest`
  stays CI-only until its dependencies install on every workstation without torch. `requirements-server.txt`
  now pins the server and the tests - pytest, httpx, no torch - so the condition is met, and the local
  `pytest -q` that `AGENTS.md`, the pull-request template and the README already demand is now a recorded
  decision instead of a habit running ahead of one. The record is superseded by ADR 0011 rather than
  rewritten in place: a suite that only runs in CI is a suite people push past. Cost: one record, two
  table rows and two index lines; the check set and CI keep their roles.
- **A documentation audit against the code found thirty-five claims that were not true, and fifteen of
  them are fixed.** The pattern was the same in every case: a number or a name written once in a document
  and never compared to the thing it described. Two examples worth naming: the stack table promised
  ECharts while `web/static/vendor/` holds only Bootstrap and `charts.js` draws its own SVG; the SRS
  promised a WebSocket endpoint that no router implements. Both are now what the code is, and the plans
  are marked as plans.
- **The layer diagram described a structure that does not exist.** It drew `api/ -> services/ -> repo/`,
  and the code has `routers/` and a flat `app/` with no services or repo packages at all. The diagram now
  shows the real shape and states which part is the target; a diagram of an intended layer that is drawn
  as if it were present makes the reader distrust every other diagram in the document.
- **Four numbers were corrected by asking the file rather than the memory.** The bill of materials had
  nine items and ¥377.42 in its header while its own table summed to eleven and ¥388.32 - and the honest
  repair was not to change one number but to say **when** each item joined the list, because the 11-05
  order really was nine items and the resistors and button came later. Frames are stored under a
  `<site>/<YYYYMMDD>/` level the data model never mentioned. The retention default was 90 days in one
  document, 7 in another and 30 in the code; it is 30 everywhere now.
- **Seven documents outside my lane were left alone and recorded instead.** The API contract documents
  `from=`/`to=` for a route that reads `start`/`end` - a filter written from the contract silently returns
  unfiltered data - and the test plan names a script and a fixture directory that do not exist. That is
  `P2-19`, for the two lanes that own those files: fixing another lane's document inside this diff is the
  habit the handover forbids, and it is also how a reviewable change becomes unreviewable.
- **Correction to the 11-10 entry above**: the state machine lists **nine** events, not ten; the ten was
  the product of five screens and two link states.

- **The repository could not be run from a clean clone, and the README described a workflow that did not
  work.** An audit against the code found four blockers: the FastAPI app mounted routers only, so the
  pages and the API were on different ports and every call from a page answered "interface not found";
  `init_db` seeded species and no account, so a correct database still could not be logged into; the
  SQLite path was relative to the process working directory, so `init_db` from the root and `uvicorn`
  from `server/` built two databases and the health check passed on the empty one; and `requirements.txt`
  pulls torch through `ultralytics` plus a second OpenCV build, which is why CI had silently installed a
  hand-picked list instead.
- **All four are fixed in code, not in prose.** `web/` is mounted on the app with `/` redirecting to the
  sign-in page; `init_db` creates the first account and prints its password once; `app.db.resolve_dsn`
  anchors relative SQLite paths to the repository root; `requirements-server.txt` is the server and test
  set on its own. Four tests in `tests/web/test_pages_served.py` hold the single origin down.
- **The README is now a walkthrough that was executed, not written from memory** - environment,
  install, database, one start command, three URLs, the test command, and a table of the five failures
  someone actually hits. The configuration section of the architecture document had three wrong variable
  names and one that does not exist, and now matches `config.py`.
- **`check_paths.py` was scanning the root and `docs/` only**, which is how `firmware/README.md` could
  keep a path to a folder outside the repository: the subdirectory READMEs were never read. It now walks
  every Markdown file in the repository, proved by planting a path and watching it fail.

- **One page had three names, and the English had two.** The menu said `Capture control`, SRS §5.2 said
  `Capture control page`, and nine of the thirteen English names disagreed between the SRS and the
  traceability matrix (`Frame browser` against `Image browser`, `Detection tasks` against `Detection
  jobs`, `Administration` against `System administration`). The Chinese scheme was mixed too: object plus
  noun beside noun plus verb, `workbench` used both as a page type and as a modifier, and one name with a
  conjunction in it.
- **SRS V1.11 fixes the scheme**: object plus action, four characters where the language allows, no page
  suffix, no conjunction. The §5.2 table and `docs/traceability-en/zh.md` now carry the new names - 146
  replacements across the two matrices - and §5.2 is the authority the interface has to match.
- **The features keep their own names.** `FR-M4-01` is still the review bench, `/api/hard-samples` is
  still the hard-sample route, and the dataset-export feature is still that: renaming a page is not
  renaming a requirement, a route or a table. Only the four lists that name *pages* move together.
- **The task now asks for the test, not the rename.** Four hand-maintained lists - menu labels, page
  titles, SRS §5.2, the traceability matrix - kept equal by a check are the only reason this stays fixed;
  the rename alone would drift again by Friday.

- **The design pass is now a task with a definition, not an intention.** `P2-18` collects the three things
  that have been waiting for it: the SRS §5.1 palette requirement ("deep-sea blue and teal, never the
  clinical blue-white of a medical console"), the nine copy findings in `docs/copy-review-en/zh.md`, and
  the `P-xx` eyebrow that twelve page headers still carry because it was once the only anchor from a
  screen to SRS §5.2 - an anchor the traceability matrix now provides properly.
- **The measure of "beautified" is a test, not an opinion.** The palette already lives only in
  `tokens.css` (the single hardcoded colour outside it is one line in `app.css`), so a check in the shape
  of `test_api_js.py` makes the rule enforceable: a hex value in a template fails the build. Pages also
  get a screenshot each in `docs/images/ui/`, so the next design argument is a comparison.

- **The boot screen was the last argument: `READY`, not `OFFLINE`.** A panel that announces itself dead
  before anything has had a chance to speak reads as a fault, and the ten-second grace is far longer than
  a connected PC needs to send its first keepalive. So the rig boots `READY` on an optimistic `Alive`, and
  a rig on a bench with no PC software goes `OFFLINE` ten seconds later - which is correct, because there
  is nobody there. The invariant is unchanged: `OFFLINE` if and only if the link is gone, and boot is
  `READY` on a live link.
- **The link model was wrong twice before it was right, and the Cartesian product is what exposed it.**
  First the rig declared itself `OFFLINE` ten seconds after every power-up, because a watchdog on
  incoming commands measures the absence of a PC nobody had promised. Then the fix - a third
  "never connected yet" state - was argued down in one sentence: the PC sends a keepalive every two
  seconds, so `OFFLINE` plus a keepalive *is* `READY`, and the window between power-up and the first
  message is honestly `OFFLINE`. Two link states, booting on the second one.
- **The product of screens and link states turned a rule into a machine-checked invariant.** Five
  screens times two link states is ten combinations; five of them must never exist, and all five are
  excluded by one sentence: `OFFLINE` if and only if the link is gone, everything else needs a live PC.
  `rig::invariantHolds` encodes it and the main loop checks it every pass, reporting `EVT INVARIANT` if
  it is ever broken. It has not fired.
- **The product also found dead code.** The button handler carried a branch for "pressed while the PC is
  gone -> show OFFLINE", which by the invariant was unreachable: the screen was already `OFFLINE`.
  Deleted, along with the third link state that had made the earlier fix look necessary.

- **OFFLINE was measuring the wrong thing.** The rig declared the PC gone after ten seconds of silence,
  but silence is what a healthy idle system produces: nothing needs to be said between a capture and the
  next button press. The link has no carrier signal - the rig talks UART through a bridge chip and cannot
  see the cable - so liveness has to be a protocol matter: **the PC now owes a `CMD PING` every two
  seconds**, and ten seconds of silence is five missed keepalives, which does mean a real disconnection.
  The obligation is written into `firmware/README.md` and rule 6 of the state machine.
- **Writing that rule exposed a task nobody owned.** The architecture draws `MCU -. serial .-> CAP`, and
  no task in `PLAN.md` implemented the PC half of it: opening the port, keeping it alive, turning a
  trigger into a capture, answering with a verdict, and logging the rig's own events. That is now `P2-17`,
  in the capture lane.

- **The rig's state machine was written out as a five-by-ten table, and every cell now has an answer.**
  `docs/rig-state-machine-en/zh.md` lists five states against ten events, with the resulting state and
  the code that enforces it. The table found six things the firmware did not handle.
- **Six rules, each from a way the rig would have failed a demo.** A capture in flight ignores the button
  (a second press used to become a second frame); a verdict is accepted only while a capture is in flight
  and otherwise dropped **and reported** as `EVT STRAY RESULT`; a capture with no verdict after five
  seconds becomes a retake with `NO REPLY` and no score (the spinner used to turn forever); a keepalive
  `PING` refreshes the link without touching the screen; losing the PC overrides everything but
  recovering from it only resets `OFFLINE` (a recovered link used to wipe a verdict off the panel); and
  every transition is reported, because before that a wiring fault and a logic fault looked identical
  from the serial port.
- **All of it was verified on the board**, not in the code: two presses produced one `EVT TRIGGER`, a
  press during a verdict started the next capture, the timeout fired exactly 5000 ms after the trigger
  (`EVT TRIGGER 5280` → `EVT TIMEOUT 10280`), a verdict in the wrong state produced `EVT STRAY RESULT`,
  and a keepalive left the PASS screen alone.
- **The floating button wire was itself a finding.** Presses the operator never made showed up as
  `EVT TRIGGER`; a 20 cm jumper hanging off an input is an antenna. The test sequence had to be redesigned
  around it, and the lesson belongs to the assembly: the real switch connects the pin to ground, so it
  does not float.

- **The panel design was rebuilt against the hardware, and the first version lost four arguments to it.**
  Shape now carries the verdict - a filled banner for PASS, an outline for RETAKE - because at 128x64 the
  words alone were the only difference. The retake reason moved from a second line in the banner (one
  pixel of clearance, which read as a smudge) to the caption slot above the score. The labels went to
  bold 7x13 so they read as captions: measured on the panel, the score font's ascent 19 and the label's
  ascent 9 then put both on the same centre line at 21.5. The footer settled on a single six-pixel
  gutter in both columns, with the value left-aligned after it - right-aligning left a two-pixel gap after
  a five-digit reading and a wide one after a three-digit reading, two gaps in one row.
- **The trend mark is gone, and it was a design defect rather than a taste problem.** The triangle was
  chosen by an absolute threshold of two counts on a reading that spans 700-16000: two counts is noise,
  so the mark flickered between rising, falling and steady. At five digits it also overlapped `FRAMES`.
  The field and its computation were removed with the drawing, because a feature that lies is worse than
  no feature.
- **Every state was exercised on the panel, and the walk found two real bugs.** `protocol::poll` returns
  whether a command arrived, and the caller discarded it, so the link timer only ever started at boot
  and the rig declared OFFLINE ten seconds later however much it was talking to the PC. And the screen
  state became observable at all only after adding `EVT SCREEN <name> <score>` - before that, a wiring
  question and a logic question looked identical from the serial port.
- **A temporary `CMD TURB` command injected readings for the demo and was removed before the commit.**
  A rig that accepts invented sensor values is exactly what this project must not ship.

- **The rig's electrical half started, and the first module works.** The OLED was wired directly to the
  ESP32 - `3V3`, `GND`, `GPIO8`, `GPIO9` - because it is a 3.3 V part and needs no level shifter. The
  boot scan reports `EVT I2C 3C`, the splash draws, and `CMD PING` answers `EVT PONG`: the I2C bus, the
  display and the PC-to-board command path are all confirmed at once, with a serial port and no button.
- **The five screens were driven from the serial port**, which is what makes a buttonless bring-up
  possible: `CMD RESULT` with PASS, and with LOWLIGHT, COLORCAST and UNKNOWN reasons, plus `OFFLINE`
  by staying silent past the ten-second timeout. The LED pulses could not be observed - the 330 ohm
  resistors had not arrived - so the two LEDs remain unverified while the logic behind them is not.
- **The board has two USB connectors, and they do different things.** The sketch writes to UART0, which
  reaches the PC only through the CH343 bridge on the `UART`-marked connector; the `USB`-marked one
  exposes the S3's native USB and shows ROM boot messages only. Plugged into the wrong one, a working
  board looks mute.

- **The datasheets arrived and one of them changed the wiring.** The ME2100A-IIC manual (rev A3,
  2025-02-27) states 4.5-5.5 V, and its revision history shows A3 *removed* the 3.3 V specification
  that earlier revisions carried. The interface tolerates up to 5.5 V; the ESP32 does not. **The level
  shifter is now required**, where the assembly plan had called it skippable, and the part is already on
  the procurement list.
- **Two guesses were settled and one was not.** The address `0x49` and the two-byte width are confirmed;
  the turquoise channel reads high in clear water and low in turbid water, as the code assumed. What the
  manual never states is **which register holds the measurement** — it documents the read transaction but
  omits the register map — so `readTurbidity()`'s bare read remains unverified in that one respect, and
  the README says how to settle it by measurement.
- **The datasheets are kept outside the repository on purpose.** The turbidity manual forbids disclosure
  to third parties without written consent, and the repository is public. The facts are recorded in
  `firmware/README.md`; the PDFs live in the submission folder beside a note explaining why.
- **The board's blinking was the vendor's RGB demo**, and the `SHA-256 comparison failed` warning it
  printed disappeared with the first real firmware write.

- **The board arrived and the first firmware assumption was wrong.** `ARDUINO_USB_CDC_ON_BOOT=1` sent
  `Serial` to the S3's native USB port, so the CH343 UART bridge showed ROM boot messages and nothing
  from the sketch: a board that looks dead while it is running fine. Measured, then set to 0 — the
  sketch now talks on UART0, one cable flashes and monitors, and no BOOT button is involved.
  `EVT HELLO 1.1` arrives, and the factory image's `SHA-256 comparison failed` warning disappeared with
  the first write of a real firmware.
- **The I2C bus is now reported at boot.** `setup()` scans addresses 1-126 and prints one
  `EVT I2C <addr>` line per device that answers, so an unplugged display or sensor is visible in the
  serial log rather than only as a blank screen. With nothing wired it correctly reports nothing.
- **The blinking the board arrived with was a factory RGB demo**, not a fault: `RGB Demo / 50%R /
  50%G / 50%B` on the serial port.

- **`P2-04` done: the review loop persists delete, add and relabel with one submit.** Every edit is
  local until the reviewer submits the whole set (the server's contract), delete asks first, and after
  the submit the page reloads the boxes from the server: new boxes get their ids there, rejected boxes
  stay out of the working set, and the count is the server's `object_count`. Checked on the real server
  with boxes seeded into a scratch database (detection had not written boxes yet): one delete,
  one drawn box and one relabel submitted with the count going from 3 to 3; the stored rows match the page, and the page
  shows the same rows after a reload.
- **`P2-16` done: `live.js` follows contract §7.** The token now travels as the first `auth` message and never in
  the URL; the client waits for `auth_ok` before sending `start`; a 4401 close sends the user to sign in,
  and a 4408 close is reported as a stall. `tests/api/test_live_socket.py` fails when the client uses a message
  type or a field §7 does not define (checked by planting a mismatch). Checked against a scratch socket
  server that speaks §7: auth then start, boxes drawn, and a refused token returns to sign-in.
  `/ws/capture` is still not on `main`, so P2-08 stays open.
- **`P2-03` done: the capture and review pages hold no mock data.** Neither page imports the mock; the only
  route to it is the explicit `?mock=1` switch, which stays. Capture reads sessions and frames from the API and
  shows the empty state when there are none; review reads the newest frame (or the one named) and submits to the
  real route (`P2-04`). Checked against the real server: sessions and posted frames render, the review page
  loads boxes and submits. The capture page's live boxes still depend on `/ws/capture` (`P2-08`).
- **`P3-02` in part: the species chart follows the counting basis, and its caption follows with it.** The
  chart reads `/api/stats/species?basis=…`, and the caption names the basis; the other three charts say they do
  not depend on it. Checked on the real server: reviewed gives 6 boxes and raw gives 8, both matching the API.
  Not ticked: the route has no site dimension, so the "empty site" criterion cannot be met, and the quality chart
  needs per-day figures the server does not return. `P3-14` (CSV) is blocked on lane B; see the PR description.

- **The rig's three numbers became a script, so the tank can be judged without an opinion.**
  `scripts/probes/probe_rig.py` measures lighting uniformity, the width of a 5 cm target at 640 px, and the
  brightness drift between the first and last frame of a run; `server/app/vision/rig.py` holds the
  measurement and `tests/rig/test_rig_measure.py` covers it on generated frames. Ten tests, all of which
  state a number from the procurement document rather than a shape of code.
- **The first version passed a desk photo as a good rig.** It reported a 346 px target by finding the
  bright window, and its 60th-percentile threshold swallowed the whole frame once the target occupied
  only a few percent of it. Otsu's threshold plus a fill-ratio and an upper width bound fixed both:
  the desk photo now reports 0 px, and a 318 px square at 1080p is measured as exactly 106 px at 640 —
  the number it should be. A check that can be fooled by the scene is worse than no check.

- **`P3-15` partly done: thresholds are viewable and editable on P-12, unknown codes are refused, and the
  page says the truth about scope.** The batch route takes its own `conf_thr` (default 0.50) and never reads
  the species dictionary, so a saved threshold does not change detection yet. The caption says so; the
  task stays open until the route reads the dictionary (lane B). Checked on the real server: 0.55 saved
  and kept after a reload; 1.2 refused in the browser; an unknown code in the scratch database shown as
  a refusal, not a row.

- **The contract settled, so the client owes it two changes (§7).** The socket used to carry the token
  in the query string because nothing better had been decided; §7 now requires it as the first `auth`
  message and adds `auth_ok`, `4401` and `4408`. `P2-16` is the new task: move the client onto the
  agreed protocol and add the test that fails when the two drift, mirroring `tests/api/test_api_js.py` for
  the REST surface.
- **The camera now produces real frames**, which changes what the backend lane can test: detection no
  longer has to wait for synthetic images, and a capture session from this morning is on disk at 1080p.

- **One footer cost an afternoon of history rewriting.** The squash-merged `P2-15` commit carried
  `Co-authored-by: Claude Code`, which GitHub counts as a second contributor. It happened because a
  squash merge copies the single local commit's message onto `main` verbatim, so a line written on
  someone's machine becomes permanent history.
- **The suggested repair would have damaged a different commit.** By the time it was proposed, two more
  commits had merged on top; `git commit --amend` rewrites only the tip, so it would have replaced the
  message of the camera work and left the offending commit untouched. The repair has to be a rebase of
  the three affected commits.
- **`main` was rewritten to `c279872`**, message-only: `90ad154` → `83850dd`, `d0b68af` → `f5c77c5`,
  `eef7a82` → `c279872`. The tree before and after is identical (`9a2ba2e`), which is the check that
  proves only the message moved; a copy of the old branch is kept as `backup/pre-trailer-rewrite` until
  the team has reset.
- **The gate was proved in CI, not just locally.** A throwaway branch carried one empty commit whose
  message ended with the forbidden footer. Pull request #100: the `check` job failed, `mergeable_state`
  read `blocked`, and the branch changed no files — so lint and format could not be the cause. The same
  command on the same commit reproduces the refusal locally. That also confirmed branch protection is
  back: a failing required check stops the merge, which is the state that had to hold after the rewrite.
- **The rule now lives where it can be enforced.** `CONTRIBUTING.md` §2 forbids attribution footers,
  `scripts/checks/check_commit_messages.py` fails on one, CI runs it on every pull request, and `AGENTS.md` §6
  lists it. The check was proved to fail against the old commit and pass against the rewritten history
  before being trusted.

- **The camera arrived and the device half of `P1-03` is closed.** `scripts/probes/probe_exposure.py --index 1`
  exits 0 on the real unit: 1080p, exposure controllable and lockable to a 0.5 % frame-to-frame spread,
  5 fps. Twenty frames went through the pipeline, which closed by confirming on disk that the file,
  the quality score and the frame id all agree.
- **Four defects were found by using it, not by reading the code.** The capture CLI had no way to set
  exposure at all, though manual exposure is an SRS requirement; gain was read and never fixed, though
  the SRS says "shutter and gain fixed"; the lock measured the sensor settling and reported a 224 %
  drift on a locked exposure; and forcing manual white balance turned every frame green (cast score 0
  against 83 for automatic) because this driver echoes the temperature back without acting on it.
- **The unit has one broken mode and one hard ceiling.** 720p stalls at 1 fps; 1080p runs at 5 fps,
  which is the USB 2.0 bandwidth for uncompressed video; 640×480 gives 30 fps. MJPEG is ignored. The
  rig captures stills, so 1080p at 5 fps is enough — but nothing may use 720p.
- **Image quality has not passed, and should not have.** With a good exposure the frames score 49–50:
  brightness 72, cast 83–86, **sharpness 21** — a desk with no tank, no fill light and no target has
  nothing sharp in it. The gate is right to reject them; `P1-06`'s rig numbers wait for assembly.

- **Correction: the dataset was never missing.** The entry above says the prerequisite for `P2-06` was
  not on this machine. True, and irrelevant — it is on the training machine, as the owner of that lane
  pointed out within the hour: 6671 + 1111 raw images and a 5671 / 1000 / 1111 split, both present.
  Checking one machine and reporting its absence as a blocker for someone else's work is how a
  scheduling problem gets invented.
- **The training split is 85:15, and the `7:2:1` in that task was wrong.** Two different splits share
  the word "split": the training split, where `docs/quality/test-plan-en.md` §2 asks for 10–15 % validation and a
  frozen test set of 500+, and the dataset-export feature (FR-M4-04), where 7:2:1 is the ratio the
  application writes at run time. The task copied the second onto the first. The existing 5671 / 1000 /
  1111 is therefore correct as it stands; what it lacks is a seed and a manifest, not a new ratio.
- **The path rule was enforced where it could be checked, and forgotten where it travels furthest.**
  `check_paths.py` reads the repository's documents; it cannot see a task brief handed to someone to
  forward. A brief went out carrying a path from this machine, and it had to be pointed out twice.
  `AGENTS.md` §6 now says the rule is wider than the check's reach.
- **`P1-02` could not have been closed as written.** Its "done when" required every P0 route to return
  real data, and one of them — `POST /api/compare/frames/{id}` — needs two registered model versions
  loaded at once, which cannot exist before P4. The task would have stayed open for another month for a
  reason that has nothing to do with the work in it. `compare` is now `P4-10`; `P1-02` closes on the two
  detection routes and the reviewed statistics, which is `P2-05`.
- **What keeps `P1-02` open is exactly two routes**, both waiting on weights: `POST /api/detect/frames`
  (FR-M3-01) and `POST /api/detect/batches` (FR-M3-02).
- **The backend lane has produced nothing since 11-08, and part of that is a scheduling fault of mine.**
  `P2-05` and `P2-06` were assigned as parallel tasks, but detection needs weights and weights come from
  the baseline — they are strictly sequential. Worse, the prerequisite is not on this machine:
  `scripts/data/prepare_dataset.py` reads `data/raw/DUO/DUO`, and `data/` does not exist here. A task whose
  first step is impossible should say so on the first day.
- **Both tasks are now checkpoints rather than black boxes.** `P2-05` is 05a (queue consumer on
  synthetic rows, unblocked), 05b (detection, waiting on weights) and 05c (statistics verified). `P2-06`
  is 06a (split), 06b (baseline), 06c (weights). Three merges each, so progress is visible without
  asking.
- **`P2-15` added: the three contract §7 questions**, which block the frontend's live capture page and
  cost a paragraph to answer. They are cheap work sitting in front of expensive work.
- **The frontend lane delivered five of six tasks, and left the sixth open on purpose.** `P2-09`,
  `P2-10`, `P2-11`, `P2-12` and `P2-14` are ticked and verified here; `P2-08` is built but not ticked,
  because the server has no `/ws/capture`, nothing posts frames to the API, and detection still returns
  501 — a live detection cannot be shown, so it is not called done. That judgement is the review's most
  useful result: the box was left open rather than closed on faith.
- **Both of the new tests were shown to fail before being trusted.** Renaming a route in `api.js` turns
  `test_every_exported_function_maps_to_a_contract_route` red; adding the word "provisional" back turns
  the other one red. A test that has never failed is a decoration.
- **The traceability matrix is real work, not a table.** 106 rows per language, one row per UI control,
  13 annotated screenshots with numbered callouts, every cited requirement id checked against SRS
  Table 3-1, and a status column that admits 27 elements are in progress and 4 are not started.
- **Three contract gaps came back from the frontend, and are now in the backend lane's list**: a binary
  frame carries no `frame_id` for §8's correlation, `detect` carries no quality score for the ring, and
  the socket's authentication is unspecified — the client currently puts the token in the query string,
  which leaks it into logs and referrers.
- **`P2-15` answered those three questions before the route exists.** The socket authenticates with a
  first `auth` message, never a query-string token; each binary JPEG follows a `frame` message that
  carries `frame_id`, `captured_at` and `quality`; and results correlate to frames by `frame_id`, not
  by order. This unblocks `P2-08`: `web/static/js/live.js` still sends the token in the query string
  and must move to first-message authentication. The `/ws/capture` route itself does not exist yet.
- **`P2-07` closed the payload-shape gap on every P0 route.** The skeleton test covered the envelope,
  the guards and the 501s; it did not check what each route actually returns. A new section now
  asserts status, `code`, and the documented fields and types for all 21 P0 routes, seeding tasks,
  boxes, models, experiments and species through the SQLite fixture. The failing reference was
  demonstrated once: removing `task_code` from `serializers.task` turns the batch-task test red.
- **`P2-05a` gave the queue a consumer.** `server/app/worker.py` claims a queued `detect_task`, walks
  the frames that have no detection rows, advances `progress` per frame, and stops when the row is
  cancelled. A failure writes its reason; retry deletes the partial result and runs the same frames
  again; rows left running by a crash are requeued at start-up. The detector is injected: P2-05a
  passes none, so a task fails with "model weights are not registered" instead of inventing boxes;
  P2-05b supplies the real one. The app starts a `max_concurrency` pool in its lifespan; tests disable
  it.
- **`P2-06a` put the split under a seed and the test set under a manifest.** `prepare_dataset.py` now
  takes `--seed` (42) and `--manifest`; the split test uses the real group sizes (6455 singles, 106
  pairs, one four) and asserts 5671 / 1000, same seed same split, and 7782 total. `tests/fixtures/test-manifest.txt`
  is committed with 1111 `filename md5` lines, generated from the frozen official test set; the
  images stay out of git. The split already on disk was not regenerated — the lead confirmed it is
  correct; the seed governs a fresh run.
- **`P2-06b` ran the exploratory baseline end to end.** A separate `aquavision-train` environment
  (torch 2.12.1+cu126, ultralytics 8.4.202) trained YOLOv8n on 1800 train / 200 val for 30 epochs
  (seed 42, batch 16, 640). On the frozen 1111-image test set: mAP@0.5 **0.770**, mAP@0.5:0.95
  **0.561**, mean recall **0.692**, 499 fps, 3.14 M parameters; `train_experiment` row 1 has every
  metric column filled. mAP@0.5 clears the 0.75 target; mean recall does not (0.692 vs 0.75) —
  the class imbalance (sea urchin is about 24x scallop) and the 1800-image subset are the first
  hypotheses. The official E0–E4 stay at P4. The run was interrupted at epoch 20 and resumed from
  `last.pt`; the final row is a continuous 30-epoch run with a dataloader restart.
- **`P2-06c` registered and activated the baseline weights.** `scripts/maintenance/register_model.py` turned
  `metrics.json` into `model_version` row 1 (`v8n-E0-exploratory`, mAP@0.5 0.7703, mAP@0.5:0.95
  0.5614, recall 0.6919, 499 fps, 3.14 M parameters) and made it the only online row. The app loaded
  it at start-up from `runs/detect/data/models/baseline-e0/weights/best.pt`; a captured frame went
  through `POST /api/detect/frames`, returned the model version, and its `detect_task` points at
  model 1. A manual run of the same weights on the same stored image matched the API boxes. The
  camera's A3 1080p frames were not on this machine (`data/frames/A3/20261110` is absent and camera
  index 1 is unavailable), so the proof used the laptop camera; the real A3 frame acceptance stays
  with P2-05b. The CPU runtime's first inference took 6.6 s; the 499 fps figure is the training GPU.

## 2026-11-09

- **Nine tasks assigned for P2, split by lane, each with a criterion a stranger can run.** Backend and
  model: finish `P1-02` (detection, the queue consumer, reviewed statistics), prepare the DUO split and
  run one exploratory baseline, and add contract tests for every P0 route. Interface: `api.js` stops
  claiming routes are provisional, sign-in calls the real endpoint, every page renders loading, empty
  and failure, the capture page streams real frames, and the dataset export page loses its mocks.
- **The baseline moved out of `P4` into `P2-06`, deliberately.** Training is wall-clock work with
  iteration in it; leaving all of it in the final phase means discovering model problems with no time
  left to answer them. The phase boundary is stated in the task so the official E0–E4 runs at `P4`
  are not mistaken for the same work done twice.
- **P3 and P4 were too coarse to start on, and one number in them was stale.** Six P3 tasks covered 29
  requirements — a whole module per task, which cannot be a pull request — and P4 asked for "nine
  metrics" while SRS Table 6-1 has seven since V1.3 deleted two. Both phases were rewritten so a task is
  one PR-sized slice that names the acceptance items it closes.
- **Writing the acceptance ids down exposed three capabilities that had no task at all**: scheduled
  capture (AC-06), CSV export of results (AC-14) and the species dictionary editor (AC-26). None of
  them was in the plan in any form, and the first two do not exist in the code either.
- **All 36 acceptance items are now claimed by exactly one task.** That is what makes the P3 gate
  ("every item traceable to the task that closed it") a check rather than a wish — and it is verified by
  reading `PLAN.md`, not by memory.
- **A traceability matrix joins the frontend lane (`P2-14`).** The course wants one built from the SRS
  and the UI prototype, covering every screen. The template it follows is five sheets — cover, change
  history, matrix, and one annotated screenshot per screen — and its unit is **one UI element per row**,
  not one screen per row: a title, an input, a button, each described by how it looks and what it does,
  and each pointing at a numbered callout on the picture. The template workbook was read for its
  structure and then deleted; the structure is recorded in `docs/delivery/handover-en.md` §3.6 so it does not
  have to be found again.
- **`docs/delivery/handover-en.md` was rewritten as the acceptance list rather than a note.** It opens by naming
  what already exists — the cheapest mistake on a Monday is rebuilding a skeleton that is already
  there — and every remaining item is paired with the check that settles it.
- **`P2-10` done: `api.js` no longer calls any route provisional.** All 37 exported functions map to a
  route in `api-contract` §6, and `tests/api/test_api_js.py` now fails if the word returns or a function
  names a route the contract lacks. Five contract routes have no browser caller yet (`auth/login`,
  `auth/me`, `tasks/{id}`, `detect/frames`, `compare/frames`); none was invented to fill the gap.
- **The mock is older than the contract and it shows.** Its field names for tasks, datasets, reports and
  the review reply differ from the server's serializers, and the frames page sends `session_id`,
  `verdict`, `from`, `to` where the server reads `session`, `quality`, `start`, `end`. The comments now
  say so instead of calling the routes provisional; the fields get aligned page by page under `P2-12`.
- **`P2-11` done: sign-in calls `POST /api/auth/login`.** The token and user are stored, every request
  carries the bearer header, a refusal shows the server's own sentence (attempts left, then the
  lockout and its remaining seconds), and a 401 anywhere except the login call clears the session and
  returns to the form with the page to come back to. The captcha field is gone: the endpoint never
  took one, and a field nothing checks is decoration. FR-M1-01 still asks for a captcha.
- **The mock became opt-in per tab.** `?mock=1` runs a tab on the mock, `?mock=0` leaves it; without
  the flag every page talks to the real API. A hard-coded switch could not serve both the demo laptop
  and the integrated system.
- **Two gaps found while testing against the real server, both lane B.** The FastAPI app does not
  serve `web/`, so the pages and the API share no origin without a separate mount or proxy; and
  nothing creates the first account — `init_db` seeds species only. Testing used a scratch runner that
  mounts `web/` and adds a test account; neither is committed.
- **`P2-12` part 1: loading, empty and failure on the task, frame and hard-sample pages.** One helper,
  `loadInto`, draws all three; after five seconds the loading line says the server is slow, so a slow
  answer never reads as an empty one, and a failure says why and offers a retry. Each page and its mock
  route now use the server's shape — status words, progress as a percentage, the server's filter names
  and source codes — so real rows render instead of `NaN`.
- **Three more contract questions surfaced, all lane B:** `POST /detect/batches` takes a frame count,
  not the selected frames; `GET /tasks` and `GET /hard-samples` have no keyword filter, which SRS §5.1
  asks of every list page; and no route serves a frame's picture, so real thumbnails stay placeholders.
- **For lane A: the quality score rejects underwater colour.** Two DUO frames posted to the real
  server scored 40 and 31 with colour cast 0 — blue-green water reads as a colour defect, so as tuned
  the gate would turn every underwater frame away.
- **`P2-12` part 2: the model and administration pages.** Same three states, per tab, and the same
  move to the server's shapes. Two were outright broken against the real server: resetting a password
  sent no password (the route requires one of at least eight characters), and the parameter form wrote
  `max_workers` and `default_conf`, keys the server does not have. Monitoring now shows what the
  server measures — queue, stored frames, disk, concurrency — instead of a GPU figure nothing reports.
- **`P2-12` done with part 3: home, statistics, reports, frame detail and review.** Every page that calls
  the API now draws loading, empty and failure. The home cards no longer show fixture numbers against a
  real server: they read the trend, quality and model routes, and "pending review" says no route
  counts it. Frames from the server have no picture, so the stage draws a labelled placeholder and the
  boxes on it rather than a broken image.
- **Two of screen 6's charts cannot be fed by the contract.** Interception per day and corrections per
  class are drawn from arrays; the server returns totals. Against the server those two cards state the
  totals in words and say what breakdown is missing — lane B's call whether the contract grows.
- **`P2-14` done: requirements traceability matrix.** `docs/quality/traceability-en.md` and `-zh.md`, 13
  screens, 106 element rows, each pointing at a numbered callout on a per-screen screenshot in
  `docs/images/traceability/` (compressed to 1.2 MB). The generator refuses to write unless every
  requirement cited is in SRS table 3-1, every screen has its image and every template has a section.
  Status is stated as it is: mock-only elements are "in progress", and the UT column is "not started"
  throughout because no per-element test exists yet. FR-M2-05 and FR-M3-03 have no screen element and
  say why. The menu's role filtering is recorded as in progress, not done.
- **`P2-08`: the capture page's client is built, the box stays open.** `web/static/js/live.js` feeds the
  page from one stream — the mock under `?mock=1`, `/ws/capture` as contract §7 describes it, or a
  one-second poll of the session's newest frame when the socket will not open — and every figure on the
  page comes from that stream. The poll was verified against the real server with frames posted into
  the open session; the socket path against a scratch endpoint speaking §7, including a stale result
  that was correctly dropped. The box is not ticked: the server has no `/ws/capture`, nothing posts the
  camera's frames to the API yet, and detection still returns 501, so no live detection can be shown.
- **Contract §7 leaves a client three questions, sent to lane B.** A binary frame carries no
  `frame_id`, so §8's "correlate by frame id" has nothing to correlate; `detect` carries no quality
  score for the ring; and the socket's authentication is unspecified. The client accepts an optional
  `{ type: "frame", frame_id, captured_at, quality }` header before each JPEG and a `quality` field on
  `detect` if the contract adds them, and works without them.
- **`P2-09` done: the dataset page exports against the real route.** It sends what the server takes — a
  `DS-` name, the ratio as tenths (`7:2:1`), a seed, reviewed-only — where it had sent percentages and an
  `include_hard` flag the server never had. Counts on the page are the server's; a snapshot whose splits
  do not add up to its frame count is marked on the row as a defect rather than smoothed over. Two
  exports of the same four frames with seed 42 split identically, which is the determinism AC-18 asks for.
- **The mock's saved state is now versioned.** A tab that had run the old mock restored its old-shaped
  records over the new data and drew `undefined`; the storage key carries a version so a shape change
  starts clean.

# Progress

> Owner: whoever did the work · Revisit when: continuously, append only

Current phase: **P1 — skeleton**
Gate: `uvicorn` starts, `/api/health` answers, 13 tables exist, 13 pages render

One entry per day, newest first. A day's work goes in that day's entry; do not open a second one when
the afternoon brings more. The heading is the date and nothing else — no “evening”, no “later”.
**Why** a task moved lives here; **whether** it is done lives in `PLAN.md`.

Length is not capped. A long day is a long day, and forcing it shorter only invites compressing the
truth or splitting one day across two dates. What matters is one bullet per decision or per change of
state, not a parade of every commit — the commits are already in git. If a day grows past a screen,
the usual cause is a decision sitting in the log that belongs in an ADR.

## 2026-11-07

- **The decision table in the architecture document stopped at 07.** Three ADRs were added today and
  the table was missed every time, while the README and the folder both said ten. The table now lists
  08, 09 and 10 — with 09 marked superseded, since it is the one ADR that a later one replaced.
- **`scripts/checks/check_adr_index.py` exists so the next one cannot be missed.** It checks both directions
  in both languages (a record missing from the table, a table row pointing at nothing) and the
  `adr/01-NN` range in the documentation index. Demonstrated failing by removing a row, then passing
  again once restored.


- **`firmware/main/src/` split into five files so the lead can change the rig without reading all of
  it**: `config.h` (pins, timings), `rig_state.h` (what the rig knows), `screen.cpp` (the layout),
  `protocol.cpp` (the serial grammar), `main.cpp` (wiring). Adding a screen state is three edits, none
  of them in `main.cpp`.
- **CI now compiles the firmware.** A second job caches the ESP32 toolchain on `platformio.ini` and
  runs `pio run`, so a syntax error surfaces on a pull request instead of on the bench.
- **The firmware still has not compiled, and now we know why.** PlatformIO cannot unpack
  `framework-arduinoespressif32-esp32s3-libs` on this machine: the package contains paths longer than
  Windows' 260-character limit, and the unpack fails with `WinError 3`. That is a platform limit, not a
  permission one — 5.7 GB of toolchain was downloaded and then removed. CI runs on Linux, where the
  limit does not exist, so the first compile will happen there.


- **The rig has a screen, and it says something.** A 0.96" OLED from the STM32 kit shows connection
  state, turbidity, the quality score and the verdict; two LEDs pulse green for a pass and yellow for a
  retake. Everything on it is ASCII — a Chinese font would cost one to two megabytes of flash for the
  fourteen words the screen needs.
- **A retake shows its reason, not just its score.** `LOW LIGHT`, `BLUR`, `COLOR CAST` come from the
  three components the quality score already computes. A number without a cause gives the operator
  nothing to fix.
- **The firmware exists and has never been compiled.** `firmware/main/` holds a PlatformIO project and
  a state machine, written without a toolchain on the machine. That is recorded in
  `firmware/README.md` rather than discovered on the rig — the first build will produce errors, and
  pretending otherwise would cost an afternoon.
- **The turbidity read is a guess and is labelled as one.** Two bytes, big-endian, address 0x49; the
  ME2100A-IIC datasheet has not been checked against it. A plausible but wrong reading is worse than a
  blank one, so the screen shows `--` until a value arrives.


- **The fill light is now something the program can actually control.** The architecture diagram and the
  parts list had said the MCU handles dimming since the beginning; the procurement document then chose
  two desk lamps, and the two statements could not both be true. A 12 V LED board, an IRF520 module and
  its own supply replace them — about ¥55, no mains switching next to a water tank. The reason it
  matters is not tidiness: the quality score reads brightness, so a light that moves between runs makes
  the score look broken.
- **Superseded the same day: the lamp on hand is already a DC source.** ADR 0009 bought a 12 V strip
  because a mains lamp cannot be controlled and would flicker. The lead's Midea MT-10T4 is USB-powered,
  4000 K, 10 W and advertised as flicker-free — a DC source, so the flicker argument never applied. The
  strip, MOSFET, adapter and lead are withdrawn (ADR 0010), the parts list returns to ¥377.42, and the
  architecture diagram stops claiming the MCU drives the light. Two rules carry the decision instead of
  hardware: run the lamp on USB rather than its battery, and tape over the dimmer once it is set.
- **Two acceptance checks added to the rig, both cheap to run**: PWM from 30 % to 80 % must raise
  brightness monotonically, and the light board, MOSFET and ESP32 grounds must show continuity. A
  floating ground gives a gate signal that switches only sometimes, which is the kind of fault that
  survives a rehearsal and fails on the day.
- **The assembly order now says to skip the level shifter if the sensor accepts 3.3 V.** One module and
  eight wires fewer is one less intermittent joint, and the sensor's supply has not been measured yet.

## 2026-11-06

- **Prototype screen 2 delivered** (`web/templates/home.html`): four KPI cards, a hand-drawn 7-day
  SVG trend, and the recent-session list. No chart library, deliberately: ECharts is not vendored and
  screen 6 needs a team decision before two people pull it in different ways.
- **Two stale fields found in lane A and fixed.** `fixtures.js` and `capture.html` still carried
  `water_temp_c` and `turbidity_ntu`, both removed in SRS V1.4. The change map in `docs/INDEX-en.md`
  §4 lists "field name → mock data" exactly for this; nobody had run it.
- **P1-03 capture module written**: `server/app/vision/quality.py` scores a frame, `capture.py` owns
  the device, ids, paths and manifest, and the CLI verifies its own output. 18 tests.
- **That verification found a real defect.** Scores were computed on the in-memory frame, so JPEG
  smoothing changed the stored file's score — 25 against 29 on low-sharpness frames. The score is now
  taken from the encoded bytes, and a borderline-frame regression test fails without the fix.
- **The camera half is unverified here.** This environment has no usable device: DirectShow cannot
  open by index and FFmpeg lacks libavdevice. The error path behaves correctly, so the device and
  exposure-lock steps still need a machine with the camera — the lead's laptop, or P1-06.
- **Page self-check added** (`tests/web/test_pages.py`, 19 cases): dead links, script-requested ids that
  the markup never defines, duplicate ids, pages that skip the shared shell, and menu entries that
  point nowhere. Proven by planting all three faults in one template and watching them fail.
- **`scripts/data/make_samples.py` added**: deterministic synthetic frames for running the capture pipeline
  where no camera exists. Five of them ran the whole path end to end and the manifest verified.
- **`python scripts/probes/probe_exposure.py` now exists.** The procurement document had told people to run it
  for weeks; the file never did. It answers three questions in order: does the device open, does the
  picture actually change when the exposure property moves, and do 20 pinned frames stay inside the
  10 % spread. Exit codes separate "no camera" (2) from "camera fails the check" (1), so nobody
  mistakes an unplugged cable for a broken module.
- **Branch deletion moved to a repository setting.** `gh pr merge --auto --delete-branch` does not
  work — the flag is read when the merge is *requested*, and with auto-merge the merge happens
  minutes later. A `pull_request: closed` workaround was tried and did not fire either: GitHub does
  not cascade workflow runs from events raised by `GITHUB_TOKEN`, and the bot is what merges. The
  setting *Settings → General → Automatically delete head branches* applies regardless of who
  merges, so the workaround is deleted rather than left looking useful.
- **Copy pass over the thirteen pages.** The mechanical layer was already clean — no doubled
  characters, no half-width punctuation inside Chinese, no missing spaces around Latin text — so the
  edits were about meaning, all in the interface language, which is Chinese by requirement:
  - the drawn box is now a *target* box, not a *detection* box: the pipeline does detection, the
    artefact on the image is a target, and the data table is named for the target;
  - an out-of-range field now says it will be marked and refused, rather than "marked red on the
    spot", which is developer shorthand for a validation pattern;
  - the seed hint and the hard-example caption were split into two sentences each, because a colon
    list of three conditions inside one line reads as homework;
  - the capture button reads "end capture" instead of a bare "stop", which could equally mean
    pausing the preview.
- **Deferred: the `P-xx` eyebrow above each page title.** It is development scaffolding, and the
  request is to remove it at design polish. It stays until then because it is the only anchor tying a
  screen to its row in SRS §5.2, and reviewers are still tracing screens to requirements.
- **Contract closed from 18 to 42 routes.** The frontend was calling 24 routes that the contract never
  named; a route the contract does not describe is a route the backend cannot build against. Each
  route now carries the requirement it serves and inherits that requirement's priority from SRS
  Table 3-1, so scope is read from the SRS instead of counted in the contract.
- **`P1-02` redefined the same way.** Its "18 routes" was a snapshot of the old table; it now says
  every contract route is mounted, P0 ones return real data, the rest return 501 in the envelope.
  The count is gone from `PLAN.md` — today's lesson about brittle numbers, applied before it bit.
- **Three box fields and the review body are now in the contract**: `object_id`, `is_manual`,
  `review_status` already existed in the data model, and a reviewer cannot edit a box without a
  stable handle. The review POST carries the whole corrected set rather than a diff, because the
  canvas is the authority and a diff would have to merge against a version that may have moved.
- **Role mapping settled in the glossary**: the contract's `observer` is the SRS collector role. Renaming the
  code would touch the seed, the contract and the frontend for no functional gain.
- **The camera device path now has tests, written against a fake `VideoCapture`.** Everything tested
  before went through the image-folder source; `open`, `lock_exposure` and `read` had never run under
  a test. Ten cases cover backend fallback, the "tried all three" message, a lock that holds, a lock
  that drifts (and says so), a read that returns nothing, and a driver with no exposure control. Two
  deliberate mutations — forcing the lock verdict to true, swapping the backend order — each turned a
  test red, so the suite is not passing vacuously. Tomorrow's arrival now has one unknown left: does
  the device open at all.
- **P1-05 delivered: 49 cases over the 36 acceptance items.** Written before the features, not after:
  a case that cannot run yet still fixes what "done" means, which is the only moment anyone can argue
  about it cheaply. Twelve items carried more than one case, because they hid two independent claims —
  a lockout has a duration and a storage format, a capture source has an absence and an idempotence
  rule. Every case states precondition, steps, expected and `not implemented`, and each names the
  acceptance item it serves, so a failure lands on a case id rather than on a memory.
- **P1-02 started and most of it landed, by hand, because the lane owner is away until Monday.** The
  skeleton is real: settings, the response envelope and its error codes, JWT with server-side role
  guards, the database session per request, and all 42 contract routes mounted. Twenty-one of them
  answer with data read from the nine tables — accounts, sessions, frames, tasks, review, hard
  examples, statistics, models, experiments, species, messages, the audit log.
- **What answers 501, and why it is 501 rather than fake data.** Single-frame detection, batch
  execution and the same-frame comparison need a weight file that does not exist yet. Datasets and
  reports need something worse than effort: **the data model has no table for either**, and PATCH
  params has nowhere to persist. Four routes therefore say what is missing instead of pretending.
- **The contract test is the one that will age well.** It parses `docs/spec/api-contract-en.md` and fails
  when a route in the document is not mounted, so the contract stays the list of routes rather than a
  description of last week. It also asserts the count is 42 — a deliberate tripwire for the next
  person who edits one side only.
- **Two drifts found and reported rather than fixed** (lane B): the data model has no `dataset`,
  `report` or `param` table although the contract has four routes and a PATCH for them; and the
  contract's frame object implies persisted quality *components* while `media_asset` stores only the
  score and the flag. Capture returns the components it just measured and stores the score; the
  storage question is the data model owner's.
- **Four tables added, and the nine-table decision revised rather than quietly worked around.** SRS
  V1.5 records it and ADR 0008 explains why: a snapshot exported before any experiment has nowhere to
  live, a report history cannot be filtered out of a directory, and a parameter change has to persist
  and stay audited. `dataset`, `dataset_item`, `report` and `sys_param` now exist, `EXPECTED_COLUMNS`
  has thirteen entries, and the schema check caught the first defect of its own making — a declared
  column count that did not match the model.
- **Exports and reports are real.** A snapshot splits deterministically by seeded group, and the group
  never straddles two splits, so two exports of the same frames with the same seed produce the same
  assignment — that is AC-18, tested rather than asserted. A report writes a Markdown document from
  the same queries the dashboard uses, and keeps the period, template, basis and model version in a
  row the history can be filtered by.
- **One uncertainty left standing, stated rather than hidden:** SRS §7 asks for Word or PDF and the
  app writes Markdown, because neither format is reachable without a rendering dependency. The row
  shape already carries everything a later export step needs.
- **Two permission holes in the skeleton, closed the same day.** `PATCH /api/params` had no role guard,
  so any signed-in account could change the retention period; `POST /api/review/frames/{id}` was open
  to the collector role, which owns the camera and not the judgement. Both now require the roles SRS
  FR-M1-02 names, and the role test covers three guarded surfaces instead of one — a happy path never
  finds the surface somebody forgot to guard.
- **A nightly run on `main`, because the post-merge run was silently skipped.** A push made with
  `GITHUB_TOKEN` does not start a workflow, and every merge is performed by the auto-merge bot holding
  exactly that token. The two events therefore never ran, and a pull request that passed on its own
  branch but broke an earlier one would have gone unnoticed. A schedule needs no secret and cannot
  expire, which is why it was chosen over a personal token.
- **`docs/delivery/handover-en.md` now carries the work that changed hands**, with acceptance written as
  checks rather than adjectives. The `P1-02` section opens by listing what already exists, because the
  most expensive mistake available on Monday is rebuilding it; the frontend section turns three
  opinions into two mechanical tests and one page change. Items are deleted when accepted — a handover
  document that lists finished work stops being read.
- **The report is Markdown, and SRS V1.6 says so.** Scenario 5, FR-M5-04 and §7 described Word or PDF
  output that this project was never going to produce; the repository keeps Markdown and converts
  nothing. §7 now records that the Word, PDF and Excel column is a conversion target, not a second copy.
- **CI moved to a daily 12:00 run** rather than a nightly one, so a red build is seen during the day
  it happened rather than after a night of silence.
- **The five blocked directories are gone**, by asking for the access instead of designing around it.
  The temporary ruff exclude is removed; the principle is now `AGENTS.md` §4.7.
- **Prototype screen 6 done:** stats page with four hand-rolled SVG charts (species donut, daily
  trend line, interception bars, correction stack), report/export buttons answering with a toast,
  and both demo-data notices (header badge, footer note). No chart library — ADR 0005 keeps front-end
  assets local.
- **Mock:** `STILLS` uses DUO ground-truth boxes normalised onto four 1280x720 test frames, so every
  box sits on a real target; one deliberate 0.42-confidence false positive (rock read as a sea
  cucumber) drives the review demo. Stats fixtures are hand-set and share the dashboard figures
  (`DASHBOARD.daily` is `STATS_TREND`, `rejected_today` is today's intercepted count), so screens
  2 and 6 cannot disagree. `/stats/species` and `/stats/quality` follow the contract; trend and
  corrections are provisional.
- **Flagged for later, not fixed here:** the prototype badge lives in `stats.html` only — the other
  pages need it from the shared shell; and `.av-page-actions` stretches non-button children, so a
  badge's text sits high unless it centres itself.
- **Prototype screens 3-5 delivered** (#43 shared layer, #44 capture, #45 review, detail in the PR
  that adds this line). The walk-through clicks end to end: start capture, open a frame from the
  strip, see the 0.42 box flagged, go to review, drag and relabel it, submit, and the detail page
  shows the change. Box overlay, class colours and the low-confidence style live in one module,
  `web/static/js/boxes.js`, so the three screens cannot drift apart.
- **The badge item above is resolved**: the shell now puts "prototype · mock data" on every page.
- **Page ids now follow SRS §5.2.** Screen 6 had taken P-06, which the SRS gives to the
  detection-result page (screen 4); statistics is P-10. The seven pages the prototype skips stay in
  the menu, greyed and tagged P2, as prototype §1 asks.
- **The mock holds a walk-through together.** Every page load restarts it, so captured frames and
  submitted reviews are kept in `sessionStorage`. Live frames follow a fixed quality script
  (86, 82, 87, 79, then 49) instead of the seeded dice, which had opened the demo on a retake.
- **Open for lane B:** fields the screens need that the contract does not list yet — `image_url` on a
  frame; `object_id`, `is_manual`, `review_status` on a box (all in the data model); the review body
  `{ objects }` and its `{ count_before, count_after }` reply.
- **Unverified here:** the "try the laptop camera" button. The Browser pane blocks camera access, so
  only the failure path (a toast, the samples stay) was seen; the real camera needs a check in Chrome.
- **Data model completed before P1-01.** data-model carried only the 3 core tables while SRS 4.2
  held the full dictionary — with stale names (`asset_code`/`species_code`/`x_center`) that
  disagreed with api-contract and the mocks. data-model now defines all 9 tables field by field
  (media_asset 18, detect_object 19); the SRS core tables were synced to it: `frame_id`,
  `captured_at`, `class_code`, `x`/`y`/`w`/`h`, `map50`/`map50_95`. `detect_task.class_filter`
  stores a JSON array — the one documented exception to the no-lists rule.
- **P1-04 done: all 13 pages open on mock data** (#48 tasks, #49 hard samples, #50 dataset export,
  #51 reports, #52 models, and system administration in the PR that ticks the box). No menu entry is
  greyed any more. Checked page by page: each opens, the menu highlights the right entry, nothing
  scrolls sideways at 1280 or 1920, and all 31 links the pages render resolve.
- **Mock data for those pages lives in `web/static/mock/catalog.js`**, apart from `fixtures.js`.
  Figures are tied to what already exists: DS-V2 is the P0-01 split, E0 and E3 are the SRS scenario-4
  numbers, the report preview reads the same stats calls as screen 6, monitoring counts the task list.
- **Open for lane B:** every collection route these pages call is provisional and marked in
  `api.js` — tasks, hard samples, datasets, reports, experiments, species, users, parameters,
  monitoring, logs, messages. Roles use the contract codes; `observer` is read as the SRS capture
  operator, which nobody has confirmed.
- **Known limitation:** after a rollback on P-12, the dashboard and report footer still say v8n-E3 for
  that tab; their figure is fixed in the fixtures.
- **The screen 6 review answered** (`fix/stats-review`): the P-10 menu label now matches the SRS page
  list — statistics dashboard, not statistics-and-reports; the report side stays with P-11 (the id
  itself was already corrected in #43). `.av-page-actions` centres its children, so no badge needs
  inline styles. The four Chinese species names live once in `web/static/js/species.js`, imported by
  the charts and the box overlay (`boxes.js` re-exports it as `CLASSES` for the five pages that
  already import from there). The overlay now clamps each box to the frame at draw time, so an
  annotation that pokes past the image edge can never render outside it. Two other review items
  were already resolved by #43-#46 (P-10 id, badge in the shell).
- **P1-01 delivered** (`feat/init-db`): the nine tables exist as SQLAlchemy models in
  `server/app/models.py`, transcribed column by column from the dictionary, and
  `scripts/maintenance/init_db.py` creates them and seeds the four species on an empty database. The DSN
  order is `--dsn`, then `$DB_DSN`, then a gitignored SQLite default — no path lives in code
  (architecture §8). `EXPECTED_COLUMNS` mirrors the dictionary's column counts and the script
  fails loudly if model and dictionary ever drift apart. Tests run on SQLite (CI stays
  database-server-free) and once as a subprocess, because PLAN words the acceptance as "the
  script runs". Seed categories follow SRS §3.5.1: three economic species, starfish as the pest.

## 2026-11-05

- **Rig design settled (P0-06).** A desk lamp instead of purchased LED bars: one lamp above and 45°
  forward, tracing paper as a diffuser, a white card reflector on the dark side. It removes a whole
  5 V power domain — the rig now runs off one USB cable.
- **Single lamp first, a second only if it fails.** Criterion is the left/right brightness ratio: at
  0.7 or above keep one lamp, between 0.5 and 0.7 adjust the reflector or move the lamp, below 0.5 add
  the second — same colour temperature, or the wall goes two-tone.
- **Rig acceptance moved to P1-06**, because none of it can be measured before the parts arrive:
  ratio ≥ 0.7, a 5 cm target ≥ 45 px at 640 input, no flicker filmed by a phone, 20-frame mean
  brightness spread < 10 %.
- **Order placed, nine items, ¥377.42**: JD eight (camera, glass tank, polarising sheet, ESP32-S3,
  level shifter, jumpers, 1660-hole breadboard, GH1.25-to-Dupont cable) and LCSC one (turbidity
  module). `P0-03` ticked; the list is frozen in `docs/delivery/procurement-en.md`.
- **Three items came off the draft at checkout.** The 405-hole breadboard, because the ESP32 and the
  shifter do not fit on it; the button, because a through-hole push button is already on hand; the
  tinned single-ended GH1.25 cable, because a tinned end has nothing to plug into. The draft had
  sixteen items and ¥382.42.
- **Camera exposure confirmed lockable by the seller.** The fixed-lighting fallback is off the table
  and SRS 2.4.3 stands as written. `test_exposure.py` still runs on arrival, now as evidence rather
  than as a gate.
- **SRS V1.4 closes the field question.** `water_temp_c` deleted; `turbidity_ntu` renamed
  `turbidity_rel` (0–100, 0 clear) because the sensor reports a reflectance index, not NTU. Table 2-3
  rebuilt against the actual rig, api-contract and data-model follow in both languages.
- **P0 closed.** The review is recorded as the four internal rounds that happened, not an external
  one: the calendar is not fixed and the team drives the schedule, so waiting would have stalled
  coding for nothing. Annex B now carries the approver for V1.1 to V1.4.
- **Review bar adopted.** An item passes when a stranger holding only the document can decide whether
  it holds; anything that leaves the decision to the author is a must-fix. A round is capped at 90
  minutes and does not start above 15 must-fix items — that is debugging, not review.
- **Demo format fixed.** Live rig first, screen recording always prepared. The recording is not
  optional: a live demo that dies has nothing behind it.
- **Documentation set rebuilt.** An index, owner lines with revisit triggers, a change map in the PR
  template, ADR 0007 on local-first verification, and a CI check for Chinese in English documents.
- Lighting is recorded here and later in `dataset-stats.json`, deliberately **not** in `site`, which
  is a monitoring location — appending `-L1` would split the stats.

## 2026-11-04

- P0-04 done: design tokens, shared shell, three pages navigate (#7). P0-02 environment lock (#11).
- P1-04 started ahead of GATE P0: lane C does not depend on the server; lead to confirm.
- P1-04 so far: `api.js` and contract-shaped mocks (#8), capture and frame pages (#9), visual language
  (#10); 4 of 13 pages.
- Open: provisional endpoints in #8 for lane B; SRS vs contract on login token, captcha and frame rate
  for lanes A/B.
- Next: the remaining nine pages, one PR per domain; the last one ticks P1-04.
- P0-02 merged: dependencies pinned for Python 3.11 (#11).
- P0-01: DUO in place — 7782 images cleaned, split and counted; test set is 1111.
- DUO carries no video ids and already de-duplicates frames, so "split by video" is implemented as
  perceptual-hash grouping (dhash64, hamming <= 3, largest group 4).
- Open issues: echinus has 24x the boxes of chlamys; debris class has no images yet.
- Next: find a debris source, finish the three-machine install check.
- Scope change, later on 11-04: **marine debris is dropped**. The line above is superseded — the class
  has no public dataset, and the self-collected route cost two days for the one class that could not
  be defended in the metric table. SRS V1.3 records it in annex B; lane C still has to remove it from
  the frontend.

## 2026-11-03

- Repository created: conventions, CI, branch protection (#1, #2).
- `PLAN.md` in place: five phases, 27 tasks, five gates (#3).
- SRS reached V1.2: five classes, hardware list, per-class metrics.
- Blocked: P0-01 — dataset download links are dead, mirrors under review.
- Next: P0-02 environment lock, P0-03 hardware order.
