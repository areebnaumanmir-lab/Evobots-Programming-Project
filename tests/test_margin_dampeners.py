"""P9, margin dampeners (`evobots.policy.margin_dampeners`, `docs/maths.md` §10).

- each tool behaves as Article 28(1) describes: the buffer absorbs a rise up to 25 % and
  refills, the stressed weight keeps a quarter of the worst margin so far, the floor binds;
- every tool and the long-memory rule stay point in time (later prices never change an
  earlier margin);
- the procyclicality measures give the known answers;
- the whole study runs on synthetic data and from the command line.
"""

import datetime
import json

import numpy as np
import pytest

from evobots import cli
from evobots.policy import credit_laboratory, margin_dampeners
from evobots.qd.evaluation import Evaluator


def days_from(first, count):
    return tuple(first + datetime.timedelta(days=offset) for offset in range(count))


def test_buffer_absorbs_a_small_rise_and_only_part_of_a_large_one():
    small = margin_dampeners.buffered(np.array([10.0] * 5 + [11.0] * 5))
    assert small[4] == pytest.approx(12.5) and small[5] < 12.6  # the 10 % rise is absorbed
    large = margin_dampeners.buffered(np.array([10.0] * 5 + [40.0] * 60))
    assert large[5] == pytest.approx(40.0)  # beyond the buffer, the base is charged
    assert large[-1] == pytest.approx(50.0)  # the buffer refilled within the rebuild period
    assert np.all(large >= np.array([10.0] * 5 + [40.0] * 60))


def test_stressed_weight_and_floor():
    base = np.array([10.0, 40.0, 10.0])
    assert margin_dampeners.stress_weighted(base).tolist() == [10.0, 40.0, 17.5]
    assert margin_dampeners.floored(base, np.full(3, 20.0)).tolist() == [20.0, 40.0, 20.0]


def test_procyclicality_measures_by_hand():
    days = days_from(datetime.date(2021, 1, 1), 60)
    mpd = np.array([10.0] * 40 + [30.0] * 20)
    measures = margin_dampeners.procyclicality_measures(mpd, days, {})
    assert measures["peak_to_trough"] == 3.0
    assert measures["largest_rise"]["30"] == 3.0
    assert measures["largest_30_day_call_usd"] == pytest.approx(20.0 * 936 * 2)
    calls = margin_dampeners.storm_calls(mpd, days, {"storm": ("2021-02-08", "2021-02-10")})
    assert calls["storm"] == 3.0  # $10 before the storm, $30 five days after it


def test_pareto_with_three_objectives():
    points = [(1, 1, 5), (1, 1, 6), (0, 9, 9), (2, 0, 1)]
    assert margin_dampeners.pareto_efficient_many(points) == [True, False, True, True]


def test_every_dampened_margin_is_point_in_time():
    days = days_from(datetime.date(2005, 4, 1), 1800)
    generator = np.random.Generator(np.random.PCG64(2))
    losses = generator.standard_t(3, size=(len(days), 4)) * 5.0
    tables = margin_dampeners.dampened_tables(days, losses, 0, len(days))
    for cut in (900, 1400):
        changed = losses.copy()
        changed[cut:] *= 40.0
        later = margin_dampeners.dampened_tables(days, changed, 0, len(days))
        for name, (_, mpd) in tables.items():
            visible = cut + credit_laboratory.VISIBLE_LAG_DAYS
            assert np.array_equal(later[name][1][:visible], mpd[:visible]), name


def test_the_ten_year_yearly_rule_resets_only_on_may_first():
    days = days_from(datetime.date(2005, 4, 1), 2500)
    losses = np.random.Generator(np.random.PCG64(3)).standard_t(3, size=(len(days), 4)) * 5.0
    rule = credit_laboratory.CollateralRule(
        "slow", "", coverage_level=0.99, lookback_days=margin_dampeners.FLOOR_LOOKBACK_DAYS
    )
    mpd, _ = credit_laboratory.mpd_by_day(rule, days, losses)
    changes = [days[index] for index in range(1, len(days)) if mpd[index] != mpd[index - 1]]
    assert changes and all((day.month, day.day) == (5, 1) for day in changes)


def test_the_whole_study_on_synthetic_data():
    study = margin_dampeners.run_margin_study(Evaluator.synthetic(days=1300, seed=8), 3)
    names = [row["name"] for row in study["rules"]]
    assert "(a) 25 % buffer" in names and "Ten-year 99 %, reset each May 1" in names
    assert any(row["is_efficient"] for row in study["rules"])
    json.dumps(study, default=float)


def test_the_command_writes_the_summary(tmp_path):
    output = tmp_path / "margin.json"
    assert cli.main(["policy", "margin", "--demo", "--random", "2", "--output", str(output)]) == 0
    study = json.loads(output.read_text(encoding="utf-8"))
    assert study["source"] == "synthetic demo data" and len(study["rules"]) == 9
