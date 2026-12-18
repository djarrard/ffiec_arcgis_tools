r"""Checks for FFIEC Tools.pyt.

With ArcGIS Pro's Python, it checks the decisions the tools make, then runs both tools on small made-up data:

    "C:\Program Files\ArcGIS\Pro\bin\Python\Scripts\propy.bat" tests\run_tests.py

Add --package to also run both tools on a real package's tracts (do this for each new year's package):

    ... tests\run_tests.py --package "C:\data\FFIEC_Tracts_2026\commondata\ffiec_2026_full.gdb\tracts"

Without ArcGIS Pro, any Python 3.9 or later checks the decisions alone and says what it skipped:

    python tests/run_tests.py

descriptions.json holds FFIEC's descriptions, as the 2020-2026 layer packages carry them, of the columns the
ready-made sets use. The decisions are checked against every year's wording.
"""
import importlib.machinery
import importlib.util
import json
import shutil
import sys
import tempfile
import traceback
import types
from pathlib import Path

sys.dont_write_bytecode = True      # no __pycache__ beside the toolbox

ROOT = Path(__file__).resolve().parents[1]
PYT = ROOT / "FFIEC Tools.pyt"
DESCRIPTIONS = json.loads((Path(__file__).parent / "descriptions.json").read_text(encoding="utf-8"))
YEARS_2022 = ["2022", "2023", "2024", "2025", "2026"]
YEARS_2020 = ["2020", "2021"]
TESTS = {"decisions": [], "pro": [], "package": []}


def test(group):
    def register(function):
        TESTS[group].append(function)
        return function
    return register


def named_fields(year):
    """The fields each year's package adds to FFIEC's own."""
    if int(year) <= 2023:
        return ["GEOID", "NAMELSAD", "StateName", "StateAbbrev", "CountyName", "MSAName", "unified_fips",
                "income_level_category"]
    return ["unified_fips", "income_level_category", "StateAbbv", "CountyName", "MSAName", "StateName"]


def numbers_in(year):
    return sorted(int(k) for k in DESCRIPTIONS[year] if k.isdigit())


def fields_for(year, numbers=None, described=True):
    """A layer's fields as the tools read them: [(name, alias, type)], with that year's real descriptions."""
    fields = [("OBJECTID", "OBJECTID", "OID"), ("Shape", "Shape", "Geometry")]
    for n in numbers_in(year):
        if numbers is None or n in numbers:
            fields.append((f"ffiec_{n}", DESCRIPTIONS[year][str(n)] if described else f"ffiec_{n}", "Integer"))
    fields += [(name, name, "String") for name in named_fields(year)]
    return fields + [("Shape_Length", "Shape_Length", "Double"), ("Shape_Area", "Shape_Area", "Double")]


def numbered(names):
    return sorted(int(n.split("_")[1]) for n in names if n.lower().startswith("ffiec_") and n.split("_")[1].isdigit())


def errors_on(plan, key):
    return " ".join(text for k, text in plan["errors"] if k == key)


# ---- decisions: no ArcGIS needed ----------------------------------------------------------------------------

@test("decisions")
def toolbox_compiles(t, c):
    compile(PYT.read_text(encoding="utf-8"), str(PYT), "exec")


@test("decisions")
def every_name_is_defined(t, c):
    """Version 1 called os.path without importing os, and ran only because ArcGIS Pro hands a toolbox os.
    pyflakes finds that kind of mistake."""
    try:
        from pyflakes import api, reporter
    except ImportError:
        c["notes"].append("pyflakes isn't installed here, so undefined names were not looked for")
        return
    import io
    out = io.StringIO()
    api.check(PYT.read_text(encoding="utf-8"), str(PYT), reporter.Reporter(out, out))
    assert "undefined name" not in out.getvalue(), out.getvalue()


@test("decisions")
def number_text(t, c):
    assert t.parse_numbers("1-5, 29,586") == ([1, 2, 3, 4, 5, 29, 586], None)
    assert t.parse_numbers(" 7 ; 3 - 4 ,") == ([7, 3, 4], None)
    assert t.parse_numbers("10\u201312") == ([10, 11, 12], None)             # a dash pasted from a document
    assert t.parse_numbers("1-3, 2, 3-4") == ([1, 2, 3, 4], None)            # repeats are kept once
    assert t.parse_numbers("") == ([], None)
    for bad in ("abc", "1-", "-5", "1 2", "5-1", "1-2-3", "1.5"):
        numbers, problem = t.parse_numbers(bad)
        assert numbers == [] and problem, bad
    assert "5-1" in t.parse_numbers("5-1")[1] and "1-5" in t.parse_numbers("5-1")[1]


