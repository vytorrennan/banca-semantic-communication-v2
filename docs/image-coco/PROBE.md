# Image timing probe (2026-11-13), before develop

Settings: `configs/official-image-coco.json` (evaluator `532007a`), one channel (AWGN 8 dB, seed 201), the first 8
images of the *training* split (no development or final image), `phase: development`, through the evaluator's own
`experiment.run_profile` (`probe2.py`). Machines: 4 Colab high-RAM CPU VMs (8 vCPU), 2 probes per VM.
Profiles: one per competitor source on LDPC k1024 r1/2 BPSK; targeted JXL on every other FEC; two candidate rates.
Raw rows: `probe-2026-11-13.jsonl`.

Findings:
- Every contract-targeted competitor (JPEG, WebP, AVIF, JXL) met the contract and the 30 s deadline on 8/8.
  Targeted AVIF encoding took 2.6 s per image on these VMs, not ~17 s.
- The three lossless sources miss the deadline on CPU time alone: PNG 3/8 (mean latency 32.5 s, 30.3 s of it
  LDPC decoding), JPEG XL lossless 2/8 (34.7 s), lossless WebP 7/8 (24.3 s). All 8 decoded correctly.
- On the 4-core development machine the same profiles were 5-10x slower (PNG 186 s decode per trial), so
  `deadline_met` for large payloads depends on the hardware.
- Cost of the full grid (990 competitor profiles x 35 channels), at the measured mean of about 8 s per trial:
  develop on 199 images about 16,000 core-hours; calibration on 301 images about 24,000 core-hours.

Decision (project owner, 2026-11-14): no evaluator change. The competitor grid keeps only the four targeted sources
across the full FEC and modulation grid (220 profiles); fixed-quality and lossless sources are dropped, for the reasons
recorded in the protocol's `description`. `deadline_ms` stays 30 s; a targeted competitor that misses it on CPU time
alone stops the run. Development uses a shortlist; calibration runs the full declared grid. Calibration and all final
shards run on one machine type, with `lscpu` recorded per VM and CPU models checked before calibrating.

## Develop attempt 1 (2026-11-14 00:58-06:55 UTC), stopped: evaluator crash in targeted JPEG

`configs/dev-image-coco.json` on 5 Colab high-RAM CPU VMs, all AMD EPYC 7B12 (4 cores x 2 threads; an Intel
Xeon VM was rejected), `SEMBENCH_SHARD=k/5`, 4 workers per VM. Shard 4 stopped as INVALID when a targeted-JPEG
profile raised `OSError: broken data stream when writing image file` (libjpeg "Suspension not allowed here").
The targeted search first tries quality 100, and Pillow 13.0.0 `save(BytesIO, "JPEG", quality=100,
optimize=True, subsampling=0)` fails on 4 of the 199 development images (coco-143572, coco-90891,
coco-167902, coco-149622); reproduced locally with `jpeg_q100_repro.py`. Every shard has targeted-JPEG
profiles, so the run was stopped and all VMs taken down; develop must rerun on the fixed evaluator.

Profiles finished before the stop (38 of 75; parts in `runs/official-archive/round6/imgdev-attempt1/`, not a
result): every one met the deadline on all 6965 trials (p99 latency at most 21 s, candidate r 1/12). On the
clean channel the candidate (r 1/4, r 1/2) and targeted JXL met the contract on 199/199; targeted AVIF on
187/199 (it has no lossless fallback).

The round-6 parts (`runs/official-archive/round6/imgdev-attempt1/`, kept outside git) ran on evaluator `532007a`,
the version with this JPEG bug. They are archived only and are not reused: the bug was fixed in evaluator
`0961e1a` (a larger JPEG output buffer; files that encoded before are byte-identical), which changes the code
hash, so develop restarts from scratch on `0961e1a` with the same shortlist and trimmed grid.

Before the restart, `tools/precheck_images.py` encodes every training, calibration and development image with
all four targeted codecs and reports only which images fail. It was not run on the final images, which are under
custody; with `--pass-fail-only` it prints a single PASS or FAIL line, so the custodian can run it on the final.

## Develop attempt 2 (evaluator `0961e1a`, started 2026-11-14 11:59 UTC)

