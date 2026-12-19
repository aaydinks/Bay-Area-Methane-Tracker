# 0055: The public site shows every landfill in both regions

- **Status:** accepted
- **Date:** 2026-12-19

## Context

0021 limited the public site to the five Bay Area landfills studied in depth. The other 47
landfills (28 in the Bay Area, 19 in the North Valley) were shown only on the review copy, and
0021 said they would become public after a review window with operators and air districts.

The review address has been open to anyone with the link since 2026-12-03, so the wider map was
already readable. On 2026-12-19 the owner decided the public map should show all 52 landfills,
without waiting for the review window.

## Options considered

1. **Keep the five until the review window closes.** The plan in 0021. The public map stays far
   smaller than the review map that anyone can already open.
2. **Open the 28 other Bay Area landfills only.** Keeps the North Valley back.
3. **Open both regions and both tiers** (chosen by the owner).

## Decision

- `config/public_scope.json` allows the regions `bay-area` and `north-valley` and the tiers
  `pilot` and `screen`.
- Nothing else about the gate changes. The stamp on every row, the database policies, the web
  build's filter and the public-output check all stay, and all read the same file.
- What a source's terms hold back is unchanged: sources not confirmed in `config/data_terms.yaml`
  stay on the review copy, and Carbon Mapper stays display-only (0017).
- Figures for the 47 screened landfills come from the screening fit and are marked provisional;
  each page says which fit a figure comes from (0021, 0025).

## Consequences

- The public site shows estimates from the screening fit for the first time. No operator or air
  district has reviewed them. Review comments, when they come, go out as an update.
- Plumes in the North Valley appear on the public map, as dots without rates.
- When this was decided the county lines on the map covered the nine Bay Area counties only, and
  `mw publish boundaries` stopped because the outline file had no North Valley county. The five
  outlines were added the same day, so the command loads all fourteen.
- A copy built before this change keeps its old stamp, so a new copy has to be built and made
  public for the wider map to appear.
