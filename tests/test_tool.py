"""The tool on ordinary and awkward questions, and the tables behind it."""

import csv
import json

import numpy as np
import pytest

from road_collision_risk import cli, tables, tool
from road_collision_risk.model import MORE, THIN, blend, verdict


def test_the_tables_hang_together():
    s = tables.stretches()
    assert s.n > 1_000_000 and s.stretch_of_line[-1] == s.n - 1 and len(s.x) == len(s.y)
    assert (s.by_year.sum(axis=0) == s.recorded).all() and (s.serious <= s.recorded).all()
    assert (np.diff(s.stretch_of_point) >= 0).all() and len(np.unique(s.stretch_of_point)) == s.n
    assert 0 <= s.x.min() and s.x.max() < 660_000 and s.y.max() < 660_000
    assert (s.expected > 0).all() and (s.spread > 0).all() and s.metres.max() < 2_000
    c = tables.councils()
    assert len(c) == 153 and set(np.unique(s.authority)) == set(c.index)
    assert c.recorded.sum() == s.recorded.sum()
    # each council is compared with its own record, and not with that of another one: that went wrong once
    assert np.abs(c.level / ((c.recorded + 50) / (c.expected + 50)) - 1).max() < 0.01
    assert c.expected.to_numpy() == pytest.approx(np.bincount(s.authority, s.expected, 154)[c.index], rel=1e-3)


@pytest.mark.parametrize("where,name", [("51.5055, -0.0754", "A100"), ("51.5009, -0.1219", "Westminster Bridge"), ("51.4648, 0.2586", "A282"), ("50.8985, -1.3870", "Itchen Bridge")])
def test_bridges_over_tidal_water_are_there(where, name):
    """The outlines of councils stop at the tide line. Bridges were missing once, and their collisions sat on the road ends beside them."""
    assert name in tool.stretch(where)["road"]


def test_a_road_by_name_in_the_parish_that_raised_it():
    r = tool.road("Lower Road", "51.3405, 0.8060", 3)
    w = r["whole"]
    assert w["council"] == "Kent" and w["road"].endswith("Lower Road") and w["stretches"] == len(r["stretches"]) >= 1
    assert w["recorded"]["collisions"] == sum(x["recorded"]["collisions"] for x in r["stretches"])
    assert w["expected"] == pytest.approx(sum(x["expected"] for x in r["stretches"]))
    assert w["likely"]["low"] < w["likely"]["middle"] < w["likely"]["high"]
    assert min(w["recorded"]["collisions"], w["expected"]) <= w["likely"]["middle"] <= max(w["recorded"]["collisions"], w["expected"])


@pytest.mark.parametrize("name,where,km,metres,recorded", [("A23", "529940 159365", 2, 5480, 95), ("A259", "481115 105255", 2, 5308, 20), ("M3", "447295 126395", 2, 5070, 56), ("A57", "53.38, -1.47", 1, 1103, 5)])
def test_a_road_is_the_road_and_not_its_slip_roads(name, where, km, metres, recorded):
    """At a junction the nearest piece with the road's number is often a slip road or a roundabout. The answer once held only those."""
    r = tool.road(name, where, km)
    w = r["whole"]
    assert not any(k in x["kind"] for x in r["stretches"] for k in ("slip road", "roundabout"))
    assert (w["metres"], w["recorded"]["collisions"]) == (metres, recorded) and w["metres_away"] <= 1000 * km
    assert not w["only_slip_roads_or_roundabouts"] and w["not_counted"]["slip_roads_and_roundabouts"] >= 1
    assert any(f"with {w['not_counted']['recorded']} recorded" in x and "are not counted" in x for x in r["read_this"])
    assert "slip" not in tool.stretch(where, name)["kind"] and "roundabout" not in tool.stretch(where, name)["kind"]


