# IoRT round 1 calibration (2026-12-01)

## Settings

- **Same as `DEVELOP.md`:** evaluator `4f437d1`, protocols, bundles and VMs (`i0r1x2`, `i1r1`, `i2r1`, all AMD
  EPYC 7B12). All 48 shard logs report environment snapshot `fbfa8382781113a0`.
- **Data:** `calibration.jsonl`, 750 messages, one per episode, sha256 `659440ff…4d89`.
- **Shards:** `sembench calibrate ... --shard k/24 --fail-fast` for k = 0..23 in each campaign, 16 runs per
  VM, 8 at a time.
  - Launched at about 08:25 UTC. The first launch on `i0r1x2` lost its connection twice before starting;
    it was relaunched at 08:30 and checked.
  - All 48 shards exited 0. The first finished at 10:13 UTC and the last at 17:50 UTC.
- **Merges:**
  - Shards 8-23 were packed, downloaded, verified and uploaded to `i0r1x2` in 20 MB chunks, with sha256
    matched after reassembly. One exact upload failed the reassembly check and was redone.
  - Before each merge, all 24 shard directories were present on `i0r1x2`, each with `rc=0`.
  - `sembench calibrate ... --fail-fast --merge s0 ... s23` exited 0 for both campaigns: exact at about
    14:37-14:47 UTC, telemetry at about 18:15.

## Result

| | exact | telemetry |
|---|---|---|
| `selection.json` sha256 | `af618290993d746f61eb758aed3fa4eef55c0fd339e1f0e8989ef795fd36bf37` | `e3b2f6c2bff07c87cd25b1696ef79efddf2171e8d1ad2ee3754d5efcacaed04e` |
| frozen states (all hashes checked) | 290 | 440 |
| selections / size-matched comparisons | 270 / 216 | 270 / 216 |
| precheck (assumed final groups 1000) | `problems: []` | `problems: []` |
| `size_guard.unseen_jumps` | none | none |
| comparisons with `"met": false` | none | none |
| smallest cost spread over calibration groups | 0.0162 | 0.0021 |
| silent errors | 0 in 3,915,000 trials | 0 in 5,940,000 trials |
| clean-channel failures | 0 | 0 |

Semcom misses its calibration target in 9 selections in each campaign, all on iot-5, iot-0 and iot-m5. No
semcom profile reaches the target there. In the same selections, 105 baseline selections miss theirs. The
two independent reviews (population and group independence; baseline coverage) are still listed as missing
evidence.

## Where things are

- `results/iort-exact-cal/` and `results/iort-telemetry-cal/` hold, for each campaign:
  - `selection.json`;
  - the report and summary;
  - claims, noise tolerance and provenance;
  - the merge log.
- `runs/calibration-iort/io/calibrate-{exact,telemetry}-merged/` (gitignored) holds each `selection.json` with
  its states, kept for the seal. The seal VM restores them at the paths the selections name
  (`/content/io/calibrate-*-merged/`).
- `runs/official-archive/round8/iort-cal/` (gitignored) holds:
  - `cex-*` / `cte-*`: the exact / telemetry shards, per VM;
  - `cexm-*` / `ctem-*`: the merged directories, with observations and states;
  - `SHA256SUMS`, verified after download;
  - `controller/`.

## Next

Seal both campaigns with the copy of `final.jsonl` that Márcio returns (sha256 `e5960e4e…7af7`), on a fresh AMD
VM with snapshot `fbfa8382781113a0`. Stop and report before any final.
