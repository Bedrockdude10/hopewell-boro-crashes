#!/usr/bin/env python3
"""Write a town's boundary from streets.json as GeoJSON, for the map's outline.

  python3 export_boundary.py streets.json boundary.geojson
"""
import json, sys


def main():
    src, out = sys.argv[1:3]
    d = json.load(open(src))
    if not d.get("boundary"):
        sys.exit(f"{src} has no boundary; rebuild it with build_streets.py --refresh")
    # GeoJSON is [lng, lat]; streets.json is [lat, lng]
    lines = [[[lng, lat] for lat, lng in ring] for ring in d["boundary"]]
    json.dump({"type": "Feature",
               "properties": {"osm_relation": d["osm_relation"],
                              "attribution": d["attribution"]},
               "geometry": {"type": "MultiLineString", "coordinates": lines}},
              open(out, "w"))


if __name__ == "__main__":
    main()