@pytest.mark.parametrize("name,where,least_metres,recorded", [("A1", "428225 556595", 1900, 9), ("A3", "464380 101085", 6200, 92), ("B186", "559310 179335", 4300, 41)])
def test_a_road_does_not_stop_at_a_large_junction(name, where, least_metres, recorded):
    """Its own slip roads and roundabouts lead from one piece to the next, and are not added. The A1 here once came out as 115 m."""
    r = tool.road(name, where)
    w = r["whole"]
    assert w["metres"] >= least_metres and w["recorded"]["collisions"] == recorded
    assert not any(k in x["kind"] for x in r["stretches"] for k in ("slip road", "roundabout"))


def test_pieces_that_are_not_joined_are_named():
    """Every stretch with the number within reach is in the sum, or beside it as a junction, or said to be apart."""
    s, seen = tables.stretches(), 0
    numbered = np.flatnonzero((s.names[s.number] != "") & ~np.isin(s.group, tool.RING))
    for a in np.random.default_rng(3).choice(numbered, 40, replace=False):
        e, n = tables.shape_of(int(a))[0][0]
        name = s.names[s.number[a]]
        r = tool.road(name, f"{e} {n}")
        w, near = r["whole"], tables.near(float(e), float(n), 2000)[0]
        same = near[s.number[near] == s.number[a]]
        assert w["stretches"] + w["not_joined"]["stretches"] + w["not_counted"]["slip_roads_and_roundabouts"] == len(same)
        assert w["recorded"]["collisions"] + w["not_joined"]["recorded"] + w["not_counted"]["recorded"] == s.recorded[same].sum()
        assert any("not counted. " in x and " more stretch" in x for x in r["read_this"]) == (w["not_joined"]["stretches"] > 0)
        seen += w["not_joined"]["stretches"] > 0
    assert seen  # some of the 40 have a piece apart, or this test shows nothing


@pytest.mark.parametrize("name,where,recorded,others", [("Fulham High Street", "524410 175885", 0, {"A219": 22}), ("Tamworth Road", "448120 332165", 0, {"B6540": 38}), ("Somerford Road", "417355 93090", 1, {"B3059": 22})])
def test_the_part_of_a_street_with_another_number_is_named(name, where, recorded, others, capsys, tmp_path):
    """A street can change its number half way. Fulham High Street once came out with 0 recorded, and not a word about the 22 on its A219 part."""
    r = tool.road(name, where)
    w = r["whole"]
    assert w["recorded"]["collisions"] == recorded
    assert {x["number"]: x["recorded"] for x in w["same_name_other_number"]} == others
    assert all(x["called_more_than_expected"] >= 1 for x in w["same_name_other_number"])
    first = r["read_this"][0]
    assert first.startswith("Not in these figures") and all(f"{k} {name}" in first and f"{v} recorded" in first for k, v in others.items())
    f = tmp_path / "road.csv"
    assert cli.main(["road", name, where, "--csv", str(f)]) == 0
    said = capsys.readouterr().out
    assert "The road as a whole" not in said and said.index("NOT IN THESE FIGURES") < said.index("How good is it?")
    assert all("are not in this list" in x[-1] for x in list(csv.reader(f.open(encoding="utf-8-sig")))[1:])
    for x in w["same_name_other_number"]:  # the question it gives shows that part, and names this one in turn
        there = tool.road(**x["ask"])["whole"]
        assert there["road"] == f"{x['number']} {name}" and there["recorded"]["collisions"] > 0
        assert None in [y["number"] for y in there["same_name_other_number"]]


