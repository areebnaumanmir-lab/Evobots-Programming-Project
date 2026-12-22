"""P1, limits to arbitrage under each uplift regime: how much premium did each RSG rule leave?

The question (`docs/policy_track_proposal.md`, P1): FERC's rulings changed what MISO charges
virtual supply (INC offers) for revenue sufficiency guarantee (RSG) uplift three times. How did
each regime change the after-cost arbitrage open to a disciplined searcher, and how much of the
day-ahead premium did each leave?

**The regimes** (`docs/market_rules.md` §3.1; Birge, Hortaçsu, Mercadal & Pavlin 2018):
- **no RSG on virtuals**, 2005-04-01 → 2008-10-31;
- **high RSG**, 2008-11-01 → 2011-03-31: FERC ruled that virtual supply must pay, and the whole
  volume sold day-ahead counted as a deviation;
- **reformed RSG**, 2011-04-01 on: the charge was recomputed (the DDC) and fell sharply.

**Rates are labelled estimates** (`simulate.fees`) until MISO's *Market Settlements Rates
Factors* file arrives: DDC $0, $1.80 and $0.11/MWh by regime; DA RSG on net virtual demand
$0.05/MWh from 2008-11 (a placeholder); administration $0.0902/MWh. A sensitivity uses
$0.30/MWh for the reformed DDC.

**Method** (`docs/maths.md` §12):
1. **Event study** on the DA − RT premium of the hubs priced in every year (Illinois, Michigan,
   Minnesota), averaged over hours and hubs, by week:
   - a regime regression with Newey–West errors: premium on regime intercepts, step dummies
     for the confounders (MISO South 2013-12-19, extended LMP 2015-03-01, the bid-deadline
     change 2016-11-05), and controls (log Henry Hub gas, forecast degree-days, month);
   - **break dates found from the data**, not assumed: a Bai–Perron partial structural change
     model in the intercept with the controls' coefficients held common, the number of breaks
     chosen by BIC (and LWZ for comparison), at least 52 weeks per segment.
2. **Search-based limits to arbitrage.** Identical-budget MAP-Elites searches, each confined
   to one block of equal length (the high-RSG regime's 881 days): the last 881 days of the
   no-RSG regime, the high-RSG regime, and six consecutive blocks of the reformed regime. In
   each, the first 516 days train and the last 365 are an unseen year inside the regime. Per
   block: the best elite's deflated Sharpe ratio, the archive's probability of backtest
   overfitting (CSCV), the share of elites with a deflated Sharpe ≥ 0.95, the top elites'
   side (INC or DEC) and their result in the unseen year.
3. **Counterfactual rules.** Each block's top elites are re-scored on their own block under
   each regime's rates. Partial equilibrium: traders are price-takers.

**Assumptions:** traders do not move prices; the hubs only (the nodal store is not used); the
sealed year is never read; RSG rates are the labelled estimates above.

Example (a level shift at week 60 is found where it is):
    >>> generator = np.random.Generator(np.random.PCG64(0))
    >>> series = np.r_[np.full(60, 2.0), np.full(60, -1.0)] + 0.3 * generator.standard_normal(120)
    >>> fit = partial_break_fit(series, np.zeros((120, 0)), 1, 20)
    >>> fit["breaks"]
    [60]
"""

import dataclasses
import datetime
import math

import numpy as np

from evobots.assess.statistics import (
    deflated_sharpe_ratio,
    probability_of_backtest_overfitting,
    sharpe_ratio,
)
from evobots.data.periods import EVOLUTION_LAST_DAY, touches_holdout
from evobots.qd.gates import effective_trials, null_sharpe_variance
from evobots.simulate.fees import (
    ADMIN_FEE_ESTIMATE_USD_PER_MWH,
    DA_RSG_PLACEHOLDER_USD_PER_MWH,
    DDC_BY_ERA_USD_PER_MWH,
    CostTable,
    DayRates,
)

