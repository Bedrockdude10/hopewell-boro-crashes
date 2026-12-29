#!/usr/bin/env python3
"""Pull a town's 2001-2018 pedestrian and cyclist crashes, as NJDOT-format lines.

The town maps hold every crash from 2019 on. Before that they show only crashes that
involved someone on foot or on a bike. Those come from the hopewell-valley-crashes
repo's parsed copy of NJDOT's files, because only the pedestrian table says who was
hurt: the crash type code is the first collision, so a cyclist can be under "other".

Writes OlderAccidents.txt in the layout of NJDOT's Accidents files, with the type code
set to pedestrian or cyclist, so build_njdot_rows.py places these like any others.

Needs duckdb (pip install duckdb) and downloads about 310 MB. The output changes only if
the records do, so scripts/build_town.sh does not run this; see scripts/README.md.

  python3 pull_older_ped_bike.py --town hopewell-twp --dir older
"""
import argparse, os, re, sys, urllib.request

import duckdb

from towns import TOWNS, add_town_arg

STORE = "https://nj-crashes.s3.amazonaws.com/.dvc/files/md5"
# md5s from njdot/data/*.parquet.dvc in that repo
TABLES = {"crashes": "cfb770bf205ce85aedb90cc268607540",
          "pedestrians": "7f1dc043bbc22ed522115e4adbc911fd"}
FIELDS = 47

SQL = """
with people as (
  select crash_id, bool_or(cyclist) as cyclist from '{pedestrians}' group by 1),
crashes as (
  select *, file_row_number as id from read_parquet('{crashes}', file_row_number=true))
select "case", year, strftime(dt, '%m/%d/%Y'), strftime(dt, '%H%M'), pk, pi, upper(severity),
       coalesce(cyclist, crash_type = 14), tv, road, sri, mp, cross_street_distance,
       "Unit Of Measurement", "Direction From Cross Street", cross_street, olat, olon
from crashes left join people on crash_id = id
where year < 2019 and cc = {county} and mc_dot = {muni}
  and (crash_id is not null or crash_type in (13, 14) or pk > 0 or pi > 0)
order by dt
"""


def main():
    ap = argparse.ArgumentParser()
    add_town_arg(ap)
    ap.add_argument("--dir", default=".", help="where the output goes")
    ap.add_argument("--cache", default=".", help="where the two downloads are kept")
    args = ap.parse_args()
    code = TOWNS[args.town]["muni_code"]
    if not code:
        sys.exit(f"{args.town} has no muni_code in towns.py")
    paths = {}
    for name, md5 in TABLES.items():
        paths[name] = os.path.join(args.cache, f"{name}.parquet")
        if not os.path.exists(paths[name]):
            part = paths[name] + ".part"
            urllib.request.urlretrieve(f"{STORE}/{md5[:2]}/{md5[2:]}", part)
            os.replace(part, paths[name])

    rows = duckdb.sql(SQL.format(**paths, county=int(code[:2]), muni=int(code[2:]))).fetchall()
    os.makedirs(args.dir, exist_ok=True)
    with open(os.path.join(args.dir, "OlderAccidents.txt"), "w", encoding="latin-1") as f:
        for (case, year, date, time, pk, pi, sev, cyclist, tv, road, sri, mp,
             dist, unit, direction, cross, lat, lng) in rows:
            p = [""] * FIELDS
            p[0], p[3], p[5] = f"{year}{code}{case}", date, time
            p[11], p[12], p[13], p[17], p[18] = pk, pi, sev, 14 if cyclist else 13, tv
            p[19], p[23], p[35], p[36], p[37], p[38] = road, sri, dist, unit, direction, cross
            p[24] = "" if mp is None else round(mp, 2)
            p[45], p[46] = lat, lng
            # one record writes its lot into the road field: 2555 PENNINGTON RD ""PARKING LOT""
            p[19] = re.sub(r'"+.*"+', "", str(road or ""))
            f.write(",".join("" if x is None else str(x).replace(",", " ").strip() for x in p) + "\n")
    print(f"{len(rows)} crashes", file=sys.stderr)


if __name__ == "__main__":
    main()
