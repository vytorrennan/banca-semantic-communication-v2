# Results

Official runs of `semantic-communication-evaluation` (commit `2a7e2cb`, structured on `4096cf7`,
third text attempt on `c3dddc4`, fourth on `b06e7e1`: size-matched robustness selection, intersection-union tests,
noninferiority margin 0.02). Calibrate, seal and final test
used the evaluator's own code. Profiles were executed in parallel shards on identical Colab VMs
(`tools/official.py`), with snapshots verified equal, and every final holdout was fresh and used once.
The raw evaluator outputs (`claims.json`, `report.md`, `report.html`, `summary.json`, plans) are in
`results/<track>/`.

Competitors: 5G LDPC, 5G polar (text and structured only), convolutional/Viterbi and Reed-Solomon,
each with its best source codec, 1-3x repetition and BPSK/16/64/256-QAM, re-selected per channel
(ideal link adaptation). Turbo was excluded at the user's request. Channels: clean, BSC, AWGN 16 to
-6 dB, burst, packet loss, block fading, and cellular (incl. 120 km/h), Wi-Fi and IoT link ladders
(35 conditions; audio uses 11 of them, preregistered for compute).

## Status

Every track reports `NOT_ESTABLISHED`. The GHCN-Daily structured final (2026-11-26) also failed its primary claim on its own terms, on size in one cell; that final is spent. For text attempt 4 the only remaining reasons are the two independent reviews (baseline review, population/independence review), which can be supplied after the run with `report --attestation`; final-test custody was arranged before the run. The v0.02 audio run is in the same position: custody arranged before the run, only the two reviews pending. The old audio run and Beijing lack custody, which cannot be arranged afterwards, so they stay `NOT_ESTABLISHED`. Beijing is not rerun: all 1461 days of the dataset have been used, and only 366 were never in a final, development or calibration set, below the 499 the evaluator needs. A scan of its final found no late competitor messages (3,781,400 trials, all `deadline_met`). In every track the listed reasons include three attestation
fields only an independent party can provide (baseline review, final-test custody,
population/independence review). The robustness claim itself, per competitor and session length:

| Track | Final groups | Robustness blocks supported | Where it fails |
|---|---|---|---|
| Audio (Speech Commands v0.02, SNR >= 20 dB contract; Opus and FLAC competitors; `48c1719`) | 764 never-used speakers | **9 / 9** | nowhere; noninferior in all 11 conditions, significantly better in 4-6 per block, and at least 17% smaller (see below) |
| Audio (speech, SNR >= 20 dB contract), old run on mini Speech Commands | 1000 speakers | **9 / 9**, weaker than it looks | competitors could not meet the contract even on a clean channel (89.5%): they only had Opus 64 kbps, which misses 20 dB SNR on about 1 clip in 9. No custody. Being redone on Speech Commands v0.02 with FLAC competitors |
| Text (SMS, exact), attempt 4 (final, CRC32, `b06e7e1`) | 1000 messages | **12 / 12** | nowhere; noninferior in all 35 conditions and significantly better in 8-13 per block (see below) |
| Text (SMS, exact), attempt 3 | 1001 messages | **0 / 12** | "not bigger" only: in 88 cells the size-matched profile's saving bound is 0 to -4.6% (median -1.5%); delivery is noninferior in every cell (see below) |
| Structured (Beijing air-quality telemetry, exact JSON) | 584 days | **12 / 12** | nowhere; significantly better in 6-11 conditions vs every competitor |
| Structured (GHCN-Daily station-day records, exact; CRC32; `fe48343`) | 1264 cells | **11 / 12** | size only, one cell: conv, Wi-Fi 15 dB, session 100. The size-matched profile's saving bound is -0.0046%; its delivery was 100% vs 99.21%. Final spent, `NOT_ESTABLISHED` (see below) |

## Text attempt 4 (final, on `b06e7e1`)

Robustness is supported in **12 of 12** blocks (4 competitors x 3 session lengths). `claims.json` gives
`NOT_ESTABLISHED` for two reasons only, the two independent reviews that are still pending. Raw outputs are in
`results/text4-final/`.

