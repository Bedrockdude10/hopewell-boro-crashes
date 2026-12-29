#!/usr/bin/env bash
# Rebuild one town map's data: roads and boundary from OpenStreetMap, mileposts and
# crash records from NJDOT, then place every crash. Needs only python3 and network
# access to www.state.nj.us, nj-crashes.s3.amazonaws.com (2023),
# services.arcgis.com and an Overpass server (build_streets.py tries three).
#
#   scripts/build_town.sh hopewell-twp hopewell-twp            # the default years
#   scripts/build_town.sh pennington-boro pennington 2022 2023 # just these
#
# The first argument is the town in scripts/towns.py, the second its page's folder.
# Downloads land in scripts/data/<town>/ (gitignored). Read the summary it prints
# before committing: how many crashes were placed, by which method, and which road
# names it did not recognise. Fix those in scripts/towns.py.
#
# Millstone has its own millstone/build.sh, which does not use mileposts.
set -euo pipefail
[ $# -ge 2 ] || { echo "usage: $0 TOWN FOLDER [YEAR...]" >&2; exit 2; }
town="$1"; scripts="$(cd "$(dirname "$0")" && pwd)"; page="$scripts/../$2"; shift 2
[ -f "$page/index.html" ] || { echo "no page in $page" >&2; exit 2; }
page="$(cd "$page" && pwd)"
work="$scripts/data/$town"
years=("$@"); [ $# -gt 0 ] || years=(2019 2020 2021 2022 2023)

# Records are read from every *Accidents.txt here, so start without old years.
mkdir -p "$work" "$page/data"
rm -f "$work"/*Accidents.txt
cd "$work"

python3 "$scripts/pull_njdot.py" --town "$town" --years "${years[@]}" --strict --out raw.csv
python3 "$scripts/build_streets.py" --town "$town" --cache osm_ways.json --out streets.json
python3 "$scripts/pull_mileposts.py" streets.json mileposts.json
extra=(); [ ! -f "$page/extra_crashes.csv" ] || extra=(--extra "$page/extra_crashes.csv")
python3 "$scripts/build_njdot_rows.py" --town "$town" --streets streets.json \
  --mileposts mileposts.json --overrides "$page/address_points.json" "${extra[@]}" --out crashes.csv
python3 "$scripts/export_boundary.py" streets.json boundary.geojson
python3 "$scripts/export_intersections.py" --town "$town" streets.json intersections.json

# Only replace what the site reads once every step has worked.
cp crashes.csv boundary.geojson intersections.json "$page/data/"
echo "Updated $page/data/. Preview: python3 -m http.server from the repo root" >&2
