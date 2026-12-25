"""Compare the methods in the authorities set apart for choosing. The test authorities are not touched.

    python scripts/choose.py --raw <folder>

Writes results/choice.json: the split, the scores and which method the rule picks.
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from methods import KEEP, ROOT, STAFFORDSHIRE, forecasts, formula, load, plain, trees
from road_collision_risk.model import blend

SEED, TOP, ENOUGH = 2026, 0.05, 0.02
METHODS = {"plain": plain, "formula": formula, "trees": trees}
NAMES = ["plain", "plain_local", "formula", "formula_local", "formula_local_apart", "trees", "trees_local"]
S = {}


def split(raw: Path) -> tuple[pd.Series, pd.Series]:
    """For each authority "choose", "test" or "apart", and its region."""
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


def columns(to: pd.DataFrame, p: dict, share: float = 2 / 3) -> pd.DataFrame:
    """Each method's expected number in the past years, its spread, and its forecasts for the later ones."""
    out = {}
    for name, (mu, k) in p.items():
        out |= {f"{name}_mu": mu, f"{name}_k": k, f"{name}_blend": blend(to.past, mu, k)[0] * share, f"{name}_alone": mu * share}
    return pd.DataFrame(out, index=to.index)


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


COMPARE = {"formula_against_plain": ("plain_blend", "formula_blend"), "trees_against_formula": ("formula_blend", "trees_blend"), "blend_against_formula_alone": ("formula_alone", "formula_blend"), "local_against_not": ("formula_blend", "formula_local_blend"),
           "formula_local_against_plain_local": ("plain_local_blend", "formula_local_blend"), "trees_local_against_formula_local": ("formula_local_blend", "trees_local_blend"), "apart_against_local": ("formula_local_blend", "formula_local_apart_blend")}


def clear(g) -> bool:
    return g["by"] >= ENOUGH and g["range_95pct"][0] > 0


def begin(raw, codes, fifth):
    s = load(raw, range(2021, 2024))
    s = s[s.authority_code.isin(codes)].copy()
    s["fifth"] = s.authority_code.map(fifth).fillna(-1).astype(int)
    S["s"] = s


def one_fifth(i):
    s = S["s"]
    to = s[s.fifth == i]
    p = columns(to, forecasts(s[s.fifth != i], to, METHODS))
    return to[KEEP].join(p)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw, t0 = ap.parse_args().raw, time.time()
    part, region = split(raw)
    codes = part.index[part == "choose"]
    with ProcessPoolExecutor(2, initializer=begin, initargs=(raw, codes, fifths(codes))) as pool:
        s = pd.concat(pool.map(one_fifth, range(5)))
    s.to_parquet(raw / "work/choose.parquet")
    print(f"{len(s):,} stretches in {s.authority_code.nunique()} authorities to choose on, {s.past.sum():,} past and {s.later.sum():,} later collisions, {time.time() - t0:.0f} s", flush=True)
    out = {"authorities": part.to_dict(), "region": region.to_dict(), "stretches": len(s), "scores": scores(s, [f"{m}_{k}" for m in NAMES for k in ("alone", "blend")])}
    out["compared"] = {k: gain(s, a, b) for k, (a, b) in COMPARE.items()}
    c = out["compared"]
    end = "_local" if clear(c["local_against_not"]) else ""
    best = "plain" if not clear(c[f"formula{end}_against_plain{end}"]) else "trees" if clear(c[f"trees{end}_against_formula{end}"]) else "formula"
    out["picked"] = best + end + ("_apart" if end and best == "formula" and clear(c["apart_against_local"]) else "")
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/choice.json").write_text(json.dumps(out, indent=1) + "\n")
    print(pd.DataFrame(out["scores"]).T.astype(float).round(4).to_string())
    for k, g in c.items():
        print(k, {a: b if isinstance(b, int) else np.round(b, 4) for a, b in g.items()})
    print("picked", out["picked"], f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
