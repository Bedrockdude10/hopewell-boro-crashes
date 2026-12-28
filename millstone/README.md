# Millstone Township Crash Map

The Hopewell Borough crash map, for Millstone Township in Monmouth County (not
Millstone Borough, in Somerset County). Served by the same GitHub Pages site at
`/hopewell-boro-crashes/millstone/`.

## Updating the data

```bash
millstone/build.sh              # 2019-2023
millstone/build.sh 2020 2021    # or chosen years
```

It writes `data/crashes.csv` and `data/boundary.geojson`; commit both. Before you
do, read the summary it prints. "Unresolved road tokens" are road names NJDOT
uses that OpenStreetMap does not; add them under `millstone-twp` in
`scripts/towns.py` as `name_alias` or `ref_alias`.

2023 is the last year NJDOT published in this format. From 2024 it publishes one
statewide `Crash.csv` instead, which these scripts do not read.

## How it differs from the Hopewell map

| | Hopewell Borough | Millstone Township |
|---|---|---|
| Crash data | Google Sheet: police reports plus NJDOT | `data/crashes.csv`: NJDOT only |
| Placing a crash | the junction it names | the junction it names, else the record's own coordinates if inside the township |
| Pins | every crash its own pin | nearby crashes grouped, ring = the worst severity |
| Township outline | none | drawn |
| Crosswalk layer, repaving list | from the 2026 walking survey | none: Millstone has not been surveyed |

The township has no police department of its own; State Police cover it.

Crashes that could not be located stay in the CSV with blank coordinates, and the
map says how many there are. To maintain the data from a Google Sheet as Hopewell
does, see the comment above `DATA_URL` in `index.html`.
