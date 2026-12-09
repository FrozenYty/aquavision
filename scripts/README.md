# Scripts

Every command in this directory is run from the repository root. Use
`python scripts/<name>.py --help` for the flags; a script that writes files defaults to a path that
is documented in its own parser.

| Area | Files | What it is for |
|---|---|---|
| Document and repository checks | `check-*.py` | The checks CI and `CONTRIBUTING.md` name: plan, progress, bilingual, language, paths, ADR index, index, Mermaid, acceptance coverage, defect evidence, commit messages, frontend budget. |
| Dataset preparation | `prepare_dataset.py`, `prepare_color_dataset.py`, `freeze_dataset.py`, `make_samples.py` | Build the split, apply colour correction, freeze the test manifest under `tests/fixtures/test-manifest.txt`, and generate the small sample set. |
| Training | `train_baseline.py`, `train_experiment.py`, `ema.py`, `wiou.py`, `color_correct.py` | The E0/A2/A3 runs and the three model changes; these need `requirements.txt`. |
| Demo | `demo.py`, `demo_dry_run.py` | The recorded-frame/live demo path and the five-screen drill. |
| Manual hardware probes | `probe_exposure.py`, `probe_rig.py`, `probe_rig_link.py`, `probe_rig_ble.py` | Bench tools, **not pytest**: camera exposure, rig lighting/geometry, serial link, BLE link. They need the hardware named in `docs/delivery/procurement-en.md`. |
| Maintenance and delivery | `init_db.py`, `register_model.py`, `cleanup_retention.py`, `drill_restore.py`, `measure_performance.py`, `report_metrics.py`, `verify_mysql_schema.py`, `draw_wiring.py`, `clean_caches.py` | Database setup, model registration, retention, backup drill, performance, metrics report, schema check, wiring diagram and cache cleanup. |

The pytest suite lives under `tests/`; a file named `test_*.py` there is collected automatically. The
manual probes deliberately use the `probe_` prefix so a hardware run is never mistaken for a test.
