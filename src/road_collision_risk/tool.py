"""The questions: this stretch, this road, this council."""

from __future__ import annotations

import difflib
import math
import re

import numpy as np

from . import tables
from .model import FEWER, MORE, SURE, THIN, blend, needed, together, verdict

GROUPS = ["motorway", "trunk A road", "A road", "B road", "C road", "unclassified road", "local road", "roundabout", "roundabout on a main road", "slip road"]
PERIOD = "2021 to 2025"
SNAP, SAME_ROAD, FIND = 150.0, 400.0, 3000.0
"""Metres: a point must be this near a road; pieces of one road lie no further apart than this, as a road can change its name for a short way; a
named road is looked for this far away."""
STAFFORDSHIRE = ("Staffordshire", "Stoke-on-Trent")

RECORD = "It counts only collisions where the police recorded an injury. Crashes with damage only, near misses and injuries nobody reported are not in it. If the police did not record it, this tool cannot see it either."
NO_TRAFFIC = "Traffic on this road is not in the sums, because no count is at hand. A figure above the expected one may only mean that the road is busy."
TRAFFIC = "The expected number allows for about {:,} vehicles a day, from the nearest count point on the same road number. For a slip road or a roundabout that is the main road. That point can be up to 5 km away, so the road here may be busier or quieter. A figure above the expected one may still only mean that the road is busy."
NOT_SAFE = "It does not say that a road is safe or dangerous, or why the collisions happened. It cannot see changes to the road made since 2021."
MIDDLE = "The place is the middle of a postcode, to the nearest 100 m. Check that this is the road you mean."
SHORT = "This stretch is under 100 m long, so one collision placed a few metres off changes its record. Look at the whole road or the junction."
RANGE = "The range is for the long-run number, which nobody can observe. The next count also has the luck of its years in it, so it will fall outside this range more often than 1 time in 5. The test checked a wider range, for the next count, which is not shown here."
NO_QUESTION = "no point was found on it that opens this part and not another one of the same name"
RING = (7, 8, 9)
"""Roundabouts and slip roads, as places in GROUPS."""
STAFFS = "Staffordshire's police force did not send in all its collisions up to 2023, as the Department for Transport says. The record here is too low, so no verdict is given."


class CannotAnswer(Exception):
    """The question cannot be answered. The text says why."""


def _place(where) -> tuple[float, float, str, bool]:
    """Easting, northing, words, and whether it was a postcode."""
    text = str(where).strip()
    m = re.fullmatch(r"\(?\s*(-?\d+(?:\.\d+)?)\s*[,\s]\s*(-?\d+(?:\.\d+)?)\s*\)?", text)
    if m:
        a, b = float(m[1]), float(m[2])
        if 49 <= a <= 61 and -9 <= b <= 3:
            e, n = tables.grid(a, b)
            words = f"{a:.5f}, {b:.5f}"
        elif 49 <= b <= 61 and -9 <= a <= 3:
            raise CannotAnswer(f"Give the latitude first: \"{b}, {a}\".")
        elif a > 1000 and b > 1000:
            e, n, words = a, b, f"easting {a:.0f}, northing {b:.0f}"
        else:
            raise CannotAnswer(f"\"{text}\" is not a place in England. Give a full postcode, or latitude and longitude such as \"51.341, 0.807\".")
        if not tables.authority_at(e, n):
            raise CannotAnswer(f"{words} is not in England, to the nearest 100 m. This tool covers England only.")
        return e, n, words, False
    if tables.looks_like_postcode(text):
        at = tables.postcode(text)
        if at is None:
            full = re.fullmatch(r"[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}", text.upper())
            raise CannotAnswer(f"{text.upper()} is not a postcode in use in England. This tool covers England only." if full else f"{text.upper()} is only part of a postcode. Give all of it, or latitude and longitude.")
        code = re.sub(r"\s", "", text).upper()
        return *map(float, at), f"{code[:-3]} {code[-3:]}", True
    raise CannotAnswer(f"\"{text}\" was not understood as a place. Give a full postcode, or latitude and longitude such as \"51.341, 0.807\".")


SHORTER = {"rd": "road", "st": "street", "ln": "lane", "ave": "avenue", "av": "avenue", "cl": "close", "dr": "drive", "cres": "crescent", "ct": "court", "pl": "place", "sq": "square", "gdns": "gardens", "hwy": "highway"}


