"""Read OS Open Roads in strips and keep the roads of England, in a form that fits in memory.

    python scripts/read_roads.py --raw <folder>

<folder>/work/links.npz       every link: its two ends, class, number, name, length, bends, authority, and its line in whole decimetres
<folder>/work/authority.npz   which highway authority looks after each 100 m square
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
import shapely.geometry
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.ndimage import distance_transform_edt

SIDE, ROWS, COLS = 100, 6600, 6600
WATER = 3000
TEXT = ["road_classification", "road_function", "form_of_way", "road_classification_number", "name_1"]
HEAD = {0: 8, 1: 40, 2: 56, 3: 56, 4: 72}
"""Bytes before the line itself in a GeoPackage geometry, by the kind of box it carries."""


def authorities(raw: Path) -> tuple[np.ndarray, list[str], list[str]]:
    """Squares of 100 m, row 0 in the south. 0 is outside England, else the place in the list of names plus one."""
    f = sorted(json.loads((raw / "authorities.geojson").read_text())["features"], key=lambda x: x["properties"]["CTYUA24CD"])
    # the largest first, so that a city inside a county is drawn on top of it: the outline of Nottinghamshire has no hole for Nottingham
    order = sorted(range(len(f)), key=lambda i: -shapely.geometry.shape(f[i]["geometry"]).area)
    grid = rasterize([(f[i]["geometry"], i + 1) for i in order], out_shape=(ROWS, COLS), transform=from_origin(0, ROWS * SIDE, SIDE, SIDE), dtype="uint8")[::-1]
    empty = [x["properties"]["CTYUA24NM"] for i, x in enumerate(f) if not (grid == i + 1).any()]
    if empty:
        raise SystemExit(f"no squares for {empty}")
    grid = over_water(grid, raw)
    return grid, [x["properties"]["CTYUA24CD"] for x in f], [x["properties"]["CTYUA24NM"] for x in f]


def over_water(grid: np.ndarray, raw: Path) -> np.ndarray:
    """The outlines stop where the tide comes in, so Tower Bridge would belong to nobody. Water within WATER of England, and no nearer to Wales or
    Scotland, goes to the nearest authority."""
    near = json.loads((raw / "neighbours.geojson").read_text())["features"]
    other = rasterize([(x["geometry"], 1) for x in near], out_shape=(ROWS, COLS), transform=from_origin(0, ROWS * SIDE, SIDE, SIDE), dtype="uint8")[::-1]
    there = distance_transform_edt(other == 0).astype(np.float32)
    far, (row, col) = distance_transform_edt(grid == 0, return_indices=True)
    fill = (grid == 0) & (other == 0) & (far * SIDE <= WATER) & (far <= there)
    out = grid.copy()
    out[fill] = grid[row[fill], col[fill]]
    return out


def bends(xy: np.ndarray, start: np.ndarray, many: np.ndarray) -> np.ndarray:
    """All the turning along each line, in degrees. A straight road has 0, a right-angled corner adds 90."""
    d = np.diff(xy, axis=0)
    way = np.arctan2(d[:, 1], d[:, 0])
    turn = np.abs((np.diff(way) + np.pi) % (2 * np.pi) - np.pi)
    owner = np.repeat(np.arange(len(start)), many)
    ok = owner[:-2] == owner[2:]
    return np.degrees(np.bincount(owner[:-2][ok], turn[ok], len(start)))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw, t0 = ap.parse_args().raw, time.time()
    (raw / "work").mkdir(exist_ok=True)
    grid, codes, names = authorities(raw)
    np.savez_compressed(raw / "work/authority.npz", grid=grid, codes=np.array(codes), names=np.array(names))
    print(f"{len(names)} authorities, {(grid > 0).sum() / 100:,.0f} km2", flush=True)

    db = sqlite3.connect(raw / "openroads.gpkg")
    last = db.execute("select max(rowid) from road_link").fetchone()[0]
    parts, step = [], 250_000
    for lo in range(0, last + 1, step):
        rows = db.execute(f"select {', '.join(TEXT)}, trunk_road, start_node, end_node, geometry from road_link where rowid > ? and rowid <= ?", (lo, lo + step)).fetchall()
        if not rows:
            continue
        d = pd.DataFrame(rows, columns=[*TEXT, "trunk", "a", "b", "geometry"])
        lines = shapely.from_wkb(np.array([g[HEAD[(g[3] >> 1) & 7]:] for g in d.pop("geometry")], dtype=object))
        xy, owner = shapely.get_coordinates(lines, return_index=True)
        many = np.bincount(owner, minlength=len(d))
        start = np.concatenate([[0], np.cumsum(many)[:-1]])
        mid = xy[start + many // 2]
        row, col = (mid[:, 1] // SIDE).astype(int), (mid[:, 0] // SIDE).astype(int)
        ok = (row >= 0) & (row < ROWS) & (col >= 0) & (col < COLS)
        d["authority"] = np.where(ok, grid[np.clip(row, 0, ROWS - 1), np.clip(col, 0, COLS - 1)], 0).astype(np.uint8)
        d["metres"], d["turn"], d["many"] = shapely.length(lines).astype(np.float32), bends(xy, start, many).astype(np.float32), many.astype(np.int32)
        keep = (d.authority > 0).to_numpy()
        parts.append((d[keep], np.round(xy[keep[owner]] * 10).astype(np.int32)))
        print(f"{min(lo + step, last):,} of {last:,} links, {sum(len(p) for p, _ in parts):,} in England, {time.time() - t0:.0f} s", flush=True)
    d = pd.concat([p for p, _ in parts], ignore_index=True)
    xy = np.concatenate([x for _, x in parts])
    del parts
    out = {"xy": xy, "many": d.many.to_numpy(), "metres": d.metres.to_numpy(), "turn": d.turn.to_numpy(), "authority": d.authority.to_numpy()}
    out["trunk"] = d.trunk.isin([1, True, "true", "1"]).to_numpy()
    for k in TEXT:
        c = d[k].fillna("").astype("category")
        out[k], out[k + "_words"] = c.cat.codes.to_numpy().astype(np.int32), np.array(c.cat.categories, dtype=str)
    node, _ = pd.factorize(pd.concat([d.a, d.b], ignore_index=True))
    out["a"], out["b"] = node[: len(d)].astype(np.int32), node[len(d):].astype(np.int32)
    np.savez_compressed(raw / "work/links.npz", **out)
    print(f"{len(d):,} links, {d.metres.sum() / 1e3:,.0f} km, {node.max() + 1:,} junctions and ends, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