@test("decisions")
def sets_are_well_formed(t, c):
    assert len(t.WEB_LAYER) == 43
    for name, numberings in list(t.COLUMN_SETS.items()) + [("common", t.COMMON_SET)]:
        for numbers, expect in numberings:
            assert len(numbers) == len(set(numbers)), name
            assert all(n in expect for n in numbers), (name, [n for n in numbers if n not in expect])
    assert all(e == e.lower() and e == t.normalize(e.rstrip("*")) + ("*" if e.endswith("*") else "")
               for expect in (t.EXPECT_2022, t.EXPECT_2020) for group in expect.values() for e in group)


@test("decisions")
def sets_fit_2022_to_2026(t, c):
    for year in YEARS_2022:
        columns = t.numbered_columns(fields_for(year))
        for name, numberings in t.COLUMN_SETS.items():
            use, lacks, problem = t.resolve_set(numberings, columns)
            assert problem is None and lacks == [] and use == numberings[0][0], (year, name, problem, lacks)


@test("decisions")
def numbers_changed_meaning_in_2022(t, c):
    """Why sets are checked: the same number is a different column before 2022."""
    for n in ("15", "580", "1212"):
        assert t.normalize(DESCRIPTIONS["2021"][n]) != t.normalize(DESCRIPTIONS["2022"][n]), n
    assert DESCRIPTIONS["2021"]["count"] == 1247 and DESCRIPTIONS["2022"]["count"] == 1212


@test("decisions")
def sets_stop_on_2020_and_2021(t, c):
    for year in YEARS_2020:
        for name in t.COLUMN_SETS:
            plan = t.plan_extract(fields_for(year), set_name=name)
            said = errors_on(plan, "set")
            assert "doesn't fit this layer" in said and "numbered differently" in said, (year, name, plan["errors"])
            first = ("column 23 is 'Total population Hispanic only'" if name.startswith("Population")
                     else "column 15 is 'Total persons'")
            assert first in said, (year, name, said)        # the first column that really is a different one
            assert plan["columns"] == [], (year, name)
        # the columns are still there to pick or to type
        plan = t.plan_extract(fields_for(year), picked=["ffiec_1205"], numbers_text="13-14")
        assert plan["errors"] == [] and [n for n, _, _ in plan["columns"]] == [13, 14, 1205], year


@test("decisions")
def common_fields_every_year(t, c):
    for year in YEARS_2020 + YEARS_2022:
        plan = t.plan_enrich(fields_for(year), ["OBJECTID", "Shape", "loan_id"], t.MODE_COMMON)
        assert plan["errors"] == [] and plan["warnings"] == [], (year, plan)
        joined = [name for name, _, _ in plan["join"]]
        want = [1, 2, 13, 14, 21, 1205, 1212] if year in YEARS_2020 else [1, 2, 13, 14, 15, 22, 29]
        assert numbered(joined) == want, (year, joined)
        abbreviation = "StateAbbrev" if int(year) <= 2023 else "StateAbbv"
        for name in ("unified_fips", "StateName", abbreviation, "CountyName", "MSAName", "income_level_category"):
            assert name in joined, (year, name)
        # whatever the numbering, the same seven things
        described = " | ".join(t.normalize(description) for _, _, description in plan["join"])
        for words in ("collection year", "msa/md code", "tract median family income as a percentage",
                      "estimated msa/md median family income", "income", "distressed/underserved",
                      "minority population as percent"):
            assert words in described, (year, words)
        income = [d for n, _, d in plan["join"] if n in ("ffiec_15", "ffiec_1205")]
        assert len(income) == 1 and "indicator" in income[0].lower(), (year, income)


@test("decisions")
def a_layer_without_descriptions(t, c):
    fields = fields_for("2026", described=False)
    said = errors_on(t.plan_extract(fields, set_name="Income level and CRA flags"), "set")
    assert "no description" in said, said
    assert "can't be confirmed" in errors_on(t.plan_enrich(fields, [], t.MODE_COMMON), "mode")
    plan = t.plan_extract(fields, numbers_text="1-5")       # numbers and picks need no description
    assert plan["errors"] == [] and len(plan["columns"]) == 5


