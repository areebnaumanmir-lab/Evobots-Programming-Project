"""The data behind every app page (`docs/design_spec.md` §15).

The app reaches it only through `evobots.service`.

A page is a dict: {"title", "description", "sections": [...]}. A section is
{"title", "description", "kind", ...} with kind one of:
- "metrics": {"items": [(label, value, note)]};
- "table": {"headers": [...], "rows": [[...]], "links": optional {row index: url}};
- "chart": {"svg": SVG text computed here};
- "text": {"paragraphs": [...]}; "list": {"items": [...]};
- "code": {"text": ..., "download": url};
- "html": {"html": Markdown rendered to HTML (Docs page only)};
- "actions": {"forms": [{"label", "url", "fields": [...], "confirm": text or None}]}.
The template (`app/templates/page.html`) draws each kind; no number is computed in the browser.

Example:
    >>> page = gallery_page()
    >>> {section["kind"] for section in page["sections"]} >= {"metrics", "table", "chart"}
    True
"""

import csv
import datetime
import json
import math
import pickle
import re
import subprocess
import sys
import time
import tomllib
import urllib.parse
from pathlib import Path

import numpy as np

from evobots import charts

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
RUNS_DIRECTORY = REPOSITORY_ROOT / "runs"
DOCS_DIRECTORY = REPOSITORY_ROOT / "docs"
CACHE_DIRECTORY = RUNS_DIRECTORY / "cache"
LOG_DIRECTORY = RUNS_DIRECTORY / "logs"
CAPITAL_SETTINGS_PATH = REPOSITORY_ROOT / "config" / "capital.local.toml"
PAGES_PATH = Path(__file__).resolve().parent / "app" / "pages.toml"
ORFE_DIRECTORY = DOCS_DIRECTORY / "data" / "orfe"
POLICY_DIRECTORY = DOCS_DIRECTORY / "data" / "policy"
STOP_FILE_NAME = "stop.request"
HOLDOUT_LOG_PATH = REPOSITORY_ROOT / "data" / "holdout_access_log.jsonl"
TRADERS_PER_PAGE = 100
STAGE_CLUSTERS_PATH = REPOSITORY_ROOT / "data" / "store" / "stage_d_clusters.json"
STAGES = (("A", "A: the trading hubs"), ("D", "D: cluster representatives (yearly)"))
STATE = {"evaluator": None, "is_demo": None, "jobs": {}}


# ----- shared helpers -----


def section(title, description, kind, **content):
    """One page section."""
    return {"title": title, "description": description, "kind": kind, **content}


def navigation():
    """The left navigation from pages.toml: [(group, [(title, path)])]."""
    data = tomllib.loads(PAGES_PATH.read_text(encoding="utf-8"))
    groups = []
    for group in data["group"]:
        groups.append((group["name"], [(page["title"], page["path"]) for page in group["page"]]))
    return groups


def evaluator(is_demo=False):
    """The shared evaluator (MISO when built here, else synthetic), loaded once."""
    if STATE["evaluator"] is None or STATE["is_demo"] != is_demo:
        from evobots.qd.evaluation import Evaluator

        loaded = None if is_demo else Evaluator.from_store(REPOSITORY_ROOT)
        STATE["evaluator"] = loaded or Evaluator.synthetic()
        STATE["is_demo"] = is_demo
    return STATE["evaluator"]


def full_runs():
    """Full MAP-Elites runs (those with a checkpoint), newest first, with their status."""
    runs = []
    for directory in RUNS_DIRECTORY.glob("R*"):
        status_path = directory / "status.json"
        if not (directory / "checkpoint.pickle").exists() or not status_path.exists():
            continue
        status = json.loads(status_path.read_text(encoding="utf-8"))
        current_path = directory / "deployable" / "current_bot.json"
        status["current"] = (
            json.loads(current_path.read_text(encoding="utf-8")) if current_path.exists() else None
        )
        status["directory"] = directory
        runs.append(status)
    return sorted(runs, key=lambda status: status.get("updated_at_utc", ""), reverse=True)


def holdout_status_text():
    """'Sealed: never opened' or the latest opening, read from the committed access log.

    Reads the log only (the hold-out accessor itself is imported by the final test alone).
    """
    if not HOLDOUT_LOG_PATH.exists():
        return "Sealed: never opened"
    openings = [
        json.loads(line)
        for line in HOLDOUT_LOG_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not openings:
        return "Sealed: never opened"
    latest = openings[-1]
    return (
        f"Opened on {latest['opened_at_utc'][:10]} for {latest['trader_id']} in {latest['run_id']}"
    )


def best_bot_link():
    """(text, url) of the top-right Best bot link (§11.4)."""
    for status in full_runs():
        current = status["current"]
        if current and current.get("decision") == "trade":
            return (
                f"Best bot: {current['name']}",
                f"/traders/{status['run_id']}/{current['trader_id']}",
            )
    return "Best bot: do nothing", "/best"


def read_checkpoint(run_id):
    """A run's checkpoint state (archive, bandit, counters), or None."""
    path = RUNS_DIRECTORY / run_id / "checkpoint.pickle"
    if not path.exists():
        return None
    return pickle.loads(path.read_bytes())


def table_from_records(records, columns):
    """(headers, rows) from dicts and [(header, key or callable)]."""
    headers = [header for header, _ in columns]
    rows = []
    for record in records:
        row = []
        for _, key in columns:
            value = key(record) if callable(key) else record.get(key)
            row.append("" if value is None else value)
        rows.append(row)
    return headers, rows


def money(value):
    """$1,234,567."""
    return f"${value:,.0f}"


def thin(values, points=1500):
    """Every k-th value so a chart has at most `points` points."""
    step = max(1, len(values) // points)
    return values[::step]


# ----- jobs (long work in worker processes) -----


def start_job(name, arguments):
    """Start `evobots <arguments>` in a worker process, logging to runs/logs/<name>.log."""
    LOG_DIRECTORY.mkdir(parents=True, exist_ok=True)
    log = (LOG_DIRECTORY / f"{name}.log").open("w", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-m", "evobots.cli", *arguments],
        cwd=REPOSITORY_ROOT,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    STATE["jobs"][name] = {"process": process, "started": time.time(), "arguments": arguments}
    return {"state": "running", "job": name, "message": f"Started: evobots {' '.join(arguments)}"}


def job_status(name):
    """{"state": running | done | failed | unknown, "log": last lines}."""
    job = STATE["jobs"].get(name)
    log_path = LOG_DIRECTORY / f"{name}.log"
    tail = log_path.read_text(encoding="utf-8").splitlines()[-5:] if log_path.exists() else []
    if job is None:
        return {"state": "unknown", "log": tail}
    code = job["process"].poll()
    state = "running" if code is None else ("done" if code == 0 else "failed")
    return {"state": state, "log": tail, "seconds": round(time.time() - job["started"])}


def next_run_id():
    """R<n> after the highest run number in runs/."""
    numbers = [int(path.name[1:]) for path in RUNS_DIRECTORY.glob("R*") if path.name[1:].isdigit()]
    return f"R{max(numbers, default=0) + 1}"


def validated_int(value, label, low, high):
    """An integer in [low, high] or ValueError with a plain message."""
    try:
        number = int(float(value))
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must be a number") from error
    if not low <= number <= high:
        raise ValueError(f"{label} must be between {low:,} and {high:,}")
    return number


def start_search(values, is_demo=False):
    """Start a MAP-Elites run from the Evolution page's form."""
    evaluations = validated_int(
        values.get("evaluations", 5000), "Traders to evaluate", 100, 10_000_000
    )
    workers = validated_int(values.get("workers", 2), "Worker processes", 1, 64)
    seed = validated_int(values.get("seed", 1), "Random seed", 1, 10**9)
    stage = str(values.get("stage", "A"))
    if stage not in dict(STAGES):
        raise ValueError("Locations must be stage A or D")
    if stage == "D" and not is_demo and not STAGE_CLUSTERS_PATH.exists():
        raise ValueError("Stage D isn't built here: run `evobots data build --stage D` first")
    run_id = next_run_id()
    arguments = [
        "run",
        "--run-id",
        run_id,
        "--evaluations",
        str(evaluations),
        "--workers",
        str(workers),
        "--seed",
        str(seed),
    ]
    if stage != "A" and not is_demo:
        arguments += ["--stage", stage]
    if values.get("no_founders"):
        arguments.append("--no-founders")
    if is_demo:
        arguments.append("--demo")
    return start_job(run_id, arguments)


def stop_search(run_id):
    """Ask a run to stop after its current batch (it checkpoints first)."""
    directory = RUNS_DIRECTORY / run_id
    if not directory.exists():
        raise ValueError(f"no run {run_id}")
    (directory / STOP_FILE_NAME).write_text("stop\n", encoding="utf-8")
    return {
        "state": "stopping",
        "message": f"{run_id} will stop after its current batch and checkpoint.",
    }


def resume_search(run_id, is_demo=False):
    """Continue a stopped run."""
    (RUNS_DIRECTORY / run_id / STOP_FILE_NAME).unlink(missing_ok=True)
    return start_job(
        f"{run_id}-resume",
        ["resume", str(RUNS_DIRECTORY / run_id)] + (["--demo"] if is_demo else []),
    )


def start_report(run_id, trader_id, is_demo=False):
    """Write a trader's report card in a worker."""
    arguments = ["report", str(RUNS_DIRECTORY / run_id), "--trader", trader_id] + (
        ["--demo"] if is_demo else []
    )
    return start_job(f"report-{trader_id}", arguments)


def start_refine(run_id, trader_id, is_demo=False):
    """A Refine run seeded with this trader (§11.5)."""
    new_id = next_run_id()
    arguments = ["refine", str(RUNS_DIRECTORY / run_id), trader_id, "--run-id", new_id] + (
        ["--demo"] if is_demo else []
    )
    return start_job(new_id, arguments)


def run_final_test(run_id, trader_id, confirmation):
    """The sealed test, once per run, only after typing the run id (§12.4)."""
    if confirmation != run_id:
        raise ValueError(
            f"type the run id ({run_id}) to confirm: the sealed test is spent once used"
        )
    return start_job(
        f"final-{run_id}",
        [
            "final-test",
            str(RUNS_DIRECTORY / run_id),
            "--trader",
            trader_id,
            "--yes",
            "--opened-by",
            "app",
        ],
    )


def start_life():
    """Life mode in a worker, saved to runs/life.json."""
    return start_job("life", ["life", "--save", str(RUNS_DIRECTORY / "life.json")])


# ----- pages -----


def home_page(is_demo=False):
    """Home: data, hold-out, runs, the deployable bot, and what needs the internet."""
    store_path = REPOSITORY_ROOT / "data/store/hub_prices.csv.gz"
    evaluation = evaluator(is_demo)
    days = evaluation.store.days
    metrics = [
        (
            "Price data",
            "MISO hubs" if evaluation.store.source == "MISO" else "synthetic demo",
            "built on this machine" if store_path.exists() else "no MISO table built here",
        ),
        ("Days", f"{days[0]} → {days[-1]}", f"{len(days):,} operating days"),
        (
            "Sealed hold-out",
            holdout_status_text(),
            "2025-09-22 → 2026-09-21, opened only by the Final test",
        ),
        ("Runs", str(len(full_runs())), "MAP-Elites runs in runs/"),
    ]
    runs = full_runs()
    headers, rows = table_from_records(
        runs,
        [
            ("Run", "run_id"),
            ("Traders", lambda status: f"{status['evaluations_done']:,}/{status['budget']:,}"),
            ("Window", lambda status: f"{status['window_index'] + 1}/{status['windows']}"),
            ("Elites", "elites"),
            ("Deepest lineage", "deepest_lineage"),
            ("Decision", lambda status: (status["current"] or {}).get("decision", "–")),
            ("Updated (UTC)", "updated_at_utc"),
        ],
    )
    links = {index: f"/evolution?run={status['run_id']}" for index, status in enumerate(runs)}
    internet = [
        "First install: `uv` and the Python packages (the launchers do it once).",
        "Weather forecasts, gas, EPU, GPR and EIA-860M: `tools/fetch_nws_forecasts.py`, "
        "`tools/fetch_series.py` (keyless sources).",
        "MISO prices: download in a browser and save into data/raw/miso/ (MISO forbids automated "
        "access); then `evobots data build`.",
        "Everything else (runs, reports, the app) works offline.",
    ]
    text, url = best_bot_link()
    return {
        "title": "evobots",
        "description": (
            "Evolves small, readable trading bots for MISO virtual bidding, judges each like a "
            "trading career, and hands over the best one, or says “do nothing”."
        ),
        "sections": [
            *(
                []
                if evaluation.store.source == "MISO"
                else [
                    section(
                        "Running on demo prices",
                        "No MISO data on this computer yet, so every page shows synthetic prices.",
                        "list",
                        items=[
                            "Have a data pack? Put evobots-data-pack.zip in this folder or "
                            "in your Downloads folder, close this app's window and start it "
                            "again: it is imported automatically.",
                            "Or build your own from MISO's files: docs/tutorial.md, step 7.",
                        ],
                    )
                ]
            ),
            section(
                "Status", "What this copy of evobots has and has done.", "metrics", items=metrics
            ),
            section(
                "Deployable bot",
                "The best trader passing the quick gates in the newest run (§11.4).",
                "list",
                items=[f"[{text}]({url})"],
            ),
            section(
                "Runs",
                "Click a run for its map, progress and best bot.",
                "table",
                headers=headers,
                rows=rows,
                links=links,
            ),
            section(
                "Needs the internet",
                "Only these steps go online; each has an offline alternative.",
                "list",
                items=internet,
            ),
            section(
                "Quick run",
                "The one-page slider app: a short search with downloads.",
                "list",
                items=["[Open the quick run page](/quick)"],
            ),
        ],
    }


def capital_page(values=None):
    """Capital: what the capital settings imply (§13), with badges."""
    from evobots.cli import calibration_capital_summary
    from evobots.config.capital import CapitalSettings

    saved = {}
    if CAPITAL_SETTINGS_PATH.exists():
        saved = tomllib.loads(CAPITAL_SETTINGS_PATH.read_text(encoding="utf-8")).get("capital", {})
    choices = {
        **saved,
        **{key: float(value) for key, value in (values or {}).items() if value not in ("", None)},
    }
    settings = CapitalSettings(**choices)
    summary = calibration_capital_summary(settings)
    fields = [
        ("starting_capital_usd", "Starting capital", "USD", 250_000, 5_000_000, 50_000),
        ("daily_risk_budget_fraction", "Daily risk budget", "fraction", 0.005, 0.05, 0.005),
        ("credit_share_fraction", "Credit share", "fraction", 0.05, 0.8, 0.05),
        ("max_mw_per_hub_hour", "MW cap per hub-hour", "MW", 0.5, 20, 0.5),
    ]
    form = {
        "label": "Recalculate",
        "url": "/capital",
        "method": "get",
        "fields": [
            {
                "name": name,
                "label": label,
                "unit": unit,
                "type": "range",
                "min": low,
                "max": high,
                "step": step,
                "value": getattr(settings, name),
                "badge": "Your choice",
            }
            for name, label, unit, low, high, step in fields
        ],
    }
    save = {
        "label": "Save as my defaults",
        "url": "/api/capital",
        "fields": form["fields"],
        "confirm": None,
    }
    caps = settings.hub_caps_mw()
    metrics = [
        (
            "Full size",
            f"{summary['full_size_mwh_per_day']:,.0f} MWh/day",
            "Σ caps × 24 h (From market data: each hub's typical volume)",
        ),
        (
            "Capital for full size",
            money(summary["full_size_capital_usd"]),
            "1-in-100-day loss ÷ budget (full-sample calibration only)",
        ),
        (
            "Collateral at full size",
            money(summary["collateral_at_full_size_usd"]),
            "MWh × $12 MPD × 2 days (From market data, estimate)",
        ),
        (
            "Virtual MWh Limit",
            f"{summary['virtual_mwh_limit_mwh_per_day']:,.0f} MWh/day",
            "what the pledged credit supports",
        ),
    ]
    return {
        "title": "Capital",
        "description": (
            "How much money each trader starts with and how much risk it may take; every number "
            "below is computed in Python."
        ),
        "sections": [
            section(
                "Settings",
                "Move a slider and press Recalculate; Save keeps them for new runs.",
                "actions",
                forms=[form, save],
            ),
            section("What they imply", "", "metrics", items=metrics),
            section(
                "Caps by hub",
                "min(cap, 5 % of the hub's median cleared virtual MW), rounded to 0.1 MW.",
                "table",
                headers=["Hub", "MW"],
                rows=[[hub, f"{cap:g}"] for hub, cap in caps.items()],
            ),
            section("Warnings", "", "list", items=summary["warnings"] or ["None."]),
        ],
    }


def save_capital(values):
    """Write the capital choices to config/capital.local.toml (git-ignored)."""
    from evobots.config.capital import CapitalSettings

    choices = {key: float(value) for key, value in values.items() if value not in ("", None)}
    CapitalSettings(**choices)  # validates
    lines = ["# Saved from the app's Capital page.", "[capital]"] + [
        f"{key} = {value!r}" for key, value in sorted(choices.items())
    ]
    CAPITAL_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    CAPITAL_SETTINGS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "state": "saved",
        "message": f"Saved to {CAPITAL_SETTINGS_PATH.relative_to(REPOSITORY_ROOT)}",
    }


def docs_page():
    """Docs: every document, grouped."""
    groups = {"Explanation": [], "Rounds": [], "Reference": []}
    for path in sorted(DOCS_DIRECTORY.rglob("*.md")):
        relative = path.relative_to(DOCS_DIRECTORY).as_posix()
        title = (
            path.read_text(encoding="utf-8").splitlines()[0].lstrip("# ")
            if path.stat().st_size
            else relative
        )
        group = (
            "Rounds"
            if relative.startswith("rounds/")
            else (
                "Reference"
                if relative
                in (
                    "config_reference.md",
                    "dependencies.md",
                    "glossary.md",
                    "verify_register.md",
                    "references.md",
                )
                else "Explanation"
            )
        )
        groups[group].append(f"[{title}](/docs/{relative})")
    return {
        "title": "Docs",
        "description": "Every document of the project, rendered here from docs/.",
        "sections": [section(name, "", "list", items=items) for name, items in groups.items()],
    }


def doc_page(relative):
    """One Markdown document rendered to HTML (internal links rewritten to /docs/…)."""
    import markdown

    path = (DOCS_DIRECTORY / relative).resolve()
    if DOCS_DIRECTORY.resolve() not in path.parents or path.suffix != ".md" or not path.exists():
        raise FileNotFoundError(relative)
    text = path.read_text(encoding="utf-8")
    base = path.parent.relative_to(DOCS_DIRECTORY.resolve()).as_posix()

    def rewrite(match):
        target = match.group(2)
        if "://" in target or target.startswith(("#", "/")):
            return match.group(0)
        resolved = (Path(base) / target).as_posix() if base != "." else target
        parts = []
        for part in resolved.split("/"):
            if part == ".." and parts:
                parts.pop()
            elif part not in ("", "."):
                parts.append(part)
        return f"[{match.group(1)}](/docs/{'/'.join(parts)})"

    text = re.sub(r"\[([^\]]*)\]\(([^)\s]+)\)", rewrite, text)
    rendered = markdown.markdown(text, extensions=["tables", "fenced_code", "toc"])
    return {
        "title": path.stem.replace("_", " "),
        "description": f"docs/{relative}",
        "sections": [section("", "", "html", html=rendered)],
    }


def gallery_page():
    """Gallery: every component in the current theme."""
    points = [(f"day {index}", float(np.sin(index / 9) * 100 + index)) for index in range(120)]
    cells = {
        (column, row): (column * row, f"cell {column},{row}")
        for column in range(10)
        for row in range(8)
        if (column + row) % 3
    }
    return {
        "title": "Gallery",
        "description": (
            "Every component in the current theme (edit app/static/theme.css and reload)."
        ),
        "sections": [
            section(
                "Metrics",
                "Title, one-line description, value.",
                "metrics",
                items=[
                    ("Final equity", "$1,645,210", "unseen test year"),
                    ("Worst fall", "12 %", "from the running peak"),
                ],
            ),
            section(
                "Table",
                "Plain table with tabular figures.",
                "table",
                headers=["Trader", "Fitness"],
                rows=[["R1-12", "+0.123"], ["R1-40", "−0.051"]],
            ),
            section(
                "Line chart",
                "Ink line; spikes kept when thinned.",
                "chart",
                svg=charts.line_chart(points, "example"),
            ),
            section(
                "Bar chart",
                "Losses in the signal colour.",
                "chart",
                svg=charts.bar_chart([("gain", 3.0), ("loss", -2.0)], "bars"),
            ),
            section(
                "Map",
                "The MAP-Elites grid: darker = fitter, white = empty.",
                "chart",
                svg=charts.grid_map(cells, 10, 8),
            ),
            section(
                "Code",
                "Generated source, with a download link.",
                "code",
                text="def decide(x):\n    return None\n",
                download=None,
            ),
            section(
                "Actions",
                "Every action is a word, never a boxed button.",
                "actions",
                forms=[
                    {"label": "Do something", "url": "/api/noop", "fields": [], "confirm": None}
                ],
            ),
        ],
    }


def settings_page():
    """Settings: every value with who sets it (§13.1)."""
    rows = [
        ["Starting capital", "Your choice", "Capital page"],
        ["Daily risk budget", "Your choice", "Capital page"],
        ["Credit share", "Your choice", "Capital page"],
        ["MW cap per hub-hour (5 MW, 5 % of volume)", "Your choice", "Capital page"],
        ["Each hub's median cleared MW", "From market data", "cleared-bids reports 2023–2025"],
        ["MPD", "From market data", "$12 floor, estimate (round 28)"],
        [
            "Fees and RSG",
            "From market data",
            "labelled estimates until the Rates Factors file arrives",
        ],
        ["Risk-free rate", "From market data", "FRED DTB3"],
        [
            "Career preset and layers",
            "Your choice",
            "`evobots run`; individual (out of money) by default",
        ],
        ["Fixed yearly costs ($50k)", "Your choice, assumption", "L4 only"],
        [
            "Collateral, position scale, trailing 1-in-100 loss",
            "From the trader's account",
            "computed each day",
        ],
    ]
    return {
        "title": "Settings",
        "description": "Every value and who sets it. Only “Your choice” values are editable.",
        "sections": [
            section("Values", "", "table", headers=["Value", "Badge", "Where"], rows=rows)
        ],
    }


def cached_json(name, compute):
    """A JSON cache in runs/cache (recomputed when missing)."""
    path = CACHE_DIRECTORY / f"{name}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    data = compute()
    CACHE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, default=str), encoding="utf-8")
    return data


