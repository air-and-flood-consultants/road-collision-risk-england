"""Test every method in the authorities held back from the choice. Writes results/metrics.json.

    python scripts/evaluate.py --raw <folder>

The methods see 2021 to 2023 and forecast 2024 and 2025. Each test authority is forecast from other authorities only.
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from choose import METHODS, columns, fifths, gain, predict, scores
from methods import GROUPS, ROOT, STAFFORDSHIRE, formula, load, plain, spreads
from road_collision_risk.model import FEWER, MORE, SURE, THIN, blend, held, later_range, verdict

HOMES = ["town", "log_postcodes_300m", "log_postcodes_2km"]
TRAFFIC = ["has_traffic", "log_traffic"]
SHAPE = ["junctions", "junctions_a_km", "meets_main", "meets_roundabout", "dead_ends", "bends", "dual", "of"]
SETS = {"length only": ["log_km"], "with traffic": ["log_km", *TRAFFIC], "with homes near by": ["log_km", *HOMES], "with road shape": ["log_km", *SHAPE], "all but traffic": ["log_km", *HOMES, *SHAPE], "all but homes near by": ["log_km", *TRAFFIC, *SHAPE], "all but road shape": ["log_km", *TRAFFIC, *HOMES]}
S = {}


def begin(raw, codes):
    s = load(raw, range(2021, 2024))
    s = s[~s.authority_code.isin(STAFFORDSHIRE)].copy()
    s["fifth"] = s.authority_code.map(codes).fillna(-1).astype(int)
    S["s"] = s


def main_test(i):
    s = S["s"]
    to = s[s.fifth == i]
    p = predict(s[s.fifth != i], to, METHODS)
    t = to[["past"]].copy()
    columns(t, to, p)
    return t.drop(columns="past")


def by_set(k):
    s = S["s"]
    out = np.full(len(s), np.nan)
    for i in range(5):
        a, b = s[s.fifth != i], s[s.fifth == i]
        mu = formula(a, "past", pd.concat([b, a]), SETS[k])
        out[(s.fifth == i).to_numpy()] = blend(b.past, mu[: len(b)], spreads(a, "past", mu[len(b):], b))[0] * 2 / 3
    return k, out[(s.fifth >= 0).to_numpy()]


def other_years(first):
    """The same comparison with other years: the past is ``first`` years, the later ones follow."""
    s = S["s"]
    past, later = first
    s = s.assign(past=sum(s[f"y{y}"] for y in past), later=sum(s[f"y{y}"] for y in later))
    share, t = len(later) / len(past), s[s.fifth >= 0].copy()
    for name, f in (("plain", plain), ("formula", formula)):
        for i in range(5):
            a, b = s[s.fifth != i], s[s.fifth == i]
            mu = f(a, "past", pd.concat([b, a]))
            t.loc[b.index, name] = blend(b.past, mu[: len(b)], spreads(a, "past", mu[len(b):], b))[0] * share
    return f"{past[0]} to {past[-1]}, then {later[0]}" + (f" to {later[-1]}" if len(later) > 1 else ""), gain(t, "plain", "formula")


def inside(t):
    """How often the range meant for 80% of later counts held them."""
    shape, p = later_range(t.past, t.formula_mu, t.formula_k, 2 / 3)
    return float(held(t.later, shape, p).mean())


def verdicts(t):
    mu, k = t.formula_mu, t.formula_k
    v = verdict(blend(t.past, mu, k)[3])
    out = {}
    for name in (MORE, THIN, FEWER):
        q = t[v == name]
        out[name] = {"stretches": len(q), "share": len(q) / len(t), "km": float(q.km.sum()), "past": int(q.past.sum()), "expected_past": float(q.formula_mu.sum()), "later": int(q.later.sum()), "expected_later": float(q.formula_alone.sum()), "blend_later": float(q.formula_blend.sum())}
        if len(q):
            out[name]["later_against_expected"] = out[name]["later"] / out[name]["expected_later"]
            out[name]["later_against_the_pace_of_the_record"] = out[name]["later"] / max(1e-9, out[name]["past"] * 2 / 3)
            out[name]["stretches_with_a_later_count_above_expected"] = float((q.later > q.formula_alone).mean())
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw, t0 = ap.parse_args().raw, time.time()
    say = lambda *x: print(f"{time.time() - t0:4.0f} s", *x, flush=True)  # noqa: E731
    choice = json.loads((ROOT / "results/choice.json").read_text())
    test = [c for c, p in choice["authorities"].items() if p == "test"]
    codes = fifths(test)
    with ProcessPoolExecutor(2, initializer=begin, initargs=(raw, codes)) as pool:
        jobs = [pool.submit(main_test, i) for i in range(5)]
        sets = [pool.submit(by_set, k) for k in SETS]
        years = [pool.submit(other_years, x) for x in (((2021, 2022), (2023, 2024)), ((2022, 2023, 2024), (2025,)))]
        parts = []
        for i, j in enumerate(jobs):
            parts.append(j.result())
            say(f"fifth {i + 1}")
        sets = dict(j.result() for j in sets)
        say("sets of readings")
        years = dict(j.result() for j in years)
        say("other years")
    begin(raw, codes)
    s = S["s"]
    t = s[s.fifth >= 0].join(pd.concat(parts)).copy()
    t.to_parquet(raw / "work/test.parquet")
    names = [f"{m}_{k}" for m in METHODS for k in ("alone", "blend")]
    t["place"] = np.where(t.town, "town", "country")
    minor = t.kind.isin([4, 5, 6])
    parts_of = {"main roads (motorway, A)": t.group <= 2, "B roads": t.group == 3, "minor roads in towns": minor & t.town, "minor roads in the country": minor & ~t.town, "roundabouts": t.group.isin([7, 8]), "slip roads": t.group == 9}
    r = {"authorities": len(test), "stretches": len(t), "km": float(t.km.sum()), "past": int(t.past.sum()), "later": int(t.later.sum()), "no_past_record": float((t.past == 0).mean()), "scores": scores(t, names), "gain": {
        "formula_against_plain": gain(t, "plain_blend", "formula_blend"), "trees_against_formula": gain(t, "formula_blend", "trees_blend"), "blend_against_formula_alone": gain(t, "formula_alone", "formula_blend")}}
    r["parts"] = {}
    for k, m in parts_of.items():
        q = t[m]
        r["parts"][k] = {"stretches": len(q), "later": int(q.later.sum()), "scores": scores(q, names), "formula_against_plain": gain(q, "plain_blend", "formula_blend"), "trees_against_formula": gain(q, "formula_blend", "trees_blend"), "range_held": inside(q), "verdicts": verdicts(q)}
    r["range_held"] = inside(t)
    r["range_held_where_something_was_recorded"] = inside(t[t.past > 0])
    r["range_held_by_kind"] = {g: inside(t[t.group == i]) for i, g in enumerate(GROUPS)}
    r["verdicts"] = verdicts(t)
    r["record_against_later"] = {}
    for lo, hi in ((0, 0), (1, 1), (2, 2), (3, 4), (5, 9), (10, 999)):
        q = t[(t.past >= lo) & (t.past <= hi)]
        r["record_against_later"][f"{lo}" if lo == hi else f"{lo} to {hi}" if hi < 999 else f"{lo} or more"] = {"stretches": len(q), "past_a_year": float(q.past.sum() / 3), "later_a_year": float(q.later.sum() / 2), "blend_a_year": float(q.formula_blend.sum() / 2), "plain_a_year": float(q.plain_blend.sum() / 2)}
    # fatal and serious apart: the same ranking, against the record of fatal and serious collisions alone
    share = s.past_serious.sum() / s.past.sum()
    later = t.assign(later=t.later_serious, past=t.past_serious, plain_blend=t.plain_blend * share, formula_blend=t.formula_blend * share, trees_blend=t.trees_blend * share)
    r["fatal_and_serious"] = {"past": int(t.past_serious.sum()), "later": int(t.later_serious.sum()), "scores": scores(later, ["plain_blend", "formula_blend", "trees_blend"]), "formula_against_plain": gain(later, "plain_blend", "formula_blend"), "trees_against_formula": gain(later, "formula_blend", "trees_blend")}
    r["readings"] = {k: gain(t.assign(this=v), "plain_blend", "this") for k, v in sets.items()}
    r["other_years"] = years
    a = t.groupby("authority_code").agg(name=("authority_name", "first"), later=("later", "sum"), expected=("formula_alone", "sum"), blend=("formula_blend", "sum"))
    ratio = a.later / a.expected
    r["authority_against_expected"] = {"low_tenth": float(ratio.quantile(0.1)), "middle": float(ratio.median()), "high_tenth": float(ratio.quantile(0.9)), "lowest": [a.name[ratio.idxmin()], float(ratio.min())], "highest": [a.name[ratio.idxmax()], float(ratio.max())]}
    c = pd.read_parquet(raw / "work/collisions.parquet", columns=["how", "stretch", "metres"])
    said = json.loads((raw / "work/matched.json").read_text())
    everything = load(raw, range(2021, 2024))
    data = {**said, "not_matched": said["england_with_a_position"] - said["matched"], "matched_to_the_named_number": int((c.how == 1).sum()), "matched_by_class": int((c.how == 2).sum()), "matched_to_another_class": int((c.how == 3).sum()), "stretches": len(everything), "km": float(everything.metres.sum() / 1000)}
    choose = {k: v for k, v in choice.items() if k not in ("authorities", "region")}
    choose["authorities"] = sum(p == "choose" for p in choice["authorities"].values())
    m = {"years": [2021, 2025], "sure": SURE, "data": data, "choice": choose, "test": r}
    (ROOT / "results/metrics.json").write_text(json.dumps(m, indent=1) + "\n")
    pd.set_option("display.width", 220, "display.max_columns", 30)
    show = lambda x: print(pd.DataFrame(x).T.round(4).to_string(), "\n")  # noqa: E731
    show(r["scores"])
    print(json.dumps(r["gain"], indent=0))
    show({k: {"gain": v["formula_against_plain"]["by"], "low": v["formula_against_plain"]["range_95pct"][0], "trees": v["trees_against_formula"]["by"], "held": v["range_held"], "past_top": v["scores"]["past_record"]["top_5pct_of_length_holds"], "plain_top": v["scores"]["plain_blend"]["top_5pct_of_length_holds"], "formula_top": v["scores"]["formula_blend"]["top_5pct_of_length_holds"], "more": v["verdicts"][MORE]["stretches"], "more_later": v["verdicts"][MORE].get("later_against_expected"), "fewer": v["verdicts"][FEWER]["stretches"], "fewer_later": v["verdicts"][FEWER].get("later_against_expected"), "thin": v["verdicts"][THIN]["share"]} for k, v in r["parts"].items()})
    show(r["verdicts"])
    show(r["record_against_later"])
    show({k: {"by": v["by"], "low": v["range_95pct"][0], "high": v["range_95pct"][1]} for k, v in {**r["readings"], **years}.items()})
    print(r["range_held"], r["range_held_where_something_was_recorded"], r["range_held_by_kind"])
    print(json.dumps(r["fatal_and_serious"], indent=0), r["authority_against_expected"], r["no_past_record"])
    say("done")


if __name__ == "__main__":
    main()
