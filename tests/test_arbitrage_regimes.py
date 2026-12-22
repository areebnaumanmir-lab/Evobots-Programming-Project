"""P1, limits to arbitrage by RSG regime (`evobots.policy.arbitrage_regimes`, `docs/maths.md` §12).

- the regime rates and the counterfactual cost tables are the labelled estimates;
- the dynamic-programming breaks equal a brute-force search, and planted breaks are found
  with and without controls;
- the regime regression recovers planted levels;
- the search blocks have equal length, stay inside their regime and before the sealed year;
- the whole study runs on synthetic data and from the command line.
"""

import datetime
import itertools
import json

import numpy as np
import pytest

from evobots import cli
from evobots.policy import arbitrage_regimes as p1
from evobots.qd.evaluation import Evaluator


def test_regime_rates_and_counterfactual_tables():
    assert [p1.regime_rates(era).ddc_usd_per_mwh for era in range(3)] == [0.0, 1.8, 0.11]
    assert p1.regime_rates(0).da_rsg_usd_per_mwh == 0.0
    table = p1.regime_cost_table(0)
    assert table.rates_for_day(datetime.date(2010, 1, 5)).ddc_usd_per_mwh == 0.0
    assert {table.rates_for_day(datetime.date(2015, 7, 1)).label} == {"estimate"}
    assert p1.regime_of(datetime.date(2008, 10, 31)) == 0
    assert p1.regime_of(datetime.date(2011, 4, 1)) == 2


def test_dynamic_programming_matches_brute_force():
    generator = np.random.Generator(np.random.PCG64(3))
    values = generator.standard_normal(30) + np.r_[np.zeros(12), np.full(18, 1.5)]
    costs = p1.segment_costs(values)
    best = min(
        itertools.combinations(range(4, 27), 2),
        key=lambda cut: (
            costs[0, cut[0]] + costs[cut[0], cut[1]] + costs[cut[1], 30]
            if cut[1] - cut[0] >= 4
            else np.inf
        ),
    )
    assert p1.optimal_breaks(values, 2, 4) == list(best)


def test_planted_breaks_are_found_with_controls():
    generator = np.random.Generator(np.random.PCG64(1))
    control = generator.standard_normal(300)
    levels = np.r_[np.zeros(100), np.full(120, 2.0), np.full(80, 0.5)]
    values = levels + 1.5 * control + 0.4 * generator.standard_normal(300)
    starts = [datetime.date(2010, 1, 1) + datetime.timedelta(weeks=week) for week in range(300)]
    search = p1.break_search(starts, values, control[:, None], maximum=4, minimum=30)
    assert search["chosen_bic"] == 2
    chosen = search["fits"][2]
    assert [abs(found - true) <= 2 for found, true in zip(chosen["breaks"], [100, 220])] == [
        True,
        True,
    ]
    assert chosen["coefficients"][0] == pytest.approx(1.5, abs=0.1)


def test_regime_regression_recovers_planted_levels():
    starts = [datetime.date(2006, 1, 6) + datetime.timedelta(weeks=week) for week in range(900)]
    planted = {0: 3.0, 1: -1.0, 2: 0.5}
    generator = np.random.Generator(np.random.PCG64(2))
    values = np.array([planted[p1.regime_of(day)] for day in starts])
    values = values + 0.2 * generator.standard_normal(len(starts))
    result = p1.regime_regression(starts, values, np.zeros((len(starts), 0)), confounders={})
    assert [round(row["adjusted"], 1) for row in result["regimes"]] == [3.0, -1.0, 0.5]
    assert result["contrasts"][0]["change"] == pytest.approx(-4.0, abs=0.1)


def test_blocks_have_equal_length_inside_their_regime():
    days = [datetime.date(2005, 4, 1) + datetime.timedelta(days=offset) for offset in range(7479)]
    blocks = p1.search_blocks(days)
    lengths = {(block.last_day - block.first_day).days + 1 for block in blocks}
    assert lengths == {881} and [block.name for block in blocks][:3] == [
        "No RSG",
        "High RSG",
        "Reformed 1",
    ]
    for block in blocks:
        _, first, last = p1.REGIMES[block.regime]
        assert first <= block.first_day and block.last_day <= last <= datetime.date(2025, 9, 21)
    assert len(blocks) == 8


@pytest.fixture(scope="module")
def study():
    evaluator = Evaluator.synthetic(days=7479, seed=5)
    return p1.run_arbitrage_study(
        evaluator, evaluations=100, reformed_blocks=1, progress=lambda _: None
    )


def test_the_study_runs_on_synthetic_data(study):
    assert [block["name"] for block in study["search"]["blocks"]] == [
        "No RSG",
        "High RSG",
        "Reformed 1",
    ]
    for block in study["search"]["blocks"]:
        assert block["unseen_year"][1] <= "2025-09-21"
        assert 0 <= block["best"]["deflated_sharpe"] <= 1
    for rows in study["counterfactual"].values():
        assert sum(row["is_own_rule"] for row in rows.values()) == 1
    assert set(study["event_study"]["outcomes"]) == {"premium", "absolute_spread"}
    json.dumps(study, default=float)


def test_the_page_renders(study, tmp_path, monkeypatch):
    from evobots import pages

    path = tmp_path / "arbitrage.json"
    path.write_text(json.dumps(study, default=float), encoding="utf-8")
    monkeypatch.setattr(pages, "POLICY_DIRECTORY", tmp_path)
    page = pages.policy_page("arbitrage")
    assert {section["kind"] for section in page["sections"]} >= {"text", "table", "chart"}


def test_the_command_runs_the_study(tmp_path):
    output = tmp_path / "arbitrage.json"
    arguments = ["policy", "arbitrage", "--demo", "--evaluations", "60", "--reformed-blocks", "1"]
    assert cli.main(arguments + ["--output", str(output)]) == 0
    study = json.loads(output.read_text(encoding="utf-8"))
    assert study["search"]["evaluations_per_block"] == 60
