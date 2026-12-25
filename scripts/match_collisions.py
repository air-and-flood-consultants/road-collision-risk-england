"""Put every recorded injury collision on a stretch of road, and every stretch of main road beside a traffic count.

    python scripts/match_collisions.py --raw <folder>

<folder>/work/collisions.parquet   one row for each collision in England, with its stretch (-1 where no road is near enough)
<folder>/work/traffic.parquet      vehicles a day for each stretch that has a count point of its own road number near by, by year
"""

from __future__ import annotations

import argparse
import json
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import shapely

NEAR, FAR = 50.0, 100.0
"""Metres. A road of the class the police named is looked for up to FAR, any other road up to NEAR."""
CLASS = {1: "M", 2: "A(M)", 3: "A", 4: "B", 5: "C", 6: "U"}
TRAFFIC_KM = 5.0


def match(raw: Path, t0: float):
    use = ["collision_index", "collision_year", "location_easting_osgr", "location_northing_osgr", "police_force", "collision_severity", "date", "local_authority_highway_current", "local_authority_ons_district", "first_road_class", "first_road_number", "junction_detail", "speed_limit", "urban_or_rural_area"]
    c = pd.read_csv(raw / "collisions.csv", usecols=use, low_memory=False)
    said = {"great_britain": len(c)}
    c = c[c.local_authority_ons_district.astype(str).str.startswith("E")].copy()
    said["england"] = len(c)
    c = c[c.location_easting_osgr.notna()].reset_index(drop=True)
    said["england_with_a_position"] = len(c)
    z = np.load(raw / "work/parts.npz")
    edge = np.concatenate([[0], np.cumsum(z["many"])])
    lines = shapely.linestrings(z["xy"] / 10.0, indices=np.repeat(np.arange(len(z["many"])), z["many"]))
    tree = shapely.STRtree(lines)
    print(f"{len(lines):,} lines in the tree, {time.time() - t0:.0f} s", flush=True)
    kind, number = z["kind"], z["numbers"][z["number"]]
    letter = np.array(["M", "A", "A", "B", "C", "U", "U"])[kind]
    motor = np.char.endswith(number.astype(str), "(M)")
    words = pd.factorize(number)[1]
    code = pd.Series(range(len(words)), index=words)
    part_code = code.reindex(number).to_numpy()
    # the road the police named: "A2", "M25", "A1(M)", "B2163"; nothing for C and unclassified roads
    k = c.first_road_class.map(CLASS).fillna("U")
    num = c.first_road_number.where(c.first_road_number > 0, 0).astype(int).astype(str)
    named = np.where(k == "M", "M" + num, np.where(k == "A(M)", "A" + num + "(M)", np.where(k == "A", "A" + num, np.where(k == "B", "B" + num, ""))))
    want = pd.Series(named).where(named != "").map(code).fillna(-1).astype(int).to_numpy()  # C and unclassified roads have no number to look for
    want_letter = np.where(np.isin(k, ["M", "A(M)"]), "M", k)
    p = shapely.points(c.location_easting_osgr, c.location_northing_osgr)
    stretch, how, metres = np.full(len(c), -1), np.zeros(len(c), np.int8), np.full(len(c), np.nan)
    for lo in range(0, len(c), 50_000):
        i, j = tree.query(p[lo: lo + 50_000], predicate="dwithin", distance=FAR)
        i = i + lo
        far = shapely.distance(p[i], lines[j])
        same_number = (want[i] >= 0) & (part_code[j] == want[i])
        minor = np.isin(want_letter[i], ["C", "U"])
        same_class = np.where(minor, np.isin(letter[j], ["C", "U"]), letter[j] == want_letter[i])
        # 1 the road the police named, 2 a road of the class they named, 3 the nearest road of any class
        rank = np.where(same_number, 1, np.where(same_class & (far <= NEAR), 2, np.where(far <= NEAR, 3, 9)))
        q = pd.DataFrame({"i": i, "j": j, "far": far, "rank": rank})
        q = q[q["rank"] < 9].sort_values(["i", "rank", "far", "j"]).drop_duplicates("i")
        stretch[q.i], how[q.i], metres[q.i] = z["stretch"][q.j], q["rank"], q.far
    c["stretch"], c["how"], c["metres"] = stretch, how, metres
    c.columns = [x.replace("location_easting_osgr", "e").replace("location_northing_osgr", "n") for x in c.columns]
    c["month"] = pd.to_datetime(c.date, dayfirst=True).dt.month
    c.to_parquet(raw / "work/collisions.parquet")
    said["matched"] = int((stretch >= 0).sum())
    print(json.dumps(said), f"{time.time() - t0:.0f} s", flush=True)
    names = {0: "no road near enough", 1: "the road the police named", 2: "a road of the class they named", 3: "the nearest road, of another class"}
    print(pd.crosstab(c.first_road_class, c.how.map(names)))
    print(c.groupby("how").metres.describe(percentiles=[0.5, 0.9, 0.95]).round(1))
    return said


def traffic(raw: Path, t0: float):
    z = zipfile.ZipFile(raw / "aadf.zip")
    use = ["count_point_id", "year", "region_ons_code", "road_name", "road_category", "easting", "northing", "estimation_method", "link_length_km", "all_motor_vehicles"]
    a = pd.read_csv(z.open(z.namelist()[0]), usecols=use, engine="pyarrow")
    a = a[a.region_ons_code.astype(str).str.startswith("E") & (a.year >= 2021) & (a.all_motor_vehicles > 0)]
    w = a.pivot_table(index="count_point_id", columns="year", values="all_motor_vehicles")
    w.columns = [str(x) for x in w.columns]
    at = a.sort_values(["count_point_id", "year"]).drop_duplicates("count_point_id", keep="last").set_index("count_point_id")
    w = w.join(at[["road_name", "easting", "northing"]])
    s = pd.read_parquet(raw / "work/stretches.parquet", columns=["number", "e", "n", "kind"])
    s = s[s.number != ""]
    out = []
    from scipy.spatial import cKDTree

    points = dict(list(w.groupby("road_name")))
    for road, g in s.groupby("number"):
        q = points.get(road)
        if q is None:
            continue
        far, near = cKDTree(q[["easting", "northing"]]).query(g[["e", "n"]])
        r = q.iloc[near].reset_index()
        r.index, r["km"] = g.index, far / 1000
        out.append(r[r.km <= TRAFFIC_KM])
    out = pd.concat(out).sort_index()
    out.to_parquet(raw / "work/traffic.parquet")
    print(f"{len(w):,} count points, {len(out):,} of {len(s):,} numbered stretches have one of their own road within {TRAFFIC_KM:.0f} km, {time.time() - t0:.0f} s")
    print(out.join(s.kind).groupby("kind").km.describe(percentiles=[0.5, 0.9]).round(2))
    print(s.assign(has=s.index.isin(out.index)).groupby("kind").has.mean().round(3))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw, t0 = ap.parse_args().raw, time.time()
    traffic(raw, t0)
    said = match(raw, t0)
    (raw / "work/matched.json").write_text(json.dumps(said))


if __name__ == "__main__":
    main()
