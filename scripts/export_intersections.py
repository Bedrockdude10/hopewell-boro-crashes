#!/usr/bin/env python3
"""Write a town's road intersections from streets.json, for the map to rank.

  python3 scripts/export_intersections.py --town millstone-twp streets.json intersections.json

Only names and positions: the page counts the crashes itself, from the same CSV
its pins come from, so the list can't disagree with the map.
"""
import argparse, collections, json

from build_njdot_rows import Streets, display_name, metres, norm
from towns import TOWNS, add_town_arg

# Junction nodes this close are one intersection: OSM draws an offset crossroads
# or a divided road as several.
SAME_INTERSECTION_M = 30
# How far from an intersection the page counts crashes: DANGER_RADIUS_M in town-map/town.js.
COUNTED_M = 76


def main():
    ap = argparse.ArgumentParser()
    add_town_arg(ap)
    ap.add_argument("streets")
    ap.add_argument("out")
    args = ap.parse_args()
    st = Streets(args.streets, TOWNS[args.town])

    roads = collections.defaultdict(set)
    for key, first in st.intersections.items():
        a, b = key.split("|")
        # "Stage Coach Road" and "Stagecoach Road" are one road
        if norm(a) == norm(b):
            continue
        for nd in st.junction_nodes.get(key, [first]):
            if st.in_town(*nd):
                roads[tuple(nd)] |= {a, b}

    circles = json.load(open(args.streets)).get("circles", [])

    def circle_of(nodes):
        return next((c for c in circles
                     if any(metres(n, r) < 1 for n in nodes for r in c["ring"])), None)

    # The junctions around one traffic circle start as one group.
    groups = [g for g in ([list(nd) for nd in sorted(roads) if circle_of([nd]) is c]
                          for c in circles) if g]
    for nd in sorted(roads):
        if any(list(nd) in g for g in groups):
            continue
        near = [g for g in groups if any(metres(nd, m) <= SAME_INTERSECTION_M for m in g)]
        groups = [g for g in groups if g not in near] + [[nd] + [m for g in near for m in g]]

    out = []
    for g in groups:
        names = {}
        for n in sorted(set().union(*(roads[tuple(m)] for m in g))):
            names[norm(n)] = display_name(n)      # one spelling of each road
        *rest, last = names.values()
        name = f"{', '.join(rest)} & {last}"
        circle = circle_of(g)
        if circle:
            # Centred on the ring, and counted as far out from the ring as from a crossroads.
            ring = circle["ring"]
            mid = [(min(v) + max(v)) / 2 for v in zip(*ring)]
            out.append({"name": circle["name"] or name,
                        "lat": round(mid[0], 6), "lng": round(mid[1], 6),
                        "radius_m": round(max(metres(mid, r) for r in ring) + COUNTED_M)})
            continue
        out.append({"name": name,
                    "lat": round(sum(m[0] for m in g) / len(g), 6),
                    "lng": round(sum(m[1] for m in g) / len(g), 6)})
    out.sort(key=lambda i: (i["name"], i["lat"]))
    with open(args.out, "w") as f:
        f.write("[\n" + ",\n".join(json.dumps(i) for i in out) + "\n]\n")
    print(f"{len(out)} intersections -> {args.out}")


if __name__ == "__main__":
    main()
