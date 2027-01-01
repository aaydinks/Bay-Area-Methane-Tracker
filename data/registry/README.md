# Site registry

Hand-curated inputs. These are the only data files tracked in git.

| File | Contents |
|---|---|
| `sites.csv` | One row per landfill: attributes, tier (`pilot` / `screen`), known neighbor sources |
| `sites.geojson` | Boundary polygons, keyed by `site_id`; pilot sites also get `working_face` and `closed` parts. `polygon_source` in `sites.csv` says where each outline comes from. Four pilots (Newby Island, Acme Fill, Sonoma Central, Potrero Hills) have the outline CalRecycle's staff drew from permit maps (LandfillBoundaries layer, data as of September 2021), in place since 2026-11-22. **Shoreline still has a provisional 500 m circle** around the CalRecycle SWIS point: the layer has no outline for it. Of the 28 Bay Area screening sites, 14 have CalRecycle's drawn outline (data as of September 2021) and 14 a provisional 750 m circle. Of the 19 North Valley screening sites, 11 have a drawn outline and 8 a circle |
| `checks.csv` | Dated checks: air district inspections and notices, operator repairs (with a `repair_kind`), CARB plume notices. **Every row cites a source document** (order, notice, monitoring report, operator log). An official title goes in `source_doc_title`; `description` is in the project's own words. `regulator` says who issued the record (see below) |
| `operator_crosswalk.csv` | Maps `site_id` to EPA GHGRP and CARB reporting IDs. `mw ingest ghgrp` and `mw ingest ghgrp-detail` pull EPA figures only for the landfills with a GHGRP id here. Every landfill has a line. An id is entered only when EPA's name agrees and so does its street address or its coordinates (inside the outline or within 500 m); a match by name alone is not entered (ADR 0065). `notes` gives the basis, or what was searched when there is none, and the date. Clover Flat has two lines, because EPA lists it under two ids for different years. This is the only place the id is written: leave `ghgrp_facility_id` in `sites.csv` blank |
| `operator_gap_notes.csv` | One written explanation for each year in which a landfill's reported methane falls outside the model's 90% range (`site_id`, `year`, `explanation`). `mw validate operator` fails while a gap has none. An explanation gives possible reasons in plain words and no figure from the model; it is not a claim that either figure is wrong |
| `webfire_crosswalk.csv` | Maps `site_id` to the facility name and city under which EPA's WebFIRE report search lists a landfill's twice-yearly reports (`mw ingest webfire`). A landfill listed under two names has two rows. `confirmed` is `true` only once a person has checked the match against the report itself; a landfill with no listed report, or whose listed name is not clearly the landfill, has a blank facility and the reason in `notes` |
| `notices_crosswalk.csv` | Maps `site_id` to the site number (and the name and address) under which the Bay Area Air District's public table of notices lists a landfill (`mw ingest notices`, ADR 0032). A site number belongs to one landfill; a gas or energy plant at the same address has its own and is not matched (it is named in `notes`). `confirmed` is `true` only when the district's street number and street are CalRecycle's address for the landfill. A landfill with no notice in the table has a blank site number, unless EPA's ECHO gives it one (then `confirmed` is `false`) |
| `echo_crosswalk.csv` | Maps every `site_id` to the air programme id (`air_id`) and registry id under which EPA's ECHO lists a landfill's Clean Air Act records (`mw ingest notices`, ADR 0032). A landfill may have more than one programme id (its own permit, and a record EPA opened for an inspection). `confirmed` follows the same address rule. `shared` is `true` when the id's registry record also holds a neighbouring plant, or sits at an address shared with one, so a record under it may concern the neighbour; `notes` names the neighbour |
| `carb_facility_crosswalk.csv` | Maps `site_id` to one facility record in CARB's emission inventory, by CARB's county number, air basin, district and facility id (a facility id is assigned by its district, so all four are needed). `mw ingest pollutants` pulls only these records. `confirmed` is `true` only where the street number and street name on CARB's record are those CalRecycle gives for the landfill (a direction letter, a street-type abbreviation, the town name or a one-letter spelling of the street may differ, as Mecham and Meacham do for Sonoma Central). A landfill with no record, or whose candidate record covers more than the landfill or is not clearly the landfill, has a blank id and the reason in `notes`. Separate records at the same address, such as an energy plant, are named in `notes` and never added in |
| `nei_facility_crosswalk.csv` | Maps `site_id` to one facility record in EPA's National Emissions Inventory, by its EIS facility id and the state agency's facility id as the inventory writes it (for California, CARB's county, basin, district and facility id run together). `mw ingest nei` reads only these records and writes figures only for confirmed rows. `confirmed` is `true` only where the record carries the key of a CARB record matched to the landfill by address, in `carb_facility_crosswalk.csv` or, for a Bay Area record, in `echo_crosswalk.csv` under the air district's site with the same number; `mw ingest nei` checks this. A match by name or place is kept with `confirmed` false, waits on a hand check and is not shown. EPA's own landfill estimate records (no agency id) and separate records at the same address are named in `notes` and never added in |
| `geotracker_crosswalk.csv` | Maps every `site_id` to one GeoTracker land disposal record (`global_id`), with the record's name and street as the State Water Board's file wrote them when the match was made (`mw ingest geotracker`, ADR 0052). A record belongs to one landfill. `confirmed` is `true` only where the record's street number and street name are those CalRecycle gives for the landfill (the same allowances as for CARB's records); every other line is a match by name and place, awaiting a hand check, and gives no figure. A confirmed record whose name or street in the file later changes gives no figure until it is checked again. Separate records at the same address are named in `notes` and never added in |
| `climate_trace_crosswalk.csv` | Maps every `site_id` to the Climate TRACE source (`ct_source_id`, `ct_name`) for the landfill (`mw ingest climate-trace`, ADR 0053). `status` is `confirmed` where the source's point lies inside the landfill's outline, the names agree once generic words such as landfill, sanitary or disposal are dropped, and no other source or landfill claims the match; each run checks the rule again. `confirmed-by-hand` is for a match a person has checked against the source (say why in `notes`); it is not checked against the rule again. Only these two are shown. `check` means a source is near but the rule does not hold (outside the outline, names differ, or one source fits two landfills); it awaits a hand check and is not shown. `none` means no Climate TRACE landfill lies within 3 km. Each run writes what the rule would say now to `data/interim/climate_trace/suggested_crosswalk.csv` |
| `screening_overrides.csv` | Landfills where a person overruled the screening rule, one per row: `swis_number`, `include` (`yes` or `no`) and the reason. `mw sites screen` reads it |
| `whole_site_flights_crosswalk.csv` | Maps the name each publication of whole-landfill flights uses to a `site_id`, or gives the reason there is none (`mw ingest whole-site-flights`, ADR 0058). Lists every name in the four documents; a name it lacks stops the step. `confirmed` is true once a person has compared the match and that landfill's flights with the document. |
| `whole_site_flights_guha.csv` | Table S4 of Guha et al. 2020 (Supporting Information, pages S22 and S23; doi 10.1021/acs.est.0c01212.s001; CC BY-NC 4.0), in the order printed, with the landfill names keyed by hand because the PDF's text loses them. The step compares every row with the PDF. `confirmed` is true once a person has checked the row. |
| `published_flights_crosswalk.csv` | Maps 12 landfills to the EPA facility number under which the published table of plume flights lists them, with the name and address in EPA's facility record (Envirofacts `pub_dim_facility`, read 2026-12-31) (`mw ingest published-flights`, ADR 0066). `confirmed` is `true` where the name agrees and either the street address is the one CalRecycle gives or EPA's point is inside the outline. Each run checks every match against the plumes' own points. A test keeps the numbers in step with `operator_crosswalk.csv` |

