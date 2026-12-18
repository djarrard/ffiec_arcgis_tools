"""FFIEC Tools: an ArcGIS Pro Python toolbox for the FFIEC Census Tracts layer packages.

The packages name their FFIEC columns ffiec_<number>, after the column's position in that year's FFIEC census
flat file, and store FFIEC's description of the column as the field's alias. Two things follow, and the code
below is built around them:

  * A number means different things in different years. FFIEC numbered its 2020 and 2021 files differently from
    2022 onward (1,247 columns, then 1,212), so the tools read a layer's own columns and never assume a count.
  * A ready-made set of columns is only used after every one of its columns' descriptions has been compared with
    the wording the set expects. A layer that doesn't match stops the tool; it never returns a different column.

Everything that decides what a tool does is plain Python with no ArcGIS call (parse_numbers, resolve_set,
plan_extract, plan_enrich), so tests/run_tests.py can check it without ArcGIS Pro. The tool classes only read
fields, call a geoprocessing tool and report.
"""
import os
import re

import arcpy

__version__ = "2.0.0"

NUMBERED = re.compile(r"^ffiec_(\d+)$", re.IGNORECASE)

# What each column of a ready-made set must be described as, per numbering. An entry ending in * matches the
# start of the description; any other entry must equal it. Compared after normalize().
EXPECT_2022 = {  # the numbering of FFIEC's 2022-2026 flat files
    1: ("hmda/cra collection year",),
    2: ("msa/md code",),
    3: ("fips state code",),
    4: ("fips county code",),
    5: ("census tract*",),
    6: ("principal city flag*",),
    7: ("small county flag*",),
    8: ("split tract flag*",),
    9: ("demographic data flag*",),
    10: ("urban/rural flag*",),
    # 11 and 12 also in their 2020-2021 wording: columns 1-14 are the same in both numberings, and a set that
    # doesn't fit 2021 data should say so at column 15, where the numberings part
    11: ("msa/md median family income", "median family income of msa in which tract resides"),
    12: ("msa/md median household income", "median household income of msa in which tract resides"),
    13: ("tract median family income as a percentage of the msa/md median family income*",),
    14: ("ffiec estimated msa/md median family income",),
    15: ("income indicator*",),
    16: ("cra poverty criteria*",),
    17: ("cra unemployment criteria*",),
    18: ("cra distressed criteria*",),
    19: ("cra remote rural (low density) criteria*",),
    20: ("previous year cra distressed criteria*",),
    21: ("previous year cra underserved criterion*",),
    22: ("meets at least one of current or previous year's cra distressed/underserved tract criteria?*",),
    23: ("total persons",),
    24: ("total families",),
    25: ("total households",),
    26: ("total female population",),
    27: ("total male population",),
    28: ("total population minus non-hispanic or latino white alone population*",),
    29: ("minority population as percent of tract population*",),
    30: ("total population hispanic and non-hispanic",),
    31: ("total population hispanic only",),
    32: ("total population non-hispanic",),
    33: ("total population non-hispanic one race",),
    34: ("total population non-hispanic white", "total population non-hispanic white alone"),
    35: ("total population non-hispanic black/african american",
         "total population non-hispanic black/african american alone"),
    36: ("total population non-hispanic american indian or alaska native",
         "total population non-hispanic american indian or alaska native alone"),
    37: ("total population non-hispanic asian", "total population non-hispanic asian alone"),
    38: ("total population non-hispanic native hawaiian or other pacific islander",
         "total population non-hispanic native hawaiian or other pacific islander alone"),
    39: ("total population non-hispanic some other race", "total population non-hispanic some other race alone"),
    40: ("total population non-hispanic two or more races",),
    55: ("total population hispanic or latino and white",),
    382: ("median household income - tract level",),
    569: ("total number of families",),
    586: ("median family income - tract level",),
    772: ("poverty level percent*",),
    873: ("total housing units",),
    878: ("total vacant housing units",),
    880: ("total owner occupied housing units",),
    881: ("total renter occupied housing units",),
    900: ("total housing units in structure - 1 to 4",),
    903: ("total owner-occupied housing units",),
    1058: ("median house age",),
}
EXPECT_2020 = {  # the numbering of FFIEC's 2020 and 2021 flat files
    1: ("hmda/cra collection year",),
    2: ("msa/md code",),
    13: ("tract median family income as a percentage of the msa/md median family income*",),
    14: ("ffiec estimated msa/md median family income",),
    21: ("minority population as percent of tract population*",),
    1205: ("identifies income level indicator*",),
    1212: ("meets at least one of current or previous year's cra distressed/underserved tract criteria?*",),
}