@test("decisions")
def a_layer_with_some_of_a_set(t, c):
    fields = fields_for("2026", numbers=t.WEB_LAYER)        # the web layer has no column 12
    plan = t.plan_extract(fields, set_name="Income level and CRA flags")
    assert plan["errors"] == [] and len(plan["columns"]) == len(t.INCOME) - 1
    assert "12" in " ".join(text for _, text in plan["warnings"])
    assert "none of this set's columns" in errors_on(
        t.plan_extract(fields_for("2026", numbers=[100, 580]), set_name="Income level and CRA flags"), "set")


@test("decisions")
def extract_combines_set_picks_and_numbers(t, c):
    fields = fields_for("2026")
    plan = t.plan_extract(fields, "Population, race and ethnicity", ["ffiec_586", "CountyName", "FFIEC_23"], "1-5, 580")
    assert plan["errors"] == []
    assert [n for n, _, _ in plan["columns"]] == sorted(set(t.POPULATION + [586, 580]))
    assert plan["other"] == named_fields("2026")
    order = [name for name, _, _ in fields]
    assert plan["keep"] == [n for n in order if n in plan["keep"]], "kept fields follow the layer's order"
    assert not {"OBJECTID", "Shape", "Shape_Length", "Shape_Area"} & set(plan["keep"])


@test("decisions")
def extract_says_what_is_wrong(t, c):
    fields = fields_for("2026")
    assert "Choose a column set" in errors_on(t.plan_extract(fields), "set")
    assert "Choose a column set" in errors_on(t.plan_extract(fields, picked=["CountyName"]), "set")
    assert "isn't a column number" in errors_on(t.plan_extract(fields, numbers_text="income"), "numbers")
    said = errors_on(t.plan_extract(fields, numbers_text="1-3, 9999, 99999"), "numbers")
    assert "9999, 99999" in said and "columns numbered" in said, said
    assert "no field named ffiec_9999" in errors_on(t.plan_extract(fields, picked=["ffiec_9999"]), "columns")
    assert "no columns named ffiec_" in errors_on(t.plan_extract([("OBJECTID", "OBJECTID", "OID"),
                                                                  ("NAME", "Name", "String")], "x"), "layer")
    assert "no column set named" in errors_on(t.plan_extract(fields, set_name="Everything"), "set")


@test("decisions")
def fields_turned_off_in_the_layer(t, c):
    fields = fields_for("2026", numbers=[1, 15, 22])        # what a layer lists when it has the rest turned off
    assert t.plan_extract(fields, numbers_text="1")["warnings"] == []
    plan = t.plan_extract(fields, numbers_text="1, 15", hidden=1200)
    assert plan["errors"] == [] and [n for n, _, _ in plan["columns"]] == [1, 15]
    assert [key for key, text in plan["warnings"] if "1,200 of this layer's fields are turned off" in text] == ["layer"]
    assert "no column numbered 13" in errors_on(t.plan_extract(fields, numbers_text="13", hidden=1200), "numbers")
    plan = t.plan_enrich(fields, ["OBJECTID"], t.MODE_ALL, hidden=1)
    assert plan["join"] is None and plan["warnings"] == [("tracts", t.turned_off_text(1))]
    assert "1 of this layer's fields is turned off" in t.turned_off_text(1)


@test("decisions")
def only_numbered_fields_count_as_ffiec_columns(t, c):
    """The 2022 package has a field named ffiec_est_med_fam_income. It is an ordinary field."""
    fields = fields_for("2022") + [("ffiec_est_med_fam_income", "FFIEC Estimated Median Family Income", "Integer")]
    plan = t.plan_extract(fields, numbers_text="14")
    assert "ffiec_est_med_fam_income" in plan["other"] and [n for n, _, _ in plan["columns"]] == [14]
    upper = [(name.upper(), alias, kind) for name, alias, kind in fields_for("2026")]
    assert len(t.plan_extract(upper, set_name="FFIEC web layer columns")["columns"]) == 43


