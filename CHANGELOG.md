# Changelog

## 2.1.0 (2026-12-17)

### Added

* **Compare Tract Designations Between Years**, a third tool. It lists the tracts whose income level or distressed or underserved flag differs between two years. Each tract has both years' values, the change in words (`Moderate to Middle`, `Became low or moderate income`), each year's tract income percent and MSA/MD code, and the later year's shape. Tracts in only one of the years are counted by state and can be written to a second output.
* The comparison reads each year as that year's package stores it. The flag is `X` or blank in the packages through 2023 and `1` or `0` from 2024: compared as stored, 2023 and 2024 would differ in every tract. A tract with income level code 0 and one with no code are both `Not available`.
* The comparison stops where its result would mislead: on years drawn on different census tracts (2021 or earlier against 2022 or later), on layers that each lack more than 5 percent of the other's tracts, on years given the wrong way round, on a tract ID that repeats, and on a value that isn't one of FFIEC's.
* Tests for the new tool. With two or more years' tracts after `--package`, `tests/run_tests.py` compares each year with the next and holds the result against a plain reading of the two.

The two existing tools are unchanged.

## 2.0.0 (2026-12-17)

### Fixed

* **Enrich Customer Portfolio failed in its default mode**, Join All Fields from FFIEC Layer. Its validation read the list of manually selected fields, which is empty in that mode, and stopped with `'NoneType' object has no attribute 'split'`. Only Manually Select Fields ran.
* Both tools' validation raised an error while the layer parameter was still empty, as it is when the dialog opens.
* Extract counted any field containing `ffiec_` as an FFIEC column. The 2022 package's `ffiec_est_med_fam_income` made the tool warn about the very package it was written for, and the field was dropped from the output. Only fields named `ffiec_<number>` are FFIEC columns now; any other field is kept.
* Extract called `os.path` without importing `os`. It ran all the same, because ArcGIS Pro hands `os` to a toolbox's code. The import is there now.
* The output parameters are feature classes. They were typed as feature layers.
* Extract uses Export Features. Feature Class To Feature Class, which it called before, is deprecated.

### Changed

* **Column numbers are no longer assumed to mean the same thing every year.** Extract used to warn when a layer didn't have exactly 1,212 FFIEC columns and then carry on. FFIEC's 2020 and 2021 files have 1,247 columns numbered differently from column 15 on, so numbers taken from one year's dictionary returned other columns from those packages. The tools now read the layer's own columns, list every column they keep with its description, and check a ready-made set against the layer's descriptions before using it.
* **Enrich adds a short set of fields by default**, in place of all 1,200 or so: tract ID, state, county and MSA names, income level category and seven FFIEC columns. Join All Fields from FFIEC Layer is still there. The default set is found by description, so it works on every year's package.
* Enrich no longer stops when the points already have a field with a joined field's name. The joined field gets a suffix (`ffiec_15_1`) and the tool says so.
* The toolbox is labelled FFIEC Tools, with the alias `ffiec`. It was Toolbox and `toolbox`.

### Added

* Extract: ready-made column sets (the 43 columns of the public web layer; income level and CRA flags; population, race and ethnicity), and a field list to pick columns by description. Sets, picks and numbers can be mixed.
* Extract: column number ranges are checked as you type, with a message that says what is wrong.
* Enrich: the messages say how many points fell in a tract, how many fell outside every tract and how many sit on a boundary. The two counts are also outputs for use in Python and ModelBuilder.
* Both tools report the data year of the tracts layer.
* Both tools say how many of a layer's fields are turned off in its Fields view. Those fields can't be chosen and are left out of the result, as they are by any geoprocessing tool.
* `tests/run_tests.py`, with FFIEC's column descriptions from the 2020-2026 packages in `tests/descriptions.json`.
* `LICENSE`. The README has always said Apache 2.0; the file was missing.

### If you call the tools from Python

* The toolbox alias changed: `arcpy.toolbox.enrich_portfolio(...)` is now `arcpy.ffiec.enrich_portfolio(...)`.
* Extract's parameters are now `ffiecLayer`, `columnSet`, `columns`, `ffiecFields`, `outFC`, in that order. `ffiecFields` and `outFC` were second and third.
* Enrich's first five parameters keep their names and order. A call that left out `fieldSelectMode` used to join every field and now joins the common ones; pass `fieldSelectMode="Join All Fields from FFIEC Layer"` for the old result. Two outputs were added after `resultLayer`.

## 1.0 (2022-11-02)

The first version: Extract FFIEC Columns to New Feature Class and Enrich Customer Portfolio with FFIEC Data.
