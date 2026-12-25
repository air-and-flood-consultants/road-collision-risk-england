"""Compare the methods in the authorities set apart for choosing. The test authorities are not touched.

    python scripts/choose.py --raw <folder>

Writes results/choice.json: the split, the scores and which method the frozen rule picks.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from methods import ROOT, STAFFORDSHIRE, formula, load, plain, spreads, trees
from road_collision_risk.model import blend

SEED, TOP = 2026, 0.05


def split(raw: Path, s: pd.DataFrame) -> pd.Series:
    """For each authority "choose", "test" or "apart"."""
    import shapely
    from shapely.geometry import shape

    regions = {f["properties"]["RGN24NM"]: shape(f["geometry"]) for f in json.loads((raw / "regions.geojson").read_text())["features"]}
    f = json.loads((raw / "authorities.geojson").read_text())["features"]
    at = {x["properties"]["CTYUA24CD"]: shape(x["geometry"]).representative_point() for x in f}
    of = {c: min(regions, key=lambda r: shapely.distance(regions[r], p)) for c, p in at.items()}
    rng, out = np.random.default_rng(SEED), {c: "apart" for c in STAFFORDSHIRE}
    for r in sorted(regions):
        here = np.array(sorted(c for c in at if of[c] == r and c not in STAFFORDSHIRE))
        rng.shuffle(here)
        n = round(0.4 * len(here))
        out.update({c: "choose" if i < n else "test" for i, c in enumerate(here)})
    return pd.Series(out).sort_index(), pd.Series(of).sort_index()


def fifths(codes, seed=SEED) -> dict:
    c = np.array(sorted(set(codes)))
    np.random.default_rng(seed).shuffle(c)
    return {x: i % 5 for i, x in enumerate(c)}


def deviance(y, mu):
    y, mu = np.asarray(y, float), np.maximum(np.asarray(mu, float), 1e-9)
    return 2 * (np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / mu), 0) - (y - mu))


def top_share(y, rank, km, share=TOP) -> float:
    """Share of later collisions on the ``share`` of road length that a method ranks first by collisions per km."""
    o = np.argsort(-rank / km, kind="stable")
    c = np.cumsum(km[o])
    n = np.searchsorted(c, share * c[-1]) + 1
    return float(y[o[:n]].sum() / y.sum())


def predict(train, to, which, y="past"):
    """Expected number in the three past years, and its spread, by each method."""
    out = {}
    for name, f in which.items():
        mu = f(train, y, pd.concat([to, train]))
        out[name] = (mu[: len(to)], spreads(train, y, mu[len(to):], to))
    return out


METHODS = {"plain": plain, "formula": formula, "trees": trees}


def columns(s, to, p):
    """Add each method's forecast for the two later years to the table."""
    for name, (mu, k) in p.items():
        s.loc[to.index, f"{name}_mu"], s.loc[to.index, f"{name}_k"] = mu, k
        s.loc[to.index, f"{name}_blend"] = blend(to.past, mu, k)[0] * 2 / 3
        s.loc[to.index, f"{name}_alone"] = mu * 2 / 3


def scores(s, names):
    y, km = s.later.to_numpy(), s.km.to_numpy()
    out = {}
    for m in names:
        v = s[m].to_numpy()
        out[m] = {"deviance_a_thousand": float(deviance(y, v).mean() * 1000), "top_5pct_of_length_holds": top_share(y, v, km), "total_against_real": float(v.sum() / y.sum())}
    past = s.past.to_numpy() * 2 / 3
    noise = np.random.default_rng(0).random(len(s)) * 1e-6  # roads with the same record are taken in random order
    out["past_record"] = {"deviance_a_thousand": None, "top_5pct_of_length_holds": top_share(y, past + noise * km, km), "total_against_real": float(past.sum() / y.sum())}
    return out


def gain(s, a, b, draws=500, seed=0):
    """How much lower the deviance of b is than that of a, in % of a, with a 95% range by drawing authorities again."""
    d = pd.DataFrame({"g": s.authority_code, "a": deviance(s.later, s[a]), "b": deviance(s.later, s[b])}).groupby("g")[["a", "b"]].sum().to_numpy()
    pick = np.random.default_rng(seed).integers(0, len(d), (draws, len(d)))
    t = d[pick].sum(axis=1)
    g = 1 - t[:, 1] / t[:, 0]
    return {"by": float(1 - d[:, 1].sum() / d[:, 0].sum()), "range_95pct": [float(x) for x in np.percentile(g, [2.5, 97.5])], "authorities_better": int((d[:, 1] < d[:, 0]).sum()), "authorities": len(d)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw, t0 = ap.parse_args().raw, time.time()
    s = load(raw, range(2021, 2024))
    part, region = split(raw, s)
    s = s[s.authority_code.map(part) == "choose"].copy()
    print(f"{len(s):,} stretches in {s.authority_code.nunique()} authorities to choose on, {s.past.sum():,} past and {s.later.sum():,} later collisions, {time.time() - t0:.0f} s", flush=True)
    five = s.authority_code.map(fifths(s.authority_code.unique()))
    for i in range(5):
        train, to = s[five != i], s[five == i]
        columns(s, to, predict(train, to, METHODS))
        print(f"fifth {i + 1}, {time.time() - t0:.0f} s", flush=True)
    names = [f"{m}_{k}" for m in METHODS for k in ("alone", "blend")]
    out = {"authorities": part.to_dict(), "region": region.to_dict(), "stretches": len(s), "scores": scores(s, names)}
    out["formula_against_plain"], out["trees_against_formula"] = gain(s, "plain_blend", "formula_blend"), gain(s, "formula_blend", "trees_blend")
    clear = lambda g: g["by"] >= 0.02 and g["range_95pct"][0] > 0  # noqa: E731
    out["picked"] = "trees" if clear(out["trees_against_formula"]) and clear(out["formula_against_plain"]) else "formula" if clear(out["formula_against_plain"]) else "plain"
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/choice.json").write_text(json.dumps(out, indent=1) + "\n")
    print(pd.DataFrame(out["scores"]).T.round(4))
    print(out["formula_against_plain"], out["trees_against_formula"], out["picked"], sep="\n")
    print(s.groupby("group")[["plain_k", "formula_k", "trees_k"]].median().round(2))
    print(f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
