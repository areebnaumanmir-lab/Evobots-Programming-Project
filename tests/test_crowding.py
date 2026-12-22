"""P8, crowding (`evobots.policy.crowding`, `docs/maths.md` §9).

- each measure gives the known answer on identical, mirrored and independent traders;
- the bootstrap interval separates a crowded population from an independent one;
- populations from a run are equal in size, the profit-ranked one sorted by fitness with one
  trader per behaviour, and the test period starts after everything the run saw;
- a run that saw every day leaves nothing unseen, so the study refuses it;
- the command line runs the whole study on a synthetic run.
"""

import datetime
import json

import numpy as np
import pytest

from evobots import cli
from evobots.policy import crowding
from evobots.qd.evaluation import Evaluator
from evobots.qd.run import Run, SearchSettings


def independent(days=2000, traders=20, seed=0):
    return np.random.Generator(np.random.PCG64(seed)).normal(0, 100, (days, traders))


def test_identical_traders_are_fully_crowded():
    base = independent(traders=1)[:, 0]
    pnl = np.column_stack([base] * 10)
    measures = crowding.crowding_measures(pnl, pnl, np.ones_like(pnl))
    assert measures["mean_pairwise_correlation"] == pytest.approx(1.0)
    assert measures["effective_strategy_share"] == pytest.approx(0.1)
    assert measures["herding"] == pytest.approx(1.0)
    assert measures["co_crash_share"] == pytest.approx(1.0)
    assert measures["tail_concentration"] == pytest.approx(1.0)


def test_independent_traders_are_not():
    pnl = independent()
    measures = crowding.crowding_measures(pnl, pnl, np.ones_like(pnl))
    assert abs(measures["mean_pairwise_correlation"]) < 0.03
    assert measures["effective_strategy_share"] > 0.9
    assert measures["herding"] < 0.3  # ≈ E|sum of 20 signs| / 20 ≈ 0.18
    assert measures["co_crash_share"] < 0.2
    assert measures["tail_concentration"] < 0.4


def test_half_long_half_short_every_day_is_no_herding():
    net = np.tile([1.0, -1.0], (50, 5))
    assert crowding.herding_index(net) == 0.0
    assert np.isnan(crowding.herding_index(net[:, :4]))  # fewer than 5 with a position


def test_simultaneous_breach_counts_collateral_breaches_in_one_block():
    pnl = np.zeros((6, 4))
    pnl[2:4, :3] = -100.0  # three of four traders lose $200 in the second block
    share, day = crowding.simultaneous_breach(pnl, np.ones((6, 4)))
    assert share == pytest.approx(0.75) and day == 2  # $200 > $12 × 1 MWh × 2 days


def test_bootstrap_separates_crowded_from_independent():
    base = independent(traders=1, seed=3)[:, 0]
    crowded = np.column_stack([base + noise for noise in independent(seed=4).T * 0.2])
    interval = crowding.bootstrap_difference(
        crowded, independent(seed=5), crowding.mean_pairwise_correlation, draws=60
    )
    assert interval["low"] > 0.5 and interval["low"] <= interval["difference"] <= interval["high"]


@pytest.fixture(scope="module")
def short_run():
    evaluator = Evaluator.synthetic(days=2600, seed=6)
    run = Run(
        SearchSettings(evaluations=200, batch_size=50, last_day=datetime.date(2023, 6, 30)),
        evaluator,
    )
    run.run_until_done()
    return run


def test_populations_from_a_run(short_run):
    populations, details = crowding.populations_from_run(short_run, pool_multiple=3)
    sizes = {name: len(members) for name, members in populations.items()}
    size = len(short_run.archive)
    assert sizes["diverse"] == sizes["profit-ranked"] == sizes["random"] == size
    assert 0 < sizes["selected random"] <= size
    for name in ("profit-ranked", "selected random"):
        behaviours = {short_run.evaluator.behaviour(genome) for _, genome in populations[name]}
        assert len(behaviours) == sizes[name]  # one trader per behaviour
    assert details["selection_data_end"] <= "2023-06-30"


def test_selected_random_is_ranked_by_its_backtest(short_run):
    train_start, train_end, _ = short_run.windows[-1]
    chosen = crowding.selected_random(short_run, 5, 40, seed=3)
    fitness = [
        short_run.evaluator.evaluate(genome, train_start, train_end).fitness for _, genome in chosen
    ]
    assert fitness == sorted(fitness, reverse=True)


def test_the_study_tests_only_unseen_days(short_run):
    study = crowding.run_crowding_study(short_run, draws=20, pool_multiple=2)
    assert study["test_period"][0] > study["selection_data_end"]
    assert study["test_period"][1] == "2025-09-21"
    assert set(study["measures"]) == set(crowding.POPULATIONS)
    json.dumps(study, default=float)


def test_a_run_that_saw_everything_is_refused():
    evaluator = Evaluator.synthetic(days=2600, seed=7)
    run = Run(SearchSettings(evaluations=60, batch_size=60), evaluator)
    run.run_until_done()
    with pytest.raises(ValueError, match="test period"):
        crowding.run_crowding_study(run, draws=5, pool_multiple=1)


def test_the_commands_run_the_study(tmp_path):
    arguments = ["run", "--demo", "--run-id", "R9", "--runs", str(tmp_path), "--workers", "1"]
    arguments += ["--evaluations", "150", "--last-day", "2023-06-30"]
    assert cli.main(arguments) == 0
    output = tmp_path / "crowding.json"
    arguments = ["policy", "crowding", str(tmp_path / "R9"), "--demo", "--draws", "10"]
    arguments += ["--pool-multiple", "2"]
    assert cli.main(arguments + ["--output", str(output)]) == 0
    study = json.loads(output.read_text(encoding="utf-8"))
    assert study["run_id"] == "R9" and study["source"] == "synthetic demo data"
