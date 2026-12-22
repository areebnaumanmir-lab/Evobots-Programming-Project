# Round 47: the Policy pages on the website

Date: 2026-12-22.

## What was asked
Check that the website shows the new Policy pages (Credit lab, Margin dampeners, Crowding, Cover 2) after PR #8, and fix the build if they are missing.

## What was found
- The website was published from `0f7d7d7` and works, but it has only ever been one page, the quick run (round 30). None of the app's other pages are on it, so `/policy/credit` and the other three answered 404.
- The Policy pages need no server and no input: each draws the committed results in `docs/data/policy/<name>.json`.

## What was built
- **`tools/build_website.py`** renders the pages of the app's "Policy" navigation group (`src/evobots/app/pages.toml`, `WEBSITE_GROUPS`) once, with the app's own `page.html`, to `policy/<name>/index.html`.
- **Templates in website mode:** `base.html` takes a `root` for relative links (the site lives under `/Evobots-Programming-Project/`), lists only the website's pages (Quick run and Policy), and leaves out the trader search, the Best bot link, the glossary links and `app.js`, which all need the local server. `index.html` links the four Policy pages at the top. The local app is unchanged.
- **Test:** `tests/test_website.py::test_policy_pages_are_written_as_static_pages`.

## Measured
- Built site served from localhost under `/Evobots-Programming-Project/` in headless Chromium: each Policy page opens from the front page with its title, all its sections and the menu (current page marked); the brand link returns to the quick run; no failed requests or page errors.

## Not done
- The other app pages (Evolve, Market, ORFE, Reference) stay off the website; several need the local server or a run on disk.
