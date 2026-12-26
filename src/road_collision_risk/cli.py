"""Command line: road-collision-risk road | place | council"""

from __future__ import annotations

import argparse
import csv
import json
import sys

from . import __version__
from .model import MORE
from .tool import NO_QUESTION, CannotAnswer, council, road, stretch


def num(x: float) -> str:
    """One decimal below 10, whole numbers above. The page uses the same rule."""
    return "under 0.1" if x < 0.05 else f"{x:.1f}" if x < 9.95 else f"{x:,.0f}"


def _length(m: int) -> str:
    return f"{m:,} m" if m < 1000 else f"{m / 1000:.1f} km"


def _record(r) -> str:
    n = r["collisions"]
    years = ", ".join(f"{y}: {v}" for y, v in r["by_year"].items())
    return f"{n:,} injury {'collision' if n == 1 else 'collisions'}" + (f", {r['fatal_or_serious']:,} of them fatal or serious ({years})" if n else "")


def _answer(r):
    x = r["likely"]
    print(f"  Recorded in five years:   {_record(r['recorded'])}")
    print(f"  Expected on roads like it: {num(r['expected'])}")
    if not r["verdict"]:
        print("  No verdict:                the police record here is incomplete")
    else:
        c = r["in_the_council"]
        print(f"  Blend of the two:          {num(x['middle'])}, long-run range {num(x['low'])} to {num(x['high'])}")
        print(f"  Verdict:                   {r['verdict'].upper()}")
        print(f"  In the same council:       {num(c['expected'])} expected, {c['verdict']}")
        print(f"  It takes {r['needed_for_more_than_expected']} recorded in five years to say \"{MORE}\" here, and {c['needed_for_more_than_expected']} against roads in the same council.")


def _notes(r):
    print("\nRead this:")
    for w in r["read_this"]:
        print(f"  {w}")


def _tested(t):
    print(f"\nHow good is it? Tested on {t['roads']} in councils left out.")
    print(f"  {t['about_the_range']} That wider range for the next count held {100 * t['wider_next_count_range_held']:.0f}% of the later counts, and was built to hold 80%.")
    if t["stretches_called_more"]:
        print(f"  The {t['stretches_called_more']:,} {t['unit']} called \"{MORE}\" went on to have {t['more_later_against_expected']:.1f} times the expected number.")


def _place(r):
    print(f"{r['road']}, {r['kind']}, {r['council']}. {_length(r['metres'])}, {r['metres_away']} m from {r['place']}.\n")
    _answer(r)
    if r["others_near"]:
        print("\nOther roads near by: " + "; ".join(f"{x['road']} ({x['metres_away']} m, {x['recorded']} recorded)" for x in r["others_near"]))


def _road(r):
    w = r["whole"]
    where = f"within {r['km']:g} km of {r['place']}, the nearest {_length(w['metres_away'])} away" if w["metres_away"] <= r["km"] * 1000 else f"the nearest {_length(w['metres_away'])} from {r['place']}, further than the {r['km']:g} km asked for"
    print(f"{w['road']}, {w['council']}: {w['stretches']} {'stretch' if w['stretches'] == 1 else 'stretches'}, {_length(w['metres'])} together, {where}.\n")
    others = w["same_name_other_number"]
    part = "The part nearest to the place, without slip roads and roundabouts. More of the same name is listed below:" if others else "The road as a whole, without slip roads and roundabouts:"
    print("Only slip roads or roundabouts were found, not the road itself. Taken together:" if w["only_slip_roads_or_roundabouts"] else part)
    _answer(w)
    if others:
        print("\nNOT IN THESE FIGURES, the same name with another road number or none:")
    for x in others:
        more = f" {x['called_more_than_expected']} called {MORE}." if x["called_more_than_expected"] else ""
        see = f"To see it: road \"{x['ask']['name']}\" \"{x['ask']['where']}\"" if x["ask"] else f"No question is given for it: {NO_QUESTION}."
        print(f"  {x['road']}{'' if x['number'] else ' (no number)'}, {x['stretches']} {'stretch' if x['stretches'] == 1 else 'stretches'}, {_length(x['metres'])} in all, the nearest {_length(x['metres_away'])} away: {x['recorded']:,} recorded, {num(x['expected'])} expected.{more} {see}")
    if w["stretches"] > 1:
        print("\nStretch by stretch, nearest first, with the long-run range in brackets:")
        for x in r["stretches"]:
            print(f"  {x['road']}, {_length(x['metres'])}, {x['metres_away']} m away, middle at {x['middle'][0]} {x['middle'][1]}: {x['recorded']['collisions']} recorded, {num(x['expected'])} expected, blend {num(x['likely']['middle'])} ({num(x['likely']['low'])} to {num(x['likely']['high'])}). {(x['verdict'] or 'no verdict').capitalize()}.")


