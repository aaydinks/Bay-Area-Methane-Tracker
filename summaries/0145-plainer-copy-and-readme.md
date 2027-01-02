# PR #145: A shorter README and more direct wording on the site

**Status:** merged 2027-01-02 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/145)

## In one sentence

The README is now a short introduction with the long run notes moved to their own page, and the
site says a few things more directly.

## Why it was needed

The README had grown into an operations manual: most of it was one table with very long cells and
a wall of text about the scheduled run. A newcomer had to scroll past all of it to find out how to
set the project up. On the site, one phrase ("a reason to look closer, not a conclusion") was
repeated on four pages, and the home page's headings described the tracker without saying what it
asks.

## What it adds

- **README.** The opening is kept as written. After it: a link to the live site, what the project
  covers, what it cannot tell you (four limits already stated on the Methods page), setup, the
  folder layout, and the pipeline as seven short steps.
- **`docs/operations.md`.** The full command table, the rebuild from saved downloads and the
  scheduled run, moved word for word from the README.
- **Home page.** The three boxes now ask their questions outright: how often does each landfill
  leak and how much, did anything change after an inspection or a repair, and does it match what
  the operator reported. The dark stretch says what the tracker can show (where methane keeps
  turning up) and what it cannot (why).
- **Other pages.** "How to read" and "Updates" open with what the page holds.
- A link from the home page to the issue tracker, for corrections.

## What we learned

Nothing new. No figure, method or framing rule changes: every page still says results are
screening indications, and the wording check passes.

## Still to do

- The hosted review and public sites show the new wording after their next rebuild.
