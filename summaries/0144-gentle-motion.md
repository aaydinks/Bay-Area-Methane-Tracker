# PR #144: Gentle motion on every page but the map

**Status:** merged 2027-01-02 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/144)

## In one sentence

The website's pages now move a little as you read them, the map page stays still, and anyone who
asks their device for less motion gets a still site.

## Why it was needed

The site was built to be almost still: only link and button colours changed. On 2027-01-02 the
owner asked for the animations of another site of theirs on every page except the map.

## What it adds

- A block fades in and rises into place over one second as it scrolls into view. Blocks already on
  screen when a page opens arrive one after another.
- A card that is a link lifts slightly when pointed at.
- Links, buttons and section toggles change colour over a fifth of a second.
- An opened "Details" section slides down into place.
- None of this on the map page. None of it for a reader who asks for reduced motion, with scripts
  off, or on a printed page: every block is simply there.
- Decision record 0067, which changes the motion rule of 0054. Colours, typeface and layout stay.
- Browser tests that scroll five pages to the foot and fail if any block stays hidden, and that
  check the map page and a reduced-motion reader get no motion.

## What we learned

Nothing new about the data. One thing about the pages: the two sortable tables are drawn by
scripts of their own, so the motion is applied to the section around a table and never to the
table itself.

## Still to do

- The hosted review and public sites show this after their next rebuild.
- The list of blocks that move is written in two files. A new kind of block on the home page needs
  adding to both.
