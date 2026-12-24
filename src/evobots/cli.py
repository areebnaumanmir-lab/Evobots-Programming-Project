"""Command line.

- `python -m evobots.cli capital [config] [--starting-capital …]`: the capital settings.
- `python -m evobots.cli data build --stage A [--raw …] [--store …] [--workers N]`: the hub
  price store from the MISO files on disk, checked against the recorded statistics (M1).
- `evobots serve [--port 8765] [--no-browser] [--demo]`: the local app in the browser.
"""

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

from evobots.capital_summary import capital_summary
from evobots.config import load_capital
from evobots.config.capital import MINIMUM_MPD_USD_PER_MWH, VIRTUAL_EXPOSURE_WINDOW_DAYS

# Full-sample 1-in-100-day full-size loss, 2019-01-01 → 2025-09-21, worse direction (always-INC),
# USD (capital_sizing.md §4; reproduced in round 21). CALIBRATION ONLY: it contains every storm
# of the sample, so simulation code must never use it; tests/test_sizing.py enforces that.
CALIBRATION_ONLY_FULL_SAMPLE_P99_USD = 27_897
# Worst 20-day full-size loss over the same sample (always-INC, ending in Winter Storm Elliott),
# USD (capital_sizing.md §5; reproduced in round 22). CALIBRATION ONLY, as above.
CALIBRATION_ONLY_FULL_SAMPLE_WORST_20_DAY_LOSS_USD = 484_372


def calibration_capital_summary(settings, cleared_share_fraction=0.72):
    """capital_summary at the full-sample calibration losses (for display, never simulation).

    Example:
        >>> from evobots.config.capital import CapitalSettings
        >>> round(calibration_capital_summary(CapitalSettings())["full_size_capital_usd"])
        1394850
    """
    return capital_summary(
        settings,
        CALIBRATION_ONLY_FULL_SAMPLE_P99_USD,
        CALIBRATION_ONLY_FULL_SAMPLE_WORST_20_DAY_LOSS_USD,
        cleared_share_fraction,
    )


def capital_report_lines(settings):
    """Plain-English lines describing a CapitalSettings, for the `capital` command."""
    summary = calibration_capital_summary(settings)
    caps = settings.hub_caps_mw()
    full_size_mwh = summary["full_size_mwh_per_day"]
    lines = [
        f"Starting capital: ${settings.starting_capital_usd:,.0f}",
        f"Daily risk budget: {settings.daily_risk_budget_fraction:.1%} of equity on a 1-in-100 day",
        "Per-hub caps (MW): " + ", ".join(f"{hub} {cap:g}" for hub, cap in caps.items()),
        f"Full size: {sum(caps.values()):g} MW x 24 h = {full_size_mwh:g} MWh per day",
        f"Full size is reached at ${summary['full_size_capital_usd']:,.0f} (full-sample p99, "
        "calibration only; point-in-time it varies, capital_sizing.md §4b)",
        f"MISO collateral at full size: {full_size_mwh:g} MWh x ${MINIMUM_MPD_USD_PER_MWH:g} MPD x "
        f"{VIRTUAL_EXPOSURE_WINDOW_DAYS} days = ${summary['collateral_at_full_size_usd']:,.0f}",
        "Virtual MWh Limit the pledged credit supports: "
        f"{summary['virtual_mwh_limit_mwh_per_day']:,.0f} MWh per day",
    ]
    if summary["ruin_floor_usd"] is None:
        lines.append("Death: out of money (no capital floor set)")
    else:
        lines.append(
            f"Capital floor: ${summary['ruin_floor_usd']:,.0f}; "
            f"headroom {summary['headroom_fraction']:.1%}"
        )
    lines += [f"Warning: {message}" for message in summary["warnings"]]
    return lines


