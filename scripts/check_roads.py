"""How often does a numbered road stop short, and what does joining it through its own junctions change?

    python scripts/check_roads.py

Asks for 400 numbered stretches and 300 places on numbered roundabouts, picked at random, once as the tool does it and once without the slip
roads and roundabouts as links. Prints the difference. It writes nothing.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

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


if __name__ == "__main__":
    main()
