# evobots: project dossier

*An extended description of the evobots project, written for an in-depth review of two things:*
1. *how much Operations Research and Financial Engineering (ORFE) the project demonstrates;*
2. *how skilfully its author, Areeb, used commercially available AI systems to design, research, build and check it.*

*Compiled from the repository's own records:*
- *the decisions log;*
- *42 numbered rounds of discussion;*
- *the design rationale;*
- *the change ledger;*
- *the round documents;*
- *the ORFE write-up;*
- *the test suite.*

*Every number below appears in, or is produced by, a file in the repository. The file is named in each case.*

- **Repository:** https://github.com/areebnaumanmir-lab/Evobots-Programming-Project (public)
- **Live website** (runs in the browser, on real data): https://areebnaumanmir-lab.github.io/Evobots-Programming-Project/

---

## How to read this document

**Evidence conventions** (the same ones the project uses internally, `docs/design_spec.md` §2.2):
- **(obs.)**: measured, downloaded or computed in this project. The script or output file is named.
- **[verify]**: a claim from memory or a secondary source that was not checked against a primary source.
- **Quotes in "double quotes"** are verbatim: from Areeb's messages, from source documents, or from abstracts stored in `data/references_checked.json`.
- **"Decided by Areeb"** means he chose. **"Delegated"** means he explicitly told the AI to decide and the AI recorded its reasoning. **"Proposed"** means the AI suggested it and Areeb accepted or amended it.

**Structure:**
- §1: a one-page summary;
- §2: how the work was organised between a human and three AI systems;
- §3–§5: the story of the ideas, decisions and research, with the back-and-forth;
- §6–§7: the system and its ORFE methods;
- §8: the results;
- §9: what the finished product does;
- §10: limitations;
- §11: a self-assessment map for the reviewer;
- §12: appendices.

**A note on honesty.** The project was built around a rule that it must say when it doesn't know something, and that rule applies to this document too. Where a result is weak, a decision was wrong, or an AI made a mistake, this document says so and shows how it was caught. Those episodes are some of the most informative evidence for both review questions.

---

## 1. One-page summary

**What it is.** evobots is a system that evolves small, readable trading programs ("traders" or "bots") for **virtual bidding** in **MISO**, the US Midwest's day-ahead electricity market.
- **How a trader is judged:** like a real trading career. It starts with $1.5 million of simulated capital, sizes its own positions from its own recent tail losses, pays MISO's fees and uplift, and **dies when it runs out of money**.
- **How it is searched for:** quality-diversity search (MAP-Elites) keeps the best trader of each *kind*, not one overall winner.
- **How it is checked:** every candidate passes eight statistical deployment gates. These test survival, skill beyond what so many trials would give by luck, overfitting, doubled costs, scale-up, unseen years, shock periods and a sealed final year.
- **What it hands over:** a deployable bot as a standalone Python file, or an honest "do nothing".
- **The ORFE track:** around the evolutionary engine sits a set of ORFE modules that use the same data, simulator and protocol, so evolution is compared head-to-head with formal optimisation:
  - stochastic price scenarios;
  - a mean-CVaR linear-programming bidder;
  - a published online bidding algorithm;
  - portfolio optimisation over evolved traders;
  - battery storage by dynamic programming;
  - VaR/ES backtesting;
  - multiple-testing inference;
  - search-as-OR (OCBA, NSGA-II, CMA-ES, successive halving);
  - a price-impact regression;
  - a DC optimal-power-flow explanation of locational prices.

**Scale** (obs.):

| Item | Value |
|---|---|
| Market data | every MISO day-ahead and real-time price at every priced location, **2005-04-01 → 2025-09-21** (20.5 years; 1,471–2,594 locations a year), from 3,208 files (5.3 GB raw) |
| Other data | 70,938 office-days of National Weather Service forecasts (9 offices), Henry Hub gas, policy uncertainty (EPU), geopolitical risk (GPR), the EIA-860M generator fleet, the 3-month T-bill, 1,119 days of MISO cleared virtual bids |
| Sealed hold-out | 2025-09-22 → 2026-09-21, stored apart; only one logged code path can open it |
| Code | 89 Python modules, ≈ 20,200 lines in `src/`; 24 tools (≈ 4,300 lines); 38 test files (≈ 4,100 lines) |
| Tests | 468 fast tests + 2 slow tests pass with the network blocked, including look-ahead, determinism, byte-identical resume, code/engine equivalence and offline browser tests |
| Documentation | 53 Markdown documents (≈ 6,700 lines): 42 round docs, a decisions log, a design rationale with literature, `maths.md` (every formula with a worked example, its function and its test), an ORFE write-up |
| Literature | ≈ 80 references, each checked against Crossref, arXiv or a named primary record by a script (`tools/check_references.py`) |
| Largest search | run R101: **30,000 traders**, 15 rolling 5-year windows, lineages up to **generation 177** |

**Headline results:**
- **The best evolved trader**, "frosty-raven" (R101-29627, generation 173), bids INC (sells day-ahead) when yesterday's day-ahead price plus 0.41 × the policy-uncertainty index exceeds about $117/MWh.
  - On the year the search never trained on (2024-03-28 → 2025-03-27), it grew its account by **+0.084 log growth (≈ +8.7 %)** under the common leaderboard protocol, the **highest of every strategy class**. Under its own evolved risk rules (a stricter pause rule and daily cap) the figure is +0.050 (≈ +5.1 %).
  - It survived Winter Storm Uri (+5.3 %), the 2022 gas spike (+7.5 %), Winter Storm Elliott (−0.5 %) and COVID (+1.1 %). It stayed profitable with costs doubled, and passed 100 % of 1,000 bootstrap survival paths.
  - In paper trading on genuinely new data (from 2026-09-22) it made **+$58,558** in its first 28 settled days.
- **A Stage D search on ≈ 290 clustered locations** produced a trader (R104-1929) that kept its edge when re-scored on **all 2,642 locations**: +0.191 log growth on its unseen year, against +0.206 on its own 263.
- **The system's verdict.** The stricter statistical gates say these traders' records are not yet distinguishable from luck, given the 27,167 traders tried (deflated Sharpe ratio, probability of backtest overfitting 0.76). So the strict deployable decision is "do nothing", with the best candidate named and downloadable. One year of data can't separate any of the strategy classes (model confidence set). The clean test that remains is the sealed year, which has not been opened.
- **Published with permission.** On 2026-11-06 MISO gave written permission to use its public trading data in the project, provided the source is acknowledged and the conditions of reproduction are explained. Every download of the app and the public website now run on real MISO data.

---

## 2. How the work was organised: one person and three AI systems

### 2.1 Timeline

