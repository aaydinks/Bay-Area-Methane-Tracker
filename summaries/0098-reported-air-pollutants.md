# PR #98: Each landfill's reported air pollutants

**Status:** merged 2026-12-04 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/98)

## In one sentence

A landfill's page can now list the common air pollutants and a short set of toxic substances
that its own air permit record reports to the state, for one year, in the state's own units.

## Why it was needed

The project's owner asked to look beyond methane and carbon dioxide to air pollutants.
Landfills hold air permits, and every year their local air district reports each permitted
site's emissions to the California Air Resources Board (CARB). Those figures are public, but
they sit in a search tool that most readers would never find, under a company name rather
than the landfill's name.

## What it adds

- **A new step, `mw ingest pollutants`**, that downloads, for each landfill, the one record in
  CARB's emission inventory that belongs to it, for the newest year CARB offers (2024).
- **A hand-made match list**, `data/registry/carb_facility_crosswalk.csv`, that says which CARB
  record belongs to which landfill and why. A match counts as checked only when CARB's street
  address is the landfill's address on file. Records for neighbouring businesses at the same
  address, such as a gas-to-energy plant or a compost yard, are named but never added in.
- **Two short lists on the landfill's page**, one for the year:
  - seven common air pollutants (organic gases, carbon monoxide, nitrogen oxides, sulfur
    oxides and two sizes of particles), in short tons a year;
  - eight toxic substances that nearly every landfill record lists, such as hydrogen sulfide
    and benzene, in pounds a year.
- **Plain wording about whose figures they are.** The page says these are the figures the air
  district reported for that record, worked out by calculation or measurement, and not
  measurements by the state or by this project. It repeats CARB's own warning that the toxic
  figures may be a few years old and are best read as upper values. A pollutant the record does
  not list reads "not listed", never 0. Nothing is converted, ranked, coloured, compared with a
  standard or drawn as a trend. No health-risk figure is downloaded.
- **A check against the Bay Area Air District's own 2024 list.** For every Bay Area record,
  the step compares CARB's toxic figures with the district's workbook. They all match, so the
  district's list is not shown as a second table.

## What we learned

- 35 of the 52 landfills have a CARB record of their own. 25 of those matches are confirmed by
  address, including four of the five landfills studied in depth. Shoreline's record is under
  another street address and waits on a hand check.
- Seventeen landfills have no record of their own. Most are small or closed. A few share one
  with something bigger, such as a whole factory or treatment plant, and some have two records
  that could fit.
- CARB's total organic gases include methane, so for a landfill that figure is mostly methane.
  The page says so, but it does not compare that figure with the project's methane estimate.
- Neither CARB's nor the air district's terms clearly allow these figures to be republished.
  Until they say yes, the lists appear only in the private review copy. A public page now leaves
  such a source out entirely rather than saying no figures are on file.

## Still to do

- Ask CARB's emission inventory staff, and the air district's webmaster, whether the figures
  may be shown with credit.
- Check the ten matches made by name, and settle the five landfills with a possible record
  named in the match list.
- After the merge, run `mw ingest pollutants` in the main checkout so the next review copy
  carries the lists.
