#!/usr/bin/env python3
"""Fetch NJDOT's milepost points around a town, for placing crashes by milepost.

  python3 scripts/pull_mileposts.py streets.json mileposts.json

Crash records carry a Standard Route Identifier (SRI) and a milepost on that
route. NJDOT publishes the position of every tenth of a mile on every SRI; this
saves the ones in and around the town as {SRI: [[milepost, lat, lng], ...]}.
"""
import collections, json, sys, time, urllib.parse, urllib.request

URL = ("https://services.arcgis.com/HggmsDF7UJsNN1FK/arcgis/rest/services/"
       "New_Jersey_Standard_Route_Id_And_Milepost/FeatureServer/0/query")
PAGE = 1000                 # the server's own maximum
PAD_DEG = 0.01              # about 1 km, so a route can be followed over the line


def page(where, offset):
    q = urllib.parse.urlencode({
        "where": where, "outFields": "SRI,MP,Longitude,Latitude", "returnGeometry": "false",
        "orderByFields": "OBJECTID", "resultOffset": offset, "resultRecordCount": PAGE,
        "f": "json"})
    req = urllib.request.Request(f"{URL}?{q}", headers={"User-Agent": "hopewell-crash-map/1.0"})
    for attempt in range(4):
        try:
            found = json.loads(urllib.request.urlopen(req, timeout=60).read())
            if "error" in found:
                raise ValueError(found["error"])
            return [f["attributes"] for f in found["features"]]
        except Exception as e:
            last = e
            time.sleep(2 ** attempt)
    sys.exit(f"NJDOT's milepost server failed: {last}")


def main():
    src, out = sys.argv[1:3]
    pts = [p for ring in json.load(open(src))["boundary"] for p in ring]
    if not pts:
        sys.exit(f"{src} has no boundary; rebuild it with build_streets.py --refresh")
    lats, lngs = [p[0] for p in pts], [p[1] for p in pts]
    where = (f"Latitude BETWEEN {min(lats) - PAD_DEG:.4f} AND {max(lats) + PAD_DEG:.4f} AND "
             f"Longitude BETWEEN {min(lngs) - PAD_DEG:.4f} AND {max(lngs) + PAD_DEG:.4f}")
    routes, offset = collections.defaultdict(list), 0
    while True:
        got = page(where, offset)
        for a in got:
            routes[a["SRI"]].append([a["MP"], round(a["Latitude"], 6), round(a["Longitude"], 6)])
        if len(got) < PAGE:
            break
        offset += PAGE
    if not routes:
        sys.exit("NJDOT's milepost server returned nothing for this area.")
    with open(out, "w") as f:
        json.dump({sri: sorted(v) for sri, v in sorted(routes.items())}, f)
    print(f"{sum(map(len, routes.values()))} mileposts on {len(routes)} routes -> {out}",
          file=sys.stderr)


if __name__ == "__main__":
    main()