- **Delivery:** semcom is noninferior in all 35 conditions against every competitor. The lowest bound on
  the delivery difference in any of the 420 comparisons is -0.0056 (margin -0.02). It is significantly more
  reliable in 13 conditions per block vs RS, 12 vs convolutional, 11 vs 5G polar and 8 vs 5G LDPC. The
  conditions where it wins against everyone are cellular 0 dB, block fading, IoT 5 to -10 dB and packet loss
  2% and 10%.
- **Size:** in the 360 cells where the competitor reaches the target, the lowest one-sided bound on the
  size saving is +0.4% (median +8.5%), so semcom is never bigger. In the other 60 cells the competitor cannot
  reach the target at any size, and semcom is within the largest size it was offered.
- **Silent errors:** none in 325,000 semcom trials or in any baseline. No competitor delivered late.
- **Cost claim** (smallest size reaching 99% per condition): supported in 252 of 420 comparisons, not
  the primary claim.
- **What changed since attempt 3:** CRC32 replacing CRC16 (the silent-error fix below), and the
  evaluator's size safety gap, which only lets calibration freeze profiles with enough size headroom
  for a 1000-message final. The system's source model and PHY are otherwise the same.
- **Custody:** Márcio Martins held the final set from 2026-11-07, before calibration; the run used the copy
  he returned, with a matching hash. After the run he compared the hash in `plan.json` with his copy and
  reported a match on 2026-11-13 (`docs/custody/2026-11-07-custody.md`).

Limits of this result: the final messages were in the training sets of earlier attempts (not of this
model), see `docs/EVALUATION.md`. The tested model was trained only on `splits-v4/train.jsonl`, which shares no
group and no identical message with the final set. Groups are exact-content, so near-duplicates can cross the
split: measured after the run, 4 of the 1000 final messages equal a training message once case, digits and
spacing are ignored, and 37 share a run of 8 words with one (mostly spam templates); it is the fourth text attempt on the same population; and it is a
simulated-channel result (`deployment_validation: NOT_CERTIFIED`).

## Structured on GHCN-Daily (final, on `fe48343`)

**Result: `NOT_ESTABLISHED`. The primary claim failed on size, and this final is spent.** `sembench check` judged
420/420 comparisons and returned `CLAIM CANNOT HOLD` with one problem. Robustness held in 11 of 12 blocks. The
failing block is conv at session 100, in one cell, Wi-Fi 15 dB: "saving bound -0.00% is below the allowed
increase". The run itself was clean: 188 shards on one AMD VM with the calibration snapshot, all exit 0, then
`check`, `merge-shards`, `doctor` and `report`. Raw outputs are in `results/ghcnd-final/`, and the run is
documented in `docs/ghcnd/FINAL.md`.

- **Population:** GHCN-Daily station-day records (5056 cells from one fetch on the evaluator recipe, one record
  per group, records within 1000 km kept at least 7 days apart). Split 0.45/0.15/0.15/0.25; the final is 1264
  cells. Protocol `configs/official-structured-ghcnd.json`, CRC32, `planned_final_groups` 1000.
- **Why it failed:** in that cell, calibration froze `semcom-structured-p8000-r0.5-m1-b4` at 1633.76 uses
  against the competitor's 1639.76, a margin of 6 uses (0.37%). Every calibration record fit in one 1280-use
  frame, so the size guard measured no cost variation and required no margin. On the final, 3 of 1264 records
  needed a second frame. That cut the mean saving to 0.18%, with a lower bound of -0.0046%. The guard treats
  "no cost variation in calibration" as "no size risk", which does not hold when costs come in whole frames.
  This is an evaluator gap, and the fix is being decided on the evaluator side.
- **Delivery and silent errors (diagnostic only, not a claim):** noninferior in all 35 conditions in the
  other 11 blocks, and significantly more reliable in 9-13 conditions per block. In the failing cell itself,
  delivery was 100% vs 99.21%. Semcom accepted no wrong message in 530,880 trials across the 420 comparisons.
  These numbers come from a failed final and do not establish anything.