Blank fields in `sites.csv` are filled from permits and air district records; do not fill them from memory.
The screening tier is proposed by `mw sites screen` and enters this folder only after a hand review.
The Bay Area screening rows were reviewed and added on 2026-11-21. Their names and ids are short forms chosen by hand; `notes` keeps the name CalRecycle uses. Their `city` is the city in CalRecycle's address (EPA's city for American Canyon). `operator`, `ghgrp_facility_id` and `neighbors` are blank until each is checked.
The North Valley screening rows were reviewed and added the same day, by the same rules. Yolo County Central's `city` is EPA's (Woodland), because CalRecycle's address names none; UC Davis has none in either source and is blank. One permitted unit was left out by the owner and is recorded in `screening_overrides.csv`: the Aerojet Waste Consolidation Unit (34-AA-0240), which CalRecycle lists as planned.

## Identifying columns in `sites.csv`

| Column | Rule |
|---|---|
| `region` | The project region of the site's county (`config/project.yaml`). `mw sites build` works it out from `county` and stops if this column says otherwise, or if the county is in no region |
| `swis_number` | CalRecycle's site number, in the form `43-AN-0003`. No two sites may share one. The five pilots' numbers come from `datasets/calrecycle/swis_pilot_sites.csv`, checked against CalRecycle on 2026-10-17 |
| `air_district` | **Leave blank until a person has checked it with the district.** While blank, the build reads the district from CARB's outlines (`datasets/boundaries/air_districts.geojson`, as of March 2004): the district that holds most of the site's outline. That value is marked unconfirmed. Once checked, write CARB's name for the district here (for example `Bay Area`); the build then marks it confirmed and uses it even where the old outline disagrees |
| `district_facility_id` | The site's facility number at its air district, from permits (this column was `baaqmd_facility_id`) |