def data_page(is_demo=False):
    """Data: coverage, feature status and distributions."""
    from evobots.features.catalogue import FEATURES
    from evobots.features.store import feature_summary

    evaluation = evaluator(is_demo)
    store = evaluation.store
    summary = cached_json(
        f"feature_summary_{store.source.replace(' ', '_')}", lambda: feature_summary(store)
    )
    feature_rows = []
    for feature in FEATURES:
        entry = summary[feature.name]
        quantiles = " / ".join(
            f"{entry[label]:.3g}" for label in ("p5", "p50", "p95") if label in entry
        )
        feature_rows.append(
            [
                feature.display_name,
                feature.unit.label() if feature.kind == "number" else feature.kind,
                entry["first_day"] or "–",
                f"{entry['missing_fraction']:.1%}",
                quantiles,
            ]
        )
    market = evaluation.market
    hub_rows = []
    for index, hub in enumerate(market.hubs):
        known = ~np.isnan(market.day_ahead[:, :, index]).all(axis=1)
        if known.any():
            first, last = np.flatnonzero(known)[[0, -1]]
            hub_rows.append(
                [hub, str(market.days[first]), str(market.days[last]), f"{known.mean():.1%}"]
            )
    daily = np.nanmean(market.day_ahead, axis=(1, 2))
    points = thin(
        [(str(day), float(value)) for day, value in zip(market.days, daily) if value == value]
    )
    return {
        "title": "Data",
        "description": (
            f"{store.source}: {store.days[0]} → {store.days[-1]}. Every input a trader reads, "
            "point-in-time."
        ),
        "sections": [
            section(
                "Hubs",
                "First and last day with DA prices, and the share of days priced.",
                "table",
                headers=["Hub", "First", "Last", "Days priced"],
                rows=hub_rows,
            ),
            section(
                "Average DA price",
                "Daily mean over hubs and hours ($/MWh).",
                "chart",
                svg=charts.line_chart(points, "DA", unit=""),
            ),
            location_stages_section(is_demo),
            section(
                "The 25 features",
                "Populated status and 5th / 50th / 95th percentiles (docs/features.md).",
                "table",
                headers=["Feature", "Unit", "First day", "Missing", "p5 / p50 / p95"],
                rows=feature_rows,
            ),
        ],
    }


def location_stages_section(is_demo=False):
    """Data page: which location stages are built here (§7.10: A hubs, D clusters, C all)."""
    from evobots.data.location_store import LOCATION_STORE_DIRECTORY, LocationStore

    store = LocationStore(REPOSITORY_ROOT / LOCATION_STORE_DIRECTORY)
    years = [] if is_demo else store.years()
    clusters = (
        None
        if is_demo or not STAGE_CLUSTERS_PATH.exists()
        else json.loads(STAGE_CLUSTERS_PATH.read_text(encoding="utf-8"))
    )
    groups = {entry["year"]: entry for entry in clusters["years"]} if clusters else {}
    rows = [
        [
            year,
            f"{store.index(year)['day_count']:,}",
            f"{len(store.index(year)['locations']):,}",
            f"{len(groups[year]['representatives']):,} of {groups[year]['candidates']:,}"
            if year in groups and groups[year]["candidates"]
            else "hubs only"
            if year in groups
            else "–",
        ]
        for year in years
    ]
    description = (
        f"Stage C: {len(years)} years built, {store.size_bytes() / 2**30:.1f} GB on disk. "
        + (
            f"Stage D: groups cut at 1 − ρ = {clusters['threshold']} (Spearman, average linkage)."
            if clusters
            else "Stage D: not built (`evobots data build --stage D`)."
        )
        if years
        else "Only Stage A (the trading hubs) is built here: `evobots data build --stage D` "
        "builds every location (Stage C) and the yearly groups (Stage D)."
    )
    return section(
        "Location stages",
        description,
        "table",
        headers=["Year", "Days", "Locations (Stage C)", "Stage D groups"],
        rows=rows,
    )


