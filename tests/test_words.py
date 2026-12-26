"""Every number in the README, the METHOD and the page equals results/metrics.json."""

import json
import re
import shlex
from pathlib import Path

import pandas as pd
import pytest

from road_collision_risk import cli, tables, tool
from road_collision_risk.cli import num
from road_collision_risk.model import FEWER, MORE, THIN, blend, verdict

ROOT = Path(__file__).resolve().parents[1]
M = json.loads((ROOT / "results/metrics.json").read_text())
D, C, T, U, W, F = M["data"], M["choice"], M["test"], M["tool"], M["whole_roads"], M["formula"]
V, SCORE, TOP = T["verdicts"], T["scores"], "top_5pct_of_length_holds"
PARTS = {"main roads (motorway, A)": "Motorways and A roads", "B roads": "B roads", "minor roads in towns": "Minor roads in built-up areas", "minor roads in the country": "Minor roads in the country", "roundabouts": "Roundabouts", "slip roads": "Slip roads"}


def pct(x, d=0):
    return f"{100 * x:.{d}f}%"


def table(head, body):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(r) + " |" for r in body)])


def ranks():
    names = {"past_record": "The police record alone", "plain_blend": "Plain blend: average for the kind of road", "formula_blend": "**This tool: blend with the formula**", "trees_blend": "Machine learning, blended"}
    err = lambda k: f"{SCORE[k]['deviance_a_thousand']:.0f}" if SCORE[k]["deviance_a_thousand"] else "cannot be scored"  # noqa: E731
    return table(["Method", "Error (lower is better)", "Later collisions on its top 5% of road length"], [[n, err(k), pct(SCORE[k][TOP], 1)] for k, n in names.items()])


def kinds():
    g = lambda x: x["compared"]["formula_against_plain"]  # noqa: E731
    return table(["Kind of road", "Stretches tested", "Called more", "Later, against expected", "Too thin to judge", "Wider next-count range held", "Gain over the plain blend"],
                 [[n, f"{T['parts'][k]['stretches']:,}", f"{T['parts'][k]['verdicts'][MORE]['stretches']:,}", f"{T['parts'][k]['verdicts'][MORE]['later_against_expected']:.1f} times", pct(T["parts"][k]["verdicts"][THIN]["share"]), pct(T["parts"][k]["range_held"]), pct(g(T["parts"][k])["by"], 1)] for k, n in PARTS.items()])


def groups():
    rows = {MORE: "More than expected", THIN: "Too thin to judge", FEWER: "Fewer than expected"}
    return table(["Verdict from 2021 to 2023", "Stretches", "Recorded then, a year", "Expected, a year", "Recorded in 2024 and 2025, a year"], [[n, f"{V[k]['stretches']:,}", f"{V[k]['past'] / 3:,.0f}", f"{V[k]['expected_past'] / 3:,.0f}", f"{V[k]['later'] / 2:,.0f}"] for k, n in rows.items()])


def readings():
    say = {**T["readings"], **T["other_years"]}
    first = {k: f"Formula, {k}" for k in T["readings"]} | {k: f"All readings, other years: {k}" for k in T["other_years"]}
    row = lambda n, g: [n, pct(g["by"], 1), f"{pct(g['range_95pct'][0], 1)} to {pct(g['range_95pct'][1], 1)}"]  # noqa: E731
    return table(["Compared with the plain blend", "Error lower by", "95% range"], [row("**Formula, all readings (the tool)**", T["compared"]["formula_against_plain"]), *(row(first[k], g) for k, g in say.items())])


def moves():
    roads = list(next(iter(F.values())))
    return table(["If a road had", *(r[0].upper() + r[1:] for r in roads)], [[k, *(f"{100 * (v[r] - 1):+.0f}%" if r in v else "not known" for r in roads)] for k, v in F.items()])


def whole():
    rows = {"as_used": "As the tool does it", "as_if_independent": "As if stretches had nothing in common", "as_if_one": "As if all stretches shared one luck"}
    return table(["Whole roads", "Wider next-count range held", "The same where one or more expected", "Called more", "Later, against expected"], [[n, pct(W[k]["range_held"]), pct(W[k]["range_held_where_one_or_more_expected"]), f"{W[k][MORE]['roads']:,}", f"{W[k][MORE]['later_against_expected']:.1f} times"] for k, n in rows.items()])