@test("decisions")
def enrich_choices(t, c):
    fields = fields_for("2026")
    assert t.plan_enrich(fields, ["a"], t.MODE_ALL) == {"join": None, "errors": [], "warnings": []}
    plan = t.plan_enrich(fields, ["a"], t.MODE_MANUAL, ["ffiec_580", "msaname"])
    assert plan["errors"] == []
    assert [(a, b) for a, b, _ in plan["join"]] == [("ffiec_580", "ffiec_580"), ("MSAName", "MSAName")]
    assert "Pick at least one field" in errors_on(t.plan_enrich(fields, ["a"], t.MODE_MANUAL, []), "fields")
    assert "no field named nope" in errors_on(t.plan_enrich(fields, ["a"], t.MODE_MANUAL, ["nope"]), "fields")
    assert "isn't a field selection mode" in errors_on(t.plan_enrich(fields, ["a"], "Everything"), "mode")


@test("decisions")
def enrich_renames_instead_of_overwriting(t, c):
    plan = t.plan_enrich(fields_for("2026"), ["cust_id", "STATENAME", "StateName_1", "ffiec_15"], t.MODE_COMMON)
    names = {a: b for a, b, _ in plan["join"]}
    assert names["StateName"] == "StateName_2" and names["ffiec_15"] == "ffiec_15_1" and names["MSAName"] == "MSAName"
    assert plan["errors"] == [] and "already has" in " ".join(text for _, text in plan["warnings"])


@test("decisions")
def enrich_with_a_layer_that_is_not_ffiec(t, c):
    plain = [("OBJECTID", "OBJECTID", "OID"), ("Shape", "Shape", "Geometry"), ("NAME", "Name", "String")]
    assert "none of the common FFIEC fields" in errors_on(t.plan_enrich(plain, [], t.MODE_COMMON), "tracts")
    only_names = plain + [("unified_fips", "Tract FIPS", "String"), ("income_level_category", "Income Level", "String")]
    plan = t.plan_enrich(only_names, [], t.MODE_COMMON)
    assert plan["errors"] == [] and [a for a, _, _ in plan["join"]] == ["unified_fips", "income_level_category"]
    assert "only unified_fips, income_level_category" in " ".join(text for _, text in plan["warnings"])


# ---- in ArcGIS Pro, on made-up data ---------------------------------------------------------------------------

def stopped(function, **arguments):
    """Run a tool that must refuse, and return why it did."""
    import arcpy
    try:
        function(**arguments)
    except arcpy.ExecuteError:
        return arcpy.GetMessages(2)
    raise AssertionError("the tool ran, where it should have stopped")


def field_names(dataset):
    import arcpy
    return [f.name for f in arcpy.ListFields(dataset)]


def build_data(folder):
    """Four square tracts (as 2026 and as 2021 data) and six points: four inside, one outside, one on an edge."""
    import arcpy
    gdb = arcpy.management.CreateFileGDB(str(folder), "ffiec_test.gdb")[0]
    mercator = arcpy.SpatialReference(3857)
    squares = [(0, 0), (1000, 0), (0, 1000), (1000, 1000)]
    levels = ["Low", "Moderate", "Middle", "Upper"]
    data = {"gdb": gdb}
    for year in ("2026", "2021"):
        fc = arcpy.management.CreateFeatureclass(gdb, f"tracts_{year}", "POLYGON", spatial_reference=mercator)[0]
        numbers = numbers_in(year)
        arcpy.management.AddFields(
            fc, [[f"ffiec_{n}", "LONG", DESCRIPTIONS[year][str(n)][:255]] for n in numbers]
            + [[name, "TEXT", name, 40] for name in named_fields(year)])
        names = [f"ffiec_{n}" for n in numbers] + named_fields(year)
        with arcpy.da.InsertCursor(fc, ["SHAPE@"] + names) as rows:
            for i, (x, y) in enumerate(squares, 1):
                corners = [(x, y), (x, y + 1000), (x + 1000, y + 1000), (x + 1000, y), (x, y)]
                shape = arcpy.Polygon(arcpy.Array([arcpy.Point(*corner) for corner in corners]), mercator)
                values = [int(year) if n == 1 else n * 10 + i for n in numbers]
                text = {"unified_fips": f"0100100020{i}", "income_level_category": levels[i - 1]}
                rows.insertRow([shape] + values + [text.get(name, f"{name} {i}") for name in named_fields(year)])
        data[year] = fc
    points = arcpy.management.CreateFeatureclass(gdb, "customers", "POINT", spatial_reference=mercator)[0]
    arcpy.management.AddFields(points, [["cust_id", "LONG"], ["StateName", "TEXT", "State on the application", 40]])
    with arcpy.da.InsertCursor(points, ["SHAPE@XY", "cust_id", "StateName"]) as rows:
        for i, xy in enumerate([(500, 500), (1500, 500), (500, 1500), (1500, 1500), (5000, 5000), (1000, 500)], 1):
            rows.insertRow([xy, i, "from the application"])
    data["points"] = points
    return data


