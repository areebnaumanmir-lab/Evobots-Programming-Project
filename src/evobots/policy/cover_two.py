"""P10, Cover 2: would a default fund sized to the two largest defaults survive the next storm?

The question (`docs/policy_track_proposal.md`, P10): clearing-house standards require resources
that cover the default of the two members that would cause the largest credit exposure in
extreme but plausible conditions (CPMI-IOSCO PFMI Principle 4, "Cover 2"). The standard treats
more than two simultaneous defaults as beyond plausible. P8 (`policy.crowding`) found that
traders picked by backtest on the same history fail together. If the membership is crowded,
how far short does a Cover 2 fund fall?

**Design** (`docs/maths.md` §11):
- **Members:** P8's four populations of 80 traders from one run that saw data only up to
  2020-03-28: profit-ranked, selected random, the diverse archive and random.
- **Default.** Each member posts exactly what the collateral rule asks, the thinnest legal
  entity of P2. It defaults in any 2-day block whose loss exceeds that collateral, and its
  exposure is the excess, E_{i,b} = max(0, L_{i,b} − C_{i,b}).
- **The fund is sized in advance**, from the sizing period 2006-05-01 → 2020-03-28. Each
  historical block is a scenario:
  - Cover 2 is the largest, over blocks, of the sum of the two largest exposures in a block;
  - Cover 1 is the largest single exposure;
  - "cover all" is the largest total exposure of all members in one block.
- **The test** is the unseen period that follows, 2020-03-29 → 2025-09-21. In each block every
  member short of collateral defaults. The realised mutualised loss is the total exposure,
  compared with the fund.
- **Collateral rules:** today's $12 floor, and P9's ten-year 99 % reset each May 1.

**Assumptions:** members have no resources beyond their collateral (with MISO's $1M net-worth
route, no hub-scale loss exceeds collateral plus capital, P2); each block is an independent
scenario; traders do not move prices; the hubs only; the sealed year is never read.

Example (three members, two blocks; the second block is a crowded storm):
    >>> exposures = np.array([[5.0, 0.0, 1.0], [9.0, 8.0, 7.0]])
    >>> fund_sizes(exposures)["cover_2_usd"], fund_sizes(exposures)["cover_all_usd"]
    (17.0, 24.0)
"""

import datetime

import numpy as np

from evobots.policy.credit_laboratory import (
    MINIMUM_HISTORY_DAYS,
    STUDY_FIRST_DAY,
    CollateralRule,
    TradingRecord,
    check_study_days,
    exposure_blocks,
    mpd_by_day,
    reference_daily_loss_per_mwh,
)
from evobots.policy.crowding import (
    MINIMUM_TEST_DAYS,
    POPULATIONS,
    SELECTION_POOL_MULTIPLE,
    population_paths,
    populations_from_run,
    selection_end_index,
)

EXPOSURE_WINDOW_DAYS = 2
TEN_YEAR_RULE = CollateralRule(
    "Ten-year 99 %, reset each May 1",
    "P9's steadiest rule that covers 99 %: the 99th-percentile 2-day loss per MWh of the riskiest "
    "hub position over the previous ten years, set each May 1, never below $12",
    coverage_level=0.99,
    lookback_days=3650,
)
TODAY_RULE = CollateralRule("MISO today", "the $12 floor every year (estimate)", is_current=True)
QUESTION = (
    "A default fund sized to the two largest defaults in the worst historical scenario (Cover 2) "
    "assumes that more members do not fail at once. Would it have survived the storms of "
    "2020–2025, and how far short does it fall when the membership is crowded?"
)
ANCHORS = (
    "CPMI-IOSCO PFMI Principle 4: resources to cover the default of the two participants that "
    "would cause the largest aggregate credit exposure in extreme but plausible conditions.",
    "GreenHat (PJM, 2018): about $165 million left to the other members after one default.",
    "P8: traders picked by backtest on the same history fail together.",
)
ASSUMPTIONS = (
    "Members have no resources beyond the collateral they post; with MISO's $1M net-worth "
    "route no hub-scale loss exceeds collateral plus capital (P2).",
    "Each 2-day block is a scenario; in it every member whose loss exceeds its collateral "
    "defaults, and its excess falls on the fund.",
    "The fund is sized only from the sizing period, before the selection run's last day; the "
    "test period is unseen.",
    "Members trade at the eight hubs as the project's default account; they do not move prices.",
)