TABLES = {"ranks": (ranks, "README.md"), "kinds": (kinds, "README.md"), "groups": (groups, "docs/METHOD.md"), "readings": (readings, "docs/METHOD.md"), "moves": (moves, "docs/METHOD.md"), "whole": (whole, "docs/METHOD.md")}


def text(name):
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("k", TABLES)
def test_the_tables(k):
    f, name = TABLES[k]
    assert f() in text(name), "\n" + f()


def same(words, name):
    flat = " ".join(text(name).split())
    missing = [w for w in words if w not in flat]
    assert not missing, missing


BY = {k: g["by"] for k, g in T["compared"].items()}
PART = lambda k: T["parts"][k]  # noqa: E731
SHOWN = T["shown_range_where_five_or_more_recorded"]


@pytest.mark.parametrize("name", ["README.md", "docs/METHOD.md", "docs/index.html"])
def test_the_80_percent_never_stands_beside_the_range_that_is_shown(name):
    """What held 80% of later counts is a wider range, for the next count. The range in the answers is for the long-run number."""
    words = re.sub(r"<script.*?</script>", " ", text(name), flags=re.S)
    parts = [" ".join(re.sub(r"<[^>]+>", " ", p).lower().split()) for p in re.split(r"\n|</p>|</tr>|</li>", words)]
    about = [p for p in parts if re.search(r"\brange\b", p) and re.search(r"\bheld\b|\bto hold\b|\bholds\b", p)]
    assert about and all("next count" in p or "next-count" in p for p in about), about
    assert all("long-run" in p or "next-count" in p or "next count" in p for p in about)


@pytest.mark.parametrize("name", ["CITATION.cff", "pyproject.toml", "README.md", "docs/METHOD.md", "docs/index.html", "src/road_collision_risk/cli.py", "src/road_collision_risk/mcp_server.py"])
def test_the_range_is_never_called_tested(name):
    """The citation title once said "with a tested range". The range that is shown is not the one that was tested."""
    words = " ".join(re.sub(r"<script.*?</script>", " ", text(name), flags=re.S).lower().split())
    assert not re.search(r"\b(tested|checked|proven|validated|80%) (long-run )?range\b", words)
    if name == "CITATION.cff":
        title = re.search(r'title: "(.+?)"', words)[1]
        assert "range for the long-run number" in title and "test" not in title


def test_more_than_expected_is_a_verdict_and_not_a_count():
    """A stretch with a record a little above the expected number is not "more than expected", so the words must not say that it had more."""
    s, c = tables.stretches(), tables.councils()
    judged = ~c.record_incomplete.loc[s.authority].to_numpy()
    more = (verdict(blend(s.recorded, s.expected, s.spread)[3]) == MORE) & judged
    assert more.sum() == U["verdicts"][MORE]["stretches"] and (s.recorded[more] > s.expected[more]).all()
    assert ((s.recorded > s.expected) & judged).sum() == U["recorded_above_expected"] > 5 * more.sum()
    for name in ("README.md", "docs/index.html"):
        assert not re.search(r"stretches[^.<]{0,40} ha(ve|d) more (recorded )?(collisions )?than expected", text(name)), name


