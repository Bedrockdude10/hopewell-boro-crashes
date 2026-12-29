#!/usr/bin/env python3
"""Build map-ready rows from NJDOT crash records for one municipality.

Classifies crash type from the NJTR-1 code, geocodes the exact intersection
(via geocode_cache.json, produced by geocode_cache.py), offsets by the recorded
distance+direction from the cross street, and writes a factual description.
Outputs a CSV in the site schema.

Reads every "*Accidents.txt" in --datadir. Locations come from resolving the two
road-name fields against the town's OSM street/intersection index
(data/streets.json, from build_streets.py) and taking the real junction node.
geocode_cache.json is still consulted as a fallback for junctions OSM does not
have, and manual_overrides.json ({case_id: [lat, lng]}) places the rest.

Mercer's NJDOT lat/lng are not usable for placement -- only 1 of the borough's
2021-22 records carries a pair, and that one is ~24 km off. They ARE used as a
sanity check: two records filed as HOPEWELL BORO carry coordinates in Hopewell
TOWNSHIP (Mercer and Cumberland), and --drop-outside discards those.

What differs per town (names, codes, aliases, whether a record's own coordinates
may place it) is in towns.py; pick one with --town.
"""
import argparse, collections, csv, difflib, glob, json, math, os, re, sys

from pull_njdot import in_town
from towns import TOWNS, add_town_arg

ABBR = {" AVE": " Avenue", " ST": " Street", " RD": " Road", " PL": " Place",
        " DR": " Drive", " LN": " Lane", " CT": " Court", " PK": " Park"}

# Comparison-key suffix expansion, so "N GREENWOOD AVE" and OSM's
# "North Greenwood Avenue" reduce to the same string.
SUFFIX = {"AVE": "AVENUE", "AV": "AVENUE", "ST": "STREET", "RD": "ROAD",
          "PL": "PLACE", "DR": "DRIVE", "LN": "LANE", "CT": "COURT",
          "TER": "TERRACE", "TERR": "TERRACE", "BLVD": "BOULEVARD",
          "PKWY": "PARKWAY", "HWY": "HIGHWAY", "N": "NORTH", "S": "SOUTH",
          "E": "EAST", "W": "WEST"}

DIRWORD = ("NORTH", "SOUTH", "EAST", "WEST")

# NJTR-1 crash type code -> (schema crash_type, description phrase)
CT = {
    "01": ("vehicle", "rear-end collision"), "02": ("vehicle", "same-direction sideswipe"),
    "03": ("vehicle", "right-angle collision"), "04": ("vehicle", "opposite-direction collision"),
    "05": ("vehicle", "opposite-direction sideswipe"), "06": ("vehicle", "collision with a parked vehicle"),
    "07": ("vehicle", "left-turn / U-turn collision"), "08": ("vehicle", "backing collision"),
    "09": ("vehicle", "encroachment collision"), "10": ("other", "overturn"),
    "11": ("vehicle", "collision with a fixed object"), "12": ("other", "collision with an animal"),
    "13": ("pedestrian", "pedestrian crash"), "14": ("bicycle", "crash involving a bicyclist"),
    "15": ("other", "collision with a non-fixed object"), "16": ("other", "railcar collision"),
}
SEV = {"F": ("fatal", "Fatal"), "I": ("injury", "Injury"), "P": ("property_damage", "Property-damage")}
# Junctions this close together are one place (an interchange, a divided road).
SAME_PLACE_M = 400
# How far a milepost may stray from "this far from that junction" and still be believed.
MILEPOST_SLACK_M = 150

DIRDEG = {"N": (1, 0), "S": (-1, 0), "E": (0, 1), "W": (0, -1)}


def titlecase(s):
    s = re.sub(r"\*+", "", s)
    s = re.sub(r"\s+", " ", s.strip()).title()
    for k, v in ABBR.items():
        if s.upper().endswith(k):
            s = s[:len(s) - len(k)] + v
    return s


def norm(s):
    """Comparison key: full-word suffixes, no punctuation, no spaces."""
    s = re.sub(r"[^A-Z0-9 ]", " ", s.upper())
    s = re.sub(r"\s+", " ", s).strip()
    return "".join(SUFFIX.get(w, w) for w in s.split())


