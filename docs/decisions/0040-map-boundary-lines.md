# 0040: County and air district lines on the map: public scope, confirmed terms, simplified for display

- **Status:** accepted
- **Date:** 2026-12-05

## Context

Since November the map has had a layer for county and air district lines, with a toggle and a key
entry, but nothing was loaded into the database table it reads (`public.boundaries`, migration
0002). The outlines are committed in `datasets/boundaries/`.

That table is unlike the others:

- It has no publication and no scope column ("Not tied to a publication"), and the public key
  reads every row (`boundaries_public_read`, migration 0003). Every build of the site draws every
  row, the public build included.
- No migration may be added for this step.

What was checked on 2026-12-05:

- **Census terms.** Chapter 1 of the Census Bureau's TIGER/Line documentation: "Copyright
  protection is not available for any work of the United States Government (Title 17 U.S.C.,
  Section 105). Thus, you are free to reproduce census materials as you see fit." It asks that
  the Census Bureau be cited.
- **CARB terms.** The district layer's own metadata gives its access and use constraints as
  "None." CARB's Privacy & Conditions of Use (effective 2026-06-25) "ask you not to lift
  information from this site for placement on another website" and do not say which of CARB's
  sites they cover. The project already treats those conditions as unsettled for two other CARB
  sources.
- **Size.** The Bay Area district outline has 22,619 points. A coverage simplify at 100 m (the
  counties' tolerance) cuts it to 3,747 points but moves the line up to 332 m. At 50 m it keeps
  6,978 points (152 KB in the map file) and moves at most 92 m. One screened landfill is 0.4 km
  from the line.

## Decision

1. **One command.** `mw publish boundaries` lists the lines it would load (id, kind, name,
   points, bytes, and for a simplified line the largest move) and the size of the map file. With
   `--apply` it deletes every county and district row and inserts the new ones in one
   transaction, so running it again gives the same rows and a narrower selection removes the
   rest. It touches no other table.
2. **Public scope only.** It takes the counties and `carb_districts` of the regions in
   `config/public_scope.json`, as listed in `config/project.yaml`. If a region in scope has no
   outline in the committed files, it stops instead of loading part of it. North Valley lines
   wait until the scope is widened (the county file must then be rebuilt for those counties) or a
   migration gives the table a scope column.
3. **Confirmed terms only.** A file loads only when its source in `config/data_terms.yaml` is
   confirmed and publishable: `census-boundaries` (confirmed) and `carb-air-districts` (not
   confirmed). There is no override flag; turning the district line on is an edit to that file.
   When this was decided the command loaded the nine Bay Area county lines (86 KB). Since
   2026-12-19 the scope holds both regions (0055) and it loads fourteen county lines (145 KB).
4. **Simplified for display only.** District outlines are simplified here with a 50 m coverage
   tolerance in UTM zone 10N, so shared edges stay shared. A line that would move more than 150 m
   is refused. The committed full-detail files are not changed; the registry still reads them.
   County outlines are loaded as they are in their file, already simplified.
5. **The map says what it shows.** The toggle and key name only the kinds of line that are
   loaded ("County lines" today). A note under the key says the lines are for reference only and
   names their sources. When district lines are loaded it says they are as of March 2004 and should
   be checked against the current district. The sources also join the map's credit line.
6. **Reference only.** Nothing joins a landfill to a line, and no page says who regulates what
   beyond PLAN section 16.7.

## Consequences

- The public map shows county lines with the Census credit after the next site build. The
  district line appears only after CARB's terms are confirmed in `config/data_terms.yaml` and the
  command is run again.
- The footer and the data page credit the two new sources after the next `mw publish push`, which
  is what writes `data_terms` to the database.
- A district's `as_of` is stored as 2004-03-01 because the column is a date; pages show only the
  month. County rows carry no `as_of`, because no date for the lines is stated beyond the 2025
  vintage.
