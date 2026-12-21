# Credit laboratory (P2): MISO's collateral for virtual bids, backtested as a risk model

**Status:** built in round 43 (2026-12-21) from the proposal in [policy_track_proposal.md](../policy_track_proposal.md) §4, P2.
- **Reproduce:** `uv run evobots policy credit` (about a minute on the hub data). It writes [data/policy/credit.json](../data/policy/credit.json), which the app shows under **Policy → Credit lab**.
- **Code:** `src/evobots/policy/credit_laboratory.py`. **Formulas:** [maths.md §8](../maths.md#8-the-public-policy-track-p2-collateral-as-a-risk-model). **Tests:** `tests/test_credit_laboratory.py`.

---

## 1. The question

Does the collateral MISO asks of a virtual trader cover the losses it is meant to cover? What would a trader's default cost the other members under other rules?

**Why it matters:**
- **Mutualised default.** A default not backed by collateral is spread over all other members. That concern led FERC to set minimum credit standards in Order No. 741 (2010).
- **Real defaults happened:**
  - GreenHat's default in PJM's FTR market (2018) left members with about $165 million;
  - Winter Storm Uri (2021) left ERCOT with about $3.1 billion of payment defaults.
- **The proposal** ([policy_track_proposal.md](../policy_track_proposal.md) §2.3) gives the sources.

**MISO's rule** for virtual bids ([market_rules.md §4.1](../market_rules.md#41-collateral-formula-attachment-l-iva-and-the-potential-exposure-formula)):
- collateral = DMWhL × MPD × VMEW: the daily Virtual MWh Limit, times the MPD (never below the $12/MWh floor), times the 2-day exposure window;
- it is the buffer for losses run up before MISO has settled them.

---

## 2. Method

The formulas are in [maths.md §8](../maths.md#8-the-public-policy-track-p2-collateral-as-a-risk-model).

- **Exposure blocks.**
  - Each trader's history is cut into consecutive blocks of VMEW days.
  - In each block the trader posts exactly what the rule asks: its largest daily submitted MWh × MPD × VMEW. That makes it the thinnest legal entity.
  - It loses the sum of its daily P&L.
  - A **breach** is a block loss above the collateral.
- **The yardstick:** the clearing-house standard, margin covering at least 99 % of exposures (CPMI-IOSCO PFMI Principle 6; 17 CFR §39.13 for CFTC clearing organizations). MISO is not bound by it.
  - The breach rate is the rule's value-at-risk exceedance rate.
  - Kupiec's test judges the rate against 1 %, and Christoffersen's tests judge whether breaches cluster (O5, `orfe.risk`).
  - "Failing the standard" means more than 1 % breaches, with Kupiec rejecting at 5 %, for a trader with at least 100 blocks.
- **Unsecured loss:** the block loss beyond collateral and K dollars of other loss-absorbing capital. It is what other members would absorb if the trader defaulted.
  - K = 0 is a shell company, as GreenHat was.
  - K = $1M is the net-worth route of MISO's minimum capitalisation ([market_rules.md §5](../market_rules.md#5-who-may-trade-eligibility-and-minimum-capitalization)).
- **Rules compared** (eleven, `STANDARD_RULES`):
  - today's $12 floor;
  - floors of $6, $24, $48 and $96;
  - 1-day and 4-day windows (the 4-day window adds two days to meet a collateral call);
  - **risk-based MPDs**. These take the 99th (or 99.9th) percentile of the 2-day loss per MWh of the riskiest single-hub, single-direction position. That keeps the tariff's "highest differential" idea, at a tail percentile instead of the median. They are computed from the previous April–March and reset each May 1 as the tariff's MPD is, or updated daily from days up to D − 6.
- **The population** (223 traders, each settled by the project's simulator under the default account: $1.5M, the 2 % risk budget, its own pause and cap genes):
  - 16 single-hub, single-direction full-size positions (INC and DEC at each hub);
  - the 7 founders;
  - 200 random traders (seed 1).

  A run's evolved elites join with `--run runs/R101` on a machine that holds the run; none was on the machine that computed these results.
- **Period:** 2006-05-01 → 2025-09-21, 7,084 days. That is the first May 1 with a full year of history, through the end of the evolution period. The sealed year is never read: the study refuses any day in it.

---

## 3. Results (obs., `docs/data/policy/credit.json`, computed 2026-12-21)

### 3.1 The rules compared

| Rule | MPD $/MWh: mean (min–max) | Collateral per MWh of limit | Breaches | Traders failing the standard | Unsecured, shell traders ($/year) | Unsecured ($/GWh) | With $1M net worth | Largest 30-day rise | Efficient |
|---|---|---|---|---|---|---|---|---|---|
| MISO today | 12.0 (12.0–12.0) | $24.0 | 3.62% | 85% | 1,661,577 | 275 | 0 | 1.0× | yes |
| Floor $6 | 6.0 (6.0–6.0) | $12.0 | 11.80% | 99% | 3,559,036 | 589 | 0 | 1.0× |  |
| Floor $24 | 24.0 (24.0–24.0) | $48.0 | 0.82% | 17% | 761,975 | 126 | 0 | 1.0× | yes |
| Floor $48 | 48.0 (48.0–48.0) | $96.0 | 0.19% | 4% | 429,840 | 71 | 0 | 1.0× | yes |
| Floor $96 | 96.0 (96.0–96.0) | $192.0 | 0.06% | 0% | 242,355 | 40 | 0 | 1.0× | yes |
| $12 × 1 day | 12.0 (12.0–12.0) | $12.0 | 5.81% | 98% | 2,766,364 | 458 | 0 | 1.0× | yes |
| $12 × 4 days | 12.0 (12.0–12.0) | $48.0 | 1.80% | 34% | 789,319 | 131 | 0 | 1.0× |  |
| Risk-based 99 % | 49.2 (17.0–188.5) | $100.5 | 0.51% | 11% | 683,137 | 113 | 0 | 8.0× |  |
| Risk-based 99 %, no floor | 49.2 (17.0–188.5) | $100.5 | 0.51% | 11% | 683,137 | 113 | 0 | 8.0× |  |
| Risk-based 99.9 % | 139.4 (31.5–760.4) | $291.2 | 0.11% | 1% | 327,824 | 54 | 0 | 10.7× |  |
| Risk-based 99 %, daily | 43.5 (14.4–188.5) | $88.7 | 0.45% | 10% | 642,717 | 106 | 0 | 9.8× | yes |

**How to read it:**
- "Breaches" is the share of the population's 364,567 trader-blocks (under today's rule) that lost more than their collateral.
- "Efficient": no other rule asks for less collateral per MWh and leaves less loss unsecured per GWh.
- The risk-based rule's floor never binds at the hubs: its lowest MPD is $17.0. So the rows with and without the floor are the same.

### 3.2 When today's rule fails

| Period | Blocks | Breaches | Share of unsecured loss |
|---|---|---|---|
| 2006-05 → 2008-10 (no RSG on virtual supply) | 41,550 | 8.8% | 13% |
| 2008-11 → 2011-03 (RSG charged on virtual supply) | 39,416 | 2.5% | 2% |
| 2011-04 → 2015 (lower RSG) | 86,742 | 2.8% | 17% |
| 2016 → 2020 | 99,238 | 2.0% | 11% |
| 2021 → 2025-09 | 97,621 | 4.2% | 57% |
| Polar vortex | 106 | 37.7% | 3% |
| COVID-19 lockdowns | 2,798 | 0.3% | 0% |
| Winter Storm Uri | 325 | 50.2% | 13% |
| 2022 gas price spike | 8,827 | 10.3% | 7% |
| Winter Storm Elliott | 231 | 50.2% | 18% |

The shock windows are the G7 event calendar (`assess/report_card.py`), and they overlap the eras.

### 3.3 Findings

1. **Today's rule covers about 96 % of 2-day blocks, not 99 %.**
   - Breaches run at 3.62 %.
   - The rate is similar for every kind of trader: 3.7 % for single-hub positions, 3.3 % for founders, 3.6 % for random traders.
   - 85 % of the 138 traders with enough history fail the standard. The single-hub positions breach between 1.35 % and 5.34 % of blocks, and 15 of the 16 fail.
2. **Breaches cluster.**
   - Christoffersen's independence test rejects for all 16 single-hub positions under today's rule, and for 14 of 16 under the risk-based rule.
   - In Uri and Elliott about half of all trader-blocks breached under today's rule, and also under the risk-based 99 % rule (48 % and 45 %).
   - Only very high collateral protects in storms: $96 (Uri 10 %, Elliott 19 %) or the 99.9 % rule (9 % and 26 %).
   - These two storms (eight days in twenty years) hold 31 % of today's unsecured loss, and 66 % of the risk-based rule's.
3. **The worst shortfalls are tens of times the collateral.**
   - A single-hub position's worst block lost 10–57× what it posted under today's rule, and 3–29× under the risk-based rule.
   - The largest single shortfall was $502,985: the all-hub always-INC trader, in the block starting 2022-12-23 (Elliott).
4. **At hub scale, minimum capitalisation protects members more than the MPD does.**
   - With $1M of other loss-absorbing capital (the net-worth route), no block under any rule left anything unsecured.
   - At these position sizes (at most 936 MWh a day), the tariff's eligibility rule does the work its collateral formula cannot.
   - Larger positions, and nodes rather than hubs, would change that (§4).
5. **A higher floor meets the standard on average but not in storms.**
   - $24 brings the pooled rate to 0.82 %, though 17 % of traders still fail individually.
   - $48 brings it to 0.19 %.
   - Every floor doubles or quadruples the collateral asked for normal days.
6. **A risk-based MPD meets the standard on average but is procyclical.**
   - At 99 %, reset yearly, it breaches 0.51 % of blocks. It over-covers most traders in calm years: Kupiec rejects 14 of 16 single-hub positions for too few breaches.
   - It can multiply collateral 8-fold within a month, usually just after a loss (9.8-fold if updated daily). That is the procyclicality for which risk-based margins are criticised.
   - Acerbi and Székely's test finds its tail forecast too light for 2 of the 16 positions (p < 0.05).
   - On the frontier, a fixed $48 floor asks for slightly less collateral ($96 against $100.5 per MWh of limit) and leaves less unsecured. So the annual risk-based rule is not efficient at the hubs. The daily version is.
7. **No trader ran out of money below zero** under the default account. With $1.5M of equity behind its positions, a trader always had more than its loss. The exposure is the thin-entity case the collateral alone protects.

---

## 4. Limits

- **Hubs only (Stage A).**
  - Nodal prices are far more volatile than hub averages, so these breach rates and shortfalls are lower bounds for a trader at nodes.
  - Running the laboratory on the Stage C store is the next step. It needs the location store and a stage argument.
- **Partial equilibrium.** Traders bid the same whatever the rule. In reality, a dearer rule would deter some trading and change prices.
- **Today's MPD is the $12 floor in every year,** as in the simulator. MISO's published MPDs were not found; the first, for 2006–07, was $13.33 (`market_rules.md` §4.1). The table is "today's rule applied to twenty years", not the historical rules.
- **Collateral is modelled as blocks.** MISO's daily exposure calculation also adds invoiced-unpaid and settled-not-invoiced charges, and a participant may post more than the minimum.
- **Losses are the simulator's.** They are price and estimated fees, with the Rates Factors file still pending. Virtual bids only: no FTRs, where GreenHat's default occurred.
- **The population is not MISO's participants.** Positions, founders and random traders are a stress population, not a census. The market monitor's data on participant types are not used.

---

## 5. Files
- `src/evobots/policy/credit_laboratory.py`: the rules, blocks, tests, population and study.
- `src/evobots/cli.py`: `evobots policy credit [--random N] [--seed S] [--run DIR] [--output PATH] [--demo]`.
- `src/evobots/pages.py` (`policy_page`) and `app/pages.toml`: the **Policy → Credit lab** page.
- `docs/data/policy/credit.json`: the results (summary statistics only; MISO-derived, so listed in `service.MISO_DERIVED_FILES`).
- `tests/test_credit_laboratory.py`.
