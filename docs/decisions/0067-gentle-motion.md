# 0067: Gentle motion on every page but the map

- **Status:** accepted (changes the motion rule of 0054; colours, typeface and layout stay)
- **Date:** 2027-01-02

## Context

0054 kept the site almost still: links and buttons changed colour when pointed at, and nothing else
moved. On 2027-01-02 the owner asked for the animations of another site of theirs, on every page
except the map.

## Options considered

1. **Keep the site still.** Does not answer the request.
2. **An animation library.** More code for readers to download, for four small effects.
3. **A few lines of CSS and one short script in the page itself** (chosen). Nothing new to
   download, and the page works the same with scripts off.

## Decision

Four effects, the same ones as the other site, on every page except the map:

- A block fades in, rises 2rem and sharpens over one second as it comes into view. Blocks already
  on screen when a page opens arrive one after another, 70 ms apart.
- A card that is a link lifts 3px and gains a soft shadow when pointed at.
- Links, buttons and section toggles change colour over a fifth of a second.
- An opened "Details" section slides down into place.

Rules that keep it safe:

- The map page has none of it: its `<html>` carries no `data-motion`, and the script does nothing
  there.
- A reader who asks their device for reduced motion gets a still site, as before.
- With scripts off, every block is simply there. The script runs before the page is drawn, so
  nothing is shown and then hidden.
- A printed page shows every block.
- Blocks drawn by a table island are never moved themselves; their section is.

## Consequences

- The browser tests scroll five pages to the foot and fail if any block stays hidden. They also
  check that the map page and a reduced-motion reader get no motion.
- The list of blocks that move is written twice, in `web/src/layouts/Base.astro` and in
  `web/src/styles/global.css`. A new kind of block on the home page needs adding to both.
