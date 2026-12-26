# Method

## The question

A stretch of road has a few injury collisions on record, or none. Is that more than a road like it would have anyway, or is there too little to tell?

The tool sets three numbers side by side: the **record**, the **expected number** on roads like it, and a **blend** of the two with a range. The blend is a known method in road safety, called empirical Bayes. It is not our invention. What we add is the expected number for every public road in England from open data, a test in councils left out, and a plain "too thin to judge".

## Data

| What | Number |
|---|---|
| Injury collisions recorded by the police in Great Britain, 2021 to 2025 | 513,801 |
| In England | 477,483 |
| In England, with a position | 477,446 |
| Put on a stretch of road | 475,727 |
| Not matched, no road near enough | 1,719 |
| Stretches of road | 1,038,111 |

**Collisions.** The Department for Transport's file of all collisions the police recorded. DfT says that "there is no legal requirement for all personal injury collisions to be reported to the police" ([background information, 2025](https://www.gov.uk/government/statistics/reported-road-casualties-great-britain-final-results-2025/rrcgb-2025-background-information)). Crashes with damage only are never in it.

**Staffordshire and Stoke-on-Trent.** DfT's [list of known data issues](https://www.gov.uk/government/publications/reported-road-casualty-statistics-background-quality-report/road-casualty-statistics-known-data-issues) says that this police force did not send in all its collisions from 2017 to 2023. The file shows 820, 508 and 882 collisions in 2021 to 2023 and 1,498 and 1,654 in 2024 and 2025. We left both councils out of the formula and the test. The tool shows their record and gives no verdict.

**Two other police forces.** The same DfT list says that some records of Avon and Somerset for 2022 may be missing or incomplete, and gives no size for that gap. It says that some collisions of Greater Manchester came too late to be counted around 2021 and 2022, and that the overall totals are not significantly different from those published. By that account, late returns do not explain why the councils there have about half of what roads like theirs have elsewhere. It also says that Greater Manchester and others have pointed to differences in the 2025 figures, which DfT has still to look into. We kept both areas in the formula, the test and the tool.

**Roads.** OS Open Roads, October 2026. We leave out private drives and back alleys ("restricted local access" and "secondary access" roads) and guided busways.

**Traffic.** DfT's average vehicles a day. A stretch of a numbered road takes the figure of the nearest count point on the same road number, if one is within 5 km. That gives a figure to 95% of A road stretches, 15% of B road stretches and no C or unclassified road. Many of these figures are DfT's own estimates. A slip road or a roundabout gets the traffic of its main road, not its own.

**Homes and shops near by.** We count postcodes in squares of 300 m, 500 m and about 2 km around the road. They stand in for how built-up a place is. A road is "in a built-up area" here if there are 10 postcodes or more in the 500 m square, on average along it. This is not the official definition of urban.

## Stretches

1. Links of the same class, number and name are one road where exactly two of them meet.
2. All links of a roundabout are one stretch. Slip roads are kept apart.
3. A road over 1.5 km is cut into equal pieces of about 1 km.
4. The two sides of a dual carriageway are one stretch.
5. A piece under 100 m joins the longest piece of the same road that it touches.

Where a road is cut is a choice, and another cut would move single collisions from one piece to the next. That is why the tool also gives the road as a whole.

## Which road a collision belongs to

The police name the class and number of the road. We look for that number up to 100 m away (276,968 collisions). If there is none, we take the nearest road of the class they named, up to 50 m away (194,119). If there is none, the nearest road of any class, up to 50 m (4,640). A collision at a junction therefore belongs to the road that the police named first.

