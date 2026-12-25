"""Load the published tables."""

from __future__ import annotations

import io
import json
import lzma
import re
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
from pyproj import Transformer

YEARS = range(2021, 2026)
ROUND = 5


@lru_cache(maxsize=1)
def folder() -> Path:
    here = Path(__file__).resolve()
    for d in (here.parent / "data", here.parents[2] / "data"):
        if (d / "stretches.xz").exists():
            return d
    raise FileNotFoundError("the data folder is missing; run scripts/build_data.py")


def _whole(planes: np.ndarray) -> np.ndarray:
    """Whole numbers from their rows of bytes. The other way round is ``planes`` in scripts/build_data.py."""
    z = planes.astype(np.int64)
    z = z[0] | z[1] << 8 | z[2] << 16 | z[3] << 24
    return (z >> 1) ^ -(z & 1)


@lru_cache(maxsize=1)
def stretches() -> SimpleNamespace:
    """Every stretch, as columns, with its line in metres of the British National Grid."""
    z = np.load(io.BytesIO(lzma.decompress((folder() / "stretches.xz").read_bytes())))
    n = z["group"].size
    s = SimpleNamespace(n=n, names=np.array(z["names"].tobytes().decode().split("\n"), dtype=object), group=z["group"], of=z["of"], authority=z["authority"].astype(int))
    s.name, s.number = _whole(z["name"]), np.cumsum(_whole(z["number"]))
    s.town, s.dual = (np.unpackbits(z[k])[:n].astype(bool) for k in ("town", "dual"))
    s.metres, s.recorded, s.serious = (_whole(z[k]) for k in ("metres", "recorded", "serious"))
    s.by_year = np.stack([z[f"y{y}"] for y in YEARS])
    s.expected = np.exp((z["expected"].T.copy().view("<u2").ravel().astype(float) - 500) / 50)
    s.spread, s.spread_council = (np.exp((z[k].astype(float) - 100) / 25) for k in ("spread", "spread_council"))
    s.traffic = _whole(z["traffic"]) * 10
    in_stretch = z["in_stretch"].astype(int) if z["in_stretch"].ndim == 1 else _whole(z["in_stretch"])
    in_line = _whole(z["in_line"])
    s.x, s.y = (np.cumsum(_whole(z[k])).astype(np.int32) * ROUND for k in ("x", "y"))
    s.line_of_point = np.repeat(np.arange(len(in_line)), in_line)
    s.stretch_of_line = np.repeat(np.arange(n), in_stretch)
    s.stretch_of_point = s.stretch_of_line[s.line_of_point]
    s.first_point = np.searchsorted(s.stretch_of_point, np.arange(n + 1))
    return s


def shape_of(i: int) -> list[np.ndarray]:
    """The line or lines of one stretch."""
    s = stretches()
    a, b = s.first_point[i], s.first_point[i + 1]
    cut = np.flatnonzero(np.diff(s.line_of_point[a:b])) + 1
    return np.split(np.column_stack([s.x[a:b], s.y[a:b]]), cut)


def near(e: float, n: float, metres: float) -> tuple[np.ndarray, np.ndarray]:
    """Stretches within this distance of a point, nearest first, and how far each is."""
    s = stretches()
    # a line with a long straight side can pass close by with both its corners far off, so look 1.6 km further
    p = np.flatnonzero((np.abs(s.x - e) < metres + 1600) & (np.abs(s.y - n) < metres + 1600))
    p = p[p + 1 < len(s.x)]
    a = p[s.line_of_point[p] == s.line_of_point[p + 1]]
    one = p[(s.first_point[s.stretch_of_point[p] + 1] - s.first_point[s.stretch_of_point[p]]) == 1]
    ax, ay, bx, by = s.x[a] - e, s.y[a] - n, s.x[a + 1] - e, s.y[a + 1] - n
    dx, dy = bx - ax, by - ay
    t = np.clip(-(ax * dx + ay * dy) / np.maximum(dx * dx + dy * dy, 1e-9), 0, 1)
    far = np.concatenate([np.hypot(ax + t * dx, ay + t * dy), np.hypot(s.x[one] - e, s.y[one] - n)])
    own = np.concatenate([s.stretch_of_point[a], s.stretch_of_point[one]])
    best = pd.Series(far).groupby(own).min()
    best = best[best <= metres].reset_index().set_axis(["i", "far"], axis=1).sort_values(["far", "i"])
    return best.i.to_numpy(), best.far.to_numpy()


@lru_cache(maxsize=1)
def councils() -> pd.DataFrame:
    """Highway authorities: code, name, whole record, expected number."""
    return pd.read_csv(folder() / "councils.csv", index_col="authority")


@lru_cache(maxsize=1)
def how_good() -> dict:
    """What the test found. Written by scripts/build_data.py from results/metrics.json."""
    return json.loads((folder() / "how_good.json").read_text())


@lru_cache(maxsize=1)
def _postcodes():
    z = np.load(folder() / "postcodes.npz")
    return {k: i for i, k in enumerate(z["front"].tolist())}, np.cumsum(z["step"].astype(np.int64)), np.cumsum(z["e"].astype(np.int64)) * 100, np.cumsum(z["n"].astype(np.int64)) * 100


FULL = re.compile(r"([A-Z]{1,2}\d[A-Z\d]?)(\d)([A-Z])([A-Z])")


def looks_like_postcode(text: str) -> bool:
    """A full postcode, or the first part of one."""
    return bool(re.fullmatch(r"[A-Z]{1,2}\d[A-Z\d]?\s*(\d[A-Z]{0,2})?", str(text).strip().upper()))


def postcode(text: str) -> tuple[int, int] | None:
    """Easting and northing, to 100 m, of a full postcode in use in England, or None."""
    m = FULL.fullmatch(re.sub(r"\s", "", str(text)).upper())
    front, code, e, n = _postcodes()
    if not m or m[1] not in front:
        return None
    want = front[m[1]] * 6760 + int(m[2]) * 676 + (ord(m[3]) - 65) * 26 + ord(m[4]) - 65
    i = int(np.searchsorted(code, want))
    return (int(e[i]), int(n[i])) if i < len(code) and code[i] == want else None


@lru_cache(maxsize=1)
def _grid() -> np.ndarray:
    return np.load(folder() / "england.npz")["authority"]


def authority_at(e: float, n: float) -> int:
    """The highway authority of the 100 m square a point is in. 0 outside England."""
    if not (np.isfinite(e) and np.isfinite(n)) or min(e, n) < 0:
        return 0
    row, col, g = int(n // 100), int(e // 100), _grid()
    return int(g[row, col]) if row < g.shape[0] and col < g.shape[1] else 0


@lru_cache(maxsize=1)
def _to_grid() -> Transformer:
    return Transformer.from_crs(4326, 27700, always_xy=True)


def grid(lat: float, lon: float) -> tuple[float, float]:
    e, n = _to_grid().transform(lon, lat)
    return float(e), float(n)
