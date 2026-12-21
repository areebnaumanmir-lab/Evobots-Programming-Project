"""P2, the credit-policy laboratory (`evobots.policy.credit_laboratory`, `docs/maths.md` §8).

- exposure blocks, collateral and unsecured losses match hand calculations, and today's rule
  reproduces the simulator's collateral ($22,464 at full Stage A size);
- the risk-based MPD is point in time (changing later prices never changes an earlier MPD)
  and, reset yearly, is constant from May 1 to April 30;
- a higher floor never asks for less collateral nor leaves more loss unsecured;
- the study refuses the sealed year;
- the whole study runs on synthetic data, from the command line, and as a JSON summary.
"""

import datetime
import json
import math

import numpy as np
import pytest

from evobots import cli
from evobots.policy import credit_laboratory as laboratory
from evobots.qd.evaluation import Evaluator
from evobots.simulate.collateral import collateral_usd


def daily_days(first, count):
    return tuple(first + datetime.timedelta(days=offset) for offset in range(count))


def record(pnl, mwh, name="toy", group="reference"):
    pnl = np.asarray(pnl, dtype=float)
    return laboratory.TradingRecord(
        name, group, daily_days(datetime.date(2010, 1, 1), len(pnl)), pnl, np.asarray(mwh, float)
    )


def test_blocks_breaches_and_unsecured_losses_by_hand():
    toy = record([-10, -40, 5, -100, 0, 0, -1], [1, 1, 1, 1, 0, 0, 3])
    blocks = laboratory.exposure_blocks(toy, np.full(7, 12.0), window_days=2)
    # The empty block (days 5–6) and the partial last day are dropped.
    assert blocks.first_position.tolist() == [0, 2]
    assert blocks.loss_usd.tolist() == [50.0, 95.0]
    assert blocks.collateral_usd.tolist() == [24.0, 24.0]
    assert blocks.is_breach().tolist() == [True, True]
    assert blocks.unsecured_usd(30.0).tolist() == [0.0, 41.0]
    statistics = laboratory.trader_statistics(blocks)
    assert statistics["breaches"] == 2 and statistics["worst_loss_to_collateral"] == 95 / 24
    assert math.isnan(statistics["kupiec"])  # too few blocks to test


def test_todays_rule_reproduces_the_simulators_collateral():
    full_size = record(np.zeros(10), np.full(10, 936.0))
    blocks = laboratory.exposure_blocks(full_size, np.full(10, 12.0), window_days=2)
    assert blocks.collateral_usd[0] == collateral_usd(936) == 22_464.0


def test_a_rule_that_breaches_too_often_fails_the_standard():
    generator = np.random.Generator(np.random.PCG64(4))
    losses = np.where(generator.random(2000) < 0.05, -100.0, 1.0)  # 5 % of days lose $100
    trader = record(losses, np.ones(2000))
    blocks = laboratory.exposure_blocks(trader, np.full(2000, 12.0), window_days=1)
    statistics = laboratory.trader_statistics(blocks)
    assert 0.04 < statistics["breach_rate"] < 0.06
    assert laboratory.fails_standard(statistics)
    safe = laboratory.exposure_blocks(trader, np.full(2000, 200.0), window_days=1)
    assert not laboratory.fails_standard(laboratory.trader_statistics(safe))


def reference_losses(days, seed=0):
    generator = np.random.Generator(np.random.PCG64(seed))
    return generator.standard_t(3, size=(len(days), 4)) * 5.0


def test_risk_based_mpd_is_point_in_time():
    days = daily_days(datetime.date(2005, 4, 1), 1500)
    losses = reference_losses(days)
    for rule in (
        laboratory.CollateralRule("annual", "", coverage_level=0.99),
        laboratory.CollateralRule("daily", "", coverage_level=0.99, reset="daily"),
    ):
        mpd, _ = laboratory.mpd_by_day(rule, days, losses)
        for cut in (600, 900, 1200):
            changed = losses.copy()
            changed[cut:] *= 50.0  # a storm that starts on day `cut`
            later_mpd, _ = laboratory.mpd_by_day(rule, days, changed)
            assert np.array_equal(later_mpd[: cut + laboratory.VISIBLE_LAG_DAYS], mpd[: cut + 6])


