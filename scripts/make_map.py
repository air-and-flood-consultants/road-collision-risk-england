"""Write docs/index.html, the demo page: one file with the map, the lists and the test.

    python scripts/make_map.py

The page holds every stretch with a record, with one or more collisions expected, or with a verdict other than too thin. All others have no record in five
years and are too thin to judge, and the page says so.
"""

from __future__ import annotations

import base64
import html
import json
import sys
import zlib
from pathlib import Path

import numpy as np
from pyproj import Transformer
from scipy.stats import gamma

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from page import bars, legend, render, table  # noqa: E402
from road_collision_risk import tables, tool  # noqa: E402
from road_collision_risk.cli import num  # noqa: E402
from road_collision_risk.model import FEWER, MORE, SURE, THIN, blend, needed, verdict  # noqa: E402

CSS = """<style>.ask{display:flex;flex-wrap:wrap;gap:12px;margin:0 0 12px;align-items:end}.ask label{font-size:14px;color:var(--ink2);display:grid;gap:4px}.ask select,.ask input,.ask button{font:inherit;padding:7px 9px;border:1px solid #b9bec5;border-radius:6px;background:#fff;color:var(--ink);max-width:290px}
.ask button{cursor:pointer}.card{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:16px;margin:14px 0 18px}.three{display:flex;flex-wrap:wrap;gap:10px 28px}.three b{display:block;font-size:24px;line-height:1.2}.three span{font-size:14px;color:var(--ink2)}
.scale{position:relative;height:34px;margin:16px 8px 6px;border-bottom:2px solid var(--line)}.scale i{position:absolute;bottom:-1px}.scale .range{height:14px;bottom:6px;background:#9cc5f4;border-radius:4px}.scale .mid{width:4px;height:22px;bottom:2px;margin-left:-2px;background:var(--s1)}.scale .exp{width:4px;height:30px;margin-left:-2px;background:#8b929b}.scale .rec{width:14px;height:14px;bottom:6px;margin-left:-7px;border-radius:50%;background:#111}
tbody tr[data-i]{cursor:pointer}tbody tr[data-i]:hover{background:#f1f5fa}.none{font:600 11px/1.25 system-ui,sans-serif;text-align:center;color:#6b3d91;text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff}#list td:nth-child(2),#list th:nth-child(2){text-align:left}</style>"""


def planes(x) -> bytes:
    """Whole numbers as four rows of bytes, small ones first. scripts/page.js reads them back."""
    x = np.asarray(x, np.int64)
    return ((x << 1) ^ (x >> 63)).astype("<u4").view(np.uint8).reshape(-1, 4).T.tobytes()


