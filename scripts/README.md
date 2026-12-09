# Scripts

Every command in this directory is run from the repository root. Use
`python scripts/<group>/<name>.py --help` for flags; a script that writes files defaults to a path
documented in its own parser.

```
scripts/
  checks/          repository and document gates, also run by CI
  data/            split preparation, colour correction, freezing and samples
  training/        E0/A2/A3 training and the EMA/WIoU changes
  demo/            recorded-frame/live demo and the five-screen drill
  probes/          manual hardware probes, not pytest
  maintenance/     setup, retention, backup, metrics, schema and cache cleanup
```

| Group | Files | What it is for |
|---|---|---|
| `checks/` | `check-*.py` | Plan, progress, bilingual, language, paths, ADR index, accepted cover, defect evidence, index, commit messages, frontend budget. |
| `data/` | `prepare_dataset.py`, `prepare_color_dataset.py`, `freeze_dataset.py`, `make_samples.py`, `color_correct.py` | Build the split, apply colour correction, freeze the test manifest under `tests/fixtures/test-manifest.txt`, and generate the small sample set. |
| `training/` | `train_baseline.py`, `train_experiment.py`, `ema.py`, `wiou.py` | The E0/A2/A3 runs and the two model changes; these need `requirements.txt`. |
| `demo/` | `demo.py`, `demo_dry_run.py` | The recorded-frame/live demo path and the five-screen drill. |
| `probes/` | `probe_exposure.py`, `probe_rig.py`, `probe_rig_link.py`, `probe_rig_ble.py` | Bench tools, **not pytest**: camera exposure, rig lighting/geometry, serial link, BLE link. They need the hardware named in `docs/delivery/procurement-en.md`. |
| `maintenance/` | `init_db.py`, `register_model.py`, `cleanup_retention.py`, `drill_restore.py`, `measure_performance.py`, `report_metrics.py`, `verify_mysql_schema.py`, `draw_wiring.py`, `clean_caches.py` | Database setup, model registration, retention, backup drill, performance, metrics report, schema check, wiring diagram and cache cleanup. |

The pytest suite lives under `tests/`; a file named `test_*.py` there is collected automatically. The
manual probes deliberately use the `probe_` prefix so a hardware run is never mistaken for a test.
