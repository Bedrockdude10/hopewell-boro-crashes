#!/usr/bin/env python3
"""Pull NJDOT crash data for a county, filter to a municipality, map to the
Hopewell crash-map schema, and emit a CSV.

NJDOT publishes per-county fixed-field annual files at:
  https://www.state.nj.us/transportation/refdata/accident/<YEAR>/<County><YEAR>Accidents.zip
Format: one crash per line, comma-separated, fields in the order given by
CrashTable.pdf. Latitude/Longitude are frequently blank (and occasionally
wrong), so --geocode is offered to fill them from the intersection text.

Each year's raw file is also saved beside --out as <County><YEAR>Accidents.txt,
which is what build_njdot_rows.py reads.

Usage:
  python3 pull_njdot.py --years 2021 2022 --out njdot_hopewell.csv [--geocode]
  python3 pull_njdot.py --town millstone-twp --years 2021 2022 --out millstone.csv
"""
import argparse, csv, hashlib, io, os, sys, time, urllib.parse, urllib.request, zipfile

from towns import TOWNS, add_town_arg

BASE = "https://www.state.nj.us/transportation/refdata/accident"
UA = "hopewell-crash-map/1.0"

# Files NJDOT has taken down (404 since 2026-12), by md5, from the copy the
# hopewell-valley-crashes repo keeps in its DVC store. The md5 is that of the .dvc
# file there, so a download that matches it is NJDOT's original zip.
MIRROR = "https://nj-crashes.s3.amazonaws.com/.dvc/files/md5"
MIRRORED = {("Monmouth", 2023): "9674a10d179beddf35d42e0f75c334cf",
            ("Mercer", 2023): "1deebedda10c6059afd69b73cea9219c"}

# 0-based comma-field indices (validated against CrashTable.pdf + real records)
I_KEY, I_MUNI, I_DATE, I_TIME = 0, 2, 3, 5
I_KILLED, I_INJURED, I_PEDK, I_PEDI = 9, 10, 11, 12
I_SEVERITY, I_CRASHTYPE = 13, 17
I_LOCATION, I_CROSS_A, I_CROSS_B = 19, 36, 38
I_LAT, I_LNG = 45, 46

SEVERITY = {"F": "fatal", "I": "injury", "P": "property_damage"}


def fetch_year(county, year, save_dir):
    url = f"{BASE}/{year}/{county}{year}Accidents.zip"
    md5 = MIRRORED.get((county, year))
    if md5:
        url = f"{MIRROR}/{md5[:2]}/{md5[2:]}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        raw = urllib.request.urlopen(req, timeout=60).read()
        if md5 and hashlib.md5(raw).hexdigest() != md5:
            raise ValueError("mirror copy does not match its md5")
    except Exception as e:
        print(f"  {year}: FETCH FAILED ({e}) — skipping", file=sys.stderr)
        return []
    zf = zipfile.ZipFile(io.BytesIO(raw))
    name = zf.namelist()[0]
    raw_txt = zf.read(name)
    with open(os.path.join(save_dir, f"{county}{year}Accidents.txt"), "wb") as f:
        f.write(raw_txt)
    return raw_txt.decode("latin-1").splitlines()


def in_town(p, muni_name, muni_code):
    """Is this record the town's? By code where there is one, else by name.

    The key field is year(4) + county(2) + municipality(2) + case number.
    """
    if muni_code:
        return p[I_KEY][4:8] == muni_code
    return p[I_MUNI] == muni_name


def crash_type(p):
    # Only pedestrian involvement is unambiguously flagged in this table.
    if (int(p[I_PEDK] or 0) + int(p[I_PEDI] or 0)) > 0:
        return "pedestrian"
    return "vehicle"  # bicycle is NOT reliably distinguishable from this table


def coords(p):
    la, lo = p[I_LAT].strip(), p[I_LNG].strip()
    if not (la and lo):
        return "", ""
    try:
        laf, lof = float(la), -abs(float(lo))
        # sanity box: New Jersey only
        if 38.5 <= laf <= 41.5 and -75.6 <= lof <= -73.8:
            return f"{laf:.6f}", f"{lof:.6f}"
    except ValueError:
        pass
    return "", ""


def geocode(location, cross, cache, place):
    """Best-effort intersection geocode via OSM Nominatim. Approximate."""
    key = (location, cross)
    if key in cache:
        return cache[key]
    q = f"{location} and {cross}, {place}, New Jersey, USA"
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"format": "json", "limit": 1, "q": q})
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        import json
        d = json.loads(urllib.request.urlopen(req, timeout=30).read())
        res = (f"{float(d[0]['lat']):.6f}", f"{float(d[0]['lon']):.6f}") if d else ("", "")
    except Exception:
        res = ("", "")
    cache[key] = res
    time.sleep(1.1)  # Nominatim rate limit
    return res


def main():
    ap = argparse.ArgumentParser()
    add_town_arg(ap)
    ap.add_argument("--county")
    ap.add_argument("--municipality", help="as it appears in the data; overrides --town")
    ap.add_argument("--years", nargs="+", type=int, required=True)
    ap.add_argument("--out", default="njdot_hopewell.csv")
    ap.add_argument("--geocode", action="store_true",
                    help="fill missing coords from the intersection text (approximate)")
    ap.add_argument("--strict", action="store_true",
                    help="stop if any year fails to download, instead of skipping it")
    args = ap.parse_args()
    town = TOWNS[args.town]
    county = args.county or town["county"]
    muni_name = args.municipality or town["muni_name"]
    muni_code = None if args.municipality else town["muni_code"]
    save_dir = os.path.dirname(os.path.abspath(args.out))

    rows, gc_cache = [], {}
    for year in args.years:
        lines = fetch_year(county, year, save_dir)
        if args.strict and not lines:
            sys.exit(f"{year} could not be downloaded; nothing written.")
        hits = 0
        for line in lines:
            p = [c.strip() for c in line.split(",")]
            if len(p) <= I_LNG or not in_town(p, muni_name, muni_code):
                continue
            hits += 1
            case = p[I_KEY][8:].strip()          # drop year+county+muni prefix
            mm, dd, yy = p[I_DATE].split("/")
            date = f"{yy}-{mm}-{dd}"
            t = p[I_TIME].zfill(4)
            time_s = f"{t[:2]}:{t[2:]}" if t.strip("0") else ""
            cross = (p[I_CROSS_B] or p[I_CROSS_A]).strip()
            location = p[I_LOCATION].strip()
            loc_label = f"{location} & {cross}" if cross and cross not in ("AT",) else location
            lat, lng = coords(p)
            if not (lat and lng) and args.geocode and location:
                lat, lng = geocode(location, cross, gc_cache, town["label"])
            rows.append({
                "id": case, "date": date, "time": time_s,
                "municipality": town["label"], "location": loc_label,
                "lat": lat, "lng": lng, "crash_type": crash_type(p),
                "severity": SEVERITY.get(p[I_SEVERITY], "other"),
                "description": "", "source_url": "",
            })
        print(f"  {year}: {hits} {muni_name} crashes", file=sys.stderr)

    hdr = ["id","date","time","municipality","location","lat","lng",
           "crash_type","severity","description","source_url"]
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=hdr)
        w.writeheader(); w.writerows(rows)

    n_coord = sum(1 for r in rows if r["lat"] and r["lng"])
    print(f"\nWrote {len(rows)} rows -> {args.out}  ({n_coord} with coordinates)", file=sys.stderr)


if __name__ == "__main__":
    main()
