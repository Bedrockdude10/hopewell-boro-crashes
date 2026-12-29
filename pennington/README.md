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

158 crashes, 2019-2023, none fatal; 155 are on the map. 146 are placed from the junction
the record names and 9 from its route milepost. 3 could not be placed.

With so few crashes the ranking is thin past the three Route 31 junctions: fifth place is
3 crashes, one of them injuring a pedestrian or cyclist.