def simulator_page(is_demo=False):
    """Simulator: the baselines at full size reproduce capital_sizing.md §4."""
    from evobots.config.capital import CapitalSettings
    from evobots.simulate.settlement import AccountRules, constant_decisions, settle

    evaluation = evaluator(is_demo)
    market = evaluation.market

    def compute():
        start = (
            market.day_index(datetime.date(2019, 1, 1))
            if market.days[0] < datetime.date(2019, 1, 1)
            else 0
        )
        caps_by_hub = CapitalSettings().hub_caps_mw()
        caps = np.array([caps_by_hub.get(hub, 5.0) for hub in market.hubs])
        rules = AccountRules(cost_multiple=0.0, is_rounding=False)
        rows = []
        for name, side in (("always INC", -1), ("always DEC", 1)):
            result = settle(
                constant_decisions(market, side, caps),
                market,
                start,
                len(market.days),
                rules,
                history_start=start,
            )
            full = result.full_size_daily_pnl_usd
            worst = int(np.argmin(full))
            rows.append(
                [
                    name,
                    f"{full.mean():+,.0f}",
                    f"{np.percentile(-full, 99):,.0f}",
                    f"{-full.min():,.0f}",
                    str(result.days[worst]),
                ]
            )
        return {"rows": rows, "first": str(market.days[start])}

    data = cached_json(f"simulator_{market.source.replace(' ', '_')}", compute)
    return {
        "title": "Simulator",
        "description": (
            "Clearing, fees, sizing, credit and death (docs/maths.md §4). The baselines at full "
            "size, unrounded and without costs, reproduce capital_sizing.md §4 on MISO data."
        ),
        "sections": [
            section(
                "Baselines at full size",
                f"From {data['first']}; capital_sizing.md: always-INC mean +$474, 1-in-100 loss "
                "$27,897, worst $492,173 on 2022-12-23; always-DEC worst $176,554 on 2021-02-18.",
                "table",
                headers=[
                    "Baseline",
                    "Mean day ($)",
                    "1-in-100 loss ($)",
                    "Worst day ($)",
                    "Worst day",
                ],
                rows=data["rows"],
            ),
            section(
                "Costs",
                "Labelled estimates until MISO's rate file arrives.",
                "list",
                items=[
                    "Schedule 17 + 24: $0.0902/MWh on |net| per node-hour",
                    "DA RSG on net virtual demand: $0.05/MWh from 2008-11 (placeholder)",
                    "DDC on net virtual supply: $0 / $1.80 / $0.11 by era",
                    "Constraint Management Charge: not modelled",
                ],
            ),
        ],
    }


def lineage_store(run_id):
    """A run's lineage store."""
    from evobots.qd.lineage import LineageStore

    path = RUNS_DIRECTORY / run_id / "lineage.sqlite"
    if not path.exists():
        raise FileNotFoundError(run_id)
    return LineageStore(path)


def traders_page(run_id=None, query="", page_number=1):
    """Traders: search a run's lineage by id, name, origin or operator.

    Shows TRADERS_PER_PAGE at a time, newest first.
    """
    runs = full_runs()
    if run_id is None and runs:
        run_id = runs[0]["run_id"]
    if run_id is None:
        return {
            "title": "Traders",
            "description": "No run yet: start one on the Evolution page.",
            "sections": [],
        }
    store = lineage_store(run_id)
    page_number = max(1, int(page_number))
    records = store.search(
        query, limit=TRADERS_PER_PAGE + 1, offset=(page_number - 1) * TRADERS_PER_PAGE
    )
    has_more = len(records) > TRADERS_PER_PAGE
    records = records[:TRADERS_PER_PAGE]
    headers = [
        "Trader",
        "Name",
        "Origin",
        "Generation",
        "Fitness",
        "Alive",
        "Offspring",
        "In the archive",
    ]
    rows = [
        [
            record.trader_id,
            record.name,
            record.origin,
            record.generation,
            "" if record.fitness is None else f"{record.fitness:+.3f}",
            "yes" if record.is_alive else f"no ({record.death_cause})",
            record.offspring,
            "yes" if record.has_entered_archive else "",
        ]
        for record in records
    ]
    links = {index: f"/traders/{run_id}/{record.trader_id}" for index, record in enumerate(records)}
    form = {
        "label": "Search",
        "url": "/traders",
        "method": "get",
        "fields": [
            {"name": "run", "label": "Run", "type": "text", "value": run_id},
            {
                "name": "query",
                "label": "Id, name, origin or operator",
                "type": "text",
                "value": query,
            },
        ],
    }
    query_text = urllib.parse.urlencode({"run": run_id, "query": query})
    pager = {
        "text": f"Page {page_number}",
        "previous": f"/traders?{query_text}&page={page_number - 1}" if page_number > 1 else None,
        "next": f"/traders?{query_text}&page={page_number + 1}" if has_more else None,
    }
    return {
        "title": "Traders",
        "pager": pager,
        "description": (
            f"Run {run_id}: {store.count():,} traders, {store.distinct_behaviours():,} distinct "
            "behaviours. Newest first."
        ),
        "sections": [
            section("Search", "", "actions", forms=[form]),
            section(
                "Traders",
                "Click one for its code, rules, life and family.",
                "table",
                headers=headers,
                rows=rows,
                links=links,
            ),
        ],
    }


def trader_genome(run_id, trader_id, is_demo=False):
    """(record, genome) of a trader, stored or regenerated from its birth record."""
    from evobots.bots.trader import genome_from_json
    from evobots.qd.run import Run

    store = lineage_store(run_id)
    record = store.record(trader_id)
    if record is None:
        raise FileNotFoundError(trader_id)
    stored = store.genome_json(record.genome_id)
    if stored is not None:
        return record, genome_from_json(stored)
    run = Run.resume(RUNS_DIRECTORY / run_id, evaluator(is_demo))
    return record, run.regenerate(trader_id)


def trader_source_text(run_id, trader_id, is_demo=False):
    """(file name, the trader's generated Python file)."""
    from evobots.bots.source import trader_source

    record, genome = trader_genome(run_id, trader_id, is_demo)
    text = trader_source(
        genome,
        {
            "trader_id": trader_id,
            "parent_ids": record.parent_ids,
            "operator": record.origin,
            "evaluation": record.birth,
            "run_id": run_id,
        },
    )
    return f"trader_{trader_id}.py", text


def trader_page(run_id, trader_id, day_text=None, is_demo=False):
    """Trader: rules, code, life, what it saw, family, actions (§9.4, §15.1)."""
    from evobots.bots.source import input_rows
    from evobots.bots.trader import describe, trader_decisions

    record, genome = trader_genome(run_id, trader_id, is_demo)
    evaluation_engine = evaluator(is_demo)
    store = lineage_store(run_id)
    state = read_checkpoint(run_id)
    start_index = evaluation_engine.index_of(datetime.date.fromisoformat(record.window_first_day))
    end_index = evaluation_engine.index_of(datetime.date.fromisoformat(record.window_last_day)) + 1
    life = evaluation_engine.evaluate(genome, start_index, end_index)
    equity_points = thin(
        [
            (str(evaluation_engine.day(start_index + index)), float(value))
            for index, value in enumerate(life.equity_usd)
        ]
    )
    day = (
        datetime.date.fromisoformat(day_text) if day_text else evaluation_engine.day(end_index - 1)
    )
    day_index = evaluation_engine.index_of(day)
    features = genome.features()
    rows = input_rows(evaluation_engine.store, day_index, evaluation_engine.caps_mw, features)
    decisions = trader_decisions(
        genome, evaluation_engine.store, day_index, day_index + 1, evaluation_engine.caps_mw
    )
    seen_rows = []
    for row in rows:
        location = evaluation_engine.store.locations.index(row["location"])
        hour = int(row["hour"]) - 1
        side = int(decisions.side[0, hour, location])
        if side == 0 and hour not in (0, 12):
            continue
        bid = (
            "–"
            if side == 0
            else f"{'DEC' if side > 0 else 'INC'} "
            f"{decisions.full_size_mw[0, hour, location]:.2f} MW at "
            f"${decisions.limit_usd_per_mwh[0, hour, location]:.2f}"
        )
        seen_rows.append(
            [row["location"], int(row["hour"])]
            + [
                (
                    "–"
                    if row[name] is None
                    else (f"{row[name]:.4g}" if isinstance(row[name], float) else row[name])
                )
                for name in features
            ]
            + [bid]
        )
    chosen = state is not None and any(
        elite.trader_id == trader_id for elite in state["archive"].values()
    )
    current = (
        json.loads((RUNS_DIRECTORY / run_id / "deployable" / "current_bot.json").read_text())
        if (RUNS_DIRECTORY / run_id / "deployable" / "current_bot.json").exists()
        else {}
    )
    is_chosen = (
        current.get("trader_id") == trader_id or current.get("nearest_candidate") == trader_id
    )
    parents = [f"[{parent}](/traders/{run_id}/{parent})" for parent in record.parent_ids] or [
        "none (founder or random)"
    ]
    children = [
        f"[{child}](/traders/{run_id}/{child})" for child in store.children(trader_id)[:40]
    ] or ["none yet"]
    forms = [
        {
            "label": "What did it see? (pick a day)",
            "url": f"/traders/{run_id}/{trader_id}",
            "method": "get",
            "fields": [
                {"name": "day", "label": "Operating day", "type": "date", "value": day.isoformat()}
            ],
        },
        {
            "label": "Refine (new run seeded with this trader)",
            "url": f"/api/refine/{run_id}/{trader_id}",
            "fields": [],
            "confirm": None,
        },
        {
            "label": "Write its report card",
            "url": f"/api/report/{run_id}/{trader_id}",
            "fields": [],
            "confirm": None,
        },
    ]
    if is_chosen:
        forms.append(
            {
                "label": "Final test (sealed 12 months, once per run)",
                "url": f"/api/final-test/{run_id}/{trader_id}",
                "fields": [
                    {
                        "name": "confirmation",
                        "label": f"Type {run_id} to spend this run's sealed test",
                        "type": "text",
                        "value": "",
                    }
                ],
                "confirm": "The sealed year can be used once per run and every opening is logged.",
            }
        )
    report_path = RUNS_DIRECTORY / run_id / f"report_{trader_id}.html"
    links = [
        f"[Download code](/download/trader/{run_id}/{trader_id}.py)",
        f"[Download genome](/download/genome/{run_id}/{trader_id}.json)",
    ]
    if report_path.exists():
        links.append(f"[Report card](/report/{run_id}/{trader_id})")
    links.append(
        "Forward test (2026-09-22 on): needs forward data in data/inbox/ (paper trading, M9)."
    )
    return {
        "title": f"{record.name} ({trader_id})",
        "description": (
            f"Run {run_id}, born at evaluation {record.birth:,} by {record.origin}; generation "
            f"{record.generation}; {record.offspring} offspring; "
            f"{'in the archive' if chosen else 'not an elite now'}."
        ),
        "sections": [
            section(
                "Rules",
                "Its program in plain English (display names).",
                "list",
                items=describe(genome),
            ),
            section(
                "Life",
                f"Equity on its training window {record.window_first_day} → "
                f"{record.window_last_day}.",
                "metrics",
                items=[
                    ("Fitness", f"{life.fitness:+.3f}", "log growth − risk-free − parsimony"),
                    ("Final equity", money(life.final_equity_usd), ""),
                    ("Worst fall", f"{life.max_drawdown_fraction:.0%}", "from the running peak"),
                    ("Outcome", "alive" if life.is_alive else f"stopped: {life.stop_cause}", ""),
                ],
            ),
            section("Equity", "", "chart", svg=charts.line_chart(equity_points, "equity")),
            section("Actions", "", "actions", forms=forms),
            section("Links", "", "list", items=links),
            section(
                f"What did it see on {day}?",
                "The inputs it read at 10:30 Eastern on the day before, and its bids (full size, "
                "before the position scale). Hours without bids are hidden except hours ending 1 "
                "and 13.",
                "table",
                headers=["Location", "Hour"] + features + ["Bid"],
                rows=seen_rows,
            ),
            section("Parents", "", "list", items=parents),
            section("Children", "", "list", items=children),
            section(
                "View code",
                "Its standalone Python file, generated from its genome.",
                "code",
                text=trader_source_text(run_id, trader_id, is_demo)[1],
                download=f"/download/trader/{run_id}/{trader_id}.py",
            ),
        ],
    }


