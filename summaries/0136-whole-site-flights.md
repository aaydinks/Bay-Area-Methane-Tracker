# PR #136: Published flights that measured a whole landfill

**Status:** merged 2026-12-30 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/136)

## In one sentence

A landfill's page can now list the days between 2016 and 2021 when an aircraft measured all the
methane leaving that landfill, as a second measurement beside this project's estimate.

## Why it was needed

- **The owner asked for more data on each landfill,** to be more certain about each one.
- **This project's estimate covers only part of the methane.** It counts plumes large enough for
  satellites and imaging aircraft to see.
- **These flights measure the whole site.** A small aircraft circles the landfill at rising
  heights and works out how much methane leaves the circle. It is a separate method, used by other
  people.

## What it adds

- **A download step** for four public documents: a 2020 research paper (Guha and colleagues) and
  three reports on the California Air Resources Board's site. It compares each table with other
  figures in the same document and stops if they disagree.
- **A match list** from the names the documents use to the project's landfills. A name that does
  not match is listed with the reason, never guessed.
- **A section on the landfill's page,** "Flights that measured the whole landfill": each flight
  with its uncertainty, the number of flights, their years, the middle value and the range. It
  says that these are totals on single days and cannot be compared one to one with the estimate.
- **What it does not touch.** The flights are not part of the estimate, its model, its tests or any
  ranking.
- **Decision record 0058.**

## What we learned

- **92 usable flights at 16 landfills.** Keller Canyon has 13, Altamont 11, Kiefer 10, and Newby
  Island and Potrero Hills 8 each. Sonoma Central has 3.
- **None at Acme Fill or Shoreline,** the other two landfills studied in depth.
- **Eleven flights were listed twice** in different documents, and the figures agreed each time.
  Nine more are left out because the report says not to use them.
- **Only the 2020 paper may be shown publicly.** Its licence allows non-commercial use with credit,
  and it covers 34 of the flights. The three reports state no licence, so their figures appear on
  the review site only and are not kept in this repository.

## Still to do

- **Load the data** in the main checkout; the next copy of the site then shows it.
- **Check the figures by hand** against the documents. Until then the page says they are not
  checked.
- **Ask the Air Resources Board** whether figures from its three reports may be shown.
