# Margin dampeners (P9): the EU's anti-procyclicality tools applied to MISO's collateral

**Status:** built in round 45 (2026-12-22) as a module of the policy track ([policy_track_proposal.md](../policy_track_proposal.md) §4, P9).
- **Reproduce:** `uv run evobots policy margin` (about 40 seconds on the hub data). It writes [data/policy/margin.json](../data/policy/margin.json), which the app shows under **Policy → Margin dampeners**.
- **Code:** `src/evobots/policy/margin_dampeners.py`. **Formulas:** [maths.md §10](../maths.md#10-margin-dampeners-p9). **Tests:** `tests/test_margin_dampeners.py`.

---

## 1. The question

The credit laboratory (P2, [credit_laboratory.md](credit_laboratory.md)) found that a risk-based MPD meets the 99 % coverage standard but can multiply what a trader must post within a month, usually just after losses. That is procyclicality:
- **The mechanism:** margin rises when traders can least afford it. That feeds the margin spirals of Brunnermeier & Pedersen.
- **The precedent:** in 2022, collateral at Nasdaq Clearing's Nordic power market rose from about SEK 25 billion to 180 billion, and Sweden and Finland offered state guarantees to utilities.

EU law requires clearing houses to use at least one of three tools against it (Commission Delegated Regulation (EU) No 153/2013, Article 28(1)):
- **(a) a margin buffer** of at least 25 %, which can be drawn down when margins rise;
- **(b) at least 25 % weight** on stressed observations;
- **(c) a floor** at the margin a ten-year lookback gives.

**The question:** do these tools keep the coverage and remove the spikes in MISO's virtual market?

---

## 2. Design

- **The base model** is P2's risk-based MPD, updated daily. It is the 99th-percentile 2-day loss per MWh of the riskiest single-hub, single-direction position over the trailing 365 visible days (to D − 6), never below $12.
- **The tools,** applied to it ([maths.md §10](../maths.md#10-margin-dampeners-p9)):
  - **(a) buffer:** the charged MPD is max(base, min(1.25 × base, yesterday's × g)). The buffer absorbs a rise until it is used up, then refills over about 30 days. The refill rate is an assumption; the regulation leaves it to the clearing house.
  - **(b) stressed weighting:** 0.75 × base + 0.25 × the highest base so far, standing in for a quarter weight on the worst year visible on that day.
  - **(c) ten-year floor:** max(base, the same quantile over ten years of visible days).
  - **(a) + (c):** the buffer on top of the floor.
- **The comparison rules:**
  - today's $12 floor;
  - P2's yearly reset with one year of memory, the tariff's cadence;
  - a fixed $48 floor. P2 found it the best fixed floor, but chose it with hindsight of all twenty years;
  - its point-in-time counterpart, the **ten-year 99 % reset each May 1**: the same quantile over the previous ten years, set once a year.
- **Measures** (Murphy, Vasios & Vause, Bank of England Financial Stability Paper 29, 2014):
  - **peak-to-trough ratio** of the MPD;
  - **largest n-day rise,** n = 1, 5 and 30;
  - **the call after each shock:** the MPD five days after the window ends, divided by the MPD the day before it began;
  - **the largest 30-day rise in dollars** in what a full-size trader (936 MWh a day) must post;
  - **P2's coverage measures:** breach rate, traders failing the 99 % standard, unsecured loss and cost.
- **Population and period:** P2's: 16 single-hub positions, the 7 founders and 200 random traders, 2006-05-01 → 2025-09-21. Every rule is point in time: its MPD on a day uses only prices visible by then.

---

## 3. Results (obs., `docs/data/policy/margin.json`, computed 2026-12-22)

### 3.1 The rules compared

| Rule | Breaches | Traders failing the standard | MPD $/MWh: mean (min–max) | Collateral per MWh of limit | Peak ÷ trough | Largest 5-day rise | Largest 30-day rise | After Uri | Largest 30-day call (full-size trader) | Unsecured $/GWh | Efficient |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MISO today | 3.62% | 85% | 12.0 (12.0–12.0) | $24.0 | 1.0 | 1.0× | 1.0× | 1.00× | $0 | 275 | yes |
| Floor $48 (hindsight) | 0.19% | 4% | 48.0 (48.0–48.0) | $96.0 | 1.0 | 1.0× | 1.0× | 1.00× | $0 | 71 | yes |
| Risk-based 99 %, reset each May 1 | 0.51% | 11% | 49.2 (17.0–188.5) | $100.5 | 11.1 | 8.0× | 8.0× | 1.00× | $308,828 (2021-05-01) | 113 |  |
| **Ten-year 99 %, reset each May 1** | **0.43%** | 10% | **32.4 (23.4–39.7)** | **$64.7** | **1.7** | **1.2×** | **1.2×** | 1.00× | $9,650 (2019-05-01) | 97 | yes |
| Risk-based 99 %, daily (no dampener) | 0.45% | 10% | 43.5 (14.4–188.5) | $88.7 | 13.1 | 9.8× | 9.8× | 9.82× | $317,030 (2021-02-23) | 106 |  |
| (a) 25 % buffer | 0.31% | 6% | 53.7 (17.9–235.7) | $109.5 | 13.1 | 8.0× | 9.6× | 7.92× | $388,632 (2021-03-23) | 92 |  |
| (b) 25 % stressed weight | 0.24% | 4% | 56.6 (22.1–188.5) | $116.6 | 8.5 | 5.0× | 5.0× | 5.03× | $282,827 (2021-02-23) | 73 |  |
| (c) ten-year floor | 0.29% | 6% | 46.9 (26.2–188.5) | $95.4 | 7.2 | 5.5× | 5.5× | 5.52× | $289,015 (2021-02-23) | 88 | yes |
| (a) + (c) | 0.20% | 2% | 58.2 (32.7–235.7) | $118.1 | 7.2 | 4.5× | 5.4× | 4.45× | $354,754 (2021-03-23) | 75 |  |

"Efficient": no other rule is better on breaches, largest 30-day rise and collateral at once.

### 3.2 In the storms: share of trader-blocks breaching

| Rule | Uri | Elliott | Polar vortex | 2022 gas spike |
|---|---|---|---|---|
| MISO today | 50% | 50% | 38% | 10.3% |
| Floor $48 (hindsight) | 37% | 22% | 25% | 0.3% |
| Risk-based 99 %, reset each May 1 | 48% | 45% | 36% | 3.5% |
| Ten-year 99 %, reset each May 1 | 44% | 24% | 35% | 0.7% |
| Risk-based 99 %, daily (no dampener) | 49% | 23% | 38% | 1.9% |
| (a) 25 % buffer | 48% | 22% | 37% | 1.2% |
| (b) 25 % stressed weight | 41% | 19% | 35% | 0.1% |
| (c) ten-year floor | 44% | 23% | 35% | 0.7% |
| (a) + (c) | 38% | 22% | 32% | 0.4% |

### 3.3 Findings

1. **An undampened risk-based MPD calls for collateral right after the storm.**
   - Five days after Winter Storm Uri, the daily model's MPD was 9.8 times its level the day before the storm.
   - A full-size trader had to post $317,030 more within 30 days, while it was absorbing its storm losses. That is the procyclical pattern the EU's rule targets.
2. **The ten-year floor and stressed weighting halve the spike.**
   - They cut the call after Uri to 5.5× and 5.0×, and the peak-to-trough ratio from 13.1 to 7.2 and 8.5. They also lower breaches (0.29 % and 0.24 %).
   - The ten-year floor costs only 8 % more collateral on average than the daily model; stressed weighting costs 31 % more.
3. **The 25 % buffer is too small for this market, and its refill adds a second call.**
   - It cut the call after Uri only from 9.8× to 7.9×. A buffer sized for financial markets, where margins move by tens of percent, cannot absorb a tenfold move.
   - Once used up, it refills on top of an already high margin. Its largest 30-day call, $388,632, was larger than the undampened model's.
4. **The steadiest rule that still covers 99 % is the slowest: ten years of memory, reset once a year.**
   - It breaches 0.43 % of blocks and keeps the MPD between $23 and $40 for twenty years (peak-to-trough 1.7).
   - It asks for 27 % less collateral than the daily model and beats it on all three counts at once.
   - It is the tariff's own cadence (a yearly reset) with a long memory instead of one year. With one year of memory, the yearly reset jumped 8× on 2021-05-01, two and a half months after Uri.
5. **No margin rule stops a storm.**
   - Under every risk-based rule, 38–49 % of trader-blocks breached in Uri.
   - The hindsight $48 floor breaches fewer blocks in total (0.19 %) but still 37 % in Uri.
   - Storm losses are a question of capital, which P2 found MISO's $1M net-worth rule covers at hub scale, not of margin.

---

## 4. What it means for policy

- **MISO's current problem is coverage, not procyclicality.** Its fixed $12 MPD never spikes, but it breaches 3.62 % of blocks (P2).
- **If MISO moved to a risk-based MPD, the design would matter more than the dampener.**
  - A long memory with a yearly reset gives 99 % coverage with almost no procyclicality, and at lower cost than a daily model.
  - A daily one-year model spikes after storms.
- **Tools calibrated on financial markets may be mis-sized for power markets.**
  - The EU's 25 % buffer is built for margins that move by tens of percent. Power-market tail risk moves tenfold in a week of extreme weather.
  - The buffer's refill rule decides whether it creates a second call. This bears on the 2022 energy-margin episode, when utilities' collateral needs on power derivatives rose several-fold.
- **Of the three EU tools, the ten-year floor gives the most stability per dollar here.** It halves the spike for 8 % more collateral.

---

## 5. Limits

- **Partial equilibrium.** Traders bid the same whatever the rule. A rule that raises collateral would deter some trading; one that spikes could force exits, and with them the spirals the tools aim to prevent. Neither is modelled.
- **The base model is one choice.** Clearing houses use other models (filtered historical simulation, SPAN-style scenarios). Their procyclicality differs, and the tools could work better or worse on them.
- **The tools are simplified.**
  - The buffer's 30-day refill is an assumption.
  - Stressed weighting is approximated by mixing in the highest margin so far, not by reweighting the sample.
- **The hubs only, and the evolution period only.**
- **The $48 floor is not point in time.** It was chosen after seeing all twenty years. The ten-year yearly rule is its fair counterpart.

---

## 6. Files
- `src/evobots/policy/margin_dampeners.py`: the tools, the measures, the rules and the study. The collateral rule's `lookback_days` setting is in `policy/credit_laboratory.py`.
- `src/evobots/cli.py`: `evobots policy margin [--random N] [--seed S] [--output PATH] [--demo]`.
- `src/evobots/pages.py` (`margin_page`): the **Policy → Margin dampeners** page.
- `docs/data/policy/margin.json`: the results (summary statistics and monthly peak MPDs; MISO-derived).
- `tests/test_margin_dampeners.py`.
