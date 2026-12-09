# 0043: Model code is compiled with exact arithmetic, so a fit can be repeated

- **Status:** accepted
- **Date:** 2026-12-08

## Context

Decision record 0042 left an open point. A refit of the 52-landfill screening fit, with the same
passes, the same seed and the same library versions, gave medians up to 6.9% away from the
stored ones. A trial run of a check gave slightly different draws from the same check an hour
later. The plan's definition of done says every published number can be reproduced from a clean
checkout.

What was ruled out, each by a test on the real fits:

- **A different model.** Today's rebuilt model gives the stored fits' own log densities at
  their stored draws, to 13 decimal places, for both the official and the screening fit.
- **A different sampler.** Both stored fits record nutpie 0.16.11 and the same seed.
- **Machine load and thread counts.** Refits with every processor core kept busy, and with the
  linear-algebra libraries held to one thread, matched an idle refit exactly.
- **Python's hash seed.** No effect.

What it was:

- **The compile cache.** The sampler runs model code that PyTensor compiles with Numba and
  keeps in a cache on disk. PyTensor's default lets the compiler reorder floating-point sums
  ("fast math"). Which reordering it picks depends on how much of the code is already in the
  cache. A fit from an empty cache, a fit from a full cache and a fit from a partly filled
  cache therefore add the same numbers in different orders. The results differ in the last
  decimal places, and a sampler's long chains turn that into different draws.
- Each state repeats exactly: two fits from empty caches match each other, and so do two from
  full caches. That is why a refit looked reproducible until the cache changed.
- The official fit was reproduced exactly only because its code happened to be in the cache
  both times. From an empty cache it is not.

## Options considered

1. **Turn fast math off** (chosen). The compiler then keeps the order of every sum, so the
   arithmetic is the same however the code was compiled.
2. **Turn the cache off, so every fit compiles from scratch.** It also repeats, but it adds the
   compile time to every fit and every test, and still leaves the result depending on a
   compiler choice that a library update could change.
3. **Leave it and call the differences sampling noise.** They are that size. But a published
   number could not be checked from a clean checkout, and a fit near the limit of a sampler
   check, or a landfill near the "insufficient data" rule, could fall on either side.

## Decision

- **Fast math is off for all model code.** Importing the model turns it off
  (`methanewatch.model.numerics`), and every fit turns it off again before sampling in case
  something turned it on. Every fit in the project goes through the same function.
- **A run manifest records it,** as `numba_fastmath`, with the versions of nutpie and Numba
  beside those of PyMC, PyTensor and NumPy.
- **A slow test fits the same simulated data twice in new processes,** first from an empty
  compile cache and then from the cache that fit filled, and requires identical draws. It fails
  on the code before this change.

## Consequences

- **Tested on the real fits:** with fast math off, the screening fit gives identical draws from
  an empty cache, from a full one and from one partly filled by a different fit. The official
  fit likewise. Fit times did not change (about 21 seconds from a full cache and 30 from an
  empty one for the screening fit, with or without fast math).
- **New fits no longer match fits made before this change draw for draw.** They are the same
  model and differ by sampling noise. Refitted with exact arithmetic:
  - the official fit's medians are within 3.3% of the stored ones (0.4% where a plume was
    detected), the order of its five landfills is the same, and one landfill moves across the
    "insufficient data" rule;
  - the screening fit's medians are within 7.0% (2.1% where a plume was detected).
- **The fits behind the website were made before this change.** They can be repeated only from
  a compile cache in the state it was in. The fit that is frozen for publication should be
  made after it. Naming a new official fit is the project owner's decision.
- **One of the five studied landfills sits close to the "insufficient data" rule,** close
  enough for sampling noise to move it across. That is a property of the rule and the data, not
  of this change, and it needs its own look.
- The method checks already committed stay as records of the runs that made them. The checks
  on simulated data (Gate 3 and the dry runs) are statistical and are not rerun.
- If a later library version reorders sums by some other route, the slow test is what will
  show it.