def _plain(name: str) -> str:
    """A road name without capitals, stops or short forms at the end."""
    w = re.sub(r"[^a-z0-9() ]", "", re.sub(r"[-/]", " ", str(name).lower())).split()
    if len(w) > 1 and w[-1] in SHORTER:
        w[-1] = SHORTER[w[-1]]
    return " ".join(w)


def label(i: int) -> str:
    s = tables.stretches()
    number, name = s.names[s.number[i]], s.names[s.name[i]]
    if number and name:
        return f"{number} {name}"
    return number or name or "road without a name"


def _kind(i: int) -> str:
    s = tables.stretches()
    return f"{GROUPS[s.group[i]]} {'in a built-up area' if s.town[i] else 'in the country'}"


def _part(i: int) -> str:
    """Which part of the test this road belongs to."""
    s = tables.stretches()
    g = int(s.group[i])
    return "main roads (motorway, A)" if g <= 2 else "B roads" if g == 3 else ("minor roads in towns" if s.town[i] else "minor roads in the country") if g <= 6 else "slip roads" if g == 9 else "roundabouts"


GAPS = {
    "The Department for Transport says that some collisions of the Greater Manchester police came too late to be counted around 2021 and 2022, and that the overall totals are not significantly different from those published.": tuple(f"E080000{x:02d}" for x in range(1, 11)),
    "The Department for Transport says that some records of the Avon and Somerset police for 2022 may be missing or incomplete. It does not say how many.": ("E06000022", "E06000023", "E06000024", "E06000025", "E06000066"),
}
"""What DfT's list of known data issues says about two more police forces, with its condition, and the councils they cover."""


def _council_words(c) -> str:
    return " ".join([_level_words(c), *(words for words, codes in GAPS.items() if c["code"] in codes)])


def _level_words(c) -> str:
    x = c.against_expected
    if 0.9 < x < 1.1:
        return f"Over all roads in {c['name']}, the record is about what roads like them have in the rest of England ({100 * x:.0f}% of it)."
    return f"Over all roads in {c['name']}, the record is {100 * x:.0f}% of what roads like them have in the rest of England. So a road with {'more' if x > 1 else 'fewer'} than expected may only be like the rest of the area. That is why the second comparison is with the same council. The police record differs from force to force too."


def _figures(recorded, expected, spread, level, spread_council, apart: bool) -> dict:
    """``level`` is what the council's whole record is of its expected number."""
    mid, lo, hi, chance = (float(x) for x in blend(recorded, expected, spread))
    here = expected * level
    m2, l2, h2, c2 = (float(x) for x in blend(recorded, here, spread_council))
    return {"expected": expected, "likely": {"middle": mid, "low": lo, "high": hi}, "chance_above_expected": chance, "verdict": None if apart else str(verdict(chance)), "needed_for_more_than_expected": needed(expected, spread)[0],
            "in_the_council": None if apart else {"expected": here, "likely": {"middle": m2, "low": l2, "high": h2}, "chance_above_expected": c2, "verdict": str(verdict(c2)), "needed_for_more_than_expected": needed(here, spread_council)[0]}}