def test_asked_by_name_nothing_of_that_name_is_passed_over():
    """Every stretch with the name within reach is in the sum, or is said to be a junction, apart, or under another number."""
    s, seen = tables.stretches(), 0
    named = (s.names[s.name] != "") & ~np.isin(s.group, tool.RING)
    both = set(s.name[named & (s.names[s.number] != "")].tolist()) & set(s.name[named & (s.names[s.number] == "")].tolist())
    for a in np.random.default_rng(4).choice(np.flatnonzero(named & np.isin(s.name, list(both))), 40, replace=False):
        e, n = tables.shape_of(int(a))[0][0]
        name = s.names[s.name[a]]
        r = tool.road(name, f"{e} {n}")
        w, near = r["whole"], tables.near(float(e), float(n), 2000)[0]
        same = near[[tool._plain(x) == tool._plain(name) for x in s.names[s.name[near]]]]
        other = w["same_name_other_number"]
        assert w["stretches"] + w["not_joined"]["stretches"] + w["not_counted"]["slip_roads_and_roundabouts"] + sum(x["stretches"] for x in other) == len(same)
        assert w["recorded"]["collisions"] + w["not_joined"]["recorded"] + w["not_counted"]["recorded"] + sum(x["recorded"] for x in other) == s.recorded[same].sum()
        assert r["read_this"][0].startswith("Not in these figures") == bool(other)
        seen += bool(other)
        for x in other:
            if x["ask"] is None:  # the next two tests are about these
                continue
            there = tool.road(**x["ask"])["stretches"][0]["stretch"]
            assert (s.names[s.number[there]] or None) == x["number"]
    assert seen # some of the 40 have a part with another number, or this test shows nothing


def test_a_question_opens_the_part_it_is_given_for():
    """Two lines of Basingstoke Road lie on top of each other. The question for the part without a number once opened the A33 part."""
    w = tool.road("Basingstoke Road", "471467 168417")["whole"]
    assert w["road"] == "A33 Basingstoke Road" and w["recorded"]["collisions"] == 9
    part = next(x for x in w["same_name_other_number"] if x["number"] is None)
    assert part["recorded"] == 3
    for x in w["same_name_other_number"]:
        there = tool.road(**x["ask"])
        assert there["whole"]["road"] == x["road"]
        s, (e, n) = tables.stretches(), map(float, x["ask"]["where"].split())
        close = tables.near(e, n, 1)[0]
        assert not [i for i in close if s.names[s.name[i]] == "Basingstoke Road" and (s.names[s.number[i]] or None) != x["number"]]


def test_no_question_is_given_where_none_opens_the_part(capsys):
    """This piece of Stowmarket Road without a number lies on the B1113 for all its length, so every point on it could open the B1113."""
    name, where = "Stowmarket Road", "611680 250985"
    r = tool.road(name, where)
    (part,) = [x for x in r["whole"]["same_name_other_number"] if x["ask"] is None]
    assert part["number"] is None and part["stretches"] == 1
    assert r["read_this"][0].startswith("Not in these figures") and f"No question is given for it: {tool.NO_QUESTION}." in r["read_this"][0]
    assert cli.main(["road", name, where]) == 0
    assert f"No question is given for it: {tool.NO_QUESTION}." in capsys.readouterr().out.split("Read this:")[0]
    assert cli.main(["road", name, where, "--json"]) == 0
    assert None in [x["ask"] for x in json.loads(capsys.readouterr().out)["whole"]["same_name_other_number"]]
    pytest.importorskip("mcp")
    from road_collision_risk import mcp_server

    assert mcp_server.road_record(name, where)["whole"]["same_name_other_number"] == r["whole"]["same_name_other_number"]
    assert "``ask`` is null" in mcp_server.road_record.__doc__


def test_asked_by_number_other_names_are_in_the_sum():
    assert tool.road("A219", "524410 175885")["whole"]["same_name_other_number"] == []