@test("pro")
def toolbox_loads_with_its_parameters(t, c):
    import arcpy
    assert sorted(arcpy.ListTools("*_ffiec")) == ["enrich_portfolio_ffiec", "extract_ffiec_columns_ffiec"]
    seen = {tool: [(p.name, p.datatype, p.parameterType, p.direction) for p in arcpy.GetParameterInfo(tool)]
            for tool in arcpy.ListTools("*_ffiec")}
    names = [p[0] for p in seen["extract_ffiec_columns_ffiec"]]
    assert names == ["ffiecLayer", "columnSet", "columns", "ffiecFields", "outFC"], names
    assert [p[0] for p in seen["enrich_portfolio_ffiec"]] == ["portfolioLayer", "tractsLayer", "fieldSelectMode",
                                                               "manualSelect", "resultLayer", "matchedCount",
                                                               "unmatchedCount"]
    assert seen["extract_ffiec_columns_ffiec"][4][1:] == ("Feature Class", "Required", "Output"), seen
    assert seen["enrich_portfolio_ffiec"][4][1:] == ("Feature Class", "Required", "Output"), seen


@test("pro")
def extract_a_set(t, c):
    import arcpy
    out = c["gdb"] + r"\extract_income"
    result = arcpy.ffiec.extract_ffiec_columns(ffiecLayer=c["2026"], columnSet="Income level and CRA flags", outFC=out)
    names = field_names(out)
    assert numbered(names) == sorted(t.INCOME), numbered(names)
    assert all(name in names for name in named_fields("2026")), names
    assert int(arcpy.management.GetCount(out)[0]) == 4
    aliases = {f.name: f.aliasName for f in arcpy.ListFields(out)}
    assert aliases["ffiec_13"] == DESCRIPTIONS["2026"]["13"][:255], aliases["ffiec_13"]
    by_tract = (None, "ORDER BY unified_fips")
    with arcpy.da.SearchCursor(out, ["unified_fips", "ffiec_1", "ffiec_13"], sql_clause=by_tract) as rows:
        assert list(rows) == [(f"0100100020{i}", 2026, 130 + i) for i in (1, 2, 3, 4)]
    said = result.getMessages()
    assert "FFIEC data year" in said and "2026" in said and "Keeping 20 FFIEC columns" in said, said


@test("pro")
def extract_numbers_and_picks(t, c):
    import arcpy
    out = c["gdb"] + r"\extract_mixed"
    arcpy.ffiec.extract_ffiec_columns(ffiecLayer=c["2026"], columns=["ffiec_100"], ffiecFields="1-5, 580", outFC=out)
    assert numbered(field_names(out)) == [1, 2, 3, 4, 5, 100, 580]


@test("pro")
def extract_only_the_selected_tracts(t, c):
    import arcpy
    layer = arcpy.management.MakeFeatureLayer(c["2026"], "ffiec_test_selection")[0]
    arcpy.management.SelectLayerByAttribute(layer, "NEW_SELECTION", "unified_fips IN ('01001000202', '01001000203')")
    out = c["gdb"] + r"\extract_selected"
    arcpy.ffiec.extract_ffiec_columns(ffiecLayer=layer, ffiecFields="1", outFC=out)
    assert int(arcpy.management.GetCount(out)[0]) == 2
    arcpy.management.Delete(layer)


