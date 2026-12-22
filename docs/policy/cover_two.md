# Cover 2 (P10): would a default fund sized to the two largest defaults survive the next storm?

**Status:** built in round 46 (2026-12-22) as a module of the policy track ([policy_track_proposal.md](../policy_track_proposal.md) §4, P10).
- **Reproduce:**
  - the run of P8: `uv run evobots run --run-id R201 --last-day 2020-12-31 --evaluations 30000 --seed 1`;
  - then `uv run evobots policy cover2 runs/R201` (about 3 minutes).

  It writes [data/policy/cover2.json](../data/policy/cover2.json), which the app shows under **Policy → Cover 2**.
- **Code:** `src/evobots/policy/cover_two.py`. **Formulas:** [maths.md §11](../maths.md#11-cover-2-p10). **Tests:** `tests/test_cover_two.py`.

---

## 1. The question

Clearing-house standards require enough resources to cover the default of the two members that would cause the largest credit exposure in extreme but plausible conditions (CPMI-IOSCO PFMI Principle 4, "Cover 2"). The standard treats more than two simultaneous defaults as beyond plausible.

Two earlier modules bear on that assumption:
- **Crowding (P8, [crowding.md](crowding.md))** found that trading algorithms picked by backtest on the same history act as one strategy and fail together.
- **The credit laboratory (P2, [credit_laboratory.md](credit_laboratory.md))** found that collateral breaches cluster in storms.

**The question:** would a Cover 2 fund, sized in advance, have survived the storms of 2020–2025? How far short does it fall when the membership is crowded?

**Why it matters:** in PJM in 2018, a single member's default (GreenHat) left about $165 million to the others.

---

## 2. Design

- **Members:** P8's four populations of 80 traders, from run R201, which saw data only up to 2020-03-28:
  - profit-ranked (the best backtests);
  - selected random (the best backtests among unrelated random traders);
  - the diverse MAP-Elites archive;
  - random traders.
- **Default:**
  - Each member posts exactly the collateral the rule asks: the thinnest legal entity, as in P2.
  - In any 2-day block whose loss exceeds that collateral, the member defaults, and its excess falls on the fund.
  - Each block is a scenario.
- **The fund is sized in advance,** from the sizing period 2006-05-01 → 2020-03-27 only:
  - **Cover 2** is the largest, over historical blocks, of the two largest exposures in one block;
  - **Cover 1** is the largest single exposure;
  - **cover-all** is the largest total exposure of all members in one block.
- **The test** is the unseen period 2020-03-30 → 2025-09-21. A block that straddles the boundary is in neither period.
  - In each block, every member short of collateral defaults.
  - The realised mutualised loss is the total of their excesses.
- **Decomposition.** The worst block's multiple of Cover 2 is severity × breadth:
  - **severity** = its two largest exposures ÷ Cover 2: was the storm worse than any historical scenario?
  - **breadth** = its total ÷ its two largest: did more than two members default?
- **Collateral rules:** today's $12 floor, and P9's ten-year 99 % rule reset each May 1.

---

## 3. Results (obs., `docs/data/policy/cover2.json`, computed 2026-12-22)

### 3.1 Funds sized in advance, against what happened

| Collateral rule | Members | Cover 2 fund (scenario block) | Cover-all ÷ Cover 2 in sizing | Worst realised (block) | Defaults | × Cover 2 | Severity | Breadth | Blocks over the fund |
|---|---|---|---|---|---|---|---|---|---|
| MISO today | Profit-ranked | $148,887 (2014-01-07) | 11.4× | $34,712,663 (2022-12-23) | 80 of 80 | 233× | 6.2 | 37.4 | 47 |
| MISO today | Selected random | $153,549 (2014-01-07) | 21.2× | $21,034,662 (2022-12-23) | 78 of 80 | 137× | 6.2 | 22.0 | 30 |
| MISO today | Diverse (archive) | $147,164 (2014-01-07) | 7.0× | $9,258,634 (2022-12-23) | 53 of 80 | 63× | 6.1 | 10.2 | 29 |
| MISO today | Random | $70,269 (2014-01-07) | 2.1× | $1,070,027 (2022-12-23) | 15 of 80 | 15× | 5.8 | 2.6 | 13 |
| Ten-year 99 %, reset each May 1 | Profit-ranked | $124,233 (2014-01-07) | 6.0× | $31,481,442 (2022-12-23) | 80 of 80 | 253× | 6.7 | 37.7 | 12 |
| Ten-year 99 %, reset each May 1 | Selected random | $110,985 (2014-01-07) | 19.2× | $19,009,755 (2022-12-23) | 78 of 80 | 171× | 7.8 | 22.0 | 4 |
| Ten-year 99 %, reset each May 1 | Diverse (archive) | $118,951 (2014-01-07) | 6.7× | $8,464,804 (2022-12-23) | 52 of 80 | 71× | 6.9 | 10.3 | 12 |
| Ten-year 99 %, reset each May 1 | Random | $49,407 (2014-01-07) | 1.9× | $939,002 (2022-12-23) | 12 of 80 | 19× | 7.5 | 2.5 | 8 |

The worst sizing scenario is the block from 2014-01-07, the polar vortex. The worst test block is the one from 2022-12-23, Winter Storm Elliott.

### 3.2 The shocks of the test period (today's rule): total defaults beyond collateral, and the most members defaulting in one block

| Members | COVID-19 lockdowns | Winter Storm Uri | 2022 gas price spike | Winter Storm Elliott |
|---|---|---|---|---|
| Profit-ranked | $21,557 (15) | $5,784,665 (80) | $5,765,395 (80) | $34,712,663 (80) |
| Selected random | $0 (0) | $8,502,983 (74) | $4,597,695 (69) | $21,034,662 (78) |
| Diverse (archive) | $440 (1) | $5,643,076 (79) | $4,210,471 (51) | $9,258,634 (53) |
| Random | $259 (2) | $1,463,300 (23) | $565,864 (25) | $1,200,659 (20) |

### 3.3 Findings

1. **A Cover 2 fund sized on history fell short by one to two orders of magnitude.**
   - Sized on 2006–2020, its worst scenario was the 2014 polar vortex.
   - In Elliott the members' combined losses beyond collateral were 15 times the fund for random members, 63 times for the diverse archive, and 233 times for the crowded profit-ranked members: $34.7M against $149k.
2. **Severity accounts for a factor of about six, the same for every membership.** Elliott's two largest defaults alone were 5.8–6.2 times the fund (today's rule). The storm was worse than any historical scenario at the hubs.
3. **Breadth is where crowding shows.**
   - All defaults were 2.6 times the two largest for random members, 10 times for the archive, 22 times for selected random and 37 times for profit-ranked.
   - Every one of the 80 profit-ranked members defaulted in the same block. They did so again in blocks of Uri and of the 2022 gas spike.
   - The Cover 2 assumption, that the third and later defaults do not bind, fails most for the membership that selection on the same history produces.