def test_annual_reset_holds_from_may_to_april_and_floors_apply():
    days = daily_days(datetime.date(2005, 4, 1), 1500)
    rule = laboratory.CollateralRule("annual", "", floor_usd_per_mwh=12.0, coverage_level=0.99)
    mpd, shortfall = laboratory.mpd_by_day(rule, days, reference_losses(days))
    by_day = dict(zip(days, mpd, strict=True))
    first_year = [by_day[day] for day in days if day < datetime.date(2006, 5, 1)]
    assert set(first_year) == {12.0}  # no full year of history yet: the floor
    year = [
        by_day[day] for day in days if datetime.date(2006, 5, 1) <= day < datetime.date(2007, 5, 1)
    ]
    assert len(set(year)) == 1 and year[0] >= 12.0
    assert np.all(mpd >= 12.0) and np.all(np.isnan(shortfall) | (shortfall >= mpd))


def test_a_higher_floor_asks_more_and_leaves_less_unsecured():
    generator = np.random.Generator(np.random.PCG64(9))
    days = daily_days(datetime.date(2010, 1, 1), 800)
    records = [
        laboratory.TradingRecord(
            f"trader {index}",
            "random",
            days,
            generator.standard_t(2, 800) * 300.0,
            np.full(800, 20.0),
        )
        for index in range(5)
    ]
    previous = None
    for floor in (6.0, 12.0, 24.0, 48.0):
        rule = laboratory.CollateralRule(f"floor {floor}", "", floor_usd_per_mwh=floor)
        row = laboratory.evaluate_rule(
            rule, records, days, np.full(800, floor), np.full(800, np.nan), {}
        )
        current = (row["collateral_usd_per_mwh_of_limit"], row["unsecured"]["0"]["usd_per_year"])
        if previous is not None:
            assert current[0] > previous[0] and current[1] <= previous[1]
        previous = current


def test_the_study_refuses_the_sealed_year():
    with pytest.raises(ValueError, match="evolution period"):
        laboratory.check_study_days(daily_days(datetime.date(2025, 9, 1), 30))
    laboratory.check_study_days(daily_days(datetime.date(2025, 8, 1), 30))


def test_the_whole_study_on_synthetic_data():
    study = laboratory.run_credit_laboratory(Evaluator.synthetic(days=1500, seed=5), random_count=4)
    assert study["population"] == {"reference": 16, "founder": 7, "random": 4}
    names = [row["name"] for row in study["rules"]]
    assert names == [rule.name for rule in laboratory.STANDARD_RULES]
    current = study["rules"][0]
    assert current["is_current"] and current["mpd_usd_per_mwh"]["min"] == 12.0
    assert {row["group"] for row in current["traders"]} <= set(laboratory.DETAILED_GROUPS)
    assert "traders" not in study["rules"][1]  # only the headline rules keep per-trader rows
    assert len(study["frontier"]) == len(names) and any(
        point["is_efficient"] for point in study["frontier"]
    )
    risk = next(row for row in study["rules"] if row["name"] == "Risk-based 99 %")
    assert risk["mpd_usd_per_mwh"]["largest_30_day_rise"] >= 1.0
    json.dumps(study, default=float)


def test_the_command_writes_the_summary(tmp_path):
    output = tmp_path / "credit.json"
    assert cli.main(["policy", "credit", "--demo", "--random", "2", "--output", str(output)]) == 0
    study = json.loads(output.read_text(encoding="utf-8"))
    assert study["source"] == "synthetic demo data" and study["question"]
