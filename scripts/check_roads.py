"""How often does a numbered road stop short, what does joining it through its own junctions change, and does a question by name pass anything over?

    python scripts/check_roads.py [numbers] [names] [names-any] [names-twice] [overlaps]

The parts can run at the same time. The first asks for 400 numbered stretches and 300 places on numbered roundabouts, picked at random, once as the tool does it and once without the slip
roads and roundabouts as links. The second asks for twice 600 stretches by name; names-any and names-twice are its two halves. The last goes to every place where two lines of one name but
another number lie on top of each other, and follows each question the answer gives. They print what they find and write nothing.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from road_collision_risk import cli, tables, tool  # noqa: E402


def without_links(got: list[int]) -> set[int]:
    """The stretches that hang together with the first one when only the road itself may lead on."""
    ends = {j: np.vstack(tables.shape_of(j)) for j in got}
    left, todo, out = set(got[1:]), [got[0]], {got[0]}
    while todo:
        p = ends[todo.pop()]
        for j in sorted(left):
            q = ends[j]
            if np.hypot(p[:, None, 0] - q[None, :, 0], p[:, None, 1] - q[None, :, 1]).min() <= tool.SAME_ROAD:
                left.discard(j), out.add(j), todo.append(j)
    return out


def main():
    cli.main(["road", "A1", "428225 556595"])  # one answer in full, to read
    s = tables.stretches()
    rng = np.random.default_rng(2026)
    numbered = s.names[s.number] != ""
    for words, pool, many in (("numbered stretches", numbered & ~np.isin(s.group, tool.RING), 400), ("numbered roundabouts", numbered & np.isin(s.group, (7, 8)), 300)):
        answered = longer = apart = verdicts = 0
        slowest, most = 0.0, []
        for a in rng.choice(np.flatnonzero(pool), many, replace=False):
            e, n = tables.shape_of(int(a))[0][0]
            t = time.time()
            try:
                r = tool.road(s.names[s.number[a]], f"{e} {n}")
            except tool.CannotAnswer:
                continue
            slowest = max(slowest, time.time() - t)
            answered += 1
            w, got = r["whole"], [x["stretch"] for x in r["stretches"]]
            apart += w["not_joined"]["stretches"] > 0
            before = sorted(without_links(got))
            if len(before) < len(got):
                longer += 1
                g = np.array(before)
                mu, k = s.expected[g], s.spread[g]
                spread = float(tool.together(mu.sum(), (mu**2 / k).sum(), (mu / k).sum(), tables.how_good()["whole_roads"]["alike"]))
                was = str(tool.verdict(tool.blend(int(s.recorded[g].sum()), float(mu.sum()), spread)[3]))
                verdicts += w["verdict"] is not None and was != w["verdict"]
                most.append((w["metres"] - int(s.metres[g].sum()), f"{w['road']} at {e} {n}: {int(s.metres[g].sum())} m, {int(s.recorded[g].sum())} recorded, {was}; now {w['metres']} m, {w['recorded']['collisions']}, {w['verdict']}"))
        print(f"{answered} of {many} {words} answered. Longer through a junction: {longer}, another verdict: {verdicts}. With pieces still apart: {apart}. Slowest answer {slowest:.1f} s.")
        for _, x in sorted(most, reverse=True)[:8]:
            print("  ", x)


def by_name(halves=(0, 1), many: int = 600):
    """Asked by name: how often does a part with another road number stay out of the sum, and does the answer name every one of them?"""
    s, rng = tables.stretches(), np.random.default_rng(5)
    judged = ~np.isin(s.authority, tables.councils().query("record_incomplete").index)
    more = (tool.verdict(tool.blend(s.recorded, s.expected, s.spread)[3]) == tool.MORE) & judged
    plain = np.array([tool._plain(x) for x in s.names], dtype=object)
    print(f"Names on the map that differ only in capitals, stops or short forms: {len(plain) - len(set(plain.tolist())):,} of {len(plain):,}")
    named = (s.names[s.name] != "") & ~np.isin(s.group, tool.RING)
    twice = set(s.name[named & (s.names[s.number] != "")].tolist()) & set(s.name[named & (s.names[s.number] == "")].tolist())
    pools = {"named stretches": named, "named stretches whose name is also used under another number, or none": named & np.isin(s.name, list(twice))}
    picked = [(words, rng.choice(np.flatnonzero(pool), many, replace=False)) for words, pool in pools.items()]  # both are drawn first, so that each half is the same alone
    for words, places in (picked[k] for k in halves):
        with_others = hidden = silent = wrong = lost = spelt = without = 0
        slowest = 0.0
        for a in places:
            line = np.vstack(tables.shape_of(int(a)))
            e, n = line[len(line) // 2]
            t = time.time()
            r = tool.road(s.names[s.name[a]], f"{e} {n}")
            slowest = max(slowest, time.time() - t)
            w, near = r["whole"], tables.near(float(e), float(n), 2000)[0]
            same = near[plain[s.name[near]] == plain[s.name[a]]]
            other = w["same_name_other_number"]
            told = w["stretches"] + w["not_joined"]["stretches"] + w["not_counted"]["slip_roads_and_roundabouts"] + sum(x["stretches"] for x in other)
            silent += told != len(same)
            spelt += len({int(s.name[x["stretch"]]) for x in r["stretches"]}) > 1
            with_others += bool(other)
            hidden += w["verdict"] != tool.MORE and any(x["called_more_than_expected"] for x in other)
            for x in other:  # the question the answer gives must be answered, and with that part
                if x["ask"] is None:
                    without += 1
                    continue
                try:
                    there = tool.road(**x["ask"])["stretches"][0]["stretch"]
                    wrong += (s.names[s.number[there]] or None) != x["number"]
                except tool.CannotAnswer:
                    lost += 1
        print(f"{many} {words}: {with_others} answers name a part with another number, {hidden} of them with a stretch called more than expected while the answer itself is not. Stretches passed over in silence: {silent} answers. Questions given that show another part: {wrong}, that get no answer: {lost}. Parts without a question: {without}. Answers that join two spellings of the name: {spelt}. Slowest answer {slowest:.1f} s.", flush=True)


def overlaps():
    """Every stretch whose longest side has its middle within 1 m of the same name under another number. A question with that point once opened the wrong part."""
    s = tables.stretches()
    plain = np.unique(np.array([tool._plain(x) for x in s.names]), return_inverse=True)[1]
    name = plain[s.name]
    road = (s.names[s.name] != "") & ~np.isin(s.group, tool.RING)
    k, numbers = np.unique(np.unique(np.column_stack([name[road], s.number[road]]), axis=0)[:, 0], return_counts=True)
    use = road & np.isin(name, k[numbers > 1])
    p = np.flatnonzero((s.line_of_point[:-1] == s.line_of_point[1:]) & use[s.stretch_of_point[:-1]])
    own, a, b = s.stretch_of_point[p], np.column_stack([s.x[p], s.y[p]]), np.column_stack([s.x[p + 1], s.y[p + 1]])
    order = np.lexsort([np.arange(len(p)), -np.hypot(*(b - a).T), own])
    first = order[np.unique(own[order], return_index=True)[1]]
    q, side = shapely.STRtree(shapely.linestrings(np.stack([a, b], axis=1))).query(shapely.points((a[first] + b[first]) // 2), predicate="dwithin", distance=1.0)
    i, j = own[first][q], own[side]
    hit = (name[i] == name[j]) & (s.number[i] != s.number[j])
    i, at = np.unique(i[hit], return_index=True)
    parts = wrong = 0
    without = []
    for o in j[hit][at]:  # ask by name from a place on the other number: the stretch is then in a part beside the sum
        line = tables.shape_of(int(o))[0]
        e, n = line[len(line) // 2]
        for x in tool.road(s.names[s.name[o]], f"{e} {n}")["whole"]["same_name_other_number"]:
            parts += 1
            if x["ask"] is None:
                without.append(f"{x['road']} at {e} {n}, {x['metres']} m, {x['recorded']} recorded")
            else:
                wrong += (s.names[s.number[tool.road(**x["ask"])["stretches"][0]["stretch"]]] or None) != x["number"]
    print(f"{len(i)} of {len(first):,} stretches lie on another number of the same name. Asked by name there: {parts} parts, questions that show another part: {wrong}, parts without a question: {len(without)}. {'; '.join(without)}", flush=True)


if __name__ == "__main__":
    for part in sys.argv[1:] or ["numbers", "names", "overlaps"]:
        {"numbers": main, "names": by_name, "names-any": lambda: by_name((0,)), "names-twice": lambda: by_name((1,)), "overlaps": overlaps}[part]()