def main(argv=None):
    """Entry point."""
    parser = argparse.ArgumentParser(prog="evobots")
    commands = parser.add_subparsers(dest="command", required=True)
    capital = commands.add_parser("capital", help="show the capital settings and what they imply")
    capital.add_argument("config", nargs="?", help="TOML file with a [capital] table")
    capital.add_argument("--starting-capital", type=float, dest="starting_capital_usd")
    capital.add_argument("--daily-risk-budget", type=float, dest="daily_risk_budget_fraction")
    capital.add_argument("--credit-share", type=float, dest="credit_share_fraction")
    capital.add_argument("--max-mw-per-hub-hour", type=float, dest="max_mw_per_hub_hour")
    capital.add_argument("--ruin-floor-fraction", type=float, dest="ruin_floor_fraction")
    capital.add_argument("--ruin-floor-usd", type=float, dest="ruin_floor_usd")
    data = commands.add_parser("data", help="build the data store (offline)")
    data_commands = data.add_subparsers(dest="data_command", required=True)
    pack = data_commands.add_parser(
        "pack", help="write evobots-data-pack.zip: this machine's built data and runs, for you"
    )
    pack.add_argument("--output", type=Path, default=Path("evobots-data-pack.zip"))
    pack.add_argument("--runs", nargs="*", help="run ids to include (default: all)")
    build = data_commands.add_parser("build", help="build and check a stage's store")
    build.add_argument("--stage", choices=["A", "D", "C"], default="A")
    build.add_argument("--raw", type=Path, default=Path("data/raw/miso"))
    build.add_argument("--store", type=Path, default=Path("data/store"))
    build.add_argument("--workers", type=int, default=4)
    serve = commands.add_parser("serve", help="open the app in the browser (localhost only)")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--no-browser", action="store_true")
    serve.add_argument("--demo", action="store_true", help="use synthetic demo data")
    run = commands.add_parser("run", help="run a MAP-Elites search (checkpoints, then exits)")
    run.add_argument("--run-id", help="R<n> (default: the next free number)")
    run.add_argument("--evaluations", type=int, default=20_000, help="budget, in traders scored")
    run.add_argument("--hours", type=float, help="stop after this many hours (resume later)")
    run.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    run.add_argument("--seed", type=int, default=1)
    run.add_argument("--selection-pressure", type=float, default=0.5)
    run.add_argument("--window-years", type=int, default=5)
    run.add_argument("--no-founders", action="store_true", help="the no-founder control run")
    run.add_argument(
        "--stage",
        choices=["A", "D"],
        default="A",
        help="A: trading hubs; D: cluster representatives",
    )
    run.add_argument(
        "--first-day",
        type=datetime.date.fromisoformat,
        help="first operating day the windows use (YYYY-MM-DD; default: the first in the store)",
    )
    run.add_argument(
        "--last-day",
        type=datetime.date.fromisoformat,
        help="last operating day the windows may use (YYYY-MM-DD; default: 2025-09-21); later "
        "days stay unseen, for out-of-sample studies such as `evobots policy crowding`",
    )
    run.add_argument("--demo", action="store_true", help="synthetic demo data")
    run.add_argument("--runs", type=Path, default=Path("runs"))
    resume = commands.add_parser("resume", help="continue a run from its last checkpoint")
    resume.add_argument("directory", type=Path)
    resume.add_argument("--hours", type=float)
    resume.add_argument("--demo", action="store_true")
    life = commands.add_parser("life", help="run Life mode, the market-time ecology")
    life.add_argument("--seed", type=int, default=1)
    life.add_argument("--initial-random", type=int, default=60)
    life.add_argument("--save", type=Path, help="write a JSON summary for the app")
    life.add_argument("--demo", action="store_true")
    refine = commands.add_parser("refine", help="a new run seeded with an elite (§11.5)")
    refine.add_argument("directory", type=Path, help="the parent run")
    refine.add_argument("trader")
    refine.add_argument("--run-id")
    refine.add_argument("--evaluations", type=int, default=5000)
    refine.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    refine.add_argument("--demo", action="store_true")
    report = commands.add_parser("report", help="write a run's report card (JSON and HTML)")
    report.add_argument("directory", type=Path)
    report.add_argument(
        "--trader", help="an elite's id (default: the best bot, else the nearest candidate)"
    )
    report.add_argument("--demo", action="store_true")
    sealed = commands.add_parser(
        "final-test", help="the sealed 12-month test, once per run (logged)"
    )
    sealed.add_argument("directory", type=Path)
    sealed.add_argument("--trader", help="an elite's id (default: the best bot)")
    sealed.add_argument(
        "--yes", action="store_true", help="confirm: this spends the run's hold-out"
    )
    sealed.add_argument("--opened-by", default="final-test")
    export = commands.add_parser(
        "export-bot", help="a trader as one standard-library .py file (equivalence-checked)"
    )
    export.add_argument("directory", type=Path, help="the run folder, e.g. runs/R101")
    export.add_argument("--trader", help="a trader's id (default: the run's deployable bot)")
    export.add_argument("--output", type=Path, help="file to write (default: bot_<id>.py)")
    export.add_argument("--check-days", type=int, default=200)
    export.add_argument("--demo", action="store_true")
    paper = commands.add_parser("paper", help="paper trading on forward data (2026-09-22 on)")
    paper.add_argument(
        "directory", type=Path, nargs="?", help="the run folder (its deployable bot trades)"
    )
    paper.add_argument("--trader", help="paper-trade this trader instead of the deployable bot")
    paper.add_argument(
        "--fetch",
        action="store_true",
        help="needs internet: save today's EPU, GPR and Henry Hub files as dated vintages first",
    )
    policy = commands.add_parser("policy", help="the public-policy track: rules laboratories")
    policy_commands = policy.add_subparsers(dest="policy_command", required=True)
    credit = policy_commands.add_parser(
        "credit", help="P2: MISO's collateral for virtual bids, backtested as a risk model"
    )
    credit.add_argument("--random", type=int, default=200, help="random traders in the population")
    credit.add_argument("--seed", type=int, default=1)
    credit.add_argument("--run", type=Path, help="also include this run's archive elites")
    credit.add_argument("--output", type=Path, default=Path("docs/data/policy/credit.json"))
    credit.add_argument("--demo", action="store_true", help="synthetic demo data")
    margin = policy_commands.add_parser(
        "margin", help="P9: the EU's anti-procyclicality margin tools on MISO's collateral"
    )
    margin.add_argument("--random", type=int, default=200, help="random traders in the population")
    margin.add_argument("--seed", type=int, default=1)
    margin.add_argument("--output", type=Path, default=Path("docs/data/policy/margin.json"))
    margin.add_argument("--demo", action="store_true", help="synthetic demo data")
    cover = policy_commands.add_parser(
        "cover2", help="P10: would a Cover 2 default fund survive the next storm?"
    )
    cover.add_argument("directory", type=Path, help="a finished run made with --last-day")
    cover.add_argument("--seed", type=int, default=1)
    cover.add_argument("--pool-multiple", type=int, default=50)
    cover.add_argument("--output", type=Path, default=Path("docs/data/policy/cover2.json"))
    cover.add_argument("--demo", action="store_true", help="the run used synthetic data")
    arbitrage = policy_commands.add_parser(
        "arbitrage", help="P1: limits to arbitrage under each RSG uplift regime"
    )
    arbitrage.add_argument(
        "--evaluations", type=int, default=20000, help="the identical budget of each block's search"
    )
    arbitrage.add_argument("--seed", type=int, default=1)
    arbitrage.add_argument("--workers", type=int, default=1)
    arbitrage.add_argument(
        "--reformed-blocks", type=int, help="reformed-regime blocks to search (default: all)"
    )
    arbitrage.add_argument("--output", type=Path, default=Path("docs/data/policy/arbitrage.json"))
    arbitrage.add_argument("--demo", action="store_true", help="synthetic demo data")
    baseline = policy_commands.add_parser(
        "baseline", help="P6: a sealed baseline of congestion before MISO's new transmission"
    )
    baseline.add_argument("--output", type=Path, default=Path("docs/data/policy/transmission.json"))
    baseline.add_argument("--demo", action="store_true", help="synthetic demo data")
    crowding = policy_commands.add_parser(
        "crowding", help="P8: do traders picked by backtest on the same history fail together?"
    )
    crowding.add_argument(
        "directory", type=Path, help="a finished run, e.g. one made with --last-day 2020-12-31"
    )
    crowding.add_argument("--draws", type=int, default=500, help="bootstrap resamples")
    crowding.add_argument(
        "--pool-multiple",
        type=int,
        default=50,
        help="random traders scored per archive slot for the 'selected random' population",
    )
    crowding.add_argument("--seed", type=int, default=1)
    crowding.add_argument("--output", type=Path, default=Path("docs/data/policy/crowding.json"))
    crowding.add_argument("--demo", action="store_true", help="the run used synthetic data")
    arguments = parser.parse_args(argv)
    if arguments.command not in ("capital", "data") and not getattr(arguments, "demo", False):
        from evobots.data.bundled import install_bundled_data

        for message in install_bundled_data(Path(".")):
            print(message)
    if arguments.command == "policy":
        return run_policy(arguments)
    if arguments.command == "report":
        return write_report(arguments)
    if arguments.command == "export-bot":
        return run_export_bot(arguments)
    if arguments.command == "paper":
        return run_paper(arguments)
    if arguments.command == "final-test":
        return run_final_test(arguments)
    if arguments.command == "run":
        return run_search(arguments)
    if arguments.command == "resume":
        return resume_search(arguments)
    if arguments.command == "life":
        return run_life_mode(arguments)
    if arguments.command == "refine":
        return run_refine(arguments)
    if arguments.command == "serve":
        return run_serve(arguments)
    if arguments.command == "data":
        return run_data_build(arguments)
    overrides = {
        name: getattr(arguments, name)
        for name in (
            "starting_capital_usd",
            "daily_risk_budget_fraction",
            "credit_share_fraction",
            "max_mw_per_hub_hour",
            "ruin_floor_fraction",
            "ruin_floor_usd",
        )
    }
    try:
        settings = load_capital(arguments.config, overrides)
    except ValueError as error:
        parser.error(str(error))
    print("\n".join(capital_report_lines(settings)))