# The columns of the public FFIEC Census Tracts feature layer on ArcGIS Online (2026 release).
WEB_LAYER = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 25, 28, 29, 31, 34, 35,
             36, 37, 39, 55, 382, 569, 586, 772, 873, 878, 880, 881, 900, 903, 1058]
INCOME = [1, 2, 3, 4, 5, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 382, 586, 772]
POPULATION = [1, 2, 3, 4, 5] + list(range(23, 41))

# name -> [(column numbers, expectations)], one entry per numbering the set is defined for
COLUMN_SETS = {
    "FFIEC web layer columns": [(WEB_LAYER, EXPECT_2022)],
    "Income level and CRA flags": [(INCOME, EXPECT_2022)],
    "Population, race and ethnicity": [(POPULATION, EXPECT_2022)],
}
# What the enrich tool adds by default: year, MSA/MD code, tract income as a percent of the area's, the area's
# estimated income, the income level, the distressed or underserved flag and the minority percent.
COMMON_SET = [([1, 2, 13, 14, 15, 22, 29], EXPECT_2022), ([1, 2, 13, 14, 1205, 1212, 21], EXPECT_2020)]
# The fields the packages add to FFIEC's own. The state abbreviation is StateAbbrev through 2023, StateAbbv after.
NAMED_FIELDS = ["unified_fips", "StateName", "StateAbbv", "StateAbbrev", "CountyName", "MSAName",
                "income_level_category"]

MODE_COMMON = "Common FFIEC Fields"
MODE_ALL = "Join All Fields from FFIEC Layer"
MODE_MANUAL = "Manually Select Fields"

NOT_FFIEC = ("This layer has no columns named ffiec_<number>. These tools work on the FFIEC Census Tracts layer "
             "packages from ArcGIS Online; the toolbox's README lists them.")
SET_ADVICE = ("Column sets follow the numbering FFIEC has used since 2022; 2020 and 2021 data is numbered "
              "differently from column 15 on. Pick the columns from the list or type their numbers instead.")


# ---- decisions: plain Python, no ArcGIS -------------------------------------------------------------------

def normalize(description):
    """A column description as it is compared: lower case, single spaces, no 'Key field.' lead-in or final period."""
    text = re.sub(r"\s+", " ", (description or "").lower()).strip()
    return re.sub(r"^key field\.\s*", "", text).rstrip(" .")


def accepted(description, expected):
    text = normalize(description)
    return any(text.startswith(e[:-1]) if e.endswith("*") else text == e for e in expected)


def numbered_columns(fields):
    """{column number: (field name, description)} for the fields named ffiec_<number>.

    fields is [(name, alias, ...)]. An alias equal to the name is no description: that is what a layer
    reports when it has none, for instance after an export to a shapefile."""
    columns = {}
    for field in fields:
        name, alias = field[0], field[1]
        match = NUMBERED.match(name)
        if match:
            columns[int(match.group(1))] = (name, "" if (alias or "").lower() == name.lower() else (alias or ""))
    return columns


def listing(items, limit=8):
    items = [str(i) for i in items]
    return ", ".join(items[:limit]) + (f" and {len(items) - limit} more" if len(items) > limit else "")


def point_count(count):
    return f"{count:,} point" + ("" if count == 1 else "s")


def turned_off_text(hidden):
    return (f"{hidden:,} of this layer's fields {'is' if hidden == 1 else 'are'} turned off in its Fields view. "
            "The tools can't use a field that is turned off, and it won't be in the result.")


