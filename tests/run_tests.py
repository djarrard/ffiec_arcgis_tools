r"""Checks for FFIEC Tools.pyt.

With ArcGIS Pro's Python, it checks the decisions the tools make, then runs the tools on small made-up data:

    "C:\Program Files\ArcGIS\Pro\bin\Python\Scripts\propy.bat" tests\run_tests.py

Add --package to also run the tools on a real package's tracts (do this for each new year's package). Give two
or more years' tracts, and each year is also compared with the next:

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
    for name, numberings in list(t.COLUMN_SETS.items()) + [("common", t.COMMON_SET), ("compare", t.COMPARE_SET)]:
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


def tract_row(n, income=3, flag=None, year="2025", msa="33860", percent=100.0, state="Alabama"):
    """One tract as the comparison reads it from a layer."""
    return (f"01001{n:06d}", year, msa, percent, income, flag, state)


@test("decisions")
def comparison_reads_the_same_things_every_year(t, c):
    for year in YEARS_2020 + YEARS_2022:
        plan = t.plan_compare_layer(fields_for(year))
        assert plan["errors"] == [], (year, plan["errors"])
        income, flag = ("ffiec_1205", "ffiec_1212") if year in YEARS_2020 else ("ffiec_15", "ffiec_22")
        assert plan["read"] == {"id": "unified_fips", "year": "ffiec_1", "msa": "ffiec_2", "percent": "ffiec_13",
                                "income": income, "flag": flag}, (year, plan["read"])
        assert plan["places"] == {name: name for name in ("StateName", "CountyName", "MSAName")}, plan["places"]
    assert all(n in t.COMPARE_ROLES for numbers, _ in t.COMPARE_SET for n in numbers)
    assert all(kind in ("TEXT", "DOUBLE") for _, kind, _, _ in t.CHANGE_FIELDS)
    # a shapefile cuts field names to 10 characters: each output's names must still differ
    places = [t.TRACT_ID] + t.PLACE_FIELDS
    for names in (places + ["year_earlier", "year_later"] + [name for name, _, _, _ in t.CHANGE_FIELDS],
                  places + ["only_in", "year", "income_level", "distressed"]):
        assert len({name[:10].lower() for name in names}) == len(names), names


@test("decisions")
def comparison_says_what_a_layer_lacks(t, c):
    def said(fields, hidden=0):
        return " ".join(t.plan_compare_layer(fields, hidden)["errors"])
    assert "no columns named ffiec_" in said([("OBJECTID", "OBJECTID", "OID"), ("NAME", "Name", "String")])
    assert "22 (the distressed or underserved flag)" in said(fields_for("2026", numbers=[1, 2, 13, 15]))
    assert "1,200 of this layer's fields are turned off" in said(fields_for("2026", numbers=[1, 2, 13, 15]), 1200)
    assert "1212 (the distressed or underserved flag)" in said(fields_for("2021", numbers=[1, 2, 13, 1205]))
    assert "can't be confirmed" in said(fields_for("2026", described=False))
    assert "no unified_fips field" in said([f for f in fields_for("2026") if f[0] != "unified_fips"])
    as_number = [(name, alias, "Double" if name == "unified_fips" else kind)
                 for name, alias, kind in fields_for("2026")]
    assert "leading zero" in said(as_number)
    for numbers in (t.WEB_LAYER, t.INCOME):     # what either of those extracts keeps is enough to compare
        assert said(fields_for("2026", numbers=numbers)) == "", numbers
    assert said(fields_for("2026"), hidden=5) == ""      # fields turned off that the comparison doesn't read


@test("decisions")
def values_as_each_year_stores_them(t, c):
    levels = ((1, "Low"), (2, "Moderate"), (3, "Middle"), (4, "Upper"), (0, "Not available"), (None, "Not available"),
              ("", "Not available"), (" 3 ", "Middle"), (3.0, "Middle"), ("3.0", "Middle"), (5, None), (-1, None),
              (2.5, None), ("Middle", None), (float("nan"), None), (float("inf"), None))
    for value, level in levels:
        assert t.income_level(value) == level, value
    flags = (("X", "Yes"), ("x", "Yes"), ("1", "Yes"), (1, "Yes"), (1.0, "Yes"), (None, "No"), ("", "No"), (" ", "No"),
             ("0", "No"), (0, "No"), ("?", None), (2, None), ("Distressed", None))
    for value, flag in flags:
        assert t.flag_value(value) == flag, value


@test("decisions")
def comparison_finds_what_changed(t, c):
    """2023 marks the flag with X or a blank and 2024 with 1 or 0. The same designation, stored the other way,
    must not count as a change; nor must a tract with no income level in either year."""
    same = range(10, 60)
    earlier = [tract_row(n, 3, None, "2023") for n in same] + [
        tract_row(1, 2, "X", "2023"),                               # the same in both: moderate, flagged
        tract_row(2, 2, None, "2023", msa="11111", percent=79.5),   # moderate to middle; its MSA/MD code changes
        tract_row(3, 3, " ", "2023"),                               # middle to moderate, and newly flagged
        tract_row(4, 4, "X", "2023"),                               # no longer flagged
        tract_row(5, 0, None, "2023"),                              # no level in either year: code 0, then no code
        tract_row(6, 1, None, "2023"),                              # low to moderate: low or moderate both years
        tract_row(7, 3, None, "2023", state="Connecticut")]         # in 2023 only
    later = [tract_row(n, 3, "0", "2024") for n in same] + [
        tract_row(1, 2, "1", "2024"), tract_row(2, 3, "0", "2024", msa="22222", percent=81.0),
        tract_row(3, 2, "1", "2024"), tract_row(4, 4, "0", "2024"), tract_row(5, None, "0", "2024"),
        tract_row(6, 2, "0", "2024"), tract_row(8, 3, "0", "2024", state="Connecticut"),
        tract_row(9, 3, "0", "2024", state="Connecticut")]
    result = t.compare_tracts(earlier, later)
    assert result["errors"] == [] and result["years"] == ("2023", "2024"), result["errors"]
    assert result["tracts"] == (57, 58) and result["shared"] == 56, (result["tracts"], result["shared"])
    changed = {int(change["tract"][5:]): change for change in result["changed"]}
    assert sorted(changed) == [2, 3, 4, 6], sorted(changed)
    assert [change["tract"] for change in result["changed"]] == sorted(change["tract"] for change in result["changed"])
    two, three, four, six = (changed[n] for n in (2, 3, 4, 6))
    assert (two["income_earlier"], two["income_later"], two["income_change"]) == ("Moderate", "Middle",
                                                                                  "Moderate to Middle"), two
    assert two["lmi_change"] == "No longer low or moderate income" and two["distress_change"] == "No change", two
    assert (two["msa_earlier"], two["msa_later"], two["pct_earlier"], two["pct_later"]) == (
        "11111", "22222", 79.5, 81.0), two
    assert three["lmi_change"] == "Became low or moderate income", three
    assert (three["distress_earlier"], three["distress_later"]) == ("No", "Yes"), three
    assert three["distress_change"] == "Became distressed or underserved", three
    assert four["income_change"] == "No change" and four["lmi_change"] == "No change", four
    assert four["distress_change"] == "No longer distressed or underserved", four
    assert six["income_change"] == "Low to Moderate" and six["lmi_change"] == "No change", six
    assert result["counts"] == {"changed": 4, "income": 3, "flag": 2, "both": 1, "became_lmi": 1, "left_lmi": 1,
                                "became_flagged": 1, "left_flagged": 1, "income_with_msa": 1}, result["counts"]
    assert [tract["tract"] for tract in result["only_earlier"]] == ["01001000007"]
    assert [tract["tract"] for tract in result["only_later"]] == ["01001000008", "01001000009"]
    warned = " ".join(result["warnings"])
    assert "1 tract only in the earlier layer (Connecticut 1)" in warned, warned
    assert "2 tracts only in the later layer (Connecticut 2)" in warned, warned
    lines = " ".join(t.compare_summary(result))
    for words in ("2023 data, 57 tracts", "2024 data, 58 tracts", "In both: 56", "4 tracts changed",
                  "Income level: 3. 1 became low or moderate income and 1 no longer are",
                  "The MSA/MD code changed too for 1 of those 3",
                  "Distressed or underserved: 2. 1 became distressed or underserved and 1 no longer are",
                  "Both changed for 1 of them"):
        assert words in lines, (words, lines)


@test("decisions")
def comparison_refuses_what_would_mislead(t, c):
    def rows(year, numbers=range(1, 41)):
        return [tract_row(n, year=year) for n in numbers]

    def said(earlier, later):
        return " ".join(t.compare_tracts(earlier, later)["errors"])
    across = said(rows("2021"), rows("2022"))
    assert "2021 data is drawn on 2010 census tracts" in across and "2022 data on 2020 census tracts" in across, across
    assert "2010 census tracts" in said(rows("2020"), rows("2026"))
    assert said(rows("2020"), rows("2021")) == "" and said(rows("2022"), rows("2026")) == ""
    assert "Swap them" in said(rows("2026"), rows("2025"))
    apart = said(rows("2025", range(1, 41)), rows("2026", range(11, 51)))       # each lacks a quarter of the other
    assert "Only 30 tracts are in both layers: 75% of the earlier layer's 40" in apart, apart
    assert "different census tracts or cover different areas" in apart, apart
    assert "No tract ID is in both layers" in said(rows("2025", range(1, 5)), rows("2026", range(5, 9)))
    assert "more than once (01001000001)" in said(rows("2025") + [tract_row(1, year="2025")], rows("2026"))
    assert "1 tract with no tract ID" in said(rows("2025") + [(None,) + tract_row(1)[1:]], rows("2026"))
    assert "more than one year's data (2024, 2025)" in said(rows("2025") + [tract_row(99, year="2024")], rows("2026"))
    codes = said(rows("2025"), rows("2026") + [tract_row(n, income=7, year="2026") for n in (98, 99)])
    assert "The later layer has income level values that aren't FFIEC's codes 0 to 4 ('7') in 2 tracts" in codes, codes
    marks = said(rows("2025") + [tract_row(99, flag="?")], rows("2026"))
    assert "The earlier layer has distressed or underserved values that are neither yes" in marks and "('?')" in marks
    assert "The earlier layer has no tracts to compare" in said([], rows("2026"))
    assert "The earlier layer has no collection year" in said(rows(None), rows("2026"))
    assert "'soon', which isn't a year" in said(rows("2025"), rows("soon"))


@test("decisions")
def comparing_one_area_or_one_year_twice(t, c):
    """A layer of one area against a whole year: nothing is wrong with the tracts they share."""
    earlier = [tract_row(n, 2, year="2025") for n in range(1, 11)]
    later = [tract_row(n, 3 if n == 1 else 2, year="2026", state="Alabama" if n <= 10 else "Texas")
             for n in range(1, 201)]
    result = t.compare_tracts(earlier, later)
    assert result["errors"] == [] and result["counts"]["changed"] == 1, result
    assert len(result["only_later"]) == 190 and result["only_earlier"] == []
    assert "190 tracts only in the later layer (Texas 190)" in " ".join(result["warnings"]), result["warnings"]
    same = t.compare_tracts(earlier, list(earlier))
    assert same["errors"] == [] and same["changed"] == [] and same["counts"]["changed"] == 0
    assert "Both layers hold 2025 data" in " ".join(same["warnings"]), same["warnings"]
    assert "No tract's income level or distressed or underserved flag differs" in " ".join(t.compare_summary(same))
    unnamed = t.compare_tracts([tract_row(n, state=None) for n in range(1, 41)],
                               [tract_row(n, year="2026", state=None) for n in range(1, 42)])
    assert "1 tract only in the later layer (state 01 1)" in " ".join(unnamed["warnings"]), unnamed["warnings"]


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
    data.update(build_comparison(gdb, mercator))
    return data


# The made-up comparison layers, by square: (income code, flag) in the earlier year and in the later one.
# Squares 1 and 25 are in one year only. Every other square is middle income and not flagged in both.
COMPARED = {2: ((2, None), (3, "0")),       # moderate to middle; its MSA/MD code changes too
            3: ((3, " "), (2, "1")),        # middle to moderate, and newly flagged
            4: ((4, "X"), (4, "0")),        # no longer flagged
            5: ((0, None), (None, "0")),    # no level in either year: code 0, then no code at all
            6: ((1, None), (2, "0"))}       # low to moderate


def build_comparison(gdb, reference):
    """Two years of one 5 by 5 block of tracts, stored as the 2023 and 2024 packages store them: the flag is X or
    blank in the earlier year, 1 or 0 in the later. And the earlier year once more, in the 2021 numbering."""
    import arcpy
    made = {}
    places = ["unified_fips", "StateName", "CountyName", "MSAName"]
    for name, year, squares, numbers in (("compare_2023", "2023", range(1, 25), (1, 2, 13, 15, 22)),
                                         ("compare_2024", "2024", range(2, 26), (1, 2, 13, 15, 22)),
                                         ("compare_2021", "2021", range(1, 25), (1, 2, 13, 1205, 1212))):
        fc = arcpy.management.CreateFeatureclass(gdb, name, "POLYGON", spatial_reference=reference)[0]
        kinds = dict(zip(numbers, ("TEXT", "TEXT", "DOUBLE", "LONG", "TEXT")))
        arcpy.management.AddFields(
            fc, [[f"ffiec_{n}", kinds[n], DESCRIPTIONS[year][str(n)][:255]] for n in numbers]
            + [[place, "TEXT", place, 40] for place in places])
        later = year == "2024"
        with arcpy.da.InsertCursor(fc, ["SHAPE@"] + [f"ffiec_{n}" for n in numbers] + places) as rows:
            for i in squares:
                x, y = 1000 * ((i - 1) % 5), 1000 * ((i - 1) // 5)
                corners = [(x, y), (x, y + 1000), (x + 1000, y + 1000), (x + 1000, y), (x, y)]
                shape = arcpy.Polygon(arcpy.Array([arcpy.Point(*corner) for corner in corners]), reference)
                income, flag = COMPARED.get(i, ((3, None), (3, "0")))[later]
                percent = None if later and i == 4 else 50.0 + i + later       # square 4 has none in the later year
                rows.insertRow([shape, year, "22222" if later and i == 2 else "11111", percent, income, flag,
                                f"010010000{i:02d}", "Georgia" if i == 25 else "Alabama", f"County {year}",
                                f"Metro {year}"])
        made[name] = fc
    return made


@test("pro")
def toolbox_loads_with_its_parameters(t, c):
    import arcpy
    assert sorted(arcpy.ListTools("*_ffiec")) == ["compare_designations_ffiec", "enrich_portfolio_ffiec",
                                                  "extract_ffiec_columns_ffiec"]
    seen = {tool: [(p.name, p.datatype, p.parameterType, p.direction) for p in arcpy.GetParameterInfo(tool)]
            for tool in arcpy.ListTools("*_ffiec")}
    names = [p[0] for p in seen["extract_ffiec_columns_ffiec"]]
    assert names == ["ffiecLayer", "columnSet", "columns", "ffiecFields", "outFC"], names
    assert [p[0] for p in seen["enrich_portfolio_ffiec"]] == ["portfolioLayer", "tractsLayer", "fieldSelectMode",
                                                               "manualSelect", "resultLayer", "matchedCount",
                                                               "unmatchedCount"]
    assert seen["extract_ffiec_columns_ffiec"][4][1:] == ("Feature Class", "Required", "Output"), seen
    assert seen["enrich_portfolio_ffiec"][4][1:] == ("Feature Class", "Required", "Output"), seen
    compare = seen["compare_designations_ffiec"]
    assert [p[0] for p in compare] == ["earlierLayer", "laterLayer", "changedTracts", "unmatchedTracts",
                                       "changedCount", "incomeChangedCount", "flagChangedCount",
                                       "onlyEarlierCount", "onlyLaterCount"], compare
    assert compare[2][1:] == ("Feature Class", "Required", "Output"), compare
    assert compare[3][1:] == ("Feature Class", "Optional", "Output"), compare
    assert all(p[1:] == ("Long", "Derived", "Output") for p in compare[4:]), compare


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


@test("pro")
def compare_two_years(t, c):
    import arcpy
    out, lone = c["gdb"] + r"\changed", c["gdb"] + r"\in_one_year"
    result = arcpy.ffiec.compare_designations(earlierLayer=c["compare_2023"], laterLayer=c["compare_2024"],
                                              changedTracts=out, unmatchedTracts=lone)
    assert [result.getOutput(i) for i in range(2, 7)] == ["4", "3", "2", "1", "1"], result.getMessages()
    aliases = {f.name: f.aliasName for f in arcpy.ListFields(out)}
    assert aliases["income_earlier"] == "Income level 2023", aliases
    assert aliases["distress_later"] == "Distressed or underserved 2024", aliases
    names = (["unified_fips", "StateName", "CountyName", "MSAName", "year_earlier", "year_later"]
             + [name for name, _, _, _ in t.CHANGE_FIELDS])
    assert [name for name in field_names(out) if name in names] == names, field_names(out)
    with arcpy.da.SearchCursor(out, names + ["SHAPE@XY", "SHAPE@AREA"]) as rows:
        got = {row[0]: row[1:] for row in rows}
    alabama = ("Alabama", "County 2024", "Metro 2024", "2023", "2024")      # the later year's names
    want = {
        "01001000002": alabama + ("Moderate", "Middle", "Moderate to Middle", "No longer low or moderate income",
                                  "No", "No", "No change", 52.0, 53.0, "11111", "22222"),
        "01001000003": alabama + ("Middle", "Moderate", "Middle to Moderate", "Became low or moderate income",
                                  "No", "Yes", "Became distressed or underserved", 53.0, 54.0, "11111", "11111"),
        "01001000004": alabama + ("Upper", "Upper", "No change", "No change",
                                  "Yes", "No", "No longer distressed or underserved", 54.0, None, "11111", "11111"),
        "01001000006": alabama + ("Low", "Moderate", "Low to Moderate", "No change",
                                  "No", "No", "No change", 56.0, 57.0, "11111", "11111")}
    assert {tract: values[:-2] for tract, values in got.items()} == want, got
    for tract, values in got.items():           # each tract has its own square
        i = int(tract[-2:])
        (x, y), area = values[-2:]
        middle = (1000 * ((i - 1) % 5) + 500, 1000 * ((i - 1) // 5) + 500)
        assert abs(x - middle[0]) < 0.01 and abs(y - middle[1]) < 0.01 and abs(area - 1e6) < 1, (tract, values[-2:])

    with arcpy.da.SearchCursor(lone, ["unified_fips", "only_in", "year", "StateName", "CountyName", "MSAName",
                                      "income_level", "distressed", "SHAPE@XY"]) as rows:
        alone = {row[0]: row[1:] for row in rows}
    assert sorted(alone) == ["01001000001", "01001000025"], sorted(alone)
    assert alone["01001000001"][:7] == ("Earlier layer", "2023", "Alabama", "County 2023", "Metro 2023", "Middle", "No")
    assert alone["01001000025"][:7] == ("Later layer", "2024", "Georgia", "County 2024", "Metro 2024", "Middle", "No")
    assert [round(v) for v in alone["01001000001"][7]] == [500, 500], alone["01001000001"]
    assert [round(v) for v in alone["01001000025"][7]] == [4500, 4500], alone["01001000025"]
    said = result.getMessages()
    for words in ("2023 data, 24 tracts", "2024 data, 24 tracts", "In both: 23", "4 tracts changed",
                  "The MSA/MD code changed too for 1 of those 3", "4 tracts written", "with the 2024 layer's shapes",
                  "2 tracts in only one year written"):
        assert words in said, (words, said)
    warned = result.getMessages(1)
    assert "1 tract only in the earlier layer (Alabama 1) and 1 tract only in the later layer (Georgia 1)" in warned
    assert "empty number" not in warned, warned         # a geodatabase keeps tract 4's missing percent empty


@test("pro")
def compare_selected_tracts_into_a_shapefile(t, c):
    """A selection on both layers limits the comparison to it. A shapefile shortens the field names, and the
    values must still land in the right fields."""
    import arcpy
    layers = []
    for year in ("2023", "2024"):
        layer = arcpy.management.MakeFeatureLayer(c[f"compare_{year}"], f"ffiec_test_compare_{year}")[0]
        arcpy.management.SelectLayerByAttribute(
            layer, "NEW_SELECTION", "unified_fips IN ('01001000003', '01001000004', '01001000007')")
        layers.append(layer)
    out = str(Path(c["gdb"]).parent / "changed.shp")
    result = arcpy.ffiec.compare_designations(earlierLayer=layers[0], laterLayer=layers[1], changedTracts=out)
    assert [result.getOutput(i) for i in range(2, 7)] == ["2", "1", "2", "0", "0"], result.getMessages()
    said = result.getMessages()
    assert "In both: 3" in said and "name an output for them" not in said, said
    names = field_names(out)
    start = names.index("unified_fi")
    assert names[start:] == [name[:10] for name in ["unified_fips", "StateName", "CountyName", "MSAName",
                                                    "year_earlier", "year_later"]
                             + [name for name, _, _, _ in t.CHANGE_FIELDS]], names
    with arcpy.da.SearchCursor(out, names[start:]) as rows:
        got = {row[0]: row[1:] for row in rows}
    assert got == {
        "01001000003": ("Alabama", "County 2024", "Metro 2024", "2023", "2024", "Middle", "Moderate",
                        "Middle to Moderate", "Became low or moderate income", "No", "Yes",
                        "Became distressed or underserved", 53.0, 54.0, "11111", "11111"),
        "01001000004": ("Alabama", "County 2024", "Metro 2024", "2023", "2024", "Upper", "Upper", "No change",
                        "No change", "Yes", "No", "No longer distressed or underserved", 54.0, 0.0, "11111",
                        "11111")}, got
    # tract 4 has no income percent in the later year, and a shapefile has no way to leave a number empty
    warned = result.getMessages(1)
    assert "can't hold an empty number, so 1 tract with no income percent in one of the years has 0" in warned, warned
    for layer in layers:
        arcpy.management.Delete(layer)
    # without the second output, the tracts in one year only are counted and the tool says how to get them
    result = arcpy.ffiec.compare_designations(earlierLayer=c["compare_2023"], laterLayer=c["compare_2024"],
                                              changedTracts=c["gdb"] + r"\changed_alone")
    assert [result.getOutput(i) for i in range(4, 7)] == ["2", "1", "1"], result.getMessages()
    assert "name an output for them" in result.getMessages(), result.getMessages()


@test("pro")
def compare_stops_when_it_would_mislead(t, c):
    import arcpy
    compare, out = arcpy.ffiec.compare_designations, c["gdb"] + r"\changed_refused"
    said = stopped(compare, earlierLayer=c["compare_2021"], laterLayer=c["compare_2024"], changedTracts=out)
    assert "2021 data is drawn on 2010 census tracts" in said and "2024 data on 2020 census tracts" in said, said
    said = stopped(compare, earlierLayer=c["compare_2024"], laterLayer=c["compare_2023"], changedTracts=out)
    assert "Swap them" in said, said
    # the made-up 2026 tracts hold numbers where FFIEC's codes and flags would be
    said = stopped(compare, earlierLayer=c["compare_2024"], laterLayer=c["2026"], changedTracts=out)
    assert "The later layer has income level values that aren't FFIEC's codes 0 to 4" in said, said
    assert "neither yes (X or 1) nor no (blank or 0)" in said, said
    said = stopped(compare, earlierLayer=c["compare_2023"], laterLayer=c["compare_2024"], changedTracts=out,
                   unmatchedTracts=out)
    assert "different names" in said, said
    assert not arcpy.Exists(out)
    # one year against itself, in the 2021 numbering: allowed, said plainly, and nothing differs
    result = compare(earlierLayer=c["compare_2021"], laterLayer=c["compare_2021"], changedTracts=out)
    assert [result.getOutput(i) for i in range(2, 7)] == ["0", "0", "0", "0", "0"], result.getMessages()
    assert "Both layers hold 2021 data" in result.getMessages(1), result.getMessages(1)
    assert "No tract's income level or distressed or underserved flag differs" in result.getMessages()
    assert int(arcpy.management.GetCount(out)[0]) == 0
    aliases = {f.name: f.aliasName for f in arcpy.ListFields(out)}
    assert aliases["income_earlier"] == "Income level 2021, earlier layer", aliases["income_earlier"]


@test("pro")
def compare_dialog_messages(t, c):
    """What the comparison's dialog shows before the tool is run."""
    tool = t.compare_designations()
    p = tool.getParameterInfo()
    tool.updateParameters(p)
    tool.updateMessages(p)                                    # nothing chosen yet: nothing to complain about
    assert not any(x.hasError() for x in p)
    p[tool.EARLIER].value = c["compare_2021"]
    p[tool.LATER].value = c["compare_2024"]
    tool.updateMessages(p)
    assert p[tool.LATER].hasError() and "2010 census tracts" in p[tool.LATER].message, p[tool.LATER].message
    assert not p[tool.EARLIER].hasError()
    p = tool.getParameterInfo()
    p[tool.EARLIER].value = c["2026"]
    p[tool.LATER].value = c["points"]
    tool.updateMessages(p)
    assert p[tool.LATER].hasError() and "no columns named ffiec_" in p[tool.LATER].message, p[tool.LATER].message
    assert not p[tool.EARLIER].hasError(), p[tool.EARLIER].message
    p = tool.getParameterInfo()
    p[tool.EARLIER].value = c["compare_2023"]
    p[tool.LATER].value = c["compare_2023"]
    p[tool.OUT].value = c["gdb"] + r"\same_name"
    p[tool.ONLY].value = c["gdb"] + r"\SAME_NAME"
    tool.updateMessages(p)
    assert p[tool.LATER].hasWarning() and "Both layers hold 2023 data" in p[tool.LATER].message, p[tool.LATER].message
    assert p[tool.ONLY].hasError() and "different names" in p[tool.ONLY].message, p[tool.ONLY].message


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