def run_serve(arguments):
    """`serve`: start the app on localhost and open the browser."""
    import threading
    import webbrowser

    import uvicorn

    from evobots.app import server
    from evobots.service import Service

    if not arguments.demo:
        from evobots.data.pack import import_data_pack

        for message in import_data_pack(Path(".")):
            print(message)
    print("Loading data …")
    server.service_holder["service"] = Service(is_synthetic=arguments.demo)
    server.app_settings["is_demo"] = arguments.demo
    address = f"http://127.0.0.1:{arguments.port}/"
    print(f"evobots is running at {address} (close this window or press Ctrl+C to stop)")
    if not arguments.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(address)).start()
    uvicorn.run(server.app, host="127.0.0.1", port=arguments.port, log_level="warning")
    return 0


def evaluator_for(is_demo, stage="A", first_day=None):
    """The MISO evaluator from the data built here, or the synthetic one (with a notice).

    Args:
        is_demo: use synthetic demo data.
        stage: "A" (trading hubs) or "D" (yearly cluster representatives; needs
            `evobots data build --stage D`), or a run folder whose checkpoint names the stage
            and first day.
        first_day: Stage D only: load prices from this day (less a warm-up for the features
            and sizing) instead of 2005, to save memory.
    """
    from evobots.assess.scale_up import WARM_UP_DAYS
    from evobots.qd.evaluation import Evaluator

    if isinstance(stage, Path):
        stage, first_day = stage_of_run(stage)
    load_from = None
    if stage != "A" and first_day is not None:
        load_from = first_day - datetime.timedelta(days=WARM_UP_DAYS)
    evaluator = None if is_demo else Evaluator.from_store(stage=stage, first_day=load_from)
    if evaluator is None and stage != "A" and not is_demo:
        raise SystemExit(f"Stage {stage} isn't built here: run `evobots data build --stage D`.")
    if evaluator is None:
        print("Using synthetic demo data (no MISO hub table built on this machine).")
        evaluator = Evaluator.synthetic()
    return evaluator


