# Hopewell Township Crash Map

The crash map for Hopewell Township in Mercer County (not the one in Cumberland
County). Served at `/hopewell-boro-crashes/hopewell-twp/`. It is the same page as
[Millstone's](../millstone/README.md), which explains the intersection ranking; the
styles and script all the town pages share are in `town-map/`.

## Updating the data

```bash
scripts/build_town.sh hopewell-twp hopewell-twp    # 2019-2023
```

Read the summary it prints, then commit the three files in `data/`. What is particular
to the township (road names, misfiled records) is in `scripts/towns.py`. 2023 is the
last year NJDOT published in this format.

## The data committed now

2,233 crashes, 2019-2023; 2,206 are on the map, including all 5 fatal ones.

- **1,860** are placed from the junction the record names.
- **309** name no junction that could be found and sit at the record's route milepost,
  from NJDOT's own milepost map. Most are on I-295, where State Police often round to a
  tenth of a mile or more.
- **27** give only a street address. `address_points.json` holds where the Census
  Bureau's geocoder puts each one; the address is the property, not the exact spot.
- **10** use the record's own coordinates. NJDOT has them for few Mercer County crashes,
  and before 2023 many are kilometres off, so they are the last resort.
- **27** could not be placed.

The milepost also settles which junction is meant when the names fit several, such as
Route 546 at Blackwell Road. Where a pin and its record's milepost can be compared, they
are about 4 m apart at the median and within 50 m for nine in ten. About 70 differ by more
than 300 m; there the junction, which takes two road names agreeing, is kept.

NJDOT files 2,277 records under the township. 44 are left out:

- 40 are on Hopewell Borough's own streets, well inside the borough.
- 3 are elsewhere in New Jersey: I-295 in Burlington and Gloucester counties, and
  Route 31 in Warren County.
- 1 is the same crash entered twice.

## Most dangerous intersections

The top three keep their order at a 40, 76 or 100 m radius.

**The Pennington Circle (Routes 31, 546 and 640) is several junctions here**, because its
entries are more than 30 m apart. "Blackwell Road & Pennington Road", third with a score
of 55, is one side of it. Counted as one place, everything within 150 m of its centre is
142 crashes with a score of 95, which would rank first.
