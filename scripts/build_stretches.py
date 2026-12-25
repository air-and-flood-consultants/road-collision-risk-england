"""Join the links of a road into stretches of about 1 km, and measure what each stretch is like.

    python scripts/build_stretches.py --raw <folder>

<folder>/work/stretches.parquet   one row for each stretch
<folder>/work/parts.npz           the lines that make up each stretch

The rules, in order:
1. Links of the same class, number and name are one road where exactly two of them meet.
2. All links of one roundabout are one stretch. Slip roads are kept apart from the road they leave.
3. A road over 1.5 km is cut into equal pieces of about 1 km.
4. The two sides of a dual carriageway or motorway are one stretch.
5. A piece under 100 m joins the longest piece of the same road that it touches.
"""

from __future__ import annotations

import argparse
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.csv as pc
from scipy.ndimage import uniform_filter
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

KINDS = ["motorway", "trunk A road", "A road", "B road", "C road", "unclassified road", "local road", "roundabout", "slip road"]
CUT, PIECE, SHORT, SIDES = 1500.0, 1000.0, 100.0, 60.0
"""Metres: cut a road longer than this, into pieces of about this; join pieces shorter than this; the two sides of a dual carriageway are at most this far apart."""


def groups(n: int, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return connected_components(coo_matrix((np.ones(len(a), bool), (a, b)), shape=(n, n)), directed=False)[1]


def walk(first: int, nb: list, nbend: list, size: int):
    """The links of one road from end to end, and whether each is drawn backwards."""
    at, enter, out = first, 0 if nb[first][0] < 0 else 1, []
    for _ in range(size):
        out.append((at, enter == 1))
        leave = 1 - enter
        at, enter = nb[at][leave], nbend[at][leave]
        if at < 0 or at == first:
            break
    return out


def cut(xy: np.ndarray, at: np.ndarray) -> list[np.ndarray]:
    """One line cut at these distances from its start."""
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))])
    p = np.column_stack([np.interp(at, d, xy[:, k]) for k in (0, 1)])
    edge = np.searchsorted(d, at)
    out, start, lo = [], xy[:1], 1
    for q, i in zip(p, edge):
        out.append(np.vstack([start, xy[lo:i], q]))
        start, lo = q[None], i
    out.append(np.vstack([start, xy[lo:]]))
    return out


