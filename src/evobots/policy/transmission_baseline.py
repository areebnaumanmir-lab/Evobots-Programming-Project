"""P6, a pre-registered baseline for MISO's transmission expansion.

The question (`docs/policy_track_proposal.md`, P6): when MISO's first long-range transmission
portfolio (LRTP Tranche 1: 18 projects in the Midwest, approved by MISO's board in July 2022,
planned in service by 2030) is built, will congestion-driven price separation fall?

The sealed-year discipline applied to policy evaluation: the baseline and the analysis plan are
computed and fixed now, from data before the hold-out, with a SHA-256 of both; the evaluation
runs once after the projects are in service, with the plan unchanged.

**Years.** Evaluation years run 22 September → 21 September, the boundary of the project's
sealed year, so baseline and evaluation years cover the same seasons. MISO publishes the
congestion component from 2005-06-16, so the baseline holds the 20 full years 2005-09-22 →
2025-09-21. The hold-out (2025-09-22 → 2026-09-21) is never read: the hub table is cut at
`EVOLUTION_LAST_DAY`, and every function here refuses a later day.

**Panels** (fixed now):
- **Midwest core**: Illinois, Michigan and Minnesota hubs, priced on every day since 2005 and
  inside Tranche 1's footprint (MISO's Midwest subregion): the treated panel.
- **South**: Arkansas, Louisiana and Texas hubs (MISO South, from 2013-12-19; full years from
  2014-09-22). Tranche 1 builds no line there: the comparison panel.
- **All hubs**: every hub priced in the year (its membership changes; reported, not tested).

**Measures per panel and year** (`docs/maths.md` §13):
- **congestion share** of each hub: mean |MCC| ÷ mean DA LMP over the year's hours (a ratio
  of means, as feature 7, with |MCC| so opposite signs don't cancel);
- **congestion separation**: the mean over hours of the mean absolute difference of the DA
  congestion component between every pair of the panel's hubs, $/MWh; the losses component
  is left out, so this is the congestion part of the DA price gaps;
- **relative separation** (the primary measure): separation ÷ the panel's mean DA LMP, so a
  change in gas prices that scales every price does not read as a change in congestion;
- **separated-hour share**: share of hours in which the panel's congestion components span
  more than $5/MWh;
- **price groups**: Stage D's grouping (Spearman correlation, average linkage, cut at
  1 − ρ ≤ 0.25) applied to the year's daily mean congestion components; at the hubs a group
  of one counts, since there are only three to eight hubs.

**The nodal half** of the plan uses the same measures over every location of the Stage C
store (locations priced on ≥ 90 % of the year's days) and Stage D's own yearly group counts;
it is computed by the same command wherever the store exists, and sealed in its own file,
before Tranche 1 is in service. Its plan is fixed in this file now.

Example (separation is the mean absolute difference over pairs):
    >>> mean_pairwise_gap(np.array([[0.0, 3.0, 6.0]]))
    array([4.])
"""

import datetime
import hashlib
import json
import math
import warnings

import numpy as np

from evobots.data.clusters import CLUSTER_DISTANCE_THRESHOLD, correlation_clusters
from evobots.data.periods import EVOLUTION_LAST_DAY, touches_holdout

YEAR_START_MONTH, YEAR_START_DAY = 9, 22  # the sealed year's boundary
BASELINE_FIRST_DAY = datetime.date(2005, 9, 22)  # first full year with congestion components
BASELINE_LAST_DAY = EVOLUTION_LAST_DAY
MIDWEST_CORE = ("ILLINOIS.HUB", "MICHIGAN.HUB", "MINN.HUB")
SOUTH = ("ARKANSAS.HUB", "LOUISIANA.HUB", "TEXAS.HUB")
SOUTH_HUBS = frozenset(SOUTH + ("MS.HUB",))
SEPARATION_THRESHOLD_USD_PER_MWH = 5.0
MINIMUM_PRICE_USD_PER_MWH = 1.0  # as feature 7: no share when the mean price is near zero
MINIMUM_COVERAGE = 0.9  # share of the year's hours (hubs) or days (nodes) priced
REFERENCE_YEARS = 5  # the baseline years each change is measured against
WINDOW_YEARS = 2  # evaluation window, in years
# Years between the reference and the window: 2025–26 → 2029–30 (the sealed year, and the years
# in which Tranche 1's lines enter service). The placebo changes keep the same gap.
GAP_YEARS = 5
# Tranche 1 is planned in service by 2030; Tranche 2.1 (approved December 2024) from 2032.
EVALUATION_FIRST_DAY = datetime.date(2030, 9, 22)
EVALUATION_LAST_DAY = datetime.date(2032, 9, 21)
PLACEBO_PERCENTILE = 5.0
PRIMARY = ("midwest_core", "relative_separation")

