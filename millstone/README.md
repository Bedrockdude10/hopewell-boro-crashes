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

## The data committed now

1,317 crashes, 2019-2023; 1,122 are on the map. It was built without OpenStreetMap,
which the session that built it could not reach, so it differs from what
`build.sh` will produce:

- **Records** are NJDOT's own files, taken from the copies the hopewell-valley-crashes
  repo keeps in its DVC store (2022 from the statewide file, the only one kept there).
- **Placement** uses only each record's own coordinates. No crash has been moved to
  the junction it names, and road names are as NJDOT spells them.
- **The outline** is the state's municipal boundary (NJ Office of GIS).
- 195 are not placed: 129 have coordinates outside the township, 20 carry a
  placeholder point, and 46 have none.
- Some placed crashes are on the wrong road: on the 11 busiest roads, 39 of 912 are
  more than 500 m from every other crash on the same road.

Running `build.sh` with access to both sites replaces all of this. It asks NJDOT for
Monmouth's 2022 county file, which has not been confirmed to exist.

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
