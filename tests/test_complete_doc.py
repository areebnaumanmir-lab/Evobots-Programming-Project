"""The complete record (docs/evobots_complete.md) holds every document and is up to date.

`tools/build_complete_doc.py` weaves every Markdown file into one document by the plan in
`tools/complete_doc_plan.toml`. These tests fail when a new document isn't placed in the plan,
or when a document changed without rebuilding: run `uv run python tools/build_complete_doc.py`.
"""

import importlib.util
import tomllib
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = REPOSITORY_ROOT / "tools" / "build_complete_doc.py"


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