@test("pro")
def a_layer_with_fields_turned_off(t, c):
    import arcpy
    info = arcpy.FieldInfo()
    for name in field_names(c["2026"]):
        if name not in ("OBJECTID", "Shape", "Shape_Length", "Shape_Area"):
            info.addField(name, name, "HIDDEN" if name in ("ffiec_13", "MSAName") else "VISIBLE", "NONE")
    layer = arcpy.management.MakeFeatureLayer(c["2026"], "ffiec_test_hidden", field_info=info)[0]
    assert t.turned_off(layer) == 2 and t.turned_off(c["2026"]) == 0
    listed = [name for name, _, _ in t.read_fields(layer)]
    assert all(listed) and "ffiec_13" not in listed and "ffiec_15" in listed, listed
    said = stopped(arcpy.ffiec.extract_ffiec_columns, ffiecLayer=layer, ffiecFields="13",
                   outFC=c["gdb"] + r"\hidden_no")
    assert "no column numbered 13" in said, said
    out = c["gdb"] + r"\extract_hidden"
    result = arcpy.ffiec.extract_ffiec_columns(ffiecLayer=layer, ffiecFields="1, 15", outFC=out)
    assert numbered(field_names(out)) == [1, 15] and "MSAName" not in field_names(out), field_names(out)
    assert "2 of this layer's fields are turned off" in result.getMessages(1), result.getMessages(1)
    assert "Not in the result" not in result.getMessages(1)
    enriched = c["gdb"] + r"\enrich_hidden"
    arcpy.ffiec.enrich_portfolio(portfolioLayer=c["points"], tractsLayer=layer, resultLayer=enriched)
    names = field_names(enriched)
    assert "ffiec_15" in names and "ffiec_13" not in names and "MSAName" not in names, names
    arcpy.management.Delete(layer)


@test("pro")
def extract_stops_on_2021_numbering(t, c):
    import arcpy
    out = c["gdb"] + r"\extract_refused"
    said = stopped(arcpy.ffiec.extract_ffiec_columns, ffiecLayer=c["2021"], columnSet="FFIEC web layer columns",
                   outFC=out)
    assert "doesn't fit this layer" in said and "column 15 is 'Total persons'" in said, said
    assert not arcpy.Exists(out)
    arcpy.ffiec.extract_ffiec_columns(ffiecLayer=c["2021"], ffiecFields="1205", outFC=out)    # by number it works
    assert numbered(field_names(out)) == [1205]


@test("pro")
def extract_refuses_bad_input(t, c):
    import arcpy
    out = c["gdb"] + r"\extract_bad"
    assert "Choose a column set" in stopped(arcpy.ffiec.extract_ffiec_columns, ffiecLayer=c["2026"], outFC=out)
    backward = stopped(arcpy.ffiec.extract_ffiec_columns, ffiecLayer=c["2026"], ffiecFields="5-1", outFC=out)
    assert "runs backward" in backward, backward
    assert "9999" in stopped(arcpy.ffiec.extract_ffiec_columns, ffiecLayer=c["2026"], ffiecFields="9999", outFC=out)
    assert not arcpy.Exists(out)


@test("pro")
def enrich_with_the_common_fields(t, c):
    import arcpy
    out = c["gdb"] + r"\enriched"
    result = arcpy.ffiec.enrich_portfolio(portfolioLayer=c["points"], tractsLayer=c["2026"], resultLayer=out)
    assert (result.getOutput(1), result.getOutput(2)) == ("5", "1"), [result.getOutput(i) for i in range(3)]
    names = field_names(out)
    assert numbered(names) == [1, 2, 13, 14, 15, 22, 29], names
    for name in ("cust_id", "StateName", "StateName_1", "unified_fips", "income_level_category", "CountyName",
                 "Join_Count"):
        assert name in names, (name, names)
    with arcpy.da.SearchCursor(out, ["cust_id", "Join_Count", "unified_fips", "income_level_category", "ffiec_15",
                                     "StateName", "StateName_1"]) as rows:
        got = {row[0]: row[1:] for row in rows}
    for i, level in zip((1, 2, 3, 4), ("Low", "Moderate", "Middle", "Upper")):
        assert got[i] == (1, f"0100100020{i}", level, 150 + i, "from the application", f"StateName {i}"), (i, got[i])
    assert got[5][0] == 0 and got[5][1] is None and got[5][3] is None and got[5][4] == "from the application", got[5]
    assert got[6][0] == 2 and got[6][1] in ("01001000201", "01001000202"), got[6]
    said = result.getMessages()
    assert "6 points written" in said and "5 in a tract, 1 outside every tract" in said, said
    assert "1 point outside every tract" in said and "1 point touching more than one tract" in said, said
    assert "FFIEC data year" in said and "2026" in said, said


@test("pro")
def enrich_from_2021_numbering(t, c):
    import arcpy
    out = c["gdb"] + r"\enriched_2021"
    result = arcpy.ffiec.enrich_portfolio(portfolioLayer=c["points"], tractsLayer=c["2021"], resultLayer=out)
    names = field_names(out)
    assert numbered(names) == [1, 2, 13, 14, 21, 1205, 1212], names
    assert "StateAbbrev" in names and result.getOutput(1) == "5"
    with arcpy.da.SearchCursor(out, ["ffiec_1", "ffiec_1205"], "cust_id = 3") as rows:
        assert list(rows) == [(2021, 12053)]