QUESTION = (
    "When MISO's Long Range Transmission Planning Tranche 1 portfolio is in service, will "
    "congestion-driven price separation in the Midwest fall, relative to its own history and "
    "to MISO South?"
)
ANCHORS = (
    "MISO's board approved LRTP Tranche 1 in July 2022: 18 projects in the Midwest subregion, "
    "about $10.3 billion, planned in service by 2030 [verify: current in-service dates].",
    "Tranche 2.1 (24 projects, about $21.8 billion, approved December 2024) is planned in "
    "service from 2032 to 2034 [verify]; the primary evaluation window ends before it.",
    "Mercadal (2022) defines MISO's markets by clustering nodal price correlations; the price "
    "groups here follow the same idea with Stage D's method.",
)
ASSUMPTIONS = (
    "The hubs only for now: the Stage C store of every location is not on this machine. The "
    "nodal measures are fixed in the plan and are sealed separately when computed.",
    "A hub's congestion component is MISO's published DA MCC; the losses component is left out.",
    "Evaluation years run 22 September → 21 September; the baseline ends 2025-09-21 and the "
    "sealed year is never read.",
    "The plan names its controls in advance; it cannot rule out every other change by 2030.",
)


# ----- years -----


def evaluation_years(first_day=BASELINE_FIRST_DAY, last_day=BASELINE_LAST_DAY):
    """The whole 22 September → 21 September years inside first_day … last_day.

    Example:
        >>> years = evaluation_years()
        >>> len(years), years[0][0], years[-1][2]
        (20, '2005–06', datetime.date(2025, 9, 21))
    """
    years = []
    start = datetime.date(first_day.year, YEAR_START_MONTH, YEAR_START_DAY)
    if start < first_day:
        start = datetime.date(first_day.year + 1, YEAR_START_MONTH, YEAR_START_DAY)
    while True:
        end = datetime.date(start.year + 1, YEAR_START_MONTH, YEAR_START_DAY - 1)
        if end > last_day:
            return years
        years.append((f"{start.year}–{str(start.year + 1)[2:]}", start, end))
        start = datetime.date(start.year + 1, YEAR_START_MONTH, YEAR_START_DAY)


def check_not_sealed(first_day, last_day):
    """Refuse any range that touches the sealed year."""
    if touches_holdout(first_day, last_day):
        raise ValueError("P6 never reads the sealed year (2025-09-22 → 2026-09-21)")


# ----- measures -----


def mean_pairwise_gap(values):
    """Mean |x_i − x_j| over the pairs i < j of each row (NaN where fewer than two values).

    Uses the sorted-order identity Σ_{i<j} |x_i − x_j| = Σ_k (2k − n − 1) x_(k), so it is
    fast for thousands of locations. Missing values are left out of each row.
    """
    values = np.asarray(values, dtype=float)
    ordered = np.sort(values, axis=1)  # NaN sort last
    present = (~np.isnan(ordered)).sum(axis=1)
    result = np.full(len(values), np.nan)
    for count in np.unique(present):
        if count < 2:
            continue
        rows = present == count
        weights = 2 * np.arange(1, count + 1) - count - 1
        totals = ordered[rows][:, :count] @ weights
        result[rows] = totals / (count * (count - 1) / 2)
    return result


