"""P9, margin dampeners: the EU's anti-procyclicality tools applied to MISO's collateral.

The question (`docs/policy_track_proposal.md`, P9): a risk-based MPD meets the 99 % coverage
standard (P2, `policy.credit_laboratory`) but can multiply what a trader must post within a
month, usually right after losses. That is the procyclicality behind margin spirals
(Brunnermeier & Pedersen) and the 2022 Nordic margin crisis. Do the tools that EU law requires
of clearing houses keep the coverage and remove the spikes?

**The base model** is the risk-based MPD of P2 updated daily: the 99th-percentile 2-day loss per
MWh of the riskiest single-hub, single-direction position over the trailing 365 visible days,
never below $12.

**The tools** (Commission Delegated Regulation (EU) No 153/2013, Article 28(1); a clearing
house must use at least one):
- (a) **buffer:** a 25 % buffer on top of the model margin in calm times, drawn down when the
  model margin rises: charged = max(base, min(1.25·base, previous charged × g)). The rebuild
  rate g = 1.25^(1/30) per day refills an exhausted buffer in about 30 days (an assumption;
  the regulation leaves the rebuild to the clearing house);
- (b) **stressed weighting:** at least 25 % weight on stressed observations, taken here as
  charged = 0.75·base + 0.25·(the highest base so far): the worst year visible on that day;
- (c) **ten-year floor:** charged = max(base, the same quantile over ten years of visible
  blocks).

The combination of (a) and (c) is also tested, beside today's $12 floor, the yearly reset and two
slow rules: a fixed $48 floor (P2's best fixed floor, chosen with hindsight of all twenty years)
and its point-in-time counterpart, the same quantile over the previous ten years set once a
year each May 1.

**Measures** (Murphy, Vasios & Vause, Bank of England Financial Stability Paper 29, 2014;
`docs/maths.md` §10):
- the **peak-to-trough ratio** of the MPD (the MPD is the margin of a constant 1-MWh position);
- **n-day procyclicality:** the largest ratio of the MPD to its value n days earlier, for
  n = 1, 5 and 30;
- **the call in a storm:** the MPD 5 days after each shock window ends, divided by the MPD the
  day before it began;
- **the largest 30-day rise** in the collateral asked of a full-size trader (936 MWh a day), in
  USD;
- P2's measures: breach rate, traders failing the 99 % standard, unsecured loss and cost.

Every tool uses only the base model's values on or before the day, so the dampened MPD stays
point in time.

Example (a base that triples and stays there; one that spikes and falls back):
    >>> buffered(np.array([10.0, 10.0, 30.0, 30.0, 30.0]), 0.25, 2).round(2).tolist()
    [12.5, 12.5, 30.0, 33.54, 37.5]
    >>> stress_weighted(np.array([10.0, 30.0, 10.0, 10.0])).tolist()
    [10.0, 30.0, 15.0, 15.0]
"""

import dataclasses
import datetime
import math

import numpy as np

from evobots.policy.credit_laboratory import (
    MINIMUM_HISTORY_DAYS,
    STUDY_FIRST_DAY,
    CollateralRule,
    check_study_days,
    evaluate_rule,
    genome_records,
    largest_rise,
    mpd_by_day,
    population_genomes,
    reference_daily_loss_per_mwh,
    reference_records,
    study_periods,
)

BUFFER_FRACTION = 0.25  # Article 28(1)(a): at least 25 %
REBUILD_DAYS = 30
STRESSED_WEIGHT = 0.25  # Article 28(1)(b): at least 25 %
FLOOR_LOOKBACK_DAYS = 3650  # Article 28(1)(c): ten years
PROCYCLICALITY_DAYS = (1, 5, 30)
CALL_DAYS = 30
STORM_FOLLOW_DAYS = 5
FULL_SIZE_MWH_PER_DAY = 936.0
EXPOSURE_WINDOW_DAYS = 2
BASE_RULE = CollateralRule(
    "Risk-based 99 %, daily (no dampener)",
    "the 99th-percentile 2-day loss per MWh of the riskiest hub position over the trailing "
    "365 visible days, never below $12",
    coverage_level=0.99,
    reset="daily",
)
FLOOR_RULE = CollateralRule(
    "ten-year lookback", "", coverage_level=0.99, reset="daily", lookback_days=FLOOR_LOOKBACK_DAYS
)
QUESTION = (
    "A risk-based collateral rule covers 99 % of losses but can multiply what a trader must "
    "post within a month, right after losses. Do the anti-procyclicality tools EU law requires "
    "of clearing houses keep the coverage and remove the spikes?"
)
ANCHORS = (
    "Commission Delegated Regulation (EU) No 153/2013, Article 28(1): a clearing house uses at "
    "least one of (a) a 25 % buffer that can be drawn down, (b) at least 25 % weight on "
    "stressed observations, (c) a floor at the margin of a ten-year lookback.",
    "Murphy, Vasios & Vause (2014), Bank of England Financial Stability Paper 29: peak-to-trough "
    "and n-day procyclicality measures.",
    "2022: collateral at Nasdaq Clearing's Nordic power market rose from about SEK 25 billion to "
    "180 billion; Sweden and Finland offered state guarantees to utilities.",
)
ASSUMPTIONS = (
    "The same population and trading as the credit laboratory (P2): 16 single-hub positions, "
    "the founders and 200 random traders, each posting exactly what the rule asks.",
    "The buffer refills over about 30 days once drawn down (an assumption; the regulation "
    "leaves it to the clearing house).",
    "Stressed weighting is approximated as 75 % of the current margin plus 25 % of the highest "
    "margin so far.",
    "Traders bid the same whatever the rule (partial equilibrium); hubs only; the evolution "
    "period only.",
)