def evolution_page(run_id=None, is_demo=False):
    """Evolution: progress, the map, operators, lineage, the deployable bot, start/stop."""
    from evobots.qd.archive import DIRECTION_BINS, SELECTIVITY_BINS

    runs = full_runs()
    start_form = {
        "label": "Start a run",
        "url": "/api/search",
        "fields": [
            {
                "name": "evaluations",
                "label": "Traders to evaluate",
                "type": "number",
                "value": 20000,
                "badge": "Your choice",
            },
            {
                "name": "workers",
                "label": "Worker processes",
                "type": "number",
                "value": 2,
                "badge": "Your choice",
            },
            {
                "name": "seed",
                "label": "Random seed",
                "type": "number",
                "value": 1,
                "badge": "Your choice",
            },
            {
                "name": "stage",
                "label": "Locations",
                "type": "select",
                "options": STAGES,
                "value": "A",
                "badge": "Your choice",
            },
            {
                "name": "no_founders",
                "label": "No founders (control run)",
                "type": "checkbox",
                "value": "",
            },
        ],
        "confirm": None,
    }
    if run_id is None and runs:
        run_id = runs[0]["run_id"]
    sections = [
        section(
            "New run",
            "Runs in a worker process; checkpoints every 10 minutes; the page stays responsive.",
            "actions",
            forms=[start_form],
        )
    ]
    if run_id is None:
        return {"title": "Evolution", "description": "No run yet.", "sections": sections}
    status = next((status for status in runs if status["run_id"] == run_id), None)
    state = read_checkpoint(run_id)
    if status is None or state is None:
        sections.append(
            section(
                run_id,
                "No checkpoint yet: the run is starting.",
                "text",
                paragraphs=[str(job_status(run_id))],
            )
        )
        return {"title": f"Evolution: {run_id}", "description": "", "sections": sections}
    cells = {
        cell: (
            elite.evaluation.fitness,
            f"{elite.trader_id} {elite.record.name}: F {elite.evaluation.fitness:+.3f}, growth "
            f"{elite.evaluation.log_growth:+.3f}",
        )
        for cell, elite in state["archive"].items()
    }
    by_cell = {cell: elite.trader_id for cell, elite in state["archive"].items()}
    current = status["current"] or {}
    decision = current.get("decision", "–")
    detail = (
        current.get("trader_id")
        or f"nearest candidate {current.get('nearest_candidate')}: "
        f"{' — '.join(current.get('failed_gate') or [])}"
    )
    operator_rows = [
        [name, successes, tries, f"{successes / tries:.0%}" if tries else "–"]
        for name, (successes, tries) in state["bandit"].success_rates().items()
    ]
    stop_forms = [
        {
            "label": "Stop after the current batch",
            "url": f"/api/stop/{run_id}",
            "fields": [],
            "confirm": None,
        },
        {"label": "Resume", "url": f"/api/resume/{run_id}", "fields": [], "confirm": None},
    ]
    top = sorted(state["archive"].values(), key=lambda elite: -elite.evaluation.fitness)[:15]
    elite_rows = [
        [
            elite.trader_id,
            elite.record.name,
            elite.record.origin,
            f"{elite.evaluation.fitness:+.3f}",
            "" if elite.forward is None else f"{elite.forward.log_growth:+.3f}",
            (
                "passes"
                if elite.passes_quick_gates()
                else (elite.first_failed_gate() or ("not checked",))[0]
            ),
        ]
        for elite in top
    ]
    return {
        "title": f"Evolution: {run_id}",
        "description": "MAP-Elites over traders (docs/qd_explained.md).",
        "sections": sections
        + [
            section(
                "Progress",
                "Counted in traders scored; two counters stand in for generations.",
                "metrics",
                items=[
                    ("Traders", f"{status['evaluations_done']:,} / {status['budget']:,}", ""),
                    ("Batches done", f"{status['batches_done']:,}", ""),
                    (
                        "Window",
                        f"{status['window_index'] + 1} of {status['windows']}",
                        "5 years, stepped by 1",
                    ),
                    ("Lineage depth", str(status["deepest_lineage"]), "longest chain of ancestors"),
                    (
                        "Elites",
                        str(status["elites"]),
                        f"of {DIRECTION_BINS * SELECTIVITY_BINS} cells",
                    ),
                ],
            ),
            section(
                "Deployable decision",
                "From the quick gates at the last checkpoint (§11.4).",
                "list",
                items=[f"{decision}: {detail}"],
            ),
            section(
                "Map of surviving trader kinds",
                "How to read this: left = mostly INC, right = mostly DEC; bottom = bids rarely, "
                "top = bids almost every location-hour. Darker = fitter on the current window; "
                "white = no survivor of that kind yet. Click a cell to open its trader.",
                "chart",
                svg=charts.grid_map(
                    cells,
                    DIRECTION_BINS,
                    SELECTIVITY_BINS,
                    link=lambda column, row: f"/traders/{run_id}/{by_cell[(column, row)]}",
                ),
            ),
            section(
                "Top elites",
                "By fitness on the current window; walk-forward is the next unseen year.",
                "table",
                headers=["Trader", "Name", "Origin", "Fitness", "Next year", "Quick gates"],
                rows=elite_rows,
                links={
                    index: f"/traders/{run_id}/{elite.trader_id}" for index, elite in enumerate(top)
                },
            ),
            section(
                "Operators",
                "Children that entered or improved the archive, per operator (the bandit's "
                "evidence).",
                "table",
                headers=["Operator", "Successes", "Tries", "Rate"],
                rows=operator_rows,
            ),
            section("Run control", "", "actions", forms=stop_forms),
        ],
    }


def report_page(run_id, trader_id):
    """Report card: the HTML written by `evobots report`."""
    path = RUNS_DIRECTORY / run_id / f"report_{trader_id}.json"
    if not path.exists():
        return {
            "title": "Report card",
            "description": "Not written yet.",
            "sections": [
                section(
                    "Write it",
                    "Takes about a minute.",
                    "actions",
                    forms=[
                        {
                            "label": "Write the report card",
                            "url": f"/api/report/{run_id}/{trader_id}",
                            "fields": [],
                            "confirm": None,
                        }
                    ],
                )
            ],
        }
    card = json.loads(path.read_text(encoding="utf-8"))
    gate_rows = [[name, entry["status"], entry["detail"]] for name, entry in card["gates"].items()]
    return {
        "title": f"Report card: {card['identity']['name']} ({trader_id})",
        "description": card["what_happened"],
        "sections": [
            section(
                "Gates",
                "Each test before a trader counts as deployable (§12.2).",
                "table",
                headers=["Gate", "Result", "Detail"],
                rows=gate_rows,
            ),
            section(
                "Equity",
                "Whole evolution period.",
                "chart",
                svg=charts.line_chart(card["charts"]["equity"], "equity"),
            ),
            section(
                "Rolling next years",
                card["rolling_note"],
                "table",
                headers=["Year", "Log growth", "Drawdown"],
                rows=[
                    [
                        row["year"],
                        f"{row['log_growth']:+.3f}",
                        f"{row['max_drawdown_fraction']:.0%}",
                    ]
                    for row in card["rolling_next_years"]
                ],
            ),
            section(
                "Shock periods",
                "",
                "table",
                headers=["Event", "Days", "Return"],
                rows=[
                    [
                        row["event"],
                        f"{row['first_day']} → {row['last_day']}",
                        f"{row['return_fraction']:+.1%}"
                        if row.get("return_fraction") is not None
                        else "not covered",
                    ]
                    for row in card["shock_periods"]
                ],
            ),
            section(
                "Hindsight check",
                "Re-scored with EPU and gas features missing.",
                "metrics",
                items=[
                    ("With", f"{card['hindsight_check']['log_growth_with']:+.3f}", ""),
                    ("Without", f"{card['hindsight_check']['log_growth_without']:+.3f}", ""),
                    (
                        "Suspect",
                        "yes" if card["hindsight_check"]["is_hindsight_suspect"] else "no",
                        "",
                    ),
                ],
            ),
            section("Caveats", "", "list", items=card["caveats"] + [card["honest_expectation"]]),
            section(
                "Export",
                "",
                "list",
                items=[f"[Download as one HTML file](/download/report/{run_id}/{trader_id}.html)"],
            ),
        ],
    }


def best_page():
    """The Do nothing page when no trader passes the gates."""
    runs = full_runs()
    if not runs:
        return {"title": "Best bot", "description": "No run yet.", "sections": []}
    current = runs[0]["current"] or {}
    return {
        "title": "Do nothing: no trader passes the gates",
        "description": (
            f"Run {runs[0]['run_id']}. The nearest candidate is "
            f"{current.get('nearest_candidate')}; it failed "
            f"{' — '.join(current.get('failed_gate') or [])}."
        ),
        "sections": [
            section(
                "Nearest candidate",
                "",
                "list",
                items=[
                    f"[{current.get('nearest_candidate')}](/traders/{runs[0]['run_id']}/{current.get('nearest_candidate')})"
                ],
            )
        ],
    }


def career_page():
    """Career: layers, presets, the quit-hazard fit, ARL table, survival curves."""
    from evobots.career.model import PRESETS
    from evobots.career.sequential import average_run_length_table
    from evobots.career.survival import kaplan_meier

    preset_rows = [
        [
            name,
            preset.floor_usd(1_500_000) and money(preset.floor_usd(1_500_000)) or "–",
            "–"
            if preset.drawdown_limit_fraction is None
            else f"{preset.drawdown_limit_fraction:.0%}",
            "on" if preset.is_edge_check_on else "off",
            "–"
            if preset.investor_withdrawal_hazard_per_month is None
            else f"{preset.investor_withdrawal_hazard_per_month:.2%}/month",
        ]
        for name, preset in PRESETS.items()
    ]
    sections = [
        section(
            "Presets",
            "L0 (out of money) is always on; every other layer is optional (§10.1).",
            "table",
            headers=["Preset", "Floor at $1.5M", "Loss limit", "Edge check", "Withdrawals"],
            rows=preset_rows,
        ),
        section(
            "CUSUM thresholds",
            "h for one false retirement per 10 years while the edge lasts, and the delay once it "
            "is gone (Siegmund).",
            "table",
            headers=["Edge (σ/month)", "k", "h", "Delay (months)"],
            rows=[
                [f"{edge:g}", f"{reference:g}", f"{threshold:.2f}", f"{delay:.1f}"]
                for edge, reference, threshold, delay in average_run_length_table(
                    [0.25, 0.5, 1.0], [0.25, 0.5], 120
                )
            ],
        ),
    ]
    fit_path = DOCS_DIRECTORY / "data" / "quit_hazard_fit.json"
    if fit_path.exists():
        fit = json.loads(fit_path.read_text(encoding="utf-8"))
        sections.append(
            section(
                "Quit hazard (L3) fit",
                f"{fit['losing_traders_used']} losing random traders, {fit['window'][0]} → "
                f"{fit['window'][1]}; targets from {fit['source_of_targets']}.",
                "table",
                headers=["Months", "Fitted survival", "Target"],
                rows=[
                    [
                        months,
                        f"{fit['fitted_survival'][months]:.1%}",
                        f"{fit['target_survival'][months]:.0%}",
                    ]
                    for months in fit["fitted_survival"]
                ],
            )
        )
    runs = full_runs()
    if runs:
        store = lineage_store(runs[0]["run_id"])
        rows = store.connection.execute(
            "SELECT origin, window_first_day, death_day FROM traders WHERE is_alive IS NOT NULL"
        ).fetchall()
        groups = {}
        for origin, first, death in rows:
            key = (
                "founder"
                if origin.startswith("founder")
                else ("random" if origin == "random" else "bred")
            )
            duration = (
                (datetime.date.fromisoformat(death) - datetime.date.fromisoformat(first)).days
                if death
                else 5 * 365
            )
            groups.setdefault(key, ([], []))
            groups[key][0].append(duration)
            groups[key][1].append(1 if death else 0)
        kaplan_meier_rows = []
        for key, (durations, events) in groups.items():
            times, survival, _ = kaplan_meier(durations, events)
            kaplan_meier_rows.append(
                [
                    key,
                    len(durations),
                    sum(events),
                    f"{survival[-1]:.1%}" if len(survival) else "100%",
                ]
            )
        sections.append(
            section(
                "Careers in the newest run",
                "Kaplan–Meier survival through each trader's 5-year window, by origin (deaths = "
                "out of money).",
                "table",
                headers=["Origin", "Traders", "Deaths", "Survival at the end"],
                rows=kaplan_meier_rows,
            )
        )
    return {
        "title": "Career",
        "description": "When a trader stops, and how fitness is scored (docs/maths.md §5).",
        "sections": sections,
    }


