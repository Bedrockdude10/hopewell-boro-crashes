#!/usr/bin/env bash
# Rebuild the Millstone map's data: roads and boundary from OpenStreetMap, crash
# records from NJDOT, then place every crash. Needs only python3 and network
# access to www.state.nj.us, nj-crashes.s3.amazonaws.com (2023) and an Overpass
# server (build_streets.py tries three).
#
#   millstone/build.sh                 # the default years
#   millstone/build.sh 2020 2021       # just these
#
# Downloads land in scripts/data/millstone/ (gitignored). Read the summary it
# prints before committing: how many crashes were placed, by which method, and
# which road names it did not recognise. Fix those in scripts/towns.py.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
scripts="$here/../scripts"
work="$scripts/data/millstone"
years=("$@"); [ $# -gt 0 ] || years=(2019 2020 2021 2022 2023)

# Records are read from every *Accidents.txt here, so start without old years.
mkdir -p "$work" "$here/data"
rm -f "$work"/*Accidents.txt
cd "$work"

python3 "$scripts/pull_njdot.py" --town millstone-twp --years "${years[@]}" \
  --strict --out raw.csv
python3 "$scripts/build_streets.py" --town millstone-twp \
  --cache osm_ways.json --out streets.json
python3 "$scripts/build_njdot_rows.py" --town millstone-twp \
  --streets streets.json --out crashes.csv
python3 "$scripts/export_boundary.py" streets.json boundary.geojson
python3 "$scripts/export_intersections.py" --town millstone-twp \
  streets.json intersections.json

# Only replace what the site reads once every step has worked.
cp crashes.csv boundary.geojson intersections.json "$here/data/"
echo "Updated millstone/data/. Preview: python3 -m http.server, then /millstone/" >&2
