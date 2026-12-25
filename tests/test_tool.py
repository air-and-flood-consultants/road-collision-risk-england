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
    said = {n for k, n in c["name"].items() if "may be missing" in tool._council_words(c.loc[k])}
    assert said == {"Bolton", "Bury", "Manchester", "Oldham", "Rochdale", "Salford", "Stockport", "Tameside", "Trafford", "Wigan", "Bath and North East Somerset", "Bristol, City of", "North Somerset", "South Gloucestershire", "Somerset"}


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
