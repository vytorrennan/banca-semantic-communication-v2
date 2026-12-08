# GHCN-Daily 1975–1999 final run (2026-12-02)

**Result.** The primary robustness claim held on the data. It was supported in all 12 baseline × session
families:
- semcom was never worse or bigger in any of the 35 conditions;
- it was significantly better in 8 to 12 of them;
- it had 0 silent errors.

**Formal status.** `report` still gives `NOT_ESTABLISHED`. Its only reasons are the two independent reviews
that are still missing (population and group independence; baseline coverage and currentness). Those can be
supplied with `report --attestation` without rerunning anything. The secondary cost claim is
`NOT_ESTABLISHED` on the data: 332 of 420 comparisons supported. This final set is now spent.

## Inputs

- **Plan.** `runs/ghcnd1975-sealed/plan.json`, sha256 `f28761b8c0e76cce62e296d62a4e574a8c9c3006f9462240f0b1e78b584b3f1e`
  (see `SEAL.md`).
- **Final split.** The held copy, sha256 `f3f32f9d…a6d8`, 1340 lines. It matches:
  - the hash committed in `2fe87ed`;
  - Márcio Martins's statement (`docs/custody/2026-12-02-ghcnd1975-custody.md`).

  Before the first shard, it was checked on the VM together with the plan, all 290 frozen states and the
  environment snapshot.
- **Evaluator.** `4f437d1`. Environment snapshot `fbfa8382781113a0`, the same as development, calibration and
  the seal.

## Machine and commands

The run used `f75r1x2`, a Colab high-mem VM with an AMD EPYC 7B12, 8 vCPU and kernel 6.6.159+. `f75r1` was
Intel and was rejected.

```
sembench test --plan runs/ghcnd1975-sealed/plan.json --output /content/gh/final/s<i> --shard <i>/180 --fail-fast
    # i = 0..179, one frozen profile per shard, 8 at a time, 00:41-02:10 UTC
sembench check --plan runs/ghcnd1975-sealed/plan.json s0 ... s179          # exit 0: 420/420 judged, no failure
sembench merge-shards --plan runs/ghcnd1975-sealed/plan.json --output /content/gh/ghcnd1975-final s0 ... s179   # exit 0
sembench doctor --output /content/gh/ghcnd1975-doctor.json                 # exit 0
sembench report /content/gh/ghcnd1975-final --plan runs/ghcnd1975-sealed/plan.json --doctor /content/gh/ghcnd1975-doctor.json  # exit 0
```

- All 180 shards exited 0, and each wrote its ledger entry.
- `merge-shards` wrote `FINAL_TEST_SPENT.json`, with data `f3f32f9d…a6d8` and plan `1bc4dd55…d8c9`.
- The work covered 180 frozen profiles over 555 profile-condition cells, with 1340 final cells each.
- The merged observations have sha256 `c5d03799…0238`.

## Result

### Robustness (primary)

| Baseline | Session 1 | Session 100 | Session 10000 |
|---|---|---|---|
| conv | supported, better in 12 | supported, better in 11 | supported, better in 11 |
| ldpc5g | supported, better in 8 | supported, better in 8 | supported, better in 8 |
| polar5g | supported, better in 9 | supported, better in 9 | supported, better in 10 |
| rs | supported, better in 12 | supported, better in 12 | supported, better in 11 |

- **Never worse or bigger.** In every family the list `worse_or_bigger_in` is empty, so semcom was not worse
  or bigger in any of the 35 conditions.
- **Size guard.** None of the 420 size-matched comparisons has `met: false`.
- **Silent errors.** The robustness picks had 0 on either side in 562,800 trials.
- **Where semcom was significantly better.**
  - In all 12 families: cellular-0, block fading, packet-loss-10, and iot-5 / 0 / -5 / -10.
  - iot-10 in 10 families, cellular-5 in 9, awgn-m6 in 6.
  - Fewer families for the rest.

The 2000–2024 round failed on one size comparison. There, a profile that calibration saw at zero cost
variation needed a second frame on 3 final records. This round was the first final run since the size-guard
change, and no comparison failed on size.

### Cost (secondary)

332 of 420 comparisons are supported. The 88 unsupported ones are in the hardest channels:
- iot-5, iot-0, iot-m5 and iot-m10: 12 each;
- cellular-0: 9;
- cellular-fast-10: 8;
- iot-10: 8;
- awgn-m6: 6;
- packet-loss-10: 4;
- iot-20: 3;
- packet-loss: 2.

In 36 of the 88, neither system met the reliability target in calibration.

### Pending evidence

`report` lists two independent reviews, and they are the only reasons the primary status is not established:
- baseline coverage and currentness;
- target population and group independence.

`deployment_validation` is `NOT_CERTIFIED`, as on every simulated round.

## Custody after the run

- 03:02 UTC: after the archive was downloaded and verified, the held `final.jsonl` was deleted. Its sha256 was
  checked as `f3f32f9d…a6d8` just before.
- A search of /home and /tmp found no other copy, and the evaluator's data folder holds none.
- The author sends Márcio the final hash recorded in `plan.json`, and he compares it with his copy.

## Where things are

- `results/ghcnd1975-final/` holds `report.md`, `summary.json`, `claims.json`, `provenance.json`,
  `ghcnd1975-doctor.json` and `final-merge.log` (the check, merge, doctor and report output).
- `runs/ghcnd1975-sealed/` (gitignored) holds the plan and the `FINAL_TEST_SPENT` ledgers.
- `runs/official-archive/round7/ghcnd1975-final/` (gitignored) holds:
  - `fin-f75r1x2.tgz.part.aa`, whose sha256 `067847f9…f26b` is in `SHA256SUMS-fin` and was verified after
    download. It contains the 180 shard directories with their logs, the merged run, the doctor output, the
    merge and runner logs, the ledgers and the runner script.
  - `controller/`: the setup, stage, launch, watch, merge and pack scripts, `findata.tgz` (the plan and the
    290 states; no final records), the hashes and the setup logs.
- `f75r1x2` was stopped after the download. No VM is running.