| Phase | Dates | Tool | Rounds | What happened |
|---|---|---|---|---|
| Design | 2026-09-26 → 09-28 | **Claude Science** (Anthropic's research environment) | 1–16 | scope, market selection, data probing, capital and sizing analysis, the 25 inputs, the career model; design spec v3.1 and `capital_sizing.md` |
| Planning | between the phases | **Claude** (chat) | – | a 20-section handoff briefing (≈ 1,500 lines) that became `CLAUDE.md`, now `docs/design_spec.md` |
| Build | 2026-10-23 → 11-07 | **Claude Code** (cloud sessions) | 17–42 | milestones M0–M9 and ORFE modules O0–O9, data download and parsing, the app, the website, the write-up |
| Release | 2026-11-07 onward | Claude Code | 42 + follow-ups | MISO permission recorded, real data bundled, repository made public, website switched to real data |

The repository was created on 2026-10-09. `main` holds 54 commits, merged from a `development` branch through pull requests.

### 2.2 The working method: "the round loop"
Areeb set the method in the briefing (`docs/design_spec.md` §2), learning from what went wrong in the design phase. Every substantive decision or milestone went through the same loop:
1. **Propose, with evidence.** For choices, give options with reasons and a recommendation, not one answer.
2. **Areeb decides, or delegates** ("your discretion", "you decide"). When he delegates, the AI decides and records what and why in one place.
3. **Write a round document** (`docs/rounds/roundNN_<topic>.md`).
4. **Add a row** to `docs/decisions_log.md`, and from round 20 an entry in `docs/design_rationale.md`.
5. **Update the design spec.**
6. **Then code and tests.** From round 19, every commit also adds a row to `docs/change_ledger.md`, and a test checks that every round doc is listed there.

**Non-negotiable honesty rules** were written into the briefing (§2.2) because of specific failures in the design phase:
- **Provenance on every fact:** (obs.) or [verify].
- **"Never fabricate a citation, number, URL or quote."** In Claude Science, a fresh-context reviewer had caught fabricated or unsupported citations: an invented author list, arXiv IDs claimed as "found by web search" with no search in the log, and a made-up search-result label used to rebut the reviewer. The rule exists because of that.
- **"When you're wrong, say so plainly and fix it."** The example in the briefing is from round 15: "I was wrong to say $1.5M was the lowest step".
- **Never touch the sealed hold-out** except through the one logged path.
- **End every analysis with separate "measured" and "assumed" lists.**

**Check-in points** (§2.4) were where Areeb tested something real:
- end of M0: the rules, the maths and a working capital explorer;
- end of M1.5: change a colour and a label himself;
- end of M3: the simulator reproduces the capital numbers;
- end of M4: the planted-signal test;
- end of M7: the first real report card;
- end of M9: the tutorial and an exported bot.

**Pacing:** decided in round 23. Between check-ins the AI worked through milestones on its own.

### 2.3 Division of labour

| Areeb | The AI systems |
|---|---|
| set the goal and success criterion (round 1) | proposed options with evidence at every fork |
| rejected crypto and energy futures; chose electricity virtual bidding (round 4) | surveyed the literature, probed data servers, measured everything quantitative |
| chose MISO-first, the staged location plan, the 12-month hold-out and the 2005 history (rounds 5–7) | wrote the code, tests, tools and documentation |
| decided which inputs count (kept EPU, added gas volatility and fleet capacity, swapped `month` for wind capacity; rounds 9–12) | flagged weak or unsupported claims, including Areeb's own (round 26) |
| set the default death rule: out of money (round 19) | made delegated decisions and logged the reasoning |
| asked 20 review questions that reshaped the design (round 19) | rebuilt lost files from the spec and proved them against recorded numbers (round 22) |
| supplied the visual reference and style rules (round 20) | ran multi-hour downloads and searches across container restarts |
| told the AI to "independently verify all these markers and facts" (round 27) | checked 112 [verify] markers against primary sources (round 27) |
| downloaded MISO's terms and the rate file himself (MISO forbids scripted access) | stopped scripted MISO access the moment the clause was read (round 25) |
| **obtained written permission from MISO** to publish the data (2026-11-06) | turned that permission into a compliant release: a notice, an installer and a switch (round 42) |
| pushed back when the product wasn't usable or the framing undersold it | fixed the issues and showed each fix working on a fresh copy |

### 2.4 How Areeb steered the AI (prompting and supervision patterns)
These are visible in the round docs and the decisions log:
- **A written briefing as the single source of truth.** Instead of re-explaining in each session, Areeb had the design phase's outcome written into a 20-section handoff document. It covers role, rules, data sources with URLs and quirks, decided points and open questions. It says when to stop and ask, and includes a "Do not" list of 23 items. New sessions read it first.
- **Ask for options, not answers.** "Wants options with reasons" (round 5); "multiple choice, recommendation first" (briefing §2.1, round 27).
- **Explicit delegation, bounded.** "NOW is the time to fix any of the previous decisions" (round 20) let the AI change earlier choices, but each change had to be argued from the literature in `design_rationale.md` and stay reversible.
- **Verification on demand.** "Independently verify all these markers and facts only stopping to ask me by presenting many choices to choose from them, including a recommended one" (round 27).
- **Independence with accountability.** "Why can't you make the project independently and ask all the questions you need directly here?" (round 22). After that, missing files were rebuilt and proven against recorded numbers rather than waited for.
- **Product-level pushback.** "Your goal was to make an app that someone could download and use intuitively with no further input" (2026-11-07). This led to automatic data installation, the data pack and, once MISO gave permission, real data in every download.
- **Holding the AI to the user's intent.** When the AI framed the outcome as a research finding ("do nothing"), Areeb replied that it "ruins the entire point of the project". The AI then explained exactly which gates fail and why, and proposed showing the best bot as a named, downloadable candidate with its confidence label.

---

## 3. Ideation: from "trading bots" to MISO virtual bidding

### 3.1 The original goal (round 1, Areeb's words)
> "This is a project I'm doing so that I can understand and show proficiency in Operations Research and Financial Engineering's latest developments. What would count as a success is a natural selection algorithm that is as close to the real world as possible (if you lose a certain amount of money you can't go on trading; simulated money, like in the Wharton Investment Challenge). I want it to be a tool to generate trading bots, tell me how deployable they are, and the ability to deploy them."

Priorities, in order:
1. the quality and speed of selection in producing a viable bot;
2. long runs over weeks, on a laptop that isn't on all the time;
3. realism, honesty about overfitting, readable code;
4. ORFE relevance, added later.

### 3.2 Three markets considered, two rejected (rounds 1–5)

| Round | Proposal | Areeb's response | Why it moved on |
|---|---|---|---|
| 1–2 | **Crypto derivatives** (Binance perpetual futures, minute bars): the only free source of futures and swaps at minute resolution for years | asked for realism | Areeb's concerns: pumps, whales, no supply-chain fundamentals |
| 3 | **US energy futures** (WTI first, daily, EIA data 1983–2024) | doubts | heavily optimised by the managed-futures industry; EIA stopped publishing futures prices after 2024-04-05 |
| 4 | Areeb: **"Do electricity virtual trading"** | decided | a market not covered by the surveyed papers and repos |

The survey behind "not previously optimised" (round 4, `docs/design_spec.md` §1.3):
- 11 papers in Areeb's folder cover FX, US stocks and simulated markets;
- 24 GitHub repositories, mostly crypto and stocks, with one E-mini futures repo. **None trades electricity.**
- **Of 8 arXiv papers on electricity virtual bidding, none studies MISO** (CAISO 5, PJM 2, NYISO 2, ISO-NE 1, ERCOT 1), and none uses evolutionary or quality-diversity methods. All 8 were downloaded and read in full, and 24 quotes were checked against the text.

**Why MISO over CAISO** (round 5, decided by Areeb on the AI's reasoning):
- MISO has 0 of the 8 papers against CAISO's 5;
- one all-node file per day;
- keyless public archives.

CAISO stays a later adapter: a benchmark against published results, a market found less efficient (arXiv 2104.02754), and a fallback if MISO retires its public files.

### 3.3 What a virtual bid is (the economics, as documented in `docs/market_rules.md`)
- **Two prices.** On day D−1 MISO runs the day-ahead (DA) market and publishes an hourly locational marginal price (LMP) at every location. On day D the real-time (RT) market re-prices against actual conditions.
- **The position.** A virtual bid is a purely financial DA position, reversed automatically in RT:
  - a **DEC** (virtual demand) clears if its bid ≥ DA LMP and earns RT − DA per MWh;
  - an **INC** (virtual supply) clears if its offer ≤ DA LMP and earns DA − RT.
- **Costs:** administration fees (Schedules 17 and 24) and the Revenue Sufficiency Guarantee (RSG) uplift, with MISO's netting rules. The fees vary by era and month.

**Facts measured in the design phase** (obs., Claude Science, later re-verified):
- Clearing is all-or-nothing by price: the price rule predicts cleared status for **99.5 %** of virtual bid-hours market-wide and **100.0 %** at hubs (33 sampled days).
- Other traders' bids clear 72.1 % of the time at hubs [70.7, 73.5].
- A single participant clears a median of 8 MW at a hub-hour, which is why our 5 MW cap keeps us a price-taker. O9 later tested this.

---

## 4. Major decisions, with the back-and-forth

This section takes the decisions that shaped the project one at a time. For each it shows what was proposed, what was challenged, what was decided and why.

### 4.1 How much history, and a sealed test year (rounds 5–7)
- **AI, round 5:** the literature uses 3–6 years with ~1-year rolling training.
  - Bailey et al.'s minimum backtest length (MinBTL) limits independent trials: 3.2 in-sample years allow about 15 at Sharpe 1.
  - Recommended: MISO 2023+, plus forward data, plus stress scenarios.
- **Areeb, round 6:** 3.7 years is fine, but he wanted a **12-month hold-out** and older data to make up for it.
  - The AI then found keyless MISO monthly archives back to **2005-04** (obs.), proposed training from 2015 and kept 2005–2015 for robustness checks.
- **Areeb, round 7:** "option D": evolve on all of 2005-04 → 2025-09-21. Seal 2025-09-22 → 2026-09-21.
- **Consequence for the design:** every input must exist for the whole 2005–2026 span from one source and procedure.
  - So MISO's load forecasts (from 2015 only) and EIA gas futures (stopped 2024-04) were excluded as inputs.
  - The 2026 Iran war falls inside the sealed year, which makes it a hard, realistic test.

### 4.2 What a bot may see: the 25 inputs (rounds 7–12)
The question Areeb raised: how should a bot learn about shocks, weather and news?
- **News text was rejected (round 9).** A language model reading news has a **hindsight leak**: any modern model already knows how 2005–2026 turned out. There is also no free, consistent news archive. And a virtual bid earns RT − DA, so news that moves both prices cancels out.
- **Geopolitical risk replaced by gas volatility (round 10, Areeb's point).** Only energy-related shocks matter to MISO. The evidence (obs.): in the 2026 Iran war, WTI oil rose 42 % while US Henry Hub gas *fell* 16 %. US gas had peaked at $30.72 on 2026-01-23, before the war. So GPR became reporting-only and `gas_vol_20d` (Henry Hub realised volatility) became an input.
- **Policy uncertainty (EPU) kept (round 11).** It is the only input that flagged COVID: its mean over 2020-03-09 → 04-30 was 513, 3.5× the highest 53-day mean of 2015–19.
- **Fleet capacity added (rounds 10–12).** Areeb asked about new projects. EIA-860M gave the MISO fleet by month:
  - wind 1.3 → 33.7 GW;
  - solar 0 → 24.4 GW;
  - coal 71.1 → 47.5 GW (2005-04 → 2026-08).

  `wind_cap_region` and `solar_cap_region` replaced `month` and `loc_age_days`, two inputs Areeb found unclear, so the count stayed at 25.
- **Global gas kept out (round 11).** In 2022 European gas peaked at 14.6× its 2019 level and US gas at 3.4×, but their month-to-month correlation was 0.16 (2010–2025). Global prices therefore stay in reporting.
- **Weather.** The design phase found NWS Point Forecast Matrices archived by Iowa State for 2005–2026 across 9 offices: what a trader actually saw, not what happened. Observed temperatures (ASOS) are reporting-only, because bots never see same-day actuals.

The final 25 inputs (`docs/features.md`):
- 7 price statistics per location-hour;
- location type and hub area;
- 7 weather-forecast features;
- wind and solar capacity;
- gas price, change and volatility;
- EPU;
- hour, weekday and holiday.

Each is tagged with its physical unit. The formula language refuses to add °F to $/MWh.

### 4.3 Capital, sizing and death (rounds 13–16, 19): the round with the most corrections
- **Career model.** The design phase proposed a five-layer career: margin, mandate, capital-flight hazard, CUSUM opportunity cost, peers.
  - Areeb chose **an individual trader** as the focus (round 13).
  - In round 19 he decided **"the default death is running out of money"**: the trader dies when it can't post MISO's collateral for even a 0.1 MW bid. The other layers became optional.
- **Starting capital $1.5M** (round 14). It rests on a full analysis (`docs/capital_sizing.md`):
  - **Sizing rule:** position_scale = min(1, 2 % × equity ÷ the trader's 1-in-100-day full-size loss).
  - **Full size** (39 MW × 24 h = 936 MWh/day) is reached at $1.39M.
  - **Tail headroom:** at $1.5M, 33.3 % against a worst 20-day loss of 24.6 %. Full size on 80.6 % of days.
  - **The worst real day,** Winter Storm Elliott (2022-12-23), cost an always-INC trader $492,173 at full size, 31.2 % of $1.5M.
- **Round 15: Areeb's review found real errors in the AI's analysis:**
  - **Wrong denominator.** A $0.59/MWh fixed-cost figure "doesn't reconcile" with full volume ($0.15). It had divided by cleared MWh with an *assumed* 25 % clearing share. Corrected: $0.146 at full volume, $0.203 at the measured 72.1 % clearing rate.
  - **Wrong claim about $1.5M.** The AI had said $1.5M was the lowest capital step passing all conditions. It wasn't: $1.05M passes the four stated conditions. $1.5M relies on a fifth, tail headroom, which was then made explicit. The AI corrected itself in plain words: "I was wrong to say $1.5M was the lowest step."
  - **Look-ahead in the sizing constant.** Areeb asked "is the scale a constant?" It was: a full-sample p99 loss, which would let a 2010 trader size on 2022's storms. It was replaced by a point-in-time estimate (trailing 365 days, newest usable day D−6, 90-day warm-up). The old constant was renamed `CALIBRATION_ONLY_…`, and a test keeps it out of simulation code.
- **MISO's own rule** (round 16, checked in the tariff). Attachment L v56.0.0 §III.B: net worth > $1M **or** assets > $5M is one of seven routes to eligibility, not a hard requirement. The AI's earlier word "requires" was corrected.
- **Collateral is not enough.** MISO collateral at full size is only $22,464, against a $492k worst day. So the simulator must mark equity daily, not only collateral.

### 4.4 What a trader is (rounds 9, 19, 20)
**Round 19: Areeb's question.** "What makes each trader an organism? Its own code, viewable with a button?"

The answer that was built:
- **Genome:** typed formula trees plus numeric genes, as canonical JSON.
- **Source code:** a standalone, standard-library Python file generated at birth. It parses back into the same genome, and the fast engine must give exactly the same bids (an equivalence test on many random days).
- **Life:** its account, bids, offspring and death.

**Round 20: alternatives reviewed with the literature** (`docs/design_rationale.md` A1):

| Option | Verdict |
|---|---|
| typed tree GP (Montana 1995) | **chosen**: valid programs by construction; prints as readable code |
| grammar-guided GP | same search; adopted as the *form* of the grammar file, for documentation |
| grammatical evolution | neighbouring genotypes aren't neighbouring programs (Rothlauf 2006) |
| linear GP, Cartesian GP, PushGP | hard to read |
| self-replicating machine code (Tierra, Avida) | built to study evolution, not find rules |
| neural networks | opaque; ~20 years of data invites overfitting (Rudin 2019) |
| language-model mutation (ELM, FunSearch) | **rejected**: the same hindsight leak as news-reading, needs the internet, and is not byte-reproducible |

The rejection of LLM-based code mutation is notable because the project was itself built with LLMs. Areeb accepted the argument that an LLM proposing trading rules for 2005–2026 knows how those years ended.

### 4.5 How evolution works (rounds 19–20; decided under delegation with literature)
- **Starting population.** PTC2 random trees (Luke 2000) plus ~10 % hand-written "founders", each with a stated reason. Every reported result also needs a **no-founder control** run, because "different optimization algorithms benefit very differently from seeding" (Friedrich & Wagner 2015).
- **Identity.** The AI found a flaw in its own round-19 proposal: an 8-hex-character id would give about **116 colliding pairs per million traders** (n²/2·2³²) and would merge identical-gene "twins". It was replaced by:
  - a run + birth-number id;
  - a SHA-256 genome id;
  - a **behaviour id**: a hash of the bids on a fixed window, used to skip neutral children and to count distinct behaviours as trials.
- **Variation.**
  - size-fair crossover (Langdon 2000), because plain subtree crossover is often no better than mutation (White & Poulding 2009);
  - iso+line-DD for numeric genes (Vassiliades & Mouret 2018);
  - a multi-armed bandit over operators with a 5 % floor (Cully 2021);
  - a hard size limit plus a parsimony penalty, the combination Luke & Panait (2006) found most effective against bloat.
- **Training window 1 → 5 years** (`design_rationale.md` C1). The standard error of an annualised Sharpe ratio is about 1/√years: ≈ 1.0 on one year, ≈ 0.45 on five. The MinBTL table allows about 3 independent trials at Sharpe 1 on one year, against about 45 on five. The 1-year choice had come from papers that re-fit a forecaster online, a different task.
- **Fair comparisons** (C2). When the window moves, every elite is re-evaluated before any child is compared with it. The original loop would have compared a child scored on one window with an elite scored on another.
- **Selection.** Rank-weighted parents, with selection pressure p = 0.5. Plain MAP-Elites gives an elite with ten times the profit no more offspring, which Areeb found unnatural (round 19, Q5).
- **Life mode.** A literal market-time ecology: traders live day by day through 2005–2025, reproduce at 2× capital and die when out of money. It was added as a realism check, because it allows only 4–10 generations in 20 years.

### 4.6 Data rights: a five-step negotiation (rounds 24–26, 32, 42)
This thread shows the AI holding a line on compliance, Areeb pushing on usability, and the two resolving it with a primary document.
1. **Round 24.** The AI proposed "build locally, never redistribute" until Areeb read MISO's terms.
2. **Round 25.** Areeb pasted the terms. They forbid redistribution *and* "any automated means … to access, monitor, or copy". The AI **stopped the running cleared-bids download immediately**, at 1,119 of ~1,300 days. It also listed what had already been fetched by script, and set out options A–D, including asking MISO for permission.
3. **Round 26.** Areeb decided: "Keep everything for private use, the fine print says that data is only restricted if you're using it for explicitly commercial purposes."
   - The AI recorded the decision but **noted that the pasted text contains no such commercial carve-out**, marked the source [verify], and kept new scripted downloads paused.
   - In round 27 it also traced a candidate "personal and non-commercial use" clause and found it belonged to an unrelated UK company also called Miso.
4. **Round 32.** Areeb: "non-commercial purposes is fine as long as credit is given." Recorded, with a credit line. Redistribution was still off.
5. **Rounds 41–42.** Areeb wanted a download that runs on real data with no steps.
   - The AI first built a **private data pack** that the app imports automatically, which is legal because it is the owner's own copy.
   - It then declined to publish the price table on Areeb's "it does allow it". It quoted the recorded clause back and asked for the source, noting that git history would make publication permanent.
   - Areeb produced **MISO's written reply (received 2026-11-06)**: "We confirm that you can use MISO public trading data in your programming project provided that explicit acknowledgement is made clear of the source and the further conditions of reproduction are elucidated to others."
   - The AI then bundled the data with a `NOTICE.md` that meets both conditions, switched on the project setting with the permission cited beside it, and kept the sealed year and the raw archive out.

### 4.7 The statistical bar, and Areeb's challenge to it (rounds 37–38, 2026-11-07)
- **The design.** The design called for a deployable bot to pass all of G1–G8. The **deflated Sharpe ratio** (G2) counts the *effective* number of trials, and the **probability of backtest overfitting** (G3) is computed across the archive.
- **First real run, R100** (6,000 traders). The top elites mostly gained on their unseen year, but every one failed G2: deflated Sharpe 0.08–0.13 against 442 effective trials. Decision: "do nothing".
- **Then R101** (30,000 traders). The same decision, with frosty-raven as the nearest candidate.
- **Areeb:** "this wasn't true in every other attempt at this project. It ruins the entire point of the project."
- **The AI's response:**
  - **What had changed.** Earlier versions, such as the one-page preview app, picked the best bot by unseen-year profit and doubled costs alone. The full gates add G2 and G3.
  - **The evidence.** frosty-raven made money on its unseen year, survived every storm and passes G2 over its whole 20-year history (0.98 ≥ 0.95). It fails G2 only on its last 5-year window, and fails G3.
  - **The proposal.** Always name the best evolved bot with a confidence label ("passes 6 of 7 gates; not yet statistically proven"), keep it downloadable and paper-tradeable, and reserve "deployable" for bots that pass everything. Spend the sealed year on it for clean evidence (Areeb's call; it can be done once per run). Keep G2 and G3 as the honest bar.
- **Areeb's follow-up questions:** "do bots evolve over the run" and "what is the standard starting code". These led to `docs/explanations/how_bots_evolve.md`, which traces frosty-raven's 2,035 ancestors (§8.3).

---

## 5. Research and verification practice

### 5.1 Primary sources over memory
- **MISO's rules** (`docs/market_rules.md`, round 18) were researched from **13 documents** from MISO, its Independent Market Monitor and FERC, including:
  - the tariff's Attachment L, v56.0.0 and v57.0.0;
  - Business Practices Manuals, read from copies filed with state commissions, because MISO's site refuses scripts;
  - the market monitor's annual reports;
  - the *Minimum Participation Requirements*.

  Resolved this way:
  - the bid deadline: **10:30 EPT since 2016-11-05**, 11:00 EST before;
  - preliminary RT prices are not archived (probed: only the last ~3 days exist);
  - the fee and RSG mechanics and their netting, with three RSG eras;
  - the collateral formula and the $12/MWh MPD floor;
  - the minimum capitalisation: $500k tangible net worth for non-FTR participants.
- **Round 27: every [verify] marker checked.** 112 markers were grouped (`docs/verify_register.md`, generated by `tools/list_verify_markers.py`, with a test that fails when it goes stale). Library licences, literature, ORFE facts and most data details were resolved against primary sources, each document recorded with its SHA-256.
- **Corrections found in round 27:**
  - **Luke & Spector 1997** "was marred by statistical flaws" in the authors' own words; the 1998 revision is cited instead.
  - **"Angeline 1997, *Subtree crossover: building block engine or macromutation?*"** has no Crossref record; the same author's verifiable paper is cited.
  - **GPR does archive daily vintages,** contrary to the briefing. **EPU revises 30 days back and keeps none**, so the EPU history holds revised values; the hindsight check covers that.
  - **Battery round-trip efficiency** is 82 % (EIA's measured 2019 fleet average), not the assumed 85 %.
  - **The 44 / 24 / 15 % day-trader survival** (Barber et al.) covers *all* traders with ≥ 10 days, not only losers.
  - **Bhattacharyya et al. 2002** claims "more robust performance", not better out-of-sample profit.
- **A method that couldn't be reproduced, reported as such.** MISO's published MPD (margin price difference) could not be reproduced from public data. The tariff's wording gives $4.87 for 2021 against MISO's $4.89, but $18.54 for 2006 against $13.33, so the 2021 match is a coincidence. The MPD stays at the $12 floor, labelled "estimate".

### 5.2 Reproducing the design phase's numbers exactly
The design phase's working files didn't survive the move from Claude Science. In round 22 Areeb told the AI to rebuild independently. The capital slice was rebuilt from `capital_sizing.md` alone, and **133 tests** check it against every recorded number:
- `trailing_p99_daily_loss.csv`: every one of **2,456 days** identical to $1;
- the breach rate by year: identical day counts and rates;
- `hub_price_stats.csv`: all **176 values** (rebuilt from the round-20 archive);
- the 12 full-size benchmark numbers, to the dollar. For example, always-INC's 1-in-100-day loss is $27,897 and its worst day $492,173 on 2022-12-23.

So the raw archive downloaded in round 20 is shown to be the same data as the design phase's sample, and the sizing rules are pinned down independently.

### 5.3 Literature
- **Round 20:** 77 references were checked by script against Crossref and arXiv: 66 verified, 2 partial and 9 not found. The 9 were cited with [verify] until round 27 found a primary record for them, such as a conference bibliography entry or the paper itself.
- **Abstracts** are stored in `data/references_checked.json`, and the content claims in `design_rationale.md` are marked "(abstract)", "(paper)" or "(memory) [verify]".
- **DPDS** (O2's online bidder, Baltaoglu, Tong & Zhao, arXiv 1802.03010) was implemented after reading the paper, not from memory. The briefing required this, and the deviations are stated in the code: a grid of α = min(t − 1, 50) instead of t − 1, and one side per hub-hour.

### 5.4 Data quirks found and fixed (obs.)
- **Three MISO file eras.**
  - 2005 files have no `Value` column and space-padded names.
  - February 2015 is split across two formats.
  - The header row must be searched for, not assumed.
- **Two day-ahead files claim 2015-02-19.** The ex-post file has hub averages of $29–33 while real-time was $71–117, so it was rejected. The rule chosen: `da_lmp` before MISO's Extended LMP went live on 2015-03-01, ex-post from then on, because virtuals settle at the DA ex-post LMP.
- **INDIANA.HUB is not a renamed CINERGY.HUB.** Over 7,344 overlapping hours their prices differ: DA median |difference| $0.23, maximum $17.74. They are different node sets and are treated as different hubs.
- **The NWS renumbered two forecast zones:** New Orleans in 2022 and Beaumont in 2023. The first build covered only 83–88 % of days for two hubs. After the fix, every hub has a forecast on 99.6–99.97 % of days, and no stored forecast is dated after its decision time.
- **EIA-860M corrections** were measured across nine yearly vintages: wind differs by at most 1.2 % and solar by at most 4.4 %. So the capacity inputs are within about 1–2 % of what a trader knew at the time.

---

## 6. The system

### 6.1 Architecture
```
data (MISO archive, NWS, EIA, EPU, FRED, GPR)                 src/evobots/data/
  └─ point-in-time store; visible() is the only data access      data/visible.py, data/holdout.py
features: 25 unit-tagged inputs, at 3 granularities            src/evobots/features/
simulator: clearing, fees with netting, collateral, sizing,    src/evobots/simulate/
           credit limit, death; Numba engine + Python reference
traders: typed grammar, genome, codegen (and back), founders,  src/evobots/bots/
         PTC2, variation operators, bandit
career: out-of-money death; optional floor, loss limit,        src/evobots/career/
        quit hazard, CUSUM; survival analysis, optimal stopping
search: MAP-Elites with rolling windows, lineage store,        src/evobots/qd/
        checkpoints, byte-identical resume, Life mode
assessment: gates G1–G8, report card, sealed final test,      src/evobots/assess/
            Reality Check/SPA/Romano–Wolf/MCS, scale-up
ORFE modules O0–O9 and the leaderboard                         src/evobots/orfe/
deployment: export-bot, paper trading, data vintages           src/evobots/deploy/
service.py (the only bridge) → app/ (FastAPI + Jinja2)        src/evobots/service.py, app/
website: the same Python in the browser (Pyodide)              src/evobots/web.py, tools/build_website.py
```

### 6.2 Design rules enforced by tests
- **No look-ahead.**
  - The test alters all data on or after a decision time, and no feature at that time may change.
  - A trader decides at 10:30 EPT on D−1 and sees DA through D−1 and final RT through D−6.
  - Each series has a documented publication lag, decided in round 28 (D-92): T-bill, EPU and GPR are usable 2 days after the observation, gas and oil 1 business day.
- **The sealed year.** Only `assess/final_test.py` may import the hold-out reader or name its folder, and a test scans the code for any other access. Every opening is logged before the data is read, and it happens once per run.
- **Determinism.**
  - A resumed run is byte-identical to an uninterrupted one.
  - One or two workers give the same run.
  - Any trader regenerates exactly from its parents, operator and seed.
- **Equivalence.** On many random days, a trader's generated Python file bids exactly what the vectorised engine bids: side, limit, MW, and MW after a random position scale.
- **Fast = reference.** The Numba settlement kernel agrees with a plain-Python reference on random inputs.
- **Offline.**
  - The whole suite runs with the network blocked (pytest-socket).
  - Browser tests block non-local requests and fail on any console error.
  - No CDN scripts or web fonts.
- **Separation.** The app imports only `evobots.service`, and nothing outside the app imports the app. The browser never computes a result: a test rejects arithmetic in the page script.
- **Naming.** Full words with units in names (`_usd`, `_mw`, `_fraction`; never percent in code), enforced by ruff and `tests/test_naming.py`.
- **Documentation.**
  - Every round doc is in the change ledger (a test checks).
  - Doctests run in modules and in Markdown.
  - Internal links are checked.

### 6.3 The market simulator (M3, `docs/maths.md` §4)
- **Clearing.** A bid clears if DA meets its limit. P&L = q × side × (RT − DA) − fees.
- **Fees.** Administration fees and DA RSG are charged on the net position per node-hour. RT RSG is charged on net virtual supply summed over nodes per hour, by era. All rates are labelled estimates until MISO's Rates Factors workbook arrives.
- **Sizing.** The trader's *own* full-size P&L feeds a two-sided trailing 99th-percentile loss over the last 365 observed days, newest D−6.
- **Limits.**
  - The daily cap and MISO's Virtual MWh Limit (credit share × equity ÷ (MPD × 2 days)) cut bids proportionally rather than refusing them.
  - Bids are rounded to MISO's 0.1 MW step.
  - Death comes when equity can't post collateral for the smallest bid.
- **Optional price impact** (β·q² per hub-hour) for the O9 sensitivity run.

### 6.4 The search (M6, `docs/qd_explained.md`)
- **The map.** 10 × 8 cells: net direction from all-INC to all-DEC, and selectivity from 0.1 % to 100 % of location-hours (log scale).
- **The windows.** Rolling 5-year windows stepped by a year. Elites are re-evaluated whenever the window moves, and each elite is also scored on the next unseen year.
- **Quick gates** (G1, G2, G4, G6) after every checkpoint. `current_bot.json` holds the best passing bot or "do nothing", always naming the nearest candidate and the gate it failed.
- **Lineage.** Every birth record goes to SQLite: parents, operator, seed, window, fitness, niche, death. Genomes are stored for archive members and all their ancestors; everything else is regenerated on demand.
- **Location stages** (M8):
  - **Stage A:** the trading hubs, 4–8 by year.
  - **Stage D:** yearly correlation-cluster representatives. Spearman correlation and average linkage, cut at 1 − ρ ≤ 0.25, give 7–85 groups a year and 287 distinct representatives over 2006–2025.
  - **Stage C:** every location, held as yearly memory-mapped arrays (3.8 GB). Read back at the hubs, it equals Stage A on every one of 1,043,832 hub-hours.

---

## 7. The ORFE content: methods map

Every module states its model in `docs/maths.md` §7 (variables, objective, constraints, information set) with a worked example, the function and the test. Every module uses point-in-time data and open-source solvers (HiGHS via SciPy), and settles through the same simulator.

| Area | Module (file) | Method |
|---|---|---|
| **Optimisation (LP/MILP/QP, duality)** | O0 `orfe/dc_opf.py` | DC optimal power flow on a 3-bus network: LMPs as duals of the power-balance constraints, congestion as the dual of the line limit; duals checked against a hand derivation |
| | O2 `orfe/optimizer.py` | sample-average-approximation **mean-CVaR LP** (Rockafellar & Uryasev 2000) for daily bids, with bid curves; perfect-foresight bound; **DPDS** dynamic program (Baltaoglu, Tong & Zhao) |
| | O3 `orfe/portfolio.py` | mean-CVaR LP, mean-variance QP, growth-optimal (Kelly) and fractional Kelly, risk parity over evolved elites; walk-forward |
| | O4 `orfe/battery.py` | battery schedule LP; MILP with binaries against simultaneous charge and discharge; end-of-day energy settlement |
| **Stochastic processes and probability** | O1 `orfe/scenarios.py` | stationary block bootstrap; two-state **HMM with Student-t emissions fitted by EM**; Ornstein–Uhlenbeck price levels with compound-Poisson jumps; analogue-day scenarios |
| | O6 `career/` | logistic monthly **quit hazard fitted by the simulated method of moments**; Page's **CUSUM** with average run length by simulation; Bayesian **optimal stopping** by dynamic programming; **Kaplan–Meier** and Cox survival |
| **Sequential decisions under uncertainty** | O4 | Powell's policy classes: rolling intrinsic, **stochastic dynamic programming** over a state-of-charge grid, tuned and evolved threshold policies |
| **Statistics and inference** | O7 `assess/inference.py`, `assess/statistics.py` | **deflated Sharpe ratio** and **MinBTL** (Bailey & López de Prado); **effective number of trials** by participation ratio; **stationary bootstrap** with the Politis–White block length; **PBO by CSCV**; **White's Reality Check**, **Hansen's SPA**, **Romano–Wolf** step-down, **model confidence set**; minimum detectable Sharpe ratio |
| | O1 | proper scoring rules: **CRPS**, **pinball loss** |
| | O9 `orfe/price_impact.py` | fixed-effects regression of the spread on net cleared virtual MW, **day-clustered standard errors**, bootstrap over days; stated endogeneity and selection caveats |
| **Financial mathematics and risk** | O5 `orfe/risk.py` | VaR/ES by empirical quantile, **EVT peaks-over-threshold** (generalised Pareto), **GARCH(1,1)-filtered historical simulation**, Cornish–Fisher; **Kupiec**, **Christoffersen** and **Acerbi–Székely** backtests |
| | simulator, `sizing.py` | point-in-time tail-loss position sizing; collateral and credit limits from MISO's tariff; log-utility fitness F = E[ln(W_T/W_0)] − r_f·T − μ·size (excess growth is zero at 2× Kelly) |
| **Computation, algorithms, simulation optimisation** | O8 `orfe/search_or.py` | **successive halving**; **OCBA** (Chen, Lin, Yücesan & Chick 2000); own **NSGA-II** vs MAP-Elites by Monte Carlo **hypervolume**; own **CMA-ES** |
| | `qd/`, `bots/` | MAP-Elites; strongly typed GP; PTC2; size-fair crossover; iso+line-DD; adaptive operator bandit |
| **Unsupervised learning on market data** | `data/clusters.py` | Spearman correlation, **average-linkage hierarchical clustering** of 2,600 locations into yearly representatives, with point-in-time windows |

---

## 8. Results (obs.)

### 8.1 Calibration and data
- **Design phase reproduced exactly** (§5.2): 176/176 hub statistics, 2,456/2,456 trailing tail-loss values, every benchmark number.
- **Planted-signal test** (M4). On a synthetic market with a planted rule (DEC on hot afternoons), the search found "afternoons × cooling degree-days": recall 100 % and precision 19 % against a 2.5 % base rate. The archive also held a precise variant (precision 100 %, recall 43 %). On pure noise the same search says "do nothing".
- **Quit-hazard fit** (M5, real data). 186 losing random traders give 44.3 / 23.9 / 14.8 % survival at 1 / 2 / 3 years against the target 44 / 24 / 15 %. One coefficient (cumulative P&L) ends at its bound of zero, and that is reported, not hidden.

### 8.2 Evolution runs

| Run | Locations | Traders | Windows | Outcome |
|---|---|---|---|---|
| R100 | 8 hubs | 6,000 | 15 | 79 elites, lineage depth 57; top elites gain on the unseen year; all fail G2 (deflated Sharpe 0.08–0.13 vs 442 effective trials) |
| **R101** | 8 hubs | **30,000** | 15 | 80 elites; lineages to generation **177**; best candidate frosty-raven (below) |
| R104 | ≈ 290 cluster representatives (Stage D, from 2013) | 2,000 | 7 | 35 min on 2 workers; best candidate R104-1929, deflated Sharpe 0.11 vs 205 effective trials |
| R105 | 8 hubs (Stage A comparison, same seed and budget) | 2,000 | 7 | 1½ min on 1 worker; deflated Sharpe 0.01 vs 204 |

**Cost per evaluation:** about 0.03 s per trader per 5-year window on the hubs, against 1.3 s on Stage D's 288 columns. **Operators used in R101:**

| Operator | Children |
|---|---|
| small constant step | 8,390 |
| medium constant step | 7,250 |
| crossover | 3,762 |
| large constant step | 3,467 |
| point | 2,445 |
| subtree | 2,436 |
| hoist | 2,180 |

**Evidence the population evolves:** the mean fitness of traders entering the map rose from −0.12 in the first tenth of R101 to +0.19 by mid-run. After that it fluctuates, because each window shift changes the scale of fitness.

### 8.3 The best evolved trader: frosty-raven (R101-29627)
- **Its rule**, as generated, 11 nodes:
  ```
  score: −0.08 × (yesterday's DA price + 0.41 $/MWh per index point × EPU)
  side:  INC when score < −9.41, i.e. yesterday's DA + 0.41 × EPU > ≈ $117/MWh
  price: limit = yesterday's DA ∓ $93.9;   size: 99 % of each hub's MW cap
  risk:  at most 84 % of the daily footprint; pause 1 day after a day losing 0.6 %
  ```
  In words: **sell day-ahead power after expensive days in uncertain times**, betting that the day-ahead premium is then largest.
- **Its ancestry.** Generation 173, with 2,035 ancestors going back to 16 random starting traders and one hand-written founder, *premium_follow* ("bet that the last 28 days' DA premium continues"). On its direct line from that founder, 76 steps:

  | Step | Count |
  |---|---|
  | small constant | 40 |
  | medium constant | 19 |
  | crossover | 8 |
  | large constant | 4 |
  | subtree | 2 |
  | hoist | 1 |
  | point | 1 |

  Evolution swapped the spread input for yesterday's price, brought in EPU through crossover, and spent most steps tuning constants (`docs/explanations/how_bots_evolve.md`).
- **Report card** (`docs/data/report_R101-29627.json`):

  | Gate | Result |
  |---|---|
  | G1 survival | **pass**: 100 % of 1,000 stationary-bootstrap paths stay within a 50 % loss |
  | G2 skill vs trials | **pass over 2005–2025** (deflated Sharpe 0.98 vs 1,024 effective trials; annual Sharpe 1.28 needs 6.4 years, 19.7 available); **fail** on its last 5-year training window (0.28) |
  | G3 overfitting | **fail**: probability of backtest overfitting 0.76 across the 80 elites |
  | G4 doubled costs | **pass**: +0.039 on the unseen year, +0.678 over the whole period |
  | G5 scale-up | **pass** at the MW cap |
  | G6 unseen year | **pass**: +0.050 log growth (own risk rules), drawdown 3 % |
  | G7 shock periods | **pass**: Uri +5.3 %, 2022 gas spike +7.5 %, Elliott −0.5 %, COVID +1.1 % |
  | G8 sealed year | **not run** (Areeb's decision; once per run) |

- **Hindsight check: flagged.** Without EPU it doesn't trade. EPU's history is revised data, so part of its edge may come from revisions.
- **Two figures for the same year.** Under the common leaderboard protocol (one shared account rule, no trader-specific pause rule or daily cap), the unseen-year log growth is **+0.084**. Its own evolved pause rule (sit out a day after losing 0.6 %) reduces that to +0.050.
- **Paper trading** on new data (2026-09-22 →; the sealed year is never read): **+$58,558** on $1.5M over 28 settled days, position scale 0.68, and 173 bids listed for 2026-10-25. One month of one candidate is not evidence of skill, and the report says so.
- **Price impact** (O9 sensitivity): at the upper end of the impact estimate's 90 % interval, impact costs it 0.0014 of log growth.

### 8.4 Scaling up: G5 at every location
- **R104's best candidate** (R104-1929, "silent-marmot") trades weekdays: DEC where the 7-day average spread is above $15.2, INC where it is below −$10.3.
- **Re-scored on all 2,642 locations** over its unseen year (2023-12-31 → 2024-12-29), it made **+0.191** log growth, trading at 2,531 of them, against +0.206 on its own 263. It stayed alive with a 2 % drawdown, so **G5 passes**.
- **It still fails G2** (0.05) **and G3** (0.74).
- **Memory.** Scoring every location for one year peaks at 9.4 GB. The first attempt, which held the run's evaluator alongside in float64, ran out of memory. The fix was float32 prices, and scoring every location before the run is loaded.

### 8.5 The methods leaderboard (`docs/data/orfe/leaderboard.json`; unseen year 2024-03-28 → 2025-03-27)

| Strategy | Class | Trials | Log growth | Deflated Sharpe |
|---|---|---|---|---|
| perfect foresight (a bound, not a strategy) | bound | 1 | +1.101 | – |
| **evolved elite R101-29627** | evolved | 27,167 | **+0.084** | 0.00 |
| DPDS ρ = 0.002 | online | 2 | +0.057 | 0.98 |
| persistence | baseline | 1 | +0.049 | 0.79 |
| always INC | baseline | 1 | +0.037 | 0.66 |
| DPDS ρ = 0 | online | 2 | +0.011 | 0.47 |
| mean-CVaR LP λ = 0 | optimisation | 2 | +0.009 | 0.37 |
| 1 MW INC at one hub | baseline | 1 | +0.003 | 0.84 |
| do nothing | baseline | 1 | 0.000 | – |
| mean-CVaR LP λ = 1 | optimisation | 2 | −0.054 | 0.02 |
| always DEC | baseline | 1 | −0.124 | 0.10 |

- **Evolution won on growth.** The evolved trader beat the formal optimiser, the published online algorithm and every baseline.
- **But not on luck-adjusted skill.** Because 27,167 traders were tried, its deflated Sharpe is 0. DPDS, tried in two settings, scores 0.98.
- **One year can't separate them.** The model confidence set (α = 0.10) keeps every strategy.
- **Detection limit** (`docs/maths.md` §6.5). Even 20.5 years of history can only reliably detect an annual Sharpe ratio above about **0.55** with a single trial, and the bar rises with every trial.

### 8.6 Other ORFE results
- **Scenarios** (O1; 189 test days, 2022-02 → 2025-09):

  | Generator | CRPS | Pinball | Excess kurtosis | Cross-hub correlation |
  |---|---|---|---|---|
  | analogue days | **4.38** | **2.03** | 297 | 0.65 |
  | regime HMM (t emissions) | 4.67 | 2.19 | 2,122 | 0.02 |
  | block bootstrap | 4.78 | 2.20 | 226 | 0.54 |
  | real data | – | – | 296 | 0.63 |

  Analogue days forecast best and reproduce the tails. The HMM's t tails are far too heavy, and its pattern sampling loses cross-hub correlation.
- **Portfolio of elites** (O3; monthly re-weighting over 80 elites, 2015-03 → 2025-03):

  | Model | Log growth | Worst day |
  |---|---|---|
  | best single elite | +0.590 | −14.0 % |
  | mean-variance (γ = 10) | +0.568 | −15.8 % |
  | half Kelly | +0.301 | −7.0 % |
  | equal weight | +0.289 | −3.9 % |
  | risk parity | +0.184 | −3.8 % |
  | mean-CVaR | +0.114 | −4.7 % |

  Diversifying halves growth and cuts the worst day by three quarters. The caveat is stated: out-of-sample for the weights only, because the elites were evolved through those years.
- **Battery** (O4; 5 MW / 20 MWh at ILLINOIS.HUB, 82 % round trip, $2/MWh wear, 3,858 days), as a share of the perfect-foresight revenue:

  | Policy | Share |
  |---|---|
  | rolling intrinsic | **0.75** |
  | stochastic DP | 0.26 |
  | tuned threshold | 0.12 |
  | evolved threshold | 0.11 |

  The threshold policies lose money in 2021–22. A bug found on the way: policies at first *beat* the perfect-foresight bound, because energy left in the battery at the end of the day was not settled. Fixing the revenue function, the LP and the DP's terminal value restored the bound.
- **Risk** (O5; always-INC at full size, 99 % one-day VaR):
  - **2015–18:** the empirical and EVT estimators pass Kupiec.
  - **2019–21:** EVT passes every test.
  - **2022–25:** every estimator fails, because breaches cluster (Christoffersen independence p < 0.01).
  - **Expected shortfall** (the one-sided Acerbi–Székely test, its direction corrected in round 43): the empirical estimator's tail is already too light in 2019–21 (p 0.04), and GARCH-filtered HS under-forecasts the tail in every period.
  - **Cornish–Fisher** breaks down at the data's excess kurtosis.

  This supports the design's choice to size from a tail estimate, and shows why that estimate alone is not enough in crisis years.
- **Search as OR** (O8; 1,500 evaluations each):
  - **Hypervolume:** NSGA-II 0.259 against MAP-Elites 0.245.
  - **Best unseen-year fitness:** MAP-Elites +0.004 against NSGA-II −0.021. A wider Pareto front didn't give a better deployable trader.
  - **Successive halving** cost 224 trader-years against 320 for scoring everyone fully, and kept the full ranking's top three.
  - **OCBA** put 56 of 60 re-evaluations on the best elite and its closest rival.
- **Price impact** (O9; 12,085 observable hub-hours, 2023–2025):
  - **The estimate:** β = −0.0008 $/MWh per MW of net virtual position; clustered SE 0.0042; 90 % bootstrap interval [−0.008, +0.006].
  - **What it means:** no detectable impact. The implied move from our 5 MW cap is under one cent.
  - **Stated caveats:** endogeneity, so the result is associational only, and selection into observable hours. Candidate instruments are listed, but none is used.

---

## 9. The finished product

- **Download and run.**
  - Unzip and double-click `Start evobots (Windows).bat` (or the macOS/Linux script). It installs `uv` and the packages once, installs the bundled MISO data on first start, and opens the app in the browser.
  - Everything then runs offline.
  - An optional single-file engine (`.pyz`, 115 MB, built with shiv) was checked outside the repository.
- **The app** (localhost, FastAPI + Jinja2, one stylesheet, no build step). It has 20+ pages, among them:
  - Home: data status, sealed-year status, runs, the deployable bot;
  - Capital: sliders computed in Python;
  - Evolution: start, stop and resume; the map; operator success rates; lineage;
  - Traders: search with pagination;
  - Trader: rules in plain English, the generated code, life, "What did it see?" on any day, family tree, Refine, Final test, Download;
  - Career, Life, Data, Simulator;
  - Report: the gates and a self-contained HTML export;
  - Paper trading: ledger and next-day bids;
  - one page per ORFE module, Docs and Gallery.

  Every metric has a one-line plain-English description, and every result page opens with a deterministic "What happened" paragraph written by Python.
- **Command line:**
  - `evobots run` and `resume`: checkpointed, byte-identical, `--stage A|D`;
  - `refine`: lineage and trial counts carry over;
  - `report`;
  - `final-test`: once per run, logged;
  - `export-bot`: one standard-library file after the 200-day equivalence check;
  - `paper`;
  - `life`;
  - `data build --stage A|C|D` and `data pack`.
- **The website** (GitHub Pages). The same page runs evobots' Python in the visitor's browser through Pyodide, on real MISO hub prices (about 35 MB on a first visit), with MISO credited and the reproduction conditions linked. A browser test serves it with the internet blocked, loads the data and runs a 100-trader search.
- **Release engineering.**
  - Pull requests from `development` to `main`; the Pages workflow publishes from `main`.
  - Before going public, the full git history was scanned: no email address, no local config, no sealed-year file, no raw MISO archive, and no keys.
  - A Windows start-script bug was found by Areeb and fixed. A `)` inside an `if ( … )` block ended the block early, so the window closed on first run. A regression test now checks the script's line endings and parentheses.

---

## 10. Limitations and open items (stated in the project's own docs)
- **Fees and uplift are estimates** until MISO's *Market Settlements Rates Factors* workbook is supplied; Areeb is to download it by hand.
- **The MPD is the $12 floor,** because MISO's published values can't be reproduced from public data.
- **EPU and the gas series** are today's revised histories, not vintages. `evobots paper --fetch` archives daily vintages from now on.
- **The sealed year has not been opened.** It is the clean test of frosty-raven or any later candidate.
- **One seed per run.** Search variance across seeds has not been measured.
- **The portfolio and rolling-year results** are out-of-sample for the weights, not for the traders.
- **The hub attribution of cleared bids** covers only observable hub-hours (25–48 %).
- **Seven planned figures are not drawn yet**, for example battery state of charge on a storm day and the Kaplan–Meier curves. The Career and Evolution pages draw some of them live.
- **No PDF of the report:** no offline LaTeX toolchain was available.

---

## 11. A map for the reviewer

### 11.1 Evidence of ORFE proficiency

| ORFE competence | Where to look | Strongest single piece of evidence |
|---|---|---|
| Formulating optimisation models | `docs/maths.md` §2, §7; `orfe/optimizer.py`, `battery.py`, `dc_opf.py` | LMPs derived as duals of a DC-OPF LP and checked by hand; the CVaR LP checked against brute force |
| Stochastic modelling | `orfe/scenarios.py`; O1 validation table | the regime model shown to be wrong on tails (kurtosis 2,122 vs 296), stated rather than hidden |
| Sequential decisions | `orfe/battery.py`, `career/stopping.py` | the DP matches brute force on a tiny grid; the perfect-foresight bound bug found and fixed |
| Risk measurement | `orfe/risk.py`, `capital_sizing.md` | crisis-period backtest failure of every VaR estimator, diagnosed as clustering |
| Statistical inference and multiple testing | `assess/statistics.py`, `inference.py`, `docs/report_card.md` | the system refuses its own most profitable result on deflated-Sharpe and PBO grounds |
| Financial engineering of a real market | `market_rules.md`, `simulate/` | fees with MISO's netting, collateral from the tariff, the minimum bid step, the bid deadline by era |
| Simulation optimisation | `orfe/search_or.py` | OCBA, successive halving and NSGA-II vs MAP-Elites at equal budget, with hypervolume |
| Empirical econometrics | `orfe/price_impact.py`, `docs/explanations/price_impact.md` | clustered SEs, bootstrap, explicit identification caveats |
| Data engineering under point-in-time constraints | `data/`, `features/`, look-ahead test | publication lags per series; sealed year enforced in code |

### 11.2 Evidence of proficiency with AI systems

| Skill | Evidence |
|---|---|
| **Specifying work for an AI** | a 20-section, 1,500-line briefing with decided points, open questions, data sources with URLs and quirks, a "Do not" list, check-in points and a milestone plan; still the project's spec |
| **Choosing the right tool for each phase** | Claude Science for exploration and analysis; Claude chat for the handoff plan; Claude Code for long, autonomous, test-driven building in cloud containers with checkpointed resume |
| **Making the AI show its uncertainty** | (obs.)/[verify] provenance on every fact; 112 markers tracked by a generated register with a staleness test |
| **Catching AI errors** | fabricated citations caught by a fresh-context reviewer; round-15 corrections ($0.59/MWh, "lowest step", the look-ahead constant); a "requires" vs "one route" misreading of the tariff |
| **Letting the AI catch his errors** | the commercial-only reading of MISO's terms flagged as unsupported (round 26), resolved later by obtaining written permission |
| **Controlled delegation** | "NOW is the time to fix any of the previous decisions": the AI revised about six earlier decisions and settled nine open choices, each argued from the literature in `design_rationale.md` and kept reversible |
| **Requiring proof, not assertions** | the rebuilt capital slice proven by 133 tests against the design phase's numbers; every claim in the ORFE report linked to a script |
| **Steering towards the product goal** | "your goal was to make an app that someone could download and use intuitively"; "it ruins the entire point": both turned into shipped changes (automatic data install, real-data website, best-bot framing) |
| **Handling compliance with an AI** | the AI stopped scripted downloads the moment the terms were read; Areeb obtained MISO's permission; the AI turned it into a compliant release |

### 11.3 Self-identified errors and how they were caught (a sample)

| Error | Who caught it | How |
|---|---|---|
| Fabricated or unsupported citations (design phase) | a fresh-context AI reviewer | cross-checking the search log |
| $0.59/MWh fixed cost per MWh | Areeb | "doesn't reconcile with full volume" |
| "$1.5M is the lowest step" | Areeb | asked for both interpretations |
| Full-sample tail constant in sizing (look-ahead) | Areeb | "is the scale a constant?" |
| 8-hex ids would collide (~116 pairs per million) | the AI, reviewing its own proposal | birthday arithmetic |
| 14 wrong round attributions in a reconstructed history | the AI | when the real decisions log arrived |
| Founders "always INC/DEC" never bid | the AI | first run on real data |
| G2 deflated a genuine planted edge to nothing | the AI | the demo market; switched to the null variance 1/(T−1) |
| Battery policies beating perfect foresight | the AI | the bound test; end-of-day energy settlement added |
| Round-39 doc errors (battery size, a Kupiec claim, β's units) | the AI | re-checking prose against the JSON outputs |
| A test that started a 999,999-trader search | the AI | noticed the runs, killed and deleted them, split the endpoint |
| Paper trading sized at full scale after the sealed gap | the AI | the first P&L was $0, then traced to unobserved days counted as zero-loss days |
| Windows start script closing at once | Areeb | ran it; fixed with a regression test |
| Out of memory scoring every location | the AI | restructured to float32 and sequential loading |

---

## 12. Appendices

### 12.1 Where things are
- **The specification:** `docs/design_spec.md`, the handoff briefing with all round notes.
- **Decisions:**
  - `docs/decisions_log.md`: rounds 1–42, with who decided;
  - `docs/design_rationale.md`: literature, options, pros and cons;
  - `docs/rounds/`: one document per round, 17–42;
  - `docs/change_ledger.md`: one row per commit.
- **Mathematics:** `docs/maths.md`. Every formula has a worked example, its function and its test; the worked examples run as doctests.
- **ORFE write-up:** `docs/orfe_report/report.md` and `summary.md`, with figures from `tools/build_orfe_figures.py`.
- **How the bots evolve:** `docs/explanations/how_bots_evolve.md`.
- **Data provenance:**
  - `docs/data_sources.md`: every source, its terms, and MISO's permission;
  - `data/manifest.toml`: URL, SHA-256, size and date for every file;
  - `data/bundled/NOTICE.md`.
- **Reproduce the results:**
  - `evobots data build --stage A`;
  - `evobots run --evaluations 30000`;
  - `evobots report runs/R<n>`;
  - `tools/build_orfe_results.py --sections …`.

### 12.2 Key terms
- **DA / RT:** day-ahead and real-time markets.
- **LMP:** the locational marginal price, $/MWh.
- **INC / DEC:** virtual supply and virtual demand.
- **Spread:** DA − RT.
- **RSG:** Revenue Sufficiency Guarantee, an uplift charged partly to virtual bids.
- **MPD:** MISO's collateral price difference.
- **MAP-Elites:** quality-diversity search that keeps the best solution in each behaviour cell.
- **Deflated Sharpe ratio:** the probability that a Sharpe ratio exceeds what the best of N luck-only trials would show.
- **PBO:** the probability that the in-sample best is below the out-of-sample median.
- **Sealed hold-out:** the 12 months scored once per run.
- **Effective trials:** the number of independent bets among all traders tried, estimated from their correlations.

### 12.3 Acknowledgements
- **Price data:** Midcontinent Independent System Operator, Inc. (MISO), public market reports, misoenergy.org, reproduced with MISO's written permission for this project (2026-11-06). The conditions of reproduction are in `data/bundled/NOTICE.md`.
- **Weather:** derived from National Weather Service forecasts, archived by the Iowa Environmental Mesonet, Iowa State University.
- **Gas and the generator fleet:** U.S. Energy Information Administration.
- **Policy uncertainty (EPU):** Baker, Bloom & Davis, CC BY 4.0.
- **Geopolitical risk (GPR):** Caldara & Iacoviello (2022), *American Economic Review* 112(4).
- **Risk-free rate:** Board of Governors of the Federal Reserve System, 3-Month Treasury Bill rate (DTB3), retrieved from FRED.