def test_the_numbers_in_the_readme():
    main, minor, g = PART("main roads (motorway, A)"), PART("minor roads in towns"), T["compared"]["formula_against_plain"]
    zero, a = T["record_against_later"]["0"], T["authority_against_formula"]
    later = sum(x["later_a_year"] for x in T["record_against_later"].values())
    same([
        f"{U['no_record_stretches']:,} of {U['stretches']:,} stretches ({pct(U['no_record'])})",
        f"On {pct(U['verdicts'][THIN]['share'])} of all stretches the record is too thin to judge",
        f"{U['recorded_above_expected']:,} stretches have more on record than expected. On only {U['verdicts'][MORE]['stretches']:,} of them ({pct(U['verdicts'][MORE]['share'], 1)} of all) is the record clear enough",
        f"It says \"fewer\" on {U['verdicts'][FEWER]['stretches']:,}. Many of the {U['verdicts'][MORE]['stretches']:,} may only be busy",
        f"Against roads in the same council, the tool says \"more\" on {U['in_the_council'][MORE]:,}",
        f"the later count fell inside it on only {pct(SHOWN['held'])} of stretches",
        f"{zero['stretches']:,} stretches with nothing on record in 2021 to 2023 had about {zero['later_a_year']:,.0f} injury collisions a year in 2024 and 2025, {pct(zero['later_a_year'] / later)} of all",
        f"{V[MORE]['later_against_expected']:.1f} times the expected number",
        f"{pct(V[MORE]['later_against_the_pace_of_the_record'])} of the pace of their own record",
        f"{pct(g['by'], 1)} lower than the plain blend (95% range {pct(g['range_95pct'][0], 1)} to {pct(g['range_95pct'][1], 1)}), and lower in {g['authorities_better']} of {g['authorities']} councils",
        f"{pct(main['compared']['formula_against_plain']['by'], 1)} on motorways and A roads and {pct(minor['compared']['formula_against_plain']['by'], 1)} on minor roads in built-up areas",
        f"the police record alone does as well: {pct(main['scores']['past_record'][TOP], 1)} against {pct(main['scores']['formula_blend'][TOP], 1)}",
        f"{pct(BY['trees_against_formula'], 1)} lower error than the formula",
        f"held {pct(T['range_held'])} of the later counts",
        f"from {a['lowest'][1]:.1f} times the formula in {a['lowest'][0]} to {a['highest'][1]:.1f} times in {a['highest'][0]}",
        f"{T['authorities']} councils",
        "London has {} of them on {} stretches, Birmingham {} on {} and York {} on {}".format(*(f"{U['places'][p][k]:,}" for p in ("London", "Birmingham", "York") for k in ("more", "stretches"))),
        f"{U['short']['more']:,} of the stretches called \"more than expected\" are under 100 m long",
    ], "README.md")
    need = {(tool.GROUPS[x["group"]], x["town"]): x["needed"] for x in M["page"]["takes"]}
    urban = next(x for x in M["page"]["takes"] if tool.GROUPS[x["group"]] == "A road" and x["town"])
    same([f"A typical 1 km of A road in a built-up area needs {need['A road', True]} recorded in five years", f"For 8 in 10 such stretches it is between {urban['needed_low']} and {urban['needed_high']}.", f"A typical unclassified road there needs {need['unclassified road', True]}, and a C road in the country {need['C road', False]}."], "README.md")
    manchester =tables.councils().query("'E08000001' <= code <= 'E08000010'").against_expected
    assert len(manchester) == 10
    same([f"All ten councils of Greater Manchester have {pct(manchester.min())} to {pct(manchester.max())} of what"], "README.md")


def test_the_street_with_two_numbers_in_the_readme():
    w = tool.road("Fulham High Street", "524410 175885")["whole"]
    other = w["same_name_other_number"][0]
    assert w["recorded"]["collisions"] == 0 and w["road"] == "Fulham High Street"
    same([f"the end of Fulham High Street in London without a number has no injury collision on record, and the {other['number']} part of it has {other['recorded']}."], "README.md")


def test_the_numbers_in_the_method():
    c, t, s, x = C["compared"], T["compared"], U["staffordshire"], U["traffic_known"]
    fatal = T["fatal_and_serious"]
    same([
        *(f"| {n} | {D[k]:,} |" for n, k in {"Injury collisions recorded by the police in Great Britain, 2021 to 2025": "great_britain", "In England": "england", "In England, with a position": "england_with_a_position", "Put on a stretch of road": "matched", "Not matched, no road near enough": "not_matched", "Stretches of road": "stretches"}.items()),
        f"{s['2021']:,}, {s['2022']:,} and {s['2023']:,} collisions in 2021 to 2023 and {s['2024']:,} and {s['2025']:,} in 2024 and 2025",
        f"({D['by_number']:,} collisions)", f"({D['by_class']:,})", f"({D['another_class']:,})",
        f"{pct(x['A road'])} of A road stretches, {pct(x['B road'])} of B road stretches and no C or unclassified road",
        f"{W['roads_to_choose_on']:,} roads in the choosing councils: {W['alike']:g}", f"on {W['roads']:,} other roads",
        f"{C['authorities']} to choose the method on, and {T['authorities']} for the test",
        f"the formula was {pct(c['formula_against_plain']['by'], 1)} better than the plain blend, and better in {c['formula_against_plain']['authorities_better']} of {C['authorities']}",
        f"were {pct(c['trees_against_formula']['by'], 1)} better than the formula", f"lowered the error by only {pct(c['local_against_not']['by'], 1)}",
        f"the formula was {pct(t['formula_against_plain']['by'], 1)} better than the plain blend (95% range", f"trees were {pct(t['trees_against_formula']['by'], 1)} better than the formula",
        f"the blend was {pct(t['blend_against_formula_alone']['by'], 1)} better than the formula without the record",
        f"held the later count on {pct(SHOWN['held'])} of the {SHOWN['stretches']:,} stretches with five or more recorded in 2021 to 2023, and on {pct(SHOWN['held_with_both_ends_rounded_outwards'])} if both ends",
        f"held {pct(T['range_held'], 1)}", f"from {pct(T['range_held_by_authority']['lowest'][1])} in {T['range_held_by_authority']['lowest'][0]} to {pct(T['range_held_by_authority']['highest'][1])} in {T['range_held_by_authority']['highest'][0]}",
        f"fatal and serious collisions the gain is {pct(fatal['formula_against_plain']['by'], 1)}",
        f"{pct(fatal['scores']['formula_blend'][TOP], 1)} of the later ones, against {pct(fatal['scores']['past_record'][TOP], 1)}",
        f"{T['verdicts_in_the_authority'][MORE]['later_against_expected']:.1f} times what roads like them in the same council",
    ], "docs/METHOD.md")
    assert x["C road"] == x["unclassified road"] == x["local road"] == 0