def pack():
    s = tables.stretches()
    v = verdict(blend(s.recorded, s.expected, s.spread)[3])
    here = verdict(blend(s.recorded, s.expected * tables.councils().level.loc[s.authority].to_numpy(), s.spread_council)[3])
    keep = np.flatnonzero((s.recorded > 0) | (s.expected >= 1) | (v != THIN) | (here != THIN))
    lon, lat = Transformer.from_crs(27700, 4326, always_xy=True).transform(s.x, s.y)
    on = np.isin(s.stretch_of_point, keep)
    lat, lon = np.round(lat[on] * 2e4).astype(int), np.round(lon[on] * 2e4).astype(int)
    lines = np.unique(s.line_of_point[on], return_counts=True)[1]
    used = np.unique(np.concatenate([s.name[keep], s.number[keep]]))
    at = np.zeros(len(s.names), int)
    at[used] = np.arange(len(used))
    many = np.bincount(s.stretch_of_line, minlength=s.n)[keep]
    assert many.max() < 256 and s.group.max() < 256
    q = np.round(np.log(s.expected[keep]) * 50 + 500).astype("<u2").view(np.uint8).reshape(-1, 2).T.tobytes()
    code = {a: i for i, a in enumerate(tables.councils().index)}
    blob = b"".join([planes(at[s.name[keep]]), planes(at[s.number[keep]]), s.group[keep].astype(np.uint8).tobytes(), s.town[keep].astype(np.uint8).tobytes(), np.array([code[a] for a in s.authority[keep]], np.uint8).tobytes(), planes(s.metres[keep]), planes(s.recorded[keep]), planes(s.serious[keep]), planes(s.traffic[keep] // 10),
                     q, *(np.round(np.log(x[keep]) * 25 + 100).astype(np.uint8).tobytes() for x in (s.spread, s.spread_council)), many.astype(np.uint8).tobytes(), planes(lines), planes(np.diff(lat, prepend=0)), planes(np.diff(lon, prepend=0))])
    return keep, v, {"n": len(keep), "lines": len(lines), "points": len(lat), "names": "\n".join(s.names[used]), "bytes": base64.b64encode(zlib.compress(blob, 9)).decode()}


def need_each(mu, k):
    """``needed`` for many stretches at once."""
    pairs, back = np.unique(np.column_stack([mu, k]), axis=0, return_inverse=True)
    m, r = pairs.T
    need, y = np.full(len(m), -1), 0
    while (left := need < 0).any():
        need[left & (gamma.sf(m, r + y, scale=1 / (r / m + 1)) >= SURE)] = y
        y += 1
    return need[back.ravel()]


def takes():
    """What it takes on a stretch of about 1 km, for each kind of road: the middle case, and the lowest and highest of the 8 in 10 around it."""
    s, out = tables.stretches(), []
    for g in range(6):
        for town in (True, False):
            m = (s.group == g) & (s.town == town) & (s.metres >= 800) & (s.metres <= 1200)
            if m.sum() < 200:
                continue
            mu = float(np.median(s.expected[m]))
            k = float(np.median(s.spread[m]))
            low, high = (int(x) for x in np.percentile(need_each(s.expected[m], s.spread[m]), [10, 90], method="inverted_cdf"))
            out.append({"group": g, "town": town, "stretches": int(m.sum()), "expected": mu, "needed": needed(mu, k)[0], "needed_low": low, "needed_high": high, "none": float((s.recorded[m] == 0).mean())})
    return out


def main():
    m = json.loads((ROOT / "results/metrics.json").read_text())
    t, u, w = m["test"], m["tool"], m["whole_roads"]
    keep, v, data = pack()
    c = tables.councils()
    s = tables.stretches()
    of = np.bincount(s.authority, minlength=256)
    data |= {"sure": SURE, "groups": tool.GROUPS, "councils": [[r["name"], r["level"], tool._council_words(r), int(of[k])] for k, r in c.iterrows()], "incomplete": [i for i, x in enumerate(c["name"]) if x in tool.STAFFORDSHIRE],
             "words": {"record": tool.RECORD, "traffic": tool.TRAFFIC, "no_traffic": tool.NO_TRAFFIC, "not_safe": tool.NOT_SAFE, "short": tool.SHORT, "range": tool.RANGE,"staffs": tool.STAFFS}}
    options = "".join(f"<option>{html.escape(n)}</option>" for n in sorted(c["name"]))
    ver, sc = t["verdicts"], t["scores"]
    pc = lambda x: f"{100 * x:.0f}%"  # noqa: E731
    controls = f"""{CSS}<div class="ask"><label>Council that looks after the roads<select id="go"><option value="">all of England</option>{options}</select></label><label>Name or number of the road<input id="road" placeholder="Lower Road, or A2"></label><button id="find" type="button">Show</button>
<label>On the map<select id="show"><option value="more">more than expected</option><option value="all">also too thin and fewer than expected</option></select></label></div><p class="lede" id="state" role="status">Opening the data ...</p>"""
    top = {"The police record alone": sc["past_record"], "Plain blend: average for the kind of road": sc["plain_blend"], "This tool: blend with the formula": sc["formula_blend"], "Machine learning, blended": sc["trees_blend"]}
    share = "top_5pct_of_length_holds"
    more_part = [[k[0].upper() + k[1:], f"{x['stretches']:,}", f"{x['verdicts'][MORE]['stretches']:,}", f"{x['verdicts'][MORE]['later_against_expected']:.1f} times" if x["verdicts"][MORE]["stretches"] else "", pc(x["verdicts"][THIN]["share"]), pc(x["range_held"])] for k, x in t["parts"].items()]
    body = f"""<p class="lede" id="note" style="margin:8px 0 0"></p><div class="card" id="answer" role="status"><p class="lede" style="margin:0">Choose a council and type a road, or tap a line on the map. The answer opens here.</p></div><div id="list"></div>
<h2>How many recorded collisions does it take?</h2><p class="lede">A typical stretch of 0.8 to 1.2 km. "Expected" is for five years. The next column is how many the police must have recorded there before this tool says "more than expected". That is the middle case: the column after it gives the lowest and highest for 8 in 10 of these stretches. "No record" is the share with no injury collision on record. On most minor roads one or two collisions do not settle it, and none does not either.</p>"""
    tk = takes()
    body += table(["Kind of road", "Stretches", "Expected", "Needed to say more", "8 in 10 need", "No record"], [[f"{tool.GROUPS[x['group']][0].upper()}{tool.GROUPS[x['group']][1:]} {'in a built-up area' if x['town'] else 'in the country'}", f"{x['stretches']:,}", num(x["expected"]), x["needed"], f"{x['needed_low']} to {x['needed_high']}", pc(x["none"])] for x in tk])
    body += f"""<h2>Does the verdict mean anything later?</h2><p class="lede">We gave the tool only the records of 2021 to 2023 in {t['authorities']} councils, with a formula made in other councils, and looked at what the police recorded there in 2024 and 2025. Stretches called "more than expected" went on to have {ver[MORE]['later_against_expected']:.1f} times the expected number. But they did not keep up the pace of their own record: they had {pc(ver[MORE]['later_against_the_pace_of_the_record'])} of it. The range this page shows is for the long-run number, which nobody can observe. We tested a wider range, for the next count, which is not shown on this page: it held {pc(t['range_held'])} of later counts and was built for 80%. Where five or more were recorded, the later count fell inside the shown long-run range on only {pc(t['shown_range_where_five_or_more_recorded']['held'])} of stretches.</p>"""
    body += table(["Kind of road", "Tested", "Called more", "Later, against expected", "Too thin", "Next-count range held"], more_part)
    body += f"""<h2>How good is it against simpler ways?</h2><p class="lede">Each way ranks all roads by collisions per km. The bars show how many of the later collisions fell on the 5% of road length it put first. More is better. The gain over a plain blend is small, and machine learning added almost nothing, so this tool uses a formula anyone can read.</p>"""
    body += bars([(k, x[share], k != "This tool: blend with the formula") for k, x in top.items()], top=max(x[share] for x in top.values()), fmt="{:.1%}")
    body += f"""<h2>What this cannot tell you</h2><ul class="lede"><li>{html.escape(tool.RECORD)}</li><li>That a road is safe or dangerous, or why collisions happened. "Fewer than expected" is not a clean bill of health.</li><li>Whether a road is only busy. Traffic is known here for nearly all motorways and A roads, and for almost no minor road.</li><li>What changed on the road since 2021, such as a new speed limit or crossing.</li><li>Anything about Staffordshire and Stoke-on-Trent, where the police record is incomplete up to 2023. The page shows the record there and gives no verdict.</li>
<li>How good the figures on this page are to the last digit. The test used three years of records to look two years ahead. The page uses all five years, and nobody can test that yet.</li></ul><p class="lede"><a href="https://github.com/air-and-flood-consultants/road-collision-risk-england">The tool, the method and the data</a></p>"""
    page = render(
        title="Is this stretch of road really worse than others like it?",
        lede="Pick a road in England. The page shows the injury collisions the police recorded there in five years, how many a road like it would be expected to have, and whether the record is enough to tell the two apart. For road safety officers, and for parish councils before they ask. "
        "It cannot see crashes the police did not record.",
        tiles=[(pc(u["no_record"]), f"of {u['stretches']:,} stretches of road in England have no injury collision on record in 2021 to 2025. On {pc(u['verdicts'][THIN]['share'])} the record is too thin to judge"),
               (f"{u['verdicts'][MORE]['stretches']:,}", f"stretches are called more than expected, {100 * u['verdicts'][MORE]['share']:.1f}% of all: there the record is clear enough to say so. Many may only be busy"),
               (f"{ver[MORE]['later_against_expected']:.1f} times", f"the expected number is what such stretches went on to have in the test. They had only {pc(ver[MORE]['later_against_the_pace_of_the_record'])} of the pace of their own record")],
        data=data,
        map_js=(ROOT / "scripts/page.js").read_text(encoding="utf-8"),
        legend_html=legend([("#e2571a", "more than expected"), ("#747c87", "too thin to judge"), ("#257de0", "fewer than expected"), ("#9a5fc0", "no verdict (Staffordshire)")]),
        body=body,
        footer="Injury collisions recorded by the police, 1 January 2021 to 31 December 2025. Roads from OS Open Roads, October 2026, cut into stretches of up to about 1.5 km. Traffic is the average of 2021 to 2025. Contains Department for Transport data licensed under the Open Government Licence v3.0. Contains OS data &copy; Crown copyright and database right 2026. "
        "Contains Royal Mail data &copy; Royal Mail copyright and database right 2026. Source: Office for National Statistics licensed under the Open Government Licence v3.0. Built by Air &amp; Flood Consultants. Code: Apache 2.0.",
        centre=(52.9, -1.6),
        zoom=6,
    )
    page = page.replace('<div class="tiles">', controls + '<div class="tiles" id="tiles">', 1)
    # the controls and the map come first, the key numbers under them
    a, b = page.index('<div class="tiles" id="tiles">'), page.index('<div id="map"')
    tiles, end = page[a:b], page.index('<h2>How many recorded')
    page = page[:a] + page[b:end] + tiles + page[end:]
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs/index.html").write_text(page, encoding="utf-8")
    m["page"] = {"stretches": len(keep), "takes": tk}
    (ROOT / "results/metrics.json").write_text(json.dumps(m, indent=1) + "\n")
    print(f"docs/index.html {len(page) / 1e6:.1f} MB, {len(keep):,} stretches, whole roads {w['as_used']['range_held']:.2f}")


if __name__ == "__main__":
    main()
