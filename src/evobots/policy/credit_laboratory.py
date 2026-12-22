"""P2, the credit-policy laboratory: MISO's collateral for virtual bids, backtested as a risk model.

The question (`docs/policy_track_proposal.md` §4, P2): does the collateral MISO asks of a
virtual trader cover the losses it is meant to cover, and what would a trader's default cost
the other members under other rules?

**MISO's rule** (Attachment L §IV.A; `docs/market_rules.md` §4.1): collateral is
DMWhL × MPD × VMEW, the daily Virtual MWh Limit times the MPD ($/MWh, never below the $12
floor) times the 2-day exposure window. It is the buffer for losses run up before MISO has
settled them.

**The test** (`docs/maths.md` §8):
- Each trader's history is cut into consecutive blocks of VMEW days.
- In block b the trader posts C_b = (its largest daily submitted MWh in the block) × MPD × VMEW.
  That is exactly what the tariff asks, so the trader is the thinnest legal entity.
- It loses L_b = −(the sum of its daily P&L in the block).
- A **breach** is L_b > C_b. The breach rate is the rule's value-at-risk exceedance rate. It is
  judged against the clearing-house standard of at least 99 % coverage (CPMI-IOSCO PFMI
  Principle 6; 17 CFR §39.13 for CFTC clearing organizations) by O5's Kupiec and Christoffersen
  tests. MISO is not bound by that standard; it is the yardstick.
- The **unsecured loss** is max(0, L_b − C_b − K): what other members absorb if the trader
  defaults with K dollars of other loss-absorbing capital (K = 0: a shell company, as GreenHat
  was; K = $1M: the net-worth route of MISO's minimum capitalisation, `market_rules.md` §5).

**Rules compared** (`STANDARD_RULES`): MPD floors, longer exposure windows (a collateral call
takes time to be met), and a **risk-based MPD**. The risk-based MPD is the 99th percentile of the
VMEW-day loss per MWh of the riskiest single-hub, single-direction position. That keeps the
tariff's "highest differential" idea, at the 99th percentile instead of the 50th. It is taken
from the previous April–March, reset each May 1 as the tariff's MPD is, or updated daily from
days up to D − 6 (procyclical).

**Assumptions** (every report states them):
- traders bid the same whatever the rule (partial equilibrium);
- losses are price and the estimated fees;
- virtual bids only (no FTRs);
- the evolution period only: the sealed year is never read.

Example (a four-day toy record, $12 floor, 2-day window):
    >>> record = TradingRecord(
    ...     "toy", "reference", tuple(range(6)),
    ...     np.array([-10.0, -40.0, 5.0, -100.0, 0.0, 0.0]),
    ...     np.array([1.0, 1.0, 1.0, 1.0, 0.0, 0.0]),
    ... )
    >>> blocks = exposure_blocks(record, np.full(6, 12.0), window_days=2)
    >>> blocks.loss_usd.tolist(), blocks.collateral_usd.tolist()
    ([50.0, 95.0], [24.0, 24.0])
    >>> blocks.unsecured_usd(0.0).tolist(), blocks.unsecured_usd(60.0).tolist()
    ([26.0, 71.0], [0.0, 11.0])
"""

import dataclasses
import datetime
import math
import warnings

import numpy as np

from evobots.config.capital import MINIMUM_MPD_USD_PER_MWH, VIRTUAL_EXPOSURE_WINDOW_DAYS
from evobots.data.periods import EVOLUTION_LAST_DAY, touches_holdout
from evobots.orfe.risk import (
    acerbi_szekely_test,
    christoffersen_significance,
    kupiec_significance,
)

STANDARD_COVERAGE = 0.99  # PFMI Principle 6 and 17 CFR §39.13: at least 99 % coverage
VISIBLE_LAG_DAYS = 6  # final RT prices are known through D − 6 (§7.2)
DAILY_TRAILING_DAYS = 365
DAILY_MINIMUM_BLOCKS = 90
ANNUAL_MINIMUM_BLOCKS = 300  # a reset needs most of a year of history; before that, the floor
RESET_MONTH = 5  # the tariff's MPD is assessed in April and applies from May 1
MINIMUM_TESTED_BLOCKS = 100  # a trader needs this many trading blocks for its own tests
SIGNIFICANCE = 0.05
NET_WORTH_ROUTE_USD = 1_000_000.0  # Attachment L: $1M net worth (or $5M assets)
OTHER_CAPITAL_LEVELS_USD = (0.0, NET_WORTH_ROUTE_USD)
DAYS_PER_YEAR = 365.25
MWH_PER_GWH = 1000.0
PROCYCLICALITY_DAYS = 30