def _one(i: int, far: float | None = None) -> dict:
    s = tables.stretches()
    c = tables.councils().loc[s.authority[i]]
    apart = c["name"] in STAFFORDSHIRE
    line = tables.shape_of(i)
    long = max(line, key=len)
    r = {"road": label(i), "kind": _kind(i), "council": c["name"], "metres": int(s.metres[i]), "from": [int(v) for v in line[0][0]], "to": [int(v) for v in line[-1][-1]], "middle": [int(v) for v in long[len(long) // 2]], "stretch": int(i)}
    if far is not None:
        r["metres_away"] = round(float(far))
    r["recorded"] = {"collisions": int(s.recorded[i]), "fatal_or_serious": int(s.serious[i]), "by_year": {y: int(v) for y, v in zip(tables.YEARS, s.by_year[:, i])}}
    r |= _figures(int(s.recorded[i]), float(s.expected[i]), float(s.spread[i]), float(c.level), float(s.spread_council[i]), apart)
    r["vehicles_a_day"] = int(s.traffic[i]) or None
    return r


def _read_this(i: int, r: dict, postcode: bool) -> list[str]:
    c = tables.councils().loc[tables.stretches().authority[i]]
    out = [STAFFS] if c["name"] in STAFFORDSHIRE else []
    out += [RECORD, TRAFFIC.format(round(r["vehicles_a_day"], -2)) if r["vehicles_a_day"] else NO_TRAFFIC]
    if c["name"] not in STAFFORDSHIRE:
        out.append(_council_words(c))
    if r["metres"] < 100:
        out.append(SHORT)
    if postcode:
        out.append(MIDDLE)
    return [*out, NOT_SAFE]


def _tested(part: str) -> dict:
    t = tables.how_good()["by_part"][part]
    return {"roads": part, "unit": "stretches", "about_the_range": RANGE, "wider_next_count_range_held": t["range_held"], "more_later_against_expected": t["verdicts"][MORE].get("later_against_expected"), "stretches_called_more": t["verdicts"][MORE]["stretches"]}


def _tested_whole() -> dict:
    """The same for roads of two stretches or more, taken as one."""
    t = tables.how_good()["whole_roads"]["as_used"]
    return {"roads": "whole roads with a name, of two stretches or more", "unit": "roads", "about_the_range": RANGE, "wider_next_count_range_held": t["range_held"], "more_later_against_expected": t[MORE]["later_against_expected"], "stretches_called_more": t[MORE]["roads"]}


def _find(road: str, e: float, n: float, words: str, reach: float = FIND) -> tuple[np.ndarray, np.ndarray]:
    """Stretches of a named or numbered road near a place, nearest first. Its roundabouts and slip roads only where there is nothing else of it."""
    want = _plain(road)
    if not want:
        raise CannotAnswer("Give the name or number of a road, such as \"Lower Road\" or \"A2\".")
    s = tables.stretches()
    i, far = tables.near(e, n, reach)
    number = np.array([_plain(x) for x in s.names[s.number[i]]], dtype=object)
    name = np.array([_plain(x) for x in s.names[s.name[i]]], dtype=object)
    ok = (number == want) | (name == want) | (np.array([f"{a} {b}" for a, b in zip(number, name)], dtype=object) == want)
    if not ok.any():
        known = sorted({x for x in (*s.names[s.number[i]], *s.names[s.name[i]]) if x})
        close = difflib.get_close_matches(want, [_plain(x) for x in known], 4, 0.6)
        names = [x for x in known if _plain(x) in close]
        raise CannotAnswer(f"No road called \"{road}\" within {reach / 1000:g} km of {words}." + (f" Near by there is {', '.join(names)}." if names else "") + " Minor roads in the country often have no name on the map: ask for the place alone.")
    itself = ok & ~np.isin(s.group[i], RING)
    ok = itself if itself.any() else ok
    return i[ok], far[ok]


def _question(part: np.ndarray) -> dict | None:
    """The question that opens this part of a street and not another one of the same name, or None if no point on it does.

    Two lines of one name can lie on top of each other, so the point must be more than 1 m from every stretch of the name with another number."""
    s = tables.stretches()
    first = int(part[0])
    name, want = label(first), _plain(s.names[s.name[first]])
    # the middles of its straight sides, the longest first, as an end can be shared with another part; then the points between, as one side can be 1 km long
    sides = []
    for j in part.tolist():
        own = [(a, b) for line in tables.shape_of(j) for a, b in zip(line[:-1], line[1:])]
        sides += sorted(own, key=lambda q: -np.hypot(*(q[1] - q[0]))) or [(tables.shape_of(j)[0][0],) * 2]
    points = [(a * (8 - k) + b * k) // 8 for ks in ((4,), (2, 6), (1, 3, 5, 7)) for a, b in sides for k in ks]
    p = np.array(points, dtype=float)
    low, high = p.min(axis=0) - 2000, p.max(axis=0) + 2000  # no stretch is 2 km long
    x, y = s.x[s.first_point[:-1]], s.y[s.first_point[:-1]]
    rivals = np.flatnonzero((s.number != s.number[first]) & (x > low[0]) & (x < high[0]) & (y > low[1]) & (y < high[1]))
    clear = np.ones(len(p), bool)
    for j in rivals[[_plain(k) == want for k in s.names[s.name[rivals]]]] if len(rivals) else []:
        for line in tables.shape_of(int(j)):
            a, d = line[:-1].astype(float), np.diff(line, axis=0).astype(float)
            if not len(d):
                a, d = line.astype(float), np.zeros((1, 2))
            t = np.clip(((p[:, None] - a) * d).sum(axis=2) / np.maximum((d * d).sum(axis=1), 1e-9), 0, 1)
            clear &= np.hypot(*np.moveaxis(a + t[..., None] * d - p[:, None], 2, 0)).min(axis=1) > 1
    for k in np.flatnonzero(clear):
        e, n = (int(v) for v in points[k])
        if tables.authority_at(e, n) and int(_find(name, e, n, "")[0][0]) in part:
            return {"name": name, "where": f"{e} {n}"}
    return None


def _other_numbers(others: np.ndarray, away: dict) -> list[dict]:
    """Stretches with the name that was asked for but another road number, or none: one row for each number, the nearest first."""
    s, c = tables.stretches(), tables.councils()
    out = []
    for number in dict.fromkeys(s.number[others].tolist()):
        g = others[s.number[others] == number]
        judged = g[~c["name"].loc[s.authority[g]].isin(STAFFORDSHIRE).to_numpy()]
        more = int((verdict(blend(s.recorded[judged], s.expected[judged], s.spread[judged])[3]) == MORE).sum()) if len(judged) else None
        out.append({"road": label(int(g[0])), "number": s.names[number] or None, "stretches": len(g), "metres": int(s.metres[g].sum()), "metres_away": round(away[int(g[0])]), "recorded": int(s.recorded[g].sum()), "expected": float(s.expected[g].sum()), "called_more_than_expected": more, "ask": _question(g)})
    return out


def _other_words(rows: list[dict], numbered: bool, reach: str) -> str:
    """The line about them. ``numbered``: whether the road in the answer has a number itself."""
    k, most = sum(x["stretches"] for x in rows), 6
    each = "; ".join(f"{x['road']}{'' if x['number'] else ' (no number)'}, {x['stretches']} {'stretch' if x['stretches'] == 1 else 'stretches'}, {x['metres']:,} m in all, the nearest {x['metres_away']:,} m from the place, {x['recorded']:,} recorded" + (f", {x['called_more_than_expected']} called \"{MORE}\"" if x["called_more_than_expected"] else "") for x in rows[:most])
    left = f"; and {len(rows) - most} more road {'number' if len(rows) == most + 1 else 'numbers'}, with {sum(x['recorded'] for x in rows[most:]):,} recorded" if len(rows) > most else ""
    ask, one = rows[0]["ask"], "it" if k == 1 else "the nearest"
    see = f"To see {one}, ask for \"{ask['name']}\" at \"{ask['where']}\"." if ask else f"No question is given for {one}: {NO_QUESTION}."
    return f"Not in these figures: {k} more {'stretch' if k == 1 else 'stretches'} within {reach} of the place with this name but {'another road number, or none' if numbered else 'with a road number as well'}. {each}{left}. {'It' if k == 1 else 'They'} may be the same street, or another one of that name. {see}"


def stretch(where, road: str | None = None) -> dict:
    """The stretch of road nearest to a place, or the nearest one of a named road."""
    e, n, words, post = _place(where)
    if road:
        i, far = _find(road, e, n, words)
    else:
        i, far = tables.near(e, n, SNAP)
        if not len(i):
            raise CannotAnswer(f"No public road within {SNAP:.0f} m of {words}. Private drives and back alleys are not covered. Give the name of the road as well.")
    r = {"place": words, "years": PERIOD, **_one(int(i[0]), far[0])}
    r["tested"], r["read_this"] = _tested(_part(int(i[0]))), _read_this(int(i[0]), r, post)
    r["others_near"] = [{"road": label(int(j)), "metres_away": round(float(f)), "recorded": int(tables.stretches().recorded[j])} for j, f in zip(i[1:6], far[1:6])] if not road else []
    return r


def road(name: str, where, km: float = 2.0) -> dict:
    """A named or numbered road within ``km`` of a place: every stretch, and the road as a whole."""
    if not (isinstance(km, (int, float)) and math.isfinite(km) and 0.1 <= km <= 10):
        raise CannotAnswer("Give a distance between 0.1 and 10 km.")
    e, n, words, post = _place(where)
    s = tables.stretches()
    i, far = _find(name, e, n, words, max(FIND, km * 1000))
    first, nearest = int(i[0]), float(far[0])
    # all the pieces of this road that hang together with the nearest one, no further than km from the place
    i, far = tables.near(e, n, max(km * 1000, nearest + 1))
    same = s.number[i] == s.number[first]
    by_name = _plain(name) != _plain(s.names[s.number[first]])
    away = dict(zip(i.tolist(), far.tolist()))
    only_ring = bool(s.group[first] in RING)
    others = i[:0]
    if by_name:  # one part of a street can have a road number and the next another one, or none: those parts are named beside the sum
        spelt = [k for k in np.unique(s.name[i]) if _plain(s.names[k]) == _plain(s.names[s.name[first]])]
        named = np.isin(s.name[i], spelt)
        others, same = i[named & ~same], same & named
    i = i[same]
    ring_too = np.isin(s.group[others], RING) & (not only_ring)
    others, others_ring = others[~ring_too], others[ring_too]
    ring = set(i[np.isin(s.group[i], RING)].tolist()) if not only_ring else set()
    # the road's own slip roads and roundabouts lead from one piece to the next, so that it does not stop at a large junction, and are then left out
    left, got = set(i.tolist()) - {first}, [first]
    todo = [first]
    ends = {int(j): np.vstack(tables.shape_of(int(j))) for j in i}
    while todo:
        p = ends[todo.pop()]
        for j in sorted(left):
            q = ends[j]
            if (np.hypot(p[:, None, 0] - q[None, :, 0], p[:, None, 1] - q[None, :, 1])).min() <= SAME_ROAD:
                left.discard(j), got.append(j), todo.append(j)
    got = [j for j in got if j not in ring]
    apart_from_it = np.array(sorted(left - ring), dtype=int)  # the same road, but not joined: the answer says how many
    beside = np.array(sorted(ring | set(others_ring.tolist())), dtype=int)  # roundabouts and slip roads with the name or number: the answer says how many, and does not add them
    got = sorted(got, key=lambda j: (away[j], j))
    rows = [_one(j, away[j]) for j in got]
    g = np.array(got)
    apart = any(x["council"] in STAFFORDSHIRE for x in rows)
    alike = tables.how_good()["whole_roads"]["alike"]
    one = lambda mu, k: float(together(mu.sum(), (mu**2 / k).sum(), (mu / k).sum(), alike))  # noqa: E731
    mu, level = s.expected[g], tables.councils().level.loc[s.authority[g]].to_numpy()
    total, there = float(mu.sum()), float((mu * level).sum())
    whole = {"road": label(first) if len({label(j) for j in got}) == 1 else s.names[s.number[first]], "council": " and ".join(dict.fromkeys(x["council"] for x in rows)), "stretches": len(got), "metres": int(s.metres[g].sum()), "metres_away": round(nearest), "only_slip_roads_or_roundabouts": only_ring, "not_counted": {"slip_roads_and_roundabouts": len(beside), "recorded": int(s.recorded[beside].sum())}, "not_joined": {"stretches": len(apart_from_it), "recorded": int(s.recorded[apart_from_it].sum())}, "same_name_other_number": _other_numbers(others, away), "recorded": {"collisions": int(s.recorded[g].sum()), "fatal_or_serious": int(s.serious[g].sum()), "by_year": {y: int(v) for y, v in zip(tables.YEARS, s.by_year[:, g].sum(axis=1))}}}
    whole |= _figures(whole["recorded"]["collisions"], total, one(mu, s.spread[g]), there / total, one(mu * level, s.spread_council[g]), apart)
    r = {"place": words, "years": PERIOD, "km": km, "whole": whole, "stretches": rows}
    r["tested"], r["read_this"] = _tested_whole() if len(got) > 1 else _tested(_part(first)), _read_this(first, {**rows[0], "metres": whole["metres"]}, post)
    called, number = "name" if by_name else "number", s.names[s.number[first]]
    alike_words = f"the number {number}" if not by_name else f"this name and the number {number}" if number else "this name and no road number"
    if only_ring:
        beside_words = f"This is not an answer for the road itself. Within {max(FIND / 1000, km):g} km of the place, only slip roads or roundabouts have this {called}, and only those with {alike_words} are counted."
    else:
        beside_words = "Slip roads and roundabouts are not counted here. " + (f"There {'is 1' if len(beside) == 1 else f'are {len(beside)}'} with this {called} within the same distance, with {int(s.recorded[beside].sum()):,} recorded. Ask for a place on one to see it." if len(beside) else f"None with this {called} lies within the same distance.")
    r["read_this"].insert(1, beside_words)
    part = f"Only the part of the road within {km:g} km of the place is counted, in whole stretches." if nearest <= km * 1000 else f"No part of the road lies within {km:g} km of the place. The nearest stretch is {nearest / 1000:.1f} km away, and only the part of the road at that distance is counted."
    k, reach = len(apart_from_it), f"{max(km, nearest / 1000):.3g} km"
    rest = f" {k} more {'stretch' if k == 1 else 'stretches'} with {alike_words}, with {int(s.recorded[apart_from_it].sum()):,} recorded, {'lies' if k == 1 else 'lie'} within {reach} of the place but more than {SAME_ROAD:.0f} m from this road, and {'is' if k == 1 else 'are'} not counted. {'It' if k == 1 else 'They'} may be the same road after a gap, or another one." if k else ""
    r["read_this"].insert(2, f"{part} Pieces with {alike_words} are taken as one road if the gap between them is up to {SAME_ROAD:.0f} m, or if the road's own slip roads and roundabouts lead from one to the next with no larger gap.{rest} Junctions with other main roads may be counted on the other road.")
    if len(others):
        r["read_this"].insert(0, _other_words(r["whole"]["same_name_other_number"], bool(number), reach))
    return r


def council_code(name: str) -> int:
    t = tables.councils()
    want = _plain(name).replace("county council", "").replace("city council", "").replace("council", "").replace("london borough of", "").strip()
    names = {_plain(x): k for k, x in t["name"].items()}
    if want in names:
        return int(names[want])
    part = [k for x, k in names.items() if want and want in x]
    if len(part) == 1:
        return int(part[0])
    close = [t["name"][k] for k in part] or [t["name"][names[x]] for x in difflib.get_close_matches(want, names, 4, 0.6)]
    raise CannotAnswer(f"\"{name}\" is not a council that looks after roads in England." + (f" Did you mean {', '.join(sorted(close)[:8])}?" if close else "") + " In a county, the county council looks after the roads, not the district.")


def council(name: str, most: int = 10, kind: str = "all") -> dict:
    """Stretches in one council that the tool calls "more than expected" against roads like them in the same council, those with the largest difference first."""
    code = council_code(name)
    c, s = tables.councils().loc[code], tables.stretches()
    if c["name"] in STAFFORDSHIRE:
        raise CannotAnswer(STAFFS.replace("The record here is too low, so no verdict is given.", "The record there is too low, so this tool gives no list."))
    pick = {"all": range(10), "main": (0, 1, 2, 8), "minor": (3, 4, 5, 6, 7)}
    if kind not in pick:
        raise CannotAnswer("The kind is \"all\", \"main\" (motorways and A roads) or \"minor\" (all others).")
    here = np.flatnonzero((s.authority == code) & np.isin(s.group, list(pick[kind])))
    expected = s.expected[here] * c.level
    mid, _, _, chance = blend(s.recorded[here], expected, s.spread_council[here])
    v = verdict(chance)
    up = here[v == MORE]
    over = (mid - expected)[v == MORE]
    up = up[np.lexsort([up, -over])]
    rows = [_one(int(j)) for j in up[: max(1, int(most))]]
    return {"council": c["name"], "years": PERIOD, "kind": kind, "stretches": len(here), "recorded": int(s.recorded[here].sum()), "expected": float(s.expected[here].sum()), "more_than_expected": int((v == MORE).sum()), "fewer_than_expected": int((v == FEWER).sum()), "too_thin_to_judge": int((v == THIN).sum()), "no_record": int((s.recorded[here] == 0).sum()), "list": rows,
            "read_this": [RECORD, _council_words(c), "Each road is compared with roads like it in the same council. Traffic is unknown on most minor roads, so many of these may only be the busy ones. The order is by how far the blend lies above the expected number. It is a list of places to look at first, not of dangerous roads.", NOT_SAFE]}
