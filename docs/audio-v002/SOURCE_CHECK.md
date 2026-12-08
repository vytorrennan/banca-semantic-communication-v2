# Audio source check (2026-11-09)

Archives downloaded to `semantic-communication-evaluation/data/speech-v002-raw/`, for checking only:

| Archive | sha256 |
|---|---|
| `speech_commands_v0.01.tar.gz` (1,489,096,277 bytes) | `743935421bb51cccdb6bdd152e04c5c70274e935c82119ad7faeec31780d811d` |
| `speech_commands_v0.02.tar.gz` (2,428,923,189 bytes) | `af14739ee7dc311471de98f5f9d2c9191b18aedfe957f4a6ff791c709868ff58` |

Compared by word folder, file name and sha256 against the 8000 clips of TensorFlow's
`mini_speech_commands.zip`, the source of every earlier audio run:

| Mini clip is | Count |
|---|---:|
| identical in v0.01 and identical in v0.02 | 4462 |
| identical in v0.01, different bytes in v0.02 | 2582 |
| identical in v0.01, absent from v0.02 | 956 |

**Mini is drawn entirely from v0.01, not v0.02.** v0.02 re-processed or removed about 44% of those
clips, and 43 of the speakers used earlier do not appear in v0.02 at all.

Speakers with a clip of the 8 words (down, go, left, no, right, stop, up, yes), against the 1750 speakers
the project has used (`excluded_speakers.txt`):

| Release | Speakers | Never used by the project |
|---|---:|---:|
| v0.01 | 1831 | 81 |
| v0.02 | 2464 | 786 (710 appear only in v0.02, 76 also in v0.01) |

So v0.01 has too few new speakers for a final (at least 499 are needed), and the new v0.02 speakers
come from a later release with different processing, not from the population the earlier runs used.
