# 0065: Every landfill that reports to EPA is matched to its EPA facility, in one place

- **Status:** accepted
- **Date:** 2026-12-31

## Context

One of the project's three questions is how its estimates compare with what operators report to
EPA under the Greenhouse Gas Reporting Program (GHGRP, subpart HH, landfills). Only 4 of the 52
landfills were matched to an EPA facility, so the comparison could not be made for the rest.

What was checked on 2026-12-31, by live calls to EPA's Envirofacts service:

- `pub_dim_facility` lists every California facility for 2010 to 2023. 123 of them reported
  subpart HH in at least one year. A second table, `HH_SUBPART_LEVEL_INFORMATION`, holds rows for
  the same 123 and no other California facility.
- 32 of the 123 belong to 31 of the project's landfills. Asking about 2023 alone would have
  missed 9 landfills whose reports had ended by then (Shoreline was
  already known).
- EPA lists Clover Flat twice: 1006557 for 2010 to 2014 and 1013696 for 2019 to 2023, with the same
  name, address and EPA registry id. No year is in both.
- EPA's coordinates can move between years. Altamont's and Kirby Canyon's are inside the outline
  until 2014 and 3.1 km and 7.6 km away from 2015. The address is the same throughout.
- `sites.csv` has a `ghgrp_facility_id` column that was never filled, and the website read it, so no
  landfill's page showed an EPA number.

## Options considered

1. **Match by name only.** Rejected: names repeat and change hands.
2. **Fill `sites.csv` as well as the crosswalk.** Rejected: two places could disagree, and the
   column has room for one id, while Clover Flat has two.
3. **Keep the match in the crosswalk only** (chosen).

## Decision

- **Rule for a match.** EPA's name agrees with the landfill, and so does either its street address
  (the one CalRecycle gives) or its coordinates in at least one reporting year (inside the outline,
  or within 500 m of it). A name alone is not a match.
- **Where it is written.** `data/registry/operator_crosswalk.csv` has a line for every landfill. An
  id there means the match met the rule; the note says on what basis and when. No `confirmed` column is
  added, because no weaker match is recorded. A landfill with no reporter has a blank id and a note of
  what was searched. A landfill may have two lines when EPA lists it under two ids.
- **`sites.csv` stays blank** in that column. Building the registry stops if it is filled, and the
  website takes the number from the crosswalk.
- **Gaps with no explanation are named.** `mw validate operator` lists each landfill and year that
  has no written explanation under "Not yet explained", prints the same list, and fails. No
  explanation is written here for the newly matched landfills, because none has been worked out.

## Consequences

- 31 landfills have operator-reported methane, 379 landfill-years from 2010 to 2023. EPA's t CO2e is
  25 times its own tonnes of methane in every one. The conversion factor stays marked unconfirmed in
  `config/impact.yaml` until it is checked against EPA's documentation.
- The detail figures of ADR 0031 now cover the same 31 landfills. In 364 of the 365 landfill-years with
  a gas collection system, the reported total is the result of equation HH-6 or HH-8, as the rule
  requires. In EPA's figures for Foothill in 2014 it is neither (2,736 t, against 365 t and 153 t). The
  figures are shown as EPA publishes them, and the caveat beside them names that year. Billy Wright
  reports no gas collection system, so it has only the total and the modelled generation.
- 21 landfills have no reporter: Acme Fill, Aerojet, Annapolis, Berryessa, Bonzi, Burlingame, Casa
  Grande, Corral Hollow, Dixon Pit, EchoWater, French Camp, Harney Lane, Healdsburg, Hillside, L and
  D, Rio Vista, Third Avenue, UC Davis, West Marin, Zanker Material and Zanker Road. That says nothing
  about whether they emit.
- **The official fit still passes** the comparison: it holds the five studied landfills only.
- **The screening fit does not pass.** 12 landfills can be compared for 2022 and 2023. 16 of the 24
  landfill-years fall outside the model's range, and 13 have no explanation: Altamont, Kiefer and
  Redwood (both years) and Kirby Canyon (2022), where the model is below the report; Forward, Hay Road
  and Yolo Central (both years), where it is above.
- Foothill and North County have an estimate, but their reports end in 2020, before the estimates
  begin, so they are not compared.
- **Weakest matches.** Seven of the matched landfills have only a provisional circle for an outline
  (All Purpose, American Canyon, Contra Costa Sanitary, Geer Road, Sacramento City, Sunnyvale and West
  Contra Costa; Shoreline, matched earlier, has one too). For six of them the match rests on that circle;
  EPA's point is 2 to 720 m from CalRecycle's. West Contra Costa's point agrees in three of its six
  years.
- The site trait "reports to EPA" is now true for 31 landfills instead of 4. No named fit uses it.
- No database migration, no new source and no refit.
