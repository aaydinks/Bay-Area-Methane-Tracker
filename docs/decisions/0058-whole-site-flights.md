# 0058: Published flights that measured a whole landfill are listed beside the estimate, never in it

- **Status:** accepted
- **Date:** 2026-12-30

## Context

The owner asked for more data on each landfill, to be more certain about each one. This
project's estimate is methane above a floor, seen by instruments that image plumes. Between 2016
and 2021 a small aircraft also circled many of the same landfills and measured each one's
**whole** emission on the day, with an uncertainty (an airborne mass balance). That is a second,
independent measurement by another method.

Four documents list such flights. All were fetched and read on 2026-12-30:

| Key | Document | Landfill flights listed | At landfills in the registry |
|---|---|---|---|
| `guha-2020` | Guha et al. 2020, Environ. Sci. Technol., Supporting Information, table S4 ([file](https://ndownloader.figshare.com/files/23987261)) | 34 | 34 |
| `16RD018` | Scientific Aviation's report to CARB, table 1 ([PDF](https://ww2.arb.ca.gov/sites/default/files/classic/research/apr/past/16rd018.pdf)) | 30 | 16 |
| `16ISD006` | Slides of the Cal Poly study for CalRecycle and CARB ([PDF](https://ww2.arb.ca.gov/sites/default/files/2021-03/lfg-emissions-ppt-calpoly-16isd006.pdf)) | 24 | 4 |
| `18RD032` | Scientific Aviation's report to CARB, table 1 ([PDF](https://ww2.arb.ca.gov/sites/default/files/2021-05/CARB%20Final%20Final%20Summary%20Report_2021_ADA.pdf)) | 130 | 58 |

- **Units.** All four give methane in kilograms an hour (written kg/h, kg/hr or kg h-1), so the
  conversion to kg/hr is a factor of 1.
- **Uncertainty.** Each flight has a plus-or-minus figure. The two Scientific Aviation
  reports say it combines the uncertainty of the average at each height. None is this project's 90% range.
- **Flights not to use.** 18RD032 marks a flight with one asterisk when it "was attempted but was
  not completed and should not be used for quantitative purposes". Two asterisks mean only that
  some gas was below its detection limit, often ethane, and the methane figure stands.
- **Terms.** The publisher's record of the Guha file gives the licence CC BY-NC 4.0
  ([record](https://api.figshare.com/v2/articles/12674546)). The three reports state no licence.
  CARB's [conditions of use](https://ww2.arb.ca.gov/privacy-conditions-use) (effective
  2026-06-25) say "we ask you not to lift information from this site for placement on another
  website".

## Options considered

1. **Use the flights in the model**, as passes or as a prior. Rejected. They see the whole site,
   not plumes above a floor, and most are older than the project's window.
2. **One combined figure per landfill.** Rejected. A middle value made from both would carry
   figures with unsettled terms into an open row.
3. **Commit all the tables as keyed CSV files.** Rejected for the three reports: this repository
   is public, so that would republish them.
4. **List the flights beside the estimate, one list for each set of terms** (chosen).

## Decision

1. **One hand-run step, `mw ingest whole-site-flights`.** It downloads the four documents and the
   licence record into `data/raw/whole-site-flights/<pull>/` with a manifest. `--offline` rebuilds
   from the newest pull. The step stops, and writes nothing, if a document moved or changed its
   layout, or if the licence changed.
2. **Tables are read by code and checked against the same document.**
   - *16RD018:* the number, mean and spread of all landfill flights, and the mean of each landfill
     flown more than once, must match its table 2.
   - *18RD032:* the numbers of flights and landfills must be those it states. Every row must
     match the date, and the rate where one is given, in its text on that flight.
   - *16ISD006:* the two slides that show the table must agree.
   - *Guha:* the PDF's text loses which landfill a row belongs to. The names are
     keyed by hand, beside the figures, in `data/registry/whole_site_flights_guha.csv`. Every keyed row must equal
     the PDF's, in order, and the table's inventory column must be that landfill's figure in table
     S3.
3. **Names are matched in a file, never guessed.** `whole_site_flights_crosswalk.csv` lists every
   name each document uses, with a `site_id` or the reason there is none. A new name stops the
   step. So does a flight whose published point is more than 1.5 km from the matched outline. The
   Cal Poly slides withhold one landfill's name; it stays unmatched.
4. **One flight counts once.** Two documents that list the same landfill on the same day describe
   one flight. The row of the first document in the table above is kept, so the open one wins, and
   the flights table keeps the other with `repeat_of`. If the two differ by more than 1 kg/hr, the
   step stops.
5. **Two sources in `config/data_terms.yaml`.** `guha-2020-flights` is open under its licence.
   `carb-flights` (the three reports) is not confirmed, so it appears in review copies only. None
   of its figures is in this repository; the test fixtures use made-up ones.
6. **Measures per landfill and source,** in the existing `site_metrics` table: the number of usable
   flights and their years; the middle value and range, from two flights up; each flight's rate,
   uncertainty and document; and for the reports, how many flights were left out as not to be
   used.
   - The kind is `context`, the nearest of the three the table allows. The page shows them in
     a section of their own, "Flights that measured the whole landfill".
   - The section says that each figure is a whole-site total on one day, by another method and
     over other years, and is not comparable one to one with the estimate.
   - If 18RD032's text calls a usable figure an underestimate, its row says so.
7. **Nothing else reads them.** They are not a pass, a detection, an input of any fit, or part of
   the hold-out test, the operator comparison or a ranking.
8. **Every figure is `confirmed: false`** until a person has compared it with the document. The
   page says so. To confirm, set `confirmed` to true on the landfill's line in the crosswalk and,
   for Guha, on its rows in the keyed file.

## What the first pull holds

Pull `whole-site-flights-20261231T003553Z`: 112 flights at landfills in the registry. Leaving out
11 repeats and 9 flights the report says not to use, **92 usable flights at 16 landfills**, 34 of
them open.

| Landfill | Open (Guha) | Reports, review only | Usable flights | Left out as not to be used |
|---|---|---|---|---|
| Altamont | 6 | 5 | 11 | 1 |
| Foothill | 0 | 4 | 4 | 0 |
| Forward | 0 | 6 | 6 | 0 |
| Guadalupe | 1 | 1 | 2 | 0 |
| Keller Canyon | 8 | 5 | 13 | 1 |
| Kiefer | 0 | 10 | 10 | 0 |
| Kirby Canyon | 1 | 1 | 2 | 0 |
| Newby Island | 5 | 3 | 8 | 0 |
| North County | 0 | 3 | 3 | 0 |
| Ox Mountain | 1 | 4 | 5 | 2 |
| Potrero Hills | 5 | 3 | 8 | 0 |
| Redwood | 4 | 2 | 6 | 2 |
| Sonoma Central | 1 | 2 | 3 | 1 |
| Vasco Road | 2 | 3 | 5 | 1 |
| West Contra Costa | 0 | 1 | 1 | 0 |
| Yolo County Central | 0 | 5 | 5 | 1 |

- **Studied landfills.** Newby Island, Potrero Hills and Sonoma Central have flights. Acme Fill and
  Shoreline have none in these documents.
- **An earlier count of about 99** included seven flights at two landfills outside the project's
  counties, Western Regional (Placer) and Ostrom Road (Yuba).
- **The check against 18RD032's text.** Of its 49 usable flights at registry landfills, the text
  repeats the table's rate for 48. For one, at Kiefer on 2021-02-16, it gives no rate.
- **One loose end in 18RD032.** Its executive summary gives an average over all landfill
  measurements that the table's rows do not reproduce, and it does not say which it averaged.

## Consequences

- **No database migration and no model change.**
- **New dependency:** `pypdf`, to read the PDFs' text.
- **To load the data,** run `uv sync --all-extras` and then
  `uv run mw ingest whole-site-flights --offline` in the main checkout after the merge. The rows reach a copy of the site at its next publish. The Guha figures would then also
  reach the next *public* copy and its download, still marked as not checked by hand.
- **To do by hand:** compare the rows with the documents; ask CARB whether figures from its three
  reports may be shown.
