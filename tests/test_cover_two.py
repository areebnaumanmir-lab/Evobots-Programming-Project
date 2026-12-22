"""P10, Cover 2 (`evobots.policy.cover_two`, `docs/maths.md` §11).

- exposures, Cover 1, Cover 2 and cover-all give the hand-computed answers;
- the worst block's multiple of Cover 2 is exactly severity × breadth;
- the fund is sized only on days the run saw, and the test only on days it did not;
- a run without a year of unseen days is refused;
- the whole study runs on a synthetic run and from the command line.
"""

import datetime
import json

import numpy as np
import pytest

from evobots import cli
from evobots.policy import cover_two
from evobots.policy.crowding import Paths
from evobots.qd.evaluation import Evaluator
from evobots.qd.run import Run, SearchSettings


def test_exposures_are_losses_beyond_collateral():
    pnl = np.array([[-30.0, 5.0], [-20.0, -40.0], [0.0, 0.0], [0.0, -100.0]])
    paths = Paths(("a", "b"), tuple(range(4)), pnl, np.zeros_like(pnl), np.ones_like(pnl))
    exposures = cover_two.exposure_matrix(paths, np.full(4, 12.0))
    # Collateral $24 per 2-day block: a loses 50 then 0; b loses 35 then 100.
    assert exposures.tolist() == [[26.0, 11.0], [0.0, 76.0]]


def test_funds_and_their_scenarios():
    exposures = np.array([[5.0, 0.0, 1.0], [9.0, 8.0, 7.0], [10.0, 0.0, 0.0]])
    funds = cover_two.fund_sizes(exposures)
    assert funds["cover_1_usd"] == 10.0 and funds["cover_1_block"] == 2
    assert funds["cover_2_usd"] == 17.0 and funds["cover_2_block"] == 1
    assert funds["cover_all_usd"] == 24.0 and funds["cover_all_block"] == 1


def test_the_multiple_splits_into_severity_and_breadth():
    storm = np.array([[0.0] * 5, [40.0, 30.0, 20.0, 20.0, 10.0]])
    outcome = cover_two.stress_outcome(storm, {"cover_2_usd": 14.0, "cover_all_usd": 50.0})
    assert outcome["multiple_of_cover_2"] == pytest.approx(outcome["severity"] * outcome["breadth"])
    assert outcome["defaults_in_worst_block"] == 5 and outcome["blocks_over_cover_2"] == 1
    assert outcome["largest_excess_usd"] == 106.0


@pytest.fixture(scope="module")
def short_run():
    run = Run(
        SearchSettings(evaluations=150, batch_size=50, last_day=datetime.date(2023, 6, 30)),
        Evaluator.synthetic(days=2600, seed=9),
    )
    run.run_until_done()
    return run


def test_sizing_sees_only_seen_days_and_the_test_only_unseen_ones(short_run):
    study = cover_two.run_cover_two_study(short_run, pool_multiple=2)
    assert study["sizing_period"][1] <= study["selection_data_end"] < study["test_period"][0]
    for populations in study["results"].values():
        for values in populations.values():
            assert values["sizing"]["cover_2_usd"] >= values["sizing"]["cover_1_usd"]
            assert values["sizing"]["cover_all_usd"] >= values["sizing"]["cover_2_usd"]
    json.dumps(study, default=float)


def test_a_run_without_a_year_unseen_is_refused():
    run = Run(
        SearchSettings(evaluations=60, batch_size=60), Evaluator.synthetic(days=2600, seed=10)
    )
    run.run_until_done()
    with pytest.raises(ValueError, match="year of unseen days"):
        cover_two.run_cover_two_study(run, pool_multiple=1)


def test_the_commands_run_the_study(tmp_path):
    arguments = ["run", "--demo", "--run-id", "R8", "--runs", str(tmp_path), "--workers", "1"]
    assert cli.main(arguments + ["--evaluations", "150", "--last-day", "2023-06-30"]) == 0
    output = tmp_path / "cover.json"
    arguments = ["policy", "cover2", str(tmp_path / "R8"), "--demo", "--pool-multiple", "2"]
    assert cli.main(arguments + ["--output", str(output)]) == 0
    study = json.loads(output.read_text(encoding="utf-8"))
    assert study["run_id"] == "R8" and set(study["results"]) == {
        "MISO today",
        cover_two.TEN_YEAR_RULE.name,
    }
