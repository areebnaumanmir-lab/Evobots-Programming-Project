"""P6, the pre-registered transmission baseline (`evobots.policy.transmission_baseline`,
`docs/maths.md` §13).

- evaluation years run 22 September → 21 September and stop before the sealed year;
- the pairwise gap equals a brute-force mean over pairs, with missing values left out;
- the measures are right on a hand-made market, and congestion groups follow planted patterns;
- the placebo changes keep the evaluation's spacing; the evaluation refuses early windows;
- the committed baseline's SHA-256 matches its content and the published write-up;
- the whole study runs on synthetic data and from the command line, and a seal is never
  overwritten with different numbers.
"""

import datetime
import itertools
import json
from pathlib import Path

import numpy as np
import pytest

from evobots import cli
from evobots.policy import transmission_baseline as p6
from evobots.simulate.market import synthetic_hub_market

COMMITTED = Path("docs/data/policy/transmission.json")


def test_years_follow_the_sealed_year_and_stop_before_it():
    years = p6.evaluation_years()
    assert len(years) == 20
    assert years[0][1:] == (datetime.date(2005, 9, 22), datetime.date(2006, 9, 21))
    assert years[-1][2] == datetime.date(2025, 9, 21)
    assert all(
        later[1] - earlier[2] == datetime.timedelta(days=1)
        for earlier, later in zip(years, years[1:])
    )
    with pytest.raises(ValueError):
        p6.check_not_sealed(datetime.date(2025, 9, 1), datetime.date(2025, 9, 30))


def test_pairwise_gap_matches_brute_force():
    generator = np.random.default_rng(2)
    values = generator.normal(size=(50, 6))
    values[3, 2] = np.nan
    values[7, :5] = np.nan
    expected = []
    for row in values:
        present = row[~np.isnan(row)]
        gaps = [abs(first - second) for first, second in itertools.combinations(present, 2)]
        expected.append(np.mean(gaps) if gaps else np.nan)
    assert np.allclose(p6.mean_pairwise_gap(values), expected, equal_nan=True)


def test_measures_on_a_hand_made_market():
    day_ahead = np.full((10, 24, 3), 40.0)
    congestion = np.zeros((10, 24, 3))
    congestion[:, :, 1] = 4.0  # hub B always $4 above A; C equal to A
    measures = p6.panel_measures(day_ahead, congestion, ["A", "B", "C"])
    assert measures["separation_usd_per_mwh"] == pytest.approx((4 + 0 + 4) / 3, abs=1e-4)
    assert measures["relative_separation"] == pytest.approx(8 / 3 / 40, abs=1e-5)
    assert measures["congestion_share_by_location"] == {"A": 0.0, "B": 0.1, "C": 0.0}
    assert measures["separated_hour_share"] == 0.0
    congestion[:, :12, 1] = 6.0
    assert p6.panel_measures(day_ahead, congestion, ["A", "B", "C"])[
        "separated_hour_share"
    ] == pytest.approx(0.5)


def test_groups_follow_planted_congestion_patterns():
    generator = np.random.default_rng(0)
    base = generator.normal(size=(200, 2))
    daily = np.column_stack(
        [
            base[:, 0],
            base[:, 0] + 0.05 * generator.normal(size=200),
            base[:, 1],
            base[:, 1] + 0.05 * generator.normal(size=200),
            generator.normal(size=200),
        ]
    )
    assert p6.price_groups(daily, is_dropping_singletons=False)[0] == 3
    assert p6.price_groups(daily, is_dropping_singletons=True)[:2] == (2, [2, 2])


def test_placebos_keep_the_evaluation_spacing():
    rows = [
        {"year": str(index), "panels": {"midwest_core": {"relative_separation": 1.0 + index}}}
        for index in range(13)
    ]
    changes = p6.placebo_changes(rows)
    assert len(changes) == 13 - p6.GAP_YEARS - p6.REFERENCE_YEARS - p6.WINDOW_YEARS + 1
    first = changes[0]
    assert first["reference"] == "0 → 4" and first["window"] == "10 → 11"
    assert first["change"] == pytest.approx(np.log(11.5 / 3.0), abs=1e-5)


