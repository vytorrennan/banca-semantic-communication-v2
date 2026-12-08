# GHCN-Daily structured data and split (2026-11-25)

## Population

Daily summaries from **the GHCN-Daily station network** (NOAA NCEI), 2000 to 2024: one station-day per 1° cell
among stations with TMAX, TMIN and PRCP records. Most cells are in the US, Russia, Canada, Australia, China and
Mexico; Africa, South America and the oceans are sparse. This is the station network NOAA holds, not global
weather, and a result on it is not a claim about other telemetry.

Group: one 1° latitude-longitude cell. Two records whose cell centres are within 1000 km (great-circle, across
180° too) are at least 7 days apart, so no two records share a front or cyclone-scale system. Larger patterns,
climate and season can still be shared.

## Fetch

Evaluator `fe48343`, run once on this machine on 2026-11-25 (29 min, exit 0):

```
sembench fetch ghcnd --limit 100000 --output data/ghcnd
```

From `provenance.json` (copy: `docs/ghcnd/provenance.json`, sha256 `f06a2166629db0e87e336bb9f0ef7cf2533f96981b57de567e137a717c603561`):

| Field | Value |
|---|---|
| eligible_cells | 5680 |
| cells_considered | 5680 |
| cells_without_data | 56 |
| cells_dropped_near_a_neighbour | 568 |
| samples | 5056 |
| separation_km / neighbour_days | 1000 / 7 |
| inventory sha256 (`archive_sha256`) | `95be02499a07e99efc3905f7152fc1c6e3d48daeda4b659087497e0e18c65195` |
| manifest sha256 | `ab28b47cc25ec0d5c6087e55357dce9ccd3a736d06b17e99b52d7c56a6570284` |
| files hashed | 5681 (inventory + 5680 station files) |

The whole directory is kept at `<eval>/data/ghcnd/` (`by_station/`, `ghcnd-inventory.txt`, `manifest.jsonl`,
`provenance.json`, 1.7 GB) and copied to `runs/official-archive/ghcnd-fetch/ghcnd-raw.tar` (sha256 in
`SHA256SUMS`) with the fetch log. NOAA revises GHCN-Daily, so every later fetch (another VM, a rebuild) runs
`sembench fetch ghcnd --limit 100000 --output DIR --expect docs/ghcnd/provenance.json`; if it stops, the upstream
files changed, and that is reported, not worked around.

## Split

Fractions fixed from the cell count only, before any value was looked at (target: at least 1000 final cells):

```
sembench split data/ghcnd/manifest.jsonl --output data/ghcnd/splits --fractions 0.45,0.15,0.15,0.25 --one-per-group
```

Seed 739 (the default), strategy group-random, no deduplication and no dropped records.

| Split | Cells (= records) | sha256 |
|---|---:|---|
| train | 2276 | `2d8f52f32aee5ec315cdd832cf227b6fa465740d09905399acb2390560ea4154` |
| calibration | 758 | `8d6d2abe1c1c91d83d9fb909098524167d03d7857503e6ef0f7fe40273fd4eca` |
| development | 758 | `fe03ed29b4a381123c3f9bc1d7eb06351a5ed4644dade226b22428a9bf49ac39` |
| final | 1264 | `baae2990306ebed2b0f318df1a3a3c0013e3f02fdfc85261f4377ae6a52962f9` |

`final.jsonl`: 1264 lines, 696,782 bytes. `split_audit.json` sha256 `534bee9d…0ea4154` (copy: `docs/ghcnd/split_audit.json`).

## What the final's custody can and cannot show

The final records are values, not pointers, so `final.jsonl` holds the final data itself. The manifest, the raw
station files and the split are on this machine and in the archive tar, and the split is deterministic, so
custody shows that the final was fixed at this point and not changed; it does not make the records unseen.
No final record has been looked at.

## Custody and local copies (2026-11-25)

`final.jsonl` (sha256 `baae2990306ebed2b0f318df1a3a3c0013e3f02fdfc85261f4377ae6a52962f9`, 696,782 bytes) was sent
to Márcio Martins by the author on 2026-11-25. At the author's request the work did not wait for his hash statement. It arrived on 2026-11-26 with the
matching hash and is in `docs/custody/2026-11-25-ghcnd-custody.md`.

At 05:17 UTC, before the protocol was generated, these were moved out of both repositories and out of every
path the runs read, to `/home/developer/custody-hold/ghcnd/` (owner-only permissions):

| File | sha256 |
|---|---|
| `data/ghcnd/splits/final.jsonl` | `baae2990306ebed2b0f318df1a3a3c0013e3f02fdfc85261f4377ae6a52962f9` |
| `data/ghcnd/manifest.jsonl` (all 5056 records, the final's included) | `ab28b47cc25ec0d5c6087e55357dce9ccd3a736d06b17e99b52d7c56a6570284` |
| `runs/official-archive/ghcnd-fetch/ghcnd-raw.tar` (old, contained the manifest) | `9cffedd3deb8329b7485a84ea4db44b43c9e84986359aae76fcfb935027b385b` |

The archive tar was rebuilt without the manifest: `by_station/` (5680 files), `ghcnd-inventory.txt` and
`provenance.json`, sha256 `33d167a1bd17e0367007fbf05d07762c52a98ed2069086e77397afddef6faef3` (in
`SHA256SUMS`). With the evaluator recipe this is the exact-rebuild copy. `by_station/` and the inventory stay
at `<eval>/data/ghcnd/` too. None of them is read for training, development, calibration or probes; the runs
read only `train.jsonl`, `development.jsonl` and `calibration.jsonl`, and VM uploads contain only those three
files and `provenance.json`. The final file is used again only for `seal` (the held copy, checked against the hash above), and its hash is compared with Márcio's statement when that arrives.

On 2026-11-26 at 19:18 UTC the held `manifest.jsonl` and old archive tar were deleted (hashes above). The held
`final.jsonl` stays at `/home/developer/custody-hold/ghcnd/` only until the final run, then it is deleted too.

## Next

Protocol `configs/official-structured-ghcnd.json`, made with
`tools/make_protocol.py --modality structured --quick --planned-final 1000` plus the campaign id
`semcom-official-structured-ghcnd-1`, this population statement and the custody reference (290 profiles, 35
channels; semcom with CRC32). Then develop on the development split, calibrate and seal, all `--fail-fast` with
the evaluator's own sharding.
