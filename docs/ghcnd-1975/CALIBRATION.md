# GHCN-Daily 1975–1999 calibration (2026-11-29)

## Settings

- Same evaluator (`4f437d1`), protocol (`configs/official-structured-ghcnd1975.json`), bundles and VMs as
  `DEVELOP.md`: `h0r1x5`, `h1r1x2` and `h2r1`, all AMD EPYC 7B12, environment snapshot `fbfa8382781113a0` on every
  shard. Data: `calibration.jsonl` (804 cells, sha256 `f60d1f25…f79f`), calibration seed 101.
- `sembench calibrate ... --shard k/24 --fail-fast` for k = 0..23, 8 per VM, from about 00:55 UTC. All 24 exited 0;
  the last two on `h0r1x5` finished at about 07:00 UTC.
- Shards 8-23 were packed, downloaded, verified and uploaded to `h0r1x5` in 20 MB chunks, with sha256 matched
  after reassembly. Before the merge, all 24 shard directories were present there, each with `rc=0`.
- `sembench calibrate ... --fail-fast --merge s0 ... s23` on `h0r1x5`: exit 0 (07:06-07:21 UTC).

## Result

- `selection.json` sha256 `ba2d7c68bf7345c40e14aae91471d4ed5ffe95a5e3aad1ed2ad970763586ffa7`, with 290 frozen
  states (all hashes checked), 525 selections and 420 size-matched comparisons. Snapshot `fbfa8382781113a0`.
- Precheck: `problems: []` (assumed final groups 1000). The two independent reviews are still listed as
  missing evidence.
- Size guard (evaluator `2f4f1b4`): **no selection carries `size_guard.unseen_jumps`**. Every one of the 420
  size-matched semcom picks had cost variation across the calibration groups (smallest spread 0.0020), so the
  rule for never-varying costs did not apply. **No comparison has `"met": false`.**
- Silent errors (accepted wrong message): 0 in all 8,160,600 trials.

## Where things are

- `results/ghcnd1975-cal/` holds `selection.json`, the report, summary, claims, noise tolerance, provenance and
  the merge log.
- `runs/calibration-ghcnd1975/gh/calibrate-merged/` (gitignored) holds `selection.json` and its 290 states, kept
  for the seal at the same paths the selection names on the VM (`/content/gh/calibrate-merged/`).
- `runs/official-archive/round7/ghcnd1975-cal/` holds:
  - `cal-h0r1x5.tgz.part.aa/ab`: shards 0-7, the merged directory with observations and states, and the merge log;
  - `cal-h1r1x2.tgz.part.aa`: shards 8-15;
  - `cal-h2r1.tgz.part.aa`: shards 16-23;
  - `SHA256SUMS`, verified after download;
  - `controller/`.
- All three VMs were stopped after the archive was verified. No VM is running.
