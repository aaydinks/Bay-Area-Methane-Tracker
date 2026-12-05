# PR #97: The figures behind each landfill's reported methane

**Status:** merged 2026-12-04 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/97)

## In one sentence

A landfill's page now shows, year by year, the steps of the calculation behind the methane
figure its operator reports to the US Environmental Protection Agency (EPA), not only the
final total.

## Why it was needed

One of the project's three questions is how the satellite estimates compare with what
operators report. Until now a page showed only the operator's one total a year. That total is
not a measurement: the operator works it out with EPA's method, from a model of how buried
waste breaks down and from the gas its collection system catches. EPA publishes the steps of
that calculation too. Without them, a reader who sees a gap between a satellite estimate and a
reported figure cannot tell how much of the gap comes from the way the figure was worked out.

## What it adds

- **Six yearly figures per landfill, in EPA's own units**, in a second table under the
  existing EPA totals:
  - the reported total, in tonnes of methane (the same figure EPA also gives in tonnes of CO2
    equivalent);
  - the methane the landfill makes, by EPA's model;
  - the methane caught by the gas collection system, from the operator's meters;
  - the share of the methane the operator counts its system as catching;
  - the methane emitted by each of EPA's two equations, one starting from the model and one
    from the gas caught. The reported total is one of the two, chosen by the operator under
    the rule.
- **Plain notes under the table** saying each figure is the operator's calculation with EPA's
  method, not a measurement, and what each one means. A year with no figure reads "not
  reported", never zero.
- **A decision record** that says what each column holds, how that was checked, and what
  these figures can and cannot explain about a gap with a satellite estimate.

## What we learned

- EPA's database describes none of these columns. Their meaning was read from the federal
  rule and checked by arithmetic: in every year at all four landfills, the reported total
  equals the result of one of the two equations.
- **The two equations can differ several times over.** In 2022 and 2023 the model-based figure
  at Potrero Hills is three to five times the figure it reported; at Sonoma Central one and a
  half to two times. When Sonoma Central switched equations in 2014, its reported total fell
  from 6,213 to 2,348 tonnes with little change in the gas it caught.
- **Much rests on one assumed share.** The collection share used lies between 0.62 and 0.77,
  and 14 of the 51 landfill-years use exactly 0.75, a set value in the rule (checked in its
  text from 2017 on; the earlier text was not read).
- EPA's two totals for these landfills differ by a factor of exactly 25, so the conversion
  factor the project already uses for EPA's figures matches EPA's.
- Only 4 of the 52 landfills are matched to an EPA facility so far: Newby Island, Sonoma
  Central and Potrero Hills (2010 to 2023) and Shoreline (2010 to 2018). EPA's database stops
  at 2023, so these figures overlap the satellite record for 2022 and 2023 only.

## Still to do

- Match more landfills to EPA's facility list by hand; the step picks them up on its next run.
- Use these figures in the comparison with operators' reports, if a later decision calls for
  it. This change does not touch that comparison.
- The public site shows the new table only once a newer copy is made public.