def stage_of_run(directory):
    """(stage, first day) a run was started with (("A", None) for runs before stages)."""
    import pickle

    path = Path(directory) / "checkpoint.pickle"
    if not path.exists():
        return "A", None
    settings = pickle.loads(path.read_bytes())["settings"]
    return getattr(settings, "stage", "A"), settings.first_day


def next_run_id(runs_directory):
    """R<n> with n one more than the highest existing run."""
    numbers = [
        int(path.name[1:]) for path in Path(runs_directory).glob("R*") if path.name[1:].isdigit()
    ]
    return f"R{max(numbers, default=0) + 1}"


def print_progress(run):
    """One status line per batch."""
    best = max((elite.evaluation.fitness for elite in run.archive.values()), default=float("nan"))
    print(
        f"{run.evaluations_done:,}/{run.settings.evaluations:,} traders, window "
        f"{run.window_index + 1}/{len(run.windows)}, {len(run.archive)} elites, best F {best:+.3f}",
        flush=True,
    )


def run_search(arguments):
    """`run`: a MAP-Elites search; checkpoints every 10 minutes and at the end."""
    from evobots.qd.run import Run, SearchSettings

    run_id = arguments.run_id or next_run_id(arguments.runs)
    settings = SearchSettings(
        run_id=run_id,
        seed=arguments.seed,
        evaluations=arguments.evaluations,
        workers=arguments.workers,
        selection_pressure=arguments.selection_pressure,
        window_years=arguments.window_years,
        is_using_founders=not arguments.no_founders,
        stage=arguments.stage,
        first_day=arguments.first_day,
        last_day=arguments.last_day,
    )
    evaluator = evaluator_for(arguments.demo, arguments.stage, arguments.first_day)
    run = Run(settings, evaluator, arguments.runs / run_id)
    deadline = None if arguments.hours is None else arguments.hours * 3600
    run.run_until_done(
        deadline_seconds=deadline,
        progress=print_progress,
        should_stop=stop_requested(run.directory),
    )
    print(f"Saved {arguments.runs / run_id}; deployable decision: {run.current_bot()['decision']}")
    return 0


def resume_search(arguments):
    """`resume`: continue a run from its checkpoint."""
    from evobots.qd.run import Run

    run = Run.resume(arguments.directory, evaluator_for(arguments.demo, arguments.directory))
    deadline = None if arguments.hours is None else arguments.hours * 3600
    run.run_until_done(
        deadline_seconds=deadline,
        progress=print_progress,
        should_stop=stop_requested(run.directory),
    )
    print(f"Saved {arguments.directory}; deployable decision: {run.current_bot()['decision']}")
    return 0


def stop_requested(directory):
    """A callable that is True once runs/<id>/stop.request exists (the app's Stop)."""
    return lambda: (Path(directory) / "stop.request").exists()


def run_refine(arguments):
    """`refine`: a new run seeded with an elite of an earlier run and mutants of it (§11.5)."""
    from evobots.assess.final_test import run_ids_with_opened_holdout
    from evobots.bots.trader import genome_to_json
    from evobots.qd.run import Run, SearchSettings

    evaluator = evaluator_for(arguments.demo, arguments.directory)
    parent = Run.resume(arguments.directory, evaluator)
    elite = next(
        (item for item in parent.archive.values() if item.trader_id == arguments.trader), None
    )
    genome = elite.genome if elite is not None else parent.regenerate(arguments.trader)
    is_holdout_used = (
        parent.settings.is_holdout_used or parent.settings.run_id in run_ids_with_opened_holdout()
    )
    run_id = arguments.run_id or next_run_id(arguments.directory.parent)
    settings = SearchSettings(
        run_id=run_id,
        evaluations=arguments.evaluations,
        workers=arguments.workers,
        seed_genomes=((arguments.trader, genome_to_json(genome)),),
        parent_trader_ids=(arguments.trader,),
        prior_trials=parent.lineage.distinct_behaviours() + parent.settings.prior_trials,
        is_holdout_used=is_holdout_used,
        stage=parent.settings.stage,
        first_day=parent.settings.first_day,
    )
    run = Run(settings, evaluator, arguments.directory.parent / run_id)
    run.lineage.attach(arguments.directory / "lineage.sqlite")
    run.run_until_done(progress=print_progress, should_stop=stop_requested(run.directory))
    label = " (hold-out already used)" if is_holdout_used else ""
    print(f"Saved {run.directory}{label}; deployable decision: {run.current_bot()['decision']}")
    return 0


