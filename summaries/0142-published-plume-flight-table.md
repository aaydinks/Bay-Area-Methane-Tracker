# PR #142: The published table of landfill plume flights

**Status:** merged 2026-12-31 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/142)

## In one sentence

A landfill's page can now show what a 2024 study in the journal Science recorded there: the days
aircraft flew over, the days they saw a methane plume, and the average plume rate.

## Why it was needed

- **The owner asked for a fuller record of each landfill.** This one was worked out by the
  study's authors, reviewed by other scientists and published.
- **It gives the project something to check itself against.** The study used the same flights as
  this project's estimate for 2017 to 2022, but did its own calculations.

## What it adds

- **A download step** for the study's table, which the US EPA hosts. It compares the table's three
  sheets with each other and stops if they disagree.
- **A match list** from EPA's facility numbers to 12 of the project's landfills, each checked by
  name and by address or location.
- **A section on the landfill's page,** "A published study's plume flights". It says that the rates
  are for plumes only, not the whole landfill. If the study does not list a landfill, it says that
  aircraft may still have flown over and seen nothing.
- **A comparison** of the study's table with this project's own count and estimate.
- **What it does not do.** These are flights the project already had, so they are not added to any
  count or estimate.
- **Decision record 0066.**

## What we learned

- **The two records agree on the days.** Nearly every day with a plume is in both.
- **This project's estimates for the earlier period run higher than the study's averages.** At the
  four landfills that can be compared, the study's average is inside the project's 90% range at
  three and a little below it at the fourth.
- **Two likely reasons.** The project adds up all the plumes seen at once, while the study appears
  to average those close together. And some plume rates come from two rounds of processing that
  give different answers.
- **The table may not be free to republish.** EPA's licence covers data that EPA produced, but EPA
  says another group, Carbon Mapper, produced these rates. So the figures appear on the review
  site only and are not kept in this repository.

## Still to do

- **Load the data** in the main checkout; the next review copy then shows it.
- **Ask EPA and Carbon Mapper** whether the figures may be shown to the public.
- **Decide whether plumes seen at once should be added up or averaged.** This matters for the
  current estimates too.
- **Decide which round of processing** the earlier estimate should use.
