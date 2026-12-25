"""From stretches to a whole road: how alike are the stretches of one road, and does the range hold for the road as one?

    python scripts/whole_roads.py --raw <folder>

Fits one number, ``alike``, in the choosing authorities and tests it in the others. Adds "whole_roads" to results/metrics.json.
Run it after choose.py and evaluate.py.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from scipy.special import gammaln

from choose import deviance
from methods import ROOT
from road_collision_risk.model import FEWER, MORE, THIN, blend, held, later_range, together, verdict

LINK, LONGEST = 1600.0, 10.0
"""Stretches of one name whose middles are this many metres apart or less are one road. Roads over this many km are left out."""


def roads(t: pd.DataFrame) -> pd.DataFrame:
    """Two stretches or more with one name and number in one authority, near each other."""
    t = t[(t.name != "") & (t.kind <= 6)].reset_index(drop=True)
    key = t.groupby(["authority_code", "number", "name"], sort=False).ngroup().to_numpy()
    # keys far apart in a third direction, so that only stretches of one key can be close
    pairs = cKDTree(np.column_stack([t.e, t.n, key * 5000.0])).query_pairs(LINK, output_type="ndarray")
    t["road"] = connected_components(coo_matrix((np.ones(len(pairs), bool), (pairs[:, 0], pairs[:, 1])), shape=(len(t), len(t))), directed=False)[1]
    many, km = t.groupby("road").road.transform("size"), t.groupby("road").km.transform("sum")
    return t[(many >= 2) & (km <= LONGEST)]


def one_row(t: pd.DataFrame, alike: float) -> pd.DataFrame:
    g = t.assign(v=t.tool_mu**2 / t.tool_k, w=t.tool_mu / t.tool_k).groupby("road")
    r = g.agg(past=("past", "sum"), later=("later", "sum"), mu=("tool_mu", "sum"), v=("v", "sum"), w=("w", "sum"), km=("km", "sum"), stretches=("km", "size"))
    r["k"] = together(r.mu, r.v, r.w, alike)
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw = ap.parse_args().raw
    pick = json.loads((ROOT / "results/choice.json").read_text())["picked"]
    a = roads(pd.read_parquet(raw / "work/choose.parquet").rename(columns={f"{pick}_mu": "tool_mu", f"{pick}_k": "tool_k"}))
    like = {}
    for x in np.arange(0, 1.01, 0.05):
        r = one_row(a, x)
        k, y, mu = r.k, r.past, r.mu
        like[round(float(x), 2)] = float(np.sum(gammaln(k + y) - gammaln(k) + k * np.log(k / (k + mu)) + y * np.log(mu / (k + mu))))
    alike = max(like, key=like.get)
    print({k: round(v - max(like.values()), 1) for k, v in like.items()}, "picked", alike)
    b = roads(pd.read_parquet(raw / "work/test.parquet"))
    out = {"alike": alike, "roads_to_choose_on": int(a.road.nunique()), "roads": int(b.road.nunique()), "middle_km": float(one_row(b, alike).km.median())}
    for name, x in (("as_used", alike), ("as_if_independent", 0.0), ("as_if_one", 1.0)):
        r = one_row(b, x)
        m, _, _, chance = blend(r.past, r.mu, r.k)
        v = verdict(chance)
        shape, p = later_range(r.past, r.mu, r.k, 2 / 3)
        out[name] = {"range_held": float(held(r.later, shape, p).mean()), "deviance_a_thousand": float(deviance(r.later, m * 2 / 3).mean() * 1000)}
        busy = r.mu >= 1
        out[name]["range_held_where_one_or_more_expected"] = float(held(r.later[busy], shape[busy], p[busy]).mean())
        for w in (MORE, THIN, FEWER):
            q = r[v == w]
            out[name][w] = {"roads": len(q), "past": int(q.past.sum()), "expected_past": float(q.mu.sum()), "later": int(q.later.sum()), "expected_later": float(q.mu.sum() * 2 / 3), "later_against_expected": float(q.later.sum() / (q.mu.sum() * 2 / 3))}
    f = ROOT / "results/metrics.json"
    m = json.loads(f.read_text())
    m["whole_roads"] = out
    f.write_text(json.dumps(m, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
