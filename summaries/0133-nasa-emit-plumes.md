# PR #133: NASA's own list of methane plumes can now count, once per plume

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/133)

## In one sentence

NASA's reviewed list of plumes from its EMIT instrument can now feed the estimates, but NASA's file
for each plume still has to be downloaded, and that needs a new login token.

## Why it was needed

- **NASA had looked, and the project ignored the answer.** EMIT is an instrument on the
  International Space Station. The estimates used only Carbon Mapper's copy of its plumes, which
  ends in August 2025. Later passes all read "no plume", even where NASA listed one.
- **NASA's list had shrunk** from 43 plumes to 18 in the project's area, and nobody knew why.

## What it adds

- **A record of what NASA took back.** A plume NASA no longer lists is kept on file with the date
  it was last seen, but is not counted or shown.
- **A step that reads NASA's emission rates,** exactly as NASA gives them.
- **A rule for which landfill a plume belongs to.** NASA draws an outline and does not say where the
  plume starts, so the outline has to touch the landfill or come within 500 m of it. If another
  known source is that close too, the plume is not assigned.
- **A rule against counting twice.** Where Carbon Mapper already has the plume, its record stands.

## What we learned

- **NASA deleted the 25 plumes on December 2, 2026,** twelve days after adding them. We found no
  reason given.
- **NASA's files could not be read.** The project's login token expired on December 16. So no pass
  and no estimate changes yet.
- **At most four passes can change:** three at Forward (June 22, 2023; June 15 and August 22, 2025)
  and one at Kiefer (April 18, 2026). Eleven of the other plumes repeat ones Carbon Mapper has, and
  three are far from any landfill.
- **NASA often gives no rate.** Six of the seven files saved in October have none.

## Still to do

- **Make a new NASA Earthdata token,** then download the files and rebuild the tables.
- **Decide what a plume with no rate should mean.** Today its pass still counts as "looked and saw
  nothing", for NASA's plumes and Carbon Mapper's alike. That is not right, and fixing it would
  change the estimates.
- **Ask NASA, or check its notices by hand,** why the 25 plumes were removed.