def test_the_numbers_on_the_page():
    same([f"<b>{pct(U['no_record'])}</b>", f"of {U['stretches']:,} stretches of road in England", f"<b>{U['verdicts'][MORE]['stretches']:,}</b>", f"<b>{V[MORE]['later_against_expected']:.1f} times</b>", f"<b>{pct(SCORE['formula_blend'][TOP], 1)}</b>", f"<b>{pct(SCORE['past_record'][TOP], 1)}</b>", f"it held {pct(T['range_held'])} of later counts", f"on only {pct(SHOWN['held'])} of stretches"], "docs/index.html")


@pytest.mark.parametrize("name", ["scripts/page.js", "docs/index.html"])
def test_a_name_that_is_not_found_is_not_judged(name):
    """The page once said "too little to judge it by" of a road when it had only not understood the name."""
    (said,) = re.findall(r"`(Nothing was found by the name [^`]+)`", text(name))
    assert "This says nothing about the road." in said and "Check the spelling." in said and "without the village" in said and "try the other council too" in said
    assert not re.search(r"judge|too thin|too little|expected|safe|has no |have no ", said)
    assert "too little to judge it by" not in text(name)
    assert "plain(label(i))===want" in text(name)  # the number and the name together, as the page prints them


def test_what_the_page_leaves_out():
    """The words for a name that is not found say that most stretches with no record are left out, and that the tool has them all."""
    s = tables.stretches()
    level = tables.councils().level.loc[s.authority].to_numpy()
    thin = (verdict(blend(s.recorded, s.expected, s.spread)[3]) == THIN) & (verdict(blend(s.recorded, s.expected * level, s.spread_council)[3]) == THIN)
    out = (s.recorded == 0) & (s.expected < 1) & thin
    assert s.n - out.sum() == M["page"]["stretches"] and s.n == U["stretches"]
    left_out = pd.Series(out[s.recorded == 0]).groupby(s.authority[s.recorded == 0]).mean()
    assert len(left_out) == 153 and left_out.min() > 0.5  # most of them, in every council


def test_plain_words():
    for name in ("README.md", "docs/METHOD.md", "DATA-LICENCES.md", "docs/index.html", "src/road_collision_risk/tool.py", "src/road_collision_risk/cli.py"):
        assert "\u2014" not in text(name) and "\u2013" not in text(name), name
        assert "@@" not in text(name), name


def test_the_examples_in_the_readme_run_as_written(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    lines = re.findall(r"^(?:roads/bin/)?road-collision-risk (.+)$", text("README.md"), re.M)
    assert len(lines) == 3  # one for each question: a road, a place, a council
    for line in lines:
        assert cli.main(shlex.split(line)) == 0, line
    capsys.readouterr()
    assert cli.main(["road", "Lower Road", "51.3405, 0.8060", "--km", "3"]) == 0
    said = capsys.readouterr().out
    for line in re.search(r"```text\n(.+?)```", text("README.md"), re.S)[1].strip().splitlines():
        assert line in said, line