def orfe_page(section_name):
    """The ORFE pages: Scenarios, Optimizer, Portfolio, Battery, Risk, Leaderboard."""
    titles = {
        "scenarios": (
            "Scenarios",
            "O1: generators of tomorrow's spreads, validated against what happened.",
        ),
        "risk": ("Risk", "O5: estimators of the 1-in-100-day loss and their backtests."),
        "battery": (
            "Battery",
            "O4: a 5 MW / 20 MWh battery at ILLINOIS.HUB; a study, not a deployable strategy.",
        ),
        "leaderboard": ("Methods leaderboard", "Every strategy class under one protocol (§20.11)."),
        "portfolio": ("Portfolio", "O3: portfolios of the run's elites, walk-forward."),
        "impact": ("Price impact", "O9: do virtual bids move prices?"),
        "search": ("Search as OR", "O8: MAP-Elites vs NSGA-II, successive halving, OCBA."),
    }
    title, description = titles[section_name]
    path = ORFE_DIRECTORY / f"{section_name}.json"
    if not path.exists():
        return {
            "title": title,
            "description": description,
            "sections": [
                section(
                    "Not computed yet",
                    "Run `uv run python tools/build_orfe_results.py --sections "
                    + section_name
                    + "` (needs the MISO data).",
                    "text",
                    paragraphs=[],
                )
            ],
        }
    data = json.loads(path.read_text(encoding="utf-8"))
    sections = []
    if section_name == "scenarios":
        table = data["table"]
        keys = [
            "crps",
            "pinball",
            "mean",
            "standard_deviation",
            "p1",
            "p99",
            "excess_kurtosis",
            "cross_hub_correlation",
            "spike_day_share",
        ]
        sections.append(
            section(
                "Validation",
                f"{data['test_days']} test days, {data['first_test_day']} → "
                f"{data['last_test_day']}; lower CRPS and pinball are better; the other columns "
                "compare simulated with real spreads.",
                "table",
                headers=["Generator"] + keys,
                rows=[
                    [generator]
                    + [("" if key not in values else f"{values[key]:.3g}") for key in keys]
                    for generator, values in table.items()
                ],
            )
        )
    elif section_name == "risk":
        sections.append(
            section(
                "Backtests",
                "Breach rate (target 1 %) and p-values: Kupiec (rate), Christoffersen "
                "(independence, coverage), Acerbi–Székely (expected shortfall). Small p-values "
                "reject the estimator. Z₂ > 0 means the tail beyond VaR was worse than forecast; "
                "its p-value is one-sided (small = the tail is under-forecast).",
                "table",
                headers=[
                    "Estimator",
                    "Period",
                    "Days",
                    "Breaches",
                    "Kupiec",
                    "Independence",
                    "Coverage",
                    "Z₂",
                    "ES test",
                ],
                rows=[
                    [
                        row["estimator"],
                        row["period"],
                        row["days"],
                        f"{row['breach_rate']:.2%}",
                        f"{row['kupiec']:.3f}",
                        f"{row['christoffersen_independence']:.3f}",
                        f"{row['christoffersen_coverage']:.3f}",
                        f"{row['acerbi_szekely_statistic']:+.2f}",
                        f"{row['acerbi_szekely_significance']:.3f}",
                    ]
                    for row in data["rows"]
                ],
            )
        )
    elif section_name == "battery":
        sections.append(
            section(
                "Share of the perfect-foresight bound",
                f"{data['battery']['days']:,} days; revenue includes end-of-day energy at the "
                "day's mean price.",
                "chart",
                svg=charts.bar_chart(
                    [(policy, value) for policy, value in data["bound_ratio"].items()],
                    "bound ratio",
                    unit="%",
                ),
            )
        )
        sections.append(
            section(
                "Revenue by year",
                "USD.",
                "table",
                headers=["Year"] + list(data["total_usd"]),
                rows=[
                    [year] + [f"{values[policy]:,.0f}" for policy in data["total_usd"]]
                    for year, values in data["revenue_by_year_usd"].items()
                ],
            )
        )
        sections.append(
            section(
                "Sensitivity",
                "Perfect-foresight mean daily revenue by efficiency and wear cost.",
                "table",
                headers=["Parameters", "USD/day"],
                rows=[
                    [key, f"{value:,.0f}"]
                    for key, value in data["perfect_foresight_daily_mean_by_parameters_usd"].items()
                ],
            )
        )
    elif section_name == "leaderboard":
        rows = [
            [
                row["strategy"],
                row["class"],
                row["trials"],
                f"{row['log_growth']:+.3f}",
                f"{row['log_growth_doubled_costs']:+.3f}",
                f"{row['annual_sharpe']:.2f}",
                f"{row['deflated_sharpe']:.2f}",
                f"{row['max_drawdown_fraction']:.0%}",
                "yes" if row["in_model_confidence_set"] else "",
            ]
            for row in data["rows"]
        ]
        sections.append(
            section(
                "Leaderboard",
                f"{data['period'][0]} → {data['period'][1]}; the model confidence set holds the "
                "strategies not significantly worse than the best (90 %).",
                "table",
                headers=[
                    "Strategy",
                    "Class",
                    "Trials",
                    "Log growth",
                    "Doubled costs",
                    "Sharpe",
                    "Deflated Sharpe",
                    "Drawdown",
                    "In the MCS",
                ],
                rows=rows,
            )
        )
    elif section_name == "portfolio":
        sections.append(
            section(
                "Walk-forward",
                data["note"],
                "table",
                headers=["Model", "Log growth", "Sharpe", "Worst day", "Holdings"],
                rows=[
                    [
                        model,
                        f"{values['out_of_sample_log_growth']:+.3f}",
                        f"{values['annual_sharpe']:.2f}",
                        f"{values['worst_day_fraction']:.2%}",
                        f"{values['average_holdings']:.1f}",
                    ]
                    for model, values in data["walk_forward"].items()
                ],
            )
        )
    elif section_name == "impact":
        sections.append(
            section(
                "Estimate",
                data["sample"],
                "metrics",
                items=[
                    (
                        "β ($/MWh per MW)",
                        f"{data['coefficient']:.5f}",
                        f"day-clustered s.e. {data['clustered_standard_error']:.5f}",
                    ),
                    (
                        "90 % interval",
                        f"{data['bootstrap_interval_90'][0]:.5f} → "
                        f"{data['bootstrap_interval_90'][1]:.5f}",
                        "bootstrap over days",
                    ),
                    (
                        "Our 5 MW",
                        f"${data['implied_spread_change_for_5_mw_usd_per_mwh']:.4f}/MWh",
                        "implied spread change",
                    ),
                    ("Observations", f"{data['observations']:,}", f"{data['days']} days"),
                ],
            )
        )
        sections.append(section("Caveats", "", "list", items=data["caveats"]))
    elif section_name == "search":
        sections.append(
            section(
                "Equal budget",
                f"{data['budget_each']:,} evaluations each, window {data['window'][0]} → "
                f"{data['window'][1]}.",
                "table",
                headers=["Measure", "MAP-Elites", "NSGA-II"],
                rows=[
                    [
                        "Hypervolume (growth, −drawdown, −CVaR)",
                        f"{data['hypervolume']['map_elites']:.4f}",
                        f"{data['hypervolume']['nsga2']:.4f}",
                    ],
                    ["Front size", data["front_size"]["map_elites"], data["front_size"]["nsga2"]],
                    [
                        "Best next-year fitness",
                        f"{data['best_next_year_fitness']['map_elites']:+.3f}",
                        f"{data['best_next_year_fitness']['nsga2']:+.3f}",
                    ],
                ],
            )
        )
        halving = data["successive_halving"]
        sections.append(
            section(
                "Successive halving",
                "Racing 64 random traders through 1, 2.5 and 5 years.",
                "metrics",
                items=[
                    (
                        "Cost",
                        f"{halving['cost_trader_years']:.0f} trader-years",
                        f"vs {halving['full_cost_trader_years']} scoring all fully",
                    ),
                    (
                        "Survivors' full-scoring ranks",
                        ", ".join(map(str, halving["survivor_full_rank"])),
                        "0 = best",
                    ),
                ],
            )
        )
    sections.append(
        section(
            "Computed",
            f"{data.get('computed_on')} in {data.get('seconds', 0):.0f} s by "
            "tools/build_orfe_results.py.",
            "text",
            paragraphs=[],
        )
    )
    return {"title": title, "description": description, "sections": sections}


def credit_story(data):
    """The "what happened" paragraph of the Credit lab, written from its numbers."""
    rules = {row["name"]: row for row in data["rules"]}
    current = next(row for row in data["rules"] if row["is_current"])
    shell = current["unsecured"]["0"]
    storms = [
        f"{values['breach_rate']:.0%} in {label}"
        for label, values in current["periods"].items()
        if label.startswith("Winter Storm") and values["blocks"]
    ]
    passing = [
        row
        for row in data["rules"]
        if row["coverage_level"] is None
        and row["exposure_window_days"] == current["exposure_window_days"]
        and row["breach_rate"] <= 0.01
    ]
    lowest = min(passing, key=lambda row: row["floor_usd_per_mwh"]) if passing else None
    covered_by_net_worth = all(row["unsecured"]["1000000"]["events"] == 0 for row in data["rules"])
    sentences = [
        f"Under today's rule (${current['floor_usd_per_mwh']:.0f}/MWh × "
        f"{current['exposure_window_days']} days), a trader's losses exceeded its collateral in "
        f"{current['breach_rate']:.1%} of {current['trader_blocks']:,} trader-blocks from "
        f"{data['study']['first_day']} to {data['study']['last_day']}, against the "
        f"clearing-house standard of 1 %. {current['share_failing_standard']:.0%} of the "
        f"{current['tested_traders']} traders with enough history fail Kupiec's test of it.",
    ]
    if storms:
        sentences.append(
            "The shortfalls come together: trader-blocks breached " + " and ".join(storms) + "."
        )
    if shell["worst_usd"]:
        sentences.append(
            f"If every trader were a shell posting only the required collateral, "
            f"${shell['usd_per_year']:,.0f} a year would fall on the other members; the worst "
            f"block left ${shell['worst_usd']:,.0f} unsecured ({shell['worst_trader']}, "
            f"{shell['worst_day']})."
        )
    if covered_by_net_worth:
        sentences.append(
            "The $1M net-worth route of MISO's minimum capitalisation would have covered every "
            "shortfall at hub scale, under every rule."
        )
    if lowest is not None:
        sentences.append(
            f"The lowest floor tested that meets the standard on the pooled rate is "
            f"${lowest['floor_usd_per_mwh']:.0f} ({lowest['breach_rate']:.2%} breaches)."
        )
    risk = rules.get("Risk-based 99 %")
    if risk is not None:
        sentences.append(
            f"A risk-based MPD at the 99th percentile breaches {risk['breach_rate']:.2%} of "
            "blocks but can multiply collateral "
            f"{risk['mpd_usd_per_mwh']['largest_30_day_rise']:.0f}-fold within a month, usually "
            "after a loss."
        )
    return " ".join(sentences)


CROWDING_LABELS = {
    "diverse": "Diverse (the MAP-Elites archive)",
    "profit-ranked": "Profit-ranked (best backtests)",
    "selected random": "Selected random (best backtests, no shared ancestors)",
    "random": "Random",
}


def crowding_story(data):
    """The "what happened" paragraph of the Crowding page, written from its numbers."""
    test = {name: values["test"] for name, values in data["measures"].items()}
    ranked, diverse, randoms = test["profit-ranked"], test["diverse"], test["random"]
    difference = data["contrasts"]["profit-ranked minus diverse"]["mean_pairwise_correlation"]
    selected = test["selected random"]
    sentences = [
        f"From one search that saw data only to {data['selection_data_end']}, the "
        f"{data['population_sizes']['profit-ranked']} traders with the best backtests and the "
        f"{data['population_sizes']['diverse']} traders of the diverse archive were traded "
        f"through {data['test_period'][0]} → {data['test_period'][1]}, which none of them saw.",
        f"Their daily P&L correlated {ranked['mean_pairwise_correlation']:+.2f} on average "
        f"among the profit-ranked traders, {diverse['mean_pairwise_correlation']:+.2f} in the "
        f"archive and {randoms['mean_pairwise_correlation']:+.2f} among random traders.",
        f"They behaved like {ranked['effective_strategies']:.1f} independent strategies "
        f"({ranked['effective_strategy_share']:.0%} of the active traders) against "
        f"{diverse['effective_strategies']:.1f} ({diverse['effective_strategy_share']:.0%}) in "
        "the archive.",
        f"On the worst day ({ranked['co_crash_day']}), {ranked['co_crash_share']:.0%} of the "
        "profit-ranked traders had one of their own worst 1 % of days at once; independence "
        "would give about 1 %.",
        f"The best backtests among independently generated random traders, which share no "
        f"ancestors, correlated {selected['mean_pairwise_correlation']:+.2f} and herded "
        f"{selected['herding']:.2f} (random traders: {randoms['herding']:.2f}), so selection on "
        "the same history is enough to crowd.",
    ]
    if difference["low"] > 0:
        sentences.append(
            f"The profit-ranked traders are more correlated than the archive: the difference, "
            f"{difference['difference']:+.3f}, has a 90 % interval of "
            f"[{difference['low']:+.3f}, {difference['high']:+.3f}]."
        )
    elif difference["high"] < 0:
        sentences.append(
            f"The profit-ranked traders are less correlated than the archive: the difference, "
            f"{difference['difference']:+.3f}, has a 90 % interval of "
            f"[{difference['low']:+.3f}, {difference['high']:+.3f}]."
        )
    else:
        sentences.append(
            f"The difference in correlation from the archive, {difference['difference']:+.3f}, "
            f"is not distinguishable from zero (90 % interval [{difference['low']:+.3f}, "
            f"{difference['high']:+.3f}])."
        )
    return " ".join(sentences)


def crowding_page(title, description, data):
    """The Crowding page (P8)."""
    headers = [
        "Population",
        "Period",
        "Active traders",
        "P&L correlation",
        "Independent strategies",
        "Herding",
        "Worst co-crash",
        "Worst co-breach",
        "Tail concentration",
    ]
    rows = []
    for period, label in (("test", "test (unseen)"), ("selection", "selection window")):
        for population in POPULATION_ORDER:
            values = data["measures"][population][period]
            rows.append(
                [
                    CROWDING_LABELS[population],
                    label,
                    f"{values['active_traders']} of {values['traders']}",
                    f"{values['mean_pairwise_correlation']:+.3f}",
                    f"{values['effective_strategies']:.1f} "
                    f"({values['effective_strategy_share']:.0%})",
                    f"{values['herding']:.2f}",
                    f"{values['co_crash_share']:.0%} ({values['co_crash_day']})",
                    f"{values['co_breach_share']:.0%} ({values['co_breach_day']})",
                    f"{values['tail_concentration']:.2f}",
                ]
            )
    event_rows = []
    for event in data["events"]["profit-ranked"]:
        event_rows.append(
            [event]
            + [
                f"{data['events'][population][event]['share_of_traders_losing']:.0%}"
                for population in POPULATION_ORDER
            ]
        )
    sections = [
        section("What happened", data["question"], "text", paragraphs=[crowding_story(data)]),
        section(
            "Crowding by population",
            "P&L correlation: mean over pairs. Independent strategies: the participation ratio "
            "of the correlation matrix (share of active traders). Herding: |#net long − #net "
            "short| ÷ #with a position, averaged over days. Co-crash: the largest share of "
            "traders in their own worst 1 % of days on one day. Co-breach: the largest share "
            "breaching MISO's $12 × 2-day collateral in one block. Tail concentration: the "
            "population's worst day ÷ the sum of each trader's worst day.",
            "table",
            headers=headers,
            rows=rows,
        ),
        section(
            "Differences (test period)",
            "Profit-ranked minus diverse: does keeping diversity help? Selected random minus "
            "random: does selection on the same history alone crowd? With a 90 % "
            "stationary-bootstrap interval over days; an interval that excludes 0 is a "
            "difference the data can tell apart.",
            "table",
            headers=["Contrast", "Measure", "Difference", "90 % interval", "Mean block, days"],
            rows=[
                [
                    contrast,
                    name.replace("_", " "),
                    f"{values['difference']:+.3f}",
                    f"[{values['low']:+.3f}, {values['high']:+.3f}]",
                    f"{values['block_days']:.1f}",
                ]
                for contrast, measures in data["contrasts"].items()
                for name, values in measures.items()
            ],
        ),
        section(
            "Shocks in the test period",
            "Share of each population that lost money over the event.",
            "table",
            headers=["Event"] + [CROWDING_LABELS[name] for name in POPULATION_ORDER],
            rows=event_rows,
        ),
        section(
            "How to read it",
            " ".join(data["anchors"]),
            "list",
            items=data["assumptions"]
            + [
                f"Run {data['run_id']} ({data['evaluations']:,} traders scored); selection "
                f"window {data['selection_period'][0]} → {data['selection_period'][1]}; "
                f"{data['profit_ranked_in_archive']} profit-ranked traders are also in the "
                "archive."
            ],
        ),
        section(
            "Computed",
            f"{data.get('computed_on')} from {data['source']} by `evobots policy crowding`. "
            "Method: docs/policy/crowding.md.",
            "text",
            paragraphs=[],
        ),
    ]
    return {"title": title, "description": description, "sections": sections}