def parse_numbers(text):
    """'1-22, 29, 586' -> ([1, 2, ... 22, 29, 586], None), or ([], what is wrong with the text)."""
    numbers = []
    for part in re.split(r"[,;]", text or ""):
        part = part.strip()
        if not part:
            continue
        match = re.fullmatch(r"(\d+)(?:\s*[-\u2013\u2014]\s*(\d+))?", part)    # a pasted range may carry a dash
        if not match:
            return [], (f"'{part}' isn't a column number or a range. Type numbers and ranges with commas, "
                        "like 1-22, 29, 586.")
        first, last = int(match.group(1)), int(match.group(2) or match.group(1))
        if last < first:
            return [], f"The range {part} runs backward. Did you mean {last}-{first}?"
        if last - first > 5000:
            return [], f"The range {part} is longer than any FFIEC file."
        numbers.extend(n for n in range(first, last + 1) if n not in numbers)
    return numbers, None


def resolve_set(numberings, columns):
    """Fit a column set to a layer's columns.

    Returns (numbers to use, set numbers the layer lacks, problem). problem is None, or says which column's
    description is missing or isn't what the set expects; then nothing may be used. With several numberings,
    the one that fits and finds the most columns wins."""
    best, first_problem = None, None
    for numbers, expect in numberings:
        use, lacks, problem = [], [], None
        for n in numbers:
            if n not in columns:
                lacks.append(n)
                continue
            name, description = columns[n]
            if not normalize(description):
                problem = problem or f"column {n} ({name}) has no description here, so what it holds can't be confirmed"
            elif not accepted(description, expect[n]):
                problem = problem or (f"column {n} is '{description.strip()}' here, where the set expects "
                                      f"'{expect[n][0].rstrip('*')}'")
            else:
                use.append(n)
        if problem:
            first_problem = first_problem or problem
        elif best is None or len(use) > len(best[0]):
            best = (use, lacks)
    if best is None:
        return [], [], first_problem
    return best[0], best[1], None


def is_system_field(name, field_type):
    """Fields a geodatabase keeps for itself, which an export must not carry as ordinary fields."""
    low = name.lower()
    return (field_type in ("OID", "Geometry") or low in ("shape_length", "shape_area")
            or low.startswith(("shape.", "st_area(", "st_length(", "st_perimeter(")))


def plan_extract(fields, set_name=None, picked=None, numbers_text=None, hidden=0):
    """Which fields an extract keeps. fields: [(name, alias, type)] of the layer; picked: field names;
    hidden: how many of the layer's fields are turned off, which fields doesn't list.

    Returns a dict: keep (field names in the layer's order), columns ([(number, name, description)] of the FFIEC
    columns kept), other (the layer's other fields, always kept), errors and warnings ([(which input, text)],
    where the input is 'layer', 'set', 'columns' or 'numbers')."""
    plan = {"keep": [], "columns": [], "other": [], "errors": [], "warnings": []}
    columns = numbered_columns(fields)
    if not columns:
        plan["errors"].append(("layer", NOT_FFIEC + (" " + turned_off_text(hidden) if hidden else "")))
        return plan
    if hidden:
        plan["warnings"].append(("layer", turned_off_text(hidden)))
    chosen = []
    if set_name:
        if set_name not in COLUMN_SETS:
            plan["errors"].append(("set", f"There is no column set named '{set_name}'."))
        else:
            use, lacks, problem = resolve_set(COLUMN_SETS[set_name], columns)
            if problem:
                plan["errors"].append(("set", f"This column set doesn't fit this layer: {problem}. {SET_ADVICE}"))
            elif not use:
                plan["errors"].append(("set", "This layer has none of this set's columns."))
            else:
                chosen += use
                if lacks:
                    plan["warnings"].append(("set", f"This layer doesn't have {len(lacks)} of the set's columns "
                                                    f"({listing(lacks)}). The other {len(use)} will be kept."))
    if numbers_text and numbers_text.strip():
        typed, problem = parse_numbers(numbers_text)
        absent = [n for n in typed if n not in columns]
        if problem:
            plan["errors"].append(("numbers", problem))
        elif absent:
            plan["errors"].append(("numbers", f"This layer has no column{'s' if len(absent) > 1 else ''} "
                                              f"numbered {listing(absent)}. "
                                              f"Its FFIEC columns run from {min(columns)} to {max(columns)}"
                                              + ("." if len(columns) == max(columns) - min(columns) + 1
                                                 else f", {len(columns)} of them.")))
        else:
            chosen += typed
    by_name = {field[0].lower(): field[0] for field in fields}
    for name in picked or []:
        match = NUMBERED.match(name)
        if name.lower() not in by_name:
            plan["errors"].append(("columns", f"This layer has no field named {name}."))
        elif match:
            chosen.append(int(match.group(1)))
        # any other field of the layer is kept anyway
    if not chosen and not plan["errors"]:
        plan["errors"].append(("set", "Choose a column set, pick FFIEC columns from the list, or type column numbers."))
    chosen = set(chosen)
    for name, alias, field_type in fields:
        match = NUMBERED.match(name)
        if match:
            if int(match.group(1)) in chosen:
                plan["keep"].append(name)
                plan["columns"].append((int(match.group(1)), name, columns[int(match.group(1))][1]))
        elif not is_system_field(name, field_type):
            plan["keep"].append(name)
            plan["other"].append(name)
    return plan


