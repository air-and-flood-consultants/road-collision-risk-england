"""Fit the formula on all five years and write the small tables the tool and the page use.

    python scripts/build_data.py --raw <folder>

data/stretches.xz    every stretch: road, kind, authority, length, record of 2021 to 2025, expected number, spread, traffic, line
data/postcodes.npz   every postcode in use in England, to the nearest 100 m
data/councils.csv    highway authorities, and how their whole record compares with the expected number
data/england.npz     which authority looks after each 100 m square
data/how_good.json   what the test found, for the answers

The expected number of a stretch comes from the formula fitted on other authorities only, never on its own.
"""

from __future__ import annotations

import argparse
import io
import json
import lzma
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.csv as pc
import shapely

from choose import fifths
from methods import GROUPS, ROOT, STAFFORDSHIRE, forecasts, formula, load
from road_collision_risk.model import blend, verdict

ROUND = 5
"""Metres. The lines are kept to the nearest 5 m and simplified by no more than 8 m."""


def planes(x) -> np.ndarray:
    """Whole numbers as four rows of bytes, small ones first, so that they press well."""
    x = np.asarray(x, np.int64)
    z = ((x << 1) ^ (x >> 63)).astype("<u4")
    return z.view(np.uint8).reshape(-1, 4).T.copy()


