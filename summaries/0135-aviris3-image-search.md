# PR #135: A tested way to search NASA's AVIRIS-3 images

**Status:** open · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/135)

## In one sentence

NASA has methane images of 15 landfills on days the project knows nothing about; this adds a way
to search them for plumes, and a test that search must pass before any of those days count.

## Why it was needed

- **The images are extra looks at the landfills.** AVIRIS-3 is a methane camera NASA flies on
  aircraft. Carbon Mapper has searched some of its flights and published the plumes, and the
  project uses those. Other flights are in NASA's archive only.
- **NASA gives no list of plumes for them.** The estimates read a pass with no plume as "looked
  and saw nothing". For these images nobody has looked, so they cannot count yet.

## What it adds

- **NASA's list of images,** matched flight by flight with Carbon Mapper's.
- **A plume search.** It looks for a joined patch of high methane that starts at the landfill and
  stands out more than anything at comparison places on the same flights where no plume is known.
- **A test with its pass mark fixed in advance.** On flights Carbon Mapper also searched, the
  search must find most of the listed plumes, rarely find one where none is listed, and give
  similar rates. The pass mark was written down before anyone here saw an image.

## What we learned

- **34 landfill-days could be gained,** at 15 landfills: four at Rio Vista, three each at eight
  others, including Newby Island and Potrero Hills, and one each at six.
- **40 landfill-days can be used for the test.** Carbon Mapper lists a plume on 22 of them and none
  on 17. One is unclear and left out.
- **The test has not run.** NASA's archive refused the project's access token, which has expired.
  No image has been read, so nothing is known yet about how well the search works.
- **No estimate changes.**

## Still to do

- **The owner renews the NASA Earthdata token.** Then the images can be read and the test run.
- **Read NASA's data use policy** and confirm the terms. The page could not be opened automatically.
- **If the test passes:** find a sourced detection limit for these flights and a way to tell
  cloudy images apart, then add the 34 days as a source of their own. If it fails, they stay out.