- **Cost claim** (secondary): supported in 290 of 420 comparisons.
- **Custody:** Márcio Martins received the final file before calibration. At the author's request the seal
  did not wait for his statement. It arrived before the final run with the matching hash (`baae2990…62f9`,
  committed in `6705f17`), see `docs/custody/2026-11-25-ghcnd-custody.md`. The held copy was deleted after
  the run.

## Audio on Speech Commands v0.02 (final, on `48c1719`)

Robustness is supported in **9 of 9** blocks (RS, 5G LDPC and convolutional, each at 3 session lengths).
`claims.json` gives `NOT_ESTABLISHED` only for the two pending independent reviews. Raw outputs are in
`results/audio5-final/`, setup in `docs/EVALUATION.md`.

- **Population:** Speech Commands v0.02, the 8 words of mini Speech Commands, one clip per speaker. The final
  holds 764 speakers never used in this project, mostly contributors who appear only in v0.02. Training,
  calibration and development include speakers used in earlier campaigns.
- **Competitors:** Opus 64 kbps and FLAC, each across the RS, LDPC and convolutional grid with BPSK x1/x3 and
  16/64/256-QAM. FLAC was added after the first development run, because Opus alone missed the 20 dB contract
  on about 1 clip in 9 even on a clean channel (`docs/audio-v002/BASELINE_REVIEW_NOTES.md`). With FLAC the
  competitors reach the target, so 90 of 99 cells compare against a competitor at the target.
- **Delivery:** noninferior in all 11 conditions against every competitor. The lowest bound on the delivery
  difference is -0.0048 (margin -0.02). Significantly more reliable in cellular 5 dB, block fading, IoT 10 dB
  and 2% packet loss against every competitor, in AWGN -3 dB against two, and in burst against one.
- **Size:** in the 90 paired cells the lowest one-sided bound on the size saving is +17% (median +68%).
- **Silent errors:** none in 19,100 semcom trials. No competitor delivered late.
- **Cost claim:** supported in 80 of 99 comparisons, not the primary claim.
- **Custody:** Márcio Martins held the final manifest from 2026-11-10, before calibration. The run used the
  copy he returned, with a matching hash; after the run he compared the hash in `plan.json` with his copy and
  reported a match on 2026-11-13 (`docs/custody/2026-11-10-audio-custody.md`). The clips themselves are
  public, so custody pins which clips were used rather than keeping them unseen.

Limits: a simulated-channel result (`deployment_validation: NOT_CERTIFIED`). The question to the baseline
reviewer about a lossy waveform codec near 20 dB is open. Calibration ran as five profile shards gathered for one
evaluator `calibrate --fail-fast` run (`docs/EVALUATION.md`).

## The four text attempts

Each used a fresh final holdout that never overlapped the earlier ones, and each was used once.

| # | Evaluator | Final data | Selection rule | Merge | Outcome |
|---|---|---|---|---|---|
| 1 | before `2a7e2cb` | `sms/splits-final`, 542 messages | cheapest profile at target (cost-claim selection reused for robustness) | `tools/official.py` | `NOT_ESTABLISHED`; noninferiority failed narrowly in some cellular/Wi-Fi cells. The evaluator's robustness selection was fixed afterwards because it judged the candidate at the cost-claim selection. Spent. |
| 2 | `2a7e2cb` | `sms/splits-v2`, 999 messages | size-matched, ties to the cheapest | `tools/official.py` | `NOT_ESTABLISHED`; robustness 9/12; the only failing cell was cellular 120 km/h 20 dB at session 100 (vs conv, LDPC, RS), where the cheapest tied profile delivered ~98-99%. Spent. |
| 3 | `c3dddc4` | `sms/splits-v3`, 1001 messages | size-matched, ties to the largest within the size cap | evaluator `test --shard` (200 shards) + `merge-shards` | `NOT_ESTABLISHED`; robustness **0/12**. Announced as the last text attempt; the owner later approved a fourth. |
| 4 | `b06e7e1` | `sms/splits-v4`, 1000 messages | size-matched with the size safety gap; CRC32 | evaluator `test --shard` (208 shards) + `sembench check` + `merge-shards` | robustness **12/12**; `NOT_ESTABLISHED` only for the two pending reviews |

