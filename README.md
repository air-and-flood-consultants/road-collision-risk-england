# road-collision-risk-england

**Is this stretch of road really worse than others like it, or is the record too thin to tell?**

Parishes ask councils to look at a road. Councils mostly act where the police have recorded injuries, often a handful in several years. In June 2026 [Teynham Parish Council in Kent](https://www.teynhamparishcouncil.gov.uk/Lower_Road_June_2026_52921.aspx) asked for a review of Lower Road and said that official data does not show the true extent.
[Cheshire East Council](https://cheshireeast.gov.uk/highways_and_roads/road-safety/road-collision-data.aspx) writes that it cannot put first the places where records show damage only or near misses.

**What this tool cannot do comes first.** It uses only collisions where the police recorded an injury. The crashes and near misses that Teynham says are missing from the record are missing here too. What it can say is whether the record that exists is enough to judge a road by.

Pick a stretch of any public road in England. You get:

1. the injury collisions recorded there from 2021 to 2025
2. how many would be expected on roads like it
3. a blend of the two, with a range
4. a verdict: more than expected, fewer than expected, or **too thin to judge**.

- A **road safety or highways officer** decides whether a road that a parish or a planning application raises deserves a site visit, a study or nothing yet.
- A **parish council or neighbourhood forum** checks what the record can carry before it asks.

[Open the demo page](https://air-and-flood-consultants.github.io/road-collision-risk-england/) · [Method](docs/METHOD.md) · [Data and licences](DATA-LICENCES.md)

## What we found

- **Most roads have no record at all.** 873,635 of 1,038,111 stretches (84%) have no injury collision on record in five years.
- **For most of them that proves nothing.** On 94% of all stretches the record is too thin to judge. An empty record is not a clean bill of health: 500,243 stretches with nothing on record in 2021 to 2023 had about 13,510 injury collisions a year in 2024 and 2025, 26% of all in the test.
- **Few stand out.** 19,674 stretches (1.9%) have more than expected, and 22,095 have fewer. 17,882 have more than roads like them in the same council. Many may only be busy. London has 4,096 on 62,144 stretches, Birmingham 574 on 10,887 and York 78 on 3,516.
- **How many it takes depends on the road.** A typical 1 km of A road in a built-up area needs 16 recorded in five years before the tool says "more than expected". An unclassified road there needs 5, and a C road in the country 3.
- **A bad run rarely lasts in full.** In the test, stretches called "more than expected" went on to have 2.2 times the expected number, but only 68% of the pace of their own record.
- **Whole councils differ.** In the test the record of a council ran from 0.4 times the formula in Rutland to 2.4 times in Haringey. All ten councils of Greater Manchester have 41% to 60% of what roads like theirs have elsewhere. We do not know how much of that is the roads and how much is how the police record. That is why every answer has a second line, against roads in the same council.

## How good is it?

**The well-known method does most of the work.** We gave each method the records of 2021 to 2023 and compared its forecast with what the police recorded in 2024 and 2025, in 90 councils. Each council was forecast with a formula made in other councils. The simple rival is the plain blend: the record of the stretch, blended with the average for that kind of road.

| Method | Error (lower is better) | Later collisions on its top 5% of road length |
|---|---|---|
| The police record alone | cannot be scored | 42.9% |
| Plain blend: average for the kind of road | 376 | 44.7% |
| **This tool: blend with the formula** | 348 | 45.4% |
| Machine learning, blended | 342 | 45.6% |

- Our formula adds a modest gain. Its error is 7.3% lower than the plain blend (95% range 6.7% to 8.0%), and lower in 89 of 90 councils.
- The gain is not the same everywhere. It is 2.8% on motorways and A roads and 10.6% on minor roads in built-up areas.
- **To rank main roads you do not need this tool.** There the police record alone does as well: 36.7% against 36.7% of later collisions on the top 5% of road length.
- Machine learning had only 1.8% lower error than the formula. We had set a bar of 2% beforehand, so we kept the formula, which anyone can read.
- The range is meant to hold 80% of what comes next. It held 80% of the later counts.

| Kind of road | Stretches tested | Called more | Later, against expected | Too thin to judge | Range held | Gain over the plain blend |
|---|---|---|---|---|---|---|
| Motorways and A roads | 24,674 | 1,879 | 2.0 times | 79% | 79% | 2.8% |
| B roads | 14,931 | 711 | 2.2 times | 89% | 79% | 2.2% |
| Minor roads in built-up areas | 383,225 | 2,719 | 2.7 times | 99% | 80% | 10.6% |
| Minor roads in the country | 130,345 | 1,146 | 4.0 times | 99% | 80% | 4.4% |
| Roundabouts | 5,554 | 231 | 2.6 times | 91% | 80% | 6.4% |
| Slip roads | 8,573 | 191 | 3.1 times | 97% | 81% | 5.6% |

"Later, against expected" is for the stretches called "more than expected": how many collisions they had in 2024 and 2025, against the number expected on roads like them.

## Use it

Not a programmer? The [demo page](https://air-and-flood-consultants.github.io/road-collision-risk-england/) needs nothing installed. Choose the council, type the road, and tap a line on the map.

The rest is for whoever looks after your data. You need [Python](https://www.python.org/downloads/) 3.10 or later. Open a terminal (Terminal on a Mac, PowerShell on Windows) and type these lines one at a time. They make a folder called `roads` and put the tool in it.

On a Mac:

```bash
python3 -m venv roads
roads/bin/python -m pip install https://github.com/air-and-flood-consultants/road-collision-risk-england/archive/refs/heads/main.zip
roads/bin/road-collision-risk road "Lower Road" "51.3405, 0.8060" --km 3
```

On Windows:

```powershell
py -m venv roads
roads\Scripts\python -m pip install https://github.com/air-and-flood-consultants/road-collision-risk-england/archive/refs/heads/main.zip
roads\Scripts\road-collision-risk road "Lower Road" "51.3405, 0.8060" --km 3
```

The place is a full postcode, or a latitude and longitude. The answer has these lines near the top:

```text
Lower Road, Kent: 5 stretches, 4.9 km together, within 3 km of 51.34050, 0.80600.

The road as a whole:
  Recorded in five years:   13 injury collisions, 4 of them fatal or serious (2021: 4, 2022: 3, 2023: 1, 2024: 1, 2025: 4)
  Expected on roads like it: 4.5
  Blend of the two:          11, range 7.4 to 15
  Verdict:                   MORE THAN EXPECTED
  In the same council:       5.5 expected, more than expected
  It takes 9 recorded in five years to say "more than expected" here, and 10 against roads in the same council.
```

The examples below leave out the `roads/bin/` or `roads\Scripts\` in front.

**The stretch nearest to a place:**

```bash
road-collision-risk place "51.5010, -0.1246"
```

**Stretches in one council with more than expected**, compared with roads like them in the same council, and written to a spreadsheet:

```bash
road-collision-risk council Kent --most 20 --csv kent.csv
```

Add `--kind minor` to leave out motorways and A roads, and `--json` to get every number.

### With an AI assistant

The same questions are available to Claude, ChatGPT and other assistants that can use tools through the Model Context Protocol (MCP), the common way to plug a program into an assistant. Install with the extra part, then add a local server that runs `road-collision-risk-mcp` from the same folder.
On a Mac (on Windows, start the line with `roads\Scripts\python`):

```bash
roads/bin/python -m pip install "road-collision-risk-england[mcp] @ https://github.com/air-and-flood-consultants/road-collision-risk-england/archive/refs/heads/main.zip"
```

## What is new here

The blend is a well-known method (empirical Bayes). New is an answer for one stretch that you choose, on minor roads too, with a range, a test in councils left out, and a plain "too thin to judge".

- [CrashMap](https://www.crashmap.co.uk/) shows the recorded collisions on a map, back to 1999. **Look there for the single collisions.** It does not say how many to expect.
- [Open Road Risk](https://github.com/ThomasHSimm/open-road-risk) is the nearest to this. It is an open project that ranks every road link in Great Britain by risk, with more data than we use, such as speed limits and gradients. It gives a rank and not a range, and advises against using its predicted counts as they are. Its page describes a test in areas left out for the traffic part, and we found none for the collision ranking.
- [Road Safety Foundation](https://roadsafetyfoundation.org/) publishes risk maps of motorways and A roads. They do not cover local roads.
- [RSAT](https://www.rsat.co.uk/data) finds places with many recorded collisions. It has no expected number.
- [stats19](https://github.com/ropensci/stats19) downloads the same records for the R language.

If you know of another open one, please open an issue and we will link to it.

## Limits

- **The record is not complete.** Injuries that nobody reported are missing, and all crashes with damage only. The police record also differs from force to force.
- **It does not say that a road is safe or dangerous, or why collisions happened.** "Fewer than expected" is not a clean bill of health.
- **Read bridges over wide water with care.** They have few homes near them, so the expected number comes out low. "More than expected" there may say little about the bridge.
- **More than expected may only mean a busy road.** Traffic is known here for nearly all A roads and for almost no minor road.
- **Many of the traffic figures are estimates**, and the count point can be up to 5 km away on the same road number.
- **It looks back.** It cannot see what changed on a road since 2021, such as a new speed limit or crossing. It gives no advice on either.
- **Where a road is cut into stretches is our choice.** One collision more or less on a short stretch can change its verdict. 1,129 of the stretches called "more than expected" are under 100 m long. Look at the road as a whole too.
- **A collision at a junction counts on the road the police named first.** A road on the border of two councils is given to one of them.
- **Staffordshire and Stoke-on-Trent get no verdict.** The Department for Transport says that the police there did not send in all collisions up to 2023. It lists smaller gaps for Greater Manchester and for Avon and Somerset. Those councils do get a verdict, so read it with that in mind.
- **The test used three years of records. The tool uses five.** So the scores above belong to the method, and not to the exact figures on the page.
- **England only.** A postcode is only the middle of its area, to the nearest 100 m.

## Rebuild it

`data/` holds the tables the tool needs. To build them again, download this repo, open a terminal in its folder and give `<folder>` as a full path outside it. The downloads are about 1.4 GB, and the folder needs 3 GB.

```bash
python -m pip install -e ".[build,mcp,test]"
python scripts/fetch_data.py --raw <folder>
python scripts/read_roads.py --raw <folder>
python scripts/build_stretches.py --raw <folder>
python scripts/match_collisions.py --raw <folder>
python scripts/choose.py --raw <folder>
python scripts/evaluate.py --raw <folder>
python scripts/whole_roads.py --raw <folder>
python scripts/explain.py --raw <folder>
python scripts/build_data.py --raw <folder>
python scripts/make_map.py
python -m pytest
```

The road map and the collision file are replaced by newer ones over time. A later download gives slightly different numbers.

## Licence

Code: Apache 2.0. Data: Open Government Licence v3.0, see [DATA-LICENCES.md](DATA-LICENCES.md). Made by [Air & Flood Consultants](https://www.airandfloodconsultants.co.uk).
