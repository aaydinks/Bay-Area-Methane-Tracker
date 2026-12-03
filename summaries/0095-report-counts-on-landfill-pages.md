# PR #95: Counts from each landfill's reports to EPA, on the landfill's page

**Status:** merged 2026-12-02 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/95)

## In one sentence

A landfill's page now shows, for each six-month report the operator filed with the US
Environmental Protection Agency (EPA), how many over-the-limit readings and how many new gas
wells the operator listed.

## Why it was needed

PR #94 taught the project to download and read these reports, but kept everything it read off
the website. A reader looking at a landfill's page still saw only satellite estimates and
yearly totals. The reports hold the closest thing to a ground-level record that is public
today: what the operator itself found when it walked the landfill with a methane detector,
and when it added wells to draw more gas out.

These figures are easy to misread. A federal rule sets a limit of 500 parts per million of
methane at a landfill's surface, but a reading over that limit is not by itself a breach: the
operator has to fix the spot and check it again. And a landfill that surveys more carefully
will list more readings. So the way the figures are worded matters as much as the figures.

## What it adds

- **Four counts per report**, for each of the 15 landfills that file one:
  - surface methane readings the operator listed as over the limit;
  - wellhead pressure measurements listed as over the limit (a wellhead is the top of a gas
    well, and the rule expects it to be kept under suction);
  - wellhead temperature measurements listed as over the limit;
  - gas wells or extensions listed as added.
- **A new table on the landfill's page**, with one row per report under the dates the operator
  gave, newest first. Earlier tables on the page show one row a year; a report covers six
  months that usually straddle two years, so it needed its own layout.
- **Wording that says whose figures these are.** The section opens by saying they are the
  operator's own records, not findings by EPA or by this project. The table's caption says
  the counts do not show how one landfill compares with another.
- **"None listed" in place of zero.** If a report lists no readings of one kind, the page says
  "none listed". The project reads only EPA's standard spreadsheet, not the documents some
  operators attach, so it cannot say there were none.
- **A link to each report** on EPA's website, so a reader can open what the operator filed.
- **The source's terms**, added to the project's list of sources. EPA states that everything
  filed through its reporting system is made public.
- **A decision record (ADR 0029)** with the reasoning.

## What we learned

- **EPA's terms are clear.** Its page for the reporting system says all information submitted
  is made available to the public, and that copies go to WebFIRE for public access. The
  project shows counts and links to EPA's copy; it does not republish the operators'
  documents.
- **54 of the 56 reports are counted.** The other two were replaced by a corrected report for
  the same period, and the corrected one is used.
- **Every report lists at least one surface reading over the limit.** Wellhead temperature is
  the rarest kind: 32 of the 54 reports list none.
- **Two reports give a period that ends before it starts**, a typing slip by the operator.
  The page shows the dates as written and says so, in keeping with the rule that nothing an
  operator wrote is corrected.
- **A check written for an earlier feature caught a wording clash.** The page must never show
  an air monitor's reading among a landfill's own figures, and a test enforces that by looking
  for the word "monitor". The first draft of the new section said "monitoring", so it was
  reworded to "surveys and measurements".

## Still to do

- Look at the new table in the locked review copy before this is merged.
- Make a newer copy public when ready. Until then the public website does not change. When it
  does, three of its five landfills (Newby Island, Potrero Hills, Sonoma Central) gain the
  table and the list of sources gains EPA's reports.
- Hand-check the twelve landfills matched to EPA's listing by name and city. Their pages say
  the match has not been checked.
- Turn the dated readings and well additions into proposed entries for the repair test, each
  checked against its report by a person.
- Decide whether the reports filed for the amphitheatre on top of the Shoreline landfill
  describe the landfill.
