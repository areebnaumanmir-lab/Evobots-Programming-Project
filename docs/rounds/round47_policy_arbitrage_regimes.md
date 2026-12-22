# Round 47: limits to arbitrage under each uplift regime (P1)

Date: 2026-12-22.

## What was asked
Build P1, the policy track's flagship: how much of the day-ahead premium each of MISO's three RSG uplift regimes left. Areeb chose it as the next module, using labelled RSG estimates until the Rates Factors file arrives.

## What was built
- **`src/evobots/policy/arbitrage_regimes.py`:**
  - the three regimes' rates as labelled estimates, and cost tables that charge one regime's rates in every month;
  - the event study on the weekly DA − RT premium and |DA − RT| at the three hubs priced since 2005: a regime regression with confounder steps and controls (Newey–West errors), and a Bai–Perron partial-structural-change break search (BIC and LWZ, raw and winsorised);
  - eight identical-budget MAP-Elites searches on equal 881-day blocks inside the regimes, each with an unseen last year: deflated Sharpe, PBO, the top elites' side and unseen-year result;
  - counterfactual rules: each block's top elites re-scored under every regime's rates.
- **`evobots policy arbitrage`** writes `docs/data/policy/arbitrage.json`. The app gains **Policy → Arbitrage by RSG regime**.
- **Documents:** [policy/arbitrage_regimes.md](../policy/arbitrage_regimes.md), [maths.md §12](../maths.md#12-limits-to-arbitrage-by-rsg-regime-p1), glossary terms, and P1's status in [policy_track_proposal.md](../policy_track_proposal.md).

## Decisions taken here
- **The hubs only.** The proposal also asks for the premium at every node. That needs the Stage C store, which is not built in this environment (only the bundled hub table is). The nodal event study is left for a machine that holds the store.
- **Blocks of equal length.** The high-RSG regime is only 881 days long, so every search gets a block of that length and the same budget (20,000 traders, seed 1). The reformed regime is tiled into six such blocks, which also shows how the residual moved within one rule.
- **One window per block:** the first 516 days train, the last 365 are unseen. A five-year window would not fit inside the high-RSG regime.
- **Controls:** log Henry Hub gas, D−1 forecast degree-days at the three hubs and month. The changes at the same time that have a date (MISO South, extended LMP, the bid deadline) enter as steps; the financial crisis and the fall in gas prices do not, and are stated as limits.
- **At least 52 weeks per segment** in the break search, not the usual 15 % of the sample: 15 % of 1,068 weeks is three years, longer than the high-RSG regime.
- **Sensitivity on the reformed DDC:** $0.30/MWh (Mercadal's post-reform average) beside the project's $0.11.

## Results in one paragraph
A constant virtual-supply position kept +$1.31/MWh after estimated fees before 2008-11, −$1.00 under the high RSG charge, and +$0.48 after the reform. The hub premium itself showed no break at any rule date. The search confined to 2006–2008 found an edge that survived deflation (deflated Sharpe 1.00) and earned +$2.62/MWh in its unseen year; the high-RSG search found none (deflated Sharpe 0.00, PBO 0.59, 9 of 10 top elites lost unseen) and turned to virtual demand. Re-scored under the reformed rates, the high-RSG elites would have earned +$0.54/MWh instead of −$0.08. After 2016 every reformed block's top elites lost in their unseen year, although the reformed charge cost only $0.06–0.11/MWh more than none.

## Checks
- **Tests:** `tests/test_arbitrage_regimes.py`, eight tests:
  - the regime rates and counterfactual tables;
  - the dynamic-programming breaks against a brute-force search;
  - planted breaks found with a control, and its coefficient recovered;
  - the regime regression recovers planted levels;
  - the blocks have equal length, inside their regime, before the sealed year;
  - the study on synthetic data, its page, and the command end to end.
- **The rest:** the module doctests, the app page in `tests/test_app_pages.py`, naming, and the fast suite.

## Open
- MISO's Rates Factors file (R1): exact monthly DDC, CMC and DA RSG rates would replace the estimates in §3.1 and §3.4 of the write-up.
- The nodal event study, on a machine with the Stage C store.
