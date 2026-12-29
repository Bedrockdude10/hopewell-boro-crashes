# Millstone Township Crash Map

The Hopewell Borough crash map, for Millstone Township in Monmouth County (not
Millstone Borough, in Somerset County). Served by the same GitHub Pages site at
`/hopewell-boro-crashes/millstone/`.

## Updating the data

```bash
millstone/build.sh              # 2019-2023
millstone/build.sh 2020 2021    # or chosen years
```

It writes `data/crashes.csv`, `data/boundary.geojson` and `data/intersections.json`;
commit all three. Before you
do, read the summary it prints. "Unresolved road tokens" are road names NJDOT
uses that OpenStreetMap does not; add them under `millstone-twp` in
`scripts/towns.py` as `name_alias` or `ref_alias`.

2023 is the last year NJDOT published in this format. From 2024 it publishes one
statewide `Crash.csv` instead, which these scripts do not read.

NJDOT has taken the 2023 county file down, so `pull_njdot.py` fetches that year from
the copy the hopewell-valley-crashes repo keeps, checked against its md5. The public
Overpass servers are often busy; if the street step gives up, run it again later.

## The data committed now

1,317 crashes, 2019-2023; 1,169 are on the map.

- 686 sit at the junction the record names, or the recorded distance along the road
  from it. 483 name no junction that could be found and use the record's own coordinates.
- 148 are not placed, 2 of them fatal: 80 have coordinates outside the township; 33
  have coordinates more than 200 m from every road they name; the other 35 have
  no coordinates, a placeholder, or a junction that could be either of two places.
- Where a crash has both a junction and coordinates, the junction wins. They differ
  by 21 m at the median and by more than 686 m for one in ten. The big gaps are mostly
  2019-2022 records whose coordinates sit elsewhere on the same road.
- 11 pins are still more than 200 m from the road in the record's location field.
  Most were measured along the cross street instead.

## Most dangerous intersections

The list on the right ranks intersections by crashes within 250 ft (76 m), each
crash counted once at its nearest one. The page computes it from the same CSV as
the pins, so it updates with the data.

| | Fatal | Injury | Property damage |
|---|---|---|---|
| Vehicle only | 4 | 2 | 0.5 |
| Pedestrian or cyclist | 12 | 6 | 2 |

These are the weights the Hopewell map's repaving list uses (`DANGER_POINTS` in
`town-map/town.js`). NJDOT's file has one injury level, so serious and minor injuries
count the same. Nothing adjusts for traffic volume.

With 2019-2023 data the same three intersections lead at a 40, 76 or 100 m radius
and with injuries weighted more heavily. Fourth to seventh are within 2.5 points,
and those choices reorder them.

- The 148 unplaced crashes are left out. Matching them to these intersections by
  route milepost keeps the same five, with fourth and fifth swapped. Neither
  unplaced fatal crash is at one of the five.
- Junctions within 30 m of each other count as one. Millstone Road at NJ 33 (seventh,
  25) and Bergen Mills Road at Old Route 33 (6, one fatal) are about 120 m apart, so
  they stay separate; counted as one place they would rank fourth.

## How it differs from the Hopewell map

| | Hopewell Borough | Millstone Township |
|---|---|---|
| Crash data | Google Sheet: police reports plus NJDOT | `data/crashes.csv`: NJDOT only |
| Placing a crash | the junction it names | the junction it names, else the record's own coordinates if inside the township and near a road it names |
| Pins | every crash its own pin | nearby crashes grouped, ring = the worst severity |
| Township outline | none | drawn |
| Crosswalk layer | from the 2026 walking survey | none: Millstone has not been surveyed |
| Top-5 list | repaving priority: crosswalk condition, crashes, paving dates | most dangerous intersections: crashes only |

The township has no police department of its own; State Police cover it.

Crashes that could not be located stay in the CSV with blank coordinates, and the
map says how many there are. To maintain the data from a Google Sheet as Hopewell
does, see the comment above `DATA_URL` in `town-map/town.js`.