REGIMES = (
    ("No RSG on virtuals", datetime.date(2005, 4, 1), datetime.date(2008, 10, 31)),
    ("High RSG (FERC 2008)", datetime.date(2008, 11, 1), datetime.date(2011, 3, 31)),
    ("Reformed RSG (2011)", datetime.date(2011, 4, 1), EVOLUTION_LAST_DAY),
)
# Rule changes the break test should find, and changes at the same time that could explain it.
RULE_DATES = {
    "RSG on virtual supply (FERC, Nov 2008)": datetime.date(2008, 11, 1),
    "RSG reform (Apr 2011)": datetime.date(2011, 4, 1),
    "Bid deadline 10:30 EPT (2016-11-05)": datetime.date(2016, 11, 5),
}
CONFOUNDERS = {
    "MISO South joins": datetime.date(2013, 12, 19),
    "Extended LMP": datetime.date(2015, 3, 1),
    "Bid deadline 10:30 EPT": datetime.date(2016, 11, 5),
}
OTHER_DATES = {
    "Lehman Brothers fails": datetime.date(2008, 9, 15),
    "MISO South joins": datetime.date(2013, 12, 19),
    "Extended LMP": datetime.date(2015, 3, 1),
}
CORE_HUBS = ("ILLINOIS.HUB", "MICHIGAN.HUB", "MINN.HUB")  # priced every day since 2005
DEGREE_BASE_DEGF = 65.0
MINIMUM_SEGMENT_WEEKS = 52
MAXIMUM_BREAKS = 8
WINSOR_SHARE = 0.01
TOP_ELITES = 10
REFORMED_DDC_SENSITIVITY_USD_PER_MWH = 0.30
SEARCH_EVALUATIONS = 20000
QUESTION = (
    "How did each FERC-driven RSG regime change the after-cost arbitrage open to a disciplined "
    "searcher, and how much of the day-ahead premium did each regime leave?"
)
ANCHORS = (
    "Birge, Hortaçsu, Mercadal & Pavlin (2018), Limits to arbitrage in electricity markets: "
    "the DA premium net of RSG was negative for virtual supply in 2010-01 → 2011-03.",
    "Mercadal (2022), AEJ: Microeconomics: after the 2011 reform lowered RSG on virtual bids "
    "(about $1.8 → $0.3/MWh), financial trading rose and the forward premium shrank.",
    "FERC Order 844 (2018) and PJM's 2020 order on uplift allocation to virtual transactions.",
)
ASSUMPTIONS = (
    "RSG rates are labelled estimates (DDC $0, $1.80, $0.11/MWh by regime; DA RSG $0.05/MWh "
    "placeholder) until MISO's Rates Factors file arrives.",
    "Traders are price-takers: re-scoring a strategy under another regime's rule leaves prices "
    "as they were (partial equilibrium).",
    "The hubs only; the event study uses the three hubs priced in every year.",
    "Every search has the same budget and a block of the same length; the sealed year is never "
    "read.",
)


# ----- regime rates -----


def regime_rates(era, ddc_usd_per_mwh=None):
    """DayRates of one regime (0 none, 1 high, 2 reformed), labelled estimates."""
    return DayRates(
        admin_usd_per_mwh=ADMIN_FEE_ESTIMATE_USD_PER_MWH,
        da_rsg_usd_per_mwh=DA_RSG_PLACEHOLDER_USD_PER_MWH if era else 0.0,
        ddc_usd_per_mwh=DDC_BY_ERA_USD_PER_MWH[era] if ddc_usd_per_mwh is None else ddc_usd_per_mwh,
        label="estimate",
    )


def regime_cost_table(era, first_year=2005, last_year=2025):
    """A CostTable that charges one regime's rates in every month (for counterfactual rules).

    Example:
        >>> table = regime_cost_table(1)
        >>> table.rates_for_day(datetime.date(2020, 6, 1)).ddc_usd_per_mwh
        1.8
    """
    rates = regime_rates(era)
    months = {
        (year, month): rates for year in range(first_year, last_year + 1) for month in range(1, 13)
    }
    return CostTable(
        source=f"{REGIMES[era][0]} rates in every month (estimates)", rates_by_month=months
    )


def regime_of(day):
    """Index of the regime an operating day falls in."""
    for index, (_, first, last) in enumerate(REGIMES):
        if first <= day <= last:
            return index
    raise ValueError(f"{day} is outside the regimes")


# ----- the premium and its controls -----


def daily_premium(market, hubs=CORE_HUBS):
    """(days,) mean DA − RT over hours and the given hubs, $/MWh (NaN where any is missing)."""
    columns = [market.hubs.index(hub) for hub in hubs]
    spread = market.day_ahead[:, :, columns] - market.real_time[:, :, columns]
    with np.errstate(invalid="ignore"):
        return spread.mean(axis=(1, 2))


