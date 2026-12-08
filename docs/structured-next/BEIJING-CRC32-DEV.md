# Beijing CRC32 development check (2026-11-24, development only)

The Beijing structured final ran with CRC16. semcom now uses CRC32 (all-ones init, final inversion). This run
checks the CRC32 code on Beijing's **development** split only. It is not a new Beijing result: no final data
was used, and Beijing cannot have another final (see `PROPOSAL.md`).

## Settings

- Evaluator `6d11a24`. Config `configs/dev-structured-beijing-crc32.json`: `official-structured.json` unchanged
  except the campaign id (`semcom-dev-structured-beijing-crc32`) and description. 290 profiles, 35 conditions,
  calibration seeds [101, 102].
- Data: `data/beijing/splits/train.jsonl` (366 days, sha256 prefix `f333accb3c0a`)
  and `development.jsonl` (219 days, `9dfac62bfc8b`); the same on the VM.
- One Colab high-RAM CPU VM `bj1` (AMD EPYC 7B12, 8 vCPU, 50 GB). Snapshot digest `e5555f80f3c4c6c2`.
- `sembench develop ... --shard k/8` for k = 0..7, 8 processes at once (16:41-21:09 UTC, all exit 0), then
  `sembench develop ... --fail-fast --merge s0 ... s7` (exit 0). `tools/official.py develop` does not run on
  `6d11a24` (`parallel_execute() got an unexpected keyword argument 'units'`) and was not used.

## Result

Merge `--fail-fast` passed; precheck `problems: []`. Only the three evidence items every development run lists
(custody, the two reviews). No trial missed its deadline.

Silent errors (accepted as a wrong message), all 2,222,850 trials:

| Family | Trials | Rejected | Accepted wrong |
|---|---:|---:|---:|
| semcom | 1,073,100 | 307,506 | 0 |
| ldpc5g | 459,900 | 178,954 | 0 |
| polar5g | 306,600 | 139,626 | 0 |
| rs | 229,950 | 130,521 | 0 |
| conv | 153,300 | 68,900 | 0 |

With the CRC16 ratio measured in text attempt 3 (5.71e-4 per rejected decode), about 176 silent errors would be
expected here. Zero rules out that rate; it does not measure a rate as low as the 7.5e-9 expected for CRC32.

Best delivery of any profile per condition (not size-matched; the size-matched comparison is the evaluator's
`report.md`): semcom is at least as high as the best conventional profile in all 35 conditions, e.g. cellular 0 dB
90.4% -> 100%, 10% packet loss 89.5% -> 100%, IoT 0 / -5 / -10 dB 75.3 / 34.7 / 4.6% -> 93.2 / 63.5 / 23.7%.

## Where things are

- `results/beijing-crc32-dev/`: merged report, summary, precheck, states, `silent_errors.json` (observations
  left in the archive).
- `runs/official-archive/round6/beijing-crc32-dev/`: `bj.tgz.part.aa` (all 8 shard directories and logs plus the
  merged directory with its 2.2 GB observations; sha256 in `SHA256SUMS`, verified after download) and `controller/`
  (setup, launch, watch, merge and analysis scripts, uploaded bundles, watch log). VM stopped after the download.
