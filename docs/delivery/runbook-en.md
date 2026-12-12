# Operations runbook

What to do when the system is not the point — when you have to start it, move it, back it up, or find out
why it stopped. Everything here was run on this project before it was written down.

If a step does not work, that is a defect in this page, not in you. Say so.

## 1. What this is for

The `README` gets a clone running. This page is for everything after that: the second machine, the
inference environment, the backup before a risky change, the log you read at 2 a.m. It assumes you can
read a shell and nothing more.

## 2. What you need before you start

- Python 3.11 or newer.
- The web application and its tests: `pip install -r requirements-server.txt`.
- Detection, which the demo needs: the **full** environment, `pip install -r requirements.txt`. It pins
  `ultralytics`, which pulls torch, torchvision and a second OpenCV build — several gigabytes, and the
  server never imports it. Keep the two environments separate; see section 4.
- Nothing else. The camera, the ESP32 and the training stack are optional: the application starts without
  any of them, and says so instead of failing.

## 3. First deployment from a clone

Three commands, in this order, from the repository root.

```bash
python -m pip install -r requirements-server.txt
python scripts/maintenance/init_db.py
python -m uvicorn app.main:app --app-dir server --port 8000
```

- `init_db.py` creates the fourteen tables, seeds the four species, registers any version delivered under
  `models/`, and — **on an empty database only** — creates the first account. It prints that account's
  password once and never again; copy it before the terminal scrolls. It is safe to re-run: it never
  overwrites a password and never takes an online model away from the operator.
- On an existing database it is still safe, but it will not add a **column** — see section 7.
- `--app-dir server` is what makes `app.main` importable from the repository root. Running `uvicorn` from
  inside `server/` also works, but then relative paths in configuration resolve differently, so prefer
  this form.

Then open the page and sign in with the account from step 2. `/api/health` from a terminal is the faster
first check: it reports the database, the mounted route count and whether the JWT secret is still the
default one.

## 4. The inference environment

Detection needs `ultralytics` and torch. The server environment deliberately does not have them — that is
ADR 0011's argument, and it keeps a clone that only runs the API small. So a machine that demonstrates
detection has **two** environments.

Build the second one as the `aquavision` conda environment on Python 3.11 — the version `requirements.txt`
and the CI workflow pin — once per machine rather than once per clone, because it lives outside the
checkout. It holds the whole `requirements.txt` stack:

```bash
conda create -n aquavision python=3.11
conda activate aquavision
python -m pip install -r requirements.txt
```

Then run anything that loads a model with that environment's interpreter rather than a bare `python` from
some other environment, which will not find `ultralytics`:

```bash
conda activate aquavision
python -m pytest tests/training/test_detect_real.py -o addopts="" -q
```

Three tests run there that skip everywhere else, because they are the only evidence that the delivered
weights load and produce the boxes the API reports. If they pass, detection works.

They need four things besides the interpreter, and a missing one is a **skip that names it**, not a
pass: `ultralytics` (the skip says it is not installed when a `python` from another environment was
used), the development database from section 3 with its one online `model_version` row, the weight
file that row names, and one frame image - the DUO test split under `data/dataset/test/images` when
this machine has it, otherwise a frame the capture pipeline recorded - a `media_asset` row whose image
file is still under the repository's `data/` directory. A bare image file, or a data root elsewhere,
does not count.

**Three things that go wrong on Windows, all seen on this project:**

- `python -m venv` or `pip` failing with `PermissionError` while writing a **temporary** directory they
  just created. Python gives a temporary directory owner-only permissions, and a sandboxed or restricted
  process is not that owner, so pointing `TMP` elsewhere does not help. Run the install with the access
  it asks for instead of working around it.
- **A camera that opens from one interpreter and not another.** On the machine this was written on, the
  device opens from the Anaconda environment and fails from any virtual environment built on top of it,
  with **byte-identical OpenCV files** loaded from the same directory - so the difference is the process,
  not the wheel, and swapping the OpenCV build does not fix it. The practical consequence for a live
  demonstration: check that the interpreter which will serve the socket is one that can open the camera,
  because a live capture with no detection and a detection with no live capture are both half a
  demonstration.
- `ultralytics` writing its settings directory into the **current** directory when the user config
  directory is not writable, which puts `Ultralytics/` at the repository root. Set `YOLO_CONFIG_DIR` to a
  writable path outside the repository before running it; the directory is also git-ignored, so a stray
  copy can never be committed.

## 5. Back up and restore

Two things make up the state: the database and the stored frames under the data root (`data/` by default,
`AV_DATA_DIR` if set). Back up both, or a restore comes back with rows pointing at images that are gone.

The SQLite development default:

```bash
python -c "import sqlite3; sqlite3.connect('data/app.db').execute('VACUUM INTO \"data/backup-app.db\"')"
```

That is the safe form: **copying the file while the service is running can capture a half-written page**.
`VACUUM INTO` writes a consistent copy. Stop the service first if you can, and you may copy the file
instead.

PostgreSQL, when `DB_DSN` names one:

```bash
pg_dump --no-owner --format=custom "$DB_DSN" > backup.dump
```

