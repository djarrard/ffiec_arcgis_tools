"""FFIEC Tools: an ArcGIS Pro Python toolbox for the FFIEC Census Tracts layer packages.

The packages name their FFIEC columns ffiec_<number>, after the column's position in that year's FFIEC census
flat file, and store FFIEC's description of the column as the field's alias. Two things follow, and the code
below is built around them:

  * A number means different things in different years. FFIEC numbered its 2020 and 2021 files differently from
    2022 onward (1,247 columns, then 1,212), so the tools read a layer's own columns and never assume a count.
  * A ready-made set of columns is only used after every one of its columns' descriptions has been compared with
    the wording the set expects. A layer that doesn't match stops the tool; it never returns a different column.

The comparison tool matches two years' tracts on their tract ID, so it compares only years drawn on the same
census tracts, and it reads each year's values the way that year stores them.

Everything that decides what a tool does is plain Python with no ArcGIS call (parse_numbers, resolve_set,
plan_extract, plan_enrich, compare_tracts), so tests/run_tests.py can check it without ArcGIS Pro. The tool
classes only read fields and rows, call geoprocessing tools and report.
"""
import os
import re

import arcpy

__version__ = "2.1.0"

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

# What the comparison tool reads, in each numbering: the year, the MSA/MD code, tract income as a percent of the
# area's, the income level and the distressed or underserved flag.
COMPARE_SET = [([1, 2, 13, 15, 22], EXPECT_2022), ([1, 2, 13, 1205, 1212], EXPECT_2020)]
COMPARE_ROLES = {1: "year", 2: "msa", 13: "percent", 15: "income", 22: "flag", 1205: "income", 1212: "flag"}
ROLE_LABELS = {"year": "the collection year", "msa": "the MSA/MD code",
               "percent": "tract income as a percent of the area's", "income": "the income level",
               "flag": "the distressed or underserved flag"}
TRACT_ID = "unified_fips"       # every package's tract ID: state, county and tract codes, 11 characters
PLACE_FIELDS = ["StateName", "CountyName", "MSAName"]
# FFIEC's income level codes. Tracts it has no level for carry 0, or nothing at all (island areas, mostly).
INCOME_LEVELS = {0: "Not available", 1: "Low", 2: "Moderate", 3: "Middle", 4: "Upper"}
LOW_OR_MODERATE = ("Low", "Moderate")
# FFIEC's files mark the flag with X and leave it blank otherwise. The packages from 2024 on store 1 and 0.
FLAG_YES, FLAG_NO = ("x", "1", "y", "yes"), ("", "0", "n", "no")
NO_CHANGE = "No change"
# The year FFIEC's files moved to a new census's tracts: {year: (the census before, the census from then on)}.
NEW_TRACTS = {2022: ("2010", "2020")}
# Layers on the same tracts share nearly all of them. Among the 2020-2026 packages the least is 99.0% (2023 with
# 2024, when Connecticut's tracts were renumbered); 2021 with 2022, across the change of census, is 85% and 73%.
SHARED_AT_LEAST = 0.95
# The changed-tracts output's fields after the tract ID, the place names and the two years:
# (name, type, alias, where {a} and {b} are the two years, text length). A shapefile cuts field names to 10
# characters, so every output field's name is its own within its first 10.
CHANGE_FIELDS = [
    ("income_earlier", "TEXT", "Income level {a}", 13),
    ("income_later", "TEXT", "Income level {b}", 13),
    ("income_change", "TEXT", "Income level change", 30),
    ("lmi_change", "TEXT", "Low or moderate income change", 40),
    ("distress_earlier", "TEXT", "Distressed or underserved {a}", 3),
    ("distress_later", "TEXT", "Distressed or underserved {b}", 3),
    ("distress_change", "TEXT", "Distressed or underserved change", 40),
    ("pct_earlier", "DOUBLE", "Tract income as a percent of the area's {a}", None),
    ("pct_later", "DOUBLE", "Tract income as a percent of the area's {b}", None),
    ("msa_earlier", "TEXT", "MSA/MD code {a}", 5),
    ("msa_later", "TEXT", "MSA/MD code {b}", 5),
]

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