def route_ref(tok, known=()):
    """A road token that names a numbered route -> its OSM-style ref, else "".

    Covers every spelling the records use: "ROUTE 518", "CR 569",
    "MERCER COUNTY 654", "ROUTE 569 / PRINCETON AVE", "INTERSTATE 195".

    "ROUTE 33" does not say whether the route is a state or a county one, so it
    is matched against `known`, the refs OSM has in the town: whichever system
    carries that number there. With no match it is taken as a county road, which
    every numbered route through Hopewell Borough is (518, 569).
    """
    t = re.sub(r"[^A-Z0-9 ]", " ", tok.upper())
    t = re.sub(r"\s+", " ", t).strip()
    # "ROUTE 527 ALTERNATE" is a different road from Route 527; OSM has it as 527A.
    t = re.sub(r"\b(\d+) ALT(?:ERNATE)?\b", r"\1A", t)
    m = re.match(r"^(?:[A-Z]+ COUNTY|COUNTY(?: ROUTE| ROAD| RD| HWY)?|CR|CO)\s+(\d+A?)\b", t)
    if m:
        return f"CR {m.group(1)}"
    m = re.match(r"^(?:INTERSTATE(?: HIGHWAY)?|I)\s*(\d+)", t)
    if m:
        return f"I {m.group(1)}"
    m = re.match(r"^(?:STATE (?:HIGHWAY|ROUTE)|NJ STATE HIGHWAY|ROUTE|RT|NJ|SR|SH|US|R)\s+(\d+A?)\b", t)
    if m:
        for system in ("NJ", "US", "I", "CR"):
            if f"{system} {m.group(1)}" in known:
                return f"{system} {m.group(1)}"
        return f"CR {m.group(1)}"
    return ""


def display_name(road):
    """A route as people write it: "I 195" -> "I-195", titlecased "Nj 33" -> "NJ 33"."""
    return re.sub(r"\bNj (?=\d)", "NJ ", re.sub(r"^I (\d+)$", r"I-\1", road))


def in_rings(lat, lng, rings):
    """Even-odd point-in-polygon over the boundary's rings."""
    inside = False
    for ring in rings:
        for (y1, x1), (y2, x2) in zip(ring, ring[1:]):
            if (y1 > lat) != (y2 > lat) and lng < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


def metres_to_rings(lat, lng, rings):
    """Distance from a point to the nearest edge of the boundary's rings."""
    best = math.inf
    for ring in rings:
        for p, q in zip(ring, ring[1:]):
            # each end as (east, north) metres from the point
            x1, y1, x2, y2 = (f for e in (p, q) for f in (
                (e[1] - lng) * 111320.0 * math.cos(math.radians(lat)),
                (e[0] - lat) * 111320.0))
            dx, dy = x2 - x1, y2 - y1
            length2 = dx * dx + dy * dy
            t = max(0.0, min(1.0, -(x1 * dx + y1 * dy) / length2)) if length2 else 0.0
            best = min(best, math.hypot(x1 + t * dx, y1 + t * dy))
    return best