def unique_name(name, taken):
    """name, or name_1, name_2 ... if a field of that name is already there. taken: lower-case names."""
    candidate, i = name, 0
    while candidate.lower() in taken:
        i += 1
        candidate = f"{name}_{i}"
    return candidate


def plan_enrich(tract_fields, portfolio_names, mode, picked=None, hidden=0):
    """Which tract fields a spatial join adds to the points, and what each is called in the result.
    hidden: how many of the tracts layer's fields are turned off, which tract_fields doesn't list.

    Returns a dict: join ([(tract field, name in the result, description)], or None for every field), errors
    and warnings ([(which input, text)], where the input is 'tracts', 'mode' or 'fields')."""
    plan = {"join": [], "errors": [], "warnings": []}
    if hidden:
        plan["warnings"].append(("tracts", turned_off_text(hidden)))
    if mode == MODE_ALL:
        plan["join"] = None
        return plan
    by_name = {field[0].lower(): field for field in tract_fields}
    columns = numbered_columns(tract_fields)
    names = []
    if mode == MODE_COMMON:
        names = [by_name[n.lower()][0] for n in NAMED_FIELDS if n.lower() in by_name]
        use, lacks, problem = resolve_set(COMMON_SET, columns)
        if problem:
            plan["errors"].append(("mode", f"The common fields can't be confirmed in this layer: {problem}. "
                                           f"Choose '{MODE_MANUAL}' and pick the fields yourself."))
        elif not names and not use:
            plan["errors"].append(("tracts", "This layer has none of the common FFIEC fields. Is it an FFIEC census "
                                             f"tracts layer? To join other fields, choose '{MODE_MANUAL}'."))
        elif not use:
            plan["warnings"].append(("mode", "This layer has none of the numbered FFIEC columns the common set "
                                             f"uses, so only {listing(names)} will be joined."))
        names += [columns[n][0] for n in use]
    elif mode == MODE_MANUAL:
        if not picked:
            plan["errors"].append(("fields", "Pick at least one field to join."))
        for name in picked or []:
            if name.lower() in by_name:
                names.append(by_name[name.lower()][0])
            else:
                plan["errors"].append(("fields", f"The tracts layer has no field named {name}."))
    else:
        plan["errors"].append(("mode", f"'{mode}' isn't a field selection mode."))
    taken = {name.lower() for name in portfolio_names}
    renamed = []
    for name in names:
        result = unique_name(name, taken)
        taken.add(result.lower())
        alias = by_name[name.lower()][1]
        plan["join"].append((name, result, "" if (alias or "").lower() == name.lower() else (alias or "")))
        if result != name:
            renamed.append(f"{name} (joined as {result})")
    if renamed:
        plan["warnings"].append(("fields" if mode == MODE_MANUAL else "mode",
                                 f"The portfolio layer already has {listing(renamed)}."))
    return plan


# ---- ArcGIS ------------------------------------------------------------------------------------------------

