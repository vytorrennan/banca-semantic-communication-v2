# Custody of the image final set (COCO val2017 at half scale)

File: `data/coco-half/splits/final.jsonl` (1000 lines, one image per group, 1,090,668 bytes),
sha256 `e333cd5065b837cfc17c9a599b42fc1f0fab453b44e256e3e3b834ea2bf17da7`. It is the manifest of the final:
each line names one image and records that image's own sha256, so it pins the exact pixels the final uses.

## Timeline

| When | What |
|---|---|
| 2026-11-13 19:13 UTC | The split was made (`sembench split --used-groups docs/image-coco/used_groups.txt --one-per-group --fractions 0.70,0.06,0.04,0.20 --seed 6151`); see `docs/image-coco/SPLIT.md`. |
| 2026-11-13, before 21:37 UTC | The author sent the file to Márcio Martins. |
| 2026-11-14 10:39 local time (BRT, 13:39 UTC) | Márcio sent the signed statement below, confirming the hash (time as reported by the author). |
| 2026-11-16 02:55 UTC | The author relayed the statement to Claude. |
| 2026-11-16 02:58 UTC | The author's local copy was deleted. It was never uploaded to a VM: every VM upload was built from the training, calibration and development lists with an assertion that no final image was included. A search of /home and /tmp found no other copy. |
| 2026-11-24, about 14:20 UTC | Márcio's returned copy reached Claude (attached by the author as `final (1).jsonl`). sha256 `e333cd5065b837cfc17c9a599b42fc1f0fab453b44e256e3e3b834ea2bf17da7`, 1000 lines, 1,090,668 bytes: matches. It was put back at `data/coco-half/splits/final.jsonl` in the evaluator, and that copy is the one uploaded for `seal` and the final. |
| 2026-11-24 15:13 UTC | `sembench seal --fail-fast` on VM `seal1x4` (see `docs/image-coco/SEAL.md`). `plan.json` records final sha256 `e333cd50…7da7`. |
| After the final run | The author sends Márcio the final-set hash recorded in `plan.json`; he compares it with his copy. |

## Statement, verbatim (Portuguese)

> Eu, Márcio Martins, declaro que não possuo vínculo ou relação com o projeto, recebi o arquivo final.jsonl e obtive o seguinte hash:
>
> e333cd5065b837cfc17c9a599b42fc1f0fab453b44e256e3e3b834ea2bf17da7
>
> Declaro também que não foi realizado qualquer alteração no arquivo

## English translation (by the author, not part of the statement)

> I, Márcio Martins, declare that I have no link to or relationship with the project, that I received the file final.jsonl and obtained the following hash: e333cd50…7da7. I also declare that no change was made to the file.

## What this does and does not show

It shows which images the final uses and that the list was not changed after the split. It does not keep the
images unseen: they are public COCO photographs, the scaled PNGs are on this machine, and the split is
deterministic, so the list could be rebuilt. The author has not looked at or analysed any final image, and
the final images were not part of the targeted-codec pre-check (`tools/precheck_images.py`).