class Streets:
    """The town's OSM street and junction index."""

    def __init__(self, path, town):
        d = json.load(open(path))
        self.streets = d["streets"]
        self.boundary = d.get("boundary") or []
        self.bbox = town["bbox"]
        self.margin_m = town["boundary_margin_m"]
        self.name_alias = town["name_alias"]
        self.lines = d.get("lines", {})
        self.intersections = d["intersections"]
        self.junction_nodes = d.get("junction_nodes", {})
        self.nearest_junction = town["use_record_coords"]
        self.by_norm = {norm(n): n for n in self.streets}
        # Records routinely give the bare name where OSM splits a street into
        # directional halves ("GREENWOOD AVE" for North/South Greenwood Avenue),
        # and sometimes the wrong suffix ("HAMILTON ST" for Hamilton Avenue).
        # Index both relaxations; each maps to EVERY street it could mean, and
        # the junction lookup decides which one the crash is actually on.
        self.by_undirected = collections.defaultdict(list)
        self.by_stem = collections.defaultdict(list)
        for n in self.streets:
            words = norm(n.upper()) and re.sub(r"[^A-Z0-9 ]", " ", n.upper()).split()
            words = [SUFFIX.get(w, w) for w in words]
            if words and words[0] in DIRWORD:
                self.by_undirected["".join(words[1:])].append(n)
            body = words[1:] if words and words[0] in DIRWORD else words
            if len(body) > 1:
                self.by_stem["".join(body[:-1])].append(n)
        self.by_ref = collections.defaultdict(list)
        for n, s in self.streets.items():
            # two routes sharing a road are one ref in OSM: "CR 524;CR 571"
            for r in s.get("refs") or filter(None, (x.strip() for x in s.get("ref", "").split(";"))):
                self.by_ref[r].append(n)
        for r, names in town["ref_alias"].items():
            for n in names:
                if n in self.streets and n not in self.by_ref[r]:
                    self.by_ref[r].append(n)
        self.subs = {}
        self.last_junction_a = self.last_junction_b = ""
        self.unresolved = collections.Counter()

    def in_town(self, lat, lng):
        """Inside the boundary (or within the town's margin of it), or the padded
        box where no boundary is on file."""
        if self.boundary:
            return in_rings(lat, lng, self.boundary) or (
                self.margin_m > 0
                and metres_to_rings(lat, lng, self.boundary) <= self.margin_m)
        s, w, n, e = self.bbox
        return s <= lat <= n and w <= lng <= e

    def resolve(self, tok):
        """A raw NJDOT road token -> (street names, route refs).

        A field can hold several identities -- "ROUTE 518 / E BROAD ST",
        "N LANNING AVE / S LANNING AVE" -- and which one pins the crash depends
        on what the OTHER field says, so every reading is kept and the junction
        lookup picks the pair that actually meets.
        """
        tok = re.sub(r"\*+", "", tok).strip()
        tok = re.sub(r"^\d+\s+", "", tok)      # drop a house number: "62 E BROAD ST"
        if not tok:
            return [], []
        names, refs = [], []
        for part in [x.strip() for x in re.split(r"[/;()]", tok) if x.strip()]:
            r = route_ref(part, self.by_ref)
            if r:
                if r not in refs:
                    refs.append(r)
                continue
            k = norm(part)
            words = [SUFFIX.get(w, w) for w in re.sub(r"[^A-Z0-9 ]", " ", part.upper()).split()]
            stem = "".join(words[:-1]) if len(words) > 1 else ""
            if k in self.by_norm:
                got, why = [self.by_norm[k]], ""
            elif k in self.name_alias:
                got, why = list(self.name_alias[k]), "  (alias)"
            elif self.by_undirected.get(k):
                got, why = list(self.by_undirected[k]), "  (either half)"
            elif self.by_stem.get(stem):
                got, why = list(self.by_stem[stem]), "  (suffix differs)"
            elif len(k) >= 5 and len(pre := [n for q, n in self.by_norm.items()
                                             if q.startswith(k)]) == 1:
                got, why = pre, "  (cut short)"     # the field is fixed-width
            else:                               # near-match for hand-entry typos
                close = difflib.get_close_matches(k, list(self.by_norm), n=1, cutoff=0.86)
                if not close:
                    self.unresolved[part] += 1
                    continue
                got, why = [self.by_norm[close[0]]], "  (near-match)"
            self.subs.setdefault(part, ", ".join(got) + why)
            for nm in got:
                if nm not in names:
                    names.append(nm)
        return names, refs

    def expand(self, names, refs):
        """All street names a field could mean, named ones first."""
        out = list(names)
        for r in refs:
            for n in self.by_ref.get(r, []):
                if n not in out:
                    out.append(n)
        return out

    def walk(self, name, start, dist_m, direction):
        """Walk `dist_m` ALONG `name`'s centreline from `start`, going `direction`.

        The records give an offset as a distance plus a compass direction from a
        cross street ("1584 ft E of Windsor Way"). Dead-reckoning that as a
        straight cardinal line puts the longer ones off the road entirely, since
        the roadway bends. Walking the OSM centreline keeps the pin on the road
        and only uses the direction to choose which way to set off.

        Returns None if the street's geometry does not reach `start`, or if the
        two ways out of it disagree with `direction` -- the caller then falls
        back to dead reckoning rather than inventing a position.
        """
        best = None
        for line in self.lines.get(name, []):
            for i, pt in enumerate(line):
                d = metres(pt, start)
                if best is None or d < best[0]:
                    best = (d, line, i)
        if best is None or best[0] > 25.0:
            return None
        _, line, i = best
        want = DIRDEG.get(direction)
        if not want:
            return None
        out = []
        for step in (1, -1):
            j, cur, travelled = i, line[i], 0.0
            while 0 <= j + step < len(line) and travelled < dist_m:
                nxt = line[j + step]
                seg = metres(cur, nxt)
                if travelled + seg >= dist_m:
                    f = (dist_m - travelled) / seg if seg else 0.0
                    cur = [cur[0] + (nxt[0] - cur[0]) * f, cur[1] + (nxt[1] - cur[1]) * f]
                    travelled = dist_m
                    break
                cur, travelled, j = nxt, travelled + seg, j + step
            if travelled <= 0:
                continue
            # score how well this way out matches the recorded direction
            dy, dx = cur[0] - line[i][0], (cur[1] - line[i][1]) * math.cos(math.radians(cur[0]))
            score = want[0] * dy + want[1] * dx
            out.append((score, travelled, cur))
        if not out:
            return None
        score, travelled, cur = max(out)
        if score <= 0 or travelled < dist_m * 0.5:
            return None                        # wrong way, or the road ran out
        return round(cur[0], 6), round(cur[1], 6)

    def best_label(self, res, expanded, lat, lng):
        """The streets a field could mean, the one to name in the label first."""
        names, refs = res
        if names or not refs:
            return expanded
        if not lat:
            return [refs[0]]
        return sorted(expanded, key=lambda n: self.metres_off(lat, lng, [n])) or [refs[0]]

    def metres_off(self, lat, lng, names):
        """Distance from a point to the nearest of these streets; inf if none is known."""
        return min((metres_to_rings(lat, lng, self.lines[n])
                    for n in names if n in self.lines), default=math.inf)

    def junction(self, a_names, b_names, near=None, named=(), away_m=None):
        """First (a, b) pair that actually meets -> its junction coords.

        Also records which pair matched (`last_junction_a` / `_b`): the first is
        the centreline walk() must follow, and both are what the location label
        must be built from -- a_names[0] can be a different CR 518 candidate
        entirely, which labelled a crash at East Broad & South Maple as being on
        Louellen Street, at the opposite end of the borough.

        Where the town's record coordinates are usable, `near` is the record's own
        point and picks among junctions the fields fit equally well: Route 571
        meets Route 524 at both ends of the stretch they share, 1.6 km apart.
        `named` holds the streets the fields name outright; a pair of those beats
        one reached only through a route number. `away_m` says `near` is the record's
        milepost, that far from the junction; the junction that best fits that wins
        outright, since "ROUTE 546 / PENNINGTON" can name several. With no usable
        point, junctions
        too far apart to be one place are a coin toss, so none is chosen.
        """
        self.ambiguous = False
        if self.nearest_junction:
            found = []
            for a in a_names:
                for b in b_names:
                    key = "|".join(sorted((a, b)))
                    # "Stage Coach Road" and "Stagecoach Road" are one road
                    if norm(a) == norm(b) or key not in self.intersections:
                        continue
                    for nd in self.junction_nodes.get(key) or [self.intersections[key]]:
                        if away_m is None:
                            fit = (-(a in named) - (b in named), metres(nd, near) if near else 0)
                        else:
                            fit = (0, abs(metres(nd, near) - away_m))
                        found.append((*fit, a, b, nd))
            if not found:
                return None
            best = min(found, key=lambda f: f[:2])
            _, _, self.last_junction_a, self.last_junction_b, nd = best
            if not near and any(f[0] == best[0] and metres(f[4], nd) > SAME_PLACE_M
                                for f in found):
                self.ambiguous = True
                return None
            return nd[0], nd[1]
        for a in a_names:
            for b in b_names:
                if a == b:
                    continue
                hit = self.intersections.get("|".join(sorted((a, b))))
                if hit:
                    self.last_junction_a, self.last_junction_b = a, b
                    return hit[0], hit[1]
        return None