def complete_hubs(market):
    """Hubs priced on every day of the market (the event study's hubs)."""
    complete = []
    for column, hub in enumerate(market.hubs):
        priced = ~np.isnan(market.day_ahead[:, :, column]).any(axis=1)
        priced &= ~np.isnan(market.real_time[:, :, column]).any(axis=1)
        if priced.all():
            complete.append(hub)
    return tuple(complete)


def daily_controls(days, hubs, inputs):
    """(days, 2) log Henry Hub gas (last price on or before the day) and forecast degree-days.

    Degree-days are |mean of the D−1 forecast high and low − 65 °F| averaged over the hubs.
    Missing values carry the last known value forward (the first known one backward).
    """
    count = len(days)
    gas = np.full(count, np.nan)
    if inputs.gas is not None:
        ordinals = np.array([day.toordinal() for day in inputs.gas.days])
        values = np.asarray(inputs.gas.values, dtype=float)
        positions = np.searchsorted(ordinals, [day.toordinal() for day in days], side="right") - 1
        gas = np.where(positions >= 0, values[np.maximum(positions, 0)], np.nan)
    degrees = np.full(count, np.nan)
    for index, day in enumerate(days):
        found = []
        for hub in hubs:
            value = inputs.forecasts.get((day - datetime.timedelta(days=1), hub, day))
            if value is not None and value[0] is not None and value[1] is not None:
                found.append(abs((value[0] + value[1]) / 2 - DEGREE_BASE_DEGF))
        if found:
            degrees[index] = float(np.mean(found))
    with np.errstate(divide="ignore", invalid="ignore"):
        log_gas = np.log(np.where(gas > 0, gas, np.nan))
    return np.column_stack([fill_gaps(log_gas), fill_gaps(degrees)])


def fill_gaps(values):
    """Carry the last finite value forward, and the first one backward (0 when none)."""
    values = np.asarray(values, dtype=float).copy()
    finite = np.isfinite(values)
    if not finite.any():
        return np.zeros_like(values)
    positions = np.where(finite, np.arange(len(values)), 0)
    np.maximum.accumulate(positions, out=positions)
    filled = values[positions]
    filled[: np.flatnonzero(finite)[0]] = values[np.flatnonzero(finite)[0]]
    return filled


def weekly(days, values):
    """(week starts, weekly means) over consecutive 7-day blocks from the first day."""
    values = np.asarray(values, dtype=float)
    count = len(days) // 7
    shaped = values[: count * 7].reshape(count, 7, *values.shape[1:])
    with np.errstate(invalid="ignore"):
        means = np.nanmean(shaped, axis=1)
    return [days[index * 7] for index in range(count)], means


def month_dummies(starts):
    """(weeks, 11) month indicators (January omitted), demeaned."""
    months = np.array([day.month for day in starts])
    dummies = np.column_stack([(months == month).astype(float) for month in range(2, 13)])
    return dummies - dummies.mean(axis=0)


# ----- regressions -----


def newey_west_covariance(design, residuals, lags=None):
    """HAC covariance of OLS coefficients (Bartlett kernel; lags = ⌊4(T/100)^(2/9)⌋)."""
    count = len(residuals)
    lags = int(math.floor(4 * (count / 100) ** (2 / 9))) if lags is None else lags
    scores = design * residuals[:, None]
    meat = scores.T @ scores
    for lag in range(1, lags + 1):
        weight = 1 - lag / (lags + 1)
        gamma = scores[lag:].T @ scores[:-lag]
        meat += weight * (gamma + gamma.T)
    bread = np.linalg.pinv(design.T @ design)
    return bread @ meat @ bread


