# PR #114: First drafts of the technical note and the regulator briefing

**Status:** open · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/114)

## In one sentence

The two written outputs the plan promises now exist as drafts: a full technical note and a
two-page briefing for regulators, both built only from the named model runs and the committed
check reports.

## Why it was needed

- **The plan names four outputs.** The open repository and the website exist. The technical
  note and the briefing had not been started.
- **The pieces were scattered.** The method, its checks and its limits are spread over the
  plan, more than 40 decision records and more than a hundred summaries. A reviewer at an air district
  cannot be asked to read those.
- **Review comments need something to point at.** A regulator's technical staff should be able
  to read one document in one sitting and say what is wrong with it.

## What it adds

- **`docs/technical-note.md`.** The full account: data sources and their limits, what a usable
  pass is, the model in words with its key formulas, what the estimate does and does not
  measure, when no estimate is given, the results, the comparison with operators' reports to
  EPA, every check and its result, the limitations, and what is still unconfirmed. It ends
  with a table naming where each group of figures came from.
- **`docs/briefing.md`.** About 800 words and one small table, answer first: what the tracker
  is, what it found at the five studied landfills, how sure it is, what it cannot say, and
  where a regulator could look.
- **Both are marked as drafts with provisional figures,** dated by the official fit
  (December 9, 2026).
- No code, setting or data changes.

## What we learned

- **The whole result fits in one small table.** Two of the five studied landfills have an
  estimate. Three have none, because no plume was detected on their usable passes.
- **The repair question has no answer yet,** and the drafts say so plainly: no dated record is
  in hand, the false-call check cannot be judged, and the test's power is low.
- **The drafts follow the display rule for Carbon Mapper data.** They give model estimates and
  counts of passes, as the public site does, and no plume's rate, date or place. The 47
  screened landfills appear as overall counts only.
- **Some things could not be sourced and are marked "to be confirmed":** the result of the
  first gate, the outside statistical review, the power check on the real pass schedules, and
  Newby Island's current operator.

## Still to do

- **The owner reads both drafts before this is merged.**
- **Decide whether the results table may sit in the repository.** It shows the figures the
  public site shows, but earlier check reports kept per-landfill model figures out of
  committed files.
- **Decide where the files belong.** The plan's layout has a folder for each document; these
  drafts are single files.
- **Replace the drafts' figures when the official fit changes,** and remove "provisional" only
  once the detection limits are sourced.
- **Send them** to operators and the air district. That step is the owner's.
