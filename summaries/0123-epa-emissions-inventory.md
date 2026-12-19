# PR #123: Each landfill's record in EPA's national emissions inventory

**Status:** merged 2026-12-19 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/123)

## In one sentence

A landfill's page can now list the air pollutants in EPA's National Emissions Inventory for
its own facility record, as the state submitted them, and this list can appear on the public
site.

## Why it was needed

- **The owner asked for more pollutants.** The state's own inventory lists (PR 98) are useful,
  but the state's terms do not clearly allow them to be republished, so they stay in the
  private review copy.
- **EPA publishes a national version.** Every three years EPA gathers the same kind of figures
  from state agencies into the National Emissions Inventory. EPA's terms allow reuse for
  non-commercial and educational work, so these figures can be shown publicly.
- **EPA's other pollutant list was untested.** The owner also asked whether any landfill files
  reports to the Toxics Release Inventory.

## What it adds

- **A new step** that downloads EPA's facility file for the newest inventory, 2023. It needs no
  login and keeps only California's rows.
- **A match list** that says which inventory record belongs to which landfill, and why. A match
  counts only where the record is the state record already matched to the landfill by its
  street address. A match by name or place waits for a person to check it and is not shown.
- **Two short lists on the landfill's page**, for 2023:
  - six common air pollutants, in short tons a year: organic compounds that form smog, carbon
    monoxide, nitrogen oxides, sulfur dioxide and two sizes of particles;
  - seven other substances that most landfill records list, such as vinyl chloride and hydrogen
    sulfide, in pounds a year.
- **Only the state's own figures.** EPA fills gaps with its own estimates, some made from a
  landfill's reported methane and standard gas mixes. Those are not the landfill's figures, so
  they read "not listed". Nothing is ranked, coloured, compared with a standard or drawn as a
  trend.

## What we learned

- 36 of the 52 landfills have an inventory record. 25 are confirmed, including Newby Island,
  Acme Fill, Sonoma Central and Potrero Hills. The other 11, including Shoreline, wait on a hand
  check.
- More than a third of the inventory's figures for these landfills were made by EPA, not submitted
  by the state. The pages leave them out.
- The organic compounds figure leaves out methane by EPA's definition, so it says nothing about
  the methane this project estimates.
- One landfill, Forward, files Toxics Release Inventory reports. They list metals placed in the
  landfill and no release to air for 2023 to 2025, so nothing was built for that inventory.
- The 2023 figures are not the state's 2024 figures repeated: few toxic figures are the same.

## Still to do

- Check by hand the 11 matches made by name or place.
- After the merge, run `mw ingest nei` in the main checkout so the next copy of the site carries
  the lists.
- Find out whether the state's warning that its toxic figures may be a few years old also
  applies to what it sends to EPA.
