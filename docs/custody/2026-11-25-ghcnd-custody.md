# Custody of the GHCN-Daily final set

File: `data/ghcnd/splits/final.jsonl` (1264 lines, one station-day cell per group, 696,782 bytes),
sha256 `baae2990306ebed2b0f318df1a3a3c0013e3f02fdfc85261f4377ae6a52962f9`. Each line is one final record. The hash
was committed in `6705f17`, before the protocol, development and calibration.

## Timeline

| When | What |
|---|---|
| 2026-11-25 01:26 UTC | The split was committed on evaluator `fe48343` (see `docs/ghcnd/SPLIT.md`, commit `6705f17`). |
| 2026-11-25, before 05:17 UTC | The author sent `final.jsonl` to Márcio Martins. |
| 2026-11-25 05:17 UTC | The final file, the full manifest and the old archive tar were moved out of both repositories to `/home/developer/custody-hold/ghcnd/`. |
| 2026-11-25 17:50-17:52 UTC | `sembench seal --fail-fast` on VM `g1x2`, using the held copy (hash checked locally and on the VM). At the author's request the seal did not wait for the statement. `plan.json` records final sha256 `baae2990…62f9` (see `docs/ghcnd/SEAL.md`). |
| 2026-11-26, about 19:17 UTC | The author relayed Márcio's statement below to Claude (the time Márcio sent it was not reported). His hash matches the committed hash and the one in `plan.json`. |
| 2026-11-26 19:18 UTC | The full manifest (`ab28b47c…0284`) and the old archive tar that contained it (`9cffedd3…385b`) were deleted from `/home/developer/custody-hold/ghcnd/`. The held `final.jsonl` is kept there only to upload to the final-run VMs and is deleted after the final run. |
| 2026-11-26 19:22-20:47 UTC | Final run on VM `gf1` (see `docs/ghcnd/FINAL.md`). |
| 2026-11-26 21:31 UTC | After the final archive was downloaded and verified, the held `final.jsonl` was deleted (sha256 checked as `baae2990…62f9` just before). A search of /home and /tmp found no other copy. |
| After the final run | The author sends Márcio the final-set hash recorded in `plan.json`; he compares it with his copy. |

## Statement, verbatim (Portuguese)

> Eu, Márcio Martins, declaro que não possuo vínculo ou relação com o projeto, recebi o arquivo final.jsonl e obtive o seguinte hash:
>
> baae2990306ebed2b0f318df1a3a3c0013e3f02fdfc85261f4377ae6a52962f9
>
> Declaro também que não foi realizado qualquer alteração no arquivo

## English translation (by Claude, not part of the statement)

> I, Márcio Martins, declare that I have no link to or relationship with the project, that I received the file final.jsonl and obtained the following hash: baae2990…62f9. I also declare that no change was made to the file.

## What this does and does not show

It fixes the final records in advance and gives an outside witness of the copy used at seal time. It does not
make the records secret: they are public NOAA observations, and the evaluator's recipe can rebuild them
(`ghcnd-raw.tar`, `by_station/` and the inventory are kept as the exact-rebuild copy and are never read for
training, development, calibration or probes). Training read only `train.jsonl`; development and calibration
read only their split files. Nobody on the semcom side opened, decoded or computed anything on the final cells
before the final run; `seal`'s own audit is the only thing that read the file.
