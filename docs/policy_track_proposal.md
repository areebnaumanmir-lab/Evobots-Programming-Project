# Proposal: a public-policy track for evobots

**Status:** proposal, 2026-12-21. **P2 is built** (round 43): [policy/credit_laboratory.md](policy/credit_laboratory.md). **P8 is built** (round 44): [policy/crowding.md](policy/crowding.md). **P9 is built** (round 45): [policy/margin_dampeners.md](policy/margin_dampeners.md). **P10 is built** (round 46): [policy/cover_two.md](policy/cover_two.md). The other modules are not built yet, and no decided design point changes. Every outside fact below was checked against the source named in §8 on 2026-12-21. Statements not confirmed against a primary text are marked [verify].

---

## 1. The idea

Every number evobots produces depends on MISO's rules:
- the uplift (RSG) charged to virtual bids;
- the administrative fees and how they net;
- the collateral the tariff demands;
- the bid deadline and what is known before it;
- who may participate at all.

The project has already turned those rules into tested code, with the dates on which each one changed. For example, [market_rules.md §3.1](market_rules.md#31-rsg-history-matters-for-a-20052025-backtest) records three RSG regimes for virtual supply:

| Period | RSG on virtual supply |
|---|---|
| 2005-04 → 2008-11 | none |
| 2008-11 → 2011-03 | high, after a FERC ruling |
| 2011-04 onward | much lower, after a second FERC-approved change |

That makes evobots a **rules laboratory**:
- change a rule, re-run a population of traders, and see who survives, who defaults, and how much after-cost arbitrage is left;
- point the search at the rules themselves, to find where profit comes from a rule's quirks rather than from correcting prices.

**The policy questions this answers:**
- which rules make the day-ahead market price better;
- which rules protect other members and consumers from a trader's default;
- which rules leave loopholes.

These are live questions in FERC proceedings, in MISO's market-monitor reports and in state commissions.

---

## 2. Why the link is real: what the literature shows

### 2.1 Financial traders change how electricity markets perform

| Work | Finding | Connection to evobots |
|---|---|---|
| **Jha & Wolak (2023)**, *AEJ: Economic Policy* 15(2) | After convergence (virtual) bidding began in California on 2011-02-01, day-ahead prices better reflected real-time prices at all locations. Operating costs and fuel use fell. Fuel costs per MWh fell about 2 % on high-demand days relative to low-demand days, about $16.6 million a year (CMU's summary of the published paper). The emissions effect is reported in the paper; its size is not confirmed here [verify]. | The same question can be asked of MISO, with 20 years of nodal data instead of one event (P4). |
| **Mercadal (2022)**, *AEJ: Microeconomics* 14(3); MIT CEEPR WP 2018-015 | **About MISO.** In April 2011, FERC approved MISO's change to how RSG was charged to virtual bids: from $1.8 to $0.3 per MWh on average. Financial trading rose, the forward premium shrank, and generators withheld less in the day-ahead market. Consumers' spending was 3–9 % lower after the change, "at least $1,350,000 per day" (working-paper figures). Markets are defined by **hierarchical clustering on nodal price correlations**. | The same RSG regimes are already in the simulator. Her market definition is the same idea as the project's Stage D clusters (average-linkage clustering on correlations, point in time). |
| **Birge, Hortaçsu, Mercadal & Pavlin (2018)**, *Energy Economics* 75 (source D8 in `market_rules.md`) | In MISO the day-ahead premium persisted despite financial traders. Two limits held it up: capital (virtual volume fell in the financial crisis) and transaction costs imposed by the regulator. | The project measures the same premium on 2005–2025, and its search measures how much of it is still collectable after costs (P1). |
| **Hogan (2016)**, *The Electricity Journal* 29(5) | Explicit virtual bidding is beneficial. Restricting it gives market power to those who can bid implicitly virtual positions, and the link between deviations, uplift and efficiency is not simple. | The argument for testing rule changes quantitatively, not by example (P1, P3). |
| **Parsons, Colbert, Larrieu, Martin & Mastrangelo (2015)**, MIT CEEPR WP 2015-002 (authors from FERC's Division of Analytics and Surveillance) | Describes circumstances in which virtual bidding does not work as advertised and adds to system costs. | The counterweight: some virtual profit is not price correction (P3). |
| **Kazempour & Hobbs**, *IEEE Transactions on Power Systems*, Parts I and II [verify year] | With wind uncertainty, virtual bidders can improve sequential day-ahead and real-time markets. | The policy case for virtuals grows with renewables (P5). |

### 2.2 Uplift, manipulation and enforcement

- **FERC Order No. 844 (2018-04-19)** adopted uplift transparency: RTOs must publish uplift data. FERC left the allocation of uplift to a separate PJM proceeding.
- **FERC's July 2020 order (docket EL14-37)** found PJM's rules unjust and unreasonable because they did not charge uplift to up-to-congestion (UTC) transactions. FERC required PJM to treat each UTC as a DEC at its sink. PJM's manual change took effect 2020-11-01.
- **J.P. Morgan Ventures Energy (2013): $410 million.** The total was a $285 million penalty and $125 million in disgorged profits; about $124 million went to CAISO ratepayers and $1 million to MISO's. The case covered twelve bidding strategies, three of them in the Midwest from October 2010 to May 2011. Several of them targeted make-whole payments; MISO's equivalent is the RSG that the simulator charges.
- **MISO's Independent Market Monitor** (Potomac Economics, 2024 *State of the Market*):
  - it classifies virtual transactions as efficient or inefficient by type of participant;
  - it screens price-insensitive virtuals that cause day-ahead/real-time congestion divergence. These "Screened Transactions" can "raise potential manipulation" concerns (`market_rules.md`, from the report's pp. 32–33).
  - The project's report card already flags price-insensitive bidding (decision D-85).

### 2.3 Credit, collateral and default

- **FERC Order No. 741 (2010-10-21)** set minimum credit standards for organized markets:
  - minimum criteria for participation;
  - limits on unsecured credit.

  Its reason: a default not backed by collateral is spread across all other members. The project's simulator already models the minimum-capitalisation route this produced in MISO's tariff (Attachment L: $1M net worth or $5M assets).
- **GreenHat Energy (PJM, June 2018)** defaulted on a large financial transmission rights (FTR) portfolio.
  - PJM's members covered about $165 million by 2019; projections ran to $430 million.
  - A board-commissioned report (2019-03-26) found PJM staff "naive" about FTR risk.
  - In 2022 FERC rejected PJM's proposed FTR credit revisions and opened docket EL22-32 on the existing requirement.
- **FERC Order No. 895 (2023-06-15)** lets RTOs share participants' credit information with one another, to judge exposure across markets.
- **Winter Storm Uri (ERCOT, February 2021):**
  - ERCOT estimated $3.1 billion of participant payment defaults, about 75 % of them from two cooperatives, including Brazos;
  - Texas created a program to finance up to $2.1 billion of uplift over 30 years.

### 2.4 Agents, artificial intelligence and the design of rules

- **Agent-based electricity market models:**
  - Weidlich & Veit (2008, *Energy Economics* 30(4)) survey the field and its open problems.
  - Iowa State's **AMES** test bed (Tesfatsion) is open source and follows MISO's and ISO-NE's business-practice manuals.
- **Evolving the rules, not only the traders.**
  - Phelps, McBurney, Parsons & Sklar (2002) applied genetic programming and co-evolution to auction mechanism design.
  - The **AI Economist** (Zheng, Trott, Srinivasa, Parkes & Socher, *Science Advances*, 2022) trains a planner and the agents together by two-level reinforcement learning to design tax policy.
- **Empirical game-theoretic analysis of market rules** (Wellman's group):
  - spoofing generally reduces market surplus (Wang & Wellman, AAMAS 2017; Wang, Hoang, Vorobeychik & Wellman, *Games*, 2021);
  - in equilibrium, slow traders do better in a frequent call market than in a continuous one (Wah, Hurd & Wellman, 2015);
  - a latency arbitrageur degrades allocative efficiency, and a call market removes its advantage (Wah & Wellman, *Algorithmic Finance*, 2016).
- **Algorithmic collusion.**
  - Calvano, Calzolari, Denicolò & Pastorello (2020, *American Economic Review* 110(10)) show that simple Q-learning pricing agents learn to collude.
  - A 2026 preprint (Seredyński & Tsaousoglou, arXiv 2608.26896) finds that reinforcement-learning bidders in an electricity market sustain supra-competitive outcomes when network constraints bind. It is a preprint, not peer-reviewed.

### 2.5 Valuing infrastructure from prices

- **Storage.**
  - Sioshansi, Denholm, Jenkin & Weiss (2009, *Energy Economics* 31(2)) estimate the arbitrage value of storage in PJM and its welfare effects. Large storage smooths prices, which lowers its own arbitrage value.
  - FERC **Order No. 841** (2018) opened wholesale markets to storage. MISO's compliance date was 2022-06-06, after FERC refused an extension to 2025. That the participation model went live on that date is not confirmed here [verify].
- **Transmission and congestion.**
  - Grid Strategies (2023) put 2022 US congestion costs at about $20.8 billion, with MISO the highest RTO at $3.7 billion (ERCOT $2.8 billion, PJM $2.5 billion).
  - MISO approved Long Range Transmission Planning **Tranche 1** in July 2022: about $10.3 billion, 18 projects, all assumed in service by 2030.
  - It approved **Tranche 2.1** on 2024-12-12: about $21.8 billion, with benefits estimated at 1.8–3.5 times costs.
- **Public tools:** Berkeley Lab's Wholesale Electricity Prices tool (formerly ReWEP) relates nodal prices to wind and solar output.

### 2.6 Open data as policy

- **Pfenninger, DeCarolis, Hirth, Quoilin & Staffell (2017, *Energy Policy* 101)** argue that energy research lags other fields in open data and software, at a cost to the science-policy boundary.
- **The EU legislates publication.** Commission Regulation (EU) No 543/2013 requires transmission operators to publish market data on a central platform; ENTSO-E's Transparency Platform launched on 2015-01-05.
- **In the US, open pipelines fill the gap.** Catalyst Cooperative's **PUDL** republishes EIA forms 860, 861, 923 and 930 and EPA's hourly emissions data under CC BY 4.0. EPA's Clean Air Markets data give hourly CO₂ by generating unit through an API (free key required).
- **This project's own experience is a case in point** (`data_sources.md`):
  - MISO's terms of use forbid automated access and redistribution, so scripted downloads were stopped;
  - the data could be published only after written permission (2026-11-06);
  - CAISO, by contrast, offers a documented query API (OASIS).

---

## 3. What evobots adds

| The literature has | evobots has |
|---|---|
| short windows around one event (Mercadal: 2010–2011; Jha & Wolak: 2009–2012) | **20.5 years** of point-in-time day-ahead and real-time prices at every priced MISO location (1,471–2,594 a year), spanning: <ul><li>both FERC uplift changes (2008-11, 2011-04);</li><li>the 2016-11-05 day-ahead timetable change that followed FERC's gas–electric coordination rule (Order No. 809, 2015) and its 2015-12-17 compliance order for MISO (source D9);</li><li>Uri, Elliott and the 2022 gas spike.</li></ul> |
| rules described in prose | an **executable rulebook**: fees and their netting, RSG by era, collateral and minimum capitalisation, each with tests |
| "is the premium still there?" | "how much of it can a disciplined search **collect after costs**, once the number of strategies tried is accounted for?" The deflated Sharpe ratio, the probability of backtest overfitting and the model confidence set, applied to a policy question. |
| defaults studied after they happen | a **participant-level default model**: every trader posts collateral and stops when it cannot (the career model) |
| clustering of node prices as a method | the same, point in time, and already built (Stage D) |

The project's headline result is already a data point for this literature. On the hubs, the evolved elite's record is not distinguishable from luck once 27,167 trials are counted, even though an always-INC trader shows a small positive premium. That is consistent with Birge et al.'s "limits to arbitrage": the premium is roughly the size of the costs and the noise. P1 would test this regime by regime instead of over all years at once.

---

## 4. The proposal: ten modules, P1–P10

Each module reuses existing code wherever possible. **Effort:** S = a round or two, M = a milestone-sized round, L = several rounds.

### P1. Limits to arbitrage under each uplift regime (flagship)
**Built in round 48:** [policy/arbitrage_regimes.md](policy/arbitrage_regimes.md); the app's **Policy → Arbitrage by RSG regime** page. Built at the hubs only, with the labelled RSG estimates; the nodal event study waits for the Stage C store.

- **Question:** How did each FERC-driven RSG regime change the after-cost arbitrage available to a disciplined searcher, and how much of the day-ahead premium did each regime leave?
- **Method:**
  1. **Event study.** Measure the DA − RT premium at hubs and at every node around 2008-11 and 2011-04, plus the 2016-11-05 timetable change. Find the break dates without assuming them (a Bai–Perron test, as Mercadal does), with gas price, weather forecasts and season as controls; all are already features.
  2. **Search-based limits to arbitrage.** Run identical-budget MAP-Elites searches confined to each regime's years. Report each regime's best deflated Sharpe ratio and its archive's probability of backtest overfitting.
  3. **Counterfactual rules.** Re-score 2011–2025 strategies under the 2008–2011 RSG rule, and the reverse. This is partial equilibrium: traders are price-takers. The O9 price-impact estimate bounds the feedback.
- **Policy hook:**
  - uplift allocation to virtuals (Order 844; PJM's 2020 UTC order);
  - the market monitor's efficient/inefficient classification;
  - Birge et al.'s and Mercadal's findings, extended past 2011.
- **Data:**
  - in hand: prices, features, the RSG regimes;
  - the exact monthly RSG rates come from MISO's *Market Settlements Rates Factors* workbook, still to be downloaded by hand. Until then, the market monitor's annual RSG figures and Mercadal's averages ($1.8 → $0.3/MWh) serve as labelled estimates.
- **Output:**
  - a chapter and a figure, "residual arbitrage by regime";
  - a two-page brief.
- **Effort:** M.
- **Threats to validity:** changes at the same time as the rule changes:
  - the 2008–09 financial crisis (Birge et al.'s capital limit);
  - the 2009–12 fall in gas prices;
  - MISO South joining in December 2013;
  - extended LMP from 2015-03-01.

### P2. Collateral as a risk model: a credit-policy laboratory (flagship, ORFE)
**Built in round 43:** method, results and limits in [policy/credit_laboratory.md](policy/credit_laboratory.md); the app's **Policy → Credit lab** page.

- **Question:** Does MISO's collateral for virtual transactions cover the losses it is meant to cover? What would mutualised defaults cost under other rules?
- **Method:**
  - **Backtest the tariff's rule as a risk model.** Treat the collateral requirement (MPD-based, with the $12/MWh floor) as a one-day value-at-risk forecast. Backtest it with O5's Kupiec, Christoffersen and Acerbi–Székely tests across a population: the baselines, the archive's elites and random traders. Report by era and in the shock windows (Uri, Elliott, the 2022 gas spike).
  - **Measure unsecured loss:** the part of a loss beyond posted collateral, which other members would bear. Express it as expected mutualised default per dollar of collateral.
  - **Sweep the policy levers:**
    - the MPD floor;
    - the share of capital pledged;
    - the minimum-capitalisation route (Order 741);
    - the settlement lag.
- **Policy hook:**
  - Order 741;
  - GreenHat;
  - Uri's $3.1 billion of defaults;
  - Order 895.
- **Data:** in hand: the collateral formula (`market_rules.md` §4), the career model, and the MPD history attempt. MISO's own MPD could not be reproduced, so the floor is used with a sensitivity range.
- **Output:**
  - a "default-exposure frontier": collateral demanded against expected mutualised loss;
  - a brief for state regulators.
- **Effort:** S–M. Mostly O5 and the simulator, reused.
- **Scope note:** this covers virtual bids only. GreenHat's default was in FTRs, which the project does not model.

### P3. Red-teaming market rules with quality-diversity search (the creative showpiece)
- **Question:** Which rule features can a search exploit for profit that does nothing for price discovery?
- **Method:**
  - **Add policy descriptors to the map**, keeping the fitness as it is:
    - the share of profit that comes from RSG netting across nodes (`market_rules.md` §3 notes that DDC nets across nodes, which rewards balanced INC/DEC portfolios);
    - price-insensitivity, the monitor's screen;
    - the share of profit earned on high-uplift days.
  - **Define a convergence contribution:** does a strategy's position push the day-ahead price toward the real-time price, or away from it?
  - **Flag candidate loopholes:** cells where profit comes with negative convergence contribution. Compare them with the monitor's classification and with the patterns in FERC's enforcement cases.
  - **Stretch, after Phelps et al. and the AI Economist:** evolve rule parameters (fee level, netting scope) against the trader population, scoring each rule set by convergence minus uplift cost.
- **Responsible disclosure:**
  - any finding that a rule can be exploited goes to MISO's market monitor before it is published;
  - published results describe such cells in aggregate, with no exportable strategy files for them;
  - the simulator cannot move prices (the price-taker cap), and the project builds no strategy meant to.
- **Effort:** M–L.
- **Threats to validity:** no FTR interaction, and no price impact beyond O9's estimate.

### P4. Price convergence, consumer cost and emissions (stretch: new public data)
- **Question:** Jha & Wolak's question asked of MISO: did cheaper virtual trading after April 2011 improve price convergence and reduce fuel use and CO₂?
- **Method:**
  - an event study on nodal spreads (in hand);
  - hourly unit CO₂ from EPA's Clean Air Markets data, joined to EIA plant records through PUDL (its EPA–EIA links are imperfect, which PUDL documents).
  - Mercadal already measured consumer spending for 2010–2011. This module would add 20 years of nodal convergence and the emissions channel.
- **Data:** new and public. EPA's API needs a free key; EIA-930 starts in 2015, too late for 2011.
- **Effort:** L.
- **Threats to validity:**
  - matching units to nodes;
  - the same changes at the same time as in P1.

### P5. A value atlas for storage (applied ORFE)
- **Question:** Where in MISO would a four-hour battery have earned most, year by year, and how did that move as wind and solar grew?
- **Method:** O4's linear and dynamic programs at every node, with:
  - the point-in-time forecast policy (75 % of the hindsight optimum at hubs);
  - 82 % round-trip efficiency;
  - the Stage C store.
- **Policy hook:**
  - Order 841 (MISO compliance 2022);
  - storage siting;
  - LRTP.
  - Berkeley Lab's tool shows prices; this module would add what a realistic operator could earn.
- **Effort:** M (heavy compute).
- **Threat:** price-taker valuation overstates large fleets (Sioshansi et al. 2009).

### P6. A pre-registered baseline for MISO's transmission expansion
**Built in round 49:** [policy/transmission_baseline.md](policy/transmission_baseline.md); the app's **Policy → Transmission baseline** page. The hub half is sealed (SHA-256 `3a3db9c5…`); the nodal half has its plan fixed and waits for the Stage C store.

- **Question:** When LRTP Tranche 1 is in service (assumed by 2030), will congestion-driven price separation fall?
- **Method:** apply the sealed-year discipline to policy evaluation.
  1. Compute now, from 2005–2025:
     - nodal congestion shares, from the day-ahead congestion component already stored for every location;
     - the number of Stage D price groups per year, a market definition like Mercadal's.
  2. Publish them with a SHA-256 and a fixed analysis plan.
  3. Evaluate once the projects are in service, without changing the plan.
- **Effort:** S now; the payoff comes later.
- **Threat:** much else will change by 2030. The plan names the controls in advance.

### P7. Open market data: a memo from the project's own case (quick win)
- **Question:** What does it cost research when market data are public but not licensed for automated access or reuse?
- **Content:**
  - MISO's terms against CAISO's API;
  - the EU's Regulation 543/2013;
  - PUDL;
  - Order 844 as a US precedent for mandated publication;
  - Pfenninger et al.
- **Recommendation:** an explicit open licence and a documented API for MISO's public market reports. It acknowledges the permission MISO granted to this project.
- **Effort:** S.
- **Audience:** MISO's stakeholder process and the Organization of MISO States.

### P8. Crowding: do AI traders picked on the same history fail together? (added 2026-12-21)
**Built in round 44:** [policy/crowding.md](policy/crowding.md); the app's **Policy → Crowding** page.
- **Question:** When firms choose trading algorithms by backtest on the same data, do the algorithms converge on the same positions and lose on the same days? Does a search that keeps diverse strategies fail together less?
- **Method:**
  - one run selects on data up to 2020 only (`evobots run --last-day 2020-12-31`);
  - three populations of equal size from it: the MAP-Elites archive (diverse by design), the traders with the best backtests (what competing firms deploy), and random traders;
  - each trader is traded through the unseen 2020–2025 period, which includes Uri, the 2022 gas spike and Elliott;
  - measures: P&L correlation, the effective number of independent strategies, herding (same-side positions), co-crashes and simultaneous collateral breaches, with a block-bootstrap interval for profit-ranked minus diverse.
- **Policy hook:**
  - the FSB's 2024 report on AI and financial stability, which names herding by firms using similar models;
  - the August 2007 quant meltdown (Khandani & Lo);
  - P2's finding that collateral breaches cluster in storms.
- **Effort:** M.

### P9. Margin dampeners: the EU's anti-procyclicality tools on MISO's collateral (added 2026-12-22)
**Built in round 45:** [policy/margin_dampeners.md](policy/margin_dampeners.md); the app's **Policy → Margin dampeners** page.
- **Question:** P2 found that a risk-based MPD covers 99 % but can multiply collateral within a month of a storm. Do the tools EU law requires of clearing houses (a drawable 25 % buffer, a 25 % stressed weight, a ten-year floor) keep the coverage and remove the spikes?
- **Method:**
  - each tool is applied to P2's daily risk-based MPD, beside the yearly reset, a fixed floor, and a ten-year yearly rule;
  - each is measured by the Bank of England's peak-to-trough and n-day procyclicality measures, the call after each shock, and P2's coverage measures.
- **Policy hook:**
  - Commission Delegated Regulation (EU) No 153/2013, Article 28;
  - the 2022 Nordic margin crisis;
  - margin spirals (Brunnermeier & Pedersen).
- **Effort:** S–M.

### P10. Cover 2: would a default fund sized to the two largest defaults survive the next storm? (added 2026-12-22)
**Built in round 46:** [policy/cover_two.md](policy/cover_two.md); the app's **Policy → Cover 2** page.
- **Question:** Clearing-house standards size default resources to the two largest member defaults in extreme but plausible conditions. Would such a fund, sized on 2006–2020, have survived the storms of 2020–2025? How far short does it fall when the membership is crowded (P8)?
- **Method:**
  - P8's four populations are the members, each posting only the collateral the rule asks;
  - Cover 2 is sized on historical 2-day blocks before the selection run's last day, and tested on the unseen blocks after it;
  - the shortfall is split into severity (the storm was worse than history) and breadth (more than two members defaulted).
- **Policy hook:**
  - CPMI-IOSCO PFMI Principle 4;
  - GreenHat;
  - correlated defaults among similar algorithmic traders.
- **Effort:** S–M.

---

## 5. Recommended order

1. **Now: P7, P2 and P6.** Each reuses what exists. Together they produce a memo, a credit-policy result and a pre-registration.
2. **Next: P1,** the flagship. It needs the RSG workbook for exact rates, or uses labelled estimates until then.
3. **Then: P3,** the showpiece, which links the search directly to market design.
4. **Stretch: P4 and P5.**

---

## 6. How it fits the code

- **Package:** `src/evobots/policy/`, with:
  - `regimes.py`: named rule sets (RSG 2005, 2008, 2011; collateral variants) built on the existing `AccountRules`;
  - `credit_laboratory.py`;
  - `limits_to_arbitrage.py`;
  - `rule_audit.py`;
  - `preregistration.py`.
- **Command line:** `evobots policy credit | arbitrage | audit | baseline`.
- **App:** a **Policy lab** page. Choose a rule set and see survival, default exposure and residual arbitrage, each with a one-line description and the "what happened" paragraph, like every other page.
- **Documents:** `docs/policy/` for the report, the briefs and the pre-registration.
- **Tests:**
  - today's rule set reproduces existing results exactly;
  - each regime's dates match `market_rules.md` §3.1;
  - raising RSG never raises a trader's profit;
  - the existing look-ahead and hold-out tests cover the new code.
- **Standing rules kept:**
  - **The sealed year stays sealed.** Its 2026 Iran-war shock is not used outside the logged final test; the forward period from 2026-09-22 is available.
  - No scripted MISO downloads.
  - MISO data is used under the project's permission, with the source acknowledged.
  - Unconfirmed facts are marked [verify].

---

## 7. Limits to state plainly

- **Partial equilibrium.** The simulator's traders are price-takers, so a counterfactual rule changes what they earn but not the prices. O9 bounds the feedback, and the reports will say so.
- **Causality.** Every rule change coincides with other changes. Results are reported as event studies with named confounders, not as clean experiments.
- **RSG rates remain estimates** until MISO's Rates Factors workbook is obtained.
- **FTRs are not modelled,** so P2 speaks to virtual-bid collateral only.
- **The "not previously studied" claim needs scoping.** None of the eight arXiv papers on virtual-bidding strategies studies MISO; that remains true. MISO's virtual market itself is studied in economics: Birge et al., already the project's source D8, and Mercadal. The policy track builds on them, and the project's descriptions should keep the claim to strategy research.

---

## 8. Sources (read 2026-12-21)

**Financial traders and performance**
- Jha & Wolak (2023), AEJ: Economic Policy: https://www.aeaweb.org/doi/10.1257/pol.20200234 ; CMU summary: https://heinz.cmu.edu/media/2023/May/allowing-financial-trading-in-californias-wholesale-electricity-market-significantly-reduced-volatility-of-prices-electricity-production-costs-carbon-emissions
- Mercadal (2022), AEJ: Microeconomics: https://www.aeaweb.org/doi/10.1257/mic.20190276 ; working paper read in full: https://ceepr.mit.edu/wp-content/uploads/2021/09/2018-015.pdf
- Birge, Hortaçsu, Mercadal & Pavlin (2018): https://ideas.repec.org/a/eee/eneeco/v75y2018icp518-533.html
- Hogan (2016): https://hepg.hks.harvard.edu/publications/virtual-bidding-and-electricity-market-design
- Parsons et al. (2015): https://ceepr.mit.edu/workingpaper/financial-arbitrage-and-efficient-dispatch-in-wholesale-electricity-markets/
- Kazempour & Hobbs, Parts I and II: https://backend.orbit.dtu.dk/ws/portalfiles/portal/131736928/22_JHU_Part_I.pdf

**Uplift, manipulation and the market monitor**
- FERC Order No. 844 and the PJM UTC order (EL14-37): https://www.ferc.gov/sites/default/files/2020-07/07-2020-E-6.pdf
- J.P. Morgan settlement (2013): https://www.troutman.com/insights/jpmorgan-settles-ferc-manipulation-allegations-for-410-million.html
- MISO market monitor, 2024 State of the Market: https://potomaceconomics.com/wp-content/uploads/2025/06/2024-MISO-SOM_Report_Body_Final.pdf

**Credit and default**
- FERC Order No. 741 (rehearing order): https://www.ferc.gov/sites/default/files/2020-06/E-6_3.pdf
- GreenHat report: https://www.ercot.com/files/docs/2019/05/15/Ietm_6bRecommendations_Section_-_Report_of_the_Independent_Consultants_on_the_GreenHat_Default.pdf ; https://utilitydive.com/news/pjm-naive-about-greenhats-ftr-default-risks-report/551341
- FERC Order No. 895: https://www.federalregister.gov/documents/2023/06/22/2023-13287/tariff-provisions
- Winter Storm Uri defaults: https://spglobal.com/ratings/en/research/articles/210315-winter-storm-in-texas-will-continue-to-be-felt-in-utilities-credit-profiles-11873218 ; https://ercot.com/about/legal/brazos

**Agents, AI and rule design**
- Weidlich & Veit (2008): https://ideas.repec.org/a/eee/eneeco/v30y2008i4p1728-1759.html
- AMES test bed: https://faculty.sites.iastate.edu/tesfatsi/archive/tesfatsi/AMESVersionReleaseHistory.htm
- Phelps et al. (2002): https://nms.kcl.ac.uk/simon.parsons/publications/conferences/amec02.pdf
- AI Economist (2022): https://pmc.ncbi.nlm.nih.gov/articles/PMC9067926
- Spoofing by EGTA: https://mdpi.com/2073-4336/12/2/46 ; call markets: https://dx.doi.org/10.4108/eai.8-8-2015.2260356 ; latency arbitrage: https://content.iospress.com/doi/10.3233/AF-160060
- Algorithmic collusion in electricity (preprint): https://arxiv.org/pdf/2608.26896

**Storage and transmission**
- Sioshansi et al. (2009): https://www.cmu.edu/ceic/people/rsioshan/docs/pjm_arbitrage.pdf
- MISO and Order 841: https://www.utilitydive.com/news/ferc-rejects-misos-bid-to-extend-storage-order-compliance-deadline-dismis/600407/
- Grid Strategies congestion report: https://www.utilitydive.com/news/grid-congestion-costs-transmission-gets-grid-strategies-report/687309/
- MISO LRTP Tranche 2.1: https://publicpower.org/periodical/article/midwest-grid-operator-details-218-billion-transmission-project-portfolio
- Berkeley Lab WEP tool: https://emp.lbl.gov/wholesale-electricity-prices-wep-tool

**Open data and timing**
- Pfenninger et al. (2017): https://ideas.repec.org/a/eee/enepol/v101y2017icp211-215.html
- Regulation (EU) No 543/2013: https://eur-lex.europa.eu/eli/reg/2013/543/oj ; ENTSO-E: https://www.entsoe.eu/data/transparency-platform
- PUDL: https://github.com/catalyst-cooperative/pudl
- EPA Clean Air Markets data: https://www.epa.gov/power-sector/power-sector-data
- FERC Order No. 809: https://www.ferc.gov/news-events/news/ferc-approves-final-rule-improve-gas-electric-coordination
