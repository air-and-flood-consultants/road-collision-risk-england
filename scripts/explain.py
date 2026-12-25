"""How much each reading moves the expected number. Adds "formula" to results/metrics.json. These are links in the data, not causes.

    python scripts/explain.py --raw <folder>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from methods import KINDS, ROOT, STAFFORDSHIRE, formula, load

CHANGES = {
    "twice the length and junctions": lambda t: t.assign(km=t.km * 2, junctions=t.junctions * 2, meets_main=t.meets_main * 2),
    "twice the traffic, where known": lambda t: t.assign(traffic=t.traffic * 2),
    "twice the postcodes near by": lambda t: t.assign(postcodes_300m=t.postcodes_300m * 2, postcodes_2km=t.postcodes_2km * 2),
    "twice the junctions": lambda t: t.assign(junctions=t.junctions * 2),
    "twice the bends": lambda t: t.assign(turn=t.turn * 2),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    s = load(ap.parse_args().raw, range(2021, 2026))
    s["all"] = s.past + s.later
    s = s[~s.authority_code.isin(STAFFORDSHIRE)]
    q = s[s.group.isin([2, 3, 4, 5])].sample(60_000, random_state=1)
    # one fit for all: the changed roads are stacked under each other
    mu = np.split(formula(s, "all", pd.concat([q, *(f(q) for f in CHANGES.values())])), len(CHANGES) + 1)
    out = {}
    for name, b in zip(CHANGES, mu[1:]):
        known = q.traffic.notna().to_numpy() if "traffic" in name else np.ones(len(q), bool)
        out[name] = {KINDS[g]: float(b[m].sum() / mu[0][m].sum()) for g in (2, 3, 4, 5) if (m := known & (q.group == g).to_numpy()).sum() > 200}
    f = ROOT / "results/metrics.json"
    m = json.loads(f.read_text())
    m["formula"] = out
    f.write_text(json.dumps(m, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
