"""Build docs/evobots_complete.md: every Markdown document of the project, woven into one.

Usage:
    uv run python tools/build_complete_doc.py           # write the file
    uv run python tools/build_complete_doc.py --check   # exit 1 if the file is out of date
    uv run python tools/build_complete_doc.py --plan tools/formal_doc_plan.toml

The order, the parts and the connecting narrative live in a plan:
- `tools/complete_doc_plan.toml` gives `docs/evobots_complete.md`, every document, by topic;
- `tools/formal_doc_plan.toml` gives `docs/evobots_formal.md`, a formal, impersonal account
  of the system. It holds the technical documents only, with chapters written for it, and
  plan-level replacements that put first- and second-person phrasing into the third person.

This script only assembles:
- it takes each planned document, or one section of it, and puts it under its part. The
  section's own heading becomes a second-level heading, followed by a note naming the source
  file and the plan's bridge text; deeper headings shift to match;
- it rewrites every relative link. A link to a document included here jumps within the file,
  to the exact heading when that heading occurs once, otherwise to where the document starts.
  Any other link points at the file in the repository, relative to `docs/`;
- it refuses to run when a planned section can't be found, and, for a plan that must hold
  every document, when a Markdown file is neither placed nor listed under `left_out`.

A plan entry may also be a chapter of its own (`title` and `text`, no `source`). A plan's
`[[replacement]]` entries (`old` text or a `pattern`, `new`, optionally limited to one
`source`) are applied to the included documents' text outside code blocks; one with
`remove_line = true` drops the lines its `pattern` matches.

Example:
    >>> heading_anchor("4.6 Data rights: a five-step negotiation (rounds 24–26, 32, 42)")
    '46-data-rights-a-five-step-negotiation-rounds-2426-32-42'
    >>> shifted_heading("## Results", 1)
    '### Results'
"""

