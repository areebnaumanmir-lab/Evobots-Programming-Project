"""P8, crowding: do AI traders selected on the same history fail together?

The question (`docs/policy_track_proposal.md`, P8): when many firms pick trading algorithms
by backtest on the same data, do the algorithms converge on the same positions and lose on the
same days? Financial regulators name this herding as a stability risk of AI in finance (FSB,
*The Financial Stability Implications of Artificial Intelligence*, 2024). The August 2007
"quant meltdown", when similar quantitative strategies lost together, is the classic case
(Khandani & Lo).

**Design** (`docs/maths.md` §9):
- **Selection.** One evolutionary run sees only data up to its last window, chosen to end
  before the test (`evobots run --last-day 2020-12-31`).
- **Three populations of equal size** are taken from it:
  - **diverse:** the MAP-Elites archive, one trader per cell of the behaviour map, which
    deliberately keeps different kinds of strategy;
  - **profit-ranked:** the traders with the highest fitness on the final training window,
    one per distinct behaviour. This is what competing firms deploy when each picks its best
    backtest;
  - **selected random:** the best backtests among independently generated random traders,
    one per behaviour. They share no ancestors, so crowding among them comes from selection on
    the same history alone, not from a common lineage in the run;
  - **random:** random traders, the benchmark of independent strategies.
- **The test period** runs from the day after the run's last window to 2025-09-21. It is
  unseen by the selection and includes Uri, the 2022 gas spike and Elliott. The sealed year is
  never read.

**Measures** (each trader settled by the simulator under its own account rules; only traders
whose daily P&L varies count):
- the mean pairwise correlation of daily P&L;
- the effective number of independent strategies (participation ratio of the correlation
  matrix's eigenvalues), as a share of the traders;
- herding: on each day, the imbalance between traders net long (DEC) and net short (INC)
  among those with a position, |#DEC − #INC| / #active, averaged over days;
- co-crash: for each day, the share of traders for whom it is one of their own worst 1 % of
  days. The largest share is reported, where independence would give about 1 %;
- co-breach: in each 2-day exposure block, the share of active traders whose loss exceeds
  MISO's collateral ($12 × MWh × 2 days, `policy.credit_laboratory`);
- tail concentration: the population's worst day as a share of the sum of each trader's own
  worst day (1 = everyone's worst day is the same day).

Two differences get a 90 % stationary-bootstrap interval over days: profit-ranked minus
diverse (does keeping diversity help?) and selected random minus random (does selection on
the same history alone crowd?).

Example (four identical traders and one mirror image: one strategy, mostly on one side):
    >>> base = np.array([1.0, -2.0, 0.5, 3.0])
    >>> pnl = np.column_stack([base, base, base, base, -base])
    >>> measures = crowding_measures(pnl, pnl, np.ones_like(pnl))
    >>> round(measures["effective_strategy_share"], 2), round(measures["herding"], 2)
    (0.2, 0.6)
"""

import dataclasses
import datetime
import math

import numpy as np

from evobots.assess.statistics import (
    effective_trial_count,
    politis_white_block_length,
    stationary_bootstrap_indices,
)
from evobots.data.periods import EVOLUTION_LAST_DAY, touches_holdout
from evobots.policy.credit_laboratory import (
    TradingRecord,
    exposure_blocks,
)