def run_policy(arguments):
    """`policy credit` and `policy crowding`: run a policy study and write its summary JSON."""
    import json

    if arguments.policy_command == "crowding":
        return run_crowding(arguments)
    if arguments.policy_command == "margin":
        return run_margin(arguments)
    if arguments.policy_command == "cover2":
        return run_cover_two(arguments)
    if arguments.policy_command == "arbitrage":
        return run_arbitrage(arguments)
    if arguments.policy_command == "baseline":
        return run_transmission_baseline(arguments)
    from evobots.policy.credit_laboratory import run_credit_laboratory

    evaluator = evaluator_for(arguments.demo)
    study = run_credit_laboratory(evaluator, arguments.random, arguments.seed, arguments.run)
    study["computed_on"] = datetime.date.today().isoformat()
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(study, indent=1, default=float, allow_nan=True) + "\n", encoding="utf-8"
    )
    current = next(row for row in study["rules"] if row["is_current"])
    print(
        f"wrote {arguments.output}: {sum(study['population'].values())} traders, "
        f"{study['study']['first_day']} → {study['study']['last_day']} ({study['source']})"
    )
    print(
        f"MISO today: breach rate {current['breach_rate']:.2%} of trader-blocks (standard ≤ 1 %); "
        f"unsecured loss ${current['unsecured']['0']['usd_per_year']:,.0f} a year "
        "for the population"
    )
    return 0


def run_margin(arguments):
    """`policy margin`: the margin-dampener study and its summary JSON."""
    import json

    from evobots.policy.margin_dampeners import run_margin_study

    study = run_margin_study(evaluator_for(arguments.demo), arguments.random, arguments.seed)
    study["computed_on"] = datetime.date.today().isoformat()
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(study, indent=1, default=float, allow_nan=True) + "\n", encoding="utf-8"
    )
    print(f"wrote {arguments.output}: {study['study']['first_day']} → {study['study']['last_day']}")
    for row in study["rules"]:
        cycle = row["procyclicality"]
        print(
            f"{row['name']:38} breaches {row['breach_rate']:6.2%}  "
            f"30-day rise {cycle['largest_rise']['30']:5.1f}x  "
            f"peak/trough {cycle['peak_to_trough']:5.1f}  "
            f"mean MPD ${row['mpd_usd_per_mwh']['mean']:6.1f}"
        )
    return 0


def run_cover_two(arguments):
    """`policy cover2`: the Cover 2 stress test on a finished run."""
    import json

    from evobots.policy.cover_two import run_cover_two_study
    from evobots.qd.run import Run

    run = Run.resume(arguments.directory, evaluator_for(arguments.demo, arguments.directory))
    study = run_cover_two_study(run, arguments.seed, arguments.pool_multiple)
    study["computed_on"] = datetime.date.today().isoformat()
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(study, indent=1, default=float, allow_nan=True) + "\n", encoding="utf-8"
    )
    print(
        f"wrote {arguments.output}: sizing {study['sizing_period'][0]} → "
        f"{study['sizing_period'][1]}, test {study['test_period'][0]} → {study['test_period'][1]}"
    )
    for rule, populations in study["results"].items():
        for population, values in populations.items():
            sizing, test = values["sizing"], values["test"]
            print(
                f"{rule[:14]:14} {population:16} Cover 2 ${sizing['cover_2_usd']:>10,.0f}  "
                f"worst realised ${test['worst_total_usd']:>11,.0f} ({test['worst_day']}, "
                f"{test['defaults_in_worst_block']} defaults) = "
                f"{test['multiple_of_cover_2']:.1f}x Cover 2 (severity {test['severity']:.1f} "
                f"x breadth {test['breadth']:.1f})"
            )
    return 0


