# Round 43: the credit-policy laboratory (P2)

Date: 2026-12-21.

## What was asked
Build module P2 of the public-policy track ([policy_track_proposal.md](../policy_track_proposal.md) §4): MISO's collateral for virtual bids, backtested as a risk model.

## What was built
- **`src/evobots/policy/credit_laboratory.py`:**
  - collateral rules;
  - exposure blocks;
  - a point-in-time risk-based MPD, reset each May 1 or updated daily;
  - the backtests, reusing O5's Kupiec, Christoffersen and Acerbi–Székely tests;
  - unsecured losses with and without $1M of other capital;
  - the population (16 single-hub positions, the founders, random traders, optionally a run's elites);
  - the frontier and the study runner.
- **`evobots policy credit`** writes `docs/data/policy/credit.json`. It takes about a minute on the hub data.
- **The app:** a new **Policy** group in the navigation, with the **Credit lab** page. It shows a generated "what happened" paragraph, today's rule, the rules compared, a breach-rate chart, the periods and the single-hub positions.
- **Documents:**
  - [policy/credit_laboratory.md](../policy/credit_laboratory.md), the method, results and limits;
  - [maths.md §8](../maths.md#8-the-public-policy-track-p2-collateral-as-a-risk-model);
  - a **Public policy** section in the glossary.

## Decisions taken here
- **Yardstick:** the clearing-house standard of 99 % coverage (PFMI Principle 6; 17 CFR §39.13), stated as a benchmark MISO is not bound by.
- **Thinnest entity:** a trader posts exactly what the rule asks. Collateral covers each block of VMEW days.
- **Partial equilibrium:** rules are applied to the same settled trading. Traders do not change their bids when the rule changes.
- **The risk-based MPD** uses the riskiest single-hub, single-direction position, the tariff's "highest differential" idea at a tail percentile. Its tail forecast is the mean of the block losses beyond that percentile.
- **Study period:** 2006-05-01 (the first May 1 with a year of history) → 2025-09-21. The study refuses any day of the sealed year.
- **Output:** the results file holds summary statistics only. It is listed as MISO-derived.

## A problem found in passing, then fixed
`orfe.risk.acerbi_szekely_test` returns the share of simulated Z₂ at most the observed value. In its loss convention, a tail worse than forecast gives a large Z₂, so that share is near 1. The ORFE Risk page reads "small p-values reject", which is backwards for this test. For example, the empirical estimator in 2022–2025 shows Z₂ = 1.5 with p = 1.0.

The laboratory first used the complement. The fix was then made in O5 itself:
- **The p-value** is now the upper-tail share: small means the tail is under-forecast.
- **Undefined days are left out.** Days whose forecast ES is infinite (an EVT tail with shape ≥ 1) or not positive had made about three-quarters of EVT's simulated statistics NaN in 2019–2021, so they are left out, and the table reports how many days each test used.
- **Every Kupiec, Christoffersen and breach value is unchanged.**
- **Corrected readings:**
  - the empirical estimator's tail is already too light in 2019–2021 (p 0.04);
  - GARCH-filtered HS under-forecasts in every period;
  - EVT still passes every test in 2019–2021 and fails in 2022–2025;
  - Cornish–Fisher, which the old reading rejected in 2015–2018, over-forecasts its tail (Kupiec rejects it for too few breaches).
- **What was updated:** the report, its summary, the dossier and `maths.md` §7.5. The Risk page now also shows Z₂.

## Results in one paragraph
Under today's rule ($12 × 2 days), 3.62 % of 364,567 trader-blocks lost more than their collateral, against the 1 % standard. 85 % of tested traders fail it, and breaches cluster: about half of all blocks breached in Uri and in Elliott. A $24 floor meets the standard on the pooled rate. A 99 % risk-based MPD meets it too, but can raise collateral 8-fold within a month. At hub scale, $1M of other capital (MISO's net-worth route) would have covered every shortfall under every rule. Details are in [policy/credit_laboratory.md](../policy/credit_laboratory.md) §3.

## Checks
- **Tests:** `tests/test_credit_laboratory.py`, ten tests:
  - hand-computed blocks;
  - today's rule reproduces the simulator's $22,464;
  - the risk-based MPD is point in time and resets May → April;
  - a higher floor never asks less nor leaves more unsecured;
  - the sealed year is refused;
  - the synthetic study and the command run.
- **The module's doctests;** the app page (and its 404) in `tests/test_app_pages.py`; naming; the fast suite.
