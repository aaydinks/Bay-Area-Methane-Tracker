# PR #141: Every landfill that reports to EPA is matched to its report

**Status:** merged 2026-12-31 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/141)

## In one sentence

The project can now set what the operator told EPA beside 31 of its 52 landfills, instead of 4.

## Why it was needed

- **Comparing the estimates with operators' own figures is one of the project's three questions.** Large
  landfills report their methane to the US Environmental Protection Agency (EPA) each year. Only four of
  the project's landfills had been matched to their EPA record.
- **The landfill pages told readers the wrong thing.** A landfill with no match said its figures would
  appear once loaded, even when there was nothing to load.

## What it adds

- **A checked match for every landfill that reports.** Each was compared with EPA's live list of
  California reporters for 2010 to 2023. A match needs EPA's name and either its street address or its
  map position to agree. A name alone is not enough.
- **A note for every landfill that does not report,** saying what was searched and when.
- **A plain list of unexplained differences.** The check that compares the two figures now names each
  landfill and year where they differ and nobody has written down why. It fails until they are explained.

## What we learned

- 31 landfills report or used to report, which gives 379 yearly figures. Nine of them stopped before 2023.
- 21 have no report to EPA, including Acme Fill. That says nothing about whether they emit.
- Twelve landfills have both an estimate and a report for 2022 or 2023. In 16 of those 24 landfill-years
  the operator's figure falls outside the estimate's range. At Altamont, Kiefer, Redwood and Kirby Canyon
  the estimate is below the report. At Forward, Hay Road and Yolo Central it is above.
- A difference is a question, not proof that either figure is wrong. The operator's figure is a
  calculation for the whole landfill, and the estimate counts only what satellites and aircraft can see.
- EPA's list has oddities of its own: one landfill under two numbers, map positions that jump several
  kilometres from one year to the next, and one yearly total that fits neither of EPA's two formulas.

## Still to do

- Work out and write down the reasons for the 13 differences that have none.
- Decide whether the wider comparison appears on the methods page before then.
- Confirm the factor that turns EPA's published figures back into tonnes of methane.
- Replace the provisional circles at six landfills with drawn outlines, which would firm up their matches.
