# evobots documentation

The documentation follows the four Diátaxis kinds (`docs/design_spec.md` §14.2). Planned documents are listed without links until they exist.

## Tutorial (learning by doing)
- [tutorial.md](tutorial.md): install, try everything on demo data, build the real data, run, read a report card, export a trader, the sealed test, paper trading, the single-file engine.

## How-to guides (a task, step by step)
- [how_to/](how_to/index.md): change default capital; add a feature; add a GP primitive; add a career preset; change colours, fonts and pages; add a chart; add a data source; run offline; export a bot; paper-trade; scale up.
- Available now:
  - **see the capital settings:** `python -m evobots.cli capital [configs/10_miso_hubs.toml] [--starting-capital 2000000 …]`;
  - **explore them in a browser:** open `tools/capital_explorer.html`, rebuilt by `python tools/build_capital_explorer.py`;
  - **download the data:** `tools/fetch_miso_prices.py`, `tools/fetch_nws_forecasts.py` (see [data_sources.md](data_sources.md)).

## Reference (facts to look up)
- [config_reference.md](config_reference.md): every configuration key.
- [glossary.md](glossary.md): every term, one definition each.
- [data_sources.md](data_sources.md): sources, terms of use, what may be bundled.
- [data_coverage.md](data_coverage.md): what the downloaded MISO archive covers.
- [dependencies.md](dependencies.md): every library, its licence and purpose.
- [references.md](references.md): the literature, with how each citation was checked.
- Planned: a symbol index generated from docstrings (`reference/`).

## Explanation (why things are as they are)
- [market_rules.md](market_rules.md): how MISO's virtual market works, with sources.
- [maths.md](maths.md): every formula, with a worked example, its function and its test.
- [explanations/lmp_from_opf.md](explanations/lmp_from_opf.md): where locational prices come from (O0).
- [capital_sizing.md](capital_sizing.md): the evidence behind the capital defaults.
- [design_rationale.md](design_rationale.md): the logic behind every decision.
- [decisions_log.md](decisions_log.md) and the round docs in `rounds/`: what was decided, when and by whom.
- [change_ledger.md](change_ledger.md): one row per change.
- [features.md](features.md), [architecture.md](architecture.md), [qd_explained.md](qd_explained.md), [report_card.md](report_card.md).
- [explanations/how_bots_evolve.md](explanations/how_bots_evolve.md): what every bot is made of, the 70 starting traders, how children are bred, kept and judged, and R101's best family tree.
- [explanations/price_impact.md](explanations/price_impact.md): do our bids move prices? (O9).
- [orfe_report/report.md](orfe_report/report.md) and [orfe_report/summary.md](orfe_report/summary.md): the ORFE write-up and its two-page summary.
- [project_dossier.md](project_dossier.md): the whole project in one document, from the first idea to the results, with the decisions and how they were reached.
- [policy_track_proposal.md](policy_track_proposal.md): a proposed public-policy track: the literature linking virtual trading to market rules, credit and consumers, and ten modules that use the simulator as a rules laboratory.
- [policy/arbitrage_regimes.md](policy/arbitrage_regimes.md): P1, limits to arbitrage under each RSG uplift regime: how much of the day-ahead premium each rule left, break dates found from the data, regime-confined searches and counterfactual rules (`evobots policy arbitrage`).
- [policy/transmission_baseline.md](policy/transmission_baseline.md): P6, a pre-registered baseline for MISO's transmission expansion: congestion separation at the hubs over 2005–2025, sealed with a SHA-256 and a fixed analysis plan for evaluation once LRTP Tranche 1 is in service (`evobots policy baseline`).
- [policy/credit_laboratory.md](policy/credit_laboratory.md): P2, MISO's collateral for virtual bids backtested as a risk model: method, results and limits (`evobots policy credit`).
- [policy/margin_dampeners.md](policy/margin_dampeners.md): P9, the EU's anti-procyclicality margin tools applied to MISO's collateral: do they keep coverage and remove the post-storm spikes? (`evobots policy margin`).
- [policy/crowding.md](policy/crowding.md): P8, do AI traders picked by backtest on the same history fail together? Four populations over the unseen 2020–2025 period (`evobots policy crowding`).
- [policy/cover_two.md](policy/cover_two.md): P10, would a default fund sized to the two largest defaults (Cover 2) have survived the storms of 2020–2025, with crowded or diverse members? (`evobots policy cover2`).
- [evobots_complete.md](evobots_complete.md): every document above woven into one record, part by part (built by `tools/build_complete_doc.py`).
- [evobots_formal.md](evobots_formal.md): a formal, third-person account of the system: problem, market, data, models, methods, implementation and results (built by `tools/build_complete_doc.py --plan tools/formal_doc_plan.toml`).
