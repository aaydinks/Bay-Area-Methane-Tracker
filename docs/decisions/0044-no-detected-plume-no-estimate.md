# 0044: A landfill with no detected plume gets no estimate

- **Status:** accepted
- **Date:** 2026-12-13

## Context

The insufficient-data rule (PLAN section 6.6) had three parts: fewer than 8 usable passes, a
90% range wider than two orders of magnitude, or a fit that failed its diagnostics.

Two fits of the same passes gave one landfill two different answers. Acme Fill has 18 usable
passes and no detected plume. In the fit of Nov 22 its range was 2.07 orders of magnitude wide
and it showed "insufficient data". In the refit of Dec 9, made on the same passes after the
reproducibility fix (0043), its range was 1.996 wide and it showed an estimate. Nothing about
the landfill or the data had changed. The sensitivity runs (0041) showed the same thing from
the other side: in each counted run one landfill crossed the line.

What the stored fits show:

- **The width part already sorts landfills by whether a plume was seen.** In the 52-landfill
  screening fit all 36 landfills with no detected plume have ranges between 2.6 and 3.0 orders
  wide, so all are insufficient. Every landfill with a detection has a range of at most 1.5
  orders.
- **The five-landfill fit puts the same kind of landfill on the line.** Its three landfills with
  no detection have ranges of 2.0, 2.2 and 2.2 orders. The pooling is tighter with five sites,
  so they land beside the threshold instead of well past it.
- **A figure for such a landfill is not a measurement of it.** With no detection the fit's
  answer comes from the other landfills in the fit and from the assumed detection limits.

## Decision

1. **A fourth part of the rule: a landfill needs at least one usable pass with a detected
   plume.** `insufficient_data.min_detections` in `config/model.yaml`, set to 1. A setting of 0
   switches the part off, which is also the default in code so older configurations still load.
2. **The other three parts stay as they are.** A landfill with detections can still be
   insufficient for too few passes, a wide range or failed diagnostics.
3. **The rule lives in one place,** `model/sufficiency.py`, and is applied twice: by a fit when
   it writes its estimates, and again to a stored fit when a publication is built and when the
   operator comparison reads it. A landfill is therefore shown under today's rule whichever fit
   its row came from.
4. **Applying it to a stored fit only ever takes a number away.** A row the fit itself marked
   insufficient stays insufficient, because that can rest on diagnostics the stored table
   cannot redo. The fit's own files are not rewritten.
5. **The reason shown names the part.** "No plume was detected in 18 usable passes, so no
   estimate is given." Where a landfill has no detection, the wide range that comes with it is
   not listed as a second reason.

## Why not the alternatives

- **A margin on the width threshold.** Moving the line to 1.9 or 2.1 moves the problem to
  whichever landfill sits beside the new line. The trouble is a threshold on a quantity that
  carries sampling noise, and a margin keeps that.
- **More draws for landfills near the line.** It narrows the noise but does not remove it, and
  the answer would still change with which other landfills are in the fit.
- **Refit and rename the official fit.** The figures would come out the same, digit for digit,
  with one status changed. Naming a new official fit and repeating every check for that is out
  of proportion, and the next change to the rule would need it again.
- **Show an upper limit instead of nothing.** "Below about 1,000 t/yr" is a fair reading of 18
  clean passes, but the limit depends on the assumed detection limits, which are unconfirmed.
  It can be added once they are sourced.

## Consequences

- **Acme Fill shows "insufficient data" again,** with its 18 passes and the reason. No other
  landfill's status changes in either named fit, and no figure changes.
- **36 landfills get a plainer reason.** "No plume was detected" replaces "the range is too
  wide" on the review site.
- **A stored fit and the site can disagree about one row's status.** The fit's file keeps what
  the fit wrote; the publication is the record of what was shown and under which rule.
- **The sensitivity report of Dec 10 for the official fit describes the rule as it was.** Its
  count of landfills crossing the rule was the landfill this decision settles.
- **Still open:** how to say something useful about a landfill with many clean passes. See the
  last alternative above.