@dataclasses.dataclass(frozen=True)
class TradingRecord:
    """One trader's daily trading, as the simulator settled it.

    Attributes:
        name: what reports call it.
        group: "reference", "founder", "random" or "elite".
        days: the operating days (datetime.date in real use).
        daily_pnl_usd: P&L after fees, one value per day.
        submitted_mwh: MWh bid (cleared or not) each day: what the Virtual MWh Limit counts.
        negative_equity_usd: how far below zero its equity fell when it ran out of money
            (a loss nobody collateralised or paid), USD.
    """

    name: str
    group: str
    days: tuple
    daily_pnl_usd: np.ndarray
    submitted_mwh: np.ndarray
    negative_equity_usd: float = 0.0


@dataclasses.dataclass(frozen=True)
class CollateralRule:
    """A collateral rule for virtual bids: collateral = limit MWh × MPD × window days.

    Attributes:
        name: short label.
        description: one plain sentence.
        floor_usd_per_mwh: the minimum MPD ($12 in the tariff).
        exposure_window_days: VMEW, the days of losses the collateral covers (2 in the tariff).
        coverage_level: None for a fixed MPD (the floor); else the quantile of the risk-based
            MPD (0.99 = covers 99 % of past blocks of the riskiest position).
        reset: "annual" (each May 1 from the previous April–March, as the tariff) or "daily".
        is_current: True for the rule the simulator uses (the $12 floor every year).
        lookback_days: how many days of visible blocks the quantile uses: for "daily", the
            trailing days to D − 6; for "annual", whole years April → March (365 = the
            previous year, as the tariff; 3,650 = ten years, `policy.margin_dampeners`).
    """

    name: str
    description: str
    floor_usd_per_mwh: float = MINIMUM_MPD_USD_PER_MWH
    exposure_window_days: int = VIRTUAL_EXPOSURE_WINDOW_DAYS
    coverage_level: float | None = None
    reset: str = "annual"
    is_current: bool = False
    lookback_days: int = DAILY_TRAILING_DAYS


STANDARD_RULES = (
    CollateralRule(
        "MISO today",
        "the $12 floor every year (MISO's published MPDs were not found; estimate) × 2 days",
        is_current=True,
    ),
    CollateralRule("Floor $6", "half the floor", floor_usd_per_mwh=6.0),
    CollateralRule("Floor $24", "twice the floor", floor_usd_per_mwh=24.0),
    CollateralRule("Floor $48", "four times the floor", floor_usd_per_mwh=48.0),
    CollateralRule("Floor $96", "eight times the floor", floor_usd_per_mwh=96.0),
    CollateralRule("$12 × 1 day", "the floor over a 1-day window", exposure_window_days=1),
    CollateralRule(
        "$12 × 4 days",
        "the floor over 4 days: the 2-day window plus 2 days to meet a collateral call",
        exposure_window_days=4,
    ),
    CollateralRule(
        "Risk-based 99 %",
        "the 99th-percentile 2-day loss per MWh of the riskiest hub position, reset each May 1, "
        "never below $12",
        coverage_level=0.99,
    ),
    CollateralRule(
        "Risk-based 99 %, no floor",
        "the same without the $12 floor",
        floor_usd_per_mwh=0.0,
        coverage_level=0.99,
    ),
    CollateralRule(
        "Risk-based 99.9 %",
        "the 99.9th percentile, reset each May 1, never below $12",
        coverage_level=0.999,
    ),
    CollateralRule(
        "Risk-based 99 %, daily",
        "the 99th percentile of the trailing 365 visible days, updated daily, never below $12",
        coverage_level=0.99,
        reset="daily",
    ),
)