def daily_means(values):
    """[day, hour, location] → [day, location], NaN where a day has no value."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmean(values, axis=1)


def price_groups(daily_congestion, is_dropping_singletons):
    """Stage D's groups of the columns of [day, location] daily congestion components.

    Returns (group count, sizes largest first, singletons).
    """
    if daily_congestion.shape[1] == 0:
        return 0, [], 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # a constant column correlates as 0
        labels, _ = correlation_clusters(daily_congestion, CLUSTER_DISTANCE_THRESHOLD)
    sizes = sorted(np.bincount(labels)[1:].tolist(), reverse=True)
    sizes = [size for size in sizes if size > 0]
    singletons = sum(1 for size in sizes if size == 1)
    if is_dropping_singletons:
        sizes = [size for size in sizes if size > 1]
    return len(sizes), sizes, singletons


def panel_measures(day_ahead, congestion, names, is_dropping_singletons=False):
    """The P6 measures of one panel over one year.

    Args:
        day_ahead: DA LMP [day, hour, location], $/MWh.
        congestion: DA congestion component, same shape.
        names: the location names (columns).
        is_dropping_singletons: Stage D's rule (nodes) or not (hubs).

    Returns:
        A JSON-ready dict.
    """
    hours_lmp = day_ahead.reshape(-1, day_ahead.shape[2])
    hours_mcc = congestion.reshape(-1, congestion.shape[2])
    priced = ~np.isnan(hours_mcc) & ~np.isnan(hours_lmp)
    coverage = priced.mean(axis=0) if len(priced) else np.zeros(len(names))
    keep = np.flatnonzero(coverage >= MINIMUM_COVERAGE)
    kept = [names[index] for index in keep]
    if len(keep) == 0:
        return {"locations": [], "location_count": 0}
    lmp = np.where(priced[:, keep], hours_lmp[:, keep], np.nan)
    mcc = np.where(priced[:, keep], hours_mcc[:, keep], np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean_price = np.nanmean(lmp, axis=0)
        mean_abs_mcc = np.nanmean(np.abs(mcc), axis=0)
        span = np.nanmax(mcc, axis=1) - np.nanmin(mcc, axis=1)
    shares = np.where(mean_price > MINIMUM_PRICE_USD_PER_MWH, mean_abs_mcc / mean_price, np.nan)
    gap = mean_pairwise_gap(mcc)
    separation = float(np.nanmean(gap)) if np.any(~np.isnan(gap)) else None
    panel_price = float(np.nanmean(lmp))
    groups, sizes, singletons = price_groups(
        daily_means(congestion[:, :, keep]), is_dropping_singletons
    )
    finite = shares[~np.isnan(shares)]
    measures = {
        "location_count": len(kept),
        "mean_da_lmp_usd_per_mwh": round(panel_price, 4),
        "congestion_share_mean": round(float(finite.mean()), 5) if len(finite) else None,
        "congestion_share_median": round(float(np.median(finite)), 5) if len(finite) else None,
        "congestion_share_p90": (
            round(float(np.percentile(finite, 90)), 5) if len(finite) else None
        ),
        "separation_usd_per_mwh": None if separation is None else round(separation, 4),
        "relative_separation": (
            None
            if separation is None or panel_price <= MINIMUM_PRICE_USD_PER_MWH
            else round(separation / panel_price, 5)
        ),
        "separated_hour_share": (
            round(float(np.mean(span[~np.isnan(span)] > SEPARATION_THRESHOLD_USD_PER_MWH)), 5)
            if len(kept) > 1 and np.any(~np.isnan(span))
            else None
        ),
        "price_groups": groups,
        "group_sizes": sizes if len(sizes) <= 20 else sizes[:20],
        "singletons": singletons,
    }
    if len(kept) <= 10:
        measures["locations"] = kept
        measures["congestion_share_by_location"] = {
            name: (None if math.isnan(value) else round(float(value), 5))
            for name, value in zip(kept, shares, strict=True)
        }
    return measures


def market_slice(market, first_day, last_day, locations):
    """(day_ahead, congestion, names) of a HubMarket over first_day … last_day.

    Locations the market does not price are left out.
    """
    check_not_sealed(first_day, last_day)
    if last_day > BASELINE_LAST_DAY:
        raise ValueError("the baseline ends 2025-09-21")
    days = market.days
    first = days.index(first_day) if first_day in days else None
    last = days.index(last_day) if last_day in days else None
    if first is None or last is None:
        raise ValueError(f"the market does not cover {first_day} → {last_day}")
    columns = [market.hubs.index(name) for name in locations if name in market.hubs]
    names = [market.hubs[index] for index in columns]
    return (
        market.day_ahead[first : last + 1][:, :, columns],
        market.day_ahead_congestion[first : last + 1][:, :, columns],
        names,
    )


def hub_panels(market, first_day, last_day):
    """{panel: hub names} for one year: the fixed panels and every hub priced in the year."""
    day_ahead, congestion, names = market_slice(market, first_day, last_day, market.hubs)
    priced = ~np.isnan(congestion).all(axis=(0, 1))
    every = tuple(name for name, is_priced in zip(names, priced, strict=True) if is_priced)
    return {
        "midwest_core": MIDWEST_CORE,
        "south": SOUTH,
        "midwest_all": tuple(name for name in every if name not in SOUTH_HUBS),
        "all_hubs": every,
    }


def hub_baseline(market, years=None):
    """Every baseline year's measures at the hubs: [{year, first_day, last_day, panels}]."""
    rows = []
    for label, first_day, last_day in years or evaluation_years():
        panels = {}
        for panel, hubs in hub_panels(market, first_day, last_day).items():
            day_ahead, congestion, names = market_slice(market, first_day, last_day, hubs)
            measures = panel_measures(day_ahead, congestion, names)
            if panel in ("midwest_core", "south") and measures["location_count"] < len(hubs):
                measures = {"location_count": measures["location_count"], "complete": False}
            panels[panel] = measures
        rows.append(
            {
                "year": label,
                "first_day": first_day.isoformat(),
                "last_day": last_day.isoformat(),
                "panels": panels,
            }
        )
    return rows