DfT has tried a [similar match on the better, closed road map of Ordnance Survey](https://www.gov.uk/government/statistics/matching-stats19-collision-data-to-a-road-network-feasibility/matching-stats19-collisions-to-a-road-network-feasibility). We have not checked single matches by hand.

## The expected number

For each of ten kinds of road there is one log-linear formula (Poisson regression). It uses:

- the length, the number of junctions, junctions with main roads and with roundabouts, dead ends, bends, and whether it is a dual carriageway
- postcodes near by
- vehicles a day, where known.

A council's roads never help to make the formula that is used for them. The formula for a road in Kent comes from other councils.

How much the expected number moves when one thing changes and the rest stays the same:

| If a road had | A road | B road | C road | Unclassified road |
|---|---|---|---|---|
| twice the length and junctions | +110% | +90% | +86% | +213% |
| twice the traffic, where known | +41% | +18% | not known | not known |
| twice the postcodes near by | +57% | +47% | +58% | +87% |
| twice the junctions | +0% | +9% | +8% | +27% |
| twice the bends | -1% | -3% | -5% | -3% |

These are links in the data, not causes. "Twice the bends" does not say what straightening a road would do.

## The blend

Roads with the same expected number do not all have the same long-run number. They spread around it. We fit how much, for each kind of road in built-up areas and in the country (a negative binomial model). Then

```text
blend = (spread + record) / (spread / expected + 1)
```

A small expected number gives the record little weight. The range the tool shows is the middle 80% of what the **long-run number** may be. It is not a range for the next count. The next count also has the luck of its years in it, so it needs a wider range. The tool does not show that one, but the test uses it, because only counts can be observed.

**Verdict.** "More than expected" means that the chance of a long-run number above the expected one is at least 90%. "Fewer" means at most 10%. Everything between is "too thin to judge".

On minor roads a few stretches have many collisions and most have none. There an empty record can count as "fewer" with less than one expected. We checked this after the test: where less than one was expected in three years, such stretches also went on to have about a third of the expected number.

**Against the same council.** The second comparison multiplies the expected number by what the council's whole record is of its own expected number (with 50 collisions added to both). It has its own spread.

**A whole road.** The tool adds the stretches of a road up, without its slip roads and roundabouts. It says how many of those there are and gives them only where nothing else has the name or number. Asked by number, it joins pieces with that number. Asked by name, it joins pieces with that name and the same road number as the piece nearest to the place, or without a number if that piece has none. The gap between two pieces can be up to 400 m. The road's own slip roads and roundabouts can lead from one piece to the next, so that a road does not stop at a large junction, but they are not added to the sum. Pieces that are still apart are counted in a separate line of the answer. Pieces with the name that was asked for but another road number, or none, are not added either, because the test took name and number together. The answer lists them for each number, with what they have on record. The test made whole roads by a simpler rule: stretches with the same name and number in one council whose middles are up to 1.6 km apart. So the roads in the test are like those in the answers, but not always the same. Stretches of one road are more alike than any two roads, so their luck is partly shared. We fitted how much on 43,640 roads in the choosing councils: 0.5, where 0 is nothing in common and 1 is one shared luck. Then we tested it on 55,911 other roads, those with a name, two stretches or more, and at most 10 km. The choice makes little difference:

| Whole roads | Wider next-count range held | The same where one or more expected | Called more | Later, against expected |
|---|---|---|---|---|
| As the tool does it | 80% | 79% | 1,808 | 2.0 times |
| As if stretches had nothing in common | 80% | 78% | 1,583 | 2.0 times |
| As if all stretches shared one luck | 80% | 79% | 1,961 | 2.0 times |

## The test

We wrote the rules down before scoring anything. The 151 councils outside Staffordshire were split at random inside each region: 61 to choose the method on, and 90 for the test. The methods saw the records of 2021 to 2023 and forecast 2024 and 2025. The rule: a more complicated method replaces a simpler one only if its error (Poisson deviance) is at least 2% lower on the choosing councils, with the whole 95% range above nought.

**On the choosing councils**, the formula was 7.4% better than the plain blend, and better in 61 of 61. Boosted trees (machine learning) with the same readings were 1.3% better than the formula. That is under 2%, so the formula is the tool.

**On the 90 test councils**, the formula was 7.3% better than the plain blend (95% range 6.7% to 8.0%, better in 89 of 90). The trees were 1.8% better than the formula, still under the bar. Taking the record in matters more than the choice of formula: the blend was 13.4% better than the formula without the record.

The next table shows which readings do the work. Each row is the same formula with fewer readings, or with other years. Homes and shops near by matter most. Traffic adds little, because it is unknown for most roads.

| Compared with the plain blend | Error lower by | 95% range |
|---|---|---|
| **Formula, all readings (the tool)** | 7.3% | 6.7% to 8.0% |
| Formula, length only | -2.2% | -2.7% to -1.7% |
| Formula, with traffic | -1.6% | -2.1% to -1.2% |
| Formula, with homes near by | 5.2% | 4.6% to 5.8% |
| Formula, with road shape | 2.7% | 2.2% to 3.2% |
| Formula, all but traffic | 7.0% | 6.4% to 7.7% |
| Formula, all but homes near by | 3.1% | 2.7% to 3.6% |
| Formula, all but road shape | 5.6% | 5.0% to 6.2% |
| All readings, other years: 2021 to 2022, then 2023 to 2024 | 8.7% | 7.9% to 9.6% |
| All readings, other years: 2022 to 2024, then 2025 | 5.5% | 5.1% to 6.1% |

What happened later on the stretches of each verdict:

| Verdict from 2021 to 2023 | Stretches | Recorded then, a year | Expected, a year | Recorded in 2024 and 2025, a year |
|---|---|---|---|---|
| More than expected | 6,877 | 17,387 | 5,354 | 11,820 |
| Too thin to judge | 553,650 | 33,735 | 39,170 | 35,231 |
| Fewer than expected | 6,775 | 2,116 | 9,377 | 4,210 |

The verdict inside the same council holds up too, though less strongly. Stretches with more than expected there went on to have 1.9 times what roads like them in the same council had.

**The range.** The wider range for the next count was built to hold 80% of later counts, and held 80.0%. By council that ran from 75% in City of London to 82% in Islington. The tool does not show this range.

The range it does show is for the long-run number. Brought to two years, it held the later count on 48% of the 6,537 stretches with five or more recorded in 2021 to 2023, and on 72% if both ends are rounded outwards to whole numbers. That is no fault of the range, as it was not made for the next count. But nobody should read it as "8 in 10 later counts will be in here".

**Fatal and serious collisions.** There are far fewer of them. We used the same forecasts times the share that was fatal or serious. For fatal and serious collisions the gain is 2.6%. The top 5% of road length by this tool held 39.9% of the later ones, against 30.4% for the record of fatal and serious collisions alone. So a road should not be ranked by its few serious collisions alone.

## What changed after we had seen the test

We ran the test three times, because we found faults in the data. The gain over the plain blend was 7.3% each time.

1. **Nottingham.** In the first run the outline of Nottinghamshire covered the city, so Nottingham's roads were filed under the county.
2. **Bridges over tidal water.** In the first two runs the outlines of the councils stopped at the tide line. Tower Bridge and others were missing, and the collisions on them were put on the short road ends beside them. Water within 3 km of England now belongs to the nearest council, unless Wales or Scotland is nearer.
3. **A slip in the council comparison.** In the second run some councils were pooled with others by mistake. That touched only the comparison inside a council.
4. **The comparison inside a council.** The first test showed how much whole councils differ from the formula. So we tried a "local level": the expected number times what the council's own record is of it. On the choosing councils that lowered the error by only 1.0%, less than the 2% we had asked for. So the verdict stays the comparison with England, and the comparison with the same council is shown as a second line, because it answers another question.
5. **The whole road** was added after the first test. Its one number was fitted on the choosing councils only.

No reading, limit or level of the verdict was changed after the test.

## Limits of the test

- The test asks whether the police recorded more collisions later. It cannot ask whether more collisions happened.
- The test used three years of records to look two years ahead. The tool uses all five years, 2021 to 2025. Five years should judge a little better than three, but nobody can test that yet.
- 2021 had less traffic because of the pandemic. The table above has the same comparison without it.
- The later records come from the same police forces as the earlier ones. A force that records less will do so in both, and the test cannot see that.
- We compared stretches as we cut them. Other cuts were not tested.
- Roads built or renumbered between 2021 and 2026 are on the map as they are now.
