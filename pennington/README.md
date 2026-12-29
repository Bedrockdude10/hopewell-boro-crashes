# Pennington Crash Map

The crash map for Pennington Borough in Mercer County. Served at
`/hopewell-boro-crashes/pennington/`. It is the same page as
[Millstone's](../millstone/README.md), which explains the intersection ranking; the
styles and script all the town pages share are in `town-map/`.

```bash
scripts/build_town.sh pennington-boro pennington    # 2019-2023
```

Read the summary it prints, then commit the three files in `data/`. Road names
particular to the borough are in `scripts/towns.py`.

## The data committed now

159 crashes, 2019-2023, one of them fatal; 156 are on the map. 146 are placed from the junction
the record names and 9 from its route milepost. 3 could not be placed.

`data/older_ped_bike.csv` adds the 19 pedestrian and cyclist crashes on record for
2001-2018, 18 of them on the map, outside the ranking.

One of the 159 comes from `extra_crashes.csv`, for crashes NJDOT's files lack: the pedestrian killed
at Route 31 and West Delaware Avenue on 2021-10-06. The State Police fatal crash list has
it (no. 11290); NJDOT's 2021 Mercer file does not, under any town. Checked against that
list, it is the only fatal crash of 2019-2023 missing from the Pennington, Hopewell
Township and Millstone maps.

With so few crashes the ranking is thin past the three Route 31 junctions: fifth place is
3 crashes, one of them injuring a pedestrian or cyclist.
