"""What differs between the towns these scripts cover. Everything else is shared.

`--town` picks an entry; each script's own flags still override it.

muni_code is NJDOT's 4-digit county+municipality code, the most reliable way to
pick a town out of a file: the name is spelled differently between years, and New Jersey has two Millstones (this one, and
the borough in Somerset County). Hopewell matches on the name, as it always has.
"""

TOWNS = {
    "hopewell-boro": {
        "label": "Hopewell Borough",
        "county": "Mercer",
        "muni_name": "HOPEWELL BORO",
        "muni_code": None,
        "local_jurisdiction": "borough",
        # OSM relation id, not a name: see overpass_query() in build_streets.py
        "osm_relation": "170949",
        # Padded bounding box. Only used to reject records filed under the
        # borough whose own coordinates put them somewhere else entirely.
        "bbox": (40.375, -74.785, 40.400, -74.745),
        # Refs the records use that OSM does not tag on the roadway itself.
        # Mercer County 654 is West Broad Street: record HB2020-001117 names
        # "CR 654 / W BROAD ST" in a single field, and every other CR 654
        # record's cross street (N/S Lanning, Eaton/Ege, Windsor Way) meets West
        # Broad Street in OSM.
        "ref_alias": {"CR 654": ["West Broad Street"]},
        # Roads the records name by their out-of-borough name. CR 518 is called
        # Hopewell-Wertsville Road west of the borough line and West Broad Street
        # inside it, so a borough record naming the former means the west end.
        "name_alias": {"HOPEWELLWERTSVILLEROAD": ["West Broad Street"]},
        "ref_in_label": {"CR 518": "Route 518"},
        "use_record_coords": False,
        "boundary_margin_m": 0,
        "placeholder_coords": [],
        "unnamed_routes": False,
        "road_margin_m": 0,
    },
    "millstone-twp": {
        "label": "Millstone Township",
        "county": "Monmouth",
        "muni_name": "MILLSTONE TWP",
        # NJDOT's own code. The state's GIS boundary file calls the township 1333,
        # which in NJDOT's crash files is Monmouth Beach.
        "muni_code": "1332",
        "local_jurisdiction": "township",
        # No relation id on file, so the boundary is looked up inside Monmouth
        # County, New Jersey; build_streets.py stops unless exactly one matches.
        "osm_relation": None,
        "osm_lookup": {"county": "Monmouth County", "name": "^Millstone( Township)?$"},
        "bbox": None,            # the real boundary, from streets.json, is used
        "ref_alias": {},
        # Each checked against where records naming it have their own coordinates.
        # An empty list means "no such road": it stops a look-alike being used.
        "name_alias": {
            # one junction on Route 537, Burnt Tavern on one side and Anderson the other
            "BURNTTAVERNANDERSONROAD": ["Burnt Tavern Road", "Anderson Road"],
            "BEACONHILLROAD": ["Beacon Hill"],
            "COTRELLROAD": ["Cottrell Drive"],
            "CRANBERRYBROOKROAD": ["Cranbury Brook Drive"],
            "DISBROWROAD": ["Disbrow Hill Road"],
            "EMPHAIM": ["Ephraim Road"],
            "NATHANIALDRIVE": ["Nathaniel Court"],
            "PAINTISLANDROAD": ["Paint Island Spring Road"],
            "QUAILROAD": ["Quail Hill Road"],
            "STONYBROOKROAD": ["Stoney Brook Drive"],
            # not Schoolhouse Road: all four records are 1-2.4 km from it
            "SCHOOLHOUSELANE": [],
            # "(MONMOUTH COUNTY 1)" cut short by the field width, not Monmouth Road
            "MONMOUTHCOUNTY": [],
        },
        "ref_in_label": {},
        # I-195 and Route 33 crashes are recorded by milepost, with no cross
        # street to resolve, so the record's own coordinates place them -- but
        # only where they fall inside the township boundary.
        "use_record_coords": True,
        # ...and not where they are this far from both roads the record names.
        "max_off_road_m": 200,
        # Routes 537, 33 and 527A run along the township line, so crashes on them
        # often plot just across it. 138 of 2019-2023's do within 60 m; past that
        # the coordinates are scattered or plainly wrong.
        "boundary_margin_m": 60,
        # A default filled in mid-township: 2019-2022 records on a dozen
        # unrelated roads all carry it.
        "placeholder_coords": [(40.2015, -74.4291)],
        # I-195 has a ref in OSM but may have no name; index it by its ref.
        "unnamed_routes": True,
        # Also index roads this close outside the line, for the cross streets on
        # the far side of 537, 33 and 527A.
        "road_margin_m": 250,
    },
    "hopewell-twp": {
        "label": "Hopewell Township",
        "county": "Mercer",
        "muni_name": "HOPEWELL TWP",
        "muni_code": "1106",
        "local_jurisdiction": "township",
        # The one in Mercer; there is another Hopewell Township in Cumberland County.
        "osm_relation": "961743",
        "bbox": None,
        "ref_alias": {},
        "name_alias": {
            "WSHNGTNXI": ["Washington Crossing-Pennington Road"],
            "WSHINGTNCRSSNGPNNGTN": ["Washington Crossing-Pennington Road"],
            "WASHINTONCROSSINGPENN": ["Washington Crossing-Pennington Road"],
            "WASHINGTONCROSSINGPENN": ["Washington Crossing-Pennington Road"],
            "WASHINGTONCROSSING": ["Washington Crossing-Pennington Road"],
            "WASHINGTONCROSSINGROAD": ["Washington Crossing-Pennington Road"],
            "WASHINGTONCROSSINGPE": ["Washington Crossing-Pennington Road"],
            "WASHINGTONCROSSINGPEN": ["Washington Crossing-Pennington Road"],
            "WASHINGTONCROSSINGPENNING": ["Washington Crossing-Pennington Road"],
            "WASHINGTONCROSSINGPENNINGTON": ["Washington Crossing-Pennington Road"],
            "OLDWASHCROSSINGROAD": ["Old Washington Crossing-Pennington Road"],
            "OLDWASHCROSSINGPENNROAD": ["Old Washington Crossing-Pennington Road"],
            "OLDWASHINGTONCROSSINGROAD": ["Old Washington Crossing-Pennington Road"],
            "PENNINGTONL": ["Lawrenceville-Pennington Road"],
            "PENNINGTONLA": ["Lawrenceville-Pennington Road"],
            "PENNINGTONLAWRENCEVILLER": ["Lawrenceville-Pennington Road"],
            "PENNINGTONLAWRENCEVILLEROAD": ["Lawrenceville-Pennington Road"],
            "PENNTITUSVILLEROAD": ["Pennington-Titusville Road"],
            "PENNROCKYHILLROAD": ["Pennington-Rocky Hill Road"],
            "ROCKYHILLROAD": ["Hopewell-Rocky Hill Road"],
            "HOPEWELLROAD": ["Lambertville-Hopewell Road"],
            "HOPEWELLPR": ["Carter Road"],
            "HOPEWELLPRINCETONROAD": ["Carter Road"],
            "HARBOURTONWOODSVILLE": ["Harbourton-Woodsville Road"],
            "MARSHALLSCORNERWOODSVILL": ["Woodsville Road"],
            "MARSHALLSCORNERWOODSVILLEROAD": ["Woodsville Road"],
            "MOORESMILLMTROSEROAD": ["Moore's Mill-Mount Rose Road"],
            "MOORESMILLMTROAD": ["Moore's Mill-Mount Rose Road"],
            "AMMELLROAD": ["Hopewell-Amwell Road"],
            "SCOTCHROADWEST": ["West Scotch Road"],
            "TIMBERLINEDRIVE": ["North Timberlane Drive", "South Timberlane Drive"],
            "TIMBERLANEDRIVESOUTH": ["South Timberlane Drive"],
            "TIMBERLINEDRIVESOUTH": ["South Timberlane Drive"],
            "BLUESPRUCE": ["Blue Spruce Drive"],
            "HANSENCORNER": ["Hansens Corner"],
            "NORTHRT31": ["NJ 31", "Pennington Road"],
            "SOUTHRT31": ["NJ 31", "Pennington Road"],
        },
        # Coded as a right-angle crash, but NJDOT's pedestrian table has a cyclist in it.
        "crash_types": {"HT2022-018215": "bicycle"},
        # Records filed under the township that are not its crashes.
        "misfiled": {
            # On Hopewell Borough's own streets, well inside the borough line. The
            # township's police also cover the borough.
            "HB2012-003686", "HB2013-000431", "HB2013-000990", "HB2017-001521", "H2T017-016065",
            "HB2019-000162", "HB2019-000182", "HB2019-000289", "HB2019-000377", "HB2019-000527",
            "HB2019-000942", "HB2019-001273", "HB2019-001784", "HB2019-002666", "HB2019-002775",
            "HB2020-000926", "HB2020-000942", "HB2020-001120", "HB2020-001338", "HB2020-001518",
            "HB2020-001938", "HB2021-000267", "HB2021-000336", "HB2021-000748", "HB2021-000802",
            "HB2021-001335", "HB2021-001522", "HB2021-001560", "HB2021-001768", "HB2021-001834",
            "HB2021-011485", "HB2022-000065", "HB2022-000207", "HB2022-000362", "HB2022-000819",
            "HB2023-000516", "HB2023-002128", "HB2023-002198", "HB2023-002377", "HB2023-002456",
            "HT2021-000018", "HT2021-000290", "HT2021-000384", "HT2022-000354", "HT2022-001676",
            # Interstate 295 in Burlington and Gloucester counties, by their own police
            "2019-5888", "2019048432",
            # Route 31 in Washington Township, Warren County
            "2023-008776",
            # Bridgewater, Washington Borough and Trenton police
            "02-2393", "07-89", "279-08188323",
        },
        "ref_in_label": {},
        "use_record_coords": True,
        "max_off_road_m": 200,
        "boundary_margin_m": 60,
        "placeholder_coords": [],
        "unnamed_routes": True,
        "road_margin_m": 250,
    },
    "pennington-boro": {
        "label": "Pennington Borough",
        "county": "Mercer",
        "muni_name": "PENNINGTON BORO",
        "misfiled": {"07211634", "09-44809", "13-66758"},      # Paterson police
        "muni_code": "1108",
        "local_jurisdiction": "borough",
        "osm_relation": "170951",
        "bbox": None,
        "ref_alias": {},
        "name_alias": {
            "PENNTITUSVILLEROAD": ["Pennington-Titusville Road"],
            "NORTHRT31": ["NJ 31"],
            "NORTHROUTE31": ["NJ 31"],
            "BIXBYWAY": ["Bixby's Way"],
            "BIXBYSWAY": ["Bixby's Way"],
        },
        "ref_in_label": {},
        "use_record_coords": True,
        "max_off_road_m": 200,
        "boundary_margin_m": 60,
        "placeholder_coords": [],
        "unnamed_routes": True,
        "road_margin_m": 250,
    },
}

DEFAULT = "hopewell-boro"


def add_town_arg(ap):
    ap.add_argument("--town", choices=sorted(TOWNS), default=DEFAULT)
