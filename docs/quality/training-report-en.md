# Training report

> Chinese version: [training-report-zh.md](training-report-zh.md). This file is the source of truth.

> Owner: @Gtechson · Revisit when: a training run is recorded or the delivered version changes

## 1. What this report answers

`P4-04` asks for the seven metrics of SRS Table 6-1 (AL-01..AL-07) recorded for the delivered
version - per class where a metric is per class - with every miss explained in writing. `P4-08` asks
whether the same configuration run twice stays within 1 % on every metric. The metric tables are
drawn from `scripts/maintenance/report_metrics.py`'s output and the delivered metrics files: the script prints
AL-01..AL-07 and the per-class recall, while the per-class precision and mAP columns of §4 come
straight from `models/v8n-A3/metrics.json` and `models/v8n-E0/metrics.json` (two invocations, §8).
Every number reproduces from those files, so a reader checks instead of trusting. The ledger counts
recorded runs rather than printing a table.

## 2. The delivered version

`A3` (`v8n-A3`, `model_version 3`, the only online row). It is the only improved run that beats E0
on both mAP metrics and loads as a plain `Detect` checkpoint; `A2` scores higher on mAP@0.5:0.95 but
its EMA head needs the `ema` module at load time, which a delivered weight must not. Delivery
follows ADR 0013: `best.pt`, `labels.txt` and `metrics.json` are tracked, the ONNX export and the
training log are local, and delivery did not re-evaluate the test split.

## 3. The seven metrics

| Metric | Target | A3 | Verdict |
|---|---|---|---|
| AL-01 mAP@0.5 | >= 0.75 | 0.8439 | pass |
| AL-02 mAP@0.5:0.95 | >= 0.45 | 0.6482 | pass |
| AL-03 per-class recall | >= 0.75 for each class | chlamys 0.5622; the other three pass | **miss** |
| AL-04 mAP@0.5 improvement over E0 | >= +0.03 | +0.0039 | **miss** |
| AL-05 inference speed | >= 90 % of E0 | 97.8 % | pass |
| AL-06 parameters | <= +20 % of E0 | +0.0 % | pass |
| AL-07 count deviation | <= 15 % | not recorded | **not measured** |

The AL-04 delta is computed from the database's four-decimal values (0.8439 - 0.8400 = +0.0039);
the full-precision difference, 0.0038497, rounds to +0.0038, which is the digit in the delivery
entry. Both describe the same result, and neither is larger than the required +0.03.

AL-07 is the manual clip count of AC-33: a real tank clip counted by hand against the detector. The
rig has produced no labelled tank footage yet, and the frozen test split must not stand in for it,
so the metric is recorded as *not measured* - never as a pass. §9 states the consequence.

## 4. Per class

| Class | Precision | Recall (E0 -> A3) | mAP@0.5 (E0 -> A3) | mAP@0.5:0.95 (E0 -> A3) |
|---|---|---|---|---|
| holothurian | 0.8618 | 0.7955 -> 0.7618 | 0.8608 -> 0.8600 | 0.6225 -> 0.6287 |
| strongylocentrotus | 0.9078 | 0.8538 -> 0.8398 | 0.9159 -> 0.9156 | 0.7233 -> 0.7226 |
| chlamys | 0.7578 | 0.5899 -> 0.5622 | 0.6616 -> 0.6754 | 0.4844 -> 0.5088 |
| asterias | 0.9091 | 0.8594 -> 0.8511 | 0.9217 -> 0.9244 | 0.7297 -> 0.7328 |

The chlamys row is the long tail: the frozen test split holds 217 chlamys boxes against 7201
strongylocentrotus boxes, and that class is where the A3 gain concentrates - mAP@0.5 +1.4 points and
mAP@0.5:0.95 +2.4 points over E0 - while its recall (0.5622) is the one AL-03 miss. The average
recall falls 2.1 points because precision rises on every class at recall's expense; the trade is
reported, not tuned away.

## 5. Ablation against E0

| Run | Change | mAP@0.5 | Delta mAP@0.5 | mAP@0.5:0.95 | Delta mAP@0.5:0.95 | FPS ratio | Params ratio |
|---|---|---|---|---|---|---|---|
| A2 | EMA attention only, on E0's data | 0.8425 | +0.0025 | 0.6512 | +0.0112 | 0.989 | 1.003 |
| A3 | WIoU v3 loss only, on E0's data | 0.8439 | +0.0039 | 0.6482 | +0.0082 | 0.978 | 1.000 |
| E1 | colour correction only | 0.8347 | -0.0053 | 0.6308 | -0.0092 | 0.999 | 1.000 |
| E2 | colour correction + EMA | 0.8331 | -0.0069 | 0.6362 | -0.0038 | 1.036 | 1.003 |
| E3 | colour correction + EMA + WIoU | 0.8358 | -0.0042 | 0.6344 | -0.0056 | 0.951 | 1.003 |

Both components help on E0's data; the colour correction is what turned the stacks negative. The
one-factor rows are the reason the delivery does not read "the improvements do not work" - each
component works alone and the combination was the wrong experiment to ship.

