# Tool Documentation

The tools work on the tracts layer of an FFIEC Census Tracts layer package; the [README](README.md#get-the-data) lists the packages. Each tool's description also shows in its dialog in ArcGIS Pro. The parameter help is on this page.

The name in parentheses after each parameter is its name in Python.

## Extract FFIEC Columns to New Feature Class

`arcpy.ffiec.extract_ffiec_columns`

### Description

Copies census tracts to a new feature class with only the FFIEC columns you choose.

### Usage

* Choose columns in any of three ways, or mix them: a ready-made set, columns picked from a list, and column numbers. The result has every column chosen by any of them.
* The layer's other fields are always kept: the tract ID (`unified_fips`), the state, county and MSA names, the income level category, and in the 2020-2023 packages the Census Bureau's tract fields.
* A field that is turned off in the layer's Fields view can't be chosen and is not copied. The tool says how many are turned off.
* If the layer has a selection, only the selected tracts are copied. Select the tracts of an assessment area first to extract just those.
* The tool's messages list every column it kept with FFIEC's description, and the data year of the layer.
* A column set is checked before it is used. If a column's description in the layer isn't what the set expects, the tool stops and names the column. This happens with the 2020 and 2021 packages, whose columns are numbered differently; pick columns from the list or type numbers for those years. See [Column numbers change meaning between years](README.md#column-numbers-change-meaning-between-years).

### Parameters

Parameter | Description
--- | ---
FFIEC Layer (`ffiecLayer`) | The tracts layer of an FFIEC layer package, or any polygon layer with fields named `ffiec_<number>`.
Column Set (`columnSet`) | Optional. A ready-made set of columns: <ul><li><b>FFIEC web layer columns</b>: the 43 columns of the public FFIEC Census Tracts feature layer on ArcGIS Online. Identifiers, income, CRA flags, population by race and ethnicity, and housing totals.</li><li><b>Income level and CRA flags</b>: 20 columns. Identifiers, MSA/MD and tract median incomes, the income indicator, the CRA distressed and underserved criteria, and the poverty percent.</li><li><b>Population, race and ethnicity</b>: 23 columns. Identifiers, persons, families and households, the minority population and its percent, and population by Hispanic origin and race.</li></ul>
FFIEC Columns to Add (`columns`) | Optional. Columns picked from the layer's field list. Each column's alias is FFIEC's description of it.
Column Numbers to Add (`ffiecFields`) | Optional. Column numbers and ranges separated by commas, such as `1-22, 29, 586`. The numbers are those of the layer's own year: see the File Definitions spreadsheet for that year on FFIEC's [flat files page](https://www.ffiec.gov/data/census/flat-files).
Output Feature Class (`outFC`) | The feature class to create.

## Enrich Customer Portfolio with FFIEC Data

`arcpy.ffiec.enrich_portfolio`

### Description

Copies points to a new feature class and adds to each point the FFIEC fields of the census tract it falls in.

### Usage

* The points must already be on the map. If your customers are a table of addresses, [geocode them](https://pro.arcgis.com/en/pro-app/latest/tool-reference/geocoding/geocode-addresses.htm) first.
* A field that is turned off in the tracts layer's Fields view is not joined. The tool says how many are turned off.
* The input points are not changed. The result is a new feature class with the points' own fields and the joined ones.
* The messages say how many points fell in a tract and how many did not. The result's `Join_Count` field is 0 for a point outside every tract, whose FFIEC fields are empty, and above 1 for a point on a boundary between tracts, which has the values of one of them.
* If the points already have a field with the name of a joined field, the joined one gets a suffix (`ffiec_15_1`) and the points' own field is left as it is. This is what happens when points enriched with one year's data are enriched again with another's.
* The messages give the data year of the tracts layer.

### Parameters

Parameter | Description
--- | ---
Portfolio Point Layer (`portfolioLayer`) | The points to enrich: customers, loans, branches.
FFIEC Tracts Layer (`tractsLayer`) | The tracts layer of an FFIEC layer package.
Field Selection Mode (`fieldSelectMode`) | Which tract fields to add to the points: <ul><li><b>Common FFIEC Fields</b> (the default): the tract ID, the state name and abbreviation, the county and MSA names, the income level category, and seven FFIEC columns: collection year, MSA/MD code, tract median family income as a percent of the MSA/MD's, FFIEC's estimated MSA/MD median family income, the income indicator, the CRA distressed or underserved flag, and the minority population percent. The seven are found by description, so they are the same from any year's package.</li><li><b>Join All Fields from FFIEC Layer</b>: every field of the tracts layer, more than 1,200 from a full package.</li><li><b>Manually Select Fields</b>: the fields you pick in the next parameter.</li></ul>
FFIEC Fields to Join (`manualSelect`) | Used when the mode is Manually Select Fields. The tract fields to add.
Output Customer Feature Class (`resultLayer`) | The feature class to create.

### Results in Python

Output | Value
--- | ---
`result.getOutput(0)` | The output feature class.
`result.getOutput(1)` | The number of points that fell in a tract (`matchedCount`).
`result.getOutput(2)` | The number of points outside every tract (`unmatchedCount`).

## Compare Tract Designations Between Years

`arcpy.ffiec.compare_designations`

### Description

Lists the census tracts whose income level or distressed or underserved flag differs between two years of FFIEC data, with both years' values side by side.

### Usage

* Give the two years' tracts layers, the earlier year first. The tool reads each layer's collection year and stops if they are the other way round. If both layers hold the same year it warns and carries on: the result is then how the two layers differ.
* Tracts are matched on their tract ID (`unified_fips`). The result has one feature for each tract whose income level or flag differs, with the later year's shape and the later year's state, county and MSA names.
* The two years must be drawn on the same census tracts: 2020 with 2021, or any two years from 2022 on. The tool stops on a pair that crosses 2022, where FFIEC's data moved from 2010 to 2020 census tracts and the same tract ID can be a different area. See [Comparing two years](README.md#comparing-two-years).
* A tract in only one of the layers has nothing to be compared with. The messages count those tracts by state, and the second output, if you name one, holds them. Connecticut's tracts are the case to expect: they have new IDs from 2024.
* The tool also stops when each layer lacks more than 5 percent of the other's tracts. Layers like that are drawn on different tracts or cover different areas. One area against a whole year is allowed; the rest of the year is reported as only in that layer.
* If a layer has a selection, only its selected tracts are compared. Select the same area in both layers to compare that area alone.
* Each year is read the way its package stores it. The income level is FFIEC's code 1 to 4; a tract with code 0 or with no code is `Not available`, and a tract that has no level in either year has not changed. The flag is `X` or blank in the packages through 2023, and `1` or `0` from 2024. A value the tool doesn't know stops it.
* The columns are found by their descriptions, so the tool works on both numberings. It needs the tract ID and five FFIEC columns: 1, 2, 13, 15 and 22 (1205 and 1212 in place of 15 and 22 in 2020 and 2021 data). An extract made with the web layer set or the income set has them.
* The messages say how many tracts each layer has and how many are in both, then how many changed income level, how many of those became or stopped being low or moderate income, how many of them changed MSA/MD code too, and the same for the flag.
* The outputs can be shapefiles, within a shapefile's limits: field names are cut to 10 characters, and a tract with no income percent has 0 there, which the tool warns about. A geodatabase feature class keeps it empty.

### Parameters

Parameter | Description
--- | ---
Earlier Year's FFIEC Tracts Layer (`earlierLayer`) | The tracts layer of the earlier year's package.
Later Year's FFIEC Tracts Layer (`laterLayer`) | The tracts layer of the later year's package.
Output Changed Tracts (`changedTracts`) | The feature class to create: the tracts whose income level or flag differs. It is created, empty, when nothing differs.
Output Tracts in Only One Year (`unmatchedTracts`) | Optional. A feature class of the tracts found in only one of the layers, each with the shape its own layer gives it.

### Fields of the changed tracts

Field | Holds
--- | ---
`unified_fips` | The tract ID.
`StateName`, `CountyName`, `MSAName` | The names in the later year's layer.
`year_earlier`, `year_later` | The two collection years.
`income_earlier`, `income_later` | The income level in each year: `Low`, `Moderate`, `Middle`, `Upper` or `Not available`.
`income_change` | The change in words, such as `Moderate to Middle`, or `No change`.
`lmi_change` | `Became low or moderate income`, `No longer low or moderate income` or `No change`. A move from low to moderate is `No change` here.
`distress_earlier`, `distress_later` | The distressed or underserved flag in each year: `Yes` or `No`.
`distress_change` | `Became distressed or underserved`, `No longer distressed or underserved` or `No change`.
`pct_earlier`, `pct_later` | Tract median family income as a percent of the MSA/MD's in each year, the figure behind the income level.
`msa_earlier`, `msa_later` | The MSA/MD code in each year. A tract's income level can change because its area did.

The field aliases carry the years (`Income level 2025`, `Income level 2026`).

The second output has `unified_fips`, `only_in` (`Earlier layer` or `Later layer`), `year`, the three names, `income_level` and `distressed`.

### Results in Python

Output | Value
--- | ---
`result.getOutput(0)` | The feature class of changed tracts.
`result.getOutput(1)` | The feature class of tracts in only one year, if one was named.
`result.getOutput(2)` | The number of tracts that changed (`changedCount`).
`result.getOutput(3)` | The number whose income level changed (`incomeChangedCount`).
`result.getOutput(4)` | The number whose distressed or underserved flag changed (`flagChangedCount`).
`result.getOutput(5)` | The number of tracts only in the earlier layer (`onlyEarlierCount`).
`result.getOutput(6)` | The number of tracts only in the later layer (`onlyLaterCount`).