`mw sites build` lists any site within 500 m of a district edge, or in no district outline, so those are checked first.

## The `regulator` column in `checks.csv`

Sites fall under several air districts, so each record says which regulator it came from.

- **An air district inspection or notice** must name its district, by the same CARB name
  `air_district` uses (`Bay Area`, `Sacramento Metro`, `San Joaquin Valley Unified`,
  `Yolo-Solano`, `Northern Sonoma`). Take it from the document.
- **It must be the district the site sits in.** `mw publish build` stops when a record names
  another district than its site's, or names none. If the document is right and the site's
  district is wrong, correct `air_district` in `sites.csv`.
- **Other records** (operator repairs, CARB plume notices, other) may leave it blank, or name the
  body that issued the record.

The website builds a record's label from its site's district ("Sacramento Metro AQMD
inspection"), which is why the two have to agree. The column itself is not published.

## Entering a proposed record from a report to EPA

`mw repair propose` writes `data/interim/webfire/proposed_checks.csv` (ADR 0030). Nothing in it is a
check until a person has compared it with its report. For each proposal you want to enter:

1. If `match_confirmed` is `false`, first check that the report's address is this landfill's.
2. Open `source_url`. It downloads EPA's zip of the filing; open the spreadsheet and the sheet named
   in `source_page`.
3. Find the rows: the wells installed, or the readings found, between `first_date` and `last_date`.
   Check that the dates and `report_rows` agree, and for a survey that `date_end` is the last end date.
4. Copy only the first 14 columns (up to `entered_on`) into `checks.csv`. Fill `entered_on` with
   today's date, and `source_doc_title` if you want the report's own title. Edit the dates if the
   report says otherwise. Never paste the evidence columns; the build refuses them.

A pasted row appears on the website's checks page at the next publish.

## Entering a proposed record from an agency

`mw repair propose` also writes `data/interim/notices/proposed_checks.csv` (ADR 0032): the air
district's notices, and the inspections (and, outside the Bay Area, the notices) that EPA's ECHO
lists. The same rules apply:

1. If `match_confirmed` is `false`, first check that the record's address is this landfill's. If
   `may_concern_neighbour` is `true`, check that the record concerns the landfill and not the
   neighbouring plant named in `echo_crosswalk.csv`.
2. For a notice from the air district's table, open `source_url` and type each number in
   `record_ids` into the table's Search box. For an ECHO record, open `source_url` (ECHO's report for
   the facility) and find each record in `record_ids`.
3. Check the dates. A notice is dated the day it was issued; what it concerns may be earlier. ECHO
   dates an inspection by the day it was finished.
4. Copy only the first 14 columns into `checks.csv`, as above. The district's own formal name for a
   notice may go only in `source_doc_title`.

## Entering a proposed record from CARB's satellite plume notices

`mw repair propose` also writes `data/interim/calsmp/proposed_checks.csv` (ADR 0034): each plume
that CARB's satellite methane programme told an operator about, at a landfill in the registry.
**Hold these until CARB confirms that its file may be used on another website, or the owner
decides otherwise:** the checks page publishes every row of `checks.csv`, and CARB's terms are
not confirmed. Then the same rules apply:

1. Open `source_url` (CARB's dashboard), go to its Data Table page and find each emission event in
   `record_ids`. Check that the source is this landfill and the day the plume was seen.
2. The record is dated by the day the plume was seen. CARB's public file gives no date for the
   notice or for any repair, which is why `date_confidence` is `week`.
3. Copy only the first 14 columns into `checks.csv`, as above. Never copy a plume's rate or name
   from the dashboard: those are Carbon Mapper's values and are display-only (ADR 0017).
