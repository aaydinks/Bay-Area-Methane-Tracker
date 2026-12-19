# 0054: The website's look: blue and green on white, one typewriter face, almost no motion

- **Status:** accepted
- **Date:** 2026-12-19

## Context

The website used four colours: white, black, a red (`#c8102e`) for marks and buttons, and a
light green (`#cfe8d5`) for fills. Its headings were in the system sans-serif, its boxes had
round corners, and the home page had a satellite swath that swept once over the Bay picture and
cards that lifted when pointed at.

The owner wrote a short outline of a plainer look and asked for the site to follow it: a white
page, blue as the main colour, green for things that are measured or done, two pale bands and
one black stretch, one typewriter-style typeface, thin grey lines and square boxes, and almost
nothing that moves. The outline was written about another site, so its list of sections
describes that site's content, not this one's.

## Options considered

1. **Keep the earlier look.** Rejected: the owner asked for the new one.
2. **Restyle the pages one by one.** Rejected: colours would drift between pages.
3. **Name every colour once, give each section one of four colour sets, and let every page and
   component read only the set's variables** (chosen).

## Decision

- **Palette, each colour named once** in `web/src/styles/global.css`: white `#ffffff`, headings
  `#0c1a2e`, text `#344054`, secondary text `#475467`, thin lines `#d0d5dd`, blue `#1554e8` (the
  main colour; `#0f3fb3` when pointed at), green `#087443` (measured or done; `#05603a` when
  pointed at), pale blue `#e6effd`, pale green `#def3e7`, black `#000000` with red-orange
  `#ff2f00` and secondary text `#98a2b3` for the dark stretch.
- **Four colour sets.** A section takes `set-white`, `set-blue`, `set-green` or `set-dark`. Each
  set redefines the same variables (background, surface, heading, text, secondary text, line,
  link, focus ring, button), so a component looks right in any set without its own rules. The
  dark set appears once, in the middle of the home page; inner pages are white.
- **Contrast, measured** (WCAG 2.1, AA needs 4.5 for text and 3 for focus rings and control
  edges): on white, headings 17.5, text 10.5, secondary text 7.7, blue 6.1, green 5.9; on pale
  blue, headings 15.1, text 9.0, secondary text 6.6, blue 5.2, green 5.1; on pale green,
  headings 15.0, text 9.0, secondary text 6.6, blue 5.2, green 5.0; white on blue 6.1, white on
  green 5.9; on black, white 21.0, text 14.2, secondary text 8.2, red-orange 5.7; black on
  red-orange 5.7. Red-orange on white is 3.7, so it is never text outside the dark set, and the
  printed page sets it in the heading colour.
- **Typeface.** IBM Plex Mono (SIL Open Font License), regular and bold, self-hosted from the
  `@fontsource/ibm-plex-mono` package, so a page makes no request to a font service. A
  monospace fallback list follows it. Headings are set in capitals by style only; the words in
  the page stay as written. Bold stays for headings and lead-ins.
- **Lines and boxes.** Thin grey lines, square boxes. Buttons and the small box that opens over
  the map are rounded; nothing else is. No decorative numbering: the home page's step circles
  are gone, and the steps remain an ordered list.
- **Motion.** Links and buttons change colour when pointed at. Nothing else moves: the swath
  over the Bay picture, the lift of cards when pointed at and smooth scrolling are removed. No
  count-ups, no scroll effects, nothing that advances by itself. The map's play control stays:
  it moves the timeline only after the reader presses it.
- **Data colours are unchanged.** Plumes, result badges, landfill outlines and chart bars keep
  their earlier colours (red `#c8102e` and its tint and dark shade, the outline greens, the pass
  grey), which `src/islands/MethaneMap.tsx` uses for the map layers. They carry meaning, are told
  apart by shape and label as well as colour, and stay clear of the new blue and green, which
  are used for page chrome only. Decision 0020's rule that a context layer stays clear of plume
  red and landfill green therefore still holds without change.
- **The top bar** holds the name, the links to the pages and a GitHub button. It stays at the
  top while scrolling on screens 48rem wide or more; on a phone it scrolls away, since the
  wrapped links would cover a third of the screen. The framing line and the data-through date
  sit under it on every page.
- **Home page, top to bottom:** the opening screen (headline, the one-sentence summary, three
  buttons, a still row of key phrases, the provisional and Carbon Mapper notice, the Bay
  picture); "Measured so far", five cards with one count each from the published snapshot
  (landfills followed, usable passes, plumes seen on the map, landfills with an estimate, the
  date the data runs through), each a link to the page behind it, the first in green; "What the
  tracker adds" on pale blue; the landfills studied in depth; the black stretch (what the
  tracker is for, the three steps, what the checks say); "Data and sources" on pale green;
  "Open source" with the repository and its documents. Every count was already shown elsewhere
  on the site; the estimate count uses `usableEstimate()`, and no figure is built from a
  Carbon Mapper rate.
- **Print and scripts off.** Printed pages drop the top bar's links and buttons, set every band
  on white and write out the address of each outside link. With scripts off the map page says
  the map needs scripts and points to its table view, which holds the same figures.

## What from the outline was not applied, and why

- **The other site's sections** (a video, a world map of privacy laws, a founder card, goal
  cards, a roadmap with a status filter, impact targets) describe that site's content. This
  site has no such content, and none was invented; its own sections were mapped onto the
  outline's order instead.
- **The "Get involved" button and the contact form**: the project has no public contact address
  yet.
- **Tabs in the black stretch**: the three steps are a plain list, which needs no script, works
  with scripts off and prints whole.
- **Four short points in the opening screen**: left out to keep the opening screen short for
  newcomers; the key phrases and the notice carry the same framing.
- **Charts and the map drawn ahead of time**: the map stays interactive (decision 0036 and the
  map's timeline), and the site's charts were already drawn at build time.

## Consequences

- A new page or component uses the set variables (`--bg`, `--heading`, `--text`, `--muted`,
  `--link`, `--border`, `--focus`, `--accent`) rather than palette names, and works in any set.
- Changing a data colour still means changing `MethaneMap.tsx`, the map key in `map.css` and,
  for a context layer, decision 0020.
- The shared-link preview images use the new blue and slate; their text stays in Helvetica,
  since the image renderer cannot count on the typeface being installed.
