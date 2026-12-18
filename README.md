# FFIEC ArcGIS Tools

A Python toolbox for ArcGIS Pro that works on the FFIEC Census Tracts layer packages on ArcGIS Online. The packages carry every column of FFIEC's census flat file, more than 1,200 of them, on the census tract boundaries. These tools cut that down to what a CRA or fair lending task needs.

* **[Extract FFIEC Columns to New Feature Class](Tool%20Documentation.md#extract-ffiec-columns-to-new-feature-class)** copies the tracts with only the FFIEC columns you choose: a ready-made set, columns picked by their descriptions, column numbers, or any mix. Useful before publishing a web layer or handing data to someone else.

* **[Enrich Customer Portfolio with FFIEC Data](Tool%20Documentation.md#enrich-customer-portfolio-with-ffiec-data)** adds to each point (a customer, a loan, a branch) the FFIEC fields of the tract it falls in. By default it adds a short set: tract ID, state, county and MSA names, income level and the FFIEC columns behind them. It reports how many points fell in a tract and how many did not.

* **[Compare Tract Designations Between Years](Tool%20Documentation.md#compare-tract-designations-between-years)** lists the tracts whose income level or distressed or underserved flag differs between two years, with both years' values side by side. It reads each year the way that year's package stores it, and it won't compare two years drawn on different census tracts.

## Get the data

Download a year's layer package and open it in ArcGIS Pro; its tracts layer is the input to every tool. All of the releases are in the [FFIEC Content Gallery](https://fsi.maps.arcgis.com/apps/instant/filtergallery/index.html?appid=143591aa892348d1bfb1ec3b16ca0e75).

| Data year | Layer package | FFIEC columns | Column numbering | Census tracts |
| --- | --- | --- | --- | --- |
| 2026 | [FFIEC Tracts 2026 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=f17f07c7bc9f4f4a9e2317ae116a7e5b) | 1,212 | 2022 and later | 85,529, 2020 census |
| 2025 | [FFIEC Tracts 2025 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=56369beb5df44175b6fd0f7508f17c4f) | 1,212 | 2022 and later | 85,529, 2020 census |
| 2024 | [FFIEC Tracts 2024 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=6e117259519d44b3bead24339aa5b744) | 1,212 | 2022 and later | 85,529, 2020 census |
| 2023 | [FFIEC Tracts 2023 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=15ae95effe9245f58eca440bb58ed826) | 1,212 | 2022 and later | 85,528, 2020 census |
| 2022 | [FFIEC Tracts 2022 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=3859e4fb4e9c4f1c975326a2eb07dc3d) | 1,212 | 2022 and later | 85,528, 2020 census |
| 2021 | [FFIEC Tracts 2021 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=fc17ac0a3075424995264c1e8eac8e19) | 1,247 | 2020 and 2021 | 74,133, 2010 census |
| 2020 | [FFIEC Tracts 2020 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=d273ea131a964026be6c654b789cc3e1) | 1,247 | 2020 and 2021 | 74,133, 2010 census |

## Column numbers change meaning between years

Each FFIEC column is a field named `ffiec_<number>`, where the number is the column's position in that year's FFIEC flat file. The field's alias is FFIEC's description of the column, taken from the File Definitions spreadsheet on FFIEC's [flat files page](https://www.ffiec.gov/data/census/flat-files).

FFIEC has used one numbering since 2022. Its 2020 and 2021 files were numbered differently from column 15 on. For example:

| Field | In the 2021 package | In the 2022-2026 packages |
| --- | --- | --- |
| `ffiec_15` | Total persons | Income indicator (low, moderate, middle, upper) |
| `ffiec_580` | Families with income $200,000 or more | Families with income $60,000 to $74,999 |
| `ffiec_1212` | CRA distressed or underserved flag | Median value of owner-occupied housing units |

So a list of numbers that is right for one year can be wrong for another. The tools guard against that:

* The ready-made column sets are checked against the layer before they are used. Every column's description has to match what the set expects, or the tool stops and says which column differs. It never returns a different column in its place.
* When you pick columns or type numbers yourself, the tool lists each column it keeps with its description, so you can see what you got.
* The enrich tool's default fields are defined for both numberings, so it adds the same seven things from any year's package.
* The comparison tool finds the income level and the distressed or underserved flag by description in each layer, so it can compare 2020 with 2021 as well as the later years.

## Comparing two years

The comparison tool matches two years' tracts on their tract ID (`unified_fips`). Three differences between the packages decide what it can compare and how it reads them:

* **Census tracts.** The 2020 and 2021 packages are on 2010 census tracts and the packages from 2022 on are on 2020 census tracts. The same tract ID can be a different area in each, so the tool stops on a pair of years that crosses 2022.
* **Connecticut.** From 2024 the packages identify Connecticut's tracts by planning region where the earlier ones used counties, so every Connecticut tract has a new ID. Comparing 2023 or earlier with 2024 or later leaves 883 tracts only in the earlier year and 884 only in the later. The tool counts them and can write them to a second output; it doesn't pair them.
* **How the flag is stored.** The packages through 2023 mark a distressed or underserved tract with `X` and leave the others blank, as FFIEC's file does. The packages from 2024 on store `1` and `0`. Compared as stored, 2023 and 2024 would differ in every tract; the tool reads both as yes or no.

What the tool finds between each published year and the next:

| Years | Tracts whose income level changed | Tracts whose flag changed |
| --- | --- | --- |
| 2020 and 2021 | 0 | 247 |
| 2021 and 2022 | not compared: different census tracts | |
| 2022 and 2023 | 110 | 604 |
| 2023 and 2024 | 1,585 | 513 |
| 2024 and 2025 | 0 | 1,852 |
| 2025 and 2026 | 0 | 321 |

The flag changes every year. Income levels changed only twice. The 110 in 2023 are tracts in Guam, the Northern Mariana Islands, the U.S. Virgin Islands and American Samoa, which have no income level in the 2022 package. Of the 1,585 in 2024, 960 also changed MSA/MD code that year.

## Install

1. Download the source code ZIP of the [latest release](https://github.com/djarrard/ffiec_arcgis_tools/releases/latest) and extract it.
2. In ArcGIS Pro, open the Catalog pane, right-click Toolboxes, choose Add Toolbox and pick `FFIEC Tools.pyt`.
3. Expand the toolbox and double-click a tool.

After replacing the file with a newer version, right-click the toolbox and choose Refresh.

## Use from Python

```python
import arcpy

arcpy.ImportToolbox(r"C:\tools\ffiec_arcgis_tools\FFIEC Tools.pyt")
tracts = r"C:\data\FFIEC_Tracts_2026\commondata\ffiec_2026_full.gdb\tracts"
tracts_2025 = r"C:\data\FFIEC_Tracts_2025\commondata\ffiec_result.gdb\tracts"

arcpy.ffiec.extract_ffiec_columns(ffiecLayer=tracts, columnSet="Income level and CRA flags",
                                  outFC=r"C:\data\work.gdb\tracts_income")

result = arcpy.ffiec.enrich_portfolio(portfolioLayer=r"C:\data\work.gdb\loans", tractsLayer=tracts,
                                      resultLayer=r"C:\data\work.gdb\loans_ffiec")
print(result.getOutput(1), "points in a tract,", result.getOutput(2), "outside every tract")

result = arcpy.ffiec.compare_designations(earlierLayer=tracts_2025, laterLayer=tracts,
                                          changedTracts=r"C:\data\work.gdb\changed_2025_2026")
print(result.getOutput(2), "tracts changed income level or flag")
```

Parameter names are in the [tool documentation](Tool%20Documentation.md). Call the tools with keywords, as above.

## Requirements

1. ArcGIS Pro. Versions 2.0.0 and 2.1.0 were run on ArcGIS Pro 3.7. Their decisions are also tested on Python 3.9 and 3.11, which earlier releases of Pro 3 use, but the tools have not been run on those releases. The toolbox does not work in ArcMap.
2. Any license level. The tools call Export Features, Spatial Join, Create Feature Class and Add Fields, which need no extension.

## Tests

`tests/run_tests.py` checks the toolbox. Run it with ArcGIS Pro's Python to check everything:

```
"C:\Program Files\ArcGIS\Pro\bin\Python\Scripts\propy.bat" tests\run_tests.py
```

It checks the decisions the tools make against FFIEC's descriptions as each year's package carries them (`tests/descriptions.json`), then runs the tools on small made-up data. Add `--package <tracts feature class>` to also run them on a real package. Give two or more years' tracts after `--package` and each year is also compared with the next, and the result held against a plain reading of the two. Without ArcGIS Pro, `python tests/run_tests.py` runs the first part alone and says what it skipped.

## When a new year's package is published

1. Add the package to the table above.
2. Run the tests with `--package` on the new package's tracts and the previous year's, so that the comparison is checked on the new year too.
3. If a column set stops because FFIEC reworded a description or renumbered its file, update `EXPECT_2022` in the toolbox, or add a numbering beside it, and add the year to `tests/descriptions.json`.
4. If the comparison stops on a value it doesn't know, find out what the value means before adding it to `INCOME_LEVELS`, `FLAG_YES` or `FLAG_NO` in the toolbox. If the new year is on a new census's tracts, add the year to `NEW_TRACTS`.
5. Add the new pair of years to the table under [Comparing two years](#comparing-two-years).

[CHANGELOG.md](CHANGELOG.md) lists what changed in each version.

## Issues

If a tool fails or gives a wrong result, please submit an issue. Requests for other compliance workflows are welcome too.

## Contributing

I follow the Esri Github guidelines for contributing. Please see [guidelines for contributing](https://github.com/esri/contributing).

## Licensing

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

   http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

A copy of the license is in [LICENSE](LICENSE).