class Mileposts:
    """Where each milepost on each route is, from pull_mileposts.py."""

    def __init__(self, path):
        self.routes = json.load(open(path)) if path else {}

    def at(self, sri, mp):
        """(lat, lng) of a milepost, between the two published points around it."""
        try:
            mp = float(mp)
        except ValueError:
            return None
        pts = self.routes.get(sri, [])
        for (m1, *p1), (m2, *p2) in zip(pts, pts[1:]):
            # a wider gap is a stretch outside the area fetched
            if m1 <= mp <= m2 and m2 - m1 <= 0.15:
                f = (mp - m1) / (m2 - m1) if m2 > m1 else 0.0
                return (round(p1[0] + (p2[0] - p1[0]) * f, 6),
                        round(p1[1] + (p2[1] - p1[1]) * f, 6))
        return None


def metres(a, b):
    return math.hypot((b[1] - a[1]) * 111320.0 * math.cos(math.radians(a[0])),
                      (b[0] - a[0]) * 111320.0)


def offset(lat, lng, dist_ft, direction):
    """Dead-reckon straight along a cardinal. Fallback only -- see walk()."""
    if not dist_ft or direction not in DIRDEG:
        return lat, lng
    dlat, dlng = DIRDEG[direction]
    lat += dlat * (dist_ft / 364000.0)
    lng += dlng * (dist_ft / (364000.0 * math.cos(math.radians(lat))))
    return round(lat, 6), round(lng, 6)


