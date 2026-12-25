"""Test every method in the authorities held back from the choice. Writes results/metrics.json.

    python scripts/evaluate.py --raw <folder>

The methods see 2021 to 2023 and forecast 2024 and 2025. Each test authority is forecast with sums made in other authorities only. The one
thing taken from the authority itself is its own past record.
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd

from choose import COMPARE, METHODS, NAMES, columns, fifths, gain, scores
from methods import GROUPS, KEEP, ROOT, STAFFORDSHIRE, forecasts, formula, load, plain
from road_collision_risk.model import FEWER, MORE, SURE, THIN, blend, held, later_range, verdict

HOMES = ["town", "log_postcodes_300m", "log_postcodes_2km"]
TRAFFIC = ["has_traffic", "log_traffic"]
SHAPE = ["junctions", "junctions_a_km", "meets_main", "meets_roundabout", "dead_ends", "bends", "dual", "of"]
SETS = {"length only": ["log_km"], "with traffic": ["log_km", *TRAFFIC], "with homes near by": ["log_km", *HOMES], "with road shape": ["log_km", *SHAPE], "all but traffic": ["log_km", *HOMES, *SHAPE], "all but homes near by": ["log_km", *TRAFFIC, *SHAPE], "all but road shape": ["log_km", *TRAFFIC, *HOMES]}
YEARS = (((2021, 2022), (2023, 2024)), ((2022, 2023, 2024), (2025,)))
S = {}


def begin(raw, codes):
    s = load(raw, range(2021, 2024))
    s = s[~s.authority_code.isin(STAFFORDSHIRE)].copy()
    s["fifth"] = s.authority_code.map(codes).fillna(-1).astype(int)
    S["s"] = s


def main_test(i):
    s = S["s"]
    to = s[s.fifth == i]
    p = columns(to, forecasts(s[s.fifth != i], to, METHODS))
    return to[KEEP].join(p)


def by_set(k):
    """The formula with only some of the readings."""
    s = S["s"]
    out = []
    for i in range(5):
        to = s[s.fifth == i]
        out.append(columns(to, forecasts(s[s.fifth != i], to, {"formula": partial(formula, use=SETS[k])}, local=False)).formula_blend)
    return k, pd.concat(out)


def other_years(which):
    """The same comparison with other years."""
    s = S["s"]
    past, later = which
    s = s.assign(past=sum(s[f"y{y}"] for y in past), later=sum(s[f"y{y}"] for y in later))
    out = []
    for i in range(5):
        to = s[s.fifth == i]
        out.append(to[["authority_code", "later"]].join(columns(to, forecasts(s[s.fifth != i], to, {"plain": plain, "formula": formula}, local=False), len(later) / len(past))))
    return f"{past[0]} to {past[-1]}, then {later[0]}" + (f" to {later[-1]}" if len(later) > 1 else ""), gain(pd.concat(out), "plain_blend", "formula_blend")


def inside(t):
    """How often the range for the next count, built for 80% of later counts, held them. The tool does not show this range: see ``shown``."""
    shape, p = later_range(t.past, t.tool_mu, t.tool_k, 2 / 3)
    return float(held(t.later, shape, p).mean())


def shown(t):
    """The tool shows the range of the long-run number. It is narrower than the range for the next count: how often did it hold the later count?"""
    _, lo, hi, _ = blend(t.past, t.tool_mu, t.tool_k)
    lo, hi = lo * 2 / 3, hi * 2 / 3
    return {"stretches": len(t), "held": float(((t.later >= lo) & (t.later <= hi)).mean()), "held_with_both_ends_rounded_outwards": float(((t.later >= np.floor(lo)) & (t.later <= np.ceil(hi))).mean())}


def verdicts(t, mu="tool_mu", k="tool_k", both=False):
    """What happened later on the stretches of each verdict. ``both`` keeps "more" and "fewer" only where the comparison inside the authority says the same."""
    v = verdict(blend(t.past, t[mu], t[k])[3])
    if both:
        v = np.where(v == verdict(blend(t.past, t.formula_local_mu, t.formula_local_k)[3]), v, THIN)
    t = t.assign(tool_mu=t[mu], tool_alone=t[mu] * 2 / 3)
    out = {}
    for name in (MORE, THIN, FEWER):
        q = t[v == name]
        out[name] = {"stretches": len(q), "share": len(q) / len(t), "km": float(q.km.sum()), "past": int(q.past.sum()), "expected_past": float(q.tool_mu.sum()), "later": int(q.later.sum()), "expected_later": float(q.tool_alone.sum()), "blend_later": float(q.tool_blend.sum())}
        if len(q):
            out[name]["later_against_expected"] = out[name]["later"] / out[name]["expected_later"]
            out[name]["later_against_the_pace_of_the_record"] = out[name]["later"] / max(1e-9, out[name]["past"] * 2 / 3)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw, t0 = ap.parse_args().raw, time.time()
    say = lambda *x: print(f"{time.time() - t0:4.0f} s", *x, flush=True)  # noqa: E731
    choice = json.loads((ROOT / "results/choice.json").read_text())
    pick = choice["picked"]
    test = [c for c, p in choice["authorities"].items() if p == "test"]
    with ProcessPoolExecutor(2, initializer=begin, initargs=(raw, fifths(test))) as pool:
        jobs, sets, years = [pool.submit(main_test, i) for i in range(5)], [pool.submit(by_set, k) for k in SETS], [pool.submit(other_years, x) for x in YEARS]
        t = pd.concat([j.result() for j in jobs])
        for k in ("mu", "k", "blend", "alone"):
            t[f"tool_{k}"] = t[f"{pick}_{k}"]
        t.to_parquet(raw / "work/test.parquet")
        say("main test")
        sets = dict(j.result() for j in sets)
        say("sets of readings")
        years = dict(j.result() for j in years)
        say("other years")
    names = [f"{m}_{k}" for m in NAMES for k in ("alone", "blend")]
    minor = t.kind.isin([4, 5, 6]) & (t.group <= 6)
    parts_of = {"main roads (motorway, A)": t.group <= 2, "B roads": t.group == 3, "minor roads in towns": minor & t.town, "minor roads in the country": minor & ~t.town, "roundabouts": t.group.isin([7, 8]), "slip roads": t.group == 9}
    compared = lambda q: {k: gain(q, a, b) for k, (a, b) in COMPARE.items()}  # noqa: E731
    r = {"authorities": len(test), "stretches": len(t), "km": float(t.km.sum()), "past": int(t.past.sum()), "later": int(t.later.sum()), "no_past_record": float((t.past == 0).mean()), "scores": scores(t, names), "compared": compared(t)}
    r["parts"] = {}
    for k, m in parts_of.items():
        q = t[m]
        r["parts"][k] = {"stretches": len(q), "later": int(q.later.sum()), "scores": scores(q, names), "compared": compared(q), "range_held": inside(q), "verdicts": verdicts(q)}
    r["range_held"] = inside(t)
    r["range_held_where_something_was_recorded"] = inside(t[t.past > 0])
    r["range_held_where_one_or_more_expected"] = inside(t[t.tool_mu >= 1])
    r["shown_range_where_five_or_more_recorded"] = shown(t[t.past >= 5])
    r["range_held_by_kind"] ={g: inside(t[t.group == i]) for i, g in enumerate(GROUPS)}
    each = t.groupby("authority_name").apply(inside, include_groups=False)
    r["range_held_by_authority"] = {"lowest": [each.idxmin(), float(each.min())], "low_tenth": float(each.quantile(0.1)), "high_tenth": float(each.quantile(0.9)), "highest": [each.idxmax(), float(each.max())]}
    r["verdicts"] = verdicts(t)
    r["verdicts_in_the_authority"], r["verdicts_both_ways"] = verdicts(t, "formula_local_mu", "formula_local_k"), verdicts(t, both=True)
    r["record_against_later"] = {}
    for lo, hi in ((0, 0), (1, 1), (2, 2), (3, 4), (5, 9), (10, 999)):
        q = t[(t.past >= lo) & (t.past <= hi)]
        r["record_against_later"][f"{lo}" if lo == hi else f"{lo} to {hi}" if hi < 999 else f"{lo} or more"] = {"stretches": len(q), "past_a_year": float(q.past.sum() / 3), "later_a_year": float(q.later.sum() / 2), "blend_a_year": float(q.tool_blend.sum() / 2)}
    # fatal and serious apart: the same forecasts times the national share, against the record of fatal and serious collisions alone
    share = t.past_serious.sum() / t.past.sum()
    use = ["plain_blend", "formula_blend", "trees_blend"]
    later = t.assign(later=t.later_serious, past=t.past_serious, **{u: t[u] * share for u in use})
    r["fatal_and_serious"] = {"past": int(t.past_serious.sum()), "later": int(t.later_serious.sum()), "scores": scores(later, use), "formula_against_plain": gain(later, "plain_blend", "formula_blend"), "trees_against_formula": gain(later, "formula_blend", "trees_blend")}
    r["readings"] = {k: gain(t.assign(this=v), "plain_blend", "this") for k, v in sets.items()}
    r["other_years"] = years
    a = t.groupby("authority_name").agg(past=("past", "sum"), expected=("formula_mu", "sum"), later=("later", "sum"), later_expected=("tool_alone", "sum"))
    ratio, after = a.past / a.expected, a.later / a.later_expected
    r["authority_against_formula"] = {"low_tenth": float(ratio.quantile(0.1)), "middle": float(ratio.median()), "high_tenth": float(ratio.quantile(0.9)), "lowest": [ratio.idxmin(), float(ratio.min())], "highest": [ratio.idxmax(), float(ratio.max())]}
    r["authority_later_against_expected"] = {"low_tenth": float(after.quantile(0.1)), "high_tenth": float(after.quantile(0.9)), "lowest": [after.idxmin(), float(after.min())], "highest": [after.idxmax(), float(after.max())]}
    c = pd.read_parquet(raw / "work/collisions.parquet", columns=["how", "metres"])
    said = json.loads((raw / "work/matched.json").read_text())
    metres = pd.read_parquet(raw / "work/stretches.parquet", columns=["metres"]).metres
    data = {**said, "not_matched": said["england_with_a_position"] - said["matched"], "by_number": int((c.how == 1).sum()), "by_class": int((c.how == 2).sum()), "another_class": int((c.how == 3).sum()), "within_25_m": float((c.metres[c.how > 0] <= 25).mean()), "stretches": len(metres), "km": float(metres.sum() / 1000)}
    choose = {k: v for k, v in choice.items() if k not in ("authorities", "region")}
    choose["authorities"] = sum(p == "choose" for p in choice["authorities"].values())
    (ROOT / "results/metrics.json").write_text(json.dumps({"years": [2021, 2025], "sure": SURE, "data": data, "choice": choose, "test": r}, indent=1) + "\n")
    show = lambda x: print(pd.DataFrame(x).T.to_string(float_format="{:.4f}".format), "\n")  # noqa: E731
    show(r["scores"])
    flat = lambda c: {k: {"by": g["by"], "low": g["range_95pct"][0], "high": g["range_95pct"][1], "better": g["authorities_better"]} for k, g in c.items()}  # noqa: E731
    show(flat(r["compared"]))
    show({k: {"gain": v["compared"]["formula_against_plain"]["by"], "low": v["compared"]["formula_against_plain"]["range_95pct"][0], "trees": v["compared"]["trees_against_formula"]["by"], "held": v["range_held"], "past_top": v["scores"]["past_record"]["top_5pct_of_length_holds"], "plain_top": v["scores"]["plain_blend"]["top_5pct_of_length_holds"], "tool_top": v["scores"][f"{pick}_blend"]["top_5pct_of_length_holds"], "more": v["verdicts"][MORE]["stretches"], "more_later": v["verdicts"][MORE].get("later_against_expected"), "fewer": v["verdicts"][FEWER]["stretches"], "fewer_later": v["verdicts"][FEWER].get("later_against_expected"), "thin": v["verdicts"][THIN]["share"]} for k, v in r["parts"].items()})
    for k in ("verdicts", "verdicts_in_the_authority", "verdicts_both_ways"):
        print(k)
        show(r[k])
    show(r["record_against_later"])
    show(flat({**r["readings"], **years}))
    for k in ("range_held", "range_held_where_something_was_recorded", "range_held_where_one_or_more_expected", "range_held_by_kind", "range_held_by_authority", "authority_against_formula", "authority_later_against_expected", "no_past_record"):
        print(k, r[k])
    show(r["fatal_and_serious"]["scores"])
    show(flat({k: r["fatal_and_serious"][k] for k in ("formula_against_plain", "trees_against_formula")}))
    say("done")


if __name__ == "__main__":
    main()