def designations_in(tracts):
    """A real package's year and its designations by tract, read the plain way: the test's own reading, to hold
    the tool's against. {tract ID: (income level code, with 0 for none; whether the tract is flagged)}."""
    import arcpy
    income, flag = ("ffiec_1205", "ffiec_1212") if "ffiec_1247" in field_names(tracts) else ("ffiec_15", "ffiec_22")
    found, years = {}, set()
    with arcpy.da.SearchCursor(tracts, ["unified_fips", "ffiec_1", income, flag]) as rows:
        for fips, year, code, mark in rows:
            years.add(str(year).strip())
            found[fips] = (code or 0, str(mark or "").strip() in ("X", "1"))
    assert len(years) == 1, (tracts, years)
    return years.pop(), found


@test("package")
def comparison_on_real_tracts(t, c):
    """With two or more --package feature classes: each year compared with the next."""
    import arcpy
    if len(c["packages"]) < 2:
        c["notes"].append("the comparison was NOT run on real tracts: give two years' tracts after --package")
        return
    held = sorted((designations_in(tracts) + (tracts,) for tracts in c["packages"]), key=lambda x: x[0])
    for i, ((first, a, earlier), (second, b, later)) in enumerate(zip(held, held[1:])):
        out, lone = c["gdb"] + rf"\package_{i}_changed", c["gdb"] + rf"\package_{i}_one_year"
        arguments = dict(earlierLayer=earlier, laterLayer=later, changedTracts=out, unmatchedTracts=lone)
        if int(first) < 2022 <= int(second):
            said = stopped(arcpy.ffiec.compare_designations, **arguments)
            assert "2010 census tracts" in said and not arcpy.Exists(out), said
            c["notes"].append(f"{first} with {second}: refused, as it should be across the change of census tracts")
            continue
        result = arcpy.ffiec.compare_designations(**arguments)
        shared = set(a) & set(b)
        income = {fips for fips in shared if a[fips][0] != b[fips][0]}
        flag = {fips for fips in shared if a[fips][1] != b[fips][1]}
        want = [len(income | flag), len(income), len(flag), len(set(a) - shared), len(set(b) - shared)]
        got = [int(result.getOutput(n)) for n in range(2, 7)]
        assert got == want, (first, second, got, want, result.getMessages())
        with arcpy.da.SearchCursor(out, ["unified_fips", "income_later", "distress_later"]) as rows:
            written = {fips: (level, flagged) for fips, level, flagged in rows}
        assert set(written) == income | flag, (first, second, len(written))
        assert all((flagged == "Yes") == b[fips][1] for fips, (level, flagged) in written.items()), (first, second)
        # the package's own income level field must say what the tool read from the FFIEC column
        levels = ("Low", "Moderate", "Middle", "Upper")
        with arcpy.da.SearchCursor(later, ["unified_fips", "income_level_category"]) as rows:
            differ = [(fips, category, written[fips][0]) for fips, category in rows if fips in written
                      and (category if category in levels else "Not available") != written[fips][0]]
        assert not differ, (first, second, differ[:5])
        assert int(arcpy.management.GetCount(lone)[0]) == want[3] + want[4], (first, second)
        c["notes"].append(f"{first} with {second}: {want[0]:,} tracts changed ({want[1]:,} by income level, "
                          f"{want[2]:,} by the flag), {want[3]:,} only in {first}, {want[4]:,} only in {second}; "
                          "as a plain reading of the two years has it")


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
        print("NOT RUN: the checks on real packages (give their tracts feature classes after --package).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