def read_fields(layer):
    """[(name, alias, type)] of a layer or feature class; [] when there is none yet or it can't be read.

    A field turned off in a layer's Fields view comes back from ListFields with no name. Those are left out:
    geoprocessing tools don't read them either."""
    if not layer:
        return []
    try:
        return [(f.name, f.aliasName, f.type) for f in arcpy.ListFields(layer) if f.name]
    except Exception:
        return []


def turned_off(layer):
    """How many of a layer's fields are turned off in its Fields view. 0 for a feature class, which has no view."""
    try:
        info = arcpy.Describe(layer).fieldInfo
        return sum(info.getVisible(i) == "HIDDEN" for i in range(info.count))
    except Exception:
        return 0


def picked_fields(parameter):
    """The names in a multiple-value field parameter."""
    text = parameter.valueAsText
    return [name.strip().strip("'") for name in text.split(";") if name.strip()] if text else []


def show(parameters, where, plan):
    """Put a plan's errors and warnings on the dialog. where: {input: parameter index}. Errors win."""
    for kind in ("warnings", "errors"):
        seen = set()
        for key, text in plan[kind]:
            if key not in seen:      # one message per input: the first is the one to fix first
                seen.add(key)
                if kind == "errors":
                    parameters[where[key]].setErrorMessage(text)
                elif not parameters[where[key]].hasError():
                    parameters[where[key]].setWarningMessage(text)


def stop_on_errors(plan, messages):
    for _, text in plan["warnings"]:
        messages.addWarningMessage(text)
    if plan["errors"]:
        for _, text in plan["errors"]:
            messages.addErrorMessage(text)
        raise arcpy.ExecuteError


def report_year(layer, fields, messages):
    """Say which year's data the layer holds: column 1 is the collection year in every FFIEC file."""
    column = numbered_columns(fields).get(1)
    if column and accepted(column[1], EXPECT_2022[1]):
        try:
            with arcpy.da.SearchCursor(layer, [column[0]]) as rows:
                row = next(rows, None)
            if row and row[0] is not None:
                messages.addMessage(f"FFIEC data year in {os.path.basename(str(layer))}: {str(row[0]).strip()}")
        except Exception:
            pass    # only a courtesy: the tool's result doesn't depend on it


class Toolbox(object):
    def __init__(self):
        self.label = "FFIEC Tools"
        self.alias = "ffiec"
        self.description = f"Tools for the FFIEC Census Tracts layer packages. Version {__version__}."
        self.tools = [extract_ffiec_columns, enrich_portfolio]