@test("pro")
def enrich_with_picked_fields(t, c):
    import arcpy
    out = c["gdb"] + r"\enriched_manual"
    arcpy.ffiec.enrich_portfolio(portfolioLayer=c["points"], tractsLayer=c["2026"],
                                 fieldSelectMode="Manually Select Fields", manualSelect=["ffiec_580", "MSAName"],
                                 resultLayer=out)
    names = field_names(out)
    assert numbered(names) == [580] and "MSAName" in names and "unified_fips" not in names, names
    said = stopped(arcpy.ffiec.enrich_portfolio, portfolioLayer=c["points"], tractsLayer=c["2026"],
                   fieldSelectMode="Manually Select Fields", resultLayer=c["gdb"] + r"\enriched_none")
    assert "Pick at least one field" in said, said


@test("pro")
def enrich_with_every_field(t, c):
    import arcpy
    out = c["gdb"] + r"\enriched_all"
    result = arcpy.ffiec.enrich_portfolio(portfolioLayer=c["points"], tractsLayer=c["2026"],
                                          fieldSelectMode="Join All Fields from FFIEC Layer", resultLayer=out)
    assert numbered(field_names(out)) == numbers_in("2026") and result.getOutput(2) == "1"


@test("pro")
def enrich_points_that_were_enriched_before(t, c):
    """Next year's run on last year's result: its old Join_Count and FFIEC fields must not confuse the counts."""
    import arcpy
    out = c["gdb"] + r"\enriched_twice"
    result = arcpy.ffiec.enrich_portfolio(portfolioLayer=c["gdb"] + r"\enriched", tractsLayer=c["2026"],
                                          resultLayer=out)
    assert (result.getOutput(1), result.getOutput(2)) == ("5", "1"), result.getMessages()
    names = field_names(out)
    assert "ffiec_15" in names and "ffiec_15_1" in names and "unified_fips_1" in names, names
    with arcpy.da.SearchCursor(out, ["ffiec_15", "ffiec_15_1"], "cust_id = 2") as rows:
        assert list(rows) == [(152, 152)]


@test("pro")
def dialog_messages(t, c):
    """What the tool dialog shows as a person fills it in."""
    tool = t.extract_ffiec_columns()
    p = tool.getParameterInfo()
    tool.updateParameters(p)
    tool.updateMessages(p)                                    # nothing chosen yet: nothing to complain about
    assert not any(x.hasError() for x in p)
    p[tool.LAYER].value = c["2021"]
    p[tool.SET].value = "FFIEC web layer columns"
    tool.updateMessages(p)
    assert p[tool.SET].hasError() and "doesn't fit this layer" in p[tool.SET].message, p[tool.SET].message
    p = tool.getParameterInfo()
    p[tool.LAYER].value = c["2021"]
    p[tool.NUMBERS].value = "1-5, 99999"
    tool.updateMessages(p)
    assert p[tool.NUMBERS].hasError() and "99999" in p[tool.NUMBERS].message

    tool = t.enrich_portfolio()
    p = tool.getParameterInfo()
    tool.updateParameters(p)
    assert p[tool.MODE].valueAsText == t.MODE_COMMON and not p[tool.FIELDS].enabled
    p[tool.MODE].value = t.MODE_MANUAL
    tool.updateParameters(p)
    assert p[tool.FIELDS].enabled
    p[tool.TRACTS].value = c["2026"]
    p[tool.POINTS].value = c["points"]
    tool.updateMessages(p)
    assert p[tool.FIELDS].hasError() and "Pick at least one field" in p[tool.FIELDS].message
    p[tool.MODE].value = t.MODE_COMMON
    tool.updateMessages(p)
    assert p[tool.MODE].hasWarning(), p[tool.MODE].message
    assert "StateName (joined as StateName_1)" in p[tool.MODE].message, p[tool.MODE].message


# ---- in ArcGIS Pro, on a real package -------------------------------------------------------------------------

