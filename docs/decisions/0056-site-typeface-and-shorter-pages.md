# 0056: A plain sans-serif typeface, sentence-case headings and shorter pages

- **Status:** accepted
- **Date:** 2026-12-19

## Context

0054 set the whole site in IBM Plex Mono, a typewriter-style face, with headings in capitals. On
2026-12-19 the owner asked for less writing on the pages and for a typeface like two samples they
showed: a plain, bold sans-serif in sentence case.

## Options considered

1. **Keep the typewriter face and only cut text.** Does not answer the request.
2. **A system sans-serif stack.** No font file to ship, but the site would look different on each
   device.
3. **Inter, self-hosted** (chosen). An open typeface (SIL Open Font License) close to the samples,
   served from the site itself, so no reader's browser asks another host for it.

## Decision

**Typeface**

- Inter for all text, in two weights (400 and 700), self-hosted.
- Headings in sentence case, as written, set a little tight. The capitals of 0054 are dropped
  everywhere: headings, buttons, the name in the top bar and section toggles.
- Run and copy identifiers keep a fixed-width face, the reader's own system one. No second font
  file is shipped.
- Colours, lines, boxes and the near-absence of motion stay as 0054 set them.

**Less writing**

- The home page says each thing once: a one-line purpose, one short notice, counts with short
  labels, three one-line points, three one-line steps. The row of key phrases, the second block
  about checks and several duplicate links are gone.
- The line under the top bar and the notices on every page are shorter. They still say that
  results are screening indications and not compliance findings, live monitoring or health claims.
- The methods and how-to-read pages keep every term and step, in fewer words.
- The cloud-model page keeps its opening, why clouds matter and what the result means for the
  estimates in view; its method, results, limits and credits open on request.
- The list of data credits at the foot of every page sits behind a toggle. It is still on every
  page, and the data page lists each source with its credit and terms.

## Consequences

- Words a reader sees without opening anything, on the sample build: home 538 to 319, methods 523
  to 364, how to read 478 to 364, cloud model 1,802 to 404.
- 0054's rule on capitals and its choice of typeface are superseded; the rest of 0054 holds.
- A toggle that is closed does not print, so a printed page shows the credits only if the reader
  opens them first.
- The wording check and the public-output check are unchanged and still run on every build.