# ----- the nodal half -----


def nodal_baseline(store, clusters=None, years=None):
    """The same measures over every location of the Stage C store, and Stage D's group counts.

    Args:
        store: a LocationStore (built).
        clusters: the Stage D clusters file's dict (`read_clusters()`), or None.
        years: evaluation years (default: the baseline's).
    """
    rows = []
    for label, first_day, last_day in years or evaluation_years():
        check_not_sealed(first_day, last_day)
        market = store.market(first_day, last_day, dtype=np.float32)
        congestion = market.day_ahead_congestion
        daily = daily_means(congestion)
        coverage = (~np.isnan(daily)).mean(axis=0)
        keep = np.flatnonzero(coverage >= MINIMUM_COVERAGE)
        names = [market.hubs[index] for index in keep]
        measures = panel_measures(
            market.day_ahead[:, :, keep].astype(float),
            congestion[:, :, keep].astype(float),
            names,
            is_dropping_singletons=True,
        )
        rows.append({"year": label, "first_day": first_day.isoformat(), "nodes": measures})
    stage_groups = None
    if clusters:
        stage_groups = {
            str(entry["year"]): len(entry["representatives"])
            for entry in clusters["years"]
            if entry["year"] <= BASELINE_LAST_DAY.year
        }
    return {"years": rows, "stage_d_groups_by_calendar_year": stage_groups}


# ----- the plan's statistics -----


def panel_series(rows, panel, measure):
    """[(year label, value)] of one measure, None where the panel is incomplete."""
    return [(row["year"], row["panels"].get(panel, {}).get(measure)) for row in rows]


def log_change(before, after):
    """log(mean of after) − log(mean of before); None when a value is missing or not positive.

    Example:
        >>> round(log_change([1.0, 1.0], [2.0, 2.0]), 4)
        0.6931
    """
    if not before or not after or any(value is None or value <= 0 for value in before + after):
        return None
    return math.log(sum(after) / len(after)) - math.log(sum(before) / len(before))