def g(p, i):
    return p[i].strip() if i < len(p) else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datadir", default=".")
    add_town_arg(ap)
    ap.add_argument("--municipality-name", help="value in the data file; overrides --town")
    ap.add_argument("--municipality-label", help="label written to output; overrides --town")
    ap.add_argument("--streets", default="streets.json")
    ap.add_argument("--mileposts", help="from pull_mileposts.py; without it, mileposts are ignored")
    ap.add_argument("--cache", default="geocode_cache.json")
    ap.add_argument("--overrides", default="manual_overrides.json")
    ap.add_argument("--extra", help="CSV of crashes NJDOT's files lack, in the output's columns")
    ap.add_argument("--out", default="njdot_rows.csv")
    ap.add_argument("--drop-outside", action="store_true",
                    help="discard records whose own coordinates fall outside the town")
    args = ap.parse_args()
    town = TOWNS[args.town]
    muni_name = args.municipality_name or town["muni_name"]
    muni_code = None if args.municipality_name else town["muni_code"]
    muni_label = args.municipality_label or town["label"]

    st = Streets(args.streets, town)
    mileposts = Mileposts(args.mileposts)
    stats = collections.Counter()
    geocache = json.load(open(args.cache)) if os.path.exists(args.cache) else {}
    overrides = json.load(open(args.overrides)) if os.path.exists(args.overrides) else {}
    files = sorted(glob.glob(os.path.join(args.datadir, "*Accidents.txt")))
    if not files:
        sys.exit(f"No *Accidents.txt found in {args.datadir}")

    rows, apart, seen = [], [], set()
    for path in files:
        for line in open(path, encoding="latin-1"):
            p = [c.strip() for c in line.split(",")]
            if len(p) < 47 or not in_town(p, muni_name, muni_code):
                continue
            case = g(p, 0)[8:]
            if case in town.get("misfiled", ()):
                stats["misfiled"] += 1
                continue

            try:
                rlat, rlng = float(g(p, 45)), -abs(float(g(p, 46)))
            except ValueError:
                rlat = rlng = None
            if rlat and (round(rlat, 4), round(rlng, 4)) in town["placeholder_coords"]:
                stats["placeholder_coords"] += 1
                rlat = rlng = None
            mm, dd, yy = g(p, 3).split("/")
            t = g(p, 5).zfill(4)
            # one crash can be on file twice, under slightly different locations
            if (case, g(p, 3), t) in seen:
                stats["duplicate_record"] += 1
                continue
            seen.add((case, g(p, 3), t))
            schema_type, ct_phrase = CT.get(g(p, 17), ("vehicle", "crash"))
            # The type code is the first collision only, so a crash that hurt someone
            # on foot can be coded as a left turn. The casualty counts still show it.
            if case in town.get("crash_types", {}):
                schema_type = town["crash_types"][case]
            elif schema_type != "bicycle" and any(g(p, i).strip("0") for i in (11, 12)):
                schema_type = "pedestrian"
            sev_schema, sev_word = SEV.get(g(p, 13), ("other", "Crash"))
            nveh = g(p, 18)
            loc_raw, cross_raw = g(p, 19), g(p, 38)
            dist, unit, direction = g(p, 35), g(p, 36), g(p, 37)
            try:
                dist_ft = float(dist) * (5280 if unit == "MI" else 1)
            except ValueError:
                dist_ft = 0.0
            at_int = unit == "AT" or not dist_ft

            a_res, b_res = st.resolve(loc_raw), st.resolve(cross_raw)
            a_names, b_names = st.expand(*a_res), st.expand(*b_res)
            near = (rlat, rlng) if rlat and st.in_town(rlat, rlng) else None

            at_mp = mileposts.at(g(p, 23), g(p, 24))
            if at_mp and not st.in_town(*at_mp):
                stats["milepost_outside_town"] += 1
                at_mp = None

            lat = lng = ""
            on_street = ""
            hit = st.junction(a_names, b_names, at_mp or near, a_res[0] + b_res[0],
                              away_m=None if not at_mp else 0 if at_int else dist_ft * 0.3048)
            stats["ambiguous_junction"] += st.ambiguous
            if hit:
                lat, lng = hit
                on_street = st.last_junction_a
                stats["osm_junction"] += 1
            else:
                # Kept for junctions OSM does not have; superseded in practice.
                for a in a_names:
                    for b in b_names:
                        c = geocache.get(f"{a}|{b}") or geocache.get(f"{b}|{a}")
                        if c:
                            lat, lng, = c[0], c[1]
                            stats["geocode_cache"] += 1
                            break
                    if lat:
                        break
            if lat and not at_int:
                # Which of the two roads the offset runs along is not always the
                # one the "location" field named: "MERCER COUNTY 654, 1000 ft W
                # of ROUTE 518 / LOUELLEN ST" is measured along Louellen. So try
                # every candidate roadway and keep the one the recorded
                # direction actually walks along.
                d_m = dist_ft * 0.3048
                walked = None
                for cand in ([on_street] + [x for x in a_names + b_names if x != on_street]):
                    walked = st.walk(cand, (lat, lng), d_m, direction)
                    if walked:
                        on_street = cand
                        break
                if walked and at_mp and not st.in_town(*walked):
                    walked = None              # over the line; the milepost is not
                if walked:
                    lat, lng = walked
                    stats["offset_along_road"] += 1
                else:
                    # No candidate roadway runs that way. Dead reckoning would
                    # put the pin off the road entirely, so leave it at the
                    # junction -- which is a real place -- and let the "near X"
                    # wording carry the uncertainty.
                    # Where the record's milepost agrees, it is the better answer.
                    if at_mp and metres((lat, lng), at_mp) <= 2 * d_m + MILEPOST_SLACK_M:
                        lat, lng = at_mp
                        stats["offset_by_milepost"] += 1
                    else:
                        stats["offset_at_junction"] += 1
            if at_mp and not lat:
                lat, lng = at_mp
                stats["milepost"] += 1
            if not lat and case in overrides:
                lat, lng = overrides[case]
                stats["manual_override"] += 1
            if rlat and town["use_record_coords"] and st.in_town(rlat, rlng):
                if hit:
                    # Both answers exist: how far apart they are says how far
                    # to trust the coordinates where they are the only answer.
                    apart.append(metres((lat, lng), (rlat, rlng)))
                elif not lat and (town["max_off_road_m"]
                                  < st.metres_off(rlat, rlng, a_names + b_names) < math.inf):
                    # The record contradicts itself, and nothing says which half is right.
                    stats["coords_off_named_road"] += 1
                    print(f"  {case:17} OFF ITS ROAD ({rlat}, {rlng}) {loc_raw} / {cross_raw}",
                          file=sys.stderr)
                elif not lat:
                    lat, lng = round(rlat, 6), round(rlng, 6)
                    stats["record_coords"] += 1
            if not lat:
                # A record we could not place, whose OWN coordinates are far
                # outside the town, is misfiled rather than merely vague:
                # both of these name roads (Cubby Hollow Rd, Washington
                # Crossing Bridge Rd) that are in Hopewell TOWNSHIP. This test
                # runs only after resolution failed, because Mercer's
                # coordinates are junk even on good records -- HB2021-001232
                # resolves to Broad St & Eaton Pl but claims to be 40 km away.
                if rlat and not st.in_town(rlat, rlng):
                    stats["outside_town"] += 1
                    print(f"  {case:17} OUTSIDE TOWN ({rlat}, {rlng}) "
                          f"{loc_raw} / {cross_raw}"
                          f"{' -- dropped' if args.drop_outside else ''}", file=sys.stderr)
                    if args.drop_outside:
                        continue
                stats["unplaced"] += 1

            # Label from the RESOLVED names -- and specifically from the pair the
            # junction matched, not a_names[0]. The raw fields say "MERCER COUNTY
            # 654", "CR 569" and "PRINCETON AV"; titlecasing those leaks
            # "near Cr 569" into the popup.
            if town["use_record_coords"] and not hit:
                # A route number alone covers several streets. Say the one the pin
                # is on, or with no pin, the route itself.
                a_names = st.best_label(a_res, a_names, lat, lng)
                b_names = st.best_label(b_res, b_names, lat, lng)
            road_label = (on_street or (a_names[0] if a_names else "")
                          or titlecase(loc_raw.split("/")[0]))
            shown_ref = town["ref_in_label"].get(st.streets.get(road_label, {}).get("ref"))
            if shown_ref:
                road_label += f" ({shown_ref})"
            # the offset may have been walked along the cross street instead
            cross_hit = st.last_junction_a if on_street == st.last_junction_b else st.last_junction_b
            cross_label = (cross_hit if hit else "") or (b_names[0] if b_names else "") or (
                titlecase(re.sub(r"ROUTE \d+ / ", "", cross_raw).split(" / ")[0]) if cross_raw else "")
            road_label, cross_label = display_name(road_label), display_name(cross_label)
            loc_label = (f"{road_label} & {cross_label}" if at_int
                         else f"{road_label} near {cross_label}") if cross_label else road_label

            # 2023 onwards writes distances as "50.0"
            dist_txt = "" if at_int else f"{float(dist):g} {'mi' if unit == 'MI' else 'ft'}"
            if schema_type in ("pedestrian", "bicycle"):
                who = "a pedestrian" if schema_type == "pedestrian" else "a bicyclist"
                desc = f"{sev_word} crash involving {who} and a vehicle on {road_label}"
            else:
                veh_txt = f"{nveh} vehicles" if nveh and nveh != "1" else "a vehicle"
                desc = f"{sev_word} {ct_phrase} involving {veh_txt} on {road_label}"
            if cross_label:
                desc += f" {'at' if at_int else f'about {dist_txt} {direction} of'} {cross_label}"
            desc += ". (Source: NJDOT crash record.)"

            rows.append(dict(id=case, date=f"{yy}-{mm}-{dd}",
                             time=f"{t[:2]}:{t[2:]}" if t.strip("0") else "",
                             municipality=muni_label, location=loc_label,
                             lat=lat, lng=lng, crash_type=schema_type, severity=sev_schema,
                             description=desc, source_url=""))
            print(f"  {case:15} {schema_type:10} {sev_schema:15} "
                  f"{('%s,%s' % (lat, lng)) if lat else 'NO-GEOCODE'}", file=sys.stderr)

    hdr = ["id", "date", "time", "municipality", "location", "lat", "lng",
           "crash_type", "severity", "description", "source_url"]
    if args.extra:
        with open(args.extra, newline="") as f:
            extra = list(csv.DictReader(f))
        # NJDOT may publish one later; its own record would then be a second copy.
        for x in extra:
            same = [r["id"] for r in rows if r["date"] == x["date"] and r["severity"] == x["severity"]
                    and r["crash_type"] == x["crash_type"]]
            if same:
                sys.exit(f"{x['id']} in {args.extra} looks like NJDOT's {', '.join(same)}: remove one")
        rows += extra
        stats["extra"] += len(extra)
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=hdr); w.writeheader(); w.writerows(rows)
    ok = sum(1 for r in rows if r["lat"])
    print(f"\nWrote {len(rows)} rows ({ok} placed, {len(rows) - ok} need coords) -> {args.out}",
          file=sys.stderr)
    print("placement: " + ", ".join(f"{k} {v}" for k, v in sorted(stats.items())), file=sys.stderr)
    if apart:
        apart.sort()
        print(f"record coordinates vs. OSM placement, {len(apart)} crashes with both: "
              f"median {apart[len(apart) // 2]:.0f} m apart, "
              f"90% within {apart[int(len(apart) * 0.9)]:.0f} m", file=sys.stderr)
    dupes = [k for k, v in collections.Counter(r["id"] for r in rows).items() if v > 1]
    if dupes:
        print(f"ids used more than once: {', '.join(dupes)}", file=sys.stderr)
    if st.subs:
        print("\nname substitutions:", file=sys.stderr)
        for k, v in sorted(st.subs.items()):
            print(f"  {k:34} -> {v}", file=sys.stderr)
    if st.unresolved:
        print("\nunresolved road tokens:", file=sys.stderr)
        for k, v in st.unresolved.most_common():
            print(f"  {k:34} x{v}", file=sys.stderr)


if __name__ == "__main__":
    main()
