# GHCN-Daily seal (2026-11-25)

## Inputs

- Final split: the copy held at `/home/developer/custody-hold/ghcnd/final.jsonl` since 05:17 UTC, sha256
  `baae2990306ebed2b0f318df1a3a3c0013e3f02fdfc85261f4377ae6a52962f9`, 1264 lines, 696,782 bytes (the hash committed
  in `6705f17` before calibration). Checked locally and again on the VM after upload. At the author's request the
  seal did not wait for Márcio Martins's hash statement: his hash is compared with this one when it arrives, and a
  mismatch means the evaluation is redone.
- `selection.json` sha256 `800aa3e8…9375` and its 290 states, as merged in `CALIBRATION.md`.
- Evaluator `fe48343`, configuration `configs/official-structured-ghcnd.json`.

## Machine

`g1x2`, the calibration VM that ran the merge: AMD EPYC 7B12, kernel 6.6.159+, snapshot `3e86f47a767ddcf4`
(identical to `selection.json`'s). The final file was uploaded to
`/content/semantic-communication-evaluation/data/ghcnd/splits/final.jsonl` only for this step.

## Command

```
PYTHONPATH=<repo> MPLBACKEND=Agg OMP_NUM_THREADS=1 sembench seal --selection /content/gh/calibrate-merged/selection.json \
  --final <eval>/data/ghcnd/splits/final.jsonl --output runs/ghcnd-sealed --fail-fast
```

## Result

Exit 0 (17:50-17:52 UTC), `warnings: []`. Pending evidence (supply with `report --attestation`): the independent
review of target population / group independence, and of baseline coverage/currentness.

- `runs/ghcnd-sealed/plan.json` sha256 `b80586932f528b1f60eb2c484bdfc2caffb57c4e9387a096e8263593c481affa`
  (plan `sha256` field `db4816a6…fd81`).
- `final_path` `/content/semantic-communication-evaluation/data/ghcnd/splits/final.jsonl` (the VM path),
  `final_sha256` `baae2990…62f9`.
- Split audit: train 2276 groups, calibration 758, final 1264, all structured.
- Power: 420 comparisons (alpha per "better somewhere" comparison 0.00143); best case needs 200 groups for
  robustness (299 for cost), 499 when both systems sit at the target, 18 favorable pairs for robustness; 1264
  available, feasible in both cases.

No final record was opened, decoded or used for anything but `seal`'s own audit. `g1x2` was stopped after the
archive was downloaded and verified; no VM is running. Nothing has run on the final yet.

## Where things are

- `runs/ghcnd-sealed/plan.json` (gitignored), and inside `runs/official-archive/round6/ghcnd-cal/cal-g1x2.tgz.part.*`.
- The final file stays at `/home/developer/custody-hold/ghcnd/`, outside both repositories.