def _council(r):
    kinds = {"all": "stretches of road", "main": "stretches of main road", "minor": "stretches of other road"}[r["kind"]]
    print(f"{r['council']}, {r['years']}: {r['recorded']:,} injury collisions on {r['stretches']:,} {kinds}. Roads like them in the rest of England would have {r['expected']:,.0f}.")
    print(f"  {r['no_record']:,} have no record. Against roads like them in the same council, {r['too_thin_to_judge']:,} are too thin to judge, {r['more_than_expected']:,} are called more than expected, {r['fewer_than_expected']:,} fewer. In the list, the numbers in brackets are the long-run range.\n")
    for k, x in enumerate(r["list"], 1):
        c = x["in_the_council"]
        print(f"{k:3}. {x['road']}, {x['kind']}, {_length(x['metres'])}, middle at {x['middle'][0]} {x['middle'][1]}: {x['recorded']['collisions']} recorded, {num(c['expected'])} expected, blend {num(c['likely']['middle'])} ({num(c['likely']['low'])} to {num(c['likely']['high'])}). Against England: {x['verdict']}.{' Under 100 m: look at the whole road.' if x['metres'] < 100 else ''}")


def _sheet(r, path):
    caution = "Police-recorded injury collisions 2021 to 2025 only, no damage-only crashes or near misses. More than expected may only mean a busy road. The range is for the long-run number, not for the next count. This does not say that a road is safe or dangerous. AFC open tool, data to 31 December 2025"
    if "whole" in r and r["whole"]["same_name_other_number"]:
        caution = "More stretches near by have this name but another road number, or none, and are not in this list. " + caution
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["road", "kind", "council", "metres", "middle_easting", "middle_northing", "recorded_5_years", "fatal_or_serious", "expected_5_years", "blend", "long_run_range_low", "long_run_range_high", "verdict_against_england", "expected_in_the_council", "verdict_in_the_council", "vehicles_a_day_if_known", "read_this"])
        for x in r["list"] if "list" in r else r["stretches"]:
            k, c, none = x["likely"], x["in_the_council"], "no verdict, record incomplete"
            w.writerow([x["road"], x["kind"], x["council"], x["metres"], *x["middle"], x["recorded"]["collisions"], x["recorded"]["fatal_or_serious"], round(x["expected"], 2), round(k["middle"], 2), round(k["low"], 2), round(k["high"], 2), x["verdict"] or none, round(c["expected"], 2) if c else "", c["verdict"] if c else none, x["vehicles_a_day"] or "not known", ("Under 100 m long, so look at the whole road. " if x["metres"] < 100 else "") + caution])
        if not (r["list"] if "list" in r else r["stretches"]):
            w.writerow(["none found", *[""] * 15, caution])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="road-collision-risk", description="Recorded injury collisions on a stretch of road in England, 2021 to 2025, beside the number expected on roads like it.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="ask", required=True)
    a = sub.add_parser("road", help="a named or numbered road near a place, as a whole and stretch by stretch")
    a.add_argument("name", help='such as "Lower Road" or "A2"')
    a.add_argument("where", help='a full postcode, "latitude, longitude", or "easting northing"')
    a.add_argument("--km", type=float, default=2.0, help="how much of the road to take, in km from the place (2 if left out)")
    b = sub.add_parser("place", help="the stretch of road nearest to a place")
    b.add_argument("where", help='a full postcode, "latitude, longitude", or "easting northing"')
    c = sub.add_parser("council", help="stretches in one council called more than expected")
    c.add_argument("name", help="the council that looks after the roads, such as Kent")
    c.add_argument("--most", type=int, default=10, help="how many to list (10 if left out)")
    c.add_argument("--kind", default="all", help="all, main or minor roads (all if left out)")
    for x in (a, c):
        x.add_argument("--csv", metavar="FILE", help="write the list to a spreadsheet")
    for x in (a, b, c):
        x.add_argument("--json", action="store_true", help="every number, for another program")
    x = ap.parse_args(argv)
    try:
        r = road(x.name, x.where, x.km) if x.ask == "road" else stretch(x.where) if x.ask == "place" else council(x.name, x.most, x.kind)
    except CannotAnswer as e:
        print(e, file=sys.stderr)
        return 2
    if x.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
    else:
        {"road": _road, "place": _place, "council": _council}[x.ask](r)
        if "tested" in r:
            _tested(r["tested"])
        _notes(r)
    if getattr(x, "csv", None):
        try:
            _sheet(r, x.csv)
        except OSError as e:
            print(f"Could not write {x.csv}: {e.strerror}. Is it open in another program, or in a folder you cannot write to?", file=sys.stderr)
            return 1
        print(f"\nWritten: {x.csv}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