WORST_DAY_SHARE = 0.01
MINIMUM_TEST_DAYS = 365  # less than a year of unseen days can't test crowding in shocks
MINIMUM_ACTIVE_FOR_HERDING = 5
CANDIDATE_MULTIPLE = 20  # lineage candidates read per archive slot before de-duplicating
BOOTSTRAP_DRAWS = 500
INTERVAL = (0.05, 0.95)
COLLATERAL_MPD_USD_PER_MWH = 12.0
EXPOSURE_WINDOW_DAYS = 2
POPULATIONS = ("diverse", "profit-ranked", "selected random", "random")
SELECTION_POOL_MULTIPLE = 50  # random traders scored per slot for "selected random"
CONTRASTS = (("profit-ranked", "diverse"), ("selected random", "random"))
QUESTION = (
    "When firms pick trading algorithms by backtest on the same history, do the algorithms "
    "converge on the same positions and lose on the same days, and does a search that keeps "
    "diverse strategies fail together less?"
)
ANCHORS = (
    "FSB (2024), The Financial Stability Implications of Artificial Intelligence: firms using "
    "similar models may herd and amplify market swings.",
    "Khandani & Lo, What Happened to the Quants in August 2007?: similar quantitative "
    "strategies lost together as they unwound.",
)
ASSUMPTIONS = (
    "Selection sees only data up to the run's last window; the test period is unseen.",
    "Each trader trades as the project's default account trades it ($1.5M, the 2 % risk "
    "budget, its own pause and cap genes), alone: traders do not move prices (price-takers).",
    "Populations are the same size; the profit-ranked one keeps one trader per distinct "
    "behaviour, so exact copies do not inflate crowding.",
    "Virtual bids at the eight trading hubs (Stage A); the sealed year is never read.",
)


@dataclasses.dataclass(frozen=True)
class Paths:
    """Daily outcomes of a population over a period: arrays (days, traders).

    Attributes:
        names: trader names.
        days: the period's days.
        pnl_usd: daily P&L after fees.
        net_mwh: cleared DEC MWh − cleared INC MWh (> 0 net long).
        submitted_mwh: MWh bid.
    """

    names: tuple
    days: tuple
    pnl_usd: np.ndarray
    net_mwh: np.ndarray
    submitted_mwh: np.ndarray


def varying_columns(matrix):
    """Columns whose values change over the period (a constant has no correlation)."""
    return np.asarray(matrix, dtype=float).std(axis=0) > 0


def mean_pairwise_correlation(pnl):
    """Mean off-diagonal Pearson correlation of the varying columns (NaN below two)."""
    varying = np.asarray(pnl, dtype=float)[:, varying_columns(pnl)]
    count = varying.shape[1]
    if count < 2:
        return math.nan
    correlation = np.corrcoef(varying, rowvar=False)
    return float((correlation.sum() - count) / (count * (count - 1)))


def herding_index(net_mwh):
    """Mean over days of |#net long − #net short| / #with a position (days with ≥ 5 active)."""
    signs = np.sign(np.asarray(net_mwh, dtype=float))
    active = (signs != 0).sum(axis=1)
    usable = active >= MINIMUM_ACTIVE_FOR_HERDING
    if not usable.any():
        return math.nan
    return float(np.mean(np.abs(signs[usable].sum(axis=1)) / active[usable]))


def simultaneous_crash(pnl, share=WORST_DAY_SHARE):
    """(largest daily share of traders in their own worst `share` of days, that day's index)."""
    pnl = np.asarray(pnl, dtype=float)[:, varying_columns(pnl)]
    if pnl.shape[1] == 0:
        return math.nan, None
    count = max(1, int(round(share * pnl.shape[0])))
    order = np.argsort(pnl, axis=0, kind="stable")[:count]
    hits = np.zeros(pnl.shape[0])
    for column in range(pnl.shape[1]):
        hits[order[:, column]] += 1
    shares = hits / pnl.shape[1]
    worst = int(np.argmax(shares))
    return float(shares[worst]), worst


def simultaneous_breach(pnl, submitted_mwh):
    """(largest share of active traders breaching collateral in one 2-day block, block start)."""
    pnl = np.asarray(pnl, dtype=float)
    submitted_mwh = np.asarray(submitted_mwh, dtype=float)
    days = tuple(range(pnl.shape[0]))
    count = pnl.shape[0] // EXPOSURE_WINDOW_DAYS
    breaches = np.zeros(count)
    active = np.zeros(count)
    mpd = np.full(pnl.shape[0], COLLATERAL_MPD_USD_PER_MWH)
    for column in range(pnl.shape[1]):
        record = TradingRecord("", "", days, pnl[:, column], submitted_mwh[:, column])
        blocks = exposure_blocks(record, mpd, EXPOSURE_WINDOW_DAYS)
        block_index = blocks.first_position // EXPOSURE_WINDOW_DAYS
        active[block_index] += 1
        breaches[block_index] += blocks.is_breach()
    with np.errstate(invalid="ignore", divide="ignore"):
        shares = np.where(active > 0, breaches / np.maximum(active, 1), 0.0)
    worst = int(np.argmax(shares)) if count else 0
    return (float(shares[worst]) if count else math.nan), worst * EXPOSURE_WINDOW_DAYS


