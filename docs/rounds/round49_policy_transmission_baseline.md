# Round 49: a pre-registered baseline for MISO's transmission expansion (P6)

Date: 2026-12-23.

## What was asked
Build P6: record now, from 2005–2025, a sealed baseline of congestion and price groups, so that MISO's planned transmission lines (LRTP Tranche 1) can be tested fairly once they are in service. Areeb chose it as the next module, on the understanding that the price data it needs would be checked first and that nothing merges without approval.

## The data check
- **The proposal asks for** congestion shares at every location and the yearly number of Stage D price groups. Both need the Stage C store of every location (and Stage D's clusters, built from it).
- **This environment holds** only the bundled hub table: DA and RT LMP and the DA congestion and losses components for the trading hubs, with congestion from 2005-06-16. Three hubs are priced every day since 2005, five to eight in each year.
- **So:** the baseline is computed and sealed at the hubs; the nodal measures are written into the same sealed plan, their code is tested on a small synthetic store, and they are sealed separately on a machine with the Stage C store.

## What was built
- **`src/evobots/policy/transmission_baseline.py`:** evaluation years of 22 September → 21 September; the panels (Midwest core, South, all hubs); separation, relative separation, congestion shares, separated hours and Stage D-style price groups; the nodal half; placebo changes with the evaluation's spacing; the analysis plan as code; the evaluation, which refuses early windows; the SHA-256 seal.
- **`evobots policy baseline`** writes `docs/data/policy/transmission.json` and refuses to overwrite a seal with different numbers. The app and the website gain **Policy → Transmission baseline**.
- **Documents:** [policy/transmission_baseline.md](../policy/transmission_baseline.md), [maths.md §13](../maths.md#13-a-pre-registered-transmission-baseline-p6), glossary terms, P6's status in [policy_track_proposal.md](../policy_track_proposal.md); both compiled documents include it.

## Decisions taken here
- **Years of 22 September → 21 September**, the sealed year's boundary: 20 full baseline years, and evaluation years that cover the same seasons.
- **The primary measure is relative separation**, the congestion part of the gaps between the three Midwest hubs ÷ the mean price, because dollar gaps follow fuel prices (2021–22).
- **MISO South as the comparison panel**, since Tranche 1 builds no line there.
- **The evaluation window is two years from 2030-09-22**, or from the first 22 September after every Tranche 1 project is in service, so that it ends before Tranche 2.1 is planned to start (2032).
- **The placebos keep the evaluation's five-year gap** between the reference and the window. A gap of zero would give more placebos but understate how far the measure drifts in five years.
- **The threshold is the 5th percentile of nine placebo changes** (−0.379); the difference in differences must only be negative, since South has too few baseline years for its own placebo.
- **Hub groups count groups of one**; nodal groups follow Stage D's rule and drop them.
- **The seal covers the plan as well as the numbers**, and excludes the computation date, so a rerun gives the same hash.

## Results in one paragraph
Over 2020–21 → 2024–25 the congestion part of the DA price gaps between the Illinois, Michigan and Minnesota hubs averaged $6.03/MWh, 15.5 % of the price. Over the 20 baseline years it ranged from 8.9 % (2018–19) to 23.4 % (2013–14), and it had already fallen once, from about 16 % before 2015 to 8.9 % in 2018–19, before rising after 2020. The plan counts Tranche 1 as having narrowed the gaps if the measure falls below 10.6 % in 2030–2032 and by more than in MISO South. The three Midwest hubs never form one Stage D group, so group counts are left to the nodal half.

## Checks
- **Tests:** `tests/test_transmission_baseline.py`, ten tests: the years and the sealed-year refusal; the pairwise gap against brute force; the measures on a hand-made market; planted congestion groups; the placebo spacing; the evaluation's rule and its refusals; the committed seal against its content, the code's plan and this write-up; the study refusing the sealed year; the synthetic study and the command, including the refusal to overwrite a seal; the nodal half on a small store.
- **The rest:** the module doctests, the app page in `tests/test_app_pages.py`, the website's static pages, naming, and the full suite.

## Open
- The nodal half: on the machine with the raw MISO archive, `evobots data build --stage C`, `--stage D`, then `evobots policy baseline`, and commit the file before Tranche 1 is in service.
- The evaluation needs forward hub prices for 2030–2032, read through a path that never opens the sealed year.