POPULATION_ORDER = ("profit-ranked", "selected random", "diverse", "random")


MARGIN_BASE = "Risk-based 99 %, daily (no dampener)"
MARGIN_SLOW = "Ten-year 99 %, reset each May 1"
MARGIN_CHART_RULES = (MARGIN_BASE, "(c) ten-year floor", MARGIN_SLOW, "MISO today")


def margin_story(data):
    """The "what happened" paragraph of the Margin dampeners page, written from its numbers."""
    rules = {row["name"]: row for row in data["rules"]}
    base, slow = rules[MARGIN_BASE], rules[MARGIN_SLOW]
    uri = "Winter Storm Uri"

    def call(name):
        return rules[name]["procyclicality"]["storm_calls"].get(uri, float("nan"))

    def extra_cost(name):
        ratio = (
            rules[name]["collateral_usd_per_mwh_of_limit"] / base["collateral_usd_per_mwh_of_limit"]
        )
        return f"{ratio - 1:+.0%}"

    def cheaper_by(name):
        ratio = (
            rules[name]["collateral_usd_per_mwh_of_limit"] / base["collateral_usd_per_mwh_of_limit"]
        )
        return f"{1 - ratio:.0%}"

    risk_based = [row for row in data["rules"] if row["coverage_level"] is not None]
    uri_breaches = [row["periods"][uri]["breach_rate"] for row in risk_based]
    base_cycle = base["procyclicality"]
    sentences = [
        f"With a daily risk-based MPD and no dampener, the collateral a trader must post was "
        f"{call(MARGIN_BASE):.1f} times its pre-storm level five days after Winter Storm Uri; "
        f"the largest 30-day call on a full-size trader was "
        f"${base_cycle['largest_30_day_call_usd']:,.0f} ({base_cycle['largest_30_day_call_day']}).",
        f"Of the EU's tools, the ten-year floor cut the call after Uri to "
        f"{call('(c) ten-year floor'):.1f}× for {extra_cost('(c) ten-year floor')} collateral on "
        f"average, and stressed weighting to {call('(b) 25 % stressed weight'):.1f}× for "
        f"{extra_cost('(b) 25 % stressed weight')}.",
        f"The 25 % buffer cut it only to {call('(a) 25 % buffer'):.1f}×, and refilling it added "
        "a second call: its largest 30-day call was "
        f"${rules['(a) 25 % buffer']['procyclicality']['largest_30_day_call_usd']:,.0f}.",
        f"The steadiest rule that still covers 99 % is the same quantile over ten years, reset "
        f"each May 1: {slow['breach_rate']:.2%} breaches, an MPD between "
        f"${slow['mpd_usd_per_mwh']['min']:.0f} and ${slow['mpd_usd_per_mwh']['max']:.0f} in "
        f"twenty years, and {cheaper_by(MARGIN_SLOW)} less collateral than the daily model.",
        f"No risk-based rule stopped Uri: {min(uri_breaches):.0%}–{max(uri_breaches):.0%} of "
        "trader-blocks breached under every one of them.",
    ]
    return " ".join(sentences)


def margin_page(title, description, data):
    """The Margin dampeners page (P9)."""
    rows = []
    for row in data["rules"]:
        cycle = row["procyclicality"]
        rows.append(
            [
                row["name"],
                f"{row['breach_rate']:.2%}",
                f"{row['share_failing_standard']:.0%}",
                f"{row['mpd_usd_per_mwh']['mean']:.1f} ({row['mpd_usd_per_mwh']['min']:.0f}–"
                f"{row['mpd_usd_per_mwh']['max']:.0f})",
                f"{cycle['peak_to_trough']:.1f}",
                f"{cycle['largest_rise']['5']:.1f}×",
                f"{cycle['largest_rise']['30']:.1f}×",
                f"{cycle['storm_calls'].get('Winter Storm Uri', float('nan')):.1f}×",
                f"${cycle['largest_30_day_call_usd']:,.0f}",
                f"{row['unsecured']['0']['usd_per_gwh_submitted']:,.0f}",
                "yes" if row["is_efficient"] else "",
            ]
        )
    rules = {row["name"]: row for row in data["rules"]}
    chart_series = {
        name: [(month, value) for month, value in rules[name]["monthly_peaks"]]
        for name in MARGIN_CHART_RULES[1:]
        if name in rules
    }
    events = list(rules[MARGIN_BASE]["procyclicality"]["storm_calls"])
    sections = [
        section("What happened", data["question"], "text", paragraphs=[margin_story(data)]),
        section(
            "Rules compared",
            "Coverage (breaches of the 2-day collateral; traders failing the 99 % standard), "
            "procyclicality (peak-to-trough; largest 5- and 30-day rise; the MPD five days after "
            "Uri ÷ the day before it; the largest 30-day rise in a full-size trader's "
            "collateral) and harm (unsecured loss per GWh). Efficient: no other rule is better "
            "on breaches, 30-day rise and cost at once.",
            "table",
            headers=[
                "Rule",
                "Breaches",
                "Failing standard",
                "MPD mean (min–max), $/MWh",
                "Peak ÷ trough",
                "5-day rise",
                "30-day rise",
                "After Uri",
                "Largest 30-day call",
                "Unsecured $/GWh",
                "Efficient",
            ],
            rows=rows,
        ),
        section(
            "The MPD over twenty years",
            "Highest MPD each month, $/MWh: black = "
            + MARGIN_CHART_RULES[0]
            + "; greys = "
            + ", ".join(MARGIN_CHART_RULES[1:])
            + ".",
            "chart",
            svg=charts.line_chart(
                rules[MARGIN_BASE]["monthly_peaks"], MARGIN_BASE, unit="$", series=chart_series
            ),
        ),
        section(
            "Calls after each shock",
            "The MPD five days after the shock window ÷ the MPD the day before it began.",
            "table",
            headers=["Rule"] + events,
            rows=[
                [row["name"]]
                + [
                    f"{row['procyclicality']['storm_calls'].get(event, float('nan')):.2f}×"
                    for event in events
                ]
                for row in data["rules"]
            ],
        ),
        section(
            "How to read it",
            " ".join(data["anchors"]),
            "list",
            items=data["assumptions"]
            + [f"Population: {data['population']}; random seed {data['random_seed']}."],
        ),
        section(
            "Computed",
            f"{data.get('computed_on')} from {data['source']} by `evobots policy margin`. "
            "Method: docs/policy/margin_dampeners.md.",
            "text",
            paragraphs=[],
        ),
    ]
    return {"title": title, "description": description, "sections": sections}


COVER_RULE = "MISO today"


def cover_two_story(data):
    """The "what happened" paragraph of the Cover 2 page, written from its numbers."""
    results = data["results"][COVER_RULE]
    ranked, randoms = results["profit-ranked"], results["random"]

    def in_sample_ratio(values):
        return values["sizing"]["cover_all_usd"] / values["sizing"]["cover_2_usd"]

    return " ".join(
        [
            f"A default fund sized to Cover 2 on {data['sizing_period'][0]} → "
            f"{data['sizing_period'][1]} (its worst scenario: the block from "
            f"{ranked['sizing']['cover_2_day']}) held ${ranked['sizing']['cover_2_usd']:,.0f} "
            "for the 80 profit-ranked members.",
            f"In the block from {ranked['test']['worst_day']}, "
            f"{ranked['test']['defaults_in_worst_block']} of them defaulted at once and left "
            f"${ranked['test']['worst_total_usd']:,.0f}: "
            f"{ranked['test']['multiple_of_cover_2']:.0f} times the fund.",
            f"The excess splits into severity (the two largest defaults were "
            f"{ranked['test']['severity']:.1f}× the fund: worse than any historical scenario) and "
            f"breadth (all defaults were {ranked['test']['breadth']:.0f}× the two largest).",
            f"For random members the multiple was {randoms['test']['multiple_of_cover_2']:.0f} "
            f"(severity {randoms['test']['severity']:.1f}, breadth "
            f"{randoms['test']['breadth']:.1f}).",
            f"The crowding showed before the test: in the sizing period the worst simultaneous "
            f"default was already {in_sample_ratio(ranked):.0f}× Cover 2 for the profit-ranked "
            f"members, against {in_sample_ratio(randoms):.0f}× for random ones.",
        ]
    )


def cover_two_page(title, description, data):
    """The Cover 2 page (P10)."""
    rows = []
    for rule, populations in data["results"].items():
        for population in POPULATION_ORDER:
            values = populations[population]
            sizing, test = values["sizing"], values["test"]
            rows.append(
                [
                    rule,
                    CROWDING_LABELS[population],
                    f"${sizing['cover_2_usd']:,.0f} ({sizing['cover_2_day']})",
                    f"{sizing['cover_all_usd'] / sizing['cover_2_usd']:.1f}×",
                    f"${test['worst_total_usd']:,.0f} ({test['worst_day']})",
                    f"{test['defaults_in_worst_block']} of {values['members']}",
                    f"{test['multiple_of_cover_2']:.0f}×",
                    f"{test['severity']:.1f}",
                    f"{test['breadth']:.1f}",
                    f"{test['blocks_over_cover_2']}",
                ]
            )
    events = list(data["results"][COVER_RULE]["profit-ranked"]["events"])
    event_rows = [
        [CROWDING_LABELS[population]]
        + [
            f"${data['results'][COVER_RULE][population]['events'][event]['total_usd']:,.0f} "
            f"({data['results'][COVER_RULE][population]['events'][event]['most_defaults_in_one_block']})"
            if event in data["results"][COVER_RULE][population]["events"]
            else ""
            for event in events
        ]
        for population in POPULATION_ORDER
    ]
    sections = [
        section("What happened", data["question"], "text", paragraphs=[cover_two_story(data)]),
        section(
            "Funds sized in advance against what happened",
            "Cover 2: the largest sum of two members' losses beyond collateral in one historical "
            "2-day block of the sizing period. Cover-all ÷ Cover 2: the largest total over all "
            "members in one sizing block, against Cover 2: a crowding warning visible before the "
            "test. Worst realised: the "
            "largest total of all defaults in one block of the unseen test period. Severity: its "
            "two largest ÷ Cover 2. Breadth: its total ÷ its two largest.",
            "table",
            headers=[
                "Collateral rule",
                "Members",
                "Cover 2 fund (scenario)",
                "Cover-all ÷ Cover 2 (sizing)",
                "Worst realised (block)",
                "Defaults",
                "× Cover 2",
                "Severity",
                "Breadth",
                "Blocks over the fund",
            ],
            rows=rows,
        ),
        section(
            "Shocks in the test period (today's rule)",
            "Total of all defaults beyond collateral over the event, and the most members "
            "defaulting in one block.",
            "table",
            headers=["Members"] + events,
            rows=event_rows,
        ),
        section(
            "How to read it",
            " ".join(data["anchors"]),
            "list",
            items=data["assumptions"]
            + [
                f"Run {data['run_id']} ({data['evaluations']:,} traders scored); sizing "
                f"{data['sizing_period'][0]} → {data['sizing_period'][1]}; test "
                f"{data['test_period'][0]} → {data['test_period'][1]}."
            ],
        ),
        section(
            "Computed",
            f"{data.get('computed_on')} from {data['source']} by `evobots policy cover2`. "
            "Method: docs/policy/cover_two.md.",
            "text",
            paragraphs=[],
        ),
    ]
    return {"title": title, "description": description, "sections": sections}


def signed_usd(value):
    """+$1.23 or −$1.23."""
    return f"{'+' if value >= 0 else '−'}${abs(value):.2f}"


