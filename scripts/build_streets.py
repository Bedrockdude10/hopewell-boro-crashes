#!/usr/bin/env python3
"""Build the street/intersection index the crash map places its pins from.

ONE Overpass query for the whole town (cached to data/osm_ways.json), then
every intersection is computed locally by looking for OSM nodes shared by two
differently-named ways.

This replaces the per-intersection geocoding geocode_cache.py did: it is one
request instead of dozens, it can't half-fail, and it yields the real junction
node rather than a geocoder's guess. It also gives build_njdot_rows.py the
canonical list of borough street names, which is what lets a raw NJDOT token
like "N GREENWOOD AVE" or "CR 569" be matched without a hand-written alias.

  python3 scripts/build_streets.py                        # Hopewell Borough
  python3 scripts/build_streets.py --town millstone-twp

Pass --refresh (or delete data/osm_ways.json) to re-query Overpass.
"""
import argparse, collections, json, os, sys, time, urllib.parse, urllib.request

from towns import TOWNS, add_town_arg

UA = "hopewell-crash-map/1.0 (+github.com/bedrockdude10)"
ENDPOINTS = ["https://overpass-api.de/api/interpreter",
             "https://overpass.kumi.systems/api/interpreter",
             "https://overpass.private.coffee/api/interpreter"]


# OSM ref prefix -> who maintains it. Broad Street is CR 518, a COUNTY road, so
# most of the borough's crashes are Mercer County's to fix, not the borough's.
def jurisdiction(ref, local="borough"):
    r = (ref or "").upper()
    if r.startswith(("NJ ", "US ", "I ")):
        return "state"
    if r.startswith("CR "):
        return "county"
    return local


# Named ways no car drives. Hopewell Township's trails include several called "Blue",
# which a record's "BLUE SPRUCE" would otherwise match.
NOT_ROADS = {"path", "footway", "cycleway", "bridleway", "steps", "track", "pedestrian",
             "construction", "proposed"}


def overpass_query(rel, lookup=None, unnamed_routes=False, margin_m=0):
    """The Overpass query for one town's boundary and roads.

    Scope by RELATION, never by bare name. There are Hopewells in Pennsylvania,
    Illinois and Nova Scotia; area[name="Hopewell"] matches every one of them and
    Overpass silently UNIONS them, so a name query returns streets tagged PA 641,
    IL 29 and NS 374 alongside the borough's. Where no relation id is on file,
    `lookup` finds it inside one named New Jersey county, and main() stops unless
    exactly one relation comes back.

    `margin_m` also fetches roads that only come within that distance of the
    boundary: where a road runs along the town line, half its cross streets are
    in the next town and would otherwise have no junction.
    """
    if rel:
        find = f'rel({int(rel)})->.town;'
    else:
        find = ('area["ISO3166-2"="US-NJ"][admin_level=4]->.nj;'
                f'rel(area.nj)[boundary=administrative][admin_level=6][name="{lookup["county"]}"];'
                'map_to_area->.county;'
                'rel(area.county)[boundary=administrative][admin_level=8]'
                f'[name~"{lookup["name"]}"]->.town;')
    where = ['area.a'] + ([f'around.edge:{int(margin_m)}'] if margin_m else [])
    keys = ['name'] + (['ref'] if unnamed_routes else [])
    roads = "".join(f'way({w})[highway][{k}];' for w in where for k in keys)
    if len(where) * len(keys) > 1:
        roads = f'({roads});'
    if margin_m:
        roads = 'way(r.town)->.edge;' + roads
    return ('[out:json][timeout:120];' + find + '.town out geom;'
            '.town map_to_area->.a;' + roads + 'out geom;')


