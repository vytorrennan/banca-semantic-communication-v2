# GHCN-Daily 1975–1999: data and split (2026-11-28)

Every phase of this round runs on evaluator `4f437d1`. That commit adds `--period`, and it includes the
size-guard fix `2f4f1b4`. Both change the environment snapshot, so nothing from the 2000–2024 round is reused.

## Population

Daily summaries from **the GHCN-Daily station network** (NOAA NCEI), 1975 to 1999. There is one station-day per
1° cell, among stations whose inventory shows TMAX, TMIN and PRCP over part of the period. Most cells are in the
US, Russia, Canada, Australia, China and Mexico; Africa, South America and the oceans are sparse. This is the
station network NOAA holds, not global weather, and a result on it is not a claim about other telemetry.

## Separation

As the evaluator states it: one cell is one group. A cell is dropped if a kept cell whose centre is within
1000 km (great-circle, across 180° too) has a day within 7 days of its own, so records within 1000 km are at
least 7 days apart. Synoptic weather systems such as fronts and cyclones are about 1000 km across and last a few
days to a week, so two records close enough to share one are not both kept. Records can still share larger
patterns (blocking highs, monsoons, El Niño), climate and season.

## Independence from the earlier round

The final contains no cell that was in a calibration, development or final split of the 2000–2024 round. Its
cells were either training cells of that round or not in it. All records are from 1975–1999, so no record was
in the earlier round. Cells seen before share climate with their earlier records, not weather.

## Fetch

Run once on this machine on 2026-11-28, from 16:29 to 17:10 UTC, exit 0:

```
sembench fetch ghcnd --period 1975-01-01:1999-12-31 --limit 100000 --output data/ghcnd-1975
```

From `provenance.json` (copy: `docs/ghcnd-1975/provenance.json`, sha256
`8c9dd9f3eca13f8ae8214422f45ac2b9b31f90bda4da64caca943395c53b5628`):

| Field | Value |
|---|---|
| period | 1975-01-01 to 1999-12-31 |
| eligible_cells | 6103 |
| cells_considered | 6103 |
| cells_without_data | 103 |
| cells_dropped_near_a_neighbour | 640 |
| samples | 5360 |
| separation_km / neighbour_days | 1000 / 7 |
| inventory sha256 (`archive_sha256`) | `38e12232b249abb2448f562fd3d6c471ffb74048519ec67f826cbb1ad751f4af` |
| manifest sha256 | `b5007254d41b6554e8ce12ae8b8f97e0a0b40ebfe424f0ece499bd06c8d3c2fd` |
| files hashed | 6104 (inventory + 6103 station files) |

The whole directory is kept at `<eval>/data/ghcnd-1975/` (`by_station/`, `ghcnd-inventory.txt`,
`provenance.json`, 1.8 GB). The manifest was moved out (see Custody). `by_station/`, the inventory and
`provenance.json` are also in `runs/official-archive/ghcnd-1975-fetch/ghcnd-raw.tar`, sha256
`fcd9e093ed2653d1c9eef8d13f26627e76dad654209309dd4a2edaf4f482d6bd` (in `SHA256SUMS`), which leaves out the
manifest. With the evaluator recipe this is the exact-rebuild copy. Any re-fetch (another VM, a rebuild) runs:

```
sembench fetch ghcnd --period 1975-01-01:1999-12-31 --limit 100000 --output DIR --expect docs/ghcnd-1975/provenance.json
```

If it stops, NOAA changed the files. That is reported, not worked around.

## Cells already seen

`docs/ghcnd-1975/used-groups.txt` (2780 names, sha256
`81e0bd6ea5d48d74e7251a2e887e3d981f6d2a2548bc9cc2e4943df171a1fd2e`) lists every cell of the 2000–2024 round's
calibration, development and final splits:

- calibration: the `group` field of `<eval>/data/ghcnd/splits/calibration.jsonl` (758 cells, sha256 `8d6d2abe…4fd4eca`);
- development: the `group` field of `<eval>/data/ghcnd/splits/development.jsonl` (758 cells, sha256 `fe03ed29…ac39`);
- final: the `group` field of the merged final observations in
  `runs/official-archive/round6/ghcnd-final/fin-gf1.tgz.part.aa` (archive hash checked), 1264 distinct cells.
  Nothing else was read from the final.

The three sets do not overlap. The old training cells are not listed: no result was ever computed on them.

## Split

Seed and fractions were fixed before any value was read:

```
sembench split data/ghcnd-1975/manifest.jsonl --output data/ghcnd-1975/splits --seed 1975 \
  --fractions 0.45,0.15,0.15,0.25 --one-per-group --used-groups docs/ghcnd-1975/used-groups.txt
```

Strategy group-random, no deduplication, no records dropped by `--one-per-group`. From `split_audit.json`
(copy: `docs/ghcnd-1975/split_audit.json`, sha256 `966b57ec2866751e54ce828c1fa12a83ef2d413a160de575611eeeddb786cdec`):
`excluded_from_final` gives listed 2780, present_in_manifest 2362, fresh_groups 2998 (the final needs 1340).

| Split | Cells (= records) | Listed cells in it | sha256 |
|---|---:|---:|---|
| train | 2412 | 1048 | `ba4db08c010472997958eeef6639bdc6185b7491b720427ec3c6383436009878` |
| calibration | 804 | 510 | `f60d1f25e24f1ec330a25dda60905149eb4e5034a861b612d8f0ddefac58f79f` |
| development | 804 | 804 | `332ad8e46dbf5476060cb8cfab6a876acf2df9e796bdeb4c136f9f21576b9a94` |
| final | 1340 | 0 | `f3f32f9d6d5eb2d36045d39968dbfadfc127e85005699fa57438cf594043a6d8` |

`final.jsonl` has 1340 lines and is 738,431 bytes. The final takes only fresh cells, by the evaluator's rule.
The check was done without opening the final: all 2362 listed cells present in the manifest are in train,
calibration or development (1048 + 510 + 804), and those three splits hold 4020 of the 5360 groups, so the
1340 final cells are all unlisted. Every development cell is a listed cell, because the evaluator puts the
final in the last fresh groups of the hashed order and fills the other splits from the rest.

## Custody

`final.jsonl` goes to Márcio Martins, the independent custodian; nothing else is sent. At 17:11 UTC, right
after the split, `splits/final.jsonl` and `manifest.jsonl` (all 5360 records, the final's included) were moved
out of both repositories to `/home/developer/custody-hold/ghcnd-1975/` (owner-only):

| File | sha256 |
|---|---|
| `data/ghcnd-1975/splits/final.jsonl` | `f3f32f9d6d5eb2d36045d39968dbfadfc127e85005699fa57438cf594043a6d8` |
| `data/ghcnd-1975/manifest.jsonl` | `b5007254d41b6554e8ce12ae8b8f97e0a0b40ebfe424f0ece499bd06c8d3c2fd` |

Both are deleted locally once his hash statement is in; it will be committed under `docs/custody/`. From now
on, training reads only `train.jsonl`. Development, calibration and any probe read only their split files,
never the raw station files or the manifest. VM uploads contain only those three files and `provenance.json`.
The seal uses the copy Márcio returns, which must match the hash above.