def lines(raw: Path, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For each stretch its line or lines: points, points in each line, lines in each stretch."""
    z = np.load(raw / "work/parts.npz")
    own = ~z["second"]
    owner = np.repeat(np.arange(len(own)), z["many"])
    ok = own[owner]
    xy, part = z["xy"][ok] / 10.0, owner[ok]
    _, part = np.unique(part, return_inverse=True)
    each = shapely.linestrings(xy, indices=part)
    s = z["stretch"][own]
    o = np.argsort(s, kind="stable")
    multi = shapely.multilinestrings(each[o], indices=s[o])
    joined = shapely.simplify(shapely.line_merge(multi), 8.0, preserve_topology=False)
    joined = np.where(shapely.is_empty(joined), multi, joined)  # a very short line can shrink to nothing
    one, st = shapely.get_parts(joined, return_index=True)
    p, i = shapely.get_coordinates(one, return_index=True)
    p = np.round(p / ROUND).astype(np.int32)
    keep = np.ones(len(p), bool)
    keep[1:] = (np.diff(p, axis=0) != 0).any(axis=1) | (np.diff(i) != 0)
    p, i = p[keep], i[keep]
    assert len(joined) == n
    return p, np.bincount(i, minlength=len(one)), np.bincount(st, minlength=n)


def postcodes(raw: Path):
    z, parts = zipfile.ZipFile(raw / "onspd.zip"), []
    use = ["pcds", "doterm", "ctry26cd", "east1m", "north1m"]
    with z.open(next(x for x in z.namelist() if x.startswith("Data/") and x.endswith("_UK.csv"))) as f:
        opts = pc.ConvertOptions(include_columns=use, column_types={u: "string" for u in use}, strings_can_be_null=False)
        for b in pc.open_csv(f, read_options=pc.ReadOptions(block_size=1 << 25), convert_options=opts):
            t = b.to_pandas()
            parts.append(t[(t.ctry26cd == "E92000001") & (t.doterm == "") & (t.east1m != "")])
    d = pd.concat(parts, ignore_index=True)
    m = d.pcds.str.replace(" ", "").str.extract(r"^([A-Z]{1,2}\d[A-Z\d]?)(\d)([A-Z])([A-Z])$")
    assert m.notna().all().all()
    fronts = sorted(m[0].unique())
    code = (m[0].map({k: i for i, k in enumerate(fronts)}) * 6760 + m[1].astype(int) * 676 + (m[2].map(ord) - 65) * 26 + m[3].map(ord) - 65).to_numpy()
    o = np.argsort(code)
    e, n = ((d[k].astype(int).to_numpy()[o] / 100).round().astype(np.int32) for k in ("east1m", "north1m"))
    np.savez_compressed(ROOT / "data/postcodes.npz", front=np.array(fronts), step=np.diff(code[o], prepend=0).astype(np.uint32), e=np.diff(e, prepend=0).astype(np.int16), n=np.diff(n, prepend=0).astype(np.int16))
    print(f"{len(d):,} postcodes")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw, t0 = ap.parse_args().raw, time.time()
    say = lambda *x: print(f"{time.time() - t0:4.0f} s", *x, flush=True)  # noqa: E731
    (ROOT / "data").mkdir(exist_ok=True)
    s = load(raw, range(2021, 2026))
    s["all"] = s.past + s.later
    five, whole = s.authority_code.map(fifths(s.authority_code.unique())), ~s.authority_code.isin(STAFFORDSHIRE)
    s["mu"], s["k"] = 0.0, 0.0
    pick = json.loads((ROOT / "results/choice.json").read_text())["picked"]
    if pick != "formula":
        raise SystemExit(f"the rule picked {pick}: this script only knows the formula")
    s["mu_council"], s["k_council"] = 0.0, 0.0
    for i in range(5):
        a, b = s[(five != i) & whole], s[five == i]
        p = forecasts(a, b, {"formula": formula}, "all")
        s.loc[b.index, "mu"], s.loc[b.index, "k"] = p["formula"]
        s.loc[b.index, "mu_council"], s.loc[b.index, "k_council"] = p["formula_local"]
        say(f"fifth {i + 1}")
    s["serious"] = s.past_serious + s.later_serious
    p, in_line, in_stretch = lines(raw, len(s))
    say(f"{len(p):,} points in {len(in_line):,} lines")

    # in order of authority, then of 1 km squares, so that neighbours stand together
    first_line = np.concatenate([[0], np.cumsum(in_stretch)[:-1]])
    first_point = np.concatenate([[0], np.cumsum(in_line)[:-1]])
    here = p[first_point[first_line]]
    o = np.lexsort([here[:, 0], here[:, 1] // 200, s.authority.to_numpy()])
    line_o = np.concatenate([np.arange(first_line[i], first_line[i] + in_stretch[i]) for i in o])
    many = in_line[line_o]
    point_o = np.repeat(first_point[line_o] - np.concatenate([[0], np.cumsum(many)[:-1]]), many) + np.arange(many.sum())
    p, s = p[point_o], s.iloc[o].reset_index(drop=True)
    say("sorted")
    label = sorted(set(s.name) | set(s.number))
    at = {x: i for i, x in enumerate(label)}
    # kept in steps of 2% and 4%; from here on the kept values are used, so that every count is that of the tool
    mu, k = np.round(np.log(s.mu.clip(lower=1e-4)) * 50 + 500).to_numpy(), np.round(np.log(s.k) * 25 + 100).to_numpy()
    s["mu"], s["k"], s["k_council"] = np.exp((mu - 500) / 50), np.exp((k - 100) / 25), np.exp((np.round(np.log(s.k_council) * 25 + 100) - 100) / 25)
    table = {
        "names": np.frombuffer("\n".join(label).encode(), np.uint8), "name": planes(s.name.map(at)), "number": planes(np.diff(s.number.map(at), prepend=0)), "group": s.group.to_numpy(np.uint8), "of": s.of.to_numpy(np.uint8), "town": np.packbits(s.town.to_numpy()), "dual": np.packbits(s.dual.to_numpy()),
        "authority": s.authority.to_numpy(np.uint8), "metres": planes(s.metres.round()), "recorded": planes(s["all"]), "serious": planes(s.serious), "expected": mu.astype("<u2").view(np.uint8).reshape(-1, 2).T.copy(), "spread": k.astype(np.uint8), "spread_council": np.round(np.log(s.k_council) * 25 + 100).to_numpy(np.uint8),
        "traffic": planes(s.traffic.fillna(0).round(-1) / 10), "in_stretch": in_stretch[o].astype(np.uint8) if in_stretch.max() < 256 else planes(in_stretch[o]), "in_line": planes(many), "x": planes(np.diff(p[:, 0], prepend=0)), "y": planes(np.diff(p[:, 1], prepend=0)),
    }
    assert max(s[k].max() for k in ("of", "group", "authority", *(f"y{y}" for y in range(2021, 2026)))) < 256, "a number too big for one byte"
    for y in range(2021, 2026):
        table[f"y{y}"] = s[f"y{y}"].to_numpy(np.uint8)
    f = io.BytesIO()
    np.savez(f, **table)
    (ROOT / "data/stretches.xz").write_bytes(lzma.compress(f.getvalue(), preset=6))
    say("tables written")
    postcodes(raw)
    z = np.load(raw / "work/authority.npz")
    np.savez_compressed(ROOT / "data/england.npz", authority=z["grid"])
    c = s.groupby("authority").agg(recorded=("all", "sum"), expected=("mu", "sum"), council=("mu_council", "sum"), km=("metres", lambda x: x.sum() / 1000), stretches=("mu", "size"))
    c["against_expected"], c["level"] = c.recorded / c.expected, c.pop("council") / c.expected  # the level has 50 collisions added to both sides
    assert (abs(c.level / ((c.recorded + 50) / (c.expected + 50)) - 1) < 0.01).all(), "a council's level does not come from its own record"
    c.insert(0, "code", z["codes"][c.index - 1]), c.insert(1, "name", z["names"][c.index - 1])
    c["record_incomplete"] = c.code.isin(STAFFORDSHIRE)
    c.round(3).to_csv(ROOT / "data/councils.csv")
    m = json.loads((ROOT / "results/metrics.json").read_text())
    v = np.where(s.authority_code.isin(STAFFORDSHIRE), "no verdict", verdict(blend(s["all"], s.mu, s.k)[3]))
    m["tool"] = {"stretches": len(s), "km": float(s.metres.sum() / 1000), "recorded": int(s["all"].sum()), "no_record": float((s["all"] == 0).mean()), "no_record_stretches": int((s["all"] == 0).sum()), "verdicts": {k: {"stretches": int((v == k).sum()), "share": float((v == k).mean()), "recorded": int(s["all"][v == k].sum()), "km": float(s.metres[v == k].sum() / 1000)} for k in np.unique(v)}}
    m["tool"]["recorded_above_expected"] = int(((s["all"] > s.mu) & (v != "no verdict")).sum())
    m["tool"]["traffic_known"] = {GROUPS[g]: float((s.traffic[s.group == g] > 0).mean()) for g in range(7)}
    m["tool"]["short"] = {"stretches": int((s.metres < 100).sum()), "share": float((s.metres < 100).mean()), "more": int(((s.metres.round() < 100) & (v == "more than expected")).sum())}
    m["tool"]["places"] = {n: {"stretches": int(q.sum()), "more": int((v[q] == "more than expected").sum())} for n, q in {"London": s.authority_code.str.startswith("E09").to_numpy(), "Birmingham": (s.authority_name == "Birmingham").to_numpy(), "York": (s.authority_name == "York").to_numpy()}.items()}
    h = verdict(blend(s["all"], s.mu * c["level"].round(3).loc[s.authority].to_numpy(), s.k_council)[3])
    both = s[~s.authority_code.isin(STAFFORDSHIRE)].index
    m["tool"]["in_the_council"] = {k: int((h[both] == k).sum()) for k in np.unique(h)}
    m["tool"]["more_in_england_too"] = int(((h == "more than expected") & (v == "more than expected"))[both].sum())
    k = pd.read_parquet(raw / "work/collisions.parquet", columns=["collision_year", "local_authority_highway_current"])
    m["tool"]["staffordshire"] = {str(a): int(b) for a, b in k[k.local_authority_highway_current.isin(STAFFORDSHIRE)].collision_year.value_counts().sort_index().items()}
    (ROOT / "results/metrics.json").write_text(json.dumps(m, indent=1) + "\n")
    good = {"by_part": {k: {"range_held": x["range_held"], "stretches": x["stretches"], "verdicts": x["verdicts"]} for k, x in m["test"]["parts"].items()}, "whole_roads": m["whole_roads"]}
    (ROOT / "data/how_good.json").write_text(json.dumps(good, indent=1) + "\n")
    print(json.dumps(m["tool"], indent=1))
    print(s.assign(kind=np.array(GROUPS)[s.group], v=v).pivot_table(index=["kind", "town"], columns="v", values="mu", aggfunc="size").fillna(0).astype(int))
    print(c.sort_values("against_expected")[["name", "against_expected"]].iloc[[0, 1, 2, 3, 4, 10, 76, -10, -5, -4, -3, -2, -1]])
    print({f.name: f"{f.stat().st_size / 1e6:.2f} MB" for f in (ROOT / "data").iterdir()})
    say("done")


if __name__ == "__main__":
    main()
