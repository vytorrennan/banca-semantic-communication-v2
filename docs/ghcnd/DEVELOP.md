# GHCN-Daily development run (2026-11-25)

## Settings

- Evaluator `fe48343`. Protocol `configs/official-structured-ghcnd.json` (semcom commit `5dbf2da`): 290 profiles
  (150 baseline, 140 candidate), 35 conditions, calibration seed 101, semcom with CRC32.
- Data: `data/ghcnd/splits/train.jsonl` (2276 cells) and `development.jsonl` (758 cells, sha256 prefix
  `fe03ed29b4a3`). VM uploads (`ghdata.tgz`) held only `train`, `development`, `calibration` and `provenance.json`;
  no final records, manifest or station files.
- Three Colab high-RAM CPU VMs, all AMD EPYC 7B12, 8 vCPU: `g1x2`, `g3`, `g4` (non-AMD VMs were rejected;
  a fourth VM was refused by Colab 36 times). Environment snapshot `3e86f47a767ddcf4` on every shard.
- `sembench develop ... --shard k/32` for k = 0..31, 8 processes per VM: shards 0-7, 16-23, 24-31 from 05:27 UTC;
  shards 8-15 on `g1x2` from 08:25 UTC after its first eight finished. All 32 exited 0 (last at 11:48 UTC).
- Shards 16-31 were packed, downloaded, verified and uploaded to `g1x2` (sha256 matched), then
  `sembench develop ... --fail-fast --merge s0 ... s31` on `g1x2` (exit 0, 12:00 UTC).

## Result

Merge `--fail-fast` passed; precheck `problems: []`. Evidence still listed: the two independent reviews
(population/group independence, baseline coverage), to be supplied later with `report --attestation`.

Silent errors (accepted wrong message): 0 in all 7,693,700 trials (semcom 3,714,200; ldpc5g 1,591,800;
polar5g 1,061,200; rs 795,900; conv 530,600).

Best delivery of any profile per condition (not size-matched; the evaluator's size-matched comparison is
`results/ghcnd-dev/report.md`): semcom is at least as high as the best conventional profile in all 35
conditions, e.g. cellular 0 dB 90.0% -> 99.6%, 10% packet loss 90.1% -> 100%, IoT 0 / -5 / -10 dB
72.3 / 35.5 / 4.2% -> 88.4 / 67.5 / 26.0%.

## Where things are

- `results/ghcnd-dev/`: merged report, summary, precheck, claims, noise tolerance, merge log (states and
  report.html kept locally, observations only in the archive).
- `runs/official-archive/round6/ghcnd-dev/`: `dev-g1x2.tgz.part.aa/ab` (shards 0-15, merged directory with
  observations, merge log), `dev-g3.tgz.part.aa` (shards 16-23), `dev-g4.tgz.part.aa` (24-31), `SHA256SUMS`
  (verified after download), `controller/` (setup, launch, status, watch, pack, download and merge scripts,
  uploaded bundles and their hashes, setup logs, watch logs).
- `g3` and `g4` were reclaimed by Colab while idle after their shards finished, after their outputs were downloaded.