Attempt 3 fixed the delivery problem of attempt 2: no comparison has a delivery lower bound
below -0.009 (margin 0.02), including cellular 120 km/h, and semcom is significantly more reliable in
7-12 conditions per block. Every failure is the "not bigger" test. Breaking ties toward the largest
profile under the size cap picks a semcom profile whose calibration size sits just under the
competitor's, so on fresh data its one-sided bound on the size saving lands slightly below zero
(0 to -4.6%, 88 cells, including clean and BSC). Only the selection rule changed between attempts 2
and 3; the system did not. The cost claim (smallest size reaching 99% per condition) was
supported in 225 of 420 comparisons. All raw outputs are in `results/text3/`, and attempt 2's are in
`results/text/`.

## What the numbers say (deployed link: prior shared over 10,000 messages)

"Smaller" is the evaluator's lower confidence bound on the size saving against the most reliable
conventional choice in that condition.

**Audio**: conventional Opus 64 kbps misses the 20 dB SNR contract on ~10% of clips even on a clean
channel. Ours meets it on 98.8-100% everywhere, at 91-98% fewer channel uses.

| Condition | Best conventional | semcom |
|---|---|---|
| Clean | 89.5% (34,510 uses) | 100% (1,583 uses) |
| Block fading | 22.8% | 98.8% |
| 2% packet loss | 42.2% | 100% |
| Cellular 5 dB | 76.1% | 99.7% |
| IoT 10 dB | 39.6% | 99.8% |

**Text** (attempt 2 holdout; attempt 3 froze the same system): same delivery as conventional (99.5-100%) on clean, BSC, AWGN 16 to -6 dB and Wi-Fi,
at 53-89% fewer channel uses; far more reliable where conventional links break down.

| Condition | Best conventional | semcom |
|---|---|---|
| Cellular 0 dB | 89.9% | 97.8% (>= 56% smaller) |
| 10% packet loss | 89.0% | 99.6% (>= 59% smaller) |
| IoT 0 / -5 / -10 dB | 71.7 / 37.5 / 3.5% | 85.6 / 65.0 / 26.7% |

**Structured** (the claim is about Beijing multi-site air-quality telemetry, one hourly station
record per day, 2013-2017; chronological split, final = the latest 584 days). Same or better
delivery than conventional in every condition and session length:

| Condition | Best conventional | semcom, no shared prior (session 1) | semcom, deployed prior (session 10000) |
|---|---|---|---|
| Clean / AWGN 16 to -6 dB / BSC | 100% | 99.8-100%, >= 16-62% smaller | 99.5-100%, >= 84-94% smaller |
| Block fading | 97.3% | 100%, >= 88% smaller | 100%, >= 93% smaller |
| 10% packet loss | 91.6% | 100%, >= 76% smaller | 100% |
| Cellular 0 dB | 89.2% | 99.8%, >= 54% smaller | 98.8% |
| IoT 0 / -5 / -10 dB | 76.2 / 39.4 / 2.2% | 92.5 / 65.4 / 26.7% | 88.4 / 66.3 / 27.2% |

Where conventional misses the 99% target at every size (e.g. cellular 0 dB, IoT 5-10 dB), "not
bigger" is judged against the largest option it was offered, so the deployed-prior saving bound can
be negative there while the cell still passes.

Two earlier structured holdouts on UCI household power telemetry are spent and reported as such:
the first (504 days, old selection rule) was stopped when the evaluator changed and has no result;
the second (656 days) was `NOT_ESTABLISHED` with 2/12 robustness blocks (1-2 point lower delivery in
moderate conditions). What changed for the Beijing run, decided on the development split before
calibrating: records with an unknown schema are coded as compact JSON (no-prior payload 153 -> 124 B),
the exported state header is binary (no-prior state 74 -> 20 B, which matters when it is charged
per message), and calibration uses two noise realizations per group, so a profile that fails 1-1.5%
no longer looks perfect on calibration and gets frozen.

## Known limitations