Restore is the same in reverse: stop the service, put the database file or dump back, restore the frames
directory beside it, start the service. Then check `/api/health`, sign in, and open one frame — a restore
that answers health but cannot display a frame has restored the wrong half.

### Rehearse the restore

The runbook is a claim until it is run. The drill takes a consistent backup of the SQLite development
database with `VACUUM INTO` into a scratch file under `data/drill/`, opens the copy read-only, and
compares the row counts of `sys_user`, `detect_object` and `detect_task` plus the totals `/api/stats`
computes; one line per figure, then `PASS` or `FAIL`.

```bash
python scripts/maintenance/drill_restore.py
```

It opens the source read-only, refuses an existing scratch copy unless `--force`, deletes nothing
outside that scratch path, and does not cover PostgreSQL: when `DB_DSN` names one it says so and
exits rather than pretending to pass. The frames are the other half - copy `data/frames/` separately
as above. Run it before a rehearsal and before a release tag, and keep the printed `PASS` with the
tag.

## 6. Rotate the JWT secret

Every issued token is signed with `AV_JWT_SECRET`, and tokens are stateless: there is no session table to
clear. So rotating the secret **invalidates every token at once**, and everyone signs in again. That is the
intended behaviour, not a side effect — it is the only way to retire a leaked secret.

```bash
# set a new value in .env or the service environment, then restart the process
AV_JWT_SECRET="<a long random string>"
```

`/api/health` reports `jwt_secret_is_default: true` while the shipped default is in force. That field
being `true` on a reachable machine is a finding, not a detail: anyone who can read the repository can
mint a token for it.

Rotating **does not** deliver on "a password change invalidates issued tokens" — that is a different
mechanism, now carried by a per-user token epoch, and it needs no operator action.

## 7. Upgrade the schema

**`init_db.py` upgrades an existing database in place.** It used to be honest about the gap: `create_all`
adds a missing *table*, not a **column** on a table that already exists, so a column added to
`server/app/models.py` reached a fresh database and broke every existing one with

```text
sqlite3.OperationalError: no such column: sys_user.token_epoch
```

which the application then reported as **"the database is unreachable, check that it is running"** - wrong,
because the database was reachable and one column was missing. That happened here on 2026-11-12.

Since `P3-25`, one command closes the gap:

```bash
python scripts/maintenance/init_db.py
```

It creates what is missing, then adds each column the models declare and the table lacks, with the
default the model gives it, in place, keeping every row:

```text
schema upgraded: sys_user.token_epoch (existing rows kept)
```

The rule is **add, never rewrite**: nothing is dropped, nothing is retyped, and no row is touched. That is
deliberate - an unused column costs a few bytes, a wrong `DROP` costs data. A column that **cannot** be
added to a table that already has rows - `NOT NULL` with no default - is refused and the script exits 1
naming it, because a half-upgraded schema fails on the first query that selects the column:

```text
not upgraded: sys_user.real_name: NOT NULL without a server default
```

For that case, and for anything beyond adding a column (a rename, a type change), the manual route still
applies: back up, alter the table by hand, **and record what you did** - a hand-altered schema nobody wrote
down is how two machines end up disagreeing about what the database contains.

## 8. Read the log

Two places: the process log, which says what the application did, and the `sys_log` table, which is the
audit trail a reviewer reads. Both are needed and neither replaces the other.

A refused permission is a row in `sys_log` with `action = 'forbidden'`, the route in `target_id` and the
caller in `user_id`:

```bash
python -c "import sqlite3; [print(r) for r in sqlite3.connect('data/app.db').execute(\"SELECT created_at, module, action, target_id, user_id FROM sys_log WHERE action='forbidden' ORDER BY log_id DESC LIMIT 20\")]"
```

A **failed sign-in is deliberately not logged**. The decision is in `PROGRESS.md`: an unauthenticated
request never reaches the role matrix, it has no user to record, and logging every malformed header would
make the table a write sink reachable without credentials. Look in the process log for those, not here.

## 9. When the queue stops

`/api/monitor` is the operator's window: queue depth, frame counts, disk levels, and whether the detection
worker is alive. If it reports a `worker.problem`, the queue is not slow — it is stopped, and the message
says which of the two causes it is and what to do.

Three things to check, in this order: is the worker enabled (`AV_WORKER_ENABLED`), did the process log show
an exception in the worker thread, and does the queue have tasks its frames cannot be found for. Restarting
the service is safe: a task interrupted mid-run resumes rather than being lost.

## 10. Configurations you can change at runtime

These live in `sys_param` and are read **when they are needed**, not at start-up, so a change binds new
work within a couple of seconds and needs no restart (ADR 0015). Each has a range, and a value outside it is
refused at the page and ignored if it got in some other way.

| Setting | Range | What it governs |
|---|---|---|
| `max_concurrency` | 1–32 | how many detection tasks may run at once |
| `quality_threshold` | 0–100 | the score a frame must reach to enter the queue |
| `detect_interval_ms` | 50–10000 | how often the live view runs detection |
| `camera_index` | 0–9 | which capture device the server opens |
| `retention_days` | 1–3650 | how old an intermediate frame must be to be a cleanup candidate |