def buffered(base, buffer_fraction=BUFFER_FRACTION, rebuild_days=REBUILD_DAYS):
    """Tool (a): a buffer kept in calm times and drawn down when the base rises."""
    base = np.asarray(base, dtype=float)
    growth = (1 + buffer_fraction) ** (1 / rebuild_days)
    charged = np.empty_like(base)
    previous = (1 + buffer_fraction) * base[0]
    for day, value in enumerate(base):
        charged[day] = max(value, min((1 + buffer_fraction) * value, previous * growth))
        previous = charged[day]
    return charged


def stress_weighted(base, weight=STRESSED_WEIGHT):
    """Tool (b): (1 − w)·base + w·(the highest base so far)."""
    base = np.asarray(base, dtype=float)
    return (1 - weight) * base + weight * np.maximum.accumulate(base)


def floored(base, floor):
    """Tool (c): never below the floor (the ten-year-lookback margin)."""
    return np.maximum(np.asarray(base, dtype=float), np.asarray(floor, dtype=float))


def peak_to_trough(mpd):
    """The highest MPD over the lowest (1 = a constant margin)."""
    mpd = np.asarray(mpd, dtype=float)
    return float(mpd.max() / mpd.min()) if mpd.min() > 0 else math.inf


def storm_calls(mpd, days, events):
    """For each shock window in the period: MPD 5 days after it ÷ MPD the day before it began."""
    ordinals = np.array([day.toordinal() for day in days])
    calls = {}
    for label, (first, last) in events.items():
        before = int(np.searchsorted(ordinals, datetime.date.fromisoformat(first).toordinal())) - 1
        after = int(np.searchsorted(ordinals, datetime.date.fromisoformat(last).toordinal()))
        after += STORM_FOLLOW_DAYS
        if before < 0 or after >= len(days):
            continue
        calls[label] = float(mpd[after] / mpd[before])
    return calls


def procyclicality_measures(mpd, days, events):
    """Every procyclicality measure of one MPD series (see the module docstring)."""
    mpd = np.asarray(mpd, dtype=float)
    call_usd, call_day = 0.0, None
    if len(mpd) > CALL_DAYS:
        rises = mpd[CALL_DAYS:] - mpd[:-CALL_DAYS]
        worst = int(np.argmax(rises))
        if rises[worst] > 0:
            call_usd = float(rises[worst]) * FULL_SIZE_MWH_PER_DAY * EXPOSURE_WINDOW_DAYS
            call_day = days[worst + CALL_DAYS].isoformat()
    return {
        "peak_to_trough": peak_to_trough(mpd),
        "largest_rise": {
            f"{days_count}": largest_rise(mpd, days_count) for days_count in PROCYCLICALITY_DAYS
        },
        "largest_30_day_call_usd": call_usd,
        "largest_30_day_call_day": call_day,
        "storm_calls": storm_calls(mpd, days, events),
    }