def tail_concentration(pnl):
    """The population's worst day ÷ the sum of each trader's own worst day (1 = all at once)."""
    pnl = np.asarray(pnl, dtype=float)
    individual = -np.minimum(pnl.min(axis=0), 0.0).sum()
    if individual <= 0:
        return math.nan
    return float(-min(pnl.sum(axis=1).min(), 0.0) / individual)


def crowding_measures(pnl, net_mwh, submitted_mwh):
    """Every crowding measure of one population over one period (see the module docstring)."""
    pnl = np.asarray(pnl, dtype=float)
    varying = varying_columns(pnl)
    active_count = int(varying.sum())
    crash_share, crash_day = simultaneous_crash(pnl)
    breach_share, breach_day = simultaneous_breach(pnl, submitted_mwh)
    effective = effective_trial_count(pnl[:, varying]) if active_count else 0.0
    return {
        "traders": int(pnl.shape[1]),
        "active_traders": active_count,
        "mean_pairwise_correlation": mean_pairwise_correlation(pnl),
        "effective_strategies": effective,
        "effective_strategy_share": effective / active_count if active_count else math.nan,
        "herding": herding_index(net_mwh),
        "co_crash_share": crash_share,
        "co_crash_day_index": crash_day,
        "co_breach_share": breach_share,
        "co_breach_day_index": breach_day,
        "tail_concentration": tail_concentration(pnl),
    }


def effective_strategy_share(pnl):
    """Effective independent strategies ÷ traders whose P&L varies (NaN when none varies)."""
    varying = varying_columns(pnl)
    if not varying.any():
        return math.nan
    return effective_trial_count(np.asarray(pnl, dtype=float)[:, varying]) / int(varying.sum())


def bootstrap_difference(first, second, measure, draws=BOOTSTRAP_DRAWS, seed=0):
    """90 % stationary-bootstrap interval of measure(first) − measure(second), resampling days.

    Both populations are resampled on the same days, so common shocks stay paired. The mean
    block length is chosen (Politis & White) on the two populations' mean daily P&L.
    """
    first, second = np.asarray(first, dtype=float), np.asarray(second, dtype=float)
    observed = measure(first) - measure(second)
    block = politis_white_block_length(first.mean(axis=1) + second.mean(axis=1))
    generator = np.random.Generator(np.random.PCG64(seed))
    differences = []
    for _ in range(draws):
        indices = stationary_bootstrap_indices(first.shape[0], block, generator)
        differences.append(measure(first[indices]) - measure(second[indices]))
    differences = np.array(differences)
    differences = differences[~np.isnan(differences)]
    if not len(differences):
        return {"difference": observed, "low": math.nan, "high": math.nan, "block_days": block}
    low, high = np.quantile(differences, INTERVAL)
    return {"difference": observed, "low": float(low), "high": float(high), "block_days": block}


# ----- populations from a run -----


def selection_end_index(run):
    """One past the last day the run's windows used (its last forward year's end)."""
    return max(forward_end for _, _, forward_end in run.windows)


def selected_random(run, size, pool_size, seed):
    """The `size` best backtests on the final training window among `pool_size` random traders.

    Only traders alive at the end of the window count, one per behaviour, best fitness first.
    """
    from evobots.bots.variation import random_genome

    train_start, train_end, _ = run.windows[-1]
    generator = np.random.Generator(np.random.PCG64([seed, 2]))
    scored = []
    for number in range(pool_size):
        genome = random_genome(generator, run.ranges)
        evaluation = run.evaluator.evaluate(genome, train_start, train_end)
        if evaluation.is_alive:
            scored.append((evaluation.fitness, number, genome))
    scored.sort(key=lambda entry: (-entry[0], entry[1]))
    chosen, behaviours = [], set()
    for _, number, genome in scored:
        behaviour = run.evaluator.behaviour(genome)
        if behaviour in behaviours:
            continue
        behaviours.add(behaviour)
        chosen.append((f"selected random {number + 1:04d}", genome))
        if len(chosen) == size:
            break
    return chosen