Everything else is environment-only: the secret, the DSN, the time zone, the data root, the rig port. Those
are deployment decisions, and changing one means a restart on purpose. `AV_TIMEZONE` also decides which
calendar day a frame id and its `frames/<site>/<YYYYMMDD>/` folder carry, while the database keeps every
timestamp in UTC (ADR 0014).

## 11. Clean up intermediate files

The retention job is a script, not a timer: run it from cron or by hand. It removes **intermediate** files
older than `retention_days` and nulls the `media_asset.thumb_path` references that point at them.
**Originals are never touched** - every file a `media_asset.file_path` names survives, and no option
deletes one.

```bash
python scripts/maintenance/cleanup_retention.py            # dry run: print the cleanup list, change nothing
python scripts/maintenance/cleanup_retention.py --apply    # delete the files and null their references
```

It reads `retention_days` **when it runs** - the `sys_param` value, or `AV_RETENTION_DAYS` when no row
exists (ADR 0015); `--retention-days N` overrides one run. `--data-dir` and `--dsn` override the configured
locations. Read the dry run before the `--apply`: a deleted intermediate cannot be rebuilt. It prints one
line for each file it deleted, one for each file it could not delete with the reason, and the totals.

The candidates are the thumbnails a row still points at, and the scratch frames `/ws/capture` writes under
`frames/live/` when a process dies before removing them. Nothing else under the data root is a candidate:
a frame with no row is still an original and is left alone. Run the script from the repository root, so
the relative default `data/` means this checkout's.

## 12. Schedule a capture run

Scheduled capture (FR-M2-02, AC-06) is off in every default deployment: a timer that writes frames and
batches must be turned on on purpose. It is a deployment decision, read when the process starts, so
changing one of these needs a restart.

- `AV_SCHEDULE_ENABLED=1` starts the loop. Left at `0` no thread starts and no row is written.
- `AV_SCHEDULE_INTERVAL_MINUTES` is the gap between two batches: ten by default, and never below five,
  which is FR-M2-02's minimum interval.
- `AV_SCHEDULE_COUNT` is how many batches one schedule produces.
- `AV_SCHEDULE_FRAMES` is how many frames each batch holds, one by default.
- `AV_SCHEDULE_SITE` is the site code the frames are filed under, `A3` by default. The camera is
  `AV_CAMERA_INDEX`, or the `camera_index` parameter when the page has changed it.
- `AV_CAMERA_EXPOSURE` (default -4) is written to the camera before the exposure is locked, and the same
  value serves the live page, the scheduled capture and the rig's verdict. Re-measure it when the lamp or
  the polariser pair changes - procurement §3 records the bench sweep (60/74/94/76 at -6/-5/-4/-3).
- `AV_CAMERA_WIDTH` / `AV_CAMERA_HEIGHT` (default 1920x1080) and `AV_FRAME_JPEG_QUALITY` (default
  90) are the geometry and encoding quality the server asks of the camera. The live feed, the rig
  verdict, the scheduled capture and `/api/cameras` all read them through one helper, so none of
  them keeps a copy of its own; the demo bench runs 1920x1080, quality 60 and exposure -6.
- `AV_TANK_ROI` is the tank's polygon, normalised `x,y` points separated by spaces or semicolons,
  e.g. `0.06,0.10 0.94,0.10 0.94,0.96 0.06,0.96`; empty (the default) is the whole frame. A box
  whose **centre** is outside it is dropped from the live feed and is not stored by the detection
  queue - which is also how a rig capture reaches the database - so the dashboard and reports never
  count the door, while a near-wall animal keeps its box. A value that is not a polygon stops the app.

```bash
AV_SCHEDULE_ENABLED=1 AV_SCHEDULE_INTERVAL_MINUTES=10 AV_SCHEDULE_COUNT=6 \
  python -m uvicorn app.main:app --app-dir server --port 8000
```

Each firing writes one capture session under `data/frames/<site>/<YYYYMMDD>/` and one `sys_log` row
(`module = capture`, `action = batch`; a failure is `batch_failed` with its reason). A device that
cannot open marks that batch failed and sends a `capture_failed` message; the schedule then goes on to
the next batch. Progress is one `sys_param` row, `capture_schedule`, written after every firing: stop
the service mid-schedule and it resumes at the next due firing with the same count, never from zero and
never past it. After the last batch the row says `done` and a restart starts no further batch. To run
another schedule, change the count or the interval, or delete that row:

```bash
python -c "import sqlite3; sqlite3.connect('data/app.db').execute(\"DELETE FROM sys_param WHERE param_key='capture_schedule'\")"
```

## 13. What this runbook does not cover

- **Hardware.** Wiring and the optical numbers are in `procurement-en.md` and
  `../rig/rig-state-machine-en.md`.
- **Training.** `PLAN.md` P4 and `../quality/test-plan-en.md`.
- **The migration mechanism**, because it does not exist yet; when it does, section 7 shrinks to one
  command and this paragraph goes away.
- **A second application process.** The parameter cache is a short time-to-live rather than an
  invalidation push, which is correct for one process and untested for more; ADR 0015 records what to
  revisit.
