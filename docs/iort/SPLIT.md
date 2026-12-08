# IoRT round 1: data and split (2026-11-30)

The settings were fixed in `ROUND1.md` before generation. The split ran on evaluator
`4f437d1`.

## Population

Messages from the semcom IoRT smart-home simulator (`iort/`, commit `aabda4b`,
generator `iort-smart-home/1`). Each group is one simulated home running one shared
activity:

- a resident with a smartwatch;
- a TurtleBot-class mobile robot;
- a UR5e-class arm on the kitchen counter;
- Zigbee IoT devices;
- the home hub.

Each record is one message sent by one of these agents. See `DESIGN.md` for the agents,
message types and contracts.

**Limits of the claim.** The data is synthetic, and the same author wrote the generator
and the codec. A result on it is a claim about this simulator's traffic, not about any
real home, robot or device. Every activity, message type and value distribution comes
from the generator.

## Independence

Each episode gets its own random stream, `numpy.random.default_rng([20261130, episode])`.
The layout, furniture, objects, residents, device phases, clock and activity are all
drawn from that stream alone, so no two groups share any state. With
`--one-per-group`, every calibration, development and final record comes from a
different home. Groups share only the generator's model: the same floor-plan template,
device models and activity scripts.

## Generation

```
python -m iort.generate --episodes 3000 --seed 20261130 --output <eval>/data/iort-r1 --workers 4
```

The run took 22:59-23:14 UTC and exited 0. The first attempt stopped on a generator bug
before writing anything (see `ROUND1.md`). The output is identical for any worker count.
The provenance copy is `round1-provenance.json`, sha256 `1e381060…d268`.

| | |
|---|---|
| episodes | 3000: fetch 748, medication 454, fall 464, visitor 460, tea 433, find 441 |
| records (messages) | 682,537 |
| manifest sha256 | `b81f02cc99492c1e463c2442632b8192d379d4d24867acde93971ac2c82d5644` |

Anyone with the generator commit and the seed can rebuild the manifest exactly, so the
code is the exact-rebuild copy. It is not a secret holdout. As with GHCN, custody fixes
which records are the final and proves they were not changed. It does not make the
records unknowable.

## Split

```
sembench split data/iort-r1/manifest.jsonl --output data/iort-r1/splits --seed 1130 \
  --fractions 0.08,0.25,0.25,0.42 --one-per-group
```

Strategy group-random, no records deduplicated. With `--one-per-group`, 166,496
calibration, 168,452 development and 289,301 final records were dropped, keeping one
message per episode chosen by a hash of its id. The audit copy is
`round1-split_audit.json`, sha256 `65c6ea8c…01fe`.

| Split | Groups | Records | sha256 |
|---|---:|---:|---|
| train | 240 | 55,528 | `690601c7b6998e53249dfb9bdfa2733bff87cbc0497892eda09de3ff7f2b9c82` |
| calibration | 750 | 750 | `659440ff6698b9bc02fd97fc2db0a7b5c349c2a0e6175ff0b89a454aa7794d89` |
| development | 751 | 751 | `853c7ce2d00aefc507ff70591b9c17e9762a6645be77034703c59f6f2c312008` |
| final | 1259 | 1259 | `e5960e4ee0c090b7eb5f3abc3c053a92d7b257bb59f57d031e7f2bc15bfa0af7` |

`final.jsonl` has 1259 lines and is 585,889 bytes. The evaluator rounds the
three-way remainder, so the counts are 1259 and 751 instead of the planned 1260 and 750.

## Custody

At 23:15 UTC, right after the split, `splits/final.jsonl` and `manifest.jsonl` were
moved out of both repositories to `/home/developer/custody-hold/iort-r1/` (owner-only).
Nothing was read from either file; only their hashes were computed.

| File | sha256 |
|---|---|
| `final.jsonl` | `e5960e4ee0c090b7eb5f3abc3c053a92d7b257bb59f57d031e7f2bc15bfa0af7` |
| `manifest.jsonl` | `b81f02cc99492c1e463c2442632b8192d379d4d24867acde93971ac2c82d5644` |

`final.jsonl` goes to Márcio Martins, the independent custodian; nothing else is sent.
Both held files are deleted once his hash statement is in, and the statement is
committed under `docs/custody/`.

From then on:

- training reads only `train.jsonl`;
- development and calibration read only their split files;
- the separate activity-view episodes (seed 20261201) are generated separately and never
  enter this split.

The seal uses the copy Márcio returns, which must match the hash above.
