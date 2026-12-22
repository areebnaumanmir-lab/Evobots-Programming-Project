# Round 44: crowding (P8), do AI traders picked on the same history fail together?

Date: 2026-12-21.

## What was asked
Integrate market-stability policy into the project, through the lens of financial regulation. The proposal grew from the question of how bots' strategies differ across times. Of four options (crowding, anti-procyclicality margin tools, a Cover 2 stress test, fire-sale spirals), crowding was chosen first.

## What was built
- **`evobots run --last-day`:** a search can stop its windows early, leaving later days unseen. `SearchSettings.last_day` already existed; the command line now exposes it.
- **`LineageStore.best_on_window`:** the fittest traders scored on a given window.
- **`src/evobots/policy/crowding.py`:**
  - four equal populations from one run: profit-ranked, selected random, the diverse archive, and random;
  - six measures: P&L correlation, independent strategies, herding, co-crash, co-breach and tail concentration;
  - stationary-bootstrap intervals for two contrasts;
  - the shocks of the test period;
  - a guard that refuses a test period shorter than a year or touching the sealed year.
- **`evobots policy crowding RUN`** writes `docs/data/policy/crowding.json`. The app gains **Policy → Crowding**.
- **Documents:** [policy/crowding.md](../policy/crowding.md), [maths.md §9](../maths.md#9-crowding-among-evolved-traders-p8), glossary terms, and P8 in [policy_track_proposal.md](../policy_track_proposal.md).

## Decisions taken here
- **Selection and test are separated by data, not by fiat.** Run R201 (30,000 traders, seed 1) used windows ending 2020-03-28. The test period is 2020-03-29 → 2025-09-21. A run that saw everything, such as R101, leaves only about six months unseen, and the study refuses it.
- **One trader per behaviour** in the ranked populations, so identical copies cannot manufacture crowding.
- **The "selected random" population was added** after the first results. It answers the obvious objection that the profit-ranked traders share ancestors in the run.
- **Equal sizes (80, the archive's size)**, so measures that depend on the count compare like with like.

## Results in one paragraph
- **Profit-ranked traders behaved as one strategy.** Picked by backtest from data to 2020, they correlated +0.954 in the unseen 2020–2025 period, behaved like 1.1 independent strategies, and sat on the same side on 98 % of days, all of them net INC. All of them breached collateral together on Hurricane Laura's landfall day (2020-08-27), and all lost together in Elliott (−$33.2M combined).
- **Shared ancestry is not the cause.** The best backtests among 4,000 unrelated random traders crowded almost as much (+0.879; random traders +0.018).
- **The diverse archive did better.** It was about half as correlated and lost $5.4M in Elliott.
- Details are in [policy/crowding.md](../policy/crowding.md) §3.

## Checks
- **Tests:** `tests/test_crowding.py`, eleven tests:
  - known answers for identical, mirrored and independent traders;
  - co-breach by hand;
  - the bootstrap separates crowded from independent;
  - the populations from a run, and selected random ranked by its backtest;
  - the test period is unseen;
  - a run that saw everything is refused;
  - the two commands end to end.
- **The rest:** the module doctests, the app page in `tests/test_app_pages.py`, naming, and the fast suite.