import argparse
import os
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path, PurePosixPath

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = REPOSITORY_ROOT / "tools" / "complete_doc_plan.toml"
FORMAL_PLAN_PATH = REPOSITORY_ROOT / "tools" / "formal_doc_plan.toml"
SKIPPED_DIRECTORY_NAMES = {
    ".git",
    ".venv",
    ".pytest_cache",
    "node_modules",
    "runs",
    "site_build",
    "dist",
}
# Under data/, only the bundled data's notice is documentation; the rest is data.
DATA_DOCUMENT_FOLDER = "bundled"
HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE_PATTERN = re.compile(r"^\s*(```|~~~)")
LINK_PATTERN = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)((?:\s+\"[^\"]*\")?)\)")
CODE_SPAN_PATTERN = re.compile(r"(`[^`\n]*`)")
SCHEME_PATTERN = re.compile(r"^[a-z][a-z0-9+.-]*:")
BANNER_LEVEL = 2
DEEPEST_LEVEL = 6


def heading_anchor(heading_text):
    """GitHub-style anchor (the rule `tests/test_doc_links.py` uses)."""
    anchor = re.sub(r"[^\w\- ]", "", heading_text.strip().lower())
    return anchor.replace(" ", "-")


def shifted_heading(line, shift, shallowest=1):
    """A heading line moved `shift` levels deeper, kept between shallowest and 6."""
    match = HEADING_PATTERN.match(line)
    level = min(max(len(match.group(1)) + shift, shallowest), DEEPEST_LEVEL)
    return f"{'#' * level} {match.group(2)}"


def code_flags(lines):
    """For each line, True when it is inside (or opens or closes) a fenced code block."""
    flags, is_inside = [], False
    for line in lines:
        if FENCE_PATTERN.match(line):
            flags.append(True)
            is_inside = not is_inside
        else:
            flags.append(is_inside)
    return flags


def headings_of(lines):
    """[(line index, level, text)] of the headings outside code blocks."""
    found = []
    for index, (line, is_code) in enumerate(zip(lines, code_flags(lines), strict=True)):
        match = None if is_code else HEADING_PATTERN.match(line)
        if match:
            found.append((index, len(match.group(1)), match.group(2)))
    return found


def section_bounds(lines, prefix, source):
    """(start, end, level) of the section whose heading starts with prefix."""
    headings = headings_of(lines)
    for position, (index, level, text) in enumerate(headings):
        if text.startswith(prefix):
            end = next(
                (
                    later
                    for later, later_level, _ in headings[position + 1 :]
                    if later_level <= level
                ),
                len(lines),
            )
            return index, end, level
    raise SystemExit(f"{source}: no heading starting with {prefix!r}")


def selected_lines(lines, include):
    """The lines a plan entry asks for (see the plan's header)."""
    source = include["source"]
    if include.get("preamble"):
        first = next((index for index, level, _ in headings_of(lines) if level == 2), len(lines))
        chosen = lines[:first]
    elif "from" in include:
        start, _, level = section_bounds(lines, include["from"], source)
        end = len(lines)
        if "to" in include:
            end, _, _ = section_bounds(lines, include["to"], source)
        chosen = lines[start:end]
    elif "section" in include:
        start, end, _ = section_bounds(lines, include["section"], source)
        chosen = lines[start:end]
    else:
        chosen = list(lines)
    for prefix in include.get("exclude", ()):
        start, end, _ = section_bounds(chosen, prefix, source)
        chosen = chosen[:start] + chosen[end:]
    while chosen and not chosen[-1].strip():
        chosen.pop()
    return chosen


def markdown_sources(root=REPOSITORY_ROOT):
    """Repository-relative paths (POSIX) of every Markdown document."""
    found = []
    for path in root.rglob("*.md"):
        parts = path.relative_to(root).parts
        if SKIPPED_DIRECTORY_NAMES.intersection(parts):
            continue
        if parts[0] == "data" and (len(parts) < 3 or parts[1] != DATA_DOCUMENT_FOLDER):
            continue
        found.append(path.relative_to(root).as_posix())
    return sorted(found)


def unplaced_sources(plan, root=REPOSITORY_ROOT):
    """Markdown files neither included by the plan nor listed in its `left_out`."""
    placed = {
        include["source"]
        for part in plan["part"]
        for include in part["include"]
        if "source" in include
    }
    placed |= {entry["source"] for entry in plan.get("left_out", [])}
    return [source for source in markdown_sources(root) if source not in placed]


def replaced_lines(lines, source, replacements, usage):
    """Lines with the plan's replacements applied outside code blocks; counts each use.

    An entry with `remove_line = true` drops every line its `pattern` matches (a table row,
    say, where an empty line would end the table).

    Example:
        >>> rules = [{"old": "our bids", "new": "the system's bids"},
        ...          {"pattern": "^[|] X ", "remove_line": True}]
        >>> replaced_lines(["our bids", "| X | y |", "| Z | w |"], "a.md", rules, Counter())
        ["the system's bids", '| Z | w |']
    """
    result = []
    for line, is_code in zip(lines, code_flags(lines), strict=True):
        if not is_code:
            for position, entry in enumerate(replacements):
                if entry.get("source", source) != source or line is None:
                    continue
                if entry.get("remove_line"):
                    uses = 1 if re.search(entry["pattern"], line) else 0
                    line = None if uses else line
                elif "pattern" in entry:
                    line, uses = re.subn(entry["pattern"], entry["new"], line)
                else:
                    uses = line.count(entry["old"])
                    line = line.replace(entry["old"], entry["new"])
                usage[position] += uses
        if line is not None:
            result.append(line)
    return result


def assembled_blocks(plan, root, aliases, usage):
    """Pass 1: [(source, banner, lines)] per include, headings shifted, links untouched.

    A plan `title` replaces the section's own heading (its old anchor is kept in `aliases`, so
    links to it still land); a `group_title` adds a heading above the section instead. An
    include with `text` and no `source` is a chapter written for the plan.
    """
    blocks = []
    replacements = plan.get("replacement", [])
    label = plan.get("source_label", "Source")
    for part in plan["part"]:
        blocks.append((None, part["title"], [f"# {part['title']}", "", part["intro"].strip(), ""]))
        for include in part["include"]:
            if "source" not in include:
                title = include["title"]
                text_lines = include["text"].strip().splitlines()
                blocks.append((None, title, [f"{'#' * BANNER_LEVEL} {title}", "", *text_lines, ""]))
                continue
            source = include["source"]
            lines = (root / source).read_text(encoding="utf-8").splitlines()
            chosen = replaced_lines(selected_lines(lines, include), source, replacements, usage)
            headings = headings_of(chosen)
            if not headings or headings[0][0] != 0:
                raise SystemExit(f"{source}: the selection must start with a heading")
            group_title = include.get("group_title")
            first_level = BANNER_LEVEL + 1 if group_title else BANNER_LEVEL
            shift = first_level - headings[0][1]
            heading_indices = {index for index, _, _ in headings}
            shifted = [
                shifted_heading(line, shift, BANNER_LEVEL + 1 if index else first_level)
                if index in heading_indices
                else line
                for index, line in enumerate(chosen)
            ]
            note = f"> **{label}:** `{source}`. {include.get('bridge', '').strip()}".rstrip()
            body = shifted[1:]
            while body and not body[0].strip():
                body.pop(0)
            if group_title:
                banner = group_title
                lines = [f"{'#' * BANNER_LEVEL} {banner}", "", note, "", *shifted, ""]
            else:
                banner = include.get("title", headings[0][2])
                if banner != headings[0][2]:
                    aliases[heading_anchor(headings[0][2])] = heading_anchor(banner)
                lines = [f"{'#' * BANNER_LEVEL} {banner}", "", note, "", *body, ""]
            blocks.append((source, banner, lines))
    return blocks


def anchor_counts(blocks):
    """How often each heading anchor occurs in the assembled document."""
    counts = Counter()
    for _, _, lines in blocks:
        counts.update(heading_anchor(text) for _, _, text in headings_of(lines))
    return counts


def made_banners_unique(blocks, aliases):
    """Rename a banner whose anchor occurs elsewhere too, by adding its source file's name."""
    counts = anchor_counts(blocks)
    renamed = []
    for source, banner, lines in blocks:
        if source and counts[heading_anchor(banner)] > 1:
            unique = f"{banner} ({PurePosixPath(source).name})"
            aliases.setdefault(heading_anchor(banner), heading_anchor(unique))
            banner = unique
            lines = [f"{'#' * BANNER_LEVEL} {banner}", *lines[1:]]
        renamed.append((source, banner, lines))
    return renamed


def internal_fragment(fragment, home, counts, aliases):
    """The anchor to jump to: the heading itself when unique, else its renamed form, else home."""
    if fragment and counts[fragment] == 1:
        return f"#{fragment}"
    if fragment and counts[fragment] == 0 and fragment in aliases:
        return f"#{aliases[fragment]}"
    return f"#{home}"


def rewritten_target(target, source, links, output_folder, root, is_image):
    """Where a link from `source` should point in the combined document.

    `links` is (homes, counts, aliases): where each included file starts, how often each
    anchor occurs, and the old anchors of renamed headings.
    """
    homes, counts, aliases = links
    if SCHEME_PATTERN.match(target):
        return target
    path_part, _, fragment = target.partition("#")
    if not path_part:
        return internal_fragment(fragment, homes[source], counts, aliases)
    resolved = os.path.normpath(os.path.join(os.path.dirname(source), path_part))
    resolved = PurePosixPath(resolved).as_posix()
    if resolved in homes and not is_image:
        return internal_fragment(fragment, homes[resolved], counts, aliases)
    relative = os.path.relpath(root / resolved, root / output_folder)
    relative = PurePosixPath(Path(relative)).as_posix()
    if path_part.endswith("/") and not relative.endswith("/"):
        relative += "/"
    return f"{relative}#{fragment}" if fragment else relative


def rewritten_lines(lines, source, links, output_folder, root):
    """Pass 2: the lines with every link outside code rewritten."""
    result = []
    for line, is_code in zip(lines, code_flags(lines), strict=True):
        if is_code or source is None:
            result.append(line)
            continue
        pieces = CODE_SPAN_PATTERN.split(line)
        for position in range(0, len(pieces), 2):
            pieces[position] = LINK_PATTERN.sub(
                lambda match: (
                    f"{match.group(1)}[{match.group(2)}]("
                    + rewritten_target(
                        match.group(3),
                        source,
                        links,
                        output_folder,
                        root,
                        is_image=bool(match.group(1)),
                    )
                    + f"{match.group(4)})"
                ),
                pieces[position],
            )
        result.append("".join(pieces))
    return result


def plan_entries(plan):
    """One entry per block, in order: None for a part's own heading, else the include."""
    entries = []
    for part in plan["part"]:
        entries.append(None)
        entries += part["include"]
    return entries


def complete_document(plan, root=REPOSITORY_ROOT, usage=None):
    """The combined document's text; `usage` (a Counter) receives each replacement's uses."""
    if plan.get("requires_every_source", True):
        missing = unplaced_sources(plan, root)
        if missing:
            raise SystemExit(f"not placed in the plan: {', '.join(missing)}")
    aliases = {}
    usage = Counter() if usage is None else usage
    blocks = made_banners_unique(assembled_blocks(plan, root, aliases, usage), aliases)
    homes = {}
    for source, banner, _ in blocks:
        if source and source not in homes:
            homes[source] = heading_anchor(banner)
    for (source, banner, _), include in zip(blocks, plan_entries(plan), strict=True):
        if include and include.get("preamble"):
            homes[source] = heading_anchor(banner)
    output_folder = PurePosixPath(plan["output"]).parent.as_posix()
    contents = ["## Contents", ""]
    for (_, banner, _), entry in zip(blocks, plan_entries(plan), strict=True):
        indent = "  " if entry is not None else ""
        contents.append(f"{indent}- [{banner}](#{heading_anchor(banner)})")
    left_out = []
    if plan.get("left_out"):
        left_out = ["## Left out", ""] + [
            f"- `{entry['source']}`: {entry['reason']}." for entry in plan["left_out"]
        ]
        left_out.append("")
    front = [f"# {plan['title']}", "", plan["introduction"].strip(), "", *left_out, *contents]
    counts = anchor_counts(blocks)
    counts.update(heading_anchor(text) for _, _, text in headings_of(front))
    body = []
    for source, _, lines in blocks:
        body += rewritten_lines(lines, source, (homes, counts, aliases), output_folder, root)
    return "\n".join([*front, "", *body]).rstrip() + "\n"


def main():
    """Write the document, or with --check report whether it is up to date."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the file is stale")
    parser.add_argument("--plan", type=Path, default=PLAN_PATH, help="the plan to build")
    arguments = parser.parse_args()
    plan = tomllib.loads(arguments.plan.read_text(encoding="utf-8"))
    usage = Counter()
    text = complete_document(plan, usage=usage)
    for position, entry in enumerate(plan.get("replacement", [])):
        if not usage[position]:
            print(f"warning: replacement never applied: {entry.get('old', entry.get('pattern'))!r}")
    output = REPOSITORY_ROOT / plan["output"]
    if arguments.check:
        is_current = output.exists() and output.read_text(encoding="utf-8") == text
        print("up to date" if is_current else f"{plan['output']} is out of date: rebuild it")
        return 0 if is_current else 1
    output.write_text(text, encoding="utf-8")
    print(f"wrote {plan['output']}: {len(text.splitlines()):,} lines, {len(text.split()):,} words")
    return 0


if __name__ == "__main__":
    sys.exit(main())
