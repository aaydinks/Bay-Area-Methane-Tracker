# PR #122: Climate TRACE's model of each landfill, shown as another group's figures

**Status:** merged 2026-12-19 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/122)

## In one sentence

A landfill's page can now show Climate TRACE's modelled methane and two other pollutants for
the landfill, in a section of its own that says plainly these are another group's estimates. For
now they appear on the review site only.

## Why it was needed

- **The owner asked for more data and more pollutants** for each landfill.
- **Climate TRACE publishes a model of every landfill it knows of.** It is a coalition of
  research groups. Its figures are free to share with credit (licence CC BY 4.0).
- **It is a different kind of figure.** It is neither a measurement nor this project's
  estimate, so it needs its own place on the page and clear wording.

## What it adds

- **A download step.** It reads Climate TRACE's public data service for the newest full year of
  its current release (release v5.13.0, year 2025). It keeps three figures, in tonnes a year:
  - methane;
  - non-methane volatile organic compounds (NMVOC);
  - fine particles (PM2.5).

  It also keeps Climate TRACE's own confidence label for the methane figure.
- **A match list** of the project's 52 landfills to Climate TRACE's records. A match counts only
  when Climate TRACE's point lies inside the landfill's outline and the names agree. Weaker
  matches wait for a person to check them and are not shown.
- **A section on the landfill's page,** "Another group's model of this landfill". It opens by
  saying whose figures these are. It names the year and the release, and gives the credit line
  and a link to the landfill's page at Climate TRACE.
- **What it does not touch.** The figures are not part of this project's estimate, its model,
  its comparison with operators' reports or any ranking.
- **Decision record 0053.**

## What we learned

- **28 of the 52 landfills match.** Another 13 have a nearby record that needs a hand check, and
  11 have no Climate TRACE landfill within 3 km.
- **Two of the five studied landfills match:** Newby Island and Sonoma Central. Acme Fill and
  Potrero Hills have points just outside their outlines. Shoreline's nearest record is a
  different landfill.
- **The other two pollutants add little.** Climate TRACE works out NMVOC and fine particles as a
  fixed share of its methane figure, the same share at every California landfill. Each figure
  says so.
- **For landfills that report to EPA, Climate TRACE starts from the operator's own figure.** It
  repeats the last reported year in later years. Where both figures exist, one landfill's
  Climate TRACE figure equals the operator's in every year, and another's is a steady 1.8 times
  it. So an agreement with the operator is not an independent check.
- **Climate TRACE scales some estimates to plumes seen from aircraft and satellites,** including
  Carbon Mapper's, and does not say which landfills. Carbon Mapper's data may only be displayed
  in limited ways, so the whole source stays on the review site for now. Its licence alone would
  allow publishing.

## Still to do

- **Load the data:** run `mw ingest climate-trace` in the main checkout. The next review copy
  then shows the figures.
- **Check the 13 doubtful matches by hand.**
- **Ask Climate TRACE which landfills it scaled to plumes,** and settle which confidence label
  applies to fine particles (its method and its data disagree). With that answer the source can
  go public.
- **Rerun after each monthly release.**
