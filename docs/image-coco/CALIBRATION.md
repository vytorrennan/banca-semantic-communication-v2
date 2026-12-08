# Image calibration (2026-11-17 06:08 to 2026-11-23 15:24 UTC)

## Settings

- Evaluator `6d11a24` (sembench). Configuration `configs/official-image-coco.json` (deadline_ms 300000, fixed before calibration; see PROBE.md "Deadline timing").
- Data: `data/coco-half/splits/train.jsonl` and `calibration.jsonl` from the evaluator repository.
- Split: `--parts 6 --parts-profiles configs/image-rate13.txt` (the 40 LDPC rate 1/3 profiles). 215 whole profiles plus 40 x 6 parts = 455 units, run as 455 one-unit shards (`--shard i/455`).
- Machines: Colab high-RAM CPU VMs, 8 vCPU AMD EPYC 7B12, kernel 6.6.159+, 4 sembench processes per VM, `OMP_NUM_THREADS=1`, `MPLBACKEND=Agg`, at most 5 VMs at once. Intel VMs were rejected at setup. The same machine type and 4 slots per VM are used for the final test.
- Environment snapshot digest `e5555f80f3c4c6c2` on every VM (checked at setup and on the first line of every shard log; 513 shard-start lines, all the same).
- VMs: 35 VMs over the run (c1 to c35, retries named `cNxM`). Each lives about 24 h; shards running on an expiring VM were cut and resumed with `--resume` from an hourly backup on a new VM. 58 resumed launches; 57 shards have `interruptions.jsonl`. No failures, no SIGKILL, no digest mismatch.
- Controller: `calctl.py` (archived), detached, polling every 10 minutes.

## Merge

```
PYTHONPATH=<repo> sembench calibrate --config configs/official-image-coco.json \
  --train <eval>/data/coco-half/splits/train.jsonl --data <eval>/data/coco-half/splits/calibration.jsonl \
  --track image --output runs/calibration-image --fail-fast --merge runs/cal-image/shards/s0 ... s454
```

Run locally on 2026-11-23 15:27-15:40 UTC (the merge checks the shards' snapshot, not the merging machine's). Exit 0, no `STOPPED_EARLY.json`.

- 2,686,425 observations; 255 trained states; no deadline misses (`deadline_met` false in 0 rows), so no CPU-time losses. Longest encode + decode in any row: 119.5 s (semcom-image-p-1-r0.05-m1-b1), 40% of the 300 s deadline.
- `selection.json` precheck: `problems: []`, assumed final groups 1000.
- 315 matched candidate comparisons (105 each against conv, rs and ldpc5g; sessions 1, 100 and 10000; 35 conditions), size guard met in all.
- Evidence still pending (does not stop fail-fast; supply with `report --attestation`): independent review of target population / group independence, and of baseline coverage/currentness.

| File | sha256 |
|---|---|
| selection.json | 1c9745912caaec2a9d0b747dc230f0ca640099f91d5d182aaba7f5aa4c15cefc |
| summary.json | 3917ffe53ea76d05f6d5f49090f68c2dad1e6f302d431bd45aa998c049db9638 |
| provenance.json | 5e7dc21d9e8d093a3b8b4986e8798e6154f07d616034130bfad1ad9a8dbe2074 |
| noise_tolerance.json | 904b4f78c38a94b1187b79d382f8bfea3ceac7455aa7c07c4431d2f667fbb8ba |

## Where things are (gitignored)

- `runs/calibration-image/`: merged calibration (selection.json, states, report).
- `runs/cal-image/shards/s0..s454` and `.log`: every shard as downloaded (sha256-checked against the VM). `runs/cal-image/backups/`: last live backup of each resumed shard. `runs/cal-image/merge.log`.
- `runs/official-archive/round6/imgcal/`: controller script, setup script, events log, state, unit list, setup and upload logs for every VM, and environment/package dumps from two VMs.

## Next

Seal must run on a VM with the same snapshot (`seal` compares the machine's snapshot with selection.json). Then the final test on the same machine type, 4 slots per VM, with `--shard`/`--parts`/`--resume` and `merge-shards`.
