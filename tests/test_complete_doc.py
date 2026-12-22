"""The complete record and the formal account are up to date, and the formal one is impersonal.

`tools/build_complete_doc.py` weaves the Markdown documents into one file by a plan:
- `tools/complete_doc_plan.toml` gives `docs/evobots_complete.md`, every document;
- `tools/formal_doc_plan.toml` gives `docs/evobots_formal.md`, the technical documents in a
  formal, third-person register.

These tests fail when a new document isn't placed in the complete plan, when a document
changed without rebuilding (run `uv run python tools/build_complete_doc.py`, and again with
`--plan tools/formal_doc_plan.toml`), or when the formal account gains first- or
second-person wording, a contraction, or a reference to the people and tools that wrote it.
"""

import importlib.util
import re
import tomllib
from collections import Counter
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = REPOSITORY_ROOT / "tools" / "build_complete_doc.py"
# What the formal account's own voice may not contain. Fenced code, inline code, quotations
# and block quotes are someone else's words or literal text, so they are not checked.
FORMAL_REGISTER_RULES = {
    "a name or tool behind the writing": re.compile(
        r"\b(Claude|Anthropic|Areeb)\b|\bthe AI\b(?! Economist)|\bAI (system|assistant|model)s?\b"
    ),
    "the working process": re.compile(
        r"\b(delegat\w*\b(?! Regulation)|briefing|check-ins?\b)", re.IGNORECASE
    ),
    "first or second person": re.compile(
        r"(?<![.\w])(I'm|I've|I'll|I'd|my|My|me|mine|myself|we|We|our|Our|ours|us|ourselves|"
        r"you|You|your|Your|yours|yourself)\b"
        r"|(?<!Part )(?<!Parts )(?<!Appendix )\bI\b(?![.=])(?! =)"
    ),
    "a contraction": re.compile(r"\b\w+n't\b|\b[Ii]t's\b"),
}
QUOTATION_PATTERN = re.compile(r'`[^`\n]*`|"[^"\n]*"|“[^”\n]*”')


def load_builder():
    spec = importlib.util.spec_from_file_location("build_complete_doc", BUILD_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_markdown_document_is_placed():
    builder = load_builder()
    plan = tomllib.loads(builder.PLAN_PATH.read_text(encoding="utf-8"))
    assert builder.unplaced_sources(plan) == []


def test_complete_record_is_up_to_date():
    builder = load_builder()
    plan = tomllib.loads(builder.PLAN_PATH.read_text(encoding="utf-8"))
    output = REPOSITORY_ROOT / plan["output"]
    assert output.read_text(encoding="utf-8") == builder.complete_document(plan), (
        "docs/evobots_complete.md is stale: run uv run python tools/build_complete_doc.py"
    )


def test_headings_shift_and_links_jump_within_the_file(tmp_path):
    builder = load_builder()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "first.md").write_text(
        "# First\n\nSee [second](second.md#detail) and [code](../tool.py).\n\n## Part\n",
        encoding="utf-8",
    )
    (tmp_path / "docs" / "second.md").write_text("# Second\n\n## Detail\n\ntext\n")
    (tmp_path / "tool.py").write_text("")
    plan = {
        "title": "All",
        "output": "docs/all.md",
        "introduction": "Intro.",
        "left_out": [{"source": "docs/all.md", "reason": "itself"}],
        "part": [
            {
                "title": "Part I. One",
                "intro": "Both files.",
                "include": [
                    {"source": "docs/first.md", "bridge": "First."},
                    {"source": "docs/second.md", "title": "The second document"},
                ],
            }
        ],
    }
    text = builder.complete_document(plan, tmp_path)
    assert "## First\n" in text and "### Part\n" in text and "### Detail\n" in text
    assert "[second](#detail)" in text and "[code](../tool.py)" in text
    assert "## The second document\n" in text


def formal_plan(builder):
    return tomllib.loads(builder.FORMAL_PLAN_PATH.read_text(encoding="utf-8"))