class extract_ffiec_columns(object):
    LAYER, SET, COLUMNS, NUMBERS, OUT = range(5)
    WHERE = {"layer": LAYER, "set": SET, "columns": COLUMNS, "numbers": NUMBERS}

    def __init__(self):
        self.label = "Extract FFIEC Columns to New Feature Class"
        self.description = ("Copies census tracts to a new feature class with only the FFIEC columns you choose: "
                            "a ready-made set, columns picked by their descriptions, column numbers, or any mix. "
                            "The layer's other fields (tract ID, state, county and MSA names, income level) are "
                            "always kept. A selection on the layer limits the copy to the selected tracts.")
        self.canRunInBackground = False

    def getParameterInfo(self):
        layer = arcpy.Parameter(displayName="FFIEC Layer", name="ffiecLayer", datatype="GPFeatureLayer",
                                parameterType="Required", direction="Input")
        layer.filter.list = ["Polygon"]

        column_set = arcpy.Parameter(displayName="Column Set", name="columnSet", datatype="GPString",
                                     parameterType="Optional", direction="Input")
        column_set.filter.type = "ValueList"
        column_set.filter.list = list(COLUMN_SETS)

        columns = arcpy.Parameter(displayName="FFIEC Columns to Add", name="columns", datatype="Field",
                                  parameterType="Optional", direction="Input", multiValue=True)
        columns.parameterDependencies = [layer.name]

        numbers = arcpy.Parameter(displayName="Column Numbers to Add (for example 1-22, 29, 586)",
                                  name="ffiecFields", datatype="GPString", parameterType="Optional",
                                  direction="Input")

        out = arcpy.Parameter(displayName="Output Feature Class", name="outFC", datatype="DEFeatureClass",
                              parameterType="Required", direction="Output")
        return [layer, column_set, columns, numbers, out]

    def isLicensed(self):
        return True

    def updateParameters(self, parameters):
        return

    def plan(self, parameters, fields):
        return plan_extract(fields, parameters[self.SET].valueAsText, picked_fields(parameters[self.COLUMNS]),
                            parameters[self.NUMBERS].valueAsText, turned_off(parameters[self.LAYER].valueAsText))

    def updateMessages(self, parameters):
        fields = read_fields(parameters[self.LAYER].valueAsText)
        if fields:      # nothing to say until there is a layer to read
            show(parameters, self.WHERE, self.plan(parameters, fields))

    def execute(self, parameters, messages):
        layer = parameters[self.LAYER].valueAsText
        out = parameters[self.OUT].valueAsText
        fields = read_fields(layer)
        if not fields:
            messages.addErrorMessage(f"Could not read the fields of {layer}.")
            raise arcpy.ExecuteError
        plan = self.plan(parameters, fields)
        stop_on_errors(plan, messages)
        report_year(layer, fields, messages)

        messages.addMessage(f"Keeping {len(plan['columns'])} FFIEC columns:")
        for number, name, description in plan["columns"]:
            messages.addMessage(f"  {name:<11} {description}")
        messages.addMessage(f"and the layer's {len(plan['other'])} other fields: {', '.join(plan['other'])}")

        # Map every field once, then drop what isn't kept: far quicker than adding 50 fields one at a time
        # to a layer of 1,200.
        keep = {name.lower() for name in plan["keep"]}
        mappings = arcpy.FieldMappings()
        mappings.addTable(layer)
        for i in range(mappings.fieldCount - 1, -1, -1):
            if mappings.getFieldMap(i).outputField.name.lower() not in keep:
                mappings.removeFieldMap(i)
        if hasattr(arcpy.conversion, "ExportFeatures"):
            arcpy.conversion.ExportFeatures(layer, out, field_mapping=mappings)
        else:       # ArcGIS Pro before 3.0
            arcpy.conversion.FeatureClassToFeatureClass(layer, os.path.dirname(out), os.path.basename(out),
                                                        field_mapping=mappings)
        written = {field[0].lower() for field in read_fields(out)}
        lost = [name for name in plan["keep"] if name.lower() not in written]
        if lost:        # not expected: the fields a layer has turned off were never in the plan
            messages.addWarningMessage(f"Not in the result: {listing(lost)}.")
        messages.addMessage(f"{int(arcpy.management.GetCount(out)[0]):,} tracts written to {out}")