def regime_regression(starts, premium, controls, confounders=CONFOUNDERS):
    """Premium on regime intercepts + confounder steps + controls, with Newey–West errors.

    Returns:
        {"regimes": [{name, weeks, raw_mean, adjusted, se}], "contrasts": […],
         "confounders": {name: (coefficient, se)}, "controls": {…}}. "adjusted" is the regime's
        level at the sample's mean controls with every confounder step off.
    """
    premium = np.asarray(premium, dtype=float)
    regimes = np.array([regime_of(day) for day in starts])
    present = sorted(set(regimes.tolist()))
    intercepts = np.column_stack([(regimes == index).astype(float) for index in present])
    steps = {
        name: np.array([day >= first for day in starts], dtype=float)
        for name, first in confounders.items()
        if starts[0] < first <= starts[-1]
    }
    centred = controls - controls.mean(axis=0)
    design = (
        np.column_stack([intercepts, *steps.values(), centred])
        if steps
        else np.column_stack([intercepts, centred])
    )
    coefficients, *_ = np.linalg.lstsq(design, premium, rcond=None)
    residuals = premium - design @ coefficients
    covariance = newey_west_covariance(design, residuals)
    errors = np.sqrt(np.diag(covariance))
    rows = []
    for position, index in enumerate(present):
        inside = regimes == index
        rows.append(
            {
                "name": REGIMES[index][0],
                "weeks": int(inside.sum()),
                "raw_mean": float(premium[inside].mean()),
                "adjusted": float(coefficients[position]),
                "se": float(errors[position]),
            }
        )
    contrasts = []
    for first, second in zip(range(len(present) - 1), range(1, len(present))):
        vector = np.zeros(len(coefficients))
        vector[first], vector[second] = -1.0, 1.0
        contrasts.append(
            {
                "from": REGIMES[present[first]][0],
                "to": REGIMES[present[second]][0],
                "change": float(vector @ coefficients),
                "se": float(math.sqrt(vector @ covariance @ vector)),
            }
        )
    offset = len(present)
    confounder_rows = {
        name: {
            "coefficient": float(coefficients[offset + position]),
            "se": float(errors[offset + position]),
        }
        for position, name in enumerate(steps)
    }
    offset += len(steps)
    return {
        "regimes": rows,
        "contrasts": contrasts,
        "confounders": confounder_rows,
        "control_coefficients": [float(value) for value in coefficients[offset:]],
        "r_squared": float(1 - residuals.var() / premium.var()),
    }


