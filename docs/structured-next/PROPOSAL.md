# Proposal: a new structured-telemetry final (for review, nothing run yet)

## Why a new dataset

Beijing cannot give another final. All 1461 days have been used, and only 366 were never in a final,
development or calibration set. The evaluator needs at least 499 independent final groups when both systems
sit at the 99% target (`groups_needed_when_both_at_target`), and the other tracks planned 1000. Beijing also
lacks custody, which cannot be added afterwards. The household-power holdouts are spent. A new structured
claim needs a new population with enough independent groups, custody arranged before calibration, and the
same fail-fast sequence as image (develop, calibrate, seal, final).

## Requirements

- Real telemetry records, exact (lossless JSON) contract, the same 35 channels and conventional grid.
- At least 1000 final groups (as `claims.planned_final_groups`), plus training, calibration and development
  groups, all disjoint, and a group definition an independent reviewer can accept.
- An open licence, a fixed download whose archive hash is recorded, and a fetch recipe in the evaluator so
  the data are built by the source of truth, not by this project.
- No overlap with anything spent or seen (Beijing, household power).

## Recommended: NOAA GHCN-Daily weather-station records

- Source: NOAA NCEI Global Historical Climatology Network - Daily ([readme](https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt),
  [data.gov record](https://catalog.data.gov/dataset/global-historical-climatology-network-daily-ghcn-daily-version-3)).
  CC0 per the [AWS Open Data registry](https://registry.opendata.aws/noaa-ghcn/) and data.gov; NOAA asks for
  attribution and no implied endorsement. Citation DOI 10.7289/V5D21VHZ.
- Record: one station-day, e.g. `{"station", "date", "TMAX", "TMIN", "PRCP", "SNOW", "SNWD", ...}` with
  missing elements as `null` and the station's quality flags dropped or kept as a fixed field (decided on
  development data only). Same kind of message as Beijing: a small sensor report.
- Groups: weather is spatially correlated, so a group is one geographic cell (for example 1 degree x 1 degree)
  rather than one station. One station and one day per cell, both chosen by a content-independent hash, as
  the Beijing recipe does for stations and hours. Cells far apart, on different days, are a defensible
  independence unit. The station list (`ghcnd-stations.txt`) has to be counted before committing to a cell
  size; if 1 degree gives too few cells with active stations, a coarser or finer grid is chosen before any
  record is read.
- Split: `sembench split --one-per-group` group-random, fractions decided so the final has 1000 cells,
  with the rest for training, calibration (about 300) and development (about 200).
- Download: only the by-station CSVs of the chosen stations (the station list first, then a few thousand
  small files), each hash recorded in the provenance.

## Alternatives

- **EPA AirData daily summaries** (US AQS monitors; public domain per EPA, [AirData](https://www.epa.gov/airdata),
  [file formats](https://aqs.epa.gov/aqsweb/airdata/FileFormats.html)). Closest to Beijing (pollutants and
  meteorology). One record per county, on a hashed day. Harder: daily files are per parameter, so a record
  needs a join, and the number of counties with joint pollutant and weather monitors must be counted first.
- **UCI Metro Interstate Traffic Volume** (I-94 westbound, hourly, 2012-2018, CC BY 4.0;
  [UCI 492](https://archive.ics.uci.edu/dataset/492/metro+interstate+traffic+volume)). One site, so groups
  are days as in Beijing; a chronological 40% final is about 870 days. Easy, but one road is a narrow
  population and adjacent days are correlated, the same weakness Beijing had.

## Steps if approved

1. Add a `ghcnd` recipe to the evaluator (station list, cell assignment, hashed station and day, record
   fields, archive hashes). Separate evaluator commit.
2. Fetch, then `sembench split` with the fractions above; record `SPLIT.md`.
3. Custody: the final manifest goes to Márcio Martins (or another independent holder) and the local copy is
   deleted before calibration, as for image.
4. Protocol with `tools/make_protocol.py --modality structured --quick --planned-final 1000`, the custody
   reference and the population definition, CRC32 code.
5. Develop on the development split (one VM), then calibrate (VMs, sharded), seal, final, all `--fail-fast`.
6. The two independent reviews (population and group independence; baseline coverage) are still needed for
   an established result.

## Decisions for the owner

- Which dataset (recommended: GHCN-Daily).
- The group unit (recommended: a geographic cell, one station-day per cell).
- Whether the evaluator may get the new fetch recipe.
- Who holds custody of the final.
