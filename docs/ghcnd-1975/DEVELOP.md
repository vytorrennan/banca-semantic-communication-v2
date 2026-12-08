# GHCN-Daily 1975–1999 development run (2026-11-28/29)

## Settings

- Evaluator `4f437d1`, which includes the size-guard fix `2f4f1b4`. Protocol
  `configs/official-structured-ghcnd1975.json` (semcom commit `165331c`): 290 profiles (150 baseline,
  140 candidate), 35 conditions, calibration seed 101, semcom with CRC32.
- Data: `data/ghcnd-1975/splits/train.jsonl` (2412 cells) and `development.jsonl` (804 cells, sha256 `332ad8e4…9a94`).
  The VM data bundle (`ghdata.tgz`, sha256 `336a86e1…1d79`) held only `train`, `development`, `calibration` and
  `provenance.json`: no final records, manifest or station files. The evaluator bundle is `git archive 4f437d1`,
  and semcom is `git archive` of `165331c`'s tree (see `controller/bundles.sha256`).
- Three Colab high-RAM CPU VMs, all AMD EPYC 7B12 with 8 vCPU: `h0r1x5`, `h1r1x2` and `h2r1`. Five Intel VMs and
  two whose setup lost its connection were rejected and stopped. Every shard ran under environment snapshot
  `fbfa8382781113a0`.
- `sembench develop ... --shard k/24 --fail-fast` for k = 0..23, 8 per VM (0-7, 8-15, 16-23), from about
  17:20 UTC on 2026-11-28. All 24 exited 0, the last at 22:34 UTC.
- Shards 8-23 were packed, downloaded, verified and uploaded to `h0r1x5` in 20 MB chunks, with sha256 matched
  after reassembly. Then `sembench develop ... --fail-fast --merge s0 ... s23` ran on `h0r1x5`. The first merge
  launch lost its connection and never started, which I found two hours later. It was relaunched at 00:41 UTC
  on 2026-11-29 and exited 0 at about 00:50.

## Result

The `--fail-fast` merge passed, with precheck `problems: []`. The two independent reviews (population and group
independence, baseline coverage) are still listed as missing evidence, to be supplied later with
`report --attestation`.

Silent errors (accepted wrong message): 0 in all 8,160,600 trials (semcom 3,939,600; ldpc5g 1,688,400;
polar5g 1,125,600; rs 844,200; conv 562,800).

Best delivery of any profile per condition is shown below. It is not size-matched; the evaluator's size-matched
comparison is in `results/ghcnd1975-dev/report.md`. Semcom is at least as high as the best conventional profile
in all 35 conditions, for example cellular 0 dB 89.6% -> 99.3%, 10% packet loss 88.8% -> 100%, block fading
98.1% -> 100%, IoT 0 / -5 / -10 dB 73.4 / 39.2 / 3.4% -> 88.3 / 68.0 / 24.6%.

## Where things are

- `results/ghcnd1975-dev/` holds the merged report, summary, precheck, claims, noise tolerance, provenance and
  the merge log.
- `runs/official-archive/round7/ghcnd1975-dev/` holds:
  - `dev-h0r1x5.tgz.part.aa/ab`: shards 0-7, the merged directory with observations and states, and the merge log;
  - `dev-h1r1x2.tgz.part.aa`: shards 8-15;
  - `dev-h2r1.tgz.part.aa`: shards 16-23;
  - `SHA256SUMS`, verified after download;
  - `controller/`: the setup, launch, status, watch, pack, download, upload and merge scripts, the bundle
    hashes and the setup logs.
- The same three VMs went on to calibration.
