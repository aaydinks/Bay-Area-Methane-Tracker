# PR #121: A plainer look for the website

**Status:** merged 2026-12-19 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/121)

## In one sentence

The website takes a calmer look, blue and green on white in one typewriter-style typeface with
almost nothing that moves, and its home page is laid out in bands that lead from the headline
to the counts, the landfills, how it works, the sources and the open code.

## Why it was needed

- **The owner asked for it.** They wrote a short outline of a plainer look and asked for the
  site to follow it.
- **The old look moved and mixed signals.** A satellite swath swept over the Bay picture and
  cards lifted when pointed at. Red served both as the button colour and as the plume colour.
- **Newcomers needed a clearer home page,** with the main counts in view and each one leading
  to the page that explains it.

## What it adds

- **One palette, named once:** white, blue as the main colour, green for what is measured or
  done, a pale blue and a pale green band, and one black stretch with red-orange on the home
  page. Each section picks one of four colour sets, and every text colour on every background
  meets the accessibility standard (the lowest is 5.0 to 1, where 4.5 is needed).
- **One typeface,** IBM Plex Mono, served by the site itself so no font service is contacted.
  Headings are in capitals.
- **Square boxes and thin lines.** Only buttons and the small box that opens over the map are
  rounded. No decorative numbers.
- **Almost no motion.** Links and buttons change colour when pointed at. The map's play control
  steps through the months only after it is pressed.
- **A new home page:** the headline and a notice that every figure is a provisional screening
  indication; five counts the site already showed elsewhere (landfills followed, usable passes,
  plumes seen, landfills with an estimate, the date the data runs through), each a link; what
  the tracker adds; the landfills; how it works and what the checks say; the data and sources;
  the open code.
- **Every other page** keeps its content and gets the same type, colours and boxes. The map
  page says, when scripts are off, where to find the same figures as a table. Printed pages
  come out on white with link addresses written out.
- **Decision record 0054** sets out the look and what from the outline was not used.

## What we learned

- **The map's own colours could stay.** Plumes, results and landfill outlines keep their
  colours, which differ from the new blue and green, so the map's colour rules need no change.
- **Some parts of the outline do not fit this project:** it was written about another site
  with a video, a contact form and goal cards. None of that content was invented here, and
  there is no contact form because the project has no public contact address yet.

## Still to do

- **The owner looks at the preview** before this is merged.
- **Four other changes to the landfill pages** are in progress; they pick up the new look
  through the shared styles when they land.
