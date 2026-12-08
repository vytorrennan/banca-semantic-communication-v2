# GHCN-Daily calibration (2026-11-25)

## Settings

- Evaluator `fe48343`, protocol `configs/official-structured-ghcnd.json` (semcom `5dbf2da`), the same bundles as
  the development run (`bundles.sha256` in the archive).
- Data: `train.jsonl` (2276 cells) and `calibration.jsonl` (758 cells, sha256 `8d6d2abe…4eca`). VM uploads held
  only `train`, `development`, `calibration` and `provenance.json`.
- Three Colab high-RAM CPU VMs, AMD EPYC 7B12, 8 vCPU: `g1x2` (from the development run), `c1r1x5` (four Intel
  VMs rejected first) and `c2r1`. Snapshot `3e86f47a767ddcf4` on every shard, the same as development.
- `sembench calibrate ... --shard k/24` for k = 0..23, 8 per VM, from about 12:03 UTC; all 24 exited 0 (`c1r1x5`,
  `c2r1` about 16:00 UTC, `g1x2` 17:35 UTC). Shards 8-23 were packed, downloaded, verified and uploaded to `g1x2`
  (sha256 matched); `c1r1x5` and `c2r1` were then stopped.
- `sembench calibrate ... --fail-fast --merge s0 ... s23` on `g1x2`: exit 0 (17:37-17:49 UTC).

## Result

- `selection.json` sha256 `800aa3e824a94440dc0996ce5e7d17f5ab7b5c901c488af5fc9d410912079375`, 290 states,
  420 matched comparisons, precheck `problems: []` (assumed final groups 1000), snapshot digest `3e86f47a767ddcf4`.
- Evidence still listed: the two independent reviews (population/group independence, baseline coverage).
- Silent errors: 0 in all 7,693,700 trials (semcom 3,714,200; ldpc5g 1,591,800; polar5g 1,061,200; rs 795,900;
  conv 530,600).

## Where things are

- `results/ghcnd-cal/`: report, summary, claims, noise tolerance, selection, merge and seal logs.
- `runs/calibration-ghcnd/` (gitignored): the merged directory with observations and states as downloaded.
- `runs/official-archive/round6/ghcnd-cal/`: `cal-g1x2.tgz.part.aa/ab` (shards 0-7, merged directory, merge
  and seal logs, `plan.json`, VM `lscpu`), `cal-c1r1x5.tgz.part.aa` (shards 8-15), `cal-c2r1.tgz.part.aa`
  (16-23), `SHA256SUMS` (verified), `controller/` (launch, status, watch, pack, download, upload, merge and seal
  scripts, setup logs, watch logs). No final records are in any archive.
