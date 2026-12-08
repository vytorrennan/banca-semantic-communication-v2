# IoRT round 1 development runs (2026-12-01)

## Settings

- **Code.**
  - Evaluator `4f437d1`, the same bundle as GHCN-1975.
  - Protocols `configs/official-iort-exact.json` (290 profiles) and `configs/official-iort-telemetry.json` (440
    profiles, quantized baselines included), both from semcom commit `beb9677`.
  - 18 IoRT channels, CRC32.
- **Data.** `data/iort-r1/splits/train.jsonl` (240 episodes, 55,528 messages) and `development.jsonl` (751
  messages, one per episode, sha256 `853c7ce2…2008`).
  - The VM data bundle `iortdata.tgz` held only train, calibration, development, the two contracts, the
    provenance and the split audit: no final records and no manifest.
  - The evaluator bundle is `git archive 4f437d1`; semcom is `git archive beb9677` (see
    `controller/bundles.sha256`).
- **VMs.** Three Colab high-RAM CPU VMs, all AMD EPYC 7B12 with 8 vCPU: `i0r1x2`, `i1r1` and `i2r1`. One Intel
  VM (`i0r1`) was rejected and stopped. All 48 shard logs report environment snapshot `fbfa8382781113a0`.
- **Shards.** `sembench develop ... --shard k/24 --fail-fast`, for k = 0..23, per campaign: 16 shard runs per
  VM, 8 at a time. All 48 exited 0. The first finished at 01:04 UTC and the last at 08:03 UTC.
- **Merges.**
  - Shards 8-23 of each campaign were packed, downloaded, verified and uploaded to `i0r1x2` in 20 MB chunks,
    with sha256 matched after reassembly.
  - `sembench develop ... --fail-fast --merge s0 ... s23` ran on `i0r1x2`: exact at about 04:14-04:24 UTC,
    telemetry at about 08:10. Both exited 0.

## Result

Both `--fail-fast` merges passed, each with precheck `problems: []`. The two independent reviews (population
and group independence; baseline coverage) are still listed as missing evidence. They can be supplied later
with `report --attestation`.

Silent errors (an accepted wrong message): **0** in every trial of both campaigns. Clean-channel failures: 0.

| Campaign | Trials | semcom | ldpc5g | polar5g | rs | conv |
|---|---:|---:|---:|---:|---:|---:|
| exact | 3,920,220 | 1,892,520 | 811,080 | 540,720 | 405,540 | 270,360 |
| telemetry | 5,947,920 | 1,892,520 | 1,622,160 | 1,081,440 | 811,080 | 540,720 |

The table below gives the best delivery of any profile per channel, as exact / telemetry. It does not match
message size. The evaluator's size-matched comparison is in `results/iort-*-dev/report.md`, and the calibration
run makes the selection.

| Channel | best conventional | best semcom |
|---|---:|---:|
| cellular-0 | 87.1 / 89.6% | 99.7 / 99.7% |
| cellular-5 | 99.3 / 99.7% | 100 / 100% |
| fading | 97.1 / 97.7% | 100 / 100% |
| packet-loss | 98.3 / 98.4% | 100 / 100% |
| packet-loss-10 | 89.5 / 90.3% | 100 / 100% |
| iot-10 | 97.7 / 98.7% | 99.6 / 99.9% |
| iot-5 | 89.8 / 91.1% | 98.3 / 98.4% |
| iot-0 | 69.2 / 73.5% | 88.3 / 88.4% |
| iot-m5 | 33.3 / 38.0% | 63.0 / 64.1% |
| other 9 (clean, awgn-4/0, wifi-20/15/10/5, cellular-15, cellular-fast-10) | 100% | 100% |

The telemetry contract lifts the quantized baselines by 0.4-4.7 points on the noisy channels, against 0-1.1
for semcom. The ranking is unchanged. Semcom's messages get smaller (for example 4203 → 3469 mean channel uses
for the clean-channel pick).

This is development data: 751 messages, profiles not yet selected, synthetic traffic written by the same author
as the codec (see `SPLIT.md`). The claim comes only from the sealed final.

## Where things are

- `results/iort-exact-dev/` and `results/iort-telemetry-dev/` hold, for each campaign:
  - the merged report and summary;
  - precheck, claims, noise tolerance and provenance;
  - the merge log.
- `runs/official-archive/round8/iort-dev/` (gitignored) holds:
  - `dex-*.tgz.part.*` / `dte-*.tgz.part.*`: the exact / telemetry shards, per VM;
  - `dexm-*` / `dtem-*`: the merged exact / telemetry directories, with observations and states;
  - `SHA256SUMS`, verified after download;
  - `controller/`: the setup, launch, status, watch, pack, download, upload and merge scripts, the bundle
    hashes and the setup logs.
- The same three VMs went on to calibration at 08:24 UTC. The first launch on `i0r1x2` lost its connection
  twice without starting. It was relaunched at 08:30 and checked: 16 queued runs, 8 running.