def test_roundabouts_alone_only_where_there_is_nothing_else(capsys):
    s = tables.stretches()
    named = [int(i) for i in np.flatnonzero(np.isin(s.group, tool.RING) & (s.names[s.number] == "") & (s.names[s.name] != ""))]
    roads = set(s.name[~np.isin(s.group, tool.RING)].tolist())
    i = next(i for i in named if s.name[i] not in roads)  # a roundabout whose name no road has
    e, n = tables.shape_of(i)[0][0]
    r = tool.road(s.names[s.name[i]], f"{e} {n}")
    assert r["whole"]["only_slip_roads_or_roundabouts"] and any("not an answer for the road itself" in x for x in r["read_this"])
    assert cli.main(["road", s.names[s.name[i]], f"{e} {n}"]) == 0 and "not the road itself" in capsys.readouterr().out


def test_a_road_further_away_than_asked_says_so(capsys):
    r = tool.road("M3", "447295 126395", 0.1)
    assert r["whole"]["metres_away"] == 177 and any("No part of the road lies within 0.1 km" in x for x in r["read_this"])
    assert cli.main(["road", "M3", "447295 126395", "--km", "0.1"]) == 0 and "further than the 0.1 km asked for" in capsys.readouterr().out


def test_the_range_shown_never_borrows_the_score_of_the_other_one(capsys):
    """The test scored a wider range, for the next count. The range in the answer is for the long-run number."""
    for ask in (["road", "Lower Road", "51.3405, 0.8060", "--km", "3"], ["place", "51.5010, -0.1246"]):
        assert cli.main(ask) == 0
        said = capsys.readouterr().out
        assert "long-run range" in said and tool.RANGE in said
        assert all("next count" in x for x in said.splitlines() if "held" in x)
    for r in (tool.road("A2", "51.3385, 0.8130"), tool.stretch("51.5055, -0.0754")):
        assert "range_held" not in r["tested"] and r["tested"]["about_the_range"] == tool.RANGE
        assert 0.7 < r["tested"]["wider_next_count_range_held"] < 0.9


def test_every_answer_says_what_it_cannot_see():
    for r in (tool.road("A2", "ME9 9EQ") if tables.postcode("ME9 9EQ") else tool.road("A2", "51.3385, 0.8130"), tool.stretch("51.5055, -0.0754"), tool.council("Kent", 3)):
        assert tool.RECORD in r["read_this"] and tool.NOT_SAFE in r["read_this"]
        assert any("busy" in x for x in r["read_this"])


def test_short_forms_and_numbers():
    assert tool._plain("St. John's Rd") == tool._plain("St Johns Road") == "st johns road"
    assert tool._plain("St Mary St") == "st mary street"
    a, b = tool.road("a2", "51.3385, 0.8130"), tool.road("A2", "51.3385, 0.8130")
    assert a["whole"]["recorded"] == b["whole"]["recorded"]


@pytest.mark.parametrize("where,words", [
    ("CF10 1EP", "England only"), ("EH1 1YZ", "England only"), ("55.9533, -3.1883", "not in England"), ("51.4816, -3.1791", "not in England"), ("50.0, -1.0", "not in England"), ("SW1A", "part of a postcode"), ("PE13", "part of a postcode"),
    ("-0.1, 51.5", "latitude first"), ("5, 5", "not a place in England"), ("Teynham", "not understood"), ("", "not understood"), ("nan, nan", "not understood"),
])
def test_places_it_cannot_answer(where, words):
    with pytest.raises(tool.CannotAnswer, match=words):
        tool.stretch(where)


def test_a_point_with_no_public_road():
    with pytest.raises(tool.CannotAnswer, match="No public road"):
        tool.stretch("50.5700, -3.9500")  # the middle of Dartmoor


def test_a_road_that_is_not_there():
    with pytest.raises(tool.CannotAnswer, match="No road called"):
        tool.road("Nonsuch Boulevard of Dreams", "51.5055, -0.0754")
    with pytest.raises(tool.CannotAnswer, match="name or number"):
        tool.road(" ", "51.5055, -0.0754")
    for km in (0, -1, 50, float("nan")):
        with pytest.raises(tool.CannotAnswer, match="between 0.1 and 10"):
            tool.road("A2", "51.3385, 0.8130", km)