def segment_costs(values):
    """(T+1, T+1) sum of squared deviations from the mean of values[i:j] (upper triangle)."""
    values = np.asarray(values, dtype=float)
    first = np.r_[0.0, np.cumsum(values)]
    second = np.r_[0.0, np.cumsum(values**2)]
    lengths = np.arange(len(values) + 1)[None, :] - np.arange(len(values) + 1)[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        sums = first[None, :] - first[:, None]
        costs = (second[None, :] - second[:, None]) - sums**2 / lengths
    costs[lengths <= 0] = np.inf
    return costs


def optimal_breaks(values, break_count, minimum_length):
    """Break positions (first index of each new segment) minimising the total SSR, by DP."""
    count = len(values)
    if break_count == 0:
        return []
    if (break_count + 1) * minimum_length > count:
        raise ValueError("too many breaks for the series and the minimum segment length")
    costs = segment_costs(values)
    lengths = np.arange(count + 1)[None, :] - np.arange(count + 1)[:, None]
    costs = np.where(lengths >= minimum_length, costs, np.inf)
    best = costs[0].copy()  # best[j]: one segment ending at j
    choices = []
    for _ in range(break_count):
        totals = best[:, None] + costs
        choice = np.argmin(totals, axis=0)
        best = totals[choice, np.arange(count + 1)]
        choices.append(choice)
    breaks, end = [], count
    for choice in reversed(choices):
        end = int(choice[end])
        breaks.append(end)
    return sorted(breaks)


def partial_break_fit(values, controls, break_count, minimum_length, iterations=50):
    """Bai–Perron partial structural change: intercept breaks, common control coefficients.

    Iterates between the breaks given the coefficients (dynamic programming on y − Xβ) and the
    coefficients given the breaks (OLS of y on segment dummies and X) until the breaks repeat.

    Returns:
        {breaks, ssr, intercepts, coefficients}.
    """
    values = np.asarray(values, dtype=float)
    controls = np.asarray(controls, dtype=float).reshape(len(values), -1)
    centred = controls - controls.mean(axis=0) if controls.shape[1] else controls
    if centred.shape[1]:
        beta, *_ = np.linalg.lstsq(
            np.column_stack([np.ones(len(values)), centred]), values, rcond=None
        )
        beta = beta[1:]
    else:
        beta = np.zeros(0)
    breaks = None
    for _ in range(iterations):
        new_breaks = optimal_breaks(values - centred @ beta, break_count, minimum_length)
        segments = np.searchsorted(new_breaks, np.arange(len(values)), side="right")
        dummies = np.column_stack(
            [(segments == index).astype(float) for index in range(break_count + 1)]
        )
        design = np.column_stack([dummies, centred])
        coefficients, *_ = np.linalg.lstsq(design, values, rcond=None)
        beta = coefficients[break_count + 1 :]
        if new_breaks == breaks:
            break
        breaks = new_breaks
    residuals = values - design @ coefficients
    return {
        "breaks": [int(value) for value in breaks],
        "ssr": float(residuals @ residuals),
        "intercepts": [float(value) for value in coefficients[: break_count + 1]],
        "coefficients": [float(value) for value in beta],
    }


def break_search(starts, values, controls, maximum=MAXIMUM_BREAKS, minimum=MINIMUM_SEGMENT_WEEKS):
    """Fits with 0 … maximum breaks; the count chosen by BIC and by LWZ; dates of each fit."""
    count = len(values)
    control_count = np.asarray(controls).reshape(count, -1).shape[1]
    maximum = min(maximum, count // minimum - 1)
    fits = []
    for breaks in range(maximum + 1):
        fit = partial_break_fit(values, controls, breaks, minimum)
        parameters = (breaks + 1) + control_count + breaks
        fit["bic"] = float(count * math.log(fit["ssr"] / count) + parameters * math.log(count))
        fit["lwz"] = float(
            count * math.log(fit["ssr"] / (count - parameters))
            + parameters * 0.299 * math.log(count) ** 2.1
        )
        fit["dates"] = [starts[position].isoformat() for position in fit["breaks"]]
        fit["break_count"] = breaks
        fits.append(fit)
    chosen_bic = min(fits, key=lambda fit: fit["bic"])["break_count"]
    chosen_lwz = min(fits, key=lambda fit: fit["lwz"])["break_count"]
    return {"fits": fits, "chosen_bic": chosen_bic, "chosen_lwz": chosen_lwz}


def nearest_breaks(dates, references):
    """For each reference date: the nearest break found and the distance in days."""
    found = [datetime.date.fromisoformat(date) for date in dates]
    rows = {}
    for name, reference in references.items():
        if not found:
            rows[name] = {"nearest": None, "days": None}
            continue
        nearest = min(found, key=lambda date: abs((date - reference).days))
        rows[name] = {"nearest": nearest.isoformat(), "days": (nearest - reference).days}
    return rows


def residual_premium(days, premium, ddc_reformed=None):
    """By regime: mean premium and what a constant INC or DEC keeps after the regime's fees."""
    regimes = np.array([regime_of(day) for day in days])
    rows = []
    for index, (name, first, last) in enumerate(REGIMES):
        inside = (regimes == index) & np.isfinite(premium)
        if not inside.any():
            continue
        rates = regime_rates(index, ddc_reformed if index == 2 else None)
        mean = float(premium[inside].mean())
        rows.append(
            {
                "name": name,
                "first_day": max(first, days[0]).isoformat(),
                "last_day": min(last, days[-1]).isoformat(),
                "days": int(inside.sum()),
                "premium_usd_per_mwh": mean,
                "absolute_premium_usd_per_mwh": float(np.abs(premium[inside]).mean()),
                "ddc_usd_per_mwh": float(rates.ddc_usd_per_mwh),
                "inc_after_fees_usd_per_mwh": mean
                - rates.admin_usd_per_mwh
                - float(rates.ddc_usd_per_mwh),
                "dec_after_fees_usd_per_mwh": -mean
                - rates.admin_usd_per_mwh
                - rates.da_rsg_usd_per_mwh,
            }
        )
    return rows


def daily_absolute_spread(market, hubs=CORE_HUBS):
    """(days,) mean |DA − RT| over hours and the given hubs, $/MWh: how far prices diverge."""
    columns = [market.hubs.index(hub) for hub in hubs]
    spread = market.day_ahead[:, :, columns] - market.real_time[:, :, columns]
    with np.errstate(invalid="ignore"):
        return np.abs(spread).mean(axis=(1, 2))


def winsorised(values, share=WINSOR_SHARE):
    """Values clipped to their `share` and 1 − `share` quantiles."""
    low, high = np.quantile(values, [share, 1 - share])
    return np.clip(values, low, high)


def outcome_breaks(starts, values, controls):
    """The regime regression and the break search for one weekly outcome (raw and winsorised)."""
    result = {"regression": regime_regression(starts, values, controls)}
    for label, series in (("raw", values), ("winsorised", winsorised(values))):
        search = break_search(starts, series, controls)
        bic = search["fits"][search["chosen_bic"]]
        lwz = search["fits"][search["chosen_lwz"]]
        result[label] = {
            "chosen_bic": search["chosen_bic"],
            "chosen_lwz": search["chosen_lwz"],
            "dates_bic": bic["dates"],
            "dates_lwz": lwz["dates"],
            "intercepts_bic": bic["intercepts"],
            "fits": [
                {key: fit[key] for key in ("break_count", "dates", "ssr", "bic", "lwz")}
                for fit in search["fits"]
            ],
            "rule_dates": nearest_breaks(bic["dates"], RULE_DATES),
            "other_dates": nearest_breaks(bic["dates"], OTHER_DATES),
        }
    return result


def event_study(market, inputs, hubs=None):
    """Both outcomes (premium, absolute spread): regressions and break searches (JSON-ready)."""
    hubs = tuple(hub for hub in (hubs or CORE_HUBS) if hub in market.hubs) or complete_hubs(market)
    days = tuple(market.days)
    premium = daily_premium(market, hubs)
    outcomes = {"premium": premium, "absolute_spread": daily_absolute_spread(market, hubs)}
    controls = daily_controls(days, hubs, inputs)
    starts, weekly_controls = weekly(days, controls)
    weekly_outcomes = {name: weekly(days, values)[1] for name, values in outcomes.items()}
    keep = np.all([np.isfinite(values) for values in weekly_outcomes.values()], axis=0)
    starts = [day for day, kept in zip(starts, keep) if kept]
    weekly_controls = np.column_stack([weekly_controls[keep], month_dummies(starts)])
    monthly_starts, monthly_premium = monthly_means(days, premium)
    _, monthly_absolute = monthly_means(days, outcomes["absolute_spread"])
    return {
        "hubs": list(hubs),
        "weeks": len(starts),
        "first_week": starts[0].isoformat(),
        "last_week": starts[-1].isoformat(),
        "controls": ["log Henry Hub gas", "forecast degree-days", "month (11 indicators)"],
        "outcomes": {
            name: outcome_breaks(starts, values[keep], weekly_controls)
            for name, values in weekly_outcomes.items()
        },
        "residual": residual_premium(days, premium),
        "residual_reformed_ddc_sensitivity": {
            "ddc_usd_per_mwh": REFORMED_DDC_SENSITIVITY_USD_PER_MWH,
            "rows": residual_premium(days, premium, REFORMED_DDC_SENSITIVITY_USD_PER_MWH)[-1:],
        },
        "monthly": {
            "months": [day.isoformat()[:7] for day in monthly_starts],
            "premium_usd_per_mwh": rounded(monthly_premium),
            "absolute_spread_usd_per_mwh": rounded(monthly_absolute),
        },
    }


def rounded(values):
    """A list of floats to 3 decimals, None where not finite (for JSON)."""
    return [round(float(value), 3) if np.isfinite(value) else None for value in values]


def monthly_means(days, values):
    """(first day of each month, mean of the values in it)."""
    keys = [(day.year, day.month) for day in days]
    months, means = [], []
    values = np.asarray(values, dtype=float)
    start = 0
    for index in range(1, len(days) + 1):
        if index == len(days) or keys[index] != keys[start]:
            months.append(datetime.date(*keys[start], 1))
            chunk = values[start:index]
            chunk = chunk[np.isfinite(chunk)]
            means.append(float(chunk.mean()) if len(chunk) else math.nan)
            start = index
    return months, np.array(means)


# ----- searches confined to each regime -----


@dataclasses.dataclass(frozen=True)
class Block:
    """One search block: a name, its regime and its first and last operating day."""

    name: str
    regime: int
    first_day: datetime.date
    last_day: datetime.date


def search_blocks(market_days, reformed_blocks=None):
    """Blocks of equal length: the high-RSG regime's length, inside each regime.

    The no-RSG block is the last stretch of that regime; the reformed regime is tiled from its
    start by as many blocks as fit (or `reformed_blocks`).
    """
    days = [day for day in market_days if day <= EVOLUTION_LAST_DAY]
    high_first, high_last = REGIMES[1][1], REGIMES[1][2]
    length = sum(1 for day in days if high_first <= day <= high_last)
    if length == 0:
        raise ValueError("the data do not cover the high-RSG regime (2008-11 → 2011-03)")
    blocks = []
    before = [day for day in days if day <= REGIMES[0][2]]
    if len(before) >= length:
        blocks.append(Block("No RSG", 0, before[-length], before[-1]))
    inside = [day for day in days if high_first <= day <= high_last]
    blocks.append(Block("High RSG", 1, inside[0], inside[-1]))
    after = [day for day in days if day >= REGIMES[2][1]]
    fitting = len(after) // length
    count = fitting if reformed_blocks is None else min(reformed_blocks, fitting)
    for number in range(count):
        chunk = after[number * length : (number + 1) * length]
        blocks.append(Block(f"Reformed {number + 1}", 2, chunk[0], chunk[-1]))
    return blocks


def search_block(evaluator, block, evaluations, seed, workers=1, batch_size=50, number=0):
    """A MAP-Elites run confined to one block (one window: train, then an unseen year)."""
    from evobots.qd.run import Run, SearchSettings

    settings = SearchSettings(
        run_id=f"R{900 + number}",
        seed=seed,
        evaluations=evaluations,
        batch_size=batch_size,
        window_years=50,  # longer than any block: one window, the last 365 days unseen
        first_day=block.first_day,
        last_day=block.last_day,
        workers=workers,
        checkpoint_seconds=math.inf,
    )
    run = Run(settings, evaluator)
    run.run_until_done()
    return run


def pnl_per_mwh(evaluation):
    """Total P&L ÷ cleared MWh (0 without trades)."""
    cleared = float(evaluation.cleared_mwh)
    return float(evaluation.daily_pnl_usd.astype(float).sum() / cleared) if cleared else 0.0


def block_summary(run, block, top=TOP_ELITES):
    """What a regime-confined search found: skill against trials, overfitting, side, unseen year."""
    evaluator = run.evaluator
    capital = evaluator.capital.starting_capital_usd
    train_start, train_end, forward_end = run.windows[0]
    elites = sorted(
        run.archive.values(), key=lambda elite: (-elite.evaluation.fitness, elite.record.birth)
    )
    trials = effective_trials(run.reservoir, run.lineage.distinct_behaviours())
    variance = null_sharpe_variance(train_end - train_start)
    deflated = [
        deflated_sharpe_ratio(elite.evaluation.daily_returns(capital), variance, trials)
        for elite in elites
    ]
    matrix = np.column_stack([elite.evaluation.daily_pnl_usd.astype(float) for elite in elites])
    varying = matrix[:, matrix.std(axis=0) > 0]
    pbo = probability_of_backtest_overfitting(varying)[0] if varying.shape[1] >= 4 else None
    best = elites[0]
    chosen = elites[:top]
    forward = [evaluator.evaluate(elite.genome, train_end, forward_end) for elite in chosen]
    forward_best = forward[0]
    return {
        "name": block.name,
        "regime": REGIMES[block.regime][0],
        "first_day": block.first_day.isoformat(),
        "training": [
            evaluator.day(train_start).isoformat(),
            evaluator.day(train_end - 1).isoformat(),
        ],
        "unseen_year": [
            evaluator.day(train_end).isoformat(),
            evaluator.day(forward_end - 1).isoformat(),
        ],
        "evaluations": run.evaluations_done,
        "archive_size": len(elites),
        "effective_trials": float(trials),
        "best": {
            "trader_id": best.record.trader_id,
            "fitness": float(best.evaluation.fitness),
            "annual_sharpe": sharpe_ratio(best.evaluation.daily_returns(capital)),
            "deflated_sharpe": float(deflated[0]),
            "pnl_per_mwh": pnl_per_mwh(best.evaluation),
            "net_direction": float(best.evaluation.net_direction),
            "unseen_log_growth": float(forward_best.log_growth),
            "unseen_annual_sharpe": sharpe_ratio(forward_best.daily_returns(capital)),
            "unseen_pnl_per_mwh": pnl_per_mwh(forward_best),
        },
        "share_deflated_above_095": float(np.mean(np.array(deflated) >= 0.95)),
        "pbo": pbo,
        "top": {
            "count": len(chosen),
            "mean_net_direction": float(
                np.mean([elite.evaluation.net_direction for elite in chosen])
            ),
            "share_net_inc": float(
                np.mean([elite.evaluation.net_direction < 0 for elite in chosen])
            ),
            "mean_training_pnl_per_mwh": float(
                np.mean([pnl_per_mwh(elite.evaluation) for elite in chosen])
            ),
            "mean_unseen_pnl_per_mwh": float(np.mean([pnl_per_mwh(score) for score in forward])),
            "share_unseen_positive": float(np.mean([score.log_growth > 0 for score in forward])),
            "mean_unseen_annual_sharpe": float(
                np.mean([sharpe_ratio(score.daily_returns(capital)) for score in forward])
            ),
        },
    }


def counterfactual_scores(run, block, rule_evaluators, top=TOP_ELITES):
    """The block's top elites re-scored on the whole block under each regime's rates."""
    first, _, forward_end = run.windows[0]
    capital = run.evaluator.capital.starting_capital_usd
    elites = sorted(
        run.archive.values(), key=lambda elite: (-elite.evaluation.fitness, elite.record.birth)
    )[:top]
    rows = {}
    for era, evaluator in enumerate(rule_evaluators):
        scored = [evaluator.evaluate(elite.genome, first, forward_end) for elite in elites]
        rows[REGIMES[era][0]] = {
            "mean_pnl_per_mwh": float(np.mean([pnl_per_mwh(score) for score in scored])),
            "mean_fees_per_mwh": float(
                np.mean(
                    [
                        score.fees_usd / score.cleared_mwh if score.cleared_mwh else 0.0
                        for score in scored
                    ]
                )
            ),
            "mean_annual_sharpe": float(
                np.mean([sharpe_ratio(score.daily_returns(capital)) for score in scored])
            ),
            "share_profitable": float(np.mean([score.log_growth > 0 for score in scored])),
            "is_own_rule": era == block.regime,
        }
    return rows


def run_arbitrage_study(
    evaluator,
    inputs=None,
    evaluations=SEARCH_EVALUATIONS,
    seed=1,
    workers=1,
    reformed_blocks=None,
    progress=print,
):
    """The whole P1 study: a JSON-ready dict (summary statistics only).

    Args:
        evaluator: the MISO (or synthetic) evaluator, Stage A.
        inputs: FeatureInputs for the controls (default: the ones on this machine).
        evaluations: the identical budget of every block's search.
        seed: the seed of every block's search (the same in each).
        workers: evaluation processes per search.
        reformed_blocks: how many reformed-regime blocks to search (default: as many as fit).
        progress: called with a line of text as each step starts.
    """
    from evobots.features.inputs import load_feature_inputs, synthetic_feature_inputs

    market = evaluator.market
    days = tuple(market.days)
    if touches_holdout(days[0], days[-1]) or days[-1] > EVOLUTION_LAST_DAY:
        raise ValueError("P1 uses the evolution period only (≤ 2025-09-21)")
    if inputs is None and market.source == "synthetic demo data":
        inputs = synthetic_feature_inputs(market.days, market.hubs, seed=1)
    inputs = inputs if inputs is not None else load_feature_inputs()
    progress("P1: event study and break search …")
    events = event_study(market, inputs)
    blocks = search_blocks(evaluator.store.days, reformed_blocks)
    rule_evaluators = [
        dataclasses.replace(evaluator, cost_table=regime_cost_table(era)) for era in range(3)
    ]
    searches, counterfactuals = [], {}
    for number, block in enumerate(blocks):
        progress(f"P1: searching {block.name} ({block.first_day} → {block.last_day}) …")
        run = search_block(evaluator, block, evaluations, seed, workers, number=number)
        searches.append(block_summary(run, block))
        counterfactuals[block.name] = counterfactual_scores(run, block, rule_evaluators)
    return {
        "question": QUESTION,
        "anchors": list(ANCHORS),
        "assumptions": list(ASSUMPTIONS),
        "source": market.source,
        "rates": {REGIMES[era][0]: dataclasses.asdict(regime_rates(era)) for era in range(3)},
        "regimes": [
            {"name": name, "first_day": first.isoformat(), "last_day": last.isoformat()}
            for name, first, last in REGIMES
        ],
        "event_study": events,
        "search": {
            "evaluations_per_block": evaluations,
            "seed": seed,
            "block_days": (blocks[0].last_day - blocks[0].first_day).days + 1,
            "blocks": searches,
        },
        "counterfactual": counterfactuals,
    }
