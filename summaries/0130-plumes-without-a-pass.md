# PR #130: Report plumes on a landfill that no pass counts

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/130)

## In one sentence

The project now lists every methane plume on a landfill that its estimates leave out for want of
a pass, says why, and warns when the reason looks like missing data.

## Why it was needed

- **A plume counts only on a recorded pass.** A "pass" is one day on which one instrument looked
  at a landfill. Recording a pass only when something was seen would make leaks look more
  frequent than they are, so a plume never creates one.
- **So missing passes take their plumes with them, silently.** In December 2026 three of Carbon
  Mapper's lists of scenes were not being read. 81 plumes on 12 landfill-days had no pass, and
  nothing said so. It was found by hand.

## What it adds

- **Each rebuild of the pass table checks every plume on a landfill** and writes the ones with no
  usable pass to a table of their own, with one reason each.
- **Most reasons are how the rules work:** cloud, only part of the landfill in view, or a kind of
  scene the project does not count yet.
- **One is a warning:** no scene on file that day holds the plume, so a list of scenes may be
  missing.
- **A scheduled run that gets this warning holds its copy back as a draft**, so the review site
  keeps the previous one until someone has looked. Nothing else stops.

## What we learned

- **Today no plume is missing a scene.** Of 657 plumes on a landfill, 17 are on a pass that does
  not count: 10 too cloudy and 7 with only part of the landfill in view.
- **The check would have caught the December gap.** Run on the downloads as they stood on
  December 29, it reports the same 81 plumes on 12 landfill-days.
- No pass, plume count or estimate changes.

## Still to do

- Rebuild the pass table once in the main copy of the project, so the new table is written.
- If a plume ever has a good reason for having no scene, the check needs to learn that case,
  or every later scheduled run will hold its copy back.
