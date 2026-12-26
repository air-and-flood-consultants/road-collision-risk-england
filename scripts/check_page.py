"""Compare the page's own sums with the tool, in a real browser.

    python scripts/check_page.py          adds a check to docs/index.html. Open the page: the title says how many answers agree.
    python scripts/make_map.py            writes the clean page again. Always do this afterwards.

The check compares road, council, figures and both verdicts of 3,000 stretches, and the list of every council, taps every row of 25 lists,
and searches for nine roads, two of them by names that are not on the map.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from make_map import pack  # noqa: E402
from road_collision_risk import tables, tool  # noqa: E402
from road_collision_risk.cli import num  # noqa: E402

JS = """
<script>(()=>{const T=%s;const go=()=>{if(!document.body.dataset.ready)return setTimeout(go,200);let ok=0,bad=[];
for(const[i,want]of T.asks){const x=see(i),h=here(i),got=[label(i),DATA.councils[S.council[i]][0],kind(i),S.metres[i],S.recorded[i],S.serious[i],num(S.expected[i]),num(x.mid),num(x.lo),num(x.hi),x.verdict,x.verdict?num(S.expected[i]*level(i)):null,x.verdict?h.verdict:null,x.verdict?needed(S.expected[i],S.spread[i]):null].join('|');if(got===want)ok++;else bad.push([want,got])}
let lists=0,off=[],taps=0,wrong=[];T.lists.forEach(([c,many,first],k)=>{$('go').value=c;$('road').value='';council(false);const r=[...document.querySelectorAll('#list tbody tr')];const n=(document.querySelector('#list p').textContent.match(/^[\\d,]+/)||['0'])[0].replace(/,/g,'');if(+n===many&&JSON.stringify(r.slice(0,10).map(q=>+q.dataset.i))===JSON.stringify(first))lists++;else off.push([c,n,many,r.slice(0,10).map(q=>+q.dataset.i),first]);
if(k<25)for(const q of r){q.onclick(new Event('click'));const said=$('answer').textContent;if(said.includes(label(+q.dataset.i))&&said.includes(c))taps++;else wrong.push([c,q.dataset.i])}});
let found=0;for(const[c,r,n]of T.roads){$('go').value=c;$('road').value=r;council();const q=[...document.querySelectorAll('#list tbody tr')].map(x=>+x.dataset.i),said=$('list').textContent;if(n===0){if(!q.length&&said.startsWith(`Nothing was found by the name ${r} in ${c}. This says nothing about the road.`)&&!said.includes('judge'))found++;else off.push([c,r,n,said])}else if(q.length===Math.min(n,60)&&q.every(i=>DATA.councils[S.council[i]][0]===c)&&$('answer').textContent.includes(c))found++;else off.push([c,r,n,q.length])}
document.querySelector('h1').textContent=`${found} of ${T.roads.length} road searches, ${ok} of ${T.asks.length} answers agree, ${lists} of ${T.lists.length} lists, ${taps} rows opened, ${wrong.length} did not. `+JSON.stringify([bad.slice(0,3),off.slice(0,3)]);scrollTo(0,0)};go()})()</script>
"""


def main():
    keep, _, _ = pack()
    at = {int(k): i for i, k in enumerate(keep)}
    rng = np.random.default_rng(1)
    asks = []
    for i in rng.choice(len(keep), 3000, replace=False):
        r = tool._one(int(keep[i]))
        k, c = r["likely"], r["in_the_council"]
        row = [r["road"], r["council"], r["kind"], r["metres"], r["recorded"]["collisions"], r["recorded"]["fatal_or_serious"], num(r["expected"]), num(k["middle"]), num(k["low"]), num(k["high"]), r["verdict"], num(c["expected"]) if c else None, c["verdict"] if c else None, r["needed_for_more_than_expected"] if c else None]
        asks.append([int(i), "|".join("" if x is None else str(x) for x in row)])
    lists = []
    for name in tables.councils()["name"]:
        if name in tool.STAFFORDSHIRE:
            continue
        r = tool.council(name, 10)
        lists.append([name,r["more_than_expected"], [at[x["stretch"]] for x in r["list"]]])
    s, names, roads = tables.stretches(), tables.councils()["name"], []
    for council, road in (("Kent", "lower rd"), ("Southwark", "a205"), ("Leeds", "The Headrow"), ("York", "A19"), ("Cornwall", "A30"), ("Staffordshire", "A34"), ("Hammersmith and Fulham", "A219 Fulham High Street"), ("Kent", "Lower Road, Teynham"), ("Kent", "Lower Raod")):
        want = tool._plain(road)
        roads.append([council, road, sum(names[s.authority[i]] == council and want in (tool._plain(s.names[s.number[i]]), tool._plain(s.names[s.name[i]]), tool._plain(tool.label(i))) for i in keep)])
    print(roads)
    assert [n > 0 for _, _, n in roads] == [True] * 7 + [False] * 2  # the last two are not found, and the page must not judge them
    f = ROOT / "docs/index.html"
    f.write_text(f.read_text(encoding="utf-8").replace("</body>", JS.replace("%s", json.dumps({"asks": asks, "lists": lists, "roads": roads}).replace("</", "<\\/")) + "</body>"), encoding="utf-8")
    print(f"{len(asks)} answers and {len(lists)} lists to compare. Open the page.")


if __name__ == "__main__":
    main()