def fine(xy: np.ndarray, most: float = 50.0) -> np.ndarray:
    """The same line with a point at least every ``most`` metres."""
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))])
    at = np.unique(np.concatenate([d, np.linspace(0, d[-1], int(d[-1] // most) + 2)]))
    if len(at) < 2:  # a link of no length: both its ends are the same point
        return xy[[0, -1]]
    return np.column_stack([np.interp(at, d, xy[:, k]) for k in (0, 1)])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw, t0 = ap.parse_args().raw, time.time()
    say = lambda *x: print(f"{time.time() - t0:5.0f} s", *x, flush=True)  # noqa: E731
    z = np.load(raw / "work/links.npz")
    L = {k: z[k] for k in z.files}
    word = lambda k: L[k + "_words"][L[k]]  # noqa: E731
    function, form, cls = word("road_function"), word("form_of_way"), word("road_classification")
    out_of_reach = np.isin(function, ["Restricted Local Access Road", "Secondary Access Road"]) | np.isin(form, ["Guided Busway"])
    say(f"left out: {out_of_reach.sum():,} links, {L['metres'][out_of_reach].sum() / 1e3:,.0f} km of private drives, back alleys and busways")
    use = np.flatnonzero(~out_of_reach)
    start = np.concatenate([[0], np.cumsum(L["many"])[:-1]])[use]
    many = L["many"][use]
    XY = L["xy"]
    line = lambda i: XY[start[i]: start[i] + many[i]] / 10.0  # noqa: E731
    function, form, cls = function[use], form[use], cls[use]
    kind = np.select([cls == "Motorway", (cls == "A Road") & L["trunk"][use], cls == "A Road", cls == "B Road", cls == "Classified Unnumbered", cls == "Unclassified"], range(6), 6)
    ring, slip = form == "Roundabout", form == "Slip Road"
    dual = np.isin(form, ["Dual Carriageway"]) & ~ring & ~slip
    number, name = L["road_classification_number"][use], L["name_1"][use]
    metres, turn, authority = L["metres"][use], L["turn"][use], L["authority"][use]
    A, B, n = L["a"][use], L["b"][use], len(use)
    say(pd.crosstab(np.array(KINDS)[kind], form, metres / 1000, aggfunc="sum").fillna(0).round(0).to_string())

    # rule 1 and 2
    road, _ = pd.factorize(pd.MultiIndex.from_arrays([np.where(ring, 8, np.where(slip, 9, kind)), np.where(ring, -1, number), np.where(ring, -1, name)]))
    ends = pd.DataFrame({"node": np.concatenate([A, B]), "road": np.tile(road, 2), "link": np.tile(np.arange(n), 2), "end": np.repeat([0, 1], n)})
    ends = ends.sort_values(["node", "road", "link", "end"], ignore_index=True)
    new = (ends.node.diff().ne(0) | ends.road.diff().ne(0)).to_numpy()
    g = np.cumsum(new) - 1
    size = np.bincount(g)
    first = np.flatnonzero(new)[size == 2]
    link, end = ends.link.to_numpy(), ends.end.to_numpy()
    i, j = link[first], link[first + 1]
    ok = (i != j) & ~ring[i]
    i, j, ei, ej = i[ok], j[ok], end[first][ok], end[first + 1][ok]
    nb, nbend = np.full((n, 2), -1, np.int32), np.zeros((n, 2), np.int8)
    nb[i, ei], nbend[i, ei], nb[j, ej], nbend[j, ej] = j, ej, i, ei
    same = np.flatnonzero(~new & ring[link])
    chain = groups(n, np.concatenate([i, link[same - 1]]), np.concatenate([j, link[same]]))
    long = np.bincount(chain, metres)
    say(f"{n:,} links, {chain.max() + 1:,} roads between junctions of the same road, {(long > CUT).sum():,} over {CUT:.0f} m")
    degree = np.bincount(np.concatenate([A, B]), minlength=int(max(A.max(), B.max())) + 1)
    junction = degree >= 3

    # rule 3: pieces[i] are (piece, line) for each part; a part is a link or a bit of one
    order = np.argsort(chain, kind="stable")
    edge = np.concatenate([[0], np.cumsum(np.bincount(chain))])
    part_link, part_piece, part_xy, pieces = [], [], [], 0
    piece_chain = []
    whole = long[chain] <= CUT
    code, u = pd.factorize(chain[whole], sort=True)
    piece_of_link = np.full(n, -1)
    piece_of_link[whole] = code
    pieces, piece_chain = len(u), [u]
    metre, to_, end_ = metres.astype(float).tolist(), nb.tolist(), nbend.tolist()
    for c in np.flatnonzero(long > CUT).tolist():
        links = order[edge[c]: edge[c + 1]]
        loose = links[(nb[links] < 0).any(axis=1)]
        way = walk(int(loose[0] if len(loose) else links[0]), to_, end_, len(links))
        k = max(2, round(long[c] / PIECE))
        each, done = float(long[c]) / k, 0.0
        for at, back in way:
            xy, m = line(at), metre[at]
            if back:
                xy = xy[::-1]
            now = min(int((done + 1) / each), k - 1)  # the piece this link starts in
            here = [q * each - done for q in range(now + 1, k) if q * each < done + m - 1]
            for q, bit in enumerate(cut(xy, np.array(here)) if here else [xy]):
                part_link.append(at), part_piece.append(pieces + now + q), part_xy.append(bit)
            done += m
        pieces += k
        piece_chain.append(np.full(k, c))
    piece_chain = np.concatenate(piece_chain)
    say(f"{pieces:,} pieces, {len(part_link):,} links in roads that were cut")

    # every part in one flat list
    rest = np.flatnonzero(whole)
    bit_m = np.array([np.hypot(*np.diff(x, axis=0).T).sum() for x in part_xy], np.float32)
    real = bit_m > 0.05  # a cut that falls on a corner can leave a bit of no length
    PL = np.concatenate([rest, np.array(part_link, int)[real]])
    PP = np.concatenate([piece_of_link[rest], np.array(part_piece, int)[real]])
    P = [line(x) for x in rest] + [x for x, r in zip(part_xy, real) if r]
    long_part = np.concatenate([metres[rest], bit_m[real]])
    del part_xy
    say(f"{len(P):,} parts")

    # rule 4
    two = dual[PL] & (number[PL] > 0)
    t = pd.DataFrame({"part": np.flatnonzero(two), "piece": PP[two], "number": number[PL[two]], "kind": kind[PL[two]], "m": long_part[two]})
    t["chain"] = piece_chain[t.piece]
    second = np.zeros(len(P), bool)
    extra_parts, extra_link, extra_piece = [], [], []
    drop = np.zeros(len(P), bool)
    joined = 0
    for _, g in t.groupby(["number", "kind"]):
        tree_xy, tree_piece, tree, pending = [], [], None, 0
        sizes = g.groupby("chain").m.sum().sort_index().sort_values(ascending=False, kind="stable")
        by = dict(list(g.groupby("chain")))
        for c in sizes.index:
            q = by[c]
            pts = [fine(P[p]) for p in q.part]
            if tree_xy:
                if pending:
                    tree, all_piece, pending = cKDTree(np.vstack(tree_xy)), np.concatenate(tree_piece), 0
                mids = [(x[1:] + x[:-1]) / 2 for x in pts]
                far, near = tree.query(np.vstack(mids), distance_upper_bound=SIDES)
                near_ok = np.isfinite(far)
                if near_ok.mean() >= 0.6:
                    joined += 1
                    to = np.where(near_ok, all_piece[np.minimum(near, len(all_piece) - 1)], -1)
                    o = 0
                    for p, x in zip(q.part, pts):
                        w = to[o: o + len(x) - 1].copy()
                        o += len(x) - 1
                        good = w >= 0
                        if not good.any():
                            w[:] = to[to >= 0][0]
                        elif not good.all():  # a gap takes the piece beside it
                            w = w[good][np.searchsorted(np.flatnonzero(good), np.arange(len(w))).clip(0, good.sum() - 1)]
                        turns = np.concatenate([[0], np.flatnonzero(np.diff(w)) + 1, [len(w)]])
                        drop[p] = True
                        for s, e in zip(turns[:-1], turns[1:]):
                            extra_parts.append(x[s: e + 1]), extra_link.append(PL[p]), extra_piece.append(w[s])
                    continue
            tree_xy += pts
            tree_piece += [np.full(len(x), pc_) for x, pc_ in zip(pts, q.piece)]
            pending = 1
    keep = np.flatnonzero(~drop)
    P = [P[k] for k in keep] + extra_parts
    second = np.concatenate([np.zeros(len(keep), bool), np.ones(len(extra_parts), bool)])
    PL, PP = np.concatenate([PL[keep], np.array(extra_link, int)]), np.concatenate([PP[keep], np.array(extra_piece, int)])
    long_part = np.concatenate([long_part[keep], np.array([np.hypot(*np.diff(x, axis=0).T).sum() for x in extra_parts], np.float32)])
    say(f"{joined:,} second sides joined to the first, {len(P):,} parts")

    # rule 5
    main_m = np.bincount(PP, np.where(second, 0, long_part), pieces)
    lead = pd.DataFrame({"piece": PP, "link": PL}).drop_duplicates("piece").set_index("piece").link.reindex(range(pieces))
    alive = lead.notna().to_numpy()
    lead = lead.fillna(0).astype(int).to_numpy()
    own = pd.DataFrame({"kind": kind[lead], "number": number[lead], "name": name[lead]})
    own["road"], _ = pd.factorize(pd.MultiIndex.from_arrays([own.kind, own.number, np.where(own.number > 0, -1, own.name)]))
    plain = alive & ~ring[lead] & ~slip[lead]
    touch = pd.DataFrame({"node": np.concatenate([A[PL], B[PL]]), "piece": np.tile(PP, 2)}).drop_duplicates()
    touch = touch[plain[touch.piece]]
    touch["road"], touch["m"] = own.road.to_numpy()[touch.piece], main_m[touch.piece]
    best = touch.sort_values(["node", "road", "m", "piece"], ascending=[True, True, False, True]).drop_duplicates(["node", "road"]).rename(columns={"piece": "to", "m": "to_m"})
    small = touch[touch.m < SHORT].merge(best[["node", "road", "to", "to_m"]], on=["node", "road"])
    small = small[(small.to != small.piece) & (small.to_m >= SHORT)].sort_values(["piece", "to_m", "to"], ascending=[True, False, True]).drop_duplicates("piece")
    move = np.arange(pieces)
    move[small.piece] = small.to
    PP = move[PP]
    say(f"{len(small):,} pieces under {SHORT:.0f} m joined to the same road")

    # one row for each stretch
    ids, S = np.unique(PP, return_inverse=True)
    N = len(ids)
    moved_in = second | (move[np.arange(pieces)] != np.arange(pieces))[PP]
    total = np.bincount(S, long_part, N)
    lead_part = pd.DataFrame({"s": S, "m": long_part, "second": second, "i": np.arange(len(S))}).sort_values(["s", "second", "m", "i"], ascending=[True, True, False, True]).drop_duplicates("s").i.to_numpy()
    lead = PL[lead_part]
    share = long_part / np.maximum(metres[PL], 0.1)
    d = pd.DataFrame({"kind": np.where(ring[lead], 7, np.where(slip[lead], 8, kind[lead])).astype(np.int8), "of": kind[lead].astype(np.int8)})
    d["number"], d["name"] = L["road_classification_number_words"][number[lead]], L["name_1_words"][name[lead]]
    d["authority"] = authority[lead]
    d["metres"], d["drawn"] = np.bincount(S, np.where(second, 0, long_part), N), total
    d["dual"] = np.bincount(S, long_part * dual[PL], N) / total > 0.5
    d["turn"] = np.bincount(S, turn[PL] * np.minimum(share, 1), N) / (total / 1000)
    at = pd.DataFrame({"s": np.tile(S, 2), "node": np.concatenate([A[PL], B[PL]])}).drop_duplicates()
    d["junctions"] = np.bincount(at.s, junction[at.node], N).astype(int)
    d["dead_ends"] = np.bincount(at.s, degree[at.node] == 1, N).astype(int)
    big = np.zeros(len(degree), bool)
    numbered = kind <= 3
    big[A[numbered]] = big[B[numbered]] = True
    d["meets_main"] = np.bincount(at.s, big[at.node], N).astype(int)  # junctions with, or on, a motorway, A or B road
    round_node = np.zeros(len(degree), bool)
    round_node[A[ring]] = round_node[B[ring]] = True
    d["meets_roundabout"] = np.bincount(at.s, round_node[at.node], N).astype(int)

    # postcodes near by stand in for homes and shops
    zf = zipfile.ZipFile(raw / "onspd.zip")
    grid = np.zeros((6600, 6600), np.float32)
    with zf.open(next(x for x in zf.namelist() if x.startswith("Data/") and x.endswith("_UK.csv"))) as f:
        cols = ["doterm", "east1m", "north1m"]
        for b in pc.open_csv(f, read_options=pc.ReadOptions(block_size=1 << 25), convert_options=pc.ConvertOptions(include_columns=cols, column_types={c: "string" for c in cols}, strings_can_be_null=False)):
            q = b.to_pandas()
            q = q[(q.doterm == "") & (q.east1m != "")]
            e, k = q.east1m.astype(int).to_numpy() // 100, q.north1m.astype(int).to_numpy() // 100
            ok = (e >= 0) & (e < 6600) & (k >= 0) & (k < 6600)
            np.add.at(grid, (k[ok], e[ok]), 1)
    middle = np.array([x[len(x) // 2] if len(x) > 2 else x.mean(axis=0) for x in P])
    row, col = (middle[:, 1] // 100).astype(int).clip(0, 6599), (middle[:, 0] // 100).astype(int).clip(0, 6599)
    for side, key in ((3, "postcodes_300m"), (5, "postcodes_500m"), (21, "postcodes_2km")):
        box = uniform_filter(grid, side, mode="constant") * side * side
        d[key] = np.bincount(S, box[row, col] * long_part, N) / total
    d["e"], d["n"] = middle[lead_part].T
    d.to_parquet(raw / "work/stretches.parquet")
    many = np.array([len(x) for x in P])
    np.savez_compressed(raw / "work/parts.npz", xy=np.round(np.vstack(P) * 10).astype(np.int32), many=many, stretch=S.astype(np.int32), second=second, moved=moved_in, ring=ring[PL], slip=slip[PL], kind=kind[PL].astype(np.int8), number=number[PL], numbers=L["road_classification_number_words"], metres=long_part)
    say(f"{N:,} stretches")
    d["km"] = d.metres / 1000
    print(d.assign(kind=np.array(KINDS)[d.kind]).groupby("kind").agg(stretches=("km", "size"), km=("km", "sum"), middle_m=("metres", "median"), under_100m=("metres", lambda x: (x < 100).mean()), named=("name", lambda x: (x != "").mean()), dual=("dual", "mean")).round(2))
    print(d.metres.describe(percentiles=[0.01, 0.1, 0.5, 0.9, 0.99, 0.999]).round(0))


if __name__ == "__main__":
    main()