Pre-check (11:43-11:58 UTC) on 5 Colab VMs, all AMD EPYC 7B12: `tools/precheck_images.py` over the 3500
training, 301 calibration and 199 development images with targeted JPEG, WebP, AVIF and JXL: 4000 images x 4
codecs, 0 failures. Then `configs/dev-image-coco.json` restarted from scratch on the same 5 VMs (`SEMBENCH_SHARD=k/5`,
4 workers each).

### Attempt 2 outcome (stopped 2026-11-16 11:40 UTC, 71 of 75 profiles)

Colab ends a VM about 24 h after it starts. The first five VMs (e1-e5) ended 2026-11-15 ~11:30 UTC; their 60 finished
parts and states were restored to five new AMD EPYC 7B12 VMs (f1-f4, f5x2) and the shards resumed. Those ended
2026-11-16 ~11:30-11:40 UTC with 71 of 75 profiles done. The four still unfinished are LDPC k1024 rate 1/3
(targeted JPEG BPSK and 16-QAM, targeted WebP BPSK and 16-QAM); each had run about 24 h without finishing. The
LDPC rate 1/3 profiles that did finish took about 20 h. A profile cannot be split or checkpointed, so these four
cannot finish on Colab, and calibration (301 images, 1.5x the work) would need about 30-37 h per rate-1/3 profile.
Develop was not gathered; no `develop --fail-fast` verdict exists. Parts are archived in
`runs/official-archive/round6/imgdev-attempt2/` (outside git).

### Deadline: CPU-time losses in attempt 2 (found 2026-11-16)

In attempt 2's 71 profiles, targeted LDPC competitors lost correctly decoded messages to the 30 s deadline through
CPU time alone (deadline missed, contract met, latency minus encode and decode time under 30 s): WebP rate 1/2 BPSK
171 of 6965 trials (2.5%, 10 images), JXL rate 1/3 BPSK 157 (2.3%), JXL rate 1/3 16-QAM 117, WebP rate 1/2 16-QAM
107, AVIF rate 1/3 BPSK 45, and 1-17 in five more profiles. Decoding took 25-60 s on those images; encoding at most
4 s, air time at most 4 s. The candidate also lost trials this way at r 1/20 (13%) and r 1/16 (2.7%). The
evaluator blocks a comparison with such losses, so the deadline was raised (decision 2026-11-16, before calibration).

### Deadline timing (2026-11-16 23:01 - 2026-11-17 02:50 UTC)

Run on the calibration layout: one AMD EPYC 7B12 Colab VM (t1x3), evaluator `2e76f8c`, 4 `sembench develop`
processes (`--shard i/4 --parts 3 --parts-match '*ldpc5g*'`), environment snapshot `13d0f11371a94eae` on all four.
Config `configs/timing-image-ldpc13.json`: targeted JPEG and WebP, LDPC k1024 rate 1/3, BPSK and 16-QAM, plus
candidate r 1/4. Data `timing-dev6.jsonl`: the six development images with the largest targeted-JPEG payloads or
slowest LDPC decodes in attempt 2 (coco-5060, -90891, -78843, -96960, -136033, -122166). Development images were
used because they include the largest of the split: the largest development PNG is 494 KB against 227 KB for
calibration, and both top out at 320x320 pixels. Rows: `timing-2026-11-17.jsonl` (1050 trials).

| Profile | Payload on air (Mbit) | Decode median / max per image (s) | Slowest decode (s) |
|---|---|---|---|
| WebP, rate 1/3, 16-QAM | 2.5-3.6 | 55-87 / 56-101 | 101.3 (coco-5060) |
| WebP, rate 1/3, BPSK | 2.5-3.6 | 53-78 / 54-83 | 83.3 |
| JPEG, rate 1/3, BPSK | 1.0-1.6 | 28-42 / 32-45 | 45.2 |
| JPEG, rate 1/3, 16-QAM | 1.0-1.6 | 28-42 / 32-47 | 46.6 |
| Candidate r 1/4 | 0.6-1.4 | 0.7-1.6 / 0.9-1.9 | 1.9 (latency at most 6.0) |

WebP is slowest because targeted WebP falls back to lossless on these images. Highest latency: 103.6 s.
`deadline_ms` is set to 300000 (about 3 times the slowest decode, at least the required 2 times) for every
system. The protocol `description` records it. Calibration and the final test keep this layout: AMD EPYC 7B12, 4
processes per VM.