def window_change(values, start, window=WINDOW_YEARS, reference=REFERENCE_YEARS, gap=GAP_YEARS):
    """The change of values[start : start + window] against earlier reference years.

    The `reference` years end `gap` years before start; None when they don't fit.
    """
    if start - gap - reference < 0 or start + window > len(values):
        return None
    before = values[start - gap - reference : start - gap]
    return log_change(before, values[start : start + window])


def placebo_changes(rows, panel=PRIMARY[0], measure=PRIMARY[1]):
    """Every pseudo-evaluation inside the baseline.

    Each two-year window against the five years that end five years before it: the same
    spacing as the real evaluation.
    """
    values = [value for _, value in panel_series(rows, panel, measure)]
    labels = [row["year"] for row in rows]
    result = []
    for start in range(len(rows)):
        change = window_change(values, start)
        if change is None:
            continue
        first_reference = start - GAP_YEARS - REFERENCE_YEARS
        result.append(
            {
                "reference": f"{labels[first_reference]} → {labels[start - GAP_YEARS - 1]}",
                "window": f"{labels[start]} → {labels[start + WINDOW_YEARS - 1]}",
                "change": round(change, 5),
            }
        )
    return result


def placebo_threshold(changes, percentile=PLACEBO_PERCENTILE):
    """The pre-registered threshold: the `percentile`-th percentile of the placebo changes."""
    values = [row["change"] for row in changes]
    return round(float(np.percentile(values, percentile)), 5) if values else None


def analysis_plan():
    """The analysis plan, fixed now and sealed with the baseline."""
    return {
        "hypothesis": (
            "H1: in the evaluation window, relative congestion separation in the Midwest core "
            "panel is lower than in its last five baseline years, by more than chance "
            "variation in the baseline, and falls by more than in MISO South."
        ),
        "primary_measure": f"{PRIMARY[0]} / {PRIMARY[1]}",
        "secondary_measures": [
            "midwest_core / separation_usd_per_mwh",
            "midwest_core / congestion_share_mean",
            "midwest_core / separated_hour_share",
            "all_hubs / price_groups (reported; the three core hubs have formed three groups "
            "in every baseline year)",
            "nodes / relative_separation, congestion_share_median, congestion_share_p90, "
            "price_groups (Stage D rule) — when the nodal half is sealed",
            "Stage D groups per calendar year (the clusters file) — when the nodal half is sealed",
        ],
        "years": "22 September → 21 September, as the sealed year",
        "reference_years": f"the last {REFERENCE_YEARS} baseline years (2020–21 → 2024–25)",
        "evaluation_window": {
            "first_day": EVALUATION_FIRST_DAY.isoformat(),
            "last_day": EVALUATION_LAST_DAY.isoformat(),
            "years": WINDOW_YEARS,
            "rule": (
                "The window starts on the first 22 September on which MISO's published status "
                "shows every Tranche 1 project in service, and not before 2030-09-22; it lasts "
                f"{WINDOW_YEARS} years. If Tranche 2.1 projects enter service inside it, the "
                "evaluation is still run and the overlap is reported."
            ),
        },
        "statistics": {
            "change": (
                "log(mean of the window's yearly values) − log(mean of the reference years)"
            ),
            "difference_in_differences": (
                "the Midwest core change minus the South change, over the same years"
            ),
        },
        "placebo": (
            f"every {WINDOW_YEARS}-year window of the baseline against the {REFERENCE_YEARS} "
            f"years that end {GAP_YEARS} years before it, the spacing of the real evaluation "
            "(2025–26 → 2029–30 lie between the reference and the window)"
        ),
        "decision_rule": (
            f"H1 is supported when the change is below the {PLACEBO_PERCENTILE:g}th percentile "
            "of the baseline's placebo changes and the difference in differences is below zero. "
            "Both numbers are reported whatever they show. MISO South has too few baseline "
            "years for a placebo of the difference in differences."
        ),
        "controls_named_in_advance": [
            "fuel prices: the primary measure divides by the panel's mean DA price; Henry Hub "
            "gas is reported beside it",
            "MISO South as the comparison panel (no Tranche 1 line there)",
            "wind and solar capacity in MISO (EIA-860M), reported for each year",
            "Tranche 2.1 and other new lines in service in the window, reported",
            "changes to hub definitions or to how MISO computes the congestion component",
        ],
        "run_once": (
            "`transmission_baseline.evaluate` on the window's hub prices, once; the result "
            "is logged and published whatever it shows."
        ),
    }