def populations_from_run(run, random_count=None, seed=1, pool_multiple=SELECTION_POOL_MULTIPLE):
    """{population: [(name, genome)]} of equal size from a finished run (see the docstring).

    Returns:
        (populations, details) with details on the selection window and the overlap.
    """
    from evobots.bots.variation import random_genome

    train_start, train_end, _ = run.windows[-1]
    final_day = run.evaluator.day(train_end - 1).isoformat()
    elites = sorted(run.archive.values(), key=lambda elite: elite.record.trader_id)
    size = len(elites)
    diverse = [(elite.record.trader_id, elite.genome) for elite in elites]
    candidates = [
        (elite.evaluation.fitness, elite.record.behaviour_id, elite.record.trader_id, elite.genome)
        for elite in elites
        if elite.evaluation.start == train_start and elite.evaluation.end == train_end
    ]
    for record in run.lineage.best_on_window(final_day, CANDIDATE_MULTIPLE * size):
        candidates.append((record.fitness, record.behaviour_id, record.trader_id, None))
    candidates.sort(key=lambda candidate: (-candidate[0], candidate[2]))
    ranked, behaviours = [], set()
    for _, behaviour, trader_id, genome in candidates:
        if behaviour in behaviours:
            continue
        behaviours.add(behaviour)
        ranked.append((trader_id, genome if genome is not None else run.regenerate(trader_id)))
        if len(ranked) == size:
            break
    generator = np.random.Generator(np.random.PCG64(seed))
    random_count = size if random_count is None else random_count
    randoms = [
        (f"random {number + 1:03d}", random_genome(generator, run.ranges))
        for number in range(random_count)
    ]
    selected = selected_random(run, size, pool_multiple * size, seed)
    overlap = len({name for name, _ in diverse} & {name for name, _ in ranked})
    details = {
        "run_id": run.settings.run_id,
        "evaluations": run.evaluations_done,
        "final_training_window": [
            run.evaluator.day(train_start).isoformat(),
            final_day,
        ],
        "selection_data_end": run.evaluator.day(selection_end_index(run) - 1).isoformat(),
        "profit_ranked_in_archive": overlap,
        "selection_pool_random_traders": pool_multiple * size,
    }
    populations = {
        "diverse": diverse,
        "profit-ranked": ranked,
        "selected random": selected,
        "random": randoms,
    }
    return populations, details


def population_paths(evaluator, named_genomes, start, end):
    """Settle each genome over days start … end−1 under its own account rules: Paths."""
    from evobots.simulate.settlement import settle

    columns = {"pnl": [], "net": [], "submitted": []}
    for _, genome in named_genomes:
        result = settle(
            evaluator.decisions(genome, start, end),
            evaluator.market,
            start,
            end,
            evaluator.account_rules(genome),
            evaluator.cost_table,
        )
        columns["pnl"].append(np.asarray(result.daily_pnl_usd, dtype=float))
        columns["net"].append(
            np.asarray(result.cleared_dec_mwh, dtype=float)
            - np.asarray(result.cleared_inc_mwh, dtype=float)
        )
        columns["submitted"].append(np.asarray(result.submitted_mwh, dtype=float))
    return Paths(
        tuple(name for name, _ in named_genomes),
        tuple(evaluator.market.days[start:end]),
        np.column_stack(columns["pnl"]),
        np.column_stack(columns["net"]),
        np.column_stack(columns["submitted"]),
    )


def event_rows(paths, events):
    """For each event inside the period: population loss and the share of traders losing."""
    ordinals = np.array([day.toordinal() for day in paths.days])
    rows = {}
    for label, (first, last) in events.items():
        inside = (ordinals >= datetime.date.fromisoformat(first).toordinal()) & (
            ordinals <= datetime.date.fromisoformat(last).toordinal()
        )
        if not inside.any():
            continue
        totals = paths.pnl_usd[inside].sum(axis=0)
        varying = varying_columns(paths.pnl_usd)
        rows[label] = {
            "days": int(inside.sum()),
            "population_pnl_usd": float(totals.sum()),
            "share_of_traders_losing": float(np.mean(totals[varying] < 0))
            if varying.any()
            else 0.0,
        }
    return rows


