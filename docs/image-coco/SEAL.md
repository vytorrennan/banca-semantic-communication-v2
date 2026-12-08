# Image seal (2026-11-24)

## Inputs

- The final manifest came back from Márcio Martins with a matching hash (`docs/custody/2026-11-13-image-custody.md`):
  sha256 `e333cd5065b837cfc17c9a599b42fc1f0fab453b44e256e3e3b834ea2bf17da7`, 1000 lines, 1,090,668 bytes.
- `runs/calibration-image/selection.json` (sha256 `1c974591…cefc`) and its 255 states, as merged in `CALIBRATION.md`.
- Evaluator `6d11a24`, configuration `configs/official-image-coco.json`.

## Machine

One Colab high-RAM CPU VM, set up the same way as the calibration VMs (same evaluator and repository bundles,
venv from `requirements-cpu.lock`). Intel VMs were rejected: `seal1` and `seal1x3` were Intel Xeon, and `seal1x2`
lost its connection during setup. `seal1x4`: AMD EPYC 7B12, kernel 6.6.159+. Uploaded: the train, calibration and final
manifests and their 4801 images (tar sha256 prefix `6a69a0ce26fa7c5f`; manifests `7f2ec04a92e0`, `b6487659cd3f`,
`e333cd5065b8`), plus `selection.json` and the states. Snapshot digest on the VM: `e5555f80f3c4c6c2`, identical to
`selection.json`'s snapshot (same as every calibration VM).

## Command

```
PYTHONPATH=<repo> MPLBACKEND=Agg OMP_NUM_THREADS=1 sembench seal --selection runs/calibration-image/selection.json \
  --final <eval>/data/coco-half/splits/final.jsonl --output runs/image-sealed --fail-fast
```

## Result

Exit 0, `warnings: []`. Pending evidence (supply with `report --attestation`): the independent review of target
population / group independence, and of baseline coverage/currentness.

- `runs/image-sealed/plan.json` sha256 `034a416d737a404ad4b4351fefa8c114bb8f3dc9f8c0c5f238f31d6d82db1f3a`.
- `final_path` `/content/semantic-communication-evaluation/data/coco-half/splits/final.jsonl` (the VM path; final VMs use
  the same layout), `final_sha256` `e333cd50…7da7`.
- Split audit: train 3500 groups, calibration 301, final 1000, all image, no leakage.
- Power: 315 comparisons; best case needs 200 groups for robustness (299 for cost), 499 when both systems sit at the
  target; 1000 available, feasible in both cases.

## Where things are (gitignored)

- `runs/image-sealed/plan.json`.
- `runs/official-archive/round6/imgseal/`: `seal.log`; `controller/` (setup and seal scripts, the uploaded bundles
  `eval.tgz`, `semcom.tgz`, `calsel.tgz`, `bundles.sha256` including the image tar, setup output and seal-run JSON);
  `vm-logs/` (setup and upload logs of all four VMs); `vm-env/seal1x4.txt` (lscpu; the package listing failed
  because the venv has no pip, but the snapshot digest, which covers the environment, matched calibration).
- The VM was stopped after the download.

## Next

The final test: same machine type, 4 slots per VM, `sembench test --plan plan.json --shard i/N --parts ... --resume`,
then `merge-shards`. After it, the author sends Márcio the final hash from `plan.json`.