4. **The crowding was visible before the test.**
   - In the sizing period, the worst simultaneous default of all members was already 11.4 times Cover 2 for the profit-ranked members and 21.2 times for selected random, against 2.1 times for random members.
   - A supervisor comparing cover-all with Cover 2 on history would have flagged the crowded memberships years before Elliott.
5. **Better collateral makes the fund's failures rarer, not smaller.**
   - With P9's ten-year rule, the blocks in which defaults exceeded the fund fell from 47 to 12 (profit-ranked) and from 30 to 4 (selected random).
   - The worst storm still exceeded the fund 171 to 253 times for the two crowded memberships.

---

## 4. What it means for policy

- **Cover 2 sized on history understates both kinds of tail.** The next storm can be several times worse than any in the record, which is the case for hypothetical stress scenarios, not historical ones alone. And a crowded membership defaults far more widely than two at a time.
- **A crowding check is cheap and works in advance.** The ratio of the worst historical cover-all to Cover 2, here 2 for independent members against 11–21 for crowded ones, is computable from the data a clearing house already holds. A high ratio argues for sizing the fund to correlated groups of members, not to the two largest.
- **Default funds are not the only line of defence.** P2 found that MISO's $1M net-worth rule covers every hub-scale shortfall of a single trader. Here, the defaults that overwhelm the fund are many small ones at once, which capital rules for each member do not prevent. Concentration limits, margin add-ons for crowded positions, or diversity in how members select their strategies (P8) are the tools that act on breadth.

---

## 5. Limits

- **Thin entities.** Members are assumed to have no resources beyond collateral, the worst case. Real participants hold capital, and MISO's net-worth rule would cover each of these hub-scale shortfalls.
- **The hubs only and price-takers.** Eighty members defaulting and being closed out at once would move prices. That is not modelled.
- **MISO is not a clearing house.** Unpaid charges are spread across market participants rather than paid from a pre-funded default fund, as in the GreenHat and Uri cases in other markets [verify: MISO's own default-allocation provisions]. Cover 2 is the yardstick of clearing-house regulation, applied here as a benchmark.
- **One run, one selection rule, one test period.** Elliott dominates the test period's worst case.

---

## 6. Files
- `src/evobots/policy/cover_two.py`: exposures, funds, the stress outcome and the study.
- `src/evobots/cli.py`: `evobots policy cover2 RUN [--seed S] [--pool-multiple M] [--output PATH] [--demo]`.
- `src/evobots/pages.py` (`cover_two_page`): the **Policy → Cover 2** page.
- `docs/data/policy/cover2.json`: the results (summary statistics only; MISO-derived).
- `tests/test_cover_two.py`.