class enrich_portfolio(object):
    POINTS, TRACTS, MODE, FIELDS, OUT, MATCHED, UNMATCHED = range(7)
    WHERE = {"tracts": TRACTS, "mode": MODE, "fields": FIELDS}

    def __init__(self):
        self.label = "Enrich Customer Portfolio with FFIEC Data"
        self.description = ("Copies points (customers, loans, branches) to a new feature class and adds to each "
                            "point the FFIEC fields of the census tract it falls in. By default it adds a short "
                            "set: tract ID, state, county and MSA names, income level, and the FFIEC columns "
                            "behind them. The result says how many points fell in a tract and how many did not.")
        self.canRunInBackground = False

    def getParameterInfo(self):
        points = arcpy.Parameter(displayName="Portfolio Point Layer", name="portfolioLayer",
                                 datatype="GPFeatureLayer", parameterType="Required", direction="Input")
        points.filter.list = ["Point"]

        tracts = arcpy.Parameter(displayName="FFIEC Tracts Layer", name="tractsLayer", datatype="GPFeatureLayer",
                                 parameterType="Required", direction="Input")
        tracts.filter.list = ["Polygon"]

        mode = arcpy.Parameter(displayName="Field Selection Mode", name="fieldSelectMode", datatype="GPString",
                               parameterType="Required", direction="Input")
        mode.filter.type = "ValueList"
        mode.filter.list = [MODE_COMMON, MODE_ALL, MODE_MANUAL]
        mode.value = MODE_COMMON

        fields = arcpy.Parameter(displayName="FFIEC Fields to Join", name="manualSelect", datatype="Field",
                                 parameterType="Optional", direction="Input", multiValue=True, enabled=False)
        fields.parameterDependencies = [tracts.name]

        out = arcpy.Parameter(displayName="Output Customer Feature Class", name="resultLayer",
                              datatype="DEFeatureClass", parameterType="Required", direction="Output")

        matched = arcpy.Parameter(displayName="Points in a Tract", name="matchedCount", datatype="GPLong",
                                  parameterType="Derived", direction="Output")
        unmatched = arcpy.Parameter(displayName="Points Outside Every Tract", name="unmatchedCount",
                                    datatype="GPLong", parameterType="Derived", direction="Output")
        return [points, tracts, mode, fields, out, matched, unmatched]

    def isLicensed(self):
        return True

    def updateParameters(self, parameters):
        parameters[self.FIELDS].enabled = parameters[self.MODE].valueAsText == MODE_MANUAL

    def plan(self, parameters, tract_fields, point_fields):
        return plan_enrich(tract_fields, [field[0] for field in point_fields], parameters[self.MODE].valueAsText,
                           picked_fields(parameters[self.FIELDS]), turned_off(parameters[self.TRACTS].valueAsText))

    def updateMessages(self, parameters):
        tract_fields = read_fields(parameters[self.TRACTS].valueAsText)
        if tract_fields and parameters[self.MODE].valueAsText:
            show(parameters, self.WHERE,
                 self.plan(parameters, tract_fields, read_fields(parameters[self.POINTS].valueAsText)))

    def execute(self, parameters, messages):
        points = parameters[self.POINTS].valueAsText
        tracts = parameters[self.TRACTS].valueAsText
        out = parameters[self.OUT].valueAsText
        tract_fields, point_fields = read_fields(tracts), read_fields(points)
        if not tract_fields or not point_fields:
            messages.addErrorMessage(f"Could not read the fields of {tracts if not tract_fields else points}.")
            raise arcpy.ExecuteError
        plan = self.plan(parameters, tract_fields, point_fields)
        stop_on_errors(plan, messages)
        report_year(tracts, tract_fields, messages)

        if plan["join"] is None:
            messages.addMessage(f"Joining all {len(tract_fields)} fields of the tracts layer.")
            arcpy.analysis.SpatialJoin(points, tracts, out, "JOIN_ONE_TO_ONE", "KEEP_ALL", match_option="INTERSECT")
        else:
            messages.addMessage(f"Joining {len(plan['join'])} fields:")
            mappings = arcpy.FieldMappings()
            mappings.addTable(points)
            for name, result, description in plan["join"]:
                messages.addMessage(f"  {result:<22} {description}")
                field_map = arcpy.FieldMap()
                field_map.addInputField(tracts, name)
                if result != name:
                    renamed = field_map.outputField
                    renamed.name = result
                    field_map.outputField = renamed
                mappings.addFieldMap(field_map)
            arcpy.analysis.SpatialJoin(points, tracts, out, "JOIN_ONE_TO_ONE", "KEEP_ALL", mappings, "INTERSECT")

        # Spatial Join puts its own Join_Count ahead of the points' fields, so the first one is this run's
        # even when the points carry a Join_Count from an earlier enrichment.
        counter = next((f.name for f in arcpy.ListFields(out) if f.name.lower().startswith("join_count")), None)
        matched = unmatched = shared = 0
        if counter:
            with arcpy.da.SearchCursor(out, [counter]) as rows:
                for (count,) in rows:
                    if not count:
                        unmatched += 1
                    else:
                        matched += 1
                        shared += count > 1
        total = matched + unmatched
        messages.addMessage(f"{point_count(total)} written to {out}: {matched:,} in a tract, "
                            f"{unmatched:,} outside every tract.")
        if unmatched:
            messages.addWarningMessage(f"{point_count(unmatched)} outside every tract, with {counter} 0 and the FFIEC "
                                       "fields empty. Check the geocoding.")
        if shared:
            messages.addWarningMessage(f"{point_count(shared)} touching more than one tract, usually on a shared "
                                       f"boundary ({counter} above 1). Each has the values of one of those tracts.")
        parameters[self.MATCHED].value = matched
        parameters[self.UNMATCHED].value = unmatched
