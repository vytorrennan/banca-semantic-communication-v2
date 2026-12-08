# Custody of the audio final set (Speech Commands v0.02)

File: `speech-v2/splits/final.jsonl` (764 lines, one clip per speaker, 377,257 bytes),
sha256 `44f51c30de1b011ab58a9045e75d4178558da5b3457735c99d7bbd963db00542`. It is the manifest of the final:
each line names one clip and records that clip's own sha256, so it pins the exact audio the final uses.

## Timeline

| When | What |
|---|---|
| 2026-11-09 23:22 UTC | The split was made (`sembench split --used-groups ... --one-per-group --fractions 0.53,0.12,0.04,0.31 --seed 2311`). |
| 2026-11-10, before 15:58 local time | The author sent the file to Márcio Martins. |
| 2026-11-10 15:58 local time (BRT, 18:58 UTC) | Márcio sent the signed statement below, confirming the hash (time as reported by the author). |
| 2026-11-10 19:01 UTC | The author's local copy was deleted. It was never uploaded to a VM; a search of the machine found no other copy. |
| Before `seal` | Márcio returns the file; its hash is checked against the one above, and the final run uses that copy. |
| After the final run | The author sent Márcio the final-set hash recorded in `results/audio5-final/plan.json` (`44f51c30…db00542`); he compared it with his copy. |
| 2026-11-13 | Márcio reported that it matches (as relayed by the author). |

## Statement, verbatim (Portuguese)

> Eu, Márcio Martins, declaro que não possuo vínculo ou relação com o projeto, recebi o arquivo final.jsonl e obtive o seguinte hash:
>
> 44f51c30de1b011ab58a9045e75d4178558da5b3457735c99d7bbd963db00542
>
> Declaro também que não foi realizado qualquer alteração no arquivo

## English translation (by the author, not part of the statement)

> I, Márcio Martins, declare that I have no link to or relationship with the project, that I received the file final.jsonl and obtained the following hash: 44f51c30…db00542. I also declare that no change was made to the file.

## What this does and does not show

It shows which clips the final used and that the list was not changed after the split. It does not keep the audio
unseen: the clips are public, inside the Speech Commands v0.02 archive, and present on this machine, and the split is
deterministic, so the list could be rebuilt. The author has not listened to or analysed any final clip.
