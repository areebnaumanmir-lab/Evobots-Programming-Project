# Round 45: margin dampeners (P9), the EU's anti-procyclicality tools on MISO's collateral

Date: 2026-12-22.

## What was asked
Build the margin module. It was the second option for bringing financial regulation into the project: P2 had found that a risk-based collateral rule can multiply what a trader must post within a month of a storm.

## What was built
- **`src/evobots/policy/margin_dampeners.py`:**
  - the three tools of Commission Delegated Regulation (EU) No 153/2013, Article 28(1), applied to P2's daily risk-based MPD: a drawable 25 % buffer refilled over 30 days, a 25 % stressed weight, and a ten-year floor, plus the buffer and floor together;
  - comparison rules: today's $12 floor, a fixed $48 floor, the yearly reset, and a ten-year yearly rule;
  - procyclicality measures from Murphy, Vasios & Vause (2014): peak-to-trough and n-day rises, the call after each shock, and the largest 30-day call in dollars;
  - P2's coverage measures and a three-way frontier.
- **`CollateralRule.lookback_days`** in `policy/credit_laboratory.py`. Its default of one year leaves P2's results unchanged, checked by rerunning P2: only the computed date differed.
- **`evobots policy margin`** writes `docs/data/policy/margin.json`. The app gains **Policy → Margin dampeners**, with the MPD over twenty years.
- **Documents:** [policy/margin_dampeners.md](../policy/margin_dampeners.md), [maths.md §10](../maths.md#10-margin-dampeners-p9), glossary terms, and P9 in [policy_track_proposal.md](../policy_track_proposal.md).

## Decisions taken here
- **The base model is P2's daily risk-based MPD.** Clearing houses recompute margin daily, so the tools are tested on a daily model.
- **Simplified tools.** The buffer refills over 30 days, and stressed weighting is approximated as 75 % of the margin plus 25 % of the highest margin so far. Both are stated as assumptions.
- **A ten-year yearly rule was added.** The fixed $48 floor that P2 found best was chosen with hindsight; the yearly rule is its point-in-time counterpart. Without it, the best result would have been one no regulator could have set in advance.

## Results in one paragraph
- **The undampened model calls right after the storm.** Five days after Uri, the daily risk-based MPD was 9.8 times its pre-storm level: $317,030 more for a full-size trader within 30 days.
- **Two EU tools halve the spike.** The ten-year floor cuts the call to 5.5× for 8 % more collateral, and stressed weighting to 5.0× for 31 % more.
- **The 25 % buffer is too small.** It manages only 7.9×, and its refill adds a second call ($388,632).
- **The steadiest rule that covers 99 % is the slowest.** Ten years of memory reset each May 1 breaches 0.43 % of blocks, keeps the MPD between $23 and $40 for twenty years, and asks 27 % less collateral than the daily model.
- **No margin rule stops a storm:** 38–49 % of blocks breached in Uri under every risk-based rule.
- Details are in [policy/margin_dampeners.md](../policy/margin_dampeners.md) §3.

## Checks
- **Tests:** `tests/test_margin_dampeners.py`, eight tests:
  - the buffer absorbs a small rise and part of a large one, then refills;
  - the stressed weight and the floor;
  - the procyclicality measures by hand;
  - a three-objective Pareto set;
  - every dampened margin is point in time;
  - the ten-year yearly rule changes only on May 1;
  - the synthetic study and the command.
- **The rest:** the module doctests, the app page in `tests/test_app_pages.py`, naming, and the fast suite.