def run_arbitrage(arguments):
    """`policy arbitrage`: P1, limits to arbitrage by RSG regime, and its summary JSON."""
    import json

    from evobots.policy.arbitrage_regimes import run_arbitrage_study
    from evobots.qd.evaluation import Evaluator

    if arguments.demo:
        print("Using synthetic demo data over 2005-04-01 → 2025-09-21 (all three regimes).")
        evaluator = Evaluator.synthetic(days=7479)
    else:
        evaluator = evaluator_for(False)
    study = run_arbitrage_study(
        evaluator,
        evaluations=arguments.evaluations,
        seed=arguments.seed,
        workers=arguments.workers,
        reformed_blocks=arguments.reformed_blocks,
    )
    study["computed_on"] = datetime.date.today().isoformat()
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(study, indent=1, default=float, allow_nan=True) + "\n", encoding="utf-8"
    )
    print(f"wrote {arguments.output}")
    for row in study["event_study"]["residual"]:
        print(
            f"{row['name']:22} premium {row['premium_usd_per_mwh']:+6.2f} $/MWh  "
            f"INC after fees {row['inc_after_fees_usd_per_mwh']:+6.2f}"
        )
    for block in study["search"]["blocks"]:
        best = block["best"]
        print(
            f"{block['name']:11} deflated Sharpe {best['deflated_sharpe']:.2f}  "
            f"PBO {block['pbo'] if block['pbo'] is None else round(block['pbo'], 2)}  "
            f"unseen-year P&L {block['top']['mean_unseen_pnl_per_mwh']:+.2f} $/MWh (top elites)"
        )
    return 0


def run_transmission_baseline(arguments):
    """`policy baseline`: P6, the sealed congestion baseline, written once.

    A file that already holds a seal is never overwritten with different numbers: the hub
    half must reproduce its SHA-256 exactly, and a sealed nodal half is kept as it is.
    """
    import json

    from evobots.data.clusters import read_clusters
    from evobots.data.location_store import LocationStore
    from evobots.policy.transmission_baseline import run_baseline_study
    from evobots.simulate.market import read_miso_hub_market, synthetic_hub_market

    if arguments.demo:
        print("Using synthetic demo data over 2005-09-22 → 2025-09-21.")
        market, store, clusters = synthetic_hub_market(days=7305), None, None
    else:
        market = read_miso_hub_market(
            Path("data/store/hub_prices.csv.gz"), Path("data/store/hub_arrays.npz")
        )
        if market is None:
            raise SystemExit("No MISO hub table here: run `evobots data build` first.")
        store, clusters = LocationStore(), read_clusters()
    study = run_baseline_study(market, store, clusters)
    output = arguments.output
    if output.exists():
        existing = json.loads(output.read_text(encoding="utf-8"))
        if existing.get("sha256") and existing["sha256"] != study["sha256"]:
            raise SystemExit(
                f"{output} is sealed with {existing['sha256']}; this computation gives "
                f"{study['sha256']}. The seal is not overwritten; find what changed."
            )
        if "sha256" in existing.get("nodal", {}) and "sha256" not in study["nodal"]:
            study["nodal"] = existing["nodal"]  # sealed elsewhere; kept as it is
        elif "sha256" in existing.get("nodal", {}):
            if existing["nodal"]["sha256"] != study["nodal"]["sha256"]:
                raise SystemExit(f"{output}'s nodal half is sealed with different numbers.")
        study["computed_on"] = existing.get("computed_on", datetime.date.today().isoformat())
    else:
        study["computed_on"] = datetime.date.today().isoformat()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(study, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    sealed = study["sealed"]
    print(f"wrote {output}: SHA-256 {study['sha256']}")
    print(f"nodal half: {study['nodal'].get('sha256') or study['nodal']['status']}")
    for row in sealed["baseline"]["hubs"]:
        core = row["panels"]["midwest_core"]
        print(
            f"{row['year']}  Midwest core separation "
            f"${core.get('separation_usd_per_mwh') or 0:5.2f}/MWh, "
            f"relative {core.get('relative_separation') or 0:.3f}, "
            f"share {core.get('congestion_share_mean') or 0:.3f}"
        )
    print(f"placebo threshold (log change): {sealed['baseline']['placebo']['threshold_change']}")
    return 0


def run_crowding(arguments):
    """`policy crowding`: the crowding study on a finished run."""
    import json

    from evobots.policy.crowding import run_crowding_study
    from evobots.qd.run import Run

    run = Run.resume(arguments.directory, evaluator_for(arguments.demo, arguments.directory))
    study = run_crowding_study(run, arguments.draws, arguments.seed, arguments.pool_multiple)
    study["computed_on"] = datetime.date.today().isoformat()
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(study, indent=1, default=float, allow_nan=True) + "\n", encoding="utf-8"
    )
    test = {name: values["test"] for name, values in study["measures"].items()}
    print(
        f"wrote {arguments.output}: test period {study['test_period'][0]} → "
        f"{study['test_period'][1]}"
    )
    for name, values in test.items():
        print(
            f"{name:16} correlation {values['mean_pairwise_correlation']:+.3f}  "
            f"effective share {values['effective_strategy_share']:.2f}  "
            f"herding {values['herding']:.2f}  co-crash {values['co_crash_share']:.0%}"
        )
    return 0


