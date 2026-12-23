# A pre-registered baseline for MISO's transmission expansion (P6)

**Status:** built in round 49 (2026-12-23) ([policy_track_proposal.md](../policy_track_proposal.md) §4, P6). The hub half of the baseline is computed and sealed; the nodal half has its plan fixed and waits for the Stage C store.
- **The seal (SHA-256 of the baseline and the plan):** `3a3db9c564347a1b02c6d4b92e1efe1640e1ad06e8b15126c0dca4a0985953f5`.
- **Reproduce:** `uv run evobots policy baseline` (a few seconds on the hub data). It writes [data/policy/transmission.json](../data/policy/transmission.json), which the app shows under **Policy → Transmission baseline**. Run again, it must give the same hash; the command refuses to overwrite a seal with different numbers.
- **Code:** `src/evobots/policy/transmission_baseline.py`. **Formulas:** [maths.md §13](../maths.md#13-a-pre-registered-transmission-baseline-p6). **Tests:** `tests/test_transmission_baseline.py`.

---

## 1. The question

In July 2022 MISO's board approved the first portfolio of its Long Range Transmission Planning (LRTP Tranche 1): 18 projects in the Midwest subregion, about $10.3 billion, planned in service by 2030 [verify: the approval month and current in-service dates, from MISO's MTEP status reports]. A second portfolio, Tranche 2.1 (24 projects, about $21.8 billion, approved December 2024), is planned in service from 2032 to 2034 [verify].

**The question:** when Tranche 1 is in service, will congestion-driven price separation in the Midwest fall, relative to its own history and to MISO South?

**Why now:** any study run after 2030 can choose its measures, years and comparison once the answer is visible. This module applies the project's sealed-year discipline to policy evaluation instead: the baseline and the analysis plan are computed now, from data before the hold-out, and fixed with a hash. The evaluation runs once, after the lines are in service, with the plan unchanged.

---

## 2. Design

- **Years.** Evaluation years run 22 September → 21 September, the boundary of the project's sealed year, so the baseline and evaluation years cover the same seasons. MISO publishes the congestion component from 2005-06-16, so the baseline holds the 20 full years 2005-09-22 → 2025-09-21. The sealed year (2025-09-22 → 2026-09-21) is not read: the hub table is cut at 2025-09-21, and every function refuses a later day.
- **Panels**, fixed in the plan:
  - **Midwest core**: the Illinois, Michigan and Minnesota hubs. They are priced on every day since 2005 and lie in Tranche 1's footprint. This is the treated panel.
  - **South**: the Arkansas, Louisiana and Texas hubs (MISO South joined 2013-12-19; full years from 2014–15). Tranche 1 builds no line there, so this is the comparison panel.
  - **All hubs**: every hub priced in the year. Its membership changes, so it is reported and not tested.
- **Measures per panel and year:**
  - **congestion separation**: the mean over hours of the mean absolute difference of the DA congestion component (MCC) between every pair of the panel's hubs, $/MWh. The losses component is left out, so this is the congestion part of the DA price gaps;
  - **relative separation**, the primary measure: separation ÷ the panel's mean DA price. A change in gas prices that scales every price, and so every gap, does not read as a change in congestion;
  - **congestion share** of each hub: mean |MCC| ÷ mean DA price, a ratio of means as in feature 7;
  - **separated hours**: the share of hours in which the panel's congestion components span more than $5/MWh;
  - **price groups**: Stage D's grouping (Spearman correlation, average linkage, cut at 1 − ρ ≤ 0.25) applied to the year's daily mean congestion components. At the hubs a group of one counts, since there are only three to eight hubs; at the nodes Stage D's rule drops groups of one.
- **Placebo evaluations.** The real evaluation compares a two-year window (2030–31 and 2031–32) with the last five baseline years (2020–21 → 2024–25), five years earlier. The same comparison is made for every window inside the baseline that fits: each two-year window against the five years that end five years before it. These nine changes show how large a change arises without a new portfolio of lines.
- **Assumptions:** the hubs only, for now; MISO's published DA MCC is the congestion component; the plan names its controls in advance but cannot rule out every other change by 2030.

---

## 3. The baseline (obs., `docs/data/policy/transmission.json`, computed 2026-12-23)

### 3.1 Year by year

Midwest core unless stated. Price: the panel's mean DA LMP, $/MWh. Groups: Stage D's groups among every hub priced in the year.