def tract_count(count):
    return f"{count:,} tract" + ("" if count == 1 else "s")


def plan_compare_layer(fields, hidden=0):
    """What a comparison reads from one tracts layer. fields: [(name, alias, type)]; hidden: how many of the
    layer's fields are turned off, which fields doesn't list.

    Returns a dict: read ({what: field name} for 'id', 'year', 'msa', 'percent', 'income' and 'flag'), places
    ({StateName, CountyName or MSAName: the layer's field of that name}, those it has) and errors ([text])."""
    plan = {"read": {}, "places": {}, "errors": []}
    off = " " + turned_off_text(hidden) if hidden else ""
    columns = numbered_columns(fields)
    if not columns:
        plan["errors"].append(NOT_FFIEC + off)
        return plan
    by_name = {field[0].lower(): field for field in fields}
    if TRACT_ID not in by_name:
        plan["errors"].append(f"This layer has no {TRACT_ID} field, the tract ID that the two years are matched "
                              "on." + off)
    elif by_name[TRACT_ID][2] != "String":
        plan["errors"].append(f"This layer's {TRACT_ID} field is a number. Tract IDs are text: as a number they "
                              "lose their leading zero.")
    else:
        plan["read"]["id"] = by_name[TRACT_ID][0]
    use, lacks, problem = resolve_set(COMPARE_SET, columns)
    if problem:
        plan["errors"].append(f"The columns to compare can't be confirmed in this layer: {problem}.")
    elif lacks:
        missing = [f"{n} ({ROLE_LABELS[COMPARE_ROLES[n]]})" for n in lacks]
        plan["errors"].append(f"This layer doesn't have column{'s' if len(lacks) > 1 else ''} {listing(missing)}, "
                              "which the comparison needs." + off)
    for n in use:
        plan["read"][COMPARE_ROLES[n]] = columns[n][0]
    plan["places"] = {name: by_name[name.lower()][0] for name in PLACE_FIELDS if name.lower() in by_name}
    return plan