def run_life_mode(arguments):
    """`life`: simulate the ecology and print (and optionally save) its summary."""
    from evobots.qd.life import LifeSettings, run_life

    result = run_life(
        evaluator_for(arguments.demo),
        LifeSettings(seed=arguments.seed, initial_random=arguments.initial_random),
    )
    if arguments.save:
        by_id = {trader.trader_id: trader for trader in result.traders}
        roots = {}
        for trader in result.traders:
            root = trader
            while root.parent_id is not None:
                root = by_id[root.parent_id]
            entry = roots.setdefault(
                root.trader_id, [f"{root.trader_id} {root.name} ({root.origin})", 0, 1]
            )
            if trader is not root:
                entry[1] += 1
            entry[2] = max(entry[2], trader.generation)
        summary = {
            "traders": len(result.traders),
            "deepest_generation": result.deepest_generation(),
            "days": [day.isoformat() for day in result.days],
            "population_by_day": result.population_by_day.tolist(),
            "births": int(result.births_by_day.sum()),
            "deaths": int(result.deaths_by_day.sum()),
            "families": sorted(roots.values(), key=lambda entry: -entry[1]),
        }
        arguments.save.parent.mkdir(parents=True, exist_ok=True)
        arguments.save.write_text(json.dumps(summary), encoding="utf-8")
    print(
        f"{len(result.traders)} traders lived; deepest lineage {result.deepest_generation()} "
        f"generations; {int(result.population_by_day[-1])} alive on {result.days[-1]}"
    )
    return 0