@dataclasses.dataclass(frozen=True)
class ExposureBlocks:
    """A record cut into exposure blocks (only blocks with bids are kept).

    Attributes:
        first_position: index of each block's first day in the record.
        loss_usd: L_b, the block's loss (negative for a gain).
        collateral_usd: C_b, the collateral the rule asks for.
        largest_daily_mwh: the block's largest daily submitted MWh (its limit).
        expected_shortfall_usd: the rule's expected loss beyond C_b, scaled like C_b (NaN for
            a fixed MPD, which forecasts no tail).
    """

    first_position: np.ndarray
    loss_usd: np.ndarray
    collateral_usd: np.ndarray
    largest_daily_mwh: np.ndarray
    expected_shortfall_usd: np.ndarray

    def is_breach(self):
        """Blocks whose loss exceeded the collateral."""
        return self.loss_usd > self.collateral_usd

    def unsecured_usd(self, other_capital_usd):
        """Loss beyond collateral and K dollars of other capital, per block (USD)."""
        return np.maximum(0.0, self.loss_usd - self.collateral_usd - other_capital_usd)


def exposure_blocks(record, mpd_usd_per_mwh, window_days, expected_shortfall_usd_per_mwh=None):
    """Cut a record into consecutive blocks of `window_days` and price each one's collateral.

    Args:
        record: a TradingRecord.
        mpd_usd_per_mwh: the MPD in force on each record day.
        window_days: VMEW; a final partial block is dropped.
        expected_shortfall_usd_per_mwh: the rule's tail forecast per MWh-day, or None.

    Returns:
        ExposureBlocks.
    """
    count = len(record.days) // window_days
    span = count * window_days
    pnl = np.nan_to_num(np.asarray(record.daily_pnl_usd[:span], dtype=float))
    mwh = np.nan_to_num(np.asarray(record.submitted_mwh[:span], dtype=float))
    loss = -pnl.reshape(count, window_days).sum(axis=1)
    largest = mwh.reshape(count, window_days).max(axis=1)
    first = np.arange(count) * window_days
    collateral = largest * np.asarray(mpd_usd_per_mwh, dtype=float)[first] * window_days
    if expected_shortfall_usd_per_mwh is None:
        shortfall = np.full(count, np.nan)
    else:
        tail = np.asarray(expected_shortfall_usd_per_mwh, dtype=float)[first]
        shortfall = largest * tail * window_days
    kept = largest > 0
    return ExposureBlocks(first[kept], loss[kept], collateral[kept], largest[kept], shortfall[kept])