## 6. Reproducibility (P4-08) - NOT MET

| Metric | E0 | E0-repeat | Difference | Difference % | Within 1 % |
|---|---|---|---|---|---|
| mAP@0.5 | 0.8400 | 0.8454 | +0.0054 | 0.64 % | yes |
| mAP@0.5:0.95 | 0.6400 | 0.6481 | +0.0081 | 1.27 % | no |
| mean recall | 0.7747 | 0.7587 | -0.0160 | 2.07 % | no |
| FPS | 472.09 | 519.32 | +47.23 | 10.00 % | no |
| parameters | 3.14 M | 3.14 M | 0 | 0.00 % | yes |

The percentages use the displayed four-decimal values; at full precision they are 0.6398, 1.2646,
2.0583 and 10.0043 %. `E0-repeat` is E0 with seed 42 -> 43 and everything else pinned. Two of the three accuracy metrics
and the FPS reading fall outside the 1 % bound: the seed is a real source of variation on this
dataset, and the FPS reading moves with machine load (other runs read 449 to 489). P4-08's done-when
is therefore **not met**. The report script refuses to print this pair by default; the
`--allow-reproducibility-miss` flag renders the numbers with an explicit `NOT MET` line, so the miss
is visible instead of hidden or rounded.

## 7. Campaign test-set evaluation ledger

| Run | Evaluations | Why |
|---|---|---|
| E0 | 1 | the official baseline |
| E1 | 1 | the colour-correction experiment |
| E2 (invalid attempt) | 1 | the run whose wrapper was discarded; counted even though excluded |
| E2 | 1 | the clean EMA stack |
| E3 (wrong loss) | 1 | the run that was not the published WIoU v3; counted even though excluded |
| E3 | 1 | the published WIoU v3 stack |
| A2 | 1 | the EMA ablation |
| A3 | 1 | the WIoU ablation, the delivered version |
| E0-repeat | 1 | the reproducibility repeat |
| D12 audit recomputation | 1 | deterministic re-evaluation of the delivered weights (no `train_experiment` row) |
| **total** | **10** | every pass followed the validation-only checkpoint choice (except the audit's own), and no retuning followed any |

The campaign's training runs count nine; D12's independent audit re-evaluated the same delivered
weights once more, so the ledger totals ten. Two pre-campaign evaluations used the same frozen split
before the campaign started - the exploratory baseline (`v8n-E0-exploratory`) and `E0-pilot` - and
are deliberately outside this ledger: they are recorded in their own run directories and metrics
files, not as campaign results. With them the frozen split has been read twelve times in total, which
is why the ledger names its scope instead of counting every directory under `runs/`.

## 8. Reproduce these tables

```bash
python scripts/maintenance/report_metrics.py --db sqlite:///data/app.db \
  --per-class models/v8n-A3/metrics.json --per-class-run A3 \
  --exclude E0-exploratory --allow-reproducibility-miss
python scripts/maintenance/report_metrics.py --db sqlite:///data/app.db \
  --per-class models/v8n-E0/metrics.json --per-class-run E0 \
  --exclude E0-exploratory --allow-reproducibility-miss
```

The first prints the A3 columns used above; the second prints the E0 per-class column of §4.

Each run's own record is regenerated by its configuration, for example
`python scripts/training/train_experiment.py --config configs/experiments/A3.yaml`; the delivered row is
registered with `python scripts/maintenance/register_model.py models/v8n-A3`. The `--exclude E0-exploratory`
drops the pre-campaign run trained on the 1800-image subset, whose numbers are not comparable.

## 9. What is not met, and why

- **AL-03 (chlamys recall 0.5622).** The rare class has 217 test boxes against 7201 for
  strongylocentrotus; E1, E2, E3 and A3 trade recall for precision on it, while A2 loses both.
  Reported per class, not
  averaged.
- **AL-04 (+0.0039 against the required +0.03).** The delivered result is A3's; the required margin
  is not reached, and the ablation shows why the stacked runs were worse. A2 scores higher on
  mAP@0.5:0.95 but its EMA head is not portable, and `E0-repeat` alone reaches a higher mAP@0.5.
- **The delivered gain is at the edge of the observed seed spread (D12 audit).** The audit
  re-evaluated the delivered weights and reproduced every metric to the last digit; comparing with
  `E0-repeat` it found A3's mAP@0.5 gain (+0.0038) smaller than the seed-43 E0 gain (+0.0054), and
  its mAP@0.5:0.95 edge over the repeat at +0.00014 - above the repeat, but only by a fraction of
  the observed spread. The audit reads A3 as equivalent to E0 within seed noise, with a
  precision/recall rebalance, not as a demonstrated improvement. Recorded here so "improved" is not
  read as "proven better".
- **AL-07 (not measured).** It needs a manually counted tank clip; no labelled tank footage exists
  yet, and the test split cannot substitute.
- **P4-08 (not met).** Seed and FPS spread exceed 1 % on three of five metrics; §6 carries the table.
- **P4-03 tank fine-tune (blocked).** The snapshot holds no tank images; the half of P4-03 that asks
  for a tank fine-tune cannot start until lane A produces labelled tank frames.
