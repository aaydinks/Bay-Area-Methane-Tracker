# PR #143: The operator gaps at the newly matched landfills are explained

**Status:** merged 2026-12-31 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/143)

## In one sentence

Every place where the 52-landfill estimate and an operator's EPA figure differ now has a written
reason, so the comparison passes again on both fits.

## Why it was needed

The project sets its satellite and aircraft estimates beside what operators report to EPA. Where
an operator's figure falls outside the estimate's 90% range, the project's rule is that someone
writes down why the two can differ. Pull request 141 matched 31 landfills to their EPA reports,
up from 4. That widened the comparison in the 52-landfill fit from a handful of landfill-years to
24, and 13 of them had a gap with no written reason: Altamont, Forward, Hay Road, Kiefer, Redwood
and Yolo Central for 2022 and 2023, and Kirby Canyon for 2022. Until those were written, the
comparison on that fit would fail.

## What it adds

Thirteen explanations in `data/registry/operator_gap_notes.csv`, each built from that landfill's
own usable passes:

- **When the passes fell.** The estimate is one average over 2022 to 2026, not a figure for one
  year. At Hay Road, for example, 1 of 32 usable passes fell in 2022.
- **Which instrument looked.** NASA's EMIT sees only large plumes. At Kiefer 19 of 29 usable
  passes were by EMIT; at Forward, 19 of 25.
- **What each figure counts.** The estimate counts methane above a floor of 18 kg/hr that an
  instrument could see in daytime and clear sky. The operator's figure is a calculated total for
  the year, from waste in place and gas collected; it is not a measurement.

The four older explanations, for Newby Island and Potrero Hills, are brought up to the passes of
the current fits. The two comparison reports are in `reports/validation/operator/`.

## What we learned

- Official fit: 4 landfill-years compared, 3 outside the range, all explained.
- 52-landfill fit: 24 compared, 16 outside the range, all explained. The estimate is above the
  operator's figure at Forward, Hay Road, Newby Island and Yolo Central, and below it at
  Altamont, Kiefer, Kirby Canyon, Redwood and (for 2023) Potrero Hills.
- Eight landfill-years agree: Highway 59, Keller Canyon and Vasco Road in both years, Kirby
  Canyon in 2023 and Potrero Hills in 2022.
- The explanations say why the two figures can differ. They do not say which is right.

## Still to do

- The factor used to turn EPA's figure back into methane (25) is still unconfirmed.
- The estimate's detection limits are still unconfirmed, so every figure stays provisional.
- The explanations quote pass counts, so they need refreshing when the fits are remade.