- **Tiny messages have little diversity.** A telemetry record compresses to ~70-110 bits, so even a
  low-rate code occupies only a few OFDM symbols and can sit in one multipath fade. In the power run
  this showed up as 1-2 point lower delivery in some cells; with accurate calibration the Beijing
  run chose enough margin. Failures are almost always CRC-rejected (see silent errors below).
- **Size-matched selection is sensitive to the tie-break.** Ties to the cheapest (attempt 2) can freeze
  a profile that delivers ~98-99% on fresh data. Ties to the largest within the size cap (attempt 3)
  freeze a profile at the cap, which then fails "not bigger" through sampling noise in the size
  estimate. Both are evaluator choices; a size cap with some slack would avoid the second. Evaluator `ee4e891` addresses this with a size safety gap, not yet tested on a final.
- **Silent errors (results up to attempt 3).** All results above used CRC16. In attempt 3, 467 failed
  decodes were accepted as a wrong message against 818,562 rejected, a ratio of 5.71e-4, about 38 times
  the 1.5e-5 a 16-bit check would let through (attempt 2: 412 / 822,275, baselines: none). They occur in
  every condition, and the ratio is flat across block count and modulation. Two causes were found:
  the list decoder checks the CRC on every path, so a failed decode passes with probability about
  L x 2^-w, measured on pure noise for L = 1 to 32 (L = 32 with 16 bits predicts 4.88e-4, about 85% of
  the observed ratio); and a zero-initialised CRC accepted an all-zero word, so erased input could decode
  as valid. **The remaining ~15% was not separately explained.** The check is now CRC32 with all-ones init
  and final inversion, and the extra bits count toward size. With L = 32 it is worth about 27 bits, an
  expected 7.5e-9 per failed decode. Attempt 4 development and calibration show 0 silent errors (278,195
  rejected in development alone, where the old ratio predicts about 159). That rules out the old
  rate, not a rate as low as 7.5e-9. Audio has not been rerun with CRC32. Beijing was rerun on its development split only (2026-11-24, `docs/structured-next/BEIJING-CRC32-DEV.md`): 0 silent errors against 307,506 rejected semcom decodes, where the CRC16 ratio predicts about 176; the Beijing final result itself is still the CRC16 one.
- **Old audio run.** `NOT_ESTABLISHED`: it had no independent custody and predates the silent-error and
  late-message checks (a later scan found no late competitor messages). Its competitors only had Opus 64 kbps,
  which reached 89.5% delivery on the clean channel, so its 9/9 was largely a codec mismatch, not a coding
  win. Its data came from my re-extraction script, because the evaluator's old `speech` recipe saved clips by
  bare file name and overwrote clips of the same speaker and take under other words (fixed in evaluator
  `015f77b`). The clips are byte-identical to Speech Commands v0.01.
- **Images**: the official image run was infeasible. No fixed lossy setting meets PSNR 30 / SSIM 0.95
  on 99% of COCO images, so the conventional link must send lossless JPEG XL (~100 KB, ~100 s per
  trial). Development measurement only: contract-targeted coding is 16.9 KB vs 112.8 KB lossless WebP
  at 320x240, meeting the contract on 60/60 images.
- Spent holdouts, never reused: three text finals (above), two power-telemetry structured finals and the GHCN-Daily structured final (2026-11-26).
- How the finals were merged: the second text attempt and the power-telemetry and Beijing structured
  finals were split across VMs and merged by this project's `tools/official.py` (`test --merge`, or
  `finish` after an out-of-memory merge), so their merge relied on that script's checks (identical
  snapshots, each profile exactly once, ledger spent first) rather than the evaluator's. The audio
  final was merged the same way. Those merges were not covered by the evaluator's own checks. The third text attempt used the
  evaluator's `test --shard 200` and `merge-shards`, which verify the plan, data, assignment and
  observation hashes of every shard (`results/text3/provenance.json`).
- Calibration for every track ran the evaluator's `runner.calibrate` with its `execute` step
  parallelized by `tools/official.py` (same `run_profile` per profile); the evaluator has no sharded
  calibration.
- Audio LDPC uses 20 decoding iterations (preregistered; 50 takes ~22 s per message on CPU).
