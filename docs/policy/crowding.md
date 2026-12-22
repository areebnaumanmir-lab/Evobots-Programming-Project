# Crowding (P8): do AI traders picked on the same history fail together?

**Status:** built in round 44 (2026-12-21) as a new module of the policy track ([policy_track_proposal.md](../policy_track_proposal.md) §4, P8).
- **Reproduce** (about 12 minutes):
  - `uv run evobots run --run-id R201 --last-day 2020-12-31 --evaluations 30000 --seed 1` (9 minutes with 3 workers);
  - then `uv run evobots policy crowding runs/R201`.

  It writes [data/policy/crowding.json](../data/policy/crowding.json), which the app shows under **Policy → Crowding**.
- **Code:** `src/evobots/policy/crowding.py`. **Formulas:** [maths.md §9](../maths.md#9-crowding-among-evolved-traders-p8). **Tests:** `tests/test_crowding.py`.

---

## 1. The question

When firms choose trading algorithms by backtest on the same data, do the algorithms converge on the same positions and lose on the same days? Does a search that deliberately keeps diverse strategies fail together less?

**Why it matters:**
- **Regulators name the risk.** The Financial Stability Board's 2024 report on artificial intelligence names herding among firms that use similar models as a channel through which AI could amplify market swings.
- **It has happened.** In August 2007, quantitative funds holding similar strategies lost together as they unwound (Khandani & Lo).
- **It compounds a known weakness.** In this market, the credit laboratory (P2, [credit_laboratory.md](credit_laboratory.md)) found that collateral breaches already cluster in storms. Traders that are alike would make that worse.

---

## 2. Design

- **Selection.** One run (R201) evolved 30,000 traders on data up to 2020 only (`--last-day 2020-12-31`). Its last window trained on 2014-03-30 → 2019-03-29 and tested gates on the year to 2020-03-28. Nothing after that day was used.
- **Four populations of 80 traders each:**
  - **profit-ranked:** the 80 highest fitnesses on the final training window, one per distinct behaviour (so exact copies cannot inflate the result). This is what competing firms deploy when each picks its best backtest. Only 3 of them are also in the archive.
  - **selected random:** the 80 best backtests on the same window among 4,000 independently generated random traders, one per behaviour. They share no ancestors, so any crowding among them comes from selection on the same history alone, not from a common lineage in the run.
  - **diverse:** the run's MAP-Elites archive, one elite per cell of the behaviour map (net direction × selectivity), which keeps different kinds of strategy by design.
  - **random:** 80 random traders, the benchmark of independent strategies (57 of them trade).
- **Test period:** 2020-03-29 → 2025-09-21, unseen by the selection. It includes Uri, the 2022 gas spike and Elliott. Each trader is settled alone by the simulator, under its own account rules. The sealed year is never read.
- **Measures** ([maths.md §9](../maths.md#9-crowding-among-evolved-traders-p8)):
  - the mean pairwise correlation of daily P&L;
  - the effective number of independent strategies;
  - herding, the daily imbalance between net long and net short;
  - co-crash, the most traders with one of their worst 1 % of days at once;
  - co-breach, the most traders breaching MISO's $12 × 2-day collateral in one block;
  - tail concentration.

  Two differences get 90 % stationary-bootstrap intervals over days: profit-ranked minus diverse, and selected random minus random.

---

## 3. Results (obs., `docs/data/policy/crowding.json`, computed 2026-12-21)

### 3.1 Crowding in the unseen test period, 2020-03-29 → 2025-09-21

| Population | Active traders | P&L correlation | Independent strategies | Herding | Worst co-crash | Worst co-breach | Tail concentration |
|---|---|---|---|---|---|---|---|
| Profit-ranked | 80 of 80 | +0.954 | 1.1 (1 %) | 0.98 | 100 % (2020-08-27) | 100 % (block from 2020-08-26) | 1.00 |
| Selected random | 80 of 80 | +0.879 | 1.2 (2 %) | 0.95 | 98 % (2022-12-23) | 99 % (block from 2022-01-30) | 0.99 |
| Diverse (archive) | 80 of 80 | +0.438 | 2.9 (4 %) | 0.52 | 92 % (2021-02-15) | 99 % (block from 2021-02-14) | 0.51 |
| Random | 57 of 80 | +0.018 | 4.8 (8 %) | 0.31 | 39 % (2021-02-19) | 64 % (block from 2022-06-15) | 0.21 |

**Correlation in the selection period** (2014-03-30 → 2019-03-29, in sample): profit-ranked +0.769, selected random +0.787, diverse +0.596, random +0.023. Herding was 0.99, 0.96, 0.46 and 0.34.

### 3.2 Differences, with 90 % bootstrap intervals (test period)

| Contrast | P&L correlation | Independent-strategy share | Herding |
|---|---|---|---|
| Profit-ranked − diverse | +0.516 [+0.257, +0.710] | −0.023 [−0.045, −0.013] | +0.466 [+0.424, +0.509] |
| Selected random − random | +0.861 [+0.732, +0.907] | −0.069 [−0.074, −0.060] | +0.643 [+0.625, +0.661] |

### 3.3 The shocks: share of each population that lost money, and the population's combined P&L

| Event | Profit-ranked | Selected random | Diverse | Random |
|---|---|---|---|---|
| Winter Storm Uri (2021-02-15 → 19) | 0 %, +$7.09M | 68 %, −$0.47M | 19 %, +$4.68M | 53 %, −$0.57M |
| 2022 gas price spike (May → September) | 0 %, +$23.45M | 6 %, +$7.98M | 9 %, +$9.73M | 53 %, −$0.74M |
| Winter Storm Elliott (2022-12-23 → 25) | **100 %, −$33.18M** | 97 %, −$20.37M | 65 %, −$5.36M | 28 %, +$0.70M |

**Side:**
- All 80 profit-ranked traders are net INC: they sell day-ahead, betting on the day-ahead premium. 99.1 % of their trader-days with a position are INC.
- The archive has 58 net INC traders and 22 net DEC, with 54 % of its trader-days INC.

### 3.4 Findings

1. **Selection by backtest produced one strategy eighty times over.**
   - The 80 profit-ranked traders have 80 different behaviours, but they act like 1.1 independent strategies.
   - On 98 % of days they are on the same side, and every one of them is net INC.
   - Every one of them had one of its worst 1 % of days on 2020-08-27, the day Hurricane Laura made landfall in Louisiana, in MISO's south. Every one breached MISO's collateral in the same block.
2. **Selection on the same history alone is enough.**
   - Random traders with no common ancestry, chosen by the same backtest, crowd almost as much: correlation +0.879 against +0.018, and herding 0.95 against 0.31.
   - Both differences exclude zero by wide margins.
   - So the crowding does not come from the run's shared lineage. It comes from every selector reading the same history and finding the same premium.
3. **Crowding grew out of sample.** The profit-ranked traders' correlation rose from +0.77 in the selection window to +0.95 in the unseen period, and the selected random traders' from +0.79 to +0.88. A backtest understated how alike the chosen strategies would be.
4. **The shared bet paid until it failed all at once.**
   - The crowded populations gained through Uri and the 2022 gas spike: no profit-ranked trader lost in either.
   - In Elliott all 80 lost together, $33.2M combined.
   - The diverse archive lost $5.4M, with a third of its traders still winning.
5. **Keeping diversity helps, but cannot remove a market's common factor.**
   - The archive is about half as correlated as the profit-ranked population, herds about half as much, and its worst combined day is half the sum of its traders' worst days (tail concentration 0.51, against 1.00).
   - Even so, 92 % of its traders crashed together in Uri.
   - Even random traders behave like only 4.8 independent strategies. At the hubs, one spread drives almost everything.

---

## 4. What it means for policy

These are findings about a simulated market, but they speak to questions regulators are asking:
- **Uniform selection creates correlated exposure.** Independent firms that select algorithms the same way, on the same data, can end up as one position. Their failures then arrive together, which is the herding channel the FSB describes. Here it appears without any shared model or vendor: only a shared objective and history.
- **Default planning should assume correlated failure.** Clearing-house standards size resources to the default of the largest one or two members ("Cover 1" and "Cover 2", CPMI-IOSCO PFMI Principle 4). When every member breaches in the same block, as the profit-ranked population did, the default of two members understates the loss.
- **Backtests understate crowding.** A supervisor that judges each algorithm on its own backtest would miss the risk. The risk appears only across the population and out of sample.
- **Diversity has measurable value.** A selection that keeps different kinds of strategy lost about one sixth as much in Elliott. Rules that reward diversity of positions could reduce simultaneous failure, for example margin add-ons for crowded positions or concentration limits. These options are not tested here.

---

## 5. Limits

- **Price-takers.** Each trader is settled alone, so crowding does not move prices here.
  - In a real market, 80 traders selling day-ahead together would push the day-ahead price down and erode the premium they share.
  - O9 measured the impact of one trader's 5 MW, not of 80 traders at once. The losses here are therefore what crowding would cost before any feedback, not an equilibrium.
- **One run, one seed, one selection rule.** Firms select on other criteria too, such as the Sharpe ratio, drawdown or capacity. Their selections could crowd more or less.
- **The hubs only.** Nodal strategies have more independent factors and might crowd less.
- **One test period.** 2020–2025 contains a few large events. Crowding measured on another period could differ.
- **The selection period** was set by the run's window. Its last training window ends in 2019, a year before the test period begins.

---

## 6. Files
- `src/evobots/policy/crowding.py`: the populations, the measures, the bootstrap and the study.
- `src/evobots/qd/lineage.py` (`best_on_window`) and the `--last-day` option of `evobots run`.
- `src/evobots/cli.py`: `evobots policy crowding RUN [--draws N] [--seed S] [--pool-multiple M] [--output PATH] [--demo]`.
- `src/evobots/pages.py` (`crowding_page`): the **Policy → Crowding** page.
- `docs/data/policy/crowding.json`: the results (summary statistics only; MISO-derived).
- `tests/test_crowding.py`.