def overpass(q):
    last = None
    for attempt in range(9):
        if attempt and attempt % len(ENDPOINTS) == 0:
            time.sleep(15 * attempt // len(ENDPOINTS))      # all were busy; let them clear
        ep = ENDPOINTS[attempt % len(ENDPOINTS)]
        try:
            data = urllib.request.urlopen(urllib.request.Request(
                ep, data=urllib.parse.urlencode({"data": q}).encode(),
                headers={"User-Agent": UA}), timeout=120).read()
            found = json.loads(data)
            # A server short of time or missing an area answers 200 with part of the data.
            if found.get("remark") or not any(e["type"] == "way" for e in found["elements"]):
                raise ValueError(found.get("remark") or "answered without any roads")
            return found
        except Exception as e:
            last = e
            print(f"    [{ep.split('/')[2]}] {str(e)[:60]}", file=sys.stderr)
    sys.exit(f"Overpass failed after 9 attempts: {last}")


def main():
    ap = argparse.ArgumentParser()
    add_town_arg(ap)
    ap.add_argument("--osm-relation",
                    help="OSM relation id of the municipality boundary; overrides --town")
    ap.add_argument("--cache", default="data/osm_ways.json")
    ap.add_argument("--out", default="data/streets.json")
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    town = TOWNS[args.town]
    rel = args.osm_relation or town["osm_relation"]

    if args.refresh or not os.path.exists(args.cache):
        print(f"Querying Overpass for {town['label']}...", file=sys.stderr)
        raw = overpass(overpass_query(rel, town.get("osm_lookup"), town["unnamed_routes"],
                                      town["road_margin_m"]))
        os.makedirs(os.path.dirname(args.cache) or ".", exist_ok=True)
        json.dump(raw, open(args.cache, "w"))
    else:
        raw = json.load(open(args.cache))
        print(f"Using cached {args.cache} (--refresh to re-query)", file=sys.stderr)

    # Caches written before the boundary was part of the query have no relation.
    rels = [e for e in raw.get("elements", []) if e.get("type") == "relation"]
    if len(rels) > 1 or (not rels and not rel):
        sys.exit(f"Expected one boundary for {town['label']}, found "
                 f"{[(r['id'], r.get('tags', {}).get('name')) for r in rels]}")
    if rels:
        rel = str(rels[0]["id"])

    def road_name(t):
        return t.get("name") or (t.get("ref") if town["unnamed_routes"] else None)

    ways = [e for e in raw.get("elements", [])
            if e.get("type") == "way" and e.get("geometry") and road_name(e.get("tags", {}))
            and e["tags"].get("highway") not in NOT_ROADS]
    if not ways:
        sys.exit("No named ways with geometry in the Overpass response.")

    coord, node2names = {}, collections.defaultdict(set)
    streets, lines = {}, collections.defaultdict(list)
    for w in ways:
        t = w["tags"]
        name, ref = road_name(t), t.get("ref", "")
        prev = streets.get(name)
        # A street's ref/class can differ per way; keep the one that carries a
        # ref, since that is what decides jurisdiction.
        if prev is None or (ref and not prev.get("ref")):
            streets[name] = {"ref": ref, "highway": t.get("highway", ""),
                             "jurisdiction": jurisdiction(ref, town["local_jurisdiction"])}
        for r in filter(None, (x.strip() for x in ref.split(";"))):
            if r not in streets[name].setdefault("refs", []):
                streets[name]["refs"].append(r)
        lines[name].append([[round(g["lat"], 6), round(g["lon"], 6)] for g in w["geometry"]])
        for nd, g in zip(w.get("nodes", []), w["geometry"]):
            coord[nd] = (g["lat"], g["lon"])
            node2names[nd].add(name)

    # every junction of two differently-named streets
    inter = {}
    for nd, names in node2names.items():
        if len(names) < 2:
            continue
        ns = sorted(names)
        for i in range(len(ns)):
            for j in range(i + 1, len(ns)):
                inter.setdefault(f"{ns[i]}|{ns[j]}", []).append(
                    [round(coord[nd][0], 6), round(coord[nd][1], 6)])

    # Stitch each street's ways into maximal continuous chains. OSM splits a
    # street at every tag change, so "West Broad Street" arrives as 3 separate
    # ways; walking an offset along one of them stops dead at the way boundary,
    # which made even a 20 ft offset unresolvable.
    def stitch(ways_pts):
        chains = [list(w) for w in ways_pts]
        merged = True
        while merged:
            merged = False
            for i in range(len(chains)):
                for j in range(len(chains)):
                    if i == j or not chains[i] or not chains[j]:
                        continue
                    a, b = chains[i], chains[j]
                    if a[-1] == b[0]:
                        chains[i] = a + b[1:]
                    elif a[-1] == b[-1]:
                        chains[i] = a + b[-2::-1]
                    elif a[0] == b[-1]:
                        chains[i] = b + a[1:]
                    elif a[0] == b[0]:
                        chains[i] = a[::-1] + b[1:]
                    else:
                        continue
                    chains[j] = []
                    merged = True
                    break
                if merged:
                    break
        return [c for c in chains if len(c) > 1]

    lines = {k: stitch(v) for k, v in sorted(lines.items())}

    # Traffic circles: the ring is one place however many roads join it.
    rings = [e for e in raw["elements"] if e.get("type") == "way" and e.get("geometry")
             and e.get("tags", {}).get("junction") in ("circular", "roundabout")]
    circles = []
    for ring in stitch([[[round(g["lat"], 6), round(g["lon"], 6)] for g in w["geometry"]]
                        for w in rings]):
        names = [w["tags"]["alt_name"] for w in rings if w["tags"].get("alt_name")
                 and [round(w["geometry"][0]["lat"], 6), round(w["geometry"][0]["lon"], 6)] in ring]
        circles.append({"name": names[0] if names else "", "ring": ring})

    # The boundary's rings, for "is this point in town?" and the map outline. Inner
    # ones are other towns: Hopewell Township surrounds Pennington and Hopewell Borough.
    boundary = stitch([[[round(g["lat"], 6), round(g["lon"], 6)] for g in m["geometry"]]
                       for r in rels for m in r.get("members", [])
                       if m.get("type") == "way" and m.get("role") in ("outer", "inner", "")
                       and m.get("geometry")])
    if any(ring[0] != ring[-1] for ring in boundary):
        sys.exit("The boundary did not close into rings; re-run with --refresh.")

    out = {"osm_relation": rel,
           "boundary": boundary,
           "attribution": "Road geometry (c) OpenStreetMap contributors, ODbL",
           "streets": streets,
           # every centreline polyline per street, so an offset recorded as
           # "1584 ft E of Windsor Way" can be walked ALONG the roadway instead
           # of dead-reckoned in a straight cardinal line off the junction
           "lines": lines,
           "circles": circles,
           # the first node of each pair, which is all a pair that meets once needs
           "intersections": {k: v[0] for k, v in sorted(inter.items())},
           # every node, for pairs that meet more than once: a loop road, or two
           # routes that join and part again kilometres apart
           "junction_nodes": {k: v for k, v in sorted(inter.items()) if len(v) > 1}}
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    json.dump(out, open(args.out, "w"), indent=1)

    byj = collections.Counter(s["jurisdiction"] for s in streets.values())
    print(f"\n{len(streets)} streets, {len(out['intersections'])} intersections "
          f"-> {args.out}", file=sys.stderr)
    print(f"jurisdiction: {dict(byj)}", file=sys.stderr)


if __name__ == "__main__":
    main()