def run_crowding_study(run, draws=BOOTSTRAP_DRAWS, seed=1, pool_multiple=SELECTION_POOL_MULTIPLE):
    """The whole study on a finished run: a JSON-ready dict (summary statistics only).

    Example (a short synthetic run):
        >>> from evobots.qd.evaluation import Evaluator
        >>> from evobots.qd.run import Run, SearchSettings
        >>> evaluator = Evaluator.synthetic(days=2600, seed=4)
        >>> run = Run(SearchSettings(evaluations=150, batch_size=50,
        ...           last_day=datetime.date(2023, 6, 30)), evaluator)
        >>> run.run_until_done()
        >>> study = run_crowding_study(run, draws=20, pool_multiple=2)
        >>> sorted(study["measures"]) == sorted(POPULATIONS), study["test_period"][1]
        (True, '2025-09-21')
    """
    from evobots.assess.report_card import EVENT_CALENDAR

    evaluator = run.evaluator
    populations, details = populations_from_run(run, seed=seed, pool_multiple=pool_multiple)
    train_start, train_end, _ = run.windows[-1]
    test_start = selection_end_index(run)
    test_end = len(evaluator.market.days)
    test_days = evaluator.market.days[test_start:test_end]
    if len(test_days) < MINIMUM_TEST_DAYS:
        raise ValueError(
            f"the test period has {len(test_days)} unseen days; it needs at least "
            f"{MINIMUM_TEST_DAYS}: run the search with --last-day (e.g. 2020-12-31)"
        )
    if touches_holdout(test_days[0], test_days[-1]):
        raise ValueError("the test period must end before the sealed year")
    if test_days[-1] > EVOLUTION_LAST_DAY:
        raise ValueError("the test period ends at 2025-09-21")
    periods = {"selection": (train_start, train_end), "test": (test_start, test_end)}
    paths = {
        (population, period): population_paths(evaluator, genomes, start, end)
        for population, genomes in populations.items()
        for period, (start, end) in periods.items()
    }
    measures = {}
    for population in POPULATIONS:
        measures[population] = {}
        for period in periods:
            values = crowding_measures(
                paths[population, period].pnl_usd,
                paths[population, period].net_mwh,
                paths[population, period].submitted_mwh,
            )
            period_days = paths[population, period].days
            for key in ("co_crash_day_index", "co_breach_day_index"):
                index = values.pop(key)
                values[key.replace("_index", "")] = (
                    period_days[index].isoformat() if index is not None else None
                )
            measures[population][period] = values
    functions = (
        ("mean_pairwise_correlation", mean_pairwise_correlation, "pnl_usd"),
        ("effective_strategy_share", effective_strategy_share, "pnl_usd"),
        ("herding", herding_index, "net_mwh"),
    )
    contrasts = {}
    for first, second in CONTRASTS:
        contrasts[f"{first} minus {second}"] = {
            name: bootstrap_difference(
                getattr(paths[first, "test"], field),
                getattr(paths[second, "test"], field),
                function,
                draws,
                seed,
            )
            for name, function, field in functions
        }
    events = {label: (first, last) for label, (first, last, _) in EVENT_CALENDAR.items()}
    return {
        "question": QUESTION,
        "anchors": list(ANCHORS),
        "assumptions": list(ASSUMPTIONS),
        "source": evaluator.market.source,
        **details,
        "selection_period": [
            evaluator.day(train_start).isoformat(),
            evaluator.day(train_end - 1).isoformat(),
        ],
        "test_period": [test_days[0].isoformat(), test_days[-1].isoformat()],
        "population_sizes": {
            population: len(populations[population]) for population in POPULATIONS
        },
        "measures": measures,
        "contrasts": contrasts,
        "events": {
            population: event_rows(paths[population, "test"], events) for population in POPULATIONS
        },
        "bootstrap_draws": draws,
    }
