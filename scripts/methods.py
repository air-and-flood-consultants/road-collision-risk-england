"""The ways to say how many collisions to expect on a stretch. Shared by evaluate.py and build_data.py."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from road_collision_risk.model import KINDS, TOWN, fit_spread  # noqa: E402

STAFFORDSHIRE = ("E10000028", "E06000021")
"""Staffordshire and Stoke-on-Trent. DfT says that this police force did not send in all its collisions from 2017 to 2023."""
GROUPS = [*KINDS[:7], "roundabout", "roundabout on a main road", "slip road"]


def load(raw: Path, traffic_years) -> pd.DataFrame:
    s = pd.read_parquet(raw / "work/stretches.parquet")
    c = pd.read_parquet(raw / "work/collisions.parquet", columns=["stretch", "collision_year", "collision_severity"])
    c = c[c.stretch >= 0]
    n = len(s)
    for y in range(2021, 2026):
        s[f"y{y}"] = np.bincount(c.stretch[c.collision_year == y], minlength=n)
    bad = c[c.collision_severity <= 2]
    s["past_serious"] = np.bincount(bad.stretch[bad.collision_year <= 2023], minlength=n)
    s["later_serious"] = np.bincount(bad.stretch[bad.collision_year >= 2024], minlength=n)
    s["past"], s["later"] = s.y2021 + s.y2022 + s.y2023, s.y2024 + s.y2025
    z = np.load(raw / "work/authority.npz")
    s["authority_code"], s["authority_name"] = z["codes"][s.authority - 1], z["names"][s.authority - 1]
    t = pd.read_parquet(raw / "work/traffic.parquet")
    s["traffic"] = t[[str(y) for y in traffic_years]].mean(axis=1).reindex(s.index)
    s["town"] = s.postcodes_500m >= TOWN
    main_ring = (s.kind == 7) & (s.of <= 2)
    s["group"] = np.where(main_ring, 8, np.where(s.kind == 8, 9, s.kind))
    s["km"] = np.maximum(s.metres, 20) / 1000
    return s


KEEP = ["authority_code", "authority_name", "number", "name", "kind", "group", "town", "e", "n", "km", "past", "later", "past_serious", "later_serious"]
"""What the scoring needs. The files in <folder>/work stay small that way."""


def readings(s: pd.DataFrame) -> np.ndarray:
    """The same readings for the formula and for the trees."""
    has = s.traffic.notna()
    per = lambda k: np.log1p(s[k] / s.km.clip(lower=0.1))  # noqa: E731
    cols = {
        "log_km": np.log(s.km), "town": s.town, "log_postcodes_300m": np.log1p(s.postcodes_300m), "log_postcodes_2km": np.log1p(s.postcodes_2km), "junctions": np.log1p(s.junctions), "junctions_a_km": per("junctions"), "meets_main": np.log1p(s.meets_main),
        "meets_roundabout": np.log1p(s.meets_roundabout), "dead_ends": np.minimum(s.dead_ends, 2), "bends": np.log1p(s.turn.clip(upper=5000)), "dual": s.dual, "has_traffic": has, "log_traffic": np.log(s.traffic.fillna(1).clip(lower=1)), "of": s.of,
    }
    return np.column_stack([np.asarray(v, np.float32) for v in cols.values()])


NAMES = ["log_km", "town", "log_postcodes_300m", "log_postcodes_2km", "junctions", "junctions_a_km", "meets_main", "meets_roundabout", "dead_ends", "bends", "dual", "has_traffic", "log_traffic", "of"]


def plain(train: pd.DataFrame, y: str, to: pd.DataFrame) -> np.ndarray:
    """Average per km for the kind of road in town or country. For a roundabout, the average for one roundabout."""
    each = lambda s: np.where(np.isin(s.group, [7, 8]), 1.0, s.km)  # noqa: E731
    a, b = np.bincount(_cell(train), train[y], 20), np.bincount(_cell(train), each(train), 20)
    return ((a + 0.5) / np.maximum(b, 1e-9))[_cell(to)] * each(to)


def _cell(s: pd.DataFrame) -> np.ndarray:
    """Kind of road, in town or country, as one number."""
    return s.group.to_numpy().astype(int) * 2 + s.town.to_numpy()


def _fit(X, y, start, ridge=1.0, rounds=30):
    b = start
    for _ in range(rounds):
        mu = np.exp(np.clip(X @ b, -15, 8))
        w = mu
        step = np.linalg.solve((X * w[:, None]).T @ X + ridge * np.diag([0.0] + [1.0] * (X.shape[1] - 1)), X.T @ (y - mu) - ridge * np.r_[0.0, b[1:]])
        b = b + np.clip(step, -2, 2)
        if np.abs(step).max() < 1e-5:
            break
    return b


def formula(train: pd.DataFrame, y: str, to: pd.DataFrame, use=None) -> np.ndarray:
    """A log-linear formula of the same readings the trees get, fitted for each kind of road. ``use`` keeps only some of the readings."""
    out = np.zeros(len(to))
    A, B = readings(train).astype(float), readings(to).astype(float)
    if use is not None:
        A, B = (x[:, [NAMES.index(u) for u in use]] for x in (A, B))
    for g in range(len(GROUPS)):
        a, b = (train.group == g).to_numpy(), (to.group == g).to_numpy()
        if not b.any():
            continue
        m, sd = A[a].mean(axis=0), A[a].std(axis=0)
        ok = sd > 1e-6
        X = np.column_stack([np.ones(a.sum()), (A[a][:, ok] - m[ok]) / sd[ok]])
        t = train[y].to_numpy(float)[a]
        w = _fit(X, t, np.r_[np.log(t.mean() + 1e-9), np.zeros(ok.sum())])
        # no road is judged on a reading outside those the formula has seen
        Z = np.clip(B[b][:, ok], A[a][:, ok].min(axis=0), A[a][:, ok].max(axis=0))
        out[b] = np.exp(np.clip(np.column_stack([np.ones(b.sum()), (Z - m[ok]) / sd[ok]]) @ w, -15, 8))
    return out


def trees(train: pd.DataFrame, y: str, to: pd.DataFrame, depth=5, rounds=300, eta=0.08, seed=0) -> np.ndarray:
    import xgboost as xgb

    G = lambda s: np.column_stack([readings(s), s.group])  # noqa: E731
    d = xgb.DMatrix(G(train), train[y].to_numpy(float), base_margin=np.log(plain(train, y, train)))
    p = {"objective": "count:poisson", "max_depth": depth, "eta": eta, "min_child_weight": 30, "subsample": 0.7, "colsample_bytree": 0.7, "tree_method": "hist", "max_bin": 128, "seed": seed, "nthread": 2, "max_delta_step": 0.7}
    m = xgb.train(p, d, rounds)
    return m.predict(xgb.DMatrix(G(to), base_margin=np.log(plain(train, y, to)))).astype(float)


def level(s: pd.DataFrame, y: str, mu: np.ndarray, apart: bool = False) -> np.ndarray:
    """The record of the road's own authority over its expected number, for all its roads together. 50 collisions added to both keep a small
    authority from swinging. ``apart`` takes main roads and other roads each for themselves."""
    # as whole numbers: in the one byte they are stored in, 129 x 2 would be 2, and two authorities would become one
    key = s.authority.to_numpy().astype(int) * 2 + (np.isin(s.group, [0, 1, 2, 8]) if apart else 0)
    a, b = np.bincount(key, s[y], 512), np.bincount(key, mu, 512)
    return ((a + 50) / (b + 50))[key]


def forecasts(train: pd.DataFrame, to: pd.DataFrame, which: dict, y: str = "past", local: bool = True) -> dict:
    """For each method the expected number and its spread, as it is and with the local level ("_local")."""
    out = {}
    for name, f in which.items():
        mu = f(train, y, pd.concat([to, train]))
        a, b = mu[: len(to)], mu[len(to):]
        out[name] = (a, spreads(train, y, b, to))
        kinds = {"_local": False, "_local_apart": True} if name == "formula" else {"_local": False}
        for end, apart in kinds.items() if local else ():
            out[name + end] = (a * level(to, y, a, apart), spreads(train, y, b * level(train, y, b, apart), to))
    return out


def spreads(s: pd.DataFrame, y: str, mu: np.ndarray, to: pd.DataFrame) -> np.ndarray:
    """How far roads of one kind spread around their expected number, in town and in the country."""
    k, v, cell = np.full(20, 2.0), s[y].to_numpy(), _cell(s)
    for c in np.unique(cell):
        m = cell == c
        if m.sum() > 200:
            k[c] = fit_spread(v[m], mu[m])
    return k[_cell(to)]
