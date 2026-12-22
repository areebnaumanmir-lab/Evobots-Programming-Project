# Limits to arbitrage under each uplift regime (P1)

**Status:** built in round 48 (2026-12-22) as the flagship module of the policy track ([policy_track_proposal.md](../policy_track_proposal.md) §4, P1). Built at the trading hubs, with labelled estimates of the RSG rates.
- **Reproduce:** `uv run evobots policy arbitrage --workers 4` (about 25 minutes on four cores). It writes [data/policy/arbitrage.json](../data/policy/arbitrage.json), which the app shows under **Policy → Arbitrage by RSG regime**.
- **Code:** `src/evobots/policy/arbitrage_regimes.py`. **Formulas:** [maths.md §12](../maths.md#12-limits-to-arbitrage-by-rsg-regime-p1). **Tests:** `tests/test_arbitrage_regimes.py`.

---

## 1. The question

FERC's rulings changed what MISO charges virtual supply (INC offers) for revenue sufficiency guarantee (RSG) uplift three times ([market_rules.md](../market_rules.md) §3.1):
- **no RSG on virtuals**, 2005-04 → 2008-10;
- **high RSG**, 2008-11 → 2011-03, after FERC ruled that virtual supply must pay and the whole volume sold day-ahead counted as a deviation;
- **reformed RSG**, from 2011-04, when the charge was recomputed and fell sharply.

**The question:** how did each regime change the after-cost arbitrage open to a disciplined searcher, and how much of the day-ahead premium did each leave?

**Why it matters:** uplift allocation to virtual transactions is a live design choice (FERC Order 844; PJM's 2020 order on up-to-congestion transactions). Birge, Hortaçsu, Mercadal & Pavlin (2018, *Energy Economics*; source D8) found that the premium net of RSG was negative for virtual supply in 2010–2011, and Mercadal (2022, *AEJ: Microeconomics*) that the forward premium shrank after the reform. This module asks the same question with a search that is held to the project's overfitting discipline, and carries it past 2011.

---

## 2. Design

- **Rates.** Every rate is a labelled estimate until MISO's *Market Settlements Rates Factors* file arrives (`simulate.fees`):
  - DDC on net virtual supply: $0, $1.80 and $0.11/MWh by regime;
  - DA RSG on net virtual demand: $0.05/MWh from 2008-11 (a placeholder);
  - administration: $0.0902/MWh.
- **Event study** on the premium DA − RT at the three hubs priced in every year (Illinois, Michigan, Minnesota), averaged over hours and hubs, by week (1,068 weeks):
  - **regime regression:** the weekly premium on regime intercepts, step dummies for the changes at the same time (MISO South 2013-12-19, extended LMP 2015-03-01, the 10:30 EPT bid deadline 2016-11-05), and controls (log Henry Hub gas, forecast degree-days, month), with Newey–West errors;
  - **break dates found from the data:** a Bai–Perron partial structural change model in the intercept, controls' coefficients common, at least 52 weeks per segment, up to 8 breaks, the count chosen by BIC (LWZ for comparison), raw and winsorised at 1 %;
  - the same for the absolute spread |DA − RT|, a measure of convergence.
- **Searches confined to each regime.** Eight MAP-Elites searches, each of 20,000 traders with seed 1, each on a block of 881 days (the length of the high-RSG regime):
  - the last 881 days of the no-RSG regime (2006-06-04 → 2008-10-31);
  - the high-RSG regime (2008-11-01 → 2011-03-31);
  - six consecutive blocks of the reformed regime (2011-04-01 → 2025-09-19).

  In each block the first 516 days train and the last 365 are an unseen year inside the regime. Per block: the best elite's deflated Sharpe ratio against the run's effective trials, the archive's probability of backtest overfitting (PBO), and the top 10 elites' side and their results in the unseen year.
- **Counterfactual rules.** Each block's top 10 elites are re-scored on the whole block under each regime's rates. This is partial equilibrium: prices stay as they were.

---

## 3. Results (obs., `docs/data/policy/arbitrage.json`, computed 2026-12-22)

### 3.1 The premium and what fees left

| Regime | Days | Premium DA − RT | \|DA − RT\| | DDC | Constant INC after fees | Constant DEC after fees |
|---|---|---|---|---|---|---|
| No RSG on virtuals | 2005-04-01 → 2008-10-31 | +$1.40 | $8.14 | $0 | **+$1.31** | −$1.49 |
| High RSG (FERC 2008) | 2008-11-01 → 2011-03-31 | +$0.89 | $4.82 | $1.80 | **−$1.00** | −$1.03 |
| Reformed RSG (2011) | 2011-04-01 → 2025-09-21 | +$0.68 | $4.82 | $0.11 | **+$0.48** | −$0.82 |

All in $/MWh. With the reformed DDC at $0.30 instead (Mercadal's post-reform average, the sensitivity), a constant INC keeps +$0.29.

### 3.2 Regime levels with controls, and break dates

| Outcome | No RSG | High RSG | Reformed | High − none | Reformed − high |
|---|---|---|---|---|---|
| Premium, adjusted ± NW s.e. | +0.20 ± 0.55 | +0.59 ± 0.26 | +0.79 ± 0.22 | +0.40 ± 0.54 | +0.19 ± 0.36 |
| \|DA − RT\|, adjusted ± NW s.e. | 10.43 ± 0.86 | 8.99 ± 0.47 | 9.84 ± 0.51 | −1.44 ± 0.87 | +0.85 ± 0.73 |

- **The premium:** BIC and LWZ both choose **no break**, raw and winsorised. Once gas prices and season are held fixed, no regime's level differs from the next by more than its standard error. The bid-deadline step is −$0.46 ± 0.26.
- **The absolute spread:** BIC chooses three breaks (2014-04-04, 2019-12-20, 2022-12-02) and LWZ one (2022-12-02). The nearest to a rule date is 946 days from the 2016 deadline. The winsorised series adds 2008-02-01, nine months before the 2008 ruling.

### 3.3 Searches confined to each regime

| Block | Best Sharpe (train) | Deflated Sharpe | PBO | Top 10 net INC | Train $/MWh | Unseen-year $/MWh | Unseen year > 0 |
|---|---|---|---|---|---|---|---|
| No RSG (2006–08) | 5.53 | **1.00** | 0.24 | 60 % | +2.63 | **+2.62** | 10 of 10 |
| High RSG (2008–11) | 0.79 | **0.00** | 0.59 | 40 % | +1.17 | **−1.38** | 1 of 10 |
| Reformed 1 (2011–13) | 2.18 | 0.25 | 0.41 | 100 % | +2.40 | +0.47 | 6 of 10 |
| Reformed 2 (2013–16) | 3.46 | 0.90 | 0.19 | 80 % | +3.01 | +0.59 | 10 of 10 |
| Reformed 3 (2016–18) | 1.98 | 0.08 | 0.47 | 40 % | +1.60 | −0.54 | 0 of 10 |
| Reformed 4 (2018–20) | 3.85 | 0.89 | 0.11 | 100 % | +1.34 | −0.60 | 0 of 10 |
| Reformed 5 (2020–23) | 2.03 | 0.05 | 0.23 | 100 % | +2.64 | −2.11 | 0 of 10 |
| Reformed 6 (2023–25) | 4.44 | **1.00** | 0.11 | 30 % | +2.00 | −0.70 | 0 of 10 |

### 3.4 Counterfactual rules: top 10 elites' P&L per MWh on their whole block

| Block | Under no-RSG rates | Under high-RSG rates | Under reformed rates |
|---|---|---|---|
| No RSG | **+2.63** | +1.56 | +2.54 |
| High RSG | +0.61 | **−0.08** | +0.54 |
| Reformed 1 | +1.82 | +0.35 | **+1.72** |
| Reformed 2 | +2.30 | +1.56 | **+2.24** |
| Reformed 3 | +0.81 | +0.14 | **+0.74** |
| Reformed 4 | +0.60 | −0.51 | **+0.52** |
| Reformed 5 | +0.40 | −1.20 | **+0.29** |
| Reformed 6 | +0.89 | +0.34 | **+0.82** |

Bold: the block's own rule. Under high-RSG rates the share of top elites that ended a block with a gain fell to 0–50 % in four of the six reformed blocks, against 100 % under their own rates.

### 3.5 Findings

1. **The high-RSG regime closed the arbitrage; the others left some.**
   - A constant INC kept +$1.31/MWh before 2008-11, −$1.00 under the high charge, and +$0.48 after the reform. This matches Birge et al.'s finding that the premium net of RSG was negative for virtual supply in 2010–2011.
   - The search confined to the high-RSG years found nothing that survives deflation: deflated Sharpe 0.00, PBO 0.59, and 9 of the top 10 elites lost in the regime's unseen year.
   - The search confined to 2006–2008 found a real edge: deflated Sharpe 1.00, and all 10 top elites gained in the unseen year, +$2.62/MWh on average.
2. **The rule, not the premium, made the difference at the hubs.**
   - The hub premium itself shows no break at the rule dates, and its regime levels are within a standard error of each other once gas and season are held fixed.
   - What changed was the fee. Re-scored under the reformed rates, the high-RSG elites would have earned +$0.54/MWh instead of −$0.08 and all ten would have ended with a gain. Under the high-RSG rates, the reformed-era elites lose $0.5–1.5/MWh of their profit.
3. **The search answered the charge by changing side.**
   - The DDC falls on net virtual supply. In the high-RSG block, the best elite was entirely net DEC and only 4 of the top 10 were net INC.
   - After the reform the searches went back to supply: 80–100 % of the top 10 were net INC in four of the six reformed blocks, the bet that P8 found every profit-ranked trader making.
4. **After the reform, the residual faded with time, not with the fee.**
   - The reformed rates cost only $0.06–0.11/MWh more than none (§3.4).
   - The early reformed blocks still held something unseen (+$0.47 and +$0.59/MWh; 2011–2016). From 2016 on, every block's top 10 lost in its unseen year, even where the training record deflated to 0.89 or 1.00 (2018–20, 2023–25).
   - Unseen years that hold COVID-19 (2019–20) and the 2022 gas spike and Elliott (2022–23) are part of that, so the fade is not attributed to any one cause.

---

## 4. What it means for policy

- **Uplift allocated per MWh of virtual supply acts as a transaction cost, and a large one removes the arbitrage.** At $1.80/MWh against a premium of about $0.9, the high-RSG rule left no after-cost edge for a disciplined search, at the hubs, and changed which side such a search took. That is the limits-to-arbitrage mechanism of Birge et al., reproduced by a search rather than by assumption.
- **A charge near $0.11/MWh barely binds.** The reformed rule costs a strategy a few cents per MWh against no charge at all. Whatever limited arbitrage after 2016 at the hubs, it was not the uplift charge.
- **The rule's effect shows in what traders can earn, not in the hub premium.** A regulator looking for the effect of an uplift rule in average hub prices would not find it here. The search-based measure, held to deflation and an unseen year, does show it. That argues for evaluating allocation rules (Order 844-type transparency, PJM's 2020 order) by what they leave to traders after costs, not by average price changes.

---

## 5. Limits

- **Estimated RSG rates.** The rates are the project's labelled estimates: $1.80/MWh for the high regime is Birge et al.'s 2008–2012 mean of the first-pass rate, and $0.11/MWh is the market monitor's 2024 DDC average applied to every reformed year. Exact monthly rates need MISO's Rates Factors file. Until then, §3.1 and §3.4 are estimates and the sensitivity at $0.30/MWh shows how much the reformed residual depends on it.
- **The hubs only.** The proposal's event study "at every node" needs the Stage C store, which is not built on this machine. Mercadal defines markets on nodal price correlations; the hub premium may be too aggregated to show a break [verify: whether her premium results are nodal or by market].
- **One seed and one block per search.** Each regime's searches use one seed. The blocks differ in market conditions as well as rules, which is why the counterfactual rules (§3.4), which hold the block fixed and change only the rule, carry the causal reading.
- **Partial equilibrium.** Traders are price-takers. Under a cheaper rule more virtual supply would have cleared and narrowed the premium, so §3.4 overstates what a lower charge would have left. The O9 price-impact estimate bounds that feedback for one trader, not for the market.
- **Changes at the same time:** the 2008–09 financial crisis (Birge et al.'s capital constraint), the fall in gas prices from 2009, MISO South (2013-12), extended LMP (2015-03). The regression controls for gas and puts in steps for the last two, but cannot rule out the crisis as part of the high-RSG result.
- **Training windows are short.** 516 days give a deflated Sharpe that is hard to pass: two blocks passed at 0.95.

---

## 6. Files
- `src/evobots/policy/arbitrage_regimes.py`: the regime rates, the event study and break search, the regime-confined searches and the counterfactual rules.
- `src/evobots/cli.py`: `evobots policy arbitrage [--evaluations N] [--seed S] [--workers W] [--reformed-blocks K] [--output PATH] [--demo]`.
- `src/evobots/pages.py` (`arbitrage_page`): the **Policy → Arbitrage by RSG regime** page.
- `docs/data/policy/arbitrage.json`: the results (summary statistics only; MISO-derived).
- `tests/test_arbitrage_regimes.py`.