def test_staffordshire_gets_no_verdict():
    r = tool.stretch("52.8062, -2.1160")  # Stafford
    assert r["council"] == "Staffordshire" and r["verdict"] is None and r["read_this"][0] == tool.STAFFS
    with pytest.raises(tool.CannotAnswer, match="did not send in"):
        tool.council("Stoke-on-Trent")


def test_police_forces_with_smaller_gaps_are_named():
    c = tables.councils()
    late = {n for k, n in c["name"].items() if "not significantly different from those published" in tool._council_words(c.loc[k])}
    assert late == {"Bolton", "Bury", "Manchester", "Oldham", "Rochdale", "Salford", "Stockport", "Tameside", "Trafford", "Wigan"}
    said = {n for k, n in c["name"].items() if "may be missing" in tool._council_words(c.loc[k])}
    assert said == {"Bath and North East Somerset", "Bristol, City of", "North Somerset", "South Gloucestershire", "Somerset"}


def test_councils():
    r = tool.council("Kent County Council", 5)
    assert r["council"] == "Kent" and len(r["list"]) == 5
    assert r["more_than_expected"] + r["fewer_than_expected"] + r["too_thin_to_judge"] == r["stretches"]
    assert all(x["council"] == "Kent" for x in r["list"])
    assert all(x["in_the_council"]["verdict"] == MORE for x in r["list"])
    over = [x["in_the_council"]["likely"]["middle"] - x["in_the_council"]["expected"] for x in r["list"]]
    assert over == sorted(over, reverse=True)
    minor = tool.council("Kent", 5, "minor")
    assert all(not x["kind"].startswith(("motorway", "trunk", "A road")) for x in minor["list"])
    with pytest.raises(tool.CannotAnswer, match="county council looks after"):
        tool.council("Swale")
    with pytest.raises(tool.CannotAnswer, match="kind is"):
        tool.council("Kent", 5, "quiet")


def test_a_road_with_no_record_is_rarely_judged_and_never_called_more():
    s = tables.stretches()
    v = verdict(blend(s.recorded, s.expected, s.spread)[3])
    none = s.recorded == 0
    assert (v[none] == THIN).mean() > 0.95 and not (v[none] == MORE).any()
    # "fewer" with an empty record needs some to be expected: the least is on minor roads, where a few have many and most have none
    assert s.expected[none & (v != THIN)].min() > 0.4


def test_the_command_line(tmp_path, capsys):
    f = tmp_path / "kent.csv"
    assert cli.main(["council", "Kent", "--most", "4", "--csv", str(f)]) == 0
    rows = list(csv.reader(f.open(encoding="utf-8-sig")))
    assert len(rows) == 5 and all("does not say that a road is safe or dangerous" in r[-1] for r in rows[1:])
    capsys.readouterr()
    assert cli.main(["road", "A2", "51.3385, 0.8130", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["whole"]["council"] == "Kent"
    assert cli.main(["place", "EH1 1YZ"]) == 2 and "England only" in capsys.readouterr().err
    assert cli.main(["council", "Kent", "--csv", str(tmp_path / "no" / "such.csv")]) == 1
    assert "Could not write" in capsys.readouterr().err


def test_the_assistant_hears_the_reason():
    pytest.importorskip("mcp")
    from mcp.server.mcpserver.exceptions import ToolError

    from road_collision_risk import mcp_server

    with pytest.raises(ToolError, match="England only"):
        mcp_server.nearest_stretch("EH1 1YZ")
    assert mcp_server.council_list("Kent", 2)["council"] == "Kent"


def test_nothing_calls_a_road_dangerous():
    said = json.dumps([tool.road("A2", "51.3385, 0.8130"), tool.council("Kent", 3)]).replace(tool.NOT_SAFE, "").lower()
    for phrase in ("is dangerous", "is safe", "unsafe", "accident blackspot"):
        assert phrase not in said