def evaluate(sealed, window_rows, first_day=EVALUATION_FIRST_DAY):
    """The pre-registered evaluation: window rows (as `hub_baseline` rows) against the seal.

    Refuses a window that starts before the plan allows.
    """
    if first_day < EVALUATION_FIRST_DAY:
        raise ValueError("the plan's evaluation window starts no earlier than 2030-09-22")
    if len(window_rows) != WINDOW_YEARS:
        raise ValueError(f"the evaluation window holds {WINDOW_YEARS} years")
    for row in window_rows:
        if datetime.date.fromisoformat(row["first_day"]) < first_day:
            raise ValueError("a window year starts before the evaluation window")
    reference = sealed["baseline"]["hubs"][-REFERENCE_YEARS:]

    def change_of(panel):
        before = [value for _, value in panel_series(reference, panel, PRIMARY[1])]
        after = [value for _, value in panel_series(window_rows, panel, PRIMARY[1])]
        return log_change(before, after)

    change, control_change = change_of(PRIMARY[0]), change_of("south")
    threshold = sealed["baseline"]["placebo"]["threshold_change"]
    did = None if change is None or control_change is None else change - control_change
    return {
        "change": change,
        "difference_in_differences": did,
        "threshold_change": threshold,
        "supported": (change is not None and did is not None and change < threshold and did < 0),
    }


# ----- sealing -----


def canonical_bytes(value):
    """The JSON bytes that are hashed: sorted keys, no spaces, UTF-8."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def seal(value):
    """SHA-256 of the canonical JSON of value."""
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def run_baseline_study(market, store=None, clusters=None):
    """The whole P6 baseline: {"sealed": …, "sha256": …} plus, when given, the nodal half.

    Args:
        market: the hub HubMarket (Stage A), cut at 2025-09-21.
        store: a built LocationStore, or None.
        clusters: the Stage D clusters dict, or None.
    """
    if market.days[-1] > BASELINE_LAST_DAY:
        raise ValueError("P6 uses data up to 2025-09-21 only")
    years = evaluation_years(max(BASELINE_FIRST_DAY, market.days[0]), market.days[-1])
    rows = hub_baseline(market, years)
    placebo = placebo_changes(rows)
    sealed = {
        "module": "P6",
        "question": QUESTION,
        "anchors": list(ANCHORS),
        "assumptions": list(ASSUMPTIONS),
        "source": market.source,
        "panels": {"midwest_core": list(MIDWEST_CORE), "south": list(SOUTH)},
        "parameters": {
            "separation_threshold_usd_per_mwh": SEPARATION_THRESHOLD_USD_PER_MWH,
            "minimum_coverage": MINIMUM_COVERAGE,
            "cluster_distance_threshold": CLUSTER_DISTANCE_THRESHOLD,
            "reference_years": REFERENCE_YEARS,
            "window_years": WINDOW_YEARS,
            "gap_years": GAP_YEARS,
            "placebo_percentile": PLACEBO_PERCENTILE,
        },
        "plan": analysis_plan(),
        "baseline": {
            "first_day": years[0][1].isoformat(),
            "last_day": years[-1][2].isoformat(),
            "hubs": rows,
            "placebo": {
                "changes": placebo,
                "threshold_change": placebo_threshold(placebo),
            },
        },
    }
    study = {"sealed": sealed, "sha256": seal(sealed)}
    if store is not None and store.is_built():
        nodal = nodal_baseline(store, clusters, years)
        study["nodal"] = {"sealed": nodal, "sha256": seal(nodal)}
    else:
        study["nodal"] = {
            "status": (
                "not computed: the Stage C store of every location is not on this machine "
                "(`evobots data build --stage C`, then `--stage D`, from the raw MISO archive)"
            )
        }
    return study
