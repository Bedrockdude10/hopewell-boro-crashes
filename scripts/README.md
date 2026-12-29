# Crash-data scripts

Helper scripts for maintaining the crash map's data. The map reads from a
published Google Sheet (see the root `README.md`); these scripts add rows to that
Sheet and pull crashes from NJDOT's public data. **All data changes go to the
Sheet — the site picks them up on next load, no redeploy.**

## Setup

```bash
pip install -r scripts/requirements.txt   # gspread, google-auth
```

Writing to the Sheet needs a Google **service-account key** (JSON) whose email has
**Editor** access to the Sheet. Keep the key **outside version control** — the repo
is public and `.gitignore` already excludes `hopewell-boro-crashes-*.json`.

## Which town

`pull_njdot.py`, `build_streets.py` and `build_njdot_rows.py` take `--town`
(default `hopewell-boro`). What differs between towns lives in `towns.py`. For
Millstone Township, `millstone/build.sh` runs all of them in order; for Hopewell
Township and Pennington, `build_town.sh` does, and also uses `pull_mileposts.py` to
place crashes by route milepost.

## 1. Add rows to the Sheet — `append_crashes.py`

Idempotent (de-dupes on `id`, so re-runs never duplicate). Always `--dry-run` first.

```bash
python3 scripts/append_crashes.py \
  --key   /path/to/service-account.json \
  --sheet "https://docs.google.com/spreadsheets/d/<ID>/edit" \
  --csv   new_rows.csv \
  --dry-run          # preview; drop this flag to actually write
```

CSV must have the 11-column header: `id,date,time,municipality,location,lat,lng,crash_type,severity,description,source_url`.

## 2. Pull NJDOT crashes for a municipality — `pull_njdot.py`

Downloads NJDOT's per-county annual file, filters to a municipality, maps to the
schema. NJDOT lags ~3 years (latest ≈ 2022) and its lat/lng are mostly blank/wrong,
so use the geocoding step below for map-ready coordinates.

```bash
mkdir -p scripts/data && cd scripts/data
python3 ../pull_njdot.py --county Mercer --municipality "HOPEWELL BORO" \
  --years 2021 2022 --out njdot_hopewell.csv
```

## 3. Build the street index — `build_streets.py`

ONE Overpass query for the whole borough, cached to `data/osm_ways.json`, then
every intersection is computed locally from OSM nodes shared by two
differently-named ways. This replaces the dozens of per-intersection geocode
requests `geocode_cache.py` made: it is one request instead of many, it can't
half-fail, and it yields the real junction node rather than a geocoder's guess.

```bash
python3 build_streets.py            # -> data/streets.json (53 streets, 85 intersections)
python3 build_streets.py --refresh  # re-query Overpass
```

**Scope by relation id, not by name.** There are Hopewells in Pennsylvania,
Illinois and Nova Scotia; `area[name="Hopewell"]` matches every one of them and
Overpass silently *unions* them, so a name query returns streets tagged `PA 641`,
`IL 29` and `NS 374` alongside the borough's. `170949` is Hopewell Borough, NJ.

`streets.json` also carries each street's centrelines, stitched into maximal
continuous chains — OSM splits a street at every tag change, and an offset walked
along a single way stops dead at the way boundary.

## 4. Describe + place (map-ready rows) — `build_njdot_rows.py`

`pull_njdot.py` also downloads the raw `*Accidents.txt` files into the working dir.
From that dir:

```bash
python3 ../build_njdot_rows.py --streets streets.json \
  --municipality-name "HOPEWELL BORO" --municipality-label "Hopewell Borough" \
  --drop-outside --out njdot_hopewell.csv

# review, then append (step 1)
python3 ../append_crashes.py --key <key> --sheet <url> --csv njdot_hopewell.csv --dry-run
```

Road names resolve against `streets.json` by a comparison key that expands
suffixes and drops spaces, plus three relaxations — each mapping to *every*
street it could mean, with the junction lookup deciding which one the crash is
actually on:

| records say | resolves to | rule |
|---|---|---|
| `N GREENWOOD AVE` | North Greenwood Avenue | suffix/prefix expansion |
| `GREENWOOD AVE` | North *and* South Greenwood Avenue | either half |
| `HAMILTON ST` | Hamilton Avenue | suffix differs |
| `MERCER COUNTY 654` | West Broad Street | `REF_ALIAS` |

**`CR 654` is West Broad Street**, not Greenwood Avenue. Record `HB2020-001117`
names `"CR 654 / W BROAD ST"` in a single field, and every other CR 654 record's
cross street (N/S Lanning, Eaton/Ege, Windsor Way) meets West Broad Street in OSM.

Offsets (`"1584 ft E of WINDSOR WAY"`) are **walked along the roadway
centreline**, not dead-reckoned in a straight cardinal line — the longer ones
otherwise land off the road entirely. Which of the two roads the offset runs
along is not always the one the location field named, so every candidate roadway
is tried and the one the recorded direction actually walks along wins. If none
does, the pin stays at the junction rather than being invented.

**Older pedestrian and cyclist crashes** (2001-2018) are built separately, because they
need duckdb and a 310 MB download and NJDOT no longer changes those years:

```bash
cd scripts/data/hopewell-twp       # after build_town.sh has run
python3 ../../pull_older_ped_bike.py --town hopewell-twp --dir older
python3 ../../build_njdot_rows.py --town hopewell-twp --datadir older --streets streets.json \
  --mileposts mileposts.json --overrides ../../../hopewell-twp/address_points.json \
  --out ../../../hopewell-twp/data/older_ped_bike.csv
```

`--extra FILE` adds crashes NJDOT's files lack, already in the output's columns
(`pennington/extra_crashes.csv`; `build_town.sh` passes it when the file is there).

`manual_overrides.json` (optional, `{ "CASE_ID": [lat, lng] }`) places records
with no cross street to resolve against (bare house numbers), and wins over any other
placement, for a record whose fields point to the wrong junction.

## Notes / gotchas

- **Placement is intersection-level (approximate)** — Mercer's NJDOT coordinates
  are not usable for placement: only one borough record carries a pair and it is
  ~40 km off. They *are* used as a sanity check — `--drop-outside` discards
  records filed as `HOPEWELL BORO` whose own coordinates land in Hopewell
  **Township** (Cubby Hollow Rd, Washington Crossing Bridge Rd). That test runs
  only *after* name resolution fails, so a good record with a junk coordinate
  (`HB2021-001232`) is kept.
- **Crash type comes from the NJTR-1 code**, not the pedestrian-count fields:
  `13 = pedestrian`, `14 = bicyclist`. (Those count fields can be 0 for a fatal cyclist.)
- Field parsing is by **comma-field order**, not character position (text fields
  aren't padded to the spec in `CrashTable.pdf`).
- `scripts/data/` is gitignored (downloaded zips/txt + generated CSVs/caches).
- `geocode_cache.py` is superseded by `build_streets.py` and kept only for reference.
