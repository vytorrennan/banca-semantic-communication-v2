# GHCN-Daily final run (2026-11-26)

Result: **the primary claim does not hold.** `sembench check` judged 420/420 comparisons and reported
`CLAIM CANNOT HOLD` with one problem; `report` gives robustness NOT_ESTABLISHED and cost NOT_ESTABLISHED. This
GHCN final set is now spent.

## Inputs

- Plan `runs/ghcnd-sealed/plan.json`, sha256 `b80586932f528b1f60eb2c484bdfc2caffb57c4e9387a096e8263593c481affa`
  (see `SEAL.md`).
- Final split: the held copy, sha256 `baae2990…62f9`. That matches the hash committed in `6705f17` and Márcio
  Martins's statement (`docs/custody/2026-11-25-ghcnd-custody.md`). It was checked locally and again on the VM,
  together with the plan and all 290 frozen states, before the first shard. The held copy was deleted at
  21:31 UTC after the archive was verified.
- Evaluator `fe48343`, environment snapshot `3e86f47a767ddcf4`, the same as calibration and the seal.

## Machine and commands

`gf1`: Colab high-mem, AMD EPYC 7B12, 8 vCPU, kernel 6.6.159+.

```
sembench test --plan runs/ghcnd-sealed/plan.json --output /content/gh/final/s<i> --shard <i>/188 --fail-fast
    # i = 0..187, one frozen profile per shard, 8 at a time (xargs -P 8), 19:22-20:47 UTC
sembench check --plan runs/ghcnd-sealed/plan.json s0 ... s187          # exit 3
sembench merge-shards --plan runs/ghcnd-sealed/plan.json --output /content/gh/ghcnd-final s0 ... s187   # exit 0
sembench doctor --output /content/gh/ghcnd-doctor.json                 # exit 0
sembench report /content/gh/ghcnd-final --plan runs/ghcnd-sealed/plan.json --doctor /content/gh/ghcnd-doctor.json  # exit 0
```

All 188 shards exited with status 0 and each wrote its ledger entry. `merge-shards` wrote the plan's
`FINAL_TEST_SPENT.json`. The work was 188 profiles over 549 frozen profile-condition cells, with 1264 final
cells each and test seed 201.

## Result

The failing comparison is semcom vs conv, structured/wifi-15, session 100, budget 1e9, on the size condition:
"saving bound -0.00% is below the allowed increase". The size-matched candidate
`semcom-structured-p8000-r0.5-m1-b4` was compared with `structured-cbor-conv-42f12a4b0b`.

| | semcom p8000-r0.5-m1-b4 | conv 42f12a4b0b |
|---|---:|---:|
| Success on the final (1264 cells) | 100.00% | 99.21% |
| Silent errors | 0 | 0 |
| Channel uses per message, calibration | 1280 on all 758 | 1600 |
| Channel uses per message, final | 1280 on 1261, 2560 on 3 (mean 1283.04) | 1600 |
| Selected cost incl. shared state at session 100, calibration | 1633.76 | 1639.76 (cap) |
| Fractional saving / lower bound, final | 0.18% / -0.0046% | |

Calibration picked a semcom profile only 6 channel uses under the conventional cost. Every calibration message
fit in one frame, so the size guard saw zero spread and asked for no margin ("needed" ~2e-35). On the final,
3 of the 1264 records needed a second frame. That cut the mean saving to 0.18%, and its lower bound fell below
zero, so "never bigger" could not be shown. Success was higher than conv (lower bound on the difference +0.09%).
The failure is in size, not reliability.

Everything else in the robustness claim held. In 11 of the 12 baseline × session families
(conv/ldpc5g/polar5g/rs × sessions 1/100/10000), semcom was non-inferior in all 35 conditions and significantly
better in 9-13 of them. Across all 420 comparisons the candidate had 0 silent errors in 530,880 trials.

Cost claim (secondary): 290 of 420 comparisons supported. The 130 unsupported are concentrated in the IoT
channels (all 6 levels × 12 families), packet-loss-10, cellular-0/5/10, awgn-12 and a few awgn levels. In 48 of
them neither system met the reliability target in calibration.

Pending evidence listed by `report`: the two independent reviews (population and group independence; baseline
coverage and currentness). They would not change the verdict above.

## Evaluator change after this failure

The evaluator's size guard will be changed because of this failure. A guard that sees no cost variation in
calibration currently assumes there is no size risk, and that does not hold when costs come in whole frames.
The change was designed after the final figure "3 of 1264 records needed a second frame" was known. It
applies only to future finals. This final stays spent and `NOT_ESTABLISHED`, and nothing in it is re-judged.
The diagnosis table is `matched_frames.csv` (see `README.md`). Of the six selections with zero calibration
cost variation, this was the only one with an extra frame in development (1 of 758).

## Where things are

- `results/ghcnd-final/`: report.md, summary.json, claims.json, provenance.json, ghcnd-doctor.json and
  final-merge.log (check, merge, doctor and report output).
- `runs/official-archive/round6/ghcnd-final/fin-gf1.tgz.part.aa` (sha256 `8b016a02…950d` in `SHA256SUMS`, verified
  after download). It holds the 188 shard directories with their logs, the merged run (observations sha256
  `281d1a08…f604`, matching provenance), the doctor output, the merge and runner logs, and all 189 ledger files
  (188 shards + merged). `controller/` holds the scripts used and the input hashes.
- `gf1` was stopped after the download; no VM is running.