def register_breaches(text):
    """(line number, rule, line) for each line whose own voice breaks a formal-register rule."""
    breaches = []
    is_code = False
    for number, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\s*(```|~~~)", line):
            is_code = not is_code
            continue
        if is_code or line.lstrip().startswith(">"):
            continue
        own_words = QUOTATION_PATTERN.sub("", line)
        for rule, pattern in FORMAL_REGISTER_RULES.items():
            if pattern.search(own_words):
                breaches.append((number, rule, line.strip()[:120]))
    return breaches


def test_formal_account_is_up_to_date():
    builder = load_builder()
    plan = formal_plan(builder)
    output = REPOSITORY_ROOT / plan["output"]
    assert output.read_text(encoding="utf-8") == builder.complete_document(plan), (
        "docs/evobots_formal.md is stale: run "
        "uv run python tools/build_complete_doc.py --plan tools/formal_doc_plan.toml"
    )


def test_formal_account_is_impersonal():
    builder = load_builder()
    text = (REPOSITORY_ROOT / formal_plan(builder)["output"]).read_text(encoding="utf-8")
    breaches = register_breaches(text)
    assert breaches == [], "add a [[replacement]] to tools/formal_doc_plan.toml for:\n" + (
        "\n".join(f"{number}: {rule}: {line}" for number, rule, line in breaches)
    )


def test_register_rules_catch_the_voice_and_spare_quotations():
    assert register_breaches("I built the sample, and you delegated it.") != []
    assert register_breaches("The sizing rule can't change.") != []
    assert register_breaches('MISO wrote: "We confirm that you can use the data."') == []
    assert register_breaches("Part I covers US gas; the R. I. McKay survey; I = INC.") == []
    assert register_breaches("Parts I and II; the AI Economist (a paper)") == []
    assert register_breaches("the AI wrote this") != []
    assert register_breaches("Commission Delegated Regulation (EU) No 153/2013") == []
    assert register_breaches("the choice was delegated in round 20") != []
    assert register_breaches("```\nwe keep this\n```\n> you may quote this") == []


def test_every_formal_replacement_still_applies():
    builder = load_builder()
    plan = formal_plan(builder)
    usage = Counter()
    builder.complete_document(plan, usage=usage)
    unused = [
        entry.get("old", entry.get("pattern"))
        for position, entry in enumerate(plan["replacement"])
        if not usage[position]
    ]
    assert unused == [], "these replacements no longer match their source: remove or fix them"


def test_written_chapters_replacements_and_removed_lines(tmp_path):
    builder = load_builder()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "notes.md").write_text(
        "# Notes\n\nI chose our cap.\n\n| Id | By |\n|---|---|\n| D-1 | me |\n| D-2 | kept |\n\n"
        "```\nour code stays\n```\n",
        encoding="utf-8",
    )
    plan = {
        "title": "Formal",
        "output": "docs/formal.md",
        "introduction": "Intro.",
        "requires_every_source": False,
        "source_label": "Source document",
        "replacement": [
            {"old": "I chose our cap.", "new": "The cap was chosen.", "source": "docs/notes.md"},
            {"pattern": r"^\| D-1 \|", "remove_line": True},
        ],
        "part": [
            {
                "title": "Part I. One",
                "intro": "A written chapter, then a document.",
                "include": [
                    {"title": "Background", "text": "Written for the plan."},
                    {"source": "docs/notes.md", "bridge": "The notes."},
                ],
            }
        ],
    }
    usage = Counter()
    text = builder.complete_document(plan, tmp_path, usage)
    assert "## Background\n\nWritten for the plan." in text
    assert "> **Source document:** `docs/notes.md`. The notes." in text
    assert "The cap was chosen." in text and "| D-1 |" not in text and "| D-2 | kept |" in text
    assert "our code stays" in text and "## Left out" not in text
    assert usage == Counter({0: 1, 1: 1})