def reference_daily_loss_per_mwh(market):
    """(days, 2 × hubs) daily loss per MWh of a 24-hour position at one hub on one side.

    Columns 0 … hubs−1 are INC (loses RT − DA), the rest DEC (loses DA − RT); the daily value
    is the mean over hours with both prices, NaN on a day without any.

    Example:
        >>> from evobots.simulate.market import synthetic_hub_market
        >>> losses = reference_daily_loss_per_mwh(synthetic_hub_market(days=30, seed=1))
        >>> losses.shape, bool(np.allclose(losses[:, :8], -losses[:, 8:]))
        ((30, 16), True)
    """
    spread = np.asarray(market.real_time, dtype=float) - np.asarray(market.day_ahead, dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # days without any price: NaN
        inc_loss = np.nanmean(spread, axis=1)
    return np.concatenate([inc_loss, -inc_loss], axis=1)


def rolling_block_losses(daily_loss, window_days):
    """Sum over each run of `window_days` days ending on each day (NaN days count 0).

    Returns an array of the same shape; the first window_days − 1 rows are NaN.
    """
    values = np.nan_to_num(np.asarray(daily_loss, dtype=float))
    totals = np.full(values.shape, np.nan)
    cumulative = np.cumsum(values, axis=0)
    totals[window_days - 1 :] = cumulative[window_days - 1 :]
    totals[window_days:] -= cumulative[:-window_days]
    return totals


def tail_per_mwh_day(block_losses, level, window_days):
    """(MPD candidate, expected shortfall) per MWh-day from a sample of block losses.

    The worst column (position) sets both, as the tariff's MPD takes the highest differential.
    """
    quantiles = np.nanquantile(block_losses, level, axis=0)
    worst = int(np.nanargmax(quantiles))
    column = block_losses[:, worst]
    column = column[~np.isnan(column)]
    tail = column[column >= quantiles[worst]]
    shortfall = float(tail.mean()) if len(tail) else float(quantiles[worst])
    return float(quantiles[worst]) / window_days, shortfall / window_days


def mpd_by_day(rule, days, reference_loss_per_mwh):
    """(MPD in $/MWh, expected shortfall per MWh-day) in force on each day under a rule.

    A fixed rule gives its floor every day and no tail forecast (NaN). A risk-based rule uses
    only blocks whose last day is visible: for "annual", the previous April 1 … March 31,
    applied May 1 … April 30; for "daily", the trailing `lookback_days` (365) ending at D − 6
    (with less history, all of it from 90 days on). Before enough
    history exists the floor applies (and the tail forecast is NaN).
    """
    count = len(days)
    mpd = np.full(count, float(rule.floor_usd_per_mwh))
    shortfall = np.full(count, np.nan)
    if rule.coverage_level is None:
        return mpd, shortfall
    window = rule.exposure_window_days
    blocks = rolling_block_losses(reference_loss_per_mwh, window)
    if rule.reset == "daily":
        for position in range(count):
            newest = position - VISIBLE_LAG_DAYS
            oldest = max(window - 1, newest - rule.lookback_days + 1)
            if newest - oldest + 1 < DAILY_MINIMUM_BLOCKS:
                continue
            candidate, tail = tail_per_mwh_day(
                blocks[oldest : newest + 1], rule.coverage_level, window
            )
            mpd[position] = max(rule.floor_usd_per_mwh, candidate)
            shortfall[position] = max(tail, mpd[position])
        return mpd, shortfall
    ordinals = np.array([day.toordinal() for day in days])
    for year in range(days[0].year, days[-1].year + 1):
        applies = datetime.date(year, RESET_MONTH, 1)
        years_back = max(1, round(rule.lookback_days / 365))
        estimation = (ordinals >= datetime.date(year - years_back, 4, 1).toordinal()) & (
            ordinals <= datetime.date(year, 3, 31).toordinal()
        )
        estimation[: window - 1] = False
        if estimation.sum() < ANNUAL_MINIMUM_BLOCKS:
            continue
        candidate, tail = tail_per_mwh_day(blocks[estimation], rule.coverage_level, window)
        period = (ordinals >= applies.toordinal()) & (
            ordinals < datetime.date(year + 1, RESET_MONTH, 1).toordinal()
        )
        mpd[period] = max(rule.floor_usd_per_mwh, candidate)
        shortfall[period] = max(tail, mpd[period][0]) if period.any() else np.nan
    return mpd, shortfall


def records_from_settlement(name, group, result):
    """A TradingRecord from a SettlementResult (unpaid loss: equity below zero at death)."""
    negative = 0.0
    if result.death_index is not None:
        negative = max(0.0, -float(result.equity_usd[result.death_index]))
    return TradingRecord(
        name,
        group,
        tuple(result.days),
        np.asarray(result.daily_pnl_usd, dtype=float),
        np.asarray(result.submitted_mwh, dtype=float),
        negative,
    )


def check_study_days(days):
    """Refuse any record that reaches the sealed year or past the evolution period."""
    if touches_holdout(days[0], days[-1]) or days[-1] > EVOLUTION_LAST_DAY:
        raise ValueError("the credit laboratory uses the evolution period only (≤ 2025-09-21)")


def trader_statistics(blocks, level=STANDARD_COVERAGE, tail_level=None):
    """One trader's breach count, rate and tests (tests need MINIMUM_TESTED_BLOCKS blocks).

    With `tail_level` (a risk-based rule's quantile) and a tail forecast, Acerbi and Székely's
    Z₂ test of expected shortfall is added. In this loss convention Z₂ is near 0 when the
    forecast tail is right and positive when losses beyond the collateral are worse than
    forecast; its significance (`orfe.risk.acerbi_szekely_test`) is the share of statistics
    simulated under the forecast that are at least as large (small = the tail is
    under-forecast).
    """
    breaches = blocks.is_breach().astype(int)
    count = len(breaches)
    statistics = {
        "blocks": count,
        "breaches": int(breaches.sum()),
        "breach_rate": float(breaches.mean()) if count else math.nan,
        "kupiec": math.nan,
        "christoffersen_independence": math.nan,
        "christoffersen_coverage": math.nan,
        "worst_loss_to_collateral": math.nan,
        "tail_test_statistic": math.nan,
        "tail_test_significance": math.nan,
    }
    if count:
        ratios = blocks.loss_usd / np.maximum(blocks.collateral_usd, 1e-9)
        statistics["worst_loss_to_collateral"] = float(ratios.max())
    if count >= MINIMUM_TESTED_BLOCKS:
        statistics["kupiec"] = kupiec_significance(breaches, 1 - level)
        independence, coverage = christoffersen_significance(breaches, 1 - level)
        statistics["christoffersen_independence"] = independence
        statistics["christoffersen_coverage"] = coverage
        has_tail = tail_level is not None and not np.isnan(blocks.expected_shortfall_usd).all()
        if has_tail:
            usable = ~np.isnan(blocks.expected_shortfall_usd)
            statistic, significance = acerbi_szekely_test(
                blocks.loss_usd[usable],
                blocks.collateral_usd[usable],
                blocks.expected_shortfall_usd[usable],
                tail_level,
            )
            statistics["tail_test_statistic"] = statistic
            statistics["tail_test_significance"] = significance
    return statistics


def fails_standard(statistics, level=STANDARD_COVERAGE):
    """True when a trader breaches more than 1 − level and Kupiec rejects at 5 %."""
    return bool(
        statistics["blocks"] >= MINIMUM_TESTED_BLOCKS
        and statistics["breach_rate"] > 1 - level
        and statistics["kupiec"] < SIGNIFICANCE
    )


def evaluate_rule(rule, records, days, mpd, shortfall, periods):
    """Every number of one rule over a population (see `credit_laboratory`).

    Args:
        rule: a CollateralRule.
        records: TradingRecords, all on `days`.
        days: the study days (datetime.date).
        mpd: the MPD in force on each study day ($/MWh).
        shortfall: the rule's tail forecast per MWh-day on each study day (NaN for none).
        periods: {label: (first ISO day, last ISO day)}.
    """
    window = rule.exposure_window_days
    years = len(days) / DAYS_PER_YEAR
    per_trader = []
    pooled = {"loss": [], "collateral": [], "largest": [], "first_day": [], "trader": []}
    for index, record in enumerate(records):
        if len(record.days) != len(days):
            raise ValueError(f"{record.name}: every record must cover the study days")
        blocks = exposure_blocks(record, mpd, window, shortfall)
        is_tail_tested = rule.coverage_level is not None and record.group in DETAILED_GROUPS
        statistics = trader_statistics(
            blocks, tail_level=rule.coverage_level if is_tail_tested else None
        )
        statistics.update(name=record.name, group=record.group)
        per_trader.append(statistics)
        pooled["loss"].append(blocks.loss_usd)
        pooled["collateral"].append(blocks.collateral_usd)
        pooled["largest"].append(blocks.largest_daily_mwh)
        pooled["first_day"].append(blocks.first_position)
        pooled["trader"].append(np.full(len(blocks.loss_usd), index))
    loss, collateral, largest, first_day, trader = (
        np.concatenate(pooled[key]) if pooled[key] else np.zeros(0)
        for key in ("loss", "collateral", "largest", "first_day", "trader")
    )
    first_day = first_day.astype(int)
    trader = trader.astype(int)
    breach = loss > collateral
    submitted_gwh = sum(float(np.nansum(record.submitted_mwh)) for record in records) / MWH_PER_GWH
    unsecured = {}
    for other_capital in OTHER_CAPITAL_LEVELS_USD:
        amounts = np.maximum(0.0, loss - collateral - other_capital)
        worst = int(np.argmax(amounts)) if len(amounts) else 0
        has_worst = bool(len(amounts) and amounts[worst] > 0)
        unsecured[f"{other_capital:.0f}"] = {
            "other_capital_usd": other_capital,
            "events": int((amounts > 0).sum()),
            "usd_per_year": float(amounts.sum() / years) if years else 0.0,
            "usd_per_gwh_submitted": float(amounts.sum() / submitted_gwh) if submitted_gwh else 0.0,
            "worst_usd": float(amounts[worst]) if has_worst else 0.0,
            "worst_trader": records[trader[worst]].name if has_worst else None,
            "worst_day": days[first_day[worst]].isoformat() if has_worst else None,
        }
    tested = [row for row in per_trader if row["blocks"] >= MINIMUM_TESTED_BLOCKS]
    rates = np.array([row["breach_rate"] for row in tested]) if tested else np.zeros(0)
    groups = {}
    for group in sorted({record.group for record in records}):
        members = [position for position, record in enumerate(records) if record.group == group]
        selected = np.isin(trader, members)
        groups[group] = {
            "traders": len(members),
            "blocks": int(selected.sum()),
            "breach_rate": float(breach[selected].mean()) if selected.any() else math.nan,
        }
    by_period = {}
    block_ordinals = np.array([days[position].toordinal() for position in first_day], dtype=int)
    total_unsecured = float(np.maximum(0.0, loss - collateral).sum())
    for label, (first, last) in periods.items():
        inside = (block_ordinals >= datetime.date.fromisoformat(first).toordinal()) & (
            block_ordinals <= datetime.date.fromisoformat(last).toordinal()
        )
        period_unsecured = float(np.maximum(0.0, loss[inside] - collateral[inside]).sum())
        by_period[label] = {
            "first_day": first,
            "last_day": last,
            "blocks": int(inside.sum()),
            "breach_rate": float(breach[inside].mean()) if inside.any() else math.nan,
            "unsecured_usd": period_unsecured,
            "unsecured_share": period_unsecured / total_unsecured if total_unsecured else 0.0,
        }
    collateral_per_mwh = collateral / largest if len(largest) else np.zeros(0)
    return {
        "name": rule.name,
        "description": rule.description,
        "is_current": rule.is_current,
        "floor_usd_per_mwh": rule.floor_usd_per_mwh,
        "exposure_window_days": window,
        "coverage_level": rule.coverage_level,
        "reset": rule.reset if rule.coverage_level is not None else None,
        "mpd_usd_per_mwh": {
            "mean": float(np.mean(mpd)),
            "min": float(np.min(mpd)),
            "max": float(np.max(mpd)),
            "largest_30_day_rise": largest_rise(mpd, PROCYCLICALITY_DAYS),
        },
        "collateral_usd_per_mwh_of_limit": float(np.mean(collateral_per_mwh))
        if len(collateral_per_mwh)
        else math.nan,
        "trader_blocks": int(len(loss)),
        "breach_rate": float(breach.mean()) if len(breach) else math.nan,
        "tested_traders": len(tested),
        "share_failing_standard": float(np.mean([fails_standard(row) for row in tested]))
        if tested
        else math.nan,
        "trader_breach_rate": {
            "median": float(np.median(rates)) if len(rates) else math.nan,
            "p90": float(np.percentile(rates, 90)) if len(rates) else math.nan,
            "max": float(rates.max()) if len(rates) else math.nan,
        },
        "groups": groups,
        "unsecured": unsecured,
        "periods": by_period,
        "traders": per_trader,
    }


def largest_rise(values, days):
    """The largest ratio of a value to the value `days` earlier (1.0 for a constant).

    How much a collateral rule can raise what a trader must post within a month, usually
    right after a loss: the procyclicality that risk-based margins are criticised for.

    Example:
        >>> largest_rise(np.array([12.0, 12.0, 30.0, 24.0]), 2)
        2.5
    """
    values = np.asarray(values, dtype=float)
    later, earlier = values[days:], values[:-days]
    usable = earlier > 0  # a zero MPD (no floor, no history yet) has no ratio
    if len(values) <= days or not usable.any():
        return 1.0
    return float(np.max(later[usable] / earlier[usable]))


def pareto_efficient(points):
    """For (cost, harm) pairs: True where no other pair is ≤ in both and < in one.

    Example:
        >>> pareto_efficient([(1, 5), (2, 2), (3, 2), (4, 0)])
        [True, True, False, True]
    """
    flags = []
    for cost, harm in points:
        is_dominated = any(
            other_cost <= cost and other_harm <= harm and (other_cost < cost or other_harm < harm)
            for other_cost, other_harm in points
        )
        flags.append(not is_dominated)
    return flags


def rule_tables(rules, market_days, reference_loss_per_mwh, first, end):
    """{rule name: (MPD, tail forecast)} on study days first … end−1, computed on all history.

    The risk-based MPD needs the year before the study's first May 1; computing it on the
    whole market and slicing keeps every value point in time (a value on day d uses only
    blocks visible by d).
    """
    tables = {}
    for rule in rules:
        mpd, shortfall = mpd_by_day(rule, market_days, reference_loss_per_mwh)
        tables[rule.name] = (mpd[first:end], shortfall[first:end])
    return tables


def credit_laboratory(records, days, tables, periods, rules=STANDARD_RULES):
    """Every rule over every record: breaches, tests, unsecured losses and the frontier.

    Args:
        records: TradingRecords on the study days.
        days: those days (datetime.date), all in the evolution period.
        tables: `rule_tables` output for the same days.
        periods: {label: (first ISO day, last ISO day)} for the period tables.
        rules: CollateralRules.

    Returns:
        {"rules": [...], "frontier": [...], "career": {...}} (see `evaluate_rule`).
    """
    check_study_days(days)
    evaluated = [evaluate_rule(rule, records, days, *tables[rule.name], periods) for rule in rules]
    points = [
        (row["collateral_usd_per_mwh_of_limit"], row["unsecured"]["0"]["usd_per_gwh_submitted"])
        for row in evaluated
    ]
    frontier = [
        {
            "name": row["name"],
            "collateral_usd_per_mwh_of_limit": cost,
            "unsecured_usd_per_gwh": harm,
            "is_efficient": flag,
        }
        for row, (cost, harm), flag in zip(evaluated, points, pareto_efficient(points), strict=True)
    ]
    defaulted = [record for record in records if record.negative_equity_usd > 0]
    return {
        "rules": evaluated,
        "frontier": frontier,
        "career": {
            "traders": len(records),
            "ran_out_of_money_below_zero": len(defaulted),
            "unpaid_beyond_equity_usd": float(
                sum(record.negative_equity_usd for record in defaulted)
            ),
        },
    }


# ----- the population and a full study -----

STUDY_FIRST_DAY = datetime.date(2006, 5, 1)  # the first May 1 with a full year of history
MINIMUM_HISTORY_DAYS = 365  # days before the study for features and the sizing estimate
ERAS = {
    "2006-05 → 2008-10 (no RSG on virtual supply)": ("2006-05-01", "2008-10-31"),
    "2008-11 → 2011-03 (RSG charged on virtual supply)": ("2008-11-01", "2011-03-31"),
    "2011-04 → 2015 (lower RSG)": ("2011-04-01", "2015-12-31"),
    "2016 → 2020": ("2016-01-01", "2020-12-31"),
    "2021 → 2025-09": ("2021-01-01", "2025-09-21"),
}
HEADLINE_RULES = ("MISO today", "Risk-based 99 %")
DETAILED_GROUPS = ("reference", "founder", "elite")
QUESTION = (
    "Does the collateral MISO asks of a virtual trader cover the losses it is meant to cover, "
    "and what would a trader's default cost the other members under other rules?"
)
STANDARD_NOTE = (
    "The yardstick is the clearing-house standard: margin covering at least 99 % of exposures "
    "(CPMI-IOSCO PFMI Principle 6; 17 CFR §39.13 for CFTC clearing organizations). MISO is not "
    "bound by it."
)
ASSUMPTIONS = (
    "A trader posts exactly what the rule asks (the thinnest legal entity) and bids the same "
    "whatever the rule (partial equilibrium).",
    "Collateral covers each block of VMEW days; a breach is a block loss above it.",
    "Losses are the simulator's P&L: price and estimated fees (Rates Factors file pending).",
    "The MPD is the $12 floor every year under today's rule, as in the simulator; MISO's "
    "published MPDs were not found (estimate).",
    "Virtual bids at the eight trading hubs only (Stage A); no FTRs.",
    "Evolution period only; the sealed year 2025-09-22 → 2026-09-21 is never read.",
)


def study_periods():
    """The era table and the shock windows of the G7 event calendar."""
    from evobots.assess.report_card import EVENT_CALENDAR

    periods = dict(ERAS)
    for label, (first, last, _) in EVENT_CALENDAR.items():
        periods[label] = (first, last)
    return periods


def account_rules_for(evaluator):
    """The project's default account (capital settings, no genome genes)."""
    from evobots.simulate.settlement import AccountRules

    capital = evaluator.capital
    return AccountRules(
        starting_capital_usd=capital.starting_capital_usd,
        daily_risk_budget_fraction=capital.daily_risk_budget_fraction,
        credit_share_fraction=capital.credit_share_fraction,
    )


def reference_records(evaluator, start, end):
    """Single-hub, single-direction full-size positions at every hub (16 records)."""
    from evobots.simulate.settlement import constant_decisions, settle

    market = evaluator.market
    records = []
    for side, label in ((-1, "INC"), (1, "DEC")):
        for hub_index, hub in enumerate(market.locations):
            decisions = constant_decisions(market, side, evaluator.caps_mw)
            others = [index for index in range(len(market.locations)) if index != hub_index]
            decisions.side[:, :, others] = 0
            result = settle(
                decisions, market, start, end, account_rules_for(evaluator), evaluator.cost_table
            )
            records.append(records_from_settlement(f"{label} at {hub}", "reference", result))
    return records


def genome_records(evaluator, named_genomes, start, end):
    """Records of genomes [(name, group, genome)] under their own account rules."""
    from evobots.simulate.settlement import settle

    records = []
    for name, group, genome in named_genomes:
        decisions = evaluator.decisions(genome, start, end)
        result = settle(
            decisions,
            evaluator.market,
            start,
            end,
            evaluator.account_rules(genome),
            evaluator.cost_table,
        )
        records.append(records_from_settlement(name, group, result))
    return records


def population_genomes(evaluator, random_count, seed, run_directory=None):
    """[(name, group, genome)]: the founders, random traders and (optionally) a run's elites."""
    from evobots.bots.founders import FOUNDERS
    from evobots.bots.random_trees import ConstantRanges
    from evobots.bots.variation import random_genome

    genomes = [(name, "founder", genome) for name, genome in FOUNDERS.items()]
    generator = np.random.Generator(np.random.PCG64(seed))
    ranges = ConstantRanges.from_summary(evaluator.constant_summary())
    genomes += [
        (f"random {number + 1:03d}", "random", random_genome(generator, ranges))
        for number in range(random_count)
    ]
    if run_directory is not None:
        from evobots.qd.run import Run

        run = Run.resume(run_directory, evaluator)
        genomes += [
            (elite.record.name or elite.record.trader_id, "elite", elite.genome)
            for elite in run.archive.values()
        ]
    return genomes


def run_credit_laboratory(evaluator, random_count=200, seed=1, run_directory=None):
    """The whole study on an evaluator's market: a JSON-ready dict (summary statistics only).

    Example (synthetic demo data, a small population):
        >>> from evobots.qd.evaluation import Evaluator
        >>> study = run_credit_laboratory(Evaluator.synthetic(days=1200, seed=3), random_count=2)
        >>> study["population"], [row["name"] for row in study["rules"]][:2]
        ({'reference': 16, 'founder': 7, 'random': 2}, ['MISO today', 'Floor $6'])
    """
    market = evaluator.market
    start = max(market.day_index(STUDY_FIRST_DAY), MINIMUM_HISTORY_DAYS)
    end = len(market.days)
    days = tuple(market.days[start:end])
    check_study_days(days)
    records = reference_records(evaluator, start, end) + genome_records(
        evaluator, population_genomes(evaluator, random_count, seed, run_directory), start, end
    )
    tables = rule_tables(
        STANDARD_RULES, market.days, reference_daily_loss_per_mwh(market), start, end
    )
    results = credit_laboratory(records, days, tables, study_periods())
    for row in results["rules"]:
        if row["name"] in HEADLINE_RULES:
            row["traders"] = [
                trader for trader in row["traders"] if trader["group"] in DETAILED_GROUPS
            ]
        else:
            del row["traders"]
    population = {}
    for record in records:
        population[record.group] = population.get(record.group, 0) + 1
    return {
        "question": QUESTION,
        "standard": STANDARD_NOTE,
        "assumptions": list(ASSUMPTIONS),
        "source": market.source,
        "study": {
            "first_day": days[0].isoformat(),
            "last_day": days[-1].isoformat(),
            "days": len(days),
        },
        "population": population,
        "random_seed": seed,
        **results,
    }
