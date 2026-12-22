# Round 46: Cover 2 (P10), would a default fund sized to the two largest defaults survive the next storm?

Date: 2026-12-22.

## What was asked
Build the Cover 2 stress test. It was the third of the options for bringing financial regulation into the project, after crowding (P8) and margin dampeners (P9).

## What was built
- **`src/evobots/policy/cover_two.py`:**
  - each member's exposure beyond collateral in every 2-day block;
  - Cover 1, Cover 2 and cover-all sized only on blocks the selection run saw (2006-05-01 → 2020-03-27);
  - the stress outcome on the unseen blocks (2020-03-30 → 2025-09-21): the worst realised mutualised loss, its multiple of Cover 2 split into severity × breadth, the blocks over the fund, and the shocks;
  - P8's four populations from run R201, under today's $12 rule and P9's ten-year rule.
- **`evobots policy cover2 RUN`** writes `docs/data/policy/cover2.json`. The app gains **Policy → Cover 2**.
- **Documents:** [policy/cover_two.md](../policy/cover_two.md), [maths.md §11](../maths.md#11-cover-2-p10), glossary terms, and P10 in [policy_track_proposal.md](../policy_track_proposal.md).

## Decisions taken here
- **Members are thin entities.** Each posts only the collateral the rule asks, as in P2. With MISO's $1M net-worth route, no hub-scale default would reach a fund.
- **Each 2-day block is a scenario,** sized on history only, the "extreme but plausible" historical approach.
- **A block straddling the selection boundary is dropped.** The first draft let the last sizing block include one unseen day; that was caught and fixed before any result was used.
- **The multiple is split into severity and breadth.** Otherwise a storm worse than history and more defaults than two would be indistinguishable.

## Results in one paragraph
- **A fund sized on 2006–2020 fell far short.** Sized to Cover 2 on its worst scenario, the 2014 polar vortex, it held $149k for the 80 profit-ranked members.
- **Elliott exceeded it 233-fold.** In Elliott all 80 defaulted together and left $34.7M. Severity accounts for 6.2: Elliott was worse than any historical scenario. Breadth accounts for 37: all defaults against the two largest.
- **Breadth tracks crowding.** It was 2.6 for random members, 10 for the archive and 22 for selected random.
- **The crowding was visible in advance.** In the sizing period, the worst simultaneous default was already 11× Cover 2 for profit-ranked members, against 2× for random ones.
- **Better collateral made the fund's failures rarer, not smaller.**

## Checks
- **Tests:** `tests/test_cover_two.py`, six tests:
  - exposures by hand;
  - the funds and their scenarios;
  - severity × breadth equals the multiple;
  - sizing sees only seen days, and the test only unseen ones;
  - a run without a year unseen is refused;
  - the commands end to end.
- **The rest:** the module doctests, the app page in `tests/test_app_pages.py`, naming, and the fast suite.