def arbitrage_story(data):
    """The "what happened" paragraph of the P1 page, written from its numbers."""
    residual = {row["name"]: row for row in data["event_study"]["residual"]}
    names = [regime["name"] for regime in data["regimes"]]
    premium = data["event_study"]["outcomes"]["premium"]
    blocks = data["search"]["blocks"]
    passing = [block["name"] for block in blocks if block["best"]["deflated_sharpe"] >= 0.95]
    unseen = {block["name"]: block["top"]["mean_unseen_pnl_per_mwh"] for block in blocks}
    high = data["counterfactual"].get("High RSG", {})
    high_rule = names[1]
    later = [name for name in data["counterfactual"] if name.startswith("Reformed")]
    return " ".join(
        [
            "A constant virtual-supply (INC) position kept, after the estimated fees, "
            + ", ".join(
                f"{signed_usd(residual[name]['inc_after_fees_usd_per_mwh'])}/MWh under {name}"
                for name in names
                if name in residual
            )
            + ".",
            f"The break test on the weekly hub premium chose {premium['raw']['chosen_bic']} "
            "break(s) by BIC"
            + (
                f" ({', '.join(premium['raw']['dates_bic'])})"
                if premium["raw"]["dates_bic"]
                else ""
            )
            + ": at the hubs the premium did not shift detectably at the rule dates.",
            f"Searches of {data['search']['evaluations_per_block']:,} traders confined to blocks "
            f"of {data['search']['block_days']} days found "
            + (
                f"a deflated Sharpe ratio of at least 0.95 only in {', '.join(passing)}"
                if passing
                else "no elite with a deflated Sharpe ratio of 0.95 in any regime"
            )
            + ".",
            "In each block's unseen last year, the top elites earned "
            + ", ".join(f"{signed_usd(value)}/MWh ({name})" for name, value in unseen.items())
            + ".",
            (
                f"Re-scored under the high-RSG rates, the top elites of the {len(later)} reformed "
                "blocks would have earned "
                + ", ".join(
                    signed_usd(data["counterfactual"][name][high_rule]["mean_pnl_per_mwh"])
                    for name in later
                )
                + f" per MWh; the high-RSG elites, under the reformed rates, "
                f"{signed_usd(high[names[2]]['mean_pnl_per_mwh'])} instead of "
                f"{signed_usd(high[high_rule]['mean_pnl_per_mwh'])}."
            )
            if high and later
            else "",
        ]
    ).strip()


def arbitrage_page(title, description, data):
    """The limits-to-arbitrage page (P1)."""
    events = data["event_study"]
    regression_rows = []
    for outcome, label in (("premium", "DA − RT premium"), ("absolute_spread", "|DA − RT|")):
        for row in events["outcomes"][outcome]["regression"]["regimes"]:
            regression_rows.append(
                [
                    label,
                    row["name"],
                    f"{row['weeks']}",
                    f"{row['raw_mean']:+.2f}",
                    f"{row['adjusted']:+.2f} ± {row['se']:.2f}",
                ]
            )
    break_rows = []
    for outcome, label in (("premium", "DA − RT premium"), ("absolute_spread", "|DA − RT|")):
        for version in ("raw", "winsorised"):
            values = events["outcomes"][outcome][version]
            nearest = "; ".join(
                f"{name}: {row['days']:+d} days" if row["days"] is not None else f"{name}: none"
                for name, row in values["rule_dates"].items()
            )
            break_rows.append(
                [
                    f"{label} ({version})",
                    f"{values['chosen_bic']}: {', '.join(values['dates_bic']) or '–'}",
                    f"{values['chosen_lwz']}: {', '.join(values['dates_lwz']) or '–'}",
                    nearest,
                ]
            )
    residual_rows = [
        [
            row["name"],
            f"{row['first_day']} → {row['last_day']}",
            f"{row['premium_usd_per_mwh']:+.2f}",
            f"{row['absolute_premium_usd_per_mwh']:.2f}",
            f"{row['ddc_usd_per_mwh']:.2f}",
            f"{row['inc_after_fees_usd_per_mwh']:+.2f}",
            f"{row['dec_after_fees_usd_per_mwh']:+.2f}",
        ]
        for row in events["residual"]
    ]
    search_rows = [
        [
            block["name"],
            f"{block['first_day']} → {block['unseen_year'][1]}",
            f"{block['best']['annual_sharpe']:.2f}",
            f"{block['best']['deflated_sharpe']:.2f}",
            "–" if block["pbo"] is None else f"{block['pbo']:.2f}",
            f"{block['top']['share_net_inc']:.0%}",
            f"{block['top']['mean_training_pnl_per_mwh']:+.2f}",
            f"{block['top']['mean_unseen_pnl_per_mwh']:+.2f}",
            f"{block['top']['share_unseen_positive']:.0%}",
        ]
        for block in data["search"]["blocks"]
    ]
    rules = list(next(iter(data["counterfactual"].values())))
    counterfactual_rows = [
        [name]
        + [
            f"{values[rule]['mean_pnl_per_mwh']:+.2f}"
            + (" (own)" if values[rule]["is_own_rule"] else "")
            for rule in rules
        ]
        for name, values in data["counterfactual"].items()
    ]
    monthly = events["monthly"]
    window = 12
    premium = [
        value if value is not None else float("nan") for value in monthly["premium_usd_per_mwh"]
    ]
    rolling = [
        (monthly["months"][index], float(np.nanmean(premium[index - window + 1 : index + 1])))
        for index in range(window - 1, len(premium))
    ]
    sections = [
        section("What happened", data["question"], "text", paragraphs=[arbitrage_story(data)]),
        section(
            "Residual arbitrage by regime",
            "Top elites' mean P&L per cleared MWh in the unseen last year of each block, after "
            "the block's own fees (estimates).",
            "chart",
            svg=charts.bar_chart(
                [
                    (block["name"], block["top"]["mean_unseen_pnl_per_mwh"])
                    for block in data["search"]["blocks"]
                ],
                "residual arbitrage by regime",
                unit="$",
            ),
        ),
        section(
            "The premium and what fees left",
            f"Mean DA − RT over hours at {', '.join(events['hubs'])}, $/MWh. A constant INC "
            "earns the premium and pays administration and the DDC; a constant DEC earns its "
            "negative and pays administration and DA RSG. Rates are estimates.",
            "table",
            headers=[
                "Regime",
                "Days",
                "Premium",
                "|DA − RT|",
                "DDC",
                "INC after fees",
                "DEC after fees",
            ],
            rows=residual_rows,
        ),
        section(
            "The premium, 12-month mean",
            "DA − RT at the three hubs priced since 2005, $/MWh, trailing 12-month mean of "
            "monthly means.",
            "chart",
            svg=charts.line_chart(rolling, "premium", unit="$"),
        ),
        section(
            "Regime levels with controls",
            "Weekly outcome on regime intercepts, step dummies for MISO South (2013-12-19), "
            "extended LMP (2015-03-01) and the 10:30 EPT bid deadline (2016-11-05), and "
            "controls (log gas, forecast degree-days, month). Adjusted: the level at mean "
            "controls with the steps off, ± a Newey–West standard error.",
            "table",
            headers=["Outcome", "Regime", "Weeks", "Raw mean", "Adjusted"],
            rows=regression_rows,
        ),
        section(
            "Break dates found from the data",
            "Bai–Perron breaks in the intercept (controls' coefficients common), at least 52 "
            "weeks apart; the count chosen by BIC and by LWZ. Last column: the nearest BIC "
            "break to each rule date.",
            "table",
            headers=["Outcome", "BIC: breaks", "LWZ: breaks", "Nearest break to each rule date"],
            rows=break_rows,
        ),
        section(
            "Searches confined to each regime",
            f"Identical budget ({data['search']['evaluations_per_block']:,} traders), blocks of "
            f"{data['search']['block_days']} days: train, then an unseen last year inside the "
            "regime. Deflated Sharpe of the best elite against the run's effective trials; PBO "
            "of the archive; the top 10 elites' side, training and unseen-year P&L per MWh.",
            "table",
            headers=[
                "Block",
                "Days",
                "Best Sharpe",
                "Deflated",
                "PBO",
                "Top 10 net INC",
                "Train $/MWh",
                "Unseen $/MWh",
                "Unseen > 0",
            ],
            rows=search_rows,
        ),
        section(
            "Counterfactual rules",
            "Each block's top 10 elites re-scored on their whole block under each regime's "
            "rates: mean P&L per cleared MWh. Prices stay as they were (price-takers).",
            "table",
            headers=["Block"] + rules,
            rows=counterfactual_rows,
        ),
        section(
            "How to read it",
            " ".join(data["anchors"]),
            "list",
            items=data["assumptions"],
        ),
        section(
            "Computed",
            f"{data.get('computed_on')} from {data['source']} by `evobots policy arbitrage`. "
            "Method: docs/policy/arbitrage_regimes.md.",
            "text",
            paragraphs=[],
        ),
    ]
    return {"title": title, "description": description, "sections": sections}


def baseline_story(data):
    """The "what happened" paragraph of the P6 page, written from its numbers."""
    sealed = data["sealed"]
    rows = sealed["baseline"]["hubs"]
    core = [row["panels"]["midwest_core"] for row in rows]
    reference = core[-5:]
    mean_relative = sum(row["relative_separation"] for row in reference) / len(reference)
    mean_usd = sum(row["separation_usd_per_mwh"] for row in reference) / len(reference)
    threshold = sealed["baseline"]["placebo"]["threshold_change"]
    widest = max(zip(rows, core), key=lambda pair: pair[1]["relative_separation"])
    narrowest = min(zip(rows, core), key=lambda pair: pair[1]["relative_separation"])
    window = sealed["plan"]["evaluation_window"]
    nodal = data["nodal"]
    return " ".join(
        [
            f"Over the last five baseline years ({rows[-5]['year']} → {rows[-1]['year']}), the "
            "congestion part of the day-ahead price gaps between the Illinois, Michigan and "
            f"Minnesota hubs averaged ${mean_usd:.2f}/MWh, {mean_relative:.1%} of the price.",
            f"Over all {len(rows)} baseline years it ranged from "
            f"{narrowest[1]['relative_separation']:.1%} ({narrowest[0]['year']}) to "
            f"{widest[1]['relative_separation']:.1%} ({widest[0]['year']}).",
            "The plan, sealed with this baseline, counts Tranche 1 as having narrowed the gaps "
            f"if, in {window['first_day']} → {window['last_day']}, the measure falls below "
            f"{mean_relative * math.exp(threshold):.1%} (a log change of "
            f"{threshold:+.2f}, the 5th percentile of the "
            f"{len(sealed['baseline']['placebo']['changes'])} comparable windows inside the "
            "baseline) and falls by more than in MISO South.",
            "The nodal half is sealed too."
            if "sha256" in nodal
            else "The nodal half is not computed yet: the store of every location is not on "
            "the machine that computed this.",
        ]
    ).strip()


def baseline_page(title, description, data):
    """The transmission baseline page (P6)."""
    sealed = data["sealed"]
    rows = sealed["baseline"]["hubs"]
    plan = sealed["plan"]

    def value(row, panel, measure, form):
        number = row["panels"].get(panel, {}).get(measure)
        return "–" if number is None else form.format(number)

    year_rows = [
        [
            row["year"],
            value(row, "midwest_core", "separation_usd_per_mwh", "${:.2f}"),
            value(row, "midwest_core", "relative_separation", "{:.1%}"),
            value(row, "midwest_core", "congestion_share_mean", "{:.1%}"),
            value(row, "midwest_core", "separated_hour_share", "{:.0%}"),
            value(row, "south", "relative_separation", "{:.1%}"),
            f"{row['panels']['all_hubs']['price_groups']} of "
            f"{row['panels']['all_hubs']['location_count']}",
        ]
        for row in rows
    ]
    placebo = sealed["baseline"]["placebo"]
    placebo_rows = [
        [row["reference"], row["window"], f"{row['change']:+.3f}"] for row in placebo["changes"]
    ]
    core_line = [
        (row["year"], row["panels"]["midwest_core"]["relative_separation"]) for row in rows
    ]
    south_line = [
        (row["year"], row["panels"]["south"].get("relative_separation") or float("nan"))
        for row in rows
    ]
    window = plan["evaluation_window"]
    nodal = data["nodal"]
    sections = [
        section("What happened", sealed["question"], "text", paragraphs=[baseline_story(data)]),
        section(
            "The seal",
            "The baseline and the plan below are hashed together; any change to a number or a "
            "word of the plan changes the hash.",
            "metrics",
            items=[
                ("SHA-256", data["sha256"][:16] + "…", data["sha256"]),
                (
                    "Baseline",
                    f"{sealed['baseline']['first_day']} → {sealed['baseline']['last_day']}",
                    f"{len(rows)} years, 22 Sep → 21 Sep; the sealed year is not read",
                ),
                (
                    "Evaluation window",
                    f"{window['first_day']} → {window['last_day']}",
                    "or the first 22 Sep after every Tranche 1 project is in service",
                ),
                (
                    "Threshold",
                    f"{placebo['threshold_change']:+.3f}",
                    "log change of relative separation; 5th percentile of the placebos",
                ),
            ],
        ),
        section(
            "Relative separation, Midwest core and South",
            "Congestion separation ÷ mean DA price, per year. Black: Illinois, Michigan and "
            "Minnesota hubs; grey: Arkansas, Louisiana and Texas hubs (MISO South, from 2014).",
            "chart",
            svg=charts.line_chart(core_line, "Midwest core", unit="", series={"South": south_line}),
        ),
        section(
            "The baseline, year by year",
            "Separation: mean |difference of the DA congestion component| over hub pairs and "
            "hours. Relative: ÷ the panel's mean DA price. Share: mean |MCC| ÷ mean DA price. "
            "Separated hours: the hubs' congestion components span more than $5/MWh. Groups: "
            "Stage D's grouping of every priced hub's daily congestion component.",
            "table",
            headers=[
                "Year",
                "Separation",
                "Relative",
                "Congestion share",
                "Separated hours",
                "South relative",
                "Hub groups",
            ],
            rows=year_rows,
        ),
        section(
            "Placebo evaluations inside the baseline",
            "The same statistic for every two-year window against the five years ending five "
            "years before it: how large a change arises without a new portfolio of lines.",
            "table",
            headers=["Reference years", "Window", "Log change"],
            rows=placebo_rows,
        ),
        section(
            "The analysis plan",
            plan["hypothesis"],
            "list",
            items=[
                f"Primary measure: {plan['primary_measure']}.",
                f"Window: {window['rule']}",
                f"Decision rule: {plan['decision_rule']}",
                "Controls named in advance: " + "; ".join(plan["controls_named_in_advance"]) + ".",
                f"Run once: {plan['run_once']}",
            ],
        ),
        section(
            "The nodal half",
            "Congestion shares at every location and the Stage D group counts, by the same plan.",
            "text",
            paragraphs=[
                f"Sealed: SHA-256 {nodal['sha256']}."
                if "sha256" in nodal
                else nodal["status"][:1].upper() + nodal["status"][1:] + "."
            ],
        ),
        section(
            "How to read it",
            " ".join(sealed["anchors"]),
            "list",
            items=sealed["assumptions"],
        ),
        section(
            "Computed",
            f"{data.get('computed_on')} from {sealed['source']} by `evobots policy baseline`. "
            "Method: docs/policy/transmission_baseline.md.",
            "text",
            paragraphs=[],
        ),
    ]
    return {"title": title, "description": description, "sections": sections}


