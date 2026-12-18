# FFIEC ArcGIS Tools

A Python toolbox for ArcGIS Pro that works on the FFIEC Census Tracts layer packages on ArcGIS Online. The packages carry every column of FFIEC's census flat file, more than 1,200 of them, on the census tract boundaries. These tools cut that down to what a CRA or fair lending task needs.

* **[Extract FFIEC Columns to New Feature Class](Tool%20Documentation.md#extract-ffiec-columns-to-new-feature-class)** copies the tracts with only the FFIEC columns you choose: a ready-made set, columns picked by their descriptions, column numbers, or any mix. Useful before publishing a web layer or handing data to someone else.

* **[Enrich Customer Portfolio with FFIEC Data](Tool%20Documentation.md#enrich-customer-portfolio-with-ffiec-data)** adds to each point (a customer, a loan, a branch) the FFIEC fields of the tract it falls in. By default it adds a short set: tract ID, state, county and MSA names, income level and the FFIEC columns behind them. It reports how many points fell in a tract and how many did not.

## Get the data

Download a year's layer package and open it in ArcGIS Pro; its tracts layer is the input to both tools. All of the releases are in the [FFIEC Content Gallery](https://fsi.maps.arcgis.com/apps/instant/filtergallery/index.html?appid=143591aa892348d1bfb1ec3b16ca0e75).

| Data year | Layer package | FFIEC columns | Column numbering |
| --- | --- | --- | --- |
| 2026 | [FFIEC Tracts 2026 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=f17f07c7bc9f4f4a9e2317ae116a7e5b) | 1,212 | 2022 and later |
| 2025 | [FFIEC Tracts 2025 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=56369beb5df44175b6fd0f7508f17c4f) | 1,212 | 2022 and later |
| 2024 | [FFIEC Tracts 2024 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=6e117259519d44b3bead24339aa5b744) | 1,212 | 2022 and later |
| 2023 | [FFIEC Tracts 2023 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=15ae95effe9245f58eca440bb58ed826) | 1,212 | 2022 and later |
| 2022 | [FFIEC Tracts 2022 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=3859e4fb4e9c4f1c975326a2eb07dc3d) | 1,212 | 2022 and later |
| 2021 | [FFIEC Tracts 2021 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=fc17ac0a3075424995264c1e8eac8e19) | 1,247 | 2020 and 2021 |
| 2020 | [FFIEC Tracts 2020 Layer Package](https://fsi.maps.arcgis.com/home/item.html?id=d273ea131a964026be6c654b789cc3e1) | 1,247 | 2020 and 2021 |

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

arcpy.ffiec.extract_ffiec_columns(ffiecLayer=tracts, columnSet="Income level and CRA flags",
                                  outFC=r"C:\data\work.gdb\tracts_income")

result = arcpy.ffiec.enrich_portfolio(portfolioLayer=r"C:\data\work.gdb\loans", tractsLayer=tracts,
                                      resultLayer=r"C:\data\work.gdb\loans_ffiec")
print(result.getOutput(1), "points in a tract,", result.getOutput(2), "outside every tract")
```

Parameter names are in the [tool documentation](Tool%20Documentation.md). Call the tools with keywords, as above.

## Requirements

1. ArcGIS Pro. Version 2.0.0 was run on ArcGIS Pro 3.7. Its decisions are also tested on Python 3.9 and 3.11, which earlier releases of Pro 3 use, but the tools have not been run on those releases. The toolbox does not work in ArcMap.
2. Any license level. The tools call Export Features and Spatial Join, which need no extension.

## Tests

`tests/run_tests.py` checks the toolbox. Run it with ArcGIS Pro's Python to check everything:

```
"C:\Program Files\ArcGIS\Pro\bin\Python\Scripts\propy.bat" tests\run_tests.py
```

It checks the decisions the tools make against FFIEC's descriptions as each year's package carries them (`tests/descriptions.json`), then runs both tools on small made-up data. Add `--package <tracts feature class>` to also run them on a real package. Without ArcGIS Pro, `python tests/run_tests.py` runs the first part alone and says what it skipped.

## When a new year's package is published

1. Add the package to the table above.
2. Run the tests with `--package` on the new package's tracts.
3. If a column set stops because FFIEC reworded a description or renumbered its file, update `EXPECT_2022` in the toolbox, or add a numbering beside it, and add the year to `tests/descriptions.json`.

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
