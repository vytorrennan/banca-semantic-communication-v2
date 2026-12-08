# GHCN-Daily 1975–1999 seal (2026-12-02)

## Inputs

- **Final split.** The copy held at `/home/developer/custody-hold/ghcnd-1975/final.jsonl` since 2026-11-28
  17:11 UTC: sha256 `f3f32f9d6d5eb2d36045d39968dbfadfc127e85005699fa57438cf594043a6d8`, 1340 lines, 738,431 bytes.
  - This is the hash committed in `2fe87ed` before development, and the hash in Márcio Martins's statement
    (`docs/custody/2026-12-02-ghcnd1975-custody.md`).
  - He sent a statement, not a returned file, so the held copy is used. It was checked locally and again on the
    VM after upload.
- **Selection.** `selection.json` sha256 `ba2d7c68…ffa7` and its 290 states, as merged in `CALIBRATION.md`.
  They were uploaded as `calsel.tgz` (sha256 `8320f752…4974`) to `/content/gh/calibrate-merged/`, the paths the
  selection names. All 290 states were present.
- **Code.** Evaluator `4f437d1`, configuration `configs/official-structured-ghcnd1975.json`. The bundles
  (`eval.tgz`, `semcom.tgz`, `ghdata.tgz`) are the ones used for development and calibration
  (`controller/bundles.sha256`).

## Machine

Seal VM: `s75x3`, a fresh Colab high-RAM CPU VM, AMD EPYC 7B12 with 8 vCPU and kernel 6.6.159+. `s75` (Intel
Xeon) and `s75x2` (setup lost its connection) were rejected and stopped.

Its environment snapshot, computed on the VM, is `fbfa8382781113a0`, identical to `selection.json`'s snapshot.
The data hashes after staging match calibration: train `ba4db08c…`, calibration `f60d1f25…`, development
`332ad8e4…`.

## Command

```
cd <repo> && MPLBACKEND=Agg OMP_NUM_THREADS=1 PYTHONPATH=<repo> sembench seal \
  --selection /content/gh/calibrate-merged/selection.json \
  --final <eval>/data/ghcnd-1975/splits/final.jsonl --output /content/gh/sealed --fail-fast
```

## Result

Exit 0 at 00:31 UTC, `warnings: []`. Two items of pending evidence remain, to be supplied with
`report --attestation`: the independent review of target population and group independence, and the
independent review of baseline coverage and currentness.

- **Plan.** `plan.json` sha256 `f28761b8c0e76cce62e296d62a4e574a8c9c3006f9462240f0b1e78b584b3f1e`; its `sha256`
  field is `1bc4dd55…d8c9`.
- **Final file.** `final_path` is `/content/semantic-communication-evaluation/data/ghcnd-1975/splits/final.jsonl`,
  the VM path that final VMs also use. `final_sha256` is `f3f32f9d…a6d8`.
- **Split audit.** All structured, with the train and calibration hashes as committed:

  | Split | Groups |
  |---|---:|
  | train | 2412 |
  | calibration | 804 |
  | final | 1340 |
- **Power.**
  - 420 comparisons; the alpha per "better somewhere" comparison is 0.00143.
  - In the best case, robustness needs 200 groups and cost needs 299. When both systems sit at the target,
    499 groups are needed, with 18 favorable pairs for robustness.
  - 1340 groups are available, so both cases are feasible.

No final record was opened, decoded or used for anything except `seal`'s own audit. Nothing has run on the final.
`s75x3` was stopped after the plan and log were downloaded, and no VM is running.

## Where things are (gitignored)

- `runs/ghcnd1975-sealed/plan.json`.
- `runs/official-archive/round7/ghcnd1975-seal/` contains:
  - `plan.json` and `seal.log`;
  - `controller/`: setup, seal and check scripts, `calsel.tgz`, bundle hashes, and the setup logs of all three VMs;
  - `SHA256SUMS`.
- The final file stays at `/home/developer/custody-hold/ghcnd-1975/` for the final run and is deleted after it.

## Next

**Final test.** Run on the same machine type and snapshot: `sembench test --plan plan.json --shard i/N ...`,
then `merge-shards`. Afterwards, the author sends Márcio the final hash from `plan.json`. It waits for the
author's go-ahead.