def write_report(arguments):
    """`report`: the report card of a run's best bot (or a named elite) as JSON and HTML.

    On real data, G5 first re-scores the trader on every location over its unseen year
    (when the Stage C store is built). That happens before the run is loaded, so the two
    never share memory.
    """
    import gc

    from evobots.assess.report_card import ReportContext, report_card
    from evobots.assess.report_html import report_html
    from evobots.qd.run import Run

    every_location = None if arguments.demo else every_location_first(arguments)
    gc.collect()
    run = Run.resume(arguments.directory, evaluator_for(arguments.demo, arguments.directory))
    elite = None
    if arguments.trader:
        elite = next(
            (item for item in run.archive.values() if item.trader_id == arguments.trader), None
        )
    else:
        elite = run.choose_best() or run.nearest_candidate()
    if elite is None:
        print("No elite to report on.")
        return 1
    final_path = arguments.directory / "final_test.json"
    final = json.loads(final_path.read_text()) if final_path.exists() else None
    context = ReportContext.from_run(run, final)
    scale_up = None
    if every_location is not None and every_location["trader_id"] == elite.trader_id:
        from evobots.assess.scale_up import with_own_stage

        scale_up = with_own_stage(every_location, elite.genome, run.evaluator)
    card = report_card(context, elite, scale_up=scale_up)
    stem = arguments.directory / f"report_{elite.trader_id}"
    stem.with_suffix(".json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    stem.with_suffix(".html").write_text(report_html(card), encoding="utf-8")
    print(card["what_happened"])
    print(f"Wrote {stem}.json and {stem}.html")
    return 0


def every_location_first(arguments):
    """G5's Stage C score of the trader the report will be about, from the checkpoint alone.

    Returns:
        The score with "trader_id", or None (no Stage C store, no unseen year, or a trader
        that isn't an elite in the checkpoint).
    """
    import pickle

    from evobots.assess.scale_up import every_location_score
    from evobots.config.capital import CapitalSettings

    directory = Path(arguments.directory)
    bot_path = directory / "deployable" / "current_bot.json"
    checkpoint_path = directory / "checkpoint.pickle"
    if not bot_path.exists() or not checkpoint_path.exists():
        return None
    bot = json.loads(bot_path.read_text(encoding="utf-8"))
    trader_id = arguments.trader or bot.get("trader_id") or bot.get("nearest_candidate")
    unseen = bot.get("walk_forward_year")
    archive = pickle.loads(checkpoint_path.read_bytes())["archive"]
    elite = next((item for item in archive.values() if item.trader_id == trader_id), None)
    if elite is None or not unseen:
        return None
    first_day, last_day = (datetime.date.fromisoformat(day) for day in unseen)
    print(f"G5: scoring {trader_id} on every location, {first_day} → {last_day} …", flush=True)
    score = every_location_score(elite.genome, first_day, last_day, CapitalSettings())
    return None if score is None else {**score, "trader_id": trader_id}


def run_final_test(arguments):
    """`final-test`: open the sealed year once for the run's chosen trader."""
    if not arguments.yes:
        print(
            "The sealed test can be used once per run and every opening is logged. "
            "Run again with --yes to spend it."
        )
        return 1
    from evobots.assess.final_test import final_test
    from evobots.features.inputs import load_feature_inputs
    from evobots.qd.evaluation import Evaluator

    evaluator = Evaluator.from_store()
    if evaluator is None:
        print("The sealed test needs the MISO data built on this machine.")
        return 1
    result = final_test(
        arguments.directory, evaluator, load_feature_inputs(), arguments.trader, arguments.opened_by
    )
    print(json.dumps(result, indent=2))
    return 0


def trader_genome_of_run(directory, trader_id, evaluator):
    """(genome, header record) of a run's trader, or of its deployable bot.

    With trader_id None it is the deployable bot; (None, None) when the run's decision is
    "do nothing".
    """
    from evobots.bots.trader import genome_from_json
    from evobots.qd.run import Run

    if trader_id is None:
        path = Path(directory) / "deployable" / "current_bot.json"
        bot = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if bot.get("decision") != "trade":
            return None, None
        trader_id = bot["trader_id"]
        genome = genome_from_json(json.dumps(bot["genome"]))
        run = None
    else:
        run = Run.resume(directory, evaluator)
        elite = next((item for item in run.archive.values() if item.trader_id == trader_id), None)
        genome = elite.genome if elite is not None else run.regenerate(trader_id)
    record = {"trader_id": trader_id, "run_id": Path(directory).name}
    if run is not None:
        lineage = run.lineage.record(trader_id)
        if lineage is not None:
            record.update(
                parent_ids=lineage.parent_ids, operator=lineage.origin, evaluation=lineage.birth
            )
    return genome, record


def run_export_bot(arguments):
    """`export-bot`: write bot_<id>.py after the equivalence test passes."""
    from evobots.deploy.export import export_bot

    evaluator = evaluator_for(arguments.demo, arguments.directory)
    genome, record = trader_genome_of_run(arguments.directory, arguments.trader, evaluator)
    if genome is None:
        print('The run\'s decision is "do nothing": name a trader with --trader to export it.')
        return 1
    output = arguments.output or Path(f"bot_{record['trader_id']}.py")
    result = export_bot(genome, record, evaluator, output, arguments.check_days)
    print(
        f"Wrote {result['path']}: the file bids exactly what the engine bids on "
        f"{result['days_checked']} random days ({result['rows_checked']:,} location-hours, "
        f"{result['bids_checked']:,} bids). Run: python {output.name} --inputs day.csv"
    )
    return 0


def run_paper(arguments):
    """`paper`: settle the forward days and list the next day's bids."""
    from evobots.career.model import PRESETS
    from evobots.config.capital import CapitalSettings
    from evobots.deploy.paper import (
        PAPER_DIRECTORY,
        paper_market,
        paper_trade,
        write_paper_result,
    )
    from evobots.features.inputs import load_feature_inputs
    from evobots.features.store import build_feature_store
    from evobots.qd.evaluation import Evaluator

    if arguments.fetch:
        from evobots.deploy.vintages import save_vintages

        for line in save_vintages():
            print(line)
    if arguments.directory is None:
        return 0
    market, newest = paper_market()
    if market is None:
        print("Paper trading needs the Stage A store: run `evobots data build`.")
        return 1
    store = build_feature_store(market, load_feature_inputs(is_forward_included=True))
    evaluator = Evaluator(market, store, CapitalSettings(), PRESETS["individual"])
    genome, record = trader_genome_of_run(arguments.directory, arguments.trader, evaluator)
    run_id = Path(arguments.directory).name
    label = (
        f"{record['trader_id']} ({run_id})" if record else f"{run_id}: do nothing (no bot passes)"
    )
    result = paper_trade(genome, evaluator, newest, label)
    folder = PAPER_DIRECTORY / (record["trader_id"] if record else run_id)
    write_paper_result(result, folder)
    summary = result.summary
    print(
        f"{label}: {summary['settled_days']} forward days settled, "
        f"{summary['waiting_days']} waiting for RT; P&L ${summary['pnl_usd']:,.0f}; "
        f"{summary['next_bids']} bids for {summary['next_day']}. Wrote {folder}/"
    )
    return 0


def run_data_build(arguments):
    """`data build`: build the store for a stage and print the checks; 1 if any fails.

    `data pack` writes the personal data pack instead (`evobots.data.pack`).
    """
    if getattr(arguments, "data_command", None) == "pack":
        from evobots.data.pack import build_data_pack

        output = build_data_pack(Path("."), arguments.output, arguments.runs)
        print(f"Wrote {output} ({output.stat().st_size / 2**20:.1f} MB). It holds MISO-derived ")
        print("data for your own use: keep it private (MISO's terms, docs/data_sources.md).")
        return 0
    if arguments.stage in ("C", "D"):
        from evobots.data.clusters import CLUSTERS_PATH, build_clusters
        from evobots.data.location_store import LOCATION_STORE_DIRECTORY, build_location_store

        directory = arguments.store / LOCATION_STORE_DIRECTORY.relative_to("data/store")
        built = build_location_store(arguments.raw, directory, arguments.workers)
        for year, day_count, location_count in built:
            print(f"Stage C {year}: {day_count} days × {location_count} locations")
        if arguments.stage == "D":
            from evobots.data.location_store import LocationStore

            clusters_path = arguments.store / CLUSTERS_PATH.relative_to("data/store")
            result = build_clusters(LocationStore(directory), clusters_path)
            for entry in result["years"]:
                print(
                    f"Stage D {entry['year']}: {len(entry['representatives'])} groups "
                    f"from {entry['candidates']} locations"
                )
        return 0
    from evobots.data.build import build_stage_a

    lines, is_passing = build_stage_a(arguments.raw, arguments.store, arguments.workers)
    print("\n".join(lines))
    return 0 if is_passing else 1


if __name__ == "__main__":
    sys.exit(main())