@test("package")
def tools_on_real_tracts(t, c):
    """Each --package feature class: extract a set, then enrich points placed inside known tracts."""
    import arcpy
    for i, tracts in enumerate(c["packages"]):
        fields = t.read_fields(tracts)
        columns = t.numbered_columns(fields)
        total = int(arcpy.management.GetCount(tracts)[0])
        out = c["gdb"] + rf"\package_{i}_extract"
        if t.resolve_set(t.COLUMN_SETS["FFIEC web layer columns"], columns)[2] is None:
            arcpy.ffiec.extract_ffiec_columns(ffiecLayer=tracts, columnSet="FFIEC web layer columns", outFC=out)
            assert numbered(field_names(out)) == sorted(t.WEB_LAYER), (tracts, numbered(field_names(out)))
            assert int(arcpy.management.GetCount(out)[0]) == total, tracts
            note = "web layer set extracted"
        else:
            said = stopped(arcpy.ffiec.extract_ffiec_columns, ffiecLayer=tracts,
                           columnSet="FFIEC web layer columns", outFC=out)
            assert "doesn't fit this layer" in said, said
            note = "sets refused, as they should be for this numbering"

        points = arcpy.management.CreateFeatureclass(c["gdb"], f"package_{i}_points", "POINT",
                                                     spatial_reference=arcpy.Describe(tracts).spatialReference)[0]
        arcpy.management.AddField(points, "source_tract", "TEXT", field_length=20)
        placed = 0
        with arcpy.da.SearchCursor(tracts, ["SHAPE@", "unified_fips"]) as rows, \
                arcpy.da.InsertCursor(points, ["SHAPE@XY", "source_tract"]) as add:
            for shape, fips in rows:
                if placed >= 300:
                    break
                if shape is None:
                    continue
                inside = shape.labelPoint
                add.insertRow([(inside.X, inside.Y), fips])
                placed += 1
        enriched = c["gdb"] + rf"\package_{i}_enriched"
        result = arcpy.ffiec.enrich_portfolio(portfolioLayer=points, tractsLayer=tracts, resultLayer=enriched)
        assert (result.getOutput(1), result.getOutput(2)) == (str(placed), "0"), (tracts, result.getMessages())
        with arcpy.da.SearchCursor(enriched, ["source_tract", "unified_fips", "income_level_category"]) as rows:
            wrong = [row for row in rows if row[0] != row[1]]
        assert not wrong, (tracts, wrong[:3])
        c["notes"].append(f"{tracts}: {len(columns)} FFIEC columns, {total:,} tracts; {note}; "
                          f"{placed} points each got its own tract's fields")


# ---- running ---------------------------------------------------------------------------------------------------

def load_toolbox():
    loader = importlib.machinery.SourceFileLoader("ffiec_tools_under_test", str(PYT))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def main():
    packages = sys.argv[sys.argv.index("--package") + 1:] if "--package" in sys.argv else []
    try:
        import arcpy
        without_pro = None
    except Exception as error:      # not ArcGIS Pro's Python, or Pro has no license in this session
        without_pro = f"{type(error).__name__}: {error}"
        sys.modules["arcpy"] = types.ModuleType("arcpy")    # the decisions never call it
    toolbox = load_toolbox()
    context = {"notes": [], "packages": packages}
    groups = ["decisions"] if without_pro else ["decisions", "pro"] + (["package"] if packages else [])
    folder, sidecars = None, set(ROOT.glob("*.pyt.xml"))
    if not without_pro:
        folder = Path(tempfile.mkdtemp(prefix="ffiec_tools_test_"))
        context.update(build_data(folder))
        arcpy.ImportToolbox(str(PYT))
    failed = 0
    try:
        for group in groups:
            for check in TESTS[group]:
                try:
                    check(toolbox, context)
                    print(f"ok    {group:<9} {check.__name__}")
                except Exception:
                    failed += 1
                    print(f"FAIL  {group:<9} {check.__name__}\n{traceback.format_exc()}")
    finally:
        if folder:
            try:
                arcpy.management.Delete(context["gdb"])
            except Exception:
                pass
            shutil.rmtree(folder, ignore_errors=True)
            # ImportToolbox writes these beside the toolbox; any that were there before are left alone
            for made in set(ROOT.glob("*.pyt.xml")) - sidecars:
                made.unlink()
    for note in context["notes"]:
        print("note:", note)
    ran = sum(len(TESTS[group]) for group in groups)
    print(f"{ran - failed} of {ran} checks passed")
    if without_pro:
        print(f"NOT RUN: the {len(TESTS['pro'])} checks that run the tools in ArcGIS Pro ({without_pro}).")
    elif not packages:
        print("NOT RUN: the check on a real package (give its tracts feature class after --package).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
