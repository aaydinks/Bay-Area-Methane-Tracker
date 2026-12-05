# PR #103: A fine-particle layer on the map, as context

**Status:** merged 2026-12-04 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/103)

## In one sentence

The map can now shade the whole region by how much fine particle pollution the air held on
average in 2024, as background that is never tied to any landfill.

## Why it was needed

The owner asked for a map of air quality laid over the landfill map. The project's rule for
figures about a landfill's surroundings (decision 0020) kept them in tables, without colour and
off the map, because a reading near a landfill is easily misread as the landfill's doing. The
owner agreed to change that rule for map layers, under conditions that keep the same caution.

## What it adds

- **The layer.** Washington University in St. Louis publishes a satellite-based estimate of fine
  particles (PM2.5) for every square kilometre of North America, one average per year, free to
  reuse with credit (CC BY 4.0). A new command downloads the newest year (2024), cuts out the
  project's two regions and turns it into a small picture with a key beside it. Both are kept in
  the repository, so the website serves them without any database change.
- **How it looks.** The layer is off until a reader turns it on under "More map options". It is
  shaded in see-through purple, lighter for less and darker for more, from 3 to 13 micrograms per
  cubic metre. Place names, landfill outlines, plume dots and markers all stay on top. No
  category such as "good" or "unhealthy" is used, and no break in the colours sits at any air
  quality standard.
- **The key.** Under the map, never over it: the title "Fine particles (PM2.5), 2024 average",
  the unit and scale, three fixed sentences (fine particles come from many sources such as
  traffic, wood burning, industry and wildfire smoke; the layer shows the region's air and is not
  attributed to the landfills on the map; it is an estimate about 1 km across, with none over the
  open ocean), and the credit with its licence.
- **The rule, written down.** Decision 0020 gains a dated amendment: context may be drawn on the
  map only when it is off by default, labelled as context in its key, never joined to a landfill
  and coloured with one neutral ramp. Tables keep the old rule. Decision 0036 records this layer.
- **Checks.** The picture is only fetched when the layer is turned on, so the map page loads as
  before. A browser test checks that the layer starts off, that its key shows the fixed sentences,
  source and licence, and that it passes the accessibility scan. The public build fails if the
  layer's key ever names a landfill.

## What we learned

- Across the box the 2024 averages run from 3.4 to 12.9 micrograms per cubic metre. The highest
  values are over the water of San Francisco and San Pablo bays, so the bays are the darkest part
  of the layer; that is how the source gives them.
- A map picture is stretched evenly between its corners on the web map's projection, while the
  source grid is even in latitude. Left as it was, the middle of the picture would sit about 1 km
  off. The picture is redrawn row by row to fix that; in the browser the shaded bays line up with
  the basemap's shoreline.

## Still to do

- Rerun the command when the group publishes a 2025 average, and commit the two new files.
- The website's list of sources gains this source with the next copy of the data.