| Year | Price | Separation ($/MWh) | Relative | Congestion share | Separated hours | South relative | Hub groups |
|---|---|---|---|---|---|---|---|
| 2005–06 | 46.21 | 6.96 | 15.1% | 9.0% | 53% | – | 3 of 3 |
| 2006–07 | 47.06 | 9.02 | 19.2% | 10.8% | 60% | – | 3 of 3 |
| 2007–08 | 50.89 | 6.47 | 12.7% | 8.0% | 53% | – | 3 of 3 |
| 2008–09 | 29.93 | 4.58 | 15.3% | 9.5% | 51% | – | 3 of 3 |
| 2009–10 | 32.34 | 4.94 | 15.3% | 9.4% | 55% | – | 3 of 3 |
| 2010–11 | 31.55 | 6.29 | 20.0% | 12.4% | 69% | – | 3 of 3 |
| 2011–12 | 27.81 | 4.88 | 17.6% | 10.8% | 58% | – | 4 of 4 |
| 2012–13 | 30.49 | 3.89 | 12.8% | 8.0% | 43% | – | 4 of 4 |
| 2013–14 | 38.31 | 8.96 | 23.4% | 15.0% | 60% | – | 4 of 4 |
| 2014–15 | 28.29 | 4.01 | 14.2% | 9.1% | 47% | 9.3% | 7 of 7 |
| 2015–16 | 24.13 | 3.84 | 15.9% | 10.4% | 44% | 10.0% | 6 of 7 |
| 2016–17 | 26.44 | 3.39 | 12.8% | 9.6% | 38% | 12.7% | 7 of 7 |
| 2017–18 | 28.58 | 3.44 | 12.0% | 8.9% | 33% | 12.2% | 7 of 7 |
| 2018–19 | 27.68 | 2.48 | 8.9% | 5.7% | 24% | 8.3% | 8 of 8 |
| 2019–20 | 21.34 | 3.20 | 15.0% | 9.5% | 35% | 9.3% | 6 of 8 |
| 2020–21 | 31.11 | 4.03 | 13.0% | 7.9% | 35% | 15.1% | 5 of 8 |
| 2021–22 | 58.42 | 10.41 | 17.8% | 11.7% | 74% | 3.8% | 5 of 8 |
| 2022–23 | 34.45 | 6.07 | 17.6% | 11.7% | 52% | 6.6% | 5 of 8 |
| 2023–24 | 28.58 | 4.06 | 14.2% | 9.4% | 43% | 5.3% | 5 of 8 |
| 2024–25 | 37.57 | 5.56 | 14.8% | 9.6% | 52% | 9.3% | 5 of 8 |

### 3.2 Placebo evaluations

| Reference years | Window | Log change of relative separation |
|---|---|---|
| 2005–06 → 2009–10 | 2015–16 → 2016–17 | −0.076 |
| 2006–07 → 2010–11 | 2016–17 → 2017–18 | −0.283 |
| 2007–08 → 2011–12 | 2017–18 → 2018–19 | −0.432 |
| 2008–09 → 2012–13 | 2018–19 → 2019–20 | −0.300 |
| 2009–10 → 2013–14 | 2019–20 → 2020–21 | −0.241 |
| 2010–11 → 2014–15 | 2020–21 → 2021–22 | −0.132 |
| 2011–12 → 2015–16 | 2021–22 → 2022–23 | +0.056 |
| 2012–13 → 2016–17 | 2022–23 → 2023–24 | +0.007 |
| 2013–14 → 2017–18 | 2023–24 → 2024–25 | −0.077 |

The 5th percentile of the nine changes, the pre-registered threshold, is **−0.379**.

### 3.3 What the baseline says

- **The level to beat.** Over the reference years 2020–21 → 2024–25, the congestion part of the gaps between the three Midwest hubs averaged $6.03/MWh, or **15.5 % of the price**. H1 needs the evaluation window's mean to fall below **10.6 %** (a log change of −0.379) and to fall by more than in MISO South.
- **Dollar gaps follow fuel prices; relative gaps much less.** Separation reached $10.41/MWh in 2021–22, when the mean price was $58; relative to the price, that year (17.8 %) was close to 2006–07 (19.2 %) and below 2013–14 (23.4 %). This is why the primary measure is relative.
- **The gaps have already narrowed once.** Relative separation fell from about 16 % in 2005–2014 to 8.9 % in 2018–19, and rose again after 2020. Four of the nine placebo windows fell by a log change of 0.24 or more. The 2015–2019 fall coincides with MISO's earlier Multi-Value Project portfolio (approved 2011) entering service [verify: MVP in-service years], so the threshold is set by a baseline that already contains one round of new lines: it is demanding.
- **The three Midwest hubs never form one group.** Their daily congestion components are too weakly correlated to pass Stage D's cut, so the core panel shows three groups in every year, and the group count is not a useful hub-level test. Among all hubs, the count fell from 6–8 groups (2014–15 → 2019–20) to 5 of 8 in every year from 2020–21, when the four South hubs moved as one group while each Midwest hub stayed alone; group counts become informative at the nodes.