def dampened_tables(days, reference_loss_per_mwh, first, end):
    """{rule name: (CollateralRule, MPD on study days first … end−1)} for every rule tested.

    Each series is computed on the whole market history and sliced, so every value is point
    in time (as in `credit_laboratory.rule_tables`).
    """
    base, _ = mpd_by_day(BASE_RULE, days, reference_loss_per_mwh)
    floor, _ = mpd_by_day(FLOOR_RULE, days, reference_loss_per_mwh)
    annual_rule = CollateralRule(
        "Risk-based 99 %, reset each May 1",
        "the same quantile, set once a year as the tariff's MPD is",
        coverage_level=0.99,
    )
    annual, _ = mpd_by_day(annual_rule, days, reference_loss_per_mwh)
    long_memory_rule = CollateralRule(
        "Ten-year 99 %, reset each May 1",
        "the same quantile over the previous ten years, set once a year: slow, and point in time",
        coverage_level=0.99,
        lookback_days=FLOOR_LOOKBACK_DAYS,
    )
    long_memory, _ = mpd_by_day(long_memory_rule, days, reference_loss_per_mwh)
    count = len(days)
    series = {
        "MISO today": (
            CollateralRule("MISO today", "the $12 floor every year (estimate)", is_current=True),
            np.full(count, 12.0),
        ),
        "Floor $48": (
            CollateralRule("Floor $48", "a fixed $48 floor", floor_usd_per_mwh=48.0),
            np.full(count, 48.0),
        ),
        annual_rule.name: (annual_rule, annual),
        long_memory_rule.name: (long_memory_rule, long_memory),
        BASE_RULE.name: (BASE_RULE, base),
        "(a) 25 % buffer": (
            dataclass_named(
                BASE_RULE,
                "(a) 25 % buffer",
                "the base with a 25 % buffer drawn down as it rises, refilled over 30 days",
            ),
            buffered(base),
        ),
        "(b) 25 % stressed weight": (
            dataclass_named(
                BASE_RULE,
                "(b) 25 % stressed weight",
                "75 % of the base plus 25 % of the highest base so far",
            ),
            stress_weighted(base),
        ),
        "(c) ten-year floor": (
            dataclass_named(
                BASE_RULE,
                "(c) ten-year floor",
                "the base, never below the same quantile over ten years of visible days",
            ),
            floored(base, floor),
        ),
        "(a) + (c)": (
            dataclass_named(BASE_RULE, "(a) + (c)", "the buffer on top of the ten-year floor"),
            buffered(floored(base, floor)),
        ),
    }
    return {name: (rule, values[first:end]) for name, (rule, values) in series.items()}


def dataclass_named(rule, name, description):
    """A copy of a CollateralRule with a new name and description."""
    return dataclasses.replace(rule, name=name, description=description)


def pareto_efficient_many(points):
    """True where no other point is ≤ in every objective and < in one (lower is better)."""
    flags = []
    for point in points:
        is_dominated = any(
            all(other <= own for other, own in zip(candidate, point, strict=True))
            and any(other < own for other, own in zip(candidate, point, strict=True))
            for candidate in points
        )
        flags.append(not is_dominated)
    return flags


def monthly_peaks(mpd, days):
    """[(YYYY-MM, highest MPD that month)] for the chart."""
    peaks = {}
    for value, day in zip(mpd, days, strict=True):
        key = day.strftime("%Y-%m")
        peaks[key] = max(peaks.get(key, 0.0), float(value))
    return list(peaks.items())


def run_margin_study(evaluator, random_count=200, seed=1):
    """The whole study on an evaluator's market: a JSON-ready dict (summary statistics only).

    Example (synthetic demo data, a small population):
        >>> from evobots.qd.evaluation import Evaluator
        >>> study = run_margin_study(Evaluator.synthetic(days=1300, seed=3), random_count=2)
        >>> [row["name"] for row in study["rules"]][:3]
        ['MISO today', 'Floor $48', 'Risk-based 99 %, reset each May 1']
    """
    from evobots.assess.report_card import EVENT_CALENDAR

    market = evaluator.market
    start = max(market.day_index(STUDY_FIRST_DAY), MINIMUM_HISTORY_DAYS)
    end = len(market.days)
    days = tuple(market.days[start:end])
    check_study_days(days)
    records = reference_records(evaluator, start, end) + genome_records(
        evaluator, population_genomes(evaluator, random_count, seed), start, end
    )
    tables = dampened_tables(market.days, reference_daily_loss_per_mwh(market), start, end)
    periods = study_periods()
    events = {label: (first, last) for label, (first, last, _) in EVENT_CALENDAR.items()}
    rows = []
    for name, (rule, mpd) in tables.items():
        coverage = evaluate_rule(rule, records, days, mpd, np.full(len(mpd), np.nan), periods)
        coverage.pop("traders")
        rows.append(
            {
                **coverage,
                "name": name,
                "procyclicality": procyclicality_measures(mpd, days, events),
                "monthly_peaks": monthly_peaks(mpd, days),
            }
        )
    points = [
        (
            row["breach_rate"],
            row["procyclicality"]["largest_rise"]["30"],
            row["collateral_usd_per_mwh_of_limit"],
        )
        for row in rows
    ]
    for row, flag in zip(rows, pareto_efficient_many(points), strict=True):
        row["is_efficient"] = flag
    population = {}
    for record in records:
        population[record.group] = population.get(record.group, 0) + 1
    return {
        "question": QUESTION,
        "anchors": list(ANCHORS),
        "assumptions": list(ASSUMPTIONS),
        "source": market.source,
        "study": {
            "first_day": days[0].isoformat(),
            "last_day": days[-1].isoformat(),
            "days": len(days),
        },
        "population": population,
        "random_seed": seed,
        "rules": rows,
    }