def test_evaluation_refuses_early_windows_and_applies_the_rule():
    reference = [
        {
            "year": f"r{index}",
            "first_day": "2020-09-22",
            "panels": {
                "midwest_core": {"relative_separation": 0.2},
                "south": {"relative_separation": 0.1},
            },
        }
        for index in range(5)
    ]
    sealed = {"baseline": {"hubs": reference, "placebo": {"threshold_change": -0.3}}}
    window = [
        {
            "year": f"w{index}",
            "first_day": f"{2030 + index}-09-22",
            "panels": {
                "midwest_core": {"relative_separation": 0.1},
                "south": {"relative_separation": 0.1},
            },
        }
        for index in range(2)
    ]
    result = p6.evaluate(sealed, window)
    assert result["change"] == pytest.approx(np.log(0.5)) and result["supported"]
    with pytest.raises(ValueError):
        p6.evaluate(sealed, window, first_day=datetime.date(2029, 9, 22))
    early = [dict(row, first_day="2028-09-22") for row in window]
    with pytest.raises(ValueError):
        p6.evaluate(sealed, early)


def test_the_committed_seal_matches_its_content_and_the_write_up():
    study = json.loads(COMMITTED.read_text(encoding="utf-8"))
    assert p6.seal(study["sealed"]) == study["sha256"]
    assert study["sealed"]["baseline"]["last_day"] == "2025-09-21"
    assert study["sealed"]["plan"] == p6.analysis_plan()
    write_up = Path("docs/policy/transmission_baseline.md").read_text(encoding="utf-8")
    assert study["sha256"] in write_up


def test_study_refuses_the_sealed_year():
    market = synthetic_hub_market(days=400, last_day=datetime.date(2026, 1, 1))
    with pytest.raises(ValueError):
        p6.run_baseline_study(market)


def test_study_on_synthetic_data_and_the_command(tmp_path):
    study = p6.run_baseline_study(synthetic_hub_market(days=4800))
    rows = study["sealed"]["baseline"]["hubs"]
    assert len(rows) == 13 and study["sha256"] == p6.seal(study["sealed"])
    assert len(study["sealed"]["baseline"]["placebo"]["changes"]) == 2
    assert "status" in study["nodal"]
    output = tmp_path / "baseline.json"
    assert cli.main(["policy", "baseline", "--demo", "--output", str(output)]) == 0
    written = json.loads(output.read_text(encoding="utf-8"))
    assert written["sha256"] == p6.seal(written["sealed"])
    assert cli.main(["policy", "baseline", "--demo", "--output", str(output)]) == 0
    written["sha256"] = "0" * 64
    output.write_text(json.dumps(written), encoding="utf-8")
    with pytest.raises(SystemExit):
        cli.main(["policy", "baseline", "--demo", "--output", str(output)])


def test_nodal_half_on_a_small_store(tmp_path):
    from evobots.data.location_store import LocationStore, write_year

    first = datetime.date(2010, 9, 22)
    days = 365
    generator = np.random.default_rng(1)
    for year in (2010, 2011):
        year_first = max(datetime.date(year, 1, 1), first)
        year_days = (datetime.date(year, 12, 31) - year_first).days + 1
        shape = (year_days, 24, 4)
        common = generator.normal(size=(year_days, 1, 1))
        congestion = np.concatenate(
            [common.repeat(2, axis=2), -common.repeat(2, axis=2)], axis=2
        ) + 0.01 * generator.normal(size=shape)
        write_year(
            tmp_path,
            year,
            year_first,
            ["A", "B", "C", "D"],
            ["Gennode"] * 4,
            30.0 + congestion,
            np.full(shape, 30.0),
            congestion,
        )
    years = [("2010–11", first, first + datetime.timedelta(days=days - 1))]
    clusters = {"years": [{"year": 2011, "representatives": ["A", "C"]}]}
    nodal = p6.nodal_baseline(LocationStore(tmp_path), clusters, years)
    nodes = nodal["years"][0]["nodes"]
    assert nodes["location_count"] == 4 and nodes["price_groups"] == 2
    assert nodal["stage_d_groups_by_calendar_year"] == {"2011": 2}