POLICY_PAGES = {
    "arbitrage": (
        "Arbitrage by RSG regime",
        "P1: how much of the day-ahead premium did each uplift regime leave?",
        "Run `uv run evobots policy arbitrage --workers 4` (about 25 minutes on the hub data).",
    ),
    "transmission": (
        "Transmission baseline",
        "P6: a sealed baseline of congestion, before MISO's new transmission lines.",
        "Run `uv run evobots policy baseline` (a few seconds on the hub data).",
    ),
    "credit": (
        "Credit lab",
        "P2: MISO's collateral for virtual bids, backtested as a risk model.",
        "Run `uv run evobots policy credit` (about a minute on the hub data).",
    ),
    "margin": (
        "Margin dampeners",
        "P9: the EU's anti-procyclicality tools applied to MISO's collateral.",
        "Run `uv run evobots policy margin` (about a minute on the hub data).",
    ),
    "cover2": (
        "Cover 2",
        "P10: would a default fund sized to the two largest defaults survive the next storm?",
        "Run a search that stops early (`uv run evobots run --run-id R201 --last-day 2020-12-31 "
        "--evaluations 30000`), then `uv run evobots policy cover2 runs/R201`.",
    ),
    "crowding": (
        "Crowding",
        "P8: do traders picked by backtest on the same history fail together?",
        "Run a search that stops early, `uv run evobots run --run-id R201 --last-day 2020-12-31 "
        "--evaluations 30000`, then `uv run evobots policy crowding runs/R201`.",
    ),
}


def policy_page(section_name):
    """The Policy pages: the credit-policy laboratory (P2) and crowding (P8)."""
    title, description, how_to_compute = POLICY_PAGES[section_name]
    path = POLICY_DIRECTORY / f"{section_name}.json"
    if not path.exists():
        return {
            "title": title,
            "description": description,
            "sections": [section("Not computed yet", how_to_compute, "text", paragraphs=[])],
        }
    data = json.loads(path.read_text(encoding="utf-8"))
    if section_name == "crowding":
        return crowding_page(title, description, data)
    if section_name == "margin":
        return margin_page(title, description, data)
    if section_name == "cover2":
        return cover_two_page(title, description, data)
    if section_name == "arbitrage":
        return arbitrage_page(title, description, data)
    if section_name == "transmission":
        return baseline_page(title, description, data)
    current = next(row for row in data["rules"] if row["is_current"])
    shell = current["unsecured"]["0"]
    references = [row for row in current.get("traders", []) if row["group"] == "reference"]
    worst_multiple = max((row["worst_loss_to_collateral"] for row in references), default=0)
    sections = [
        section("What happened", data["question"], "text", paragraphs=[credit_story(data)]),
        section(
            "Today's rule",
            "MPD at the $12 floor × the 2-day exposure window; a block is VMEW days.",
            "metrics",
            items=[
                (
                    "Breach rate",
                    f"{current['breach_rate']:.2%}",
                    "share of trader-blocks losing more than the collateral; the standard is 1 %",
                ),
                (
                    "Traders failing the standard",
                    f"{current['share_failing_standard']:.0%}",
                    f"of {current['tested_traders']} with 100 or more blocks (Kupiec, 5 %)",
                ),
                (
                    "Unsecured loss",
                    f"${shell['usd_per_year']:,.0f} a year",
                    "falls on other members if every trader were a shell company",
                ),
                (
                    "Worst block",
                    f"${shell['worst_usd']:,.0f}",
                    f"{shell['worst_trader']}, {shell['worst_day']}",
                ),
                (
                    "Worst loss ÷ collateral",
                    f"{worst_multiple:.0f}×",
                    "a single-hub position's worst block against what it posted",
                ),
            ],
        ),
        section(
            "Rules compared",
            "Collateral per MWh of daily limit against loss left unsecured (shell traders). "
            "Efficient: no other rule asks less and leaves less unsecured.",
            "table",
            headers=[
                "Rule",
                "MPD mean (min–max), $/MWh",
                "Collateral $/MWh",
                "Breaches",
                "Failing standard",
                "Unsecured $/year",
                "Unsecured $/GWh",
                "Rise in 30 days",
                "Efficient",
            ],
            rows=[
                [
                    row["name"],
                    f"{row['mpd_usd_per_mwh']['mean']:.1f} ({row['mpd_usd_per_mwh']['min']:.1f}–"
                    f"{row['mpd_usd_per_mwh']['max']:.1f})",
                    f"{row['collateral_usd_per_mwh_of_limit']:.1f}",
                    f"{row['breach_rate']:.2%}",
                    f"{row['share_failing_standard']:.0%}",
                    f"{row['unsecured']['0']['usd_per_year']:,.0f}",
                    f"{row['unsecured']['0']['usd_per_gwh_submitted']:,.0f}",
                    f"{row['mpd_usd_per_mwh']['largest_30_day_rise']:.1f}×",
                    "yes" if frontier["is_efficient"] else "",
                ]
                for row, frontier in zip(data["rules"], data["frontier"], strict=True)
            ],
        ),
        section(
            "Breach rate by rule",
            "Percent of trader-blocks; the clearing-house standard is 1.",
            "chart",
            svg=charts.bar_chart(
                [(row["name"], 100 * row["breach_rate"]) for row in data["rules"]],
                "breach rate, percent",
            ),
        ),
        section(
            "When it fails (today's rule)",
            "By era and in the G7 shock windows: breaches, and the share of all unsecured loss.",
            "table",
            headers=["Period", "Blocks", "Breaches", "Share of unsecured loss"],
            rows=[
                [
                    label,
                    f"{values['blocks']:,}",
                    f"{values['breach_rate']:.1%}" if values["blocks"] else "",
                    f"{values['unsecured_share']:.0%}",
                ]
                for label, values in current["periods"].items()
            ],
        ),
    ]
    risk = next((row for row in data["rules"] if row["name"] == "Risk-based 99 %"), None)
    if references and risk is not None:
        risk_by_name = {row["name"]: row for row in risk["traders"]}
        sections.append(
            section(
                "Single-hub positions",
                "Today's rule and the risk-based 99 % rule. Kupiec and independence p-values "
                "(small rejects); Z₂ > 0 and a small p mean the tail beyond the collateral is "
                "worse than the rule forecast.",
                "table",
                headers=[
                    "Position",
                    "Blocks",
                    "Breaches today",
                    "Kupiec",
                    "Independence",
                    "Worst ÷ collateral",
                    "Breaches risk-based",
                    "Z₂",
                    "Z₂ p",
                ],
                rows=[
                    [
                        row["name"],
                        f"{row['blocks']:,}",
                        f"{row['breach_rate']:.2%}",
                        f"{row['kupiec']:.3f}",
                        f"{row['christoffersen_independence']:.3f}",
                        f"{row['worst_loss_to_collateral']:.0f}×",
                        f"{risk_by_name[row['name']]['breach_rate']:.2%}",
                        f"{risk_by_name[row['name']]['tail_test_statistic']:+.2f}",
                        f"{risk_by_name[row['name']]['tail_test_significance']:.3f}",
                    ]
                    for row in references
                ],
            )
        )
    sections.append(
        section(
            "How to read it",
            data["standard"],
            "list",
            items=data["assumptions"]
            + [f"Population: {data['population']}; random seed {data['random_seed']}."],
        )
    )
    sections.append(
        section(
            "Computed",
            f"{data.get('computed_on')} from {data['source']} by `evobots policy credit`. "
            "Method: docs/policy/credit_laboratory.md.",
            "text",
            paragraphs=[],
        )
    )
    return {"title": title, "description": description, "sections": sections}


def life_page():
    """Life mode: the market-time ecology (M6b)."""
    path = RUNS_DIRECTORY / "life.json"
    forms = [
        {
            "label": "Run Life mode (a few minutes)",
            "url": "/api/life",
            "fields": [],
            "confirm": None,
        }
    ]
    if not path.exists():
        return {
            "title": "Life",
            "description": (
                "Traders live through history day by day, reproduce at 2× capital and die when out "
                "of money."
            ),
            "sections": [section("Run", "", "actions", forms=forms)],
        }
    data = json.loads(path.read_text(encoding="utf-8"))
    population = thin(list(zip(data["days"], data["population_by_day"])))
    return {
        "title": "Life",
        "description": (
            f"{data['traders']} traders lived from {data['days'][0]} to {data['days'][-1]}; the "
            f"deepest lineage reached {data['deepest_generation']} generations."
        ),
        "sections": [
            section(
                "Population",
                "Living traders each day.",
                "chart",
                svg=charts.line_chart(
                    [(day, float(value)) for day, value in population], "population", unit=""
                ),
            ),
            section(
                "Families",
                "The largest families (traders descended from one founder or random trader).",
                "table",
                headers=["Root", "Descendants", "Generations"],
                rows=data["families"][:15],
            ),
            section("Run again", "", "actions", forms=forms),
        ],
    }


def paper_page():
    """Paper trading (M9): the next day's bids and the running ledger of each paper trader."""
    from evobots.deploy.paper import PAPER_DIRECTORY, read_paper_result

    folders = sorted(
        (REPOSITORY_ROOT / PAPER_DIRECTORY).glob("*/summary.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    description = (
        "Simulated money on forward data (2026-09-22 on); nothing is sent to MISO. Drop MISO's "
        "daily DA and final RT files into data/inbox/miso/, then run `evobots paper runs/<id>` "
        "(add --trader <id> for a named trader, --fetch to save today's EPU, GPR and Henry Hub "
        "files; needs internet)."
    )
    if not folders:
        return {"title": "Paper trading", "description": description, "sections": []}
    sections = []
    for path in folders:
        summary, ledger, bids = read_paper_result(path.parent)
        settled = [row for row in ledger if row["status"] == "settled"]
        points = [(row["day"], float(row["equity_usd"])) for row in settled]
        sections.append(
            section(
                summary["trader"],
                summary["note"],
                "metrics",
                items=[
                    ("Settled days", f"{summary['settled_days']}", "DA and final RT both in"),
                    (
                        "Waiting for RT",
                        f"{summary['waiting_days']}",
                        "final RT comes ~5 days later",
                    ),
                    ("P&L", f"${summary['pnl_usd']:+,.0f}", "after fees, simulated"),
                    ("Cleared", f"{summary['cleared_mwh']:,.0f} MWh", "settled days"),
                    (
                        "Next day",
                        summary["next_day"] or "–",
                        f"{summary['next_bids']} bids"
                        if not summary["is_doing_nothing"]
                        else "do nothing",
                    ),
                ],
            )
        )
        if len(points) >= 2:
            sections.append(section("Equity", "", "chart", svg=charts.line_chart(points, "equity")))
        if bids:
            sections.append(
                section(
                    f"Bids for {summary['next_day']}",
                    "Full-size MW × the position scale is what would be submitted.",
                    "table",
                    headers=["Hub", "Hour", "Side", "Full-size MW", "Scale", "Limit $/MWh"],
                    rows=[
                        [
                            bid["hub"],
                            bid["hour_ending"],
                            bid["side"],
                            bid["full_size_mw"],
                            bid["position_scale"],
                            bid["limit_usd_per_mwh"],
                        ]
                        for bid in bids
                    ],
                )
            )
        sections.append(
            section(
                "Ledger",
                "",
                "table",
                headers=["Day", "Status", "Bids", "Cleared MWh", "Fees $", "P&L $", "Equity $"],
                rows=[
                    [
                        row["day"],
                        row["status"],
                        row["bids"],
                        row["cleared_mwh"],
                        row["fees_usd"],
                        row["pnl_usd"],
                        row["equity_usd"],
                    ]
                    for row in reversed(ledger)
                ],
            )
        )
    return {"title": "Paper trading", "description": description, "sections": sections}


def csv_rows(path):
    """Rows of a CSV file as dicts."""
    with open(path, newline="", encoding="utf-8") as table:
        return list(csv.DictReader(table))