---

## 4. The analysis plan (sealed with the baseline)

- **H1:** in the evaluation window, relative congestion separation in the Midwest core panel is lower than in its last five baseline years, by more than chance variation in the baseline, and falls by more than in MISO South.
- **Primary measure:** Midwest core relative separation.
- **Secondary measures:** Midwest core separation in $/MWh, congestion share and separated hours; the count of groups among all hubs (reported); at the nodes, relative separation, the median and 90th percentile of congestion shares, and the price groups by Stage D's rule; Stage D's group count per calendar year.
- **Window:** two years, 2030-09-22 → 2032-09-21. It starts on the first 22 September on which MISO's published status shows every Tranche 1 project in service, and not before 2030-09-22. If Tranche 2.1 projects enter service inside it, the evaluation is still run and the overlap is reported.
- **Statistics:** the change, log(mean of the window's yearly values) − log(mean of the reference years); the difference in differences, the Midwest change minus the South change over the same years.
- **Decision rule:** H1 is supported when the change is below the 5th percentile of the placebo changes (−0.379) and the difference in differences is below zero. Both numbers are reported whatever they show. MISO South has too few baseline years for a placebo of the difference in differences, so only its sign is used.
- **Controls named in advance:**
  - fuel prices: the primary measure divides by the panel's mean price; Henry Hub gas is reported beside it;
  - MISO South as the comparison panel;
  - wind and solar capacity in MISO (EIA-860M), reported for each year;
  - Tranche 2.1 and other new lines in service in the window, reported;
  - any change to hub definitions or to how MISO computes the congestion component.
- **Run once:** `transmission_baseline.evaluate` on the window's hub prices. It refuses a window that starts before 2030-09-22 or that does not hold two years. The result is published whatever it shows.

The plan is code as well as text: `analysis_plan()` returns it, it is inside the hashed content, and a test checks that the committed plan equals the code's.

---

## 5. The nodal half

The proposal asks for congestion shares at every location and for the yearly number of Stage D price groups. Both need the Stage C store of every location (2,642 locations, 3.8 GB on disk, [project_dossier.md](../project_dossier.md)), which is built from the raw MISO archive and never redistributed. The machine that computed the hub half holds only the bundled hub table.

The nodal measures are already in the sealed plan, and their code is written and tested on a small synthetic store (`nodal_baseline`). To seal them:
1. on the machine that holds the raw MISO archive, run `uv run evobots data build --stage C`, then `--stage D`;
2. run `uv run evobots policy baseline`. The hub half must reproduce its hash; the nodal half is added to the same file with its own SHA-256;
3. commit the file before Tranche 1 is in service.

---

## 6. Limits

- **Four hubs are not a network.** Hub prices average many nodes, so the hub baseline understates separation and cannot say where it changes. The nodal half addresses this.
- **Much else will change by 2030:** wind and solar capacity, load from data centres, retirements, gas prices, and Tranche 2.1 if it arrives early. The plan names these controls in advance; it cannot remove them. The South comparison helps only if those changes reach both regions alike.
- **Nine placebo windows** give a coarse 5th percentile, and they overlap. The threshold is a pre-registered rule, not a precise significance level.
- **MISO may change its hubs or how the congestion component is computed.** The plan requires such changes to be reported; a change large enough to break the measure would be a reason to report the evaluation as not comparable, not to change the plan.

---

## 7. Files

- `src/evobots/policy/transmission_baseline.py`: the measures, the placebos, the plan, the evaluation and the seal.
- `src/evobots/cli.py`: `evobots policy baseline`.
- `src/evobots/pages.py`: the **Policy → Transmission baseline** page.
- `tests/test_transmission_baseline.py`: years, measures, groups, placebos, the evaluation, the committed seal, and the command.
- `docs/data/policy/transmission.json`: the sealed baseline and plan, and the nodal half's status.