def exposure_matrix(paths, mpd, window=EXPOSURE_WINDOW_DAYS):
    """(blocks × members) of E = max(0, loss − collateral); a block without bids is 0.

    Args:
        paths: a crowding.Paths over the period (daily P&L and submitted MWh).
        mpd: the MPD on each day of the period ($/MWh).
        window: VMEW in days.
    """
    day_count, member_count = paths.pnl_usd.shape
    exposures = np.zeros((day_count // window, member_count))
    days = tuple(range(day_count))
    for member in range(member_count):
        record = TradingRecord(
            "", "", days, paths.pnl_usd[:, member], paths.submitted_mwh[:, member]
        )
        blocks = exposure_blocks(record, mpd, window)
        exposures[blocks.first_position // window, member] = blocks.unsecured_usd(0.0)
    return exposures


def fund_sizes(exposures):
    """Cover 1, Cover 2 and cover-all over the blocks (scenarios) of an exposure matrix.

    Returns:
        {cover_1_usd, cover_2_usd, cover_all_usd} and the block index of each.
    """
    exposures = np.asarray(exposures, dtype=float)
    ordered = -np.sort(-exposures, axis=1)
    first = ordered[:, 0]
    two = ordered[:, :2].sum(axis=1)
    total = exposures.sum(axis=1)
    return {
        "cover_1_usd": float(first.max()),
        "cover_1_block": int(np.argmax(first)),
        "cover_2_usd": float(two.max()),
        "cover_2_block": int(np.argmax(two)),
        "cover_all_usd": float(total.max()),
        "cover_all_block": int(np.argmax(total)),
    }


def stress_outcome(exposures, funds):
    """How the realised mutualised losses of an unseen period compare with the funds sized.

    The worst block's multiple of Cover 2 splits into severity × breadth:
    - severity = the two largest exposures in that block ÷ Cover 2 (was the storm worse than
      any historical scenario?);
    - breadth = all exposures ÷ the two largest (did more than two members default?).

    Example (a Cover 2 fund of 10; the storm block has exposures 30, 20, 20, 10):
        >>> outcome = stress_outcome(np.array([[1.0, 0, 0, 0], [30, 20, 20, 10]]),
        ...                        {"cover_2_usd": 10.0, "cover_all_usd": 40.0})
        >>> outcome["multiple_of_cover_2"], outcome["severity"], outcome["breadth"]
        (8.0, 5.0, 1.6)
    """
    exposures = np.asarray(exposures, dtype=float)
    total = exposures.sum(axis=1)
    defaults = (exposures > 0).sum(axis=1)
    worst = int(np.argmax(total))
    two_in_worst = float(-np.sort(-exposures[worst])[:2].sum())
    cover_2, cover_all = funds["cover_2_usd"], funds["cover_all_usd"]
    excess = np.maximum(total - cover_2, 0.0)
    return {
        "worst_total_usd": float(total[worst]),
        "worst_block": worst,
        "defaults_in_worst_block": int(defaults[worst]),
        "two_largest_in_worst_block_usd": two_in_worst,
        "blocks_over_cover_2": int((excess > 0).sum()),
        "largest_excess_usd": float(excess.max()),
        "multiple_of_cover_2": float(total[worst] / cover_2) if cover_2 else float("inf"),
        "severity": two_in_worst / cover_2 if cover_2 else float("inf"),
        "breadth": float(total[worst] / two_in_worst) if two_in_worst else float("nan"),
        "multiple_of_cover_all": float(total[worst] / cover_all) if cover_all else float("inf"),
        "most_defaults_in_one_block": int(defaults.max()),
    }


def event_totals(exposures, days, events, window=EXPOSURE_WINDOW_DAYS):
    """For each shock window in the period: total exposure and the most defaults in one block."""
    starts = [days[index * window] for index in range(exposures.shape[0])]
    rows = {}
    for label, (first, last) in events.items():
        inside = np.array(
            [
                datetime.date.fromisoformat(first) <= day <= datetime.date.fromisoformat(last)
                for day in starts
            ],
            dtype=bool,
        )
        if not inside.any():
            continue
        rows[label] = {
            "total_usd": float(exposures[inside].sum()),
            "most_defaults_in_one_block": int((exposures[inside] > 0).sum(axis=1).max()),
        }
    return rows


def run_cover_two_study(run, seed=1, pool_multiple=SELECTION_POOL_MULTIPLE):
    """The whole study on a finished run: a JSON-ready dict (summary statistics only).

    Example (a short synthetic run):
        >>> from evobots.qd.evaluation import Evaluator
        >>> from evobots.qd.run import Run, SearchSettings
        >>> evaluator = Evaluator.synthetic(days=2600, seed=4)
        >>> run = Run(SearchSettings(evaluations=150, batch_size=50,
        ...           last_day=datetime.date(2023, 6, 30)), evaluator)
        >>> run.run_until_done()
        >>> study = run_cover_two_study(run, pool_multiple=2)
        >>> sorted(study["results"]["MISO today"]) == sorted(POPULATIONS)
        True
    """
    from evobots.assess.report_card import EVENT_CALENDAR

    evaluator = run.evaluator
    market = evaluator.market
    populations, details = populations_from_run(run, seed=seed, pool_multiple=pool_multiple)
    start = max(market.day_index(STUDY_FIRST_DAY), MINIMUM_HISTORY_DAYS)
    split = selection_end_index(run)
    end = len(market.days)
    if end - split < MINIMUM_TEST_DAYS:
        raise ValueError(
            "the test period needs a year of unseen days: run the search with --last-day"
        )
    days = tuple(market.days[start:end])
    check_study_days(days)
    # Blocks start every VMEW days from `start`. A block that straddles the split is in neither
    # period, so sizing never sees an unseen day and the test never reuses a seen one.
    sizing_blocks = (split - start) // EXPOSURE_WINDOW_DAYS
    test_first_block = -(-(split - start) // EXPOSURE_WINDOW_DAYS)
    reference = reference_daily_loss_per_mwh(market)
    rules = {
        TODAY_RULE.name: np.full(end - start, 12.0),
        TEN_YEAR_RULE.name: mpd_by_day(TEN_YEAR_RULE, market.days, reference)[0][start:end],
    }
    paths = {
        name: population_paths(evaluator, genomes, start, end)
        for name, genomes in populations.items()
    }
    events = {label: (first, last) for label, (first, last, _) in EVENT_CALENDAR.items()}
    results = {}
    for rule_name, mpd in rules.items():
        results[rule_name] = {}
        for population in POPULATIONS:
            exposures = exposure_matrix(paths[population], mpd)
            sizing, test = exposures[:sizing_blocks], exposures[test_first_block:]
            funds = fund_sizes(sizing)
            for key in ("cover_1_block", "cover_2_block", "cover_all_block"):
                funds[key.replace("_block", "_day")] = days[
                    funds.pop(key) * EXPOSURE_WINDOW_DAYS
                ].isoformat()
            outcome = stress_outcome(test, funds)
            outcome["worst_day"] = days[
                (test_first_block + outcome.pop("worst_block")) * EXPOSURE_WINDOW_DAYS
            ].isoformat()
            test_days = days[test_first_block * EXPOSURE_WINDOW_DAYS :]
            results[rule_name][population] = {
                "members": int(exposures.shape[1]),
                "sizing": funds,
                "test": outcome,
                "events": event_totals(test, test_days, events),
            }
    return {
        "question": QUESTION,
        "anchors": list(ANCHORS),
        "assumptions": list(ASSUMPTIONS),
        "source": market.source,
        **details,
        "sizing_period": [
            days[0].isoformat(),
            days[sizing_blocks * EXPOSURE_WINDOW_DAYS - 1].isoformat(),
        ],
        "test_period": [
            days[test_first_block * EXPOSURE_WINDOW_DAYS].isoformat(),
            days[-1].isoformat(),
        ],
        "rules": {
            TODAY_RULE.name: TODAY_RULE.description,
            TEN_YEAR_RULE.name: TEN_YEAR_RULE.description,
        },
        "results": results,
    }
