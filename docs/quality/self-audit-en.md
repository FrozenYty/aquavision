# Submission self-audit

> Chinese version: [self-audit-zh.md](self-audit-zh.md). This file is the source of truth.
> Owner: @IkeaFyj · Revisit when: the acceptance basis or the deliverable list changes

**There is no course rubric.** On 2026-11-29 the lead confirmed the course supplies no grading scheme, and
none is in the repository or in the project's private reference material (design samples,
datasheets and camera notes). `PLAN.md` P4-16 was therefore redefined: the audit runs against a written
basis instead of a rubric that does not exist, and says so rather than inventing one.

## 1. The basis

| Criterion set | Where it is written | What "evidence" means here |
|---|---|---|
| The 36 acceptance items | `docs/spec/srs-en.md` Table 8-1 | a test that fails if the item stops holding, a document section, or a minute of the demo |
| The submission deliverables | §3 of this page | the file that exists, or the command that produces it |

A row without evidence is a defect, not an argument. That is P4-16's rule and it survives the change of
basis.

## 2. The acceptance items

The audit does not repeat the 36 rows: `docs/acceptance-checklist-en/zh.md` is the row-by-row record,
kept current with the code.

| State | Count on 2026-11-29 | What it means |
|---|---|---|
| closed | 22 | automated evidence exists; `check_ac_coverage.py` proves every closed item names a test that exists |
| manual | 13 | a person, the deployment machine or the rig must still run it; the rows name what and where the evidence lands |
| open | **1** | **AC-07, retake marking** - `media_asset.is_retake` is written as 0 and no route ever sets it, so a retake is not its own record. A defect with an owner, not a promise |

The 13 manual items are not called passed here. They are grouped in the checklist as hardware, deployment,
GPU and rehearsal items; the rehearsal-facing ones are demonstrated at GATE P3/P4 and in `P4-07`.

## 3. The deliverables

| Deliverable | Evidence | State |
|---|---|---|
| Requirements baseline | `docs/srs-en/zh.md`; the acceptance table is the basis above | complete |
| Design and architecture | `docs/design-en/zh.md`, `docs/architecture-en/zh.md`, `docs/data-model-en/zh.md` | complete |
| Interface contract | `docs/api-contract-en/zh.md`; `tests/api/test_api_skeleton.py` ties the mounted operations to the table | complete (50 operations) |
| Traceability matrix | `docs/traceability-en/zh.md`; the thirteen figures are current (revision 1.6) | complete; `tests/test_traceability.py` holds the row rules |
| Test documentation | `docs/test-plan-en/zh.md`, `docs/test-cases-en/zh.md`, `docs/test-report-en/zh.md` | complete; the report names what ran, what skipped and what is manual |
| Demo materials | `docs/demo-script-en/zh.md`, `docs/demo-kit-card-en/zh.md`, the print-ready card in the project's private deliverables folder | complete; the rehearsal is `P4-07`'s |
| Operations | `docs/runbook-en/zh.md`; `scripts/maintenance/drill_restore.py` and `tests/system/test_drill_restore.py` | complete; the PostgreSQL side is declared out of scope rather than passed |
| Plan and progress | `PLAN.md`, `PROGRESS.md`; `scripts/checks/check_plan.py` and `check_progress.py` enforce their shape | complete |
| Submission package | the project's private companion repository, `submissions/2026-11-29-final/` with `MANIFEST.md`, hashes and `checks.txt` | **defect: built at `5e4ca7e`, must be rebuilt at the freeze commit (`P4-15`)** |
| Source archive | the `git archive` inside that package | follows the package defect |
| Release tag | `v1.0.0-demo` | **not yet: `P4-15`, after the rehearsals** |

## 4. Defects found by this audit

1. **AC-07 retake marking** - open in the acceptance checklist, owner in the capture module's next task.
2. **The submission package is a snapshot** - it names `5e4ca7e`, while the tree has moved; it is rebuilt at
   the freeze commit, and until then it must not be presented as final.
3. **The release tag does not exist yet** - `P4-15`, blocked on `P4-07`'s rehearsals by design.

No other row is unexplained. The manual count is a scope statement, not a defect list.

## 5. What this page does not do

It does not claim a course rubric exists, and it does not call a manual item passed. It is the written
basis `P4-16` now audits against; when the course produces a rubric, this page is replaced by one keyed to
it rather than patched in place.