def plain_text(value):
    """A value as text: nothing for none, and a whole number without a decimal point."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return "" if value is None else str(value).strip()


def number(value):
    try:
        return None if value is None or str(value).strip() == "" else float(value)
    except (TypeError, ValueError):
        return None


def income_level(value):
    """FFIEC's income level code in words; None for a value that isn't one of its codes. A tract with no code
    at all is 'Not available', as one with code 0 is: either way FFIEC gives it no level."""
    text = plain_text(value)
    if not text:
        return INCOME_LEVELS[0]
    try:
        code = float(text)
        return INCOME_LEVELS.get(int(code)) if code == int(code) else None
    except (ValueError, OverflowError):
        return None


def flag_value(value):
    """The distressed or underserved flag as 'Yes' or 'No'; None for a value that is neither."""
    text = plain_text(value).lower()
    return "Yes" if text in FLAG_YES else "No" if text in FLAG_NO else None


def check_years(earlier, later):
    """Whether layers holding these two collection years can be compared: (error, warning), each text or None."""
    for which, year in (("earlier", earlier), ("later", later)):
        if not year.isdigit():
            return (f"The {which} layer has no collection year." if not year
                    else f"The {which} layer's collection year is '{year}', which isn't a year."), None
    first, second = int(earlier), int(later)
    if first > second:
        return f"The earlier layer holds {first} data and the later layer {second} data. Swap them.", None
    for year, (before, since) in sorted(NEW_TRACTS.items()):
        if first < year <= second:
            return (f"FFIEC's {first} data is drawn on {before} census tracts and its {second} data on {since} "
                    "census tracts, so the same tract ID can be a different area in each. Compare two years on "
                    f"the same tracts: both before {year}, or both from {year} on."), None
    if first == second:
        return None, (f"Both layers hold {first} data. The result shows how the two layers differ, not a change "
                      "between years.")
    return None, None


def tracts_by_id(rows):
    """One layer's rows as {tract ID: what is compared}, its collection year, and what stops it being compared
    ([text], each reading on from 'The earlier layer' or 'The later layer')."""
    tracts, years, blank, repeated, levels, flags = {}, set(), 0, set(), {}, {}
    for tract, year, msa, percent, income, flag, state in rows:
        if tract is None or not str(tract).strip():
            blank += 1
            continue
        tract = str(tract)
        if tract in tracts:
            repeated.add(tract)
            continue
        years.add(plain_text(year))
        level, flagged = income_level(income), flag_value(flag)
        if level is None:
            levels[plain_text(income)] = levels.get(plain_text(income), 0) + 1
        if flagged is None:
            flags[plain_text(flag)] = flags.get(plain_text(flag), 0) + 1
        tracts[tract] = {"tract": tract, "income": level, "distressed": flagged, "msa": plain_text(msa),
                         "percent": number(percent), "state": plain_text(state) or f"state {tract[:2]}"}
    problems = []
    if not tracts and not blank:
        problems.append("has no tracts to compare.")
    if blank:
        problems.append(f"has {tract_count(blank)} with no tract ID.")
    if repeated:
        problems.append(f"has {len(repeated):,} tract ID{'' if len(repeated) == 1 else 's'} more than once "
                        f"({listing(sorted(repeated), 3)}), so its tracts can't be matched one to one.")
    if len(years) > 1:
        problems.append(f"holds more than one year's data ({listing(sorted(years))}).")
    if levels:
        problems.append("has income level values that aren't FFIEC's codes 0 to 4 ("
                        + listing(sorted(f"'{value}'" for value in levels), 5)
                        + f") in {tract_count(sum(levels.values()))}.")
    if flags:
        problems.append("has distressed or underserved values that are neither yes (X or 1) nor no (blank or 0) ("
                        + listing(sorted(f"'{value}'" for value in flags), 5)
                        + f") in {tract_count(sum(flags.values()))}.")
    return tracts, (next(iter(years)) if len(years) == 1 else None), problems


def by_state(tracts):
    """'Connecticut 883, Texas 12' for a list of tracts, the states with most first."""
    counts = {}
    for tract in tracts:
        counts[tract["state"]] = counts.get(tract["state"], 0) + 1
    return listing([f"{state} {count:,}" for state, count in sorted(counts.items(), key=lambda x: (-x[1], x[0]))], 4)


def compare_tracts(earlier, later):
    """Compare two years' designations, tract by tract.

    earlier, later: one row per tract, as its layer holds it: (tract ID, collection year, MSA/MD code, tract
    income as a percent of the area's, income level code, distressed or underserved flag, state name).

    Returns a dict: years (the two collection years), tracts (how many each layer has), shared (how many are in
    both), changed (one dict per tract whose income level or flag differs, in tract ID order), only_earlier and
    only_later (the tracts with no partner), counts, errors and warnings ([text]). With errors, the comparison
    wasn't made."""
    result = {"years": (None, None), "tracts": (0, 0), "shared": 0, "changed": [], "only_earlier": [],
              "only_later": [], "counts": {}, "errors": [], "warnings": []}
    first, first_year, problems = tracts_by_id(earlier)
    result["errors"] += [f"The earlier layer {text}" for text in problems]
    second, second_year, problems = tracts_by_id(later)
    result["errors"] += [f"The later layer {text}" for text in problems]
    result["years"], result["tracts"] = (first_year, second_year), (len(first), len(second))
    if first_year is not None and second_year is not None:
        error, warning = check_years(first_year, second_year)
        if error:
            result["errors"].append(error)
        if warning:
            result["warnings"].append(warning)
    if result["errors"]:
        return result

    shared = sorted(set(first) & set(second))
    result["shared"] = len(shared)
    result["only_earlier"] = [first[tract] for tract in sorted(set(first) - set(second))]
    result["only_later"] = [second[tract] for tract in sorted(set(second) - set(first))]
    if not shared:
        result["errors"].append("No tract ID is in both layers.")
        return result
    if len(shared) < SHARED_AT_LEAST * len(first) and len(shared) < SHARED_AT_LEAST * len(second):
        result["errors"].append(
            f"Only {len(shared):,} tracts are in both layers: {len(shared) / len(first):.0%} of the earlier "
            f"layer's {len(first):,} and {len(shared) / len(second):.0%} of the later layer's {len(second):,}. "
            "Layers that each lack so many of the other's tracts are drawn on different census tracts or cover "
            "different areas, and comparing them tract by tract would mislead.")
        return result
    lone = [f"{tract_count(len(tracts))} only in the {which} layer ({by_state(tracts)})"
            for which, tracts in (("earlier", result["only_earlier"]), ("later", result["only_later"])) if tracts]
    if lone:
        result["warnings"].append(f"Not compared: {' and '.join(lone)}. A tract in one layer only has nothing to "
                                  "be compared with, and is not among the changed tracts.")

    counts = dict.fromkeys(("changed", "income", "flag", "both", "became_lmi", "left_lmi", "became_flagged",
                            "left_flagged", "income_with_msa"), 0)
    for tract in shared:
        a, b = first[tract], second[tract]
        income, flag = a["income"] != b["income"], a["distressed"] != b["distressed"]
        if not income and not flag:
            continue
        was, now = a["income"] in LOW_OR_MODERATE, b["income"] in LOW_OR_MODERATE
        became, left = (not was and now), (was and not now)
        marked, cleared = flag and b["distressed"] == "Yes", flag and b["distressed"] == "No"
        result["changed"].append({
            "tract": tract,
            "income_earlier": a["income"], "income_later": b["income"],
            "income_change": f"{a['income']} to {b['income']}" if income else NO_CHANGE,
            "lmi_change": ("Became low or moderate income" if became
                           else "No longer low or moderate income" if left else NO_CHANGE),
            "distress_earlier": a["distressed"], "distress_later": b["distressed"],
            "distress_change": ("Became distressed or underserved" if marked
                                  else "No longer distressed or underserved" if cleared else NO_CHANGE),
            "pct_earlier": a["percent"], "pct_later": b["percent"],
            "msa_earlier": a["msa"], "msa_later": b["msa"]})
        for key, counted in (("changed", True), ("income", income), ("flag", flag), ("both", income and flag),
                             ("became_lmi", became), ("left_lmi", left), ("became_flagged", marked),
                             ("left_flagged", cleared), ("income_with_msa", income and a["msa"] != b["msa"])):
            counts[key] += bool(counted)
    result["counts"] = counts
    return result


def compare_summary(result):
    """What a comparison found, as the lines the tool reports."""
    counts, (first, second) = result["counts"], result["years"]
    lines = [f"Earlier layer: {first} data, {tract_count(result['tracts'][0])}. Later layer: {second} data, "
             f"{tract_count(result['tracts'][1])}. In both: {result['shared']:,}."]
    if not counts["changed"]:
        return lines + ["No tract's income level or distressed or underserved flag differs."]
    lines.append(f"{tract_count(counts['changed'])} changed:")
    if counts["income"]:
        lines.append(f"  Income level: {counts['income']:,}. {counts['became_lmi']:,} became low or moderate "
                     f"income and {counts['left_lmi']:,} no longer are.")
        if counts["income_with_msa"]:
            lines.append(f"  The MSA/MD code changed too for {counts['income_with_msa']:,} of those "
                         f"{counts['income']:,}. A tract's level is its income set against its area's.")
    else:
        lines.append("  Income level: none.")
    if counts["flag"]:
        lines.append(f"  Distressed or underserved: {counts['flag']:,}. {counts['became_flagged']:,} became "
                     f"distressed or underserved and {counts['left_flagged']:,} no longer are.")
    else:
        lines.append("  Distressed or underserved: none.")
    if counts["both"]:
        lines.append(f"  Both changed for {counts['both']:,} of them.")
    return lines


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


def first_year(layer, field):
    """The collection year in a layer's first row, as text. Nothing if it can't be read."""
    try:
        with arcpy.da.SearchCursor(layer, [field]) as rows:
            row = next(rows, None)
        return plain_text(row[0]) if row else ""
    except Exception:
        return ""


def read_designations(layer, plan):
    """A tracts layer's rows as compare_tracts takes them, and {tract ID: {place field: name}}."""
    read, places = plan["read"], list(plan["places"])
    names = [read[what] for what in ("id", "year", "msa", "percent", "income", "flag")]
    state = 6 + places.index("StateName") if "StateName" in places else None
    rows, named = [], {}
    with arcpy.da.SearchCursor(layer, names + [plan["places"][place] for place in places]) as cursor:
        for row in cursor:
            rows.append(tuple(row[:6]) + (row[state] if state is not None else None,))
            named[row[0]] = dict(zip(places, row[6:]))
    return rows, named


def longest(values, at_least):
    return max([at_least] + [len(value) for value in values if value])


def place_fields(places, values):
    """Text fields for the state, county and MSA names, long enough for the names in values ([{place: name}])."""
    labels = {"StateName": "State", "CountyName": "County", "MSAName": "MSA or MD"}
    return [[place, "TEXT", labels[place], longest([value.get(place) for value in values], 50)] for place in places]


def write_tracts(out, fields, sources):
    """Make the feature class out with fields ([[name, type, alias, length]]) and copy into it, from each of
    sources ((layer, tract ID field, {tract ID: the fields' values})), those tracts' shapes with their values.
    Returns how many tracts were written, and how many of them had an empty number written as 0."""
    arcpy.management.CreateFeatureclass(os.path.dirname(out), os.path.basename(out), "POLYGON",
                                        spatial_reference=arcpy.Describe(sources[0][0]).spatialReference)
    arcpy.management.AddFields(out, fields)
    # by position: a shapefile shortens the names, and has a field of its own ahead of them
    made = [f for f in arcpy.ListFields(out) if not is_system_field(f.name, f.type)][-len(fields):]
    # a shapefile has no empty values: text is left blank there, and an empty number can only be written as 0
    fill = [None if f.isNullable else "" if f.type == "String" else 0 for f in made]
    reference = arcpy.Describe(out).spatialReference      # the one the output got, which shapes are read in
    written = zeroed = 0
    with arcpy.da.InsertCursor(out, ["SHAPE@"] + [f.name for f in made]) as add:
        for layer, id_field, values in sources:
            tracts, delimited = sorted(values), arcpy.AddFieldDelimiters(layer, id_field)
            for start in range(0, len(tracts), 1000):       # a thousand at a time keeps the query short
                wanted = ", ".join("'" + tract.replace("'", "''") + "'" for tract in tracts[start:start + 1000])
                with arcpy.da.SearchCursor(layer, [id_field, "SHAPE@"], f"{delimited} IN ({wanted})",
                                           spatial_reference=reference) as rows:
                    for tract, shape in rows:
                        row = values[tract]
                        add.insertRow([shape] + [blank if value is None else value for value, blank in zip(row, fill)])
                        zeroed += any(value is None and blank == 0 for value, blank in zip(row, fill))
                        written += 1
    return written, zeroed


class Toolbox(object):
    def __init__(self):
        self.label = "FFIEC Tools"
        self.alias = "ffiec"
        self.description = f"Tools for the FFIEC Census Tracts layer packages. Version {__version__}."
        self.tools = [extract_ffiec_columns, enrich_portfolio, compare_designations]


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


class compare_designations(object):
    EARLIER, LATER, OUT, ONLY, CHANGED, INCOME, FLAG, ONLY_EARLIER, ONLY_LATER = range(9)

    def __init__(self):
        self.label = "Compare Tract Designations Between Years"
        self.description = ("Lists the census tracts whose income level or distressed or underserved flag differs "
                            "between two years of FFIEC data, with both years' values side by side. Tracts are "
                            "matched on their tract ID, so the two years must be drawn on the same census tracts: "
                            "2020 with 2021, or any two years from 2022 on. Tracts in only one of the layers are "
                            "counted, and written to a second output if you name one.")
        self.canRunInBackground = False

    def getParameterInfo(self):
        earlier = arcpy.Parameter(displayName="Earlier Year's FFIEC Tracts Layer", name="earlierLayer",
                                  datatype="GPFeatureLayer", parameterType="Required", direction="Input")
        earlier.filter.list = ["Polygon"]

        later = arcpy.Parameter(displayName="Later Year's FFIEC Tracts Layer", name="laterLayer",
                                datatype="GPFeatureLayer", parameterType="Required", direction="Input")
        later.filter.list = ["Polygon"]

        out = arcpy.Parameter(displayName="Output Changed Tracts", name="changedTracts", datatype="DEFeatureClass",
                              parameterType="Required", direction="Output")

        only = arcpy.Parameter(displayName="Output Tracts in Only One Year", name="unmatchedTracts",
                               datatype="DEFeatureClass", parameterType="Optional", direction="Output")

        counts = [arcpy.Parameter(displayName=label, name=name, datatype="GPLong", parameterType="Derived",
                                  direction="Output")
                  for label, name in (("Tracts That Changed", "changedCount"),
                                      ("Tracts Whose Income Level Changed", "incomeChangedCount"),
                                      ("Tracts Whose Distressed or Underserved Flag Changed", "flagChangedCount"),
                                      ("Tracts Only in the Earlier Year", "onlyEarlierCount"),
                                      ("Tracts Only in the Later Year", "onlyLaterCount"))]
        return [earlier, later, out, only] + counts

    def isLicensed(self):
        return True

    def updateParameters(self, parameters):
        return

    def updateMessages(self, parameters):
        years = []
        for index in (self.EARLIER, self.LATER):
            layer = parameters[index].valueAsText
            fields = read_fields(layer)
            if fields:      # nothing to say until there is a layer to read
                plan = plan_compare_layer(fields, turned_off(layer))
                if plan["errors"]:
                    parameters[index].setErrorMessage(plan["errors"][0])
                else:
                    years.append(first_year(layer, plan["read"]["year"]))
        if len(years) == 2 and all(years):      # the first row's year: every row is checked when the tool runs
            error, warning = check_years(*years)
            if error:
                parameters[self.LATER].setErrorMessage(error)
            elif warning:
                parameters[self.LATER].setWarningMessage(warning)
        out, only = parameters[self.OUT].valueAsText, parameters[self.ONLY].valueAsText
        if out and only and os.path.normcase(os.path.normpath(out)) == os.path.normcase(os.path.normpath(only)):
            parameters[self.ONLY].setErrorMessage("Give the two outputs different names.")

    def execute(self, parameters, messages):
        layers = {"earlier": parameters[self.EARLIER].valueAsText, "later": parameters[self.LATER].valueAsText}
        out, out_only = parameters[self.OUT].valueAsText, parameters[self.ONLY].valueAsText
        if out_only and os.path.normcase(os.path.normpath(out)) == os.path.normcase(os.path.normpath(out_only)):
            messages.addErrorMessage("Give the two outputs different names.")
            raise arcpy.ExecuteError
        plans = {}
        for which, layer in layers.items():
            fields = read_fields(layer)
            if not fields:
                messages.addErrorMessage(f"Could not read the fields of {layer}.")
                raise arcpy.ExecuteError
            plans[which] = plan_compare_layer(fields, turned_off(layer))
            for text in plans[which]["errors"]:
                messages.addErrorMessage(f"The {which} layer, {os.path.basename(layer)}: {text}")
        if any(plan["errors"] for plan in plans.values()):
            raise arcpy.ExecuteError

        rows, named = {}, {}
        for which, layer in layers.items():
            arcpy.SetProgressorLabel(f"Reading the {which} year's tracts...")
            rows[which], named[which] = read_designations(layer, plans[which])
        result = compare_tracts(rows["earlier"], rows["later"])
        if result["errors"]:
            for text in result["errors"]:
                messages.addErrorMessage(text)
            raise arcpy.ExecuteError
        for line in compare_summary(result):
            messages.addMessage(line)
        for text in result["warnings"]:
            messages.addWarningMessage(text)

        first, second = result["years"]
        a, b = (first, second) if first != second else (f"{first}, earlier layer", f"{second}, later layer")
        id_fields = {which: plans[which]["read"]["id"] for which in layers}
        ids = [tract["tract"] for tract in result["changed"] + result["only_earlier"] + result["only_later"]]
        tract_id = [TRACT_ID, "TEXT", "Census tract ID", longest(ids, 11)]
        years = [["year_earlier", "TEXT", "Earlier year", longest([first], 4)],
                 ["year_later", "TEXT", "Later year", longest([second], 4)]]

        arcpy.SetProgressorLabel("Writing the changed tracts...")
        places = list(plans["later"]["places"])
        changed = {}
        for change in result["changed"]:
            tract = change["tract"]
            changed[tract] = ([tract] + [named["later"][tract].get(place) for place in places] + [first, second]
                              + [change[name] for name, _, _, _ in CHANGE_FIELDS])
        fields = [tract_id] + place_fields(places, [named["later"][tract] for tract in changed]) + years
        for name, kind, alias, length in CHANGE_FIELDS:
            field = [name, kind, alias.format(a=a, b=b)]
            if kind == "TEXT":
                field.append(longest([change[name] for change in result["changed"]], length))
            fields.append(field)
        written, zeroed = write_tracts(out, fields, [(layers["later"], id_fields["later"], changed)])
        messages.addMessage(f"{tract_count(written)} written to {out}, with the {second} layer's shapes.")
        if zeroed:
            messages.addWarningMessage(f"{os.path.basename(out)} can't hold an empty number, so {tract_count(zeroed)} "
                                       "with no income percent in one of the years "
                                       f"{'has' if zeroed == 1 else 'have'} 0 there. A geodatabase feature class "
                                       "keeps it empty.")
        if written != len(changed):        # not expected: the tracts were read from this layer a moment ago
            messages.addWarningMessage(f"{len(changed) - written:,} changed tracts could not be read again "
                                       "from the later layer and are not in the result.")

        lone = {"earlier": result["only_earlier"], "later": result["only_later"]}
        if out_only:
            arcpy.SetProgressorLabel("Writing the tracts in only one year...")
            places = [place for place in PLACE_FIELDS if any(place in plans[which]["places"] for which in layers)]
            sources, everyone = [], []
            for which, year in (("earlier", first), ("later", second)):
                values = {tract["tract"]: ([tract["tract"], f"{which.capitalize()} layer", year]
                                           + [named[which][tract["tract"]].get(place) for place in places]
                                           + [tract["income"], tract["distressed"]]) for tract in lone[which]}
                sources.append((layers[which], id_fields[which], values))
                everyone += [named[which][tract["tract"]] for tract in lone[which]]
            fields = ([tract_id, ["only_in", "TEXT", "Only in", 13],
                       ["year", "TEXT", "Year", longest([first, second], 4)]]
                      + place_fields(places, everyone)
                      + [["income_level", "TEXT", "Income level", 13],
                         ["distressed", "TEXT", "Distressed or underserved", 3]])
            written, _ = write_tracts(out_only, fields, sources)
            messages.addMessage(f"{tract_count(written)} in only one year written to {out_only}.")
        elif lone["earlier"] or lone["later"]:
            messages.addMessage("To get the tracts that are in only one year as features, name an output for them.")

        counts = result["counts"]
        for index, value in ((self.CHANGED, counts["changed"]), (self.INCOME, counts["income"]),
                             (self.FLAG, counts["flag"]), (self.ONLY_EARLIER, len(lone["earlier"])),
                             (self.ONLY_LATER, len(lone["later"]))):
            parameters[index].value = value
