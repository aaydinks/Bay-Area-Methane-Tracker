# PR #135: A tested way to search NASA's AVIRIS-3 images

**Status:** merged 2027-01-02 · [pull request](https://github.com/aaydinks/Bay-Area-Methane-Tracker/pull/135)

## In one sentence

NASA has methane images of 15 landfills on days the project knows nothing about; this adds a way
to search them for plumes and a test that search had to pass, and the search failed the test, so
those days do not count.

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
- **The search failed the test.** On days where Carbon Mapper lists a plume, it found one on 9
  of 22. The pass mark was 80%.
- **It sees large plumes and misses smaller ones.** It found the plume on most days at Newby
  Island and Keller Canyon, and on no day at Vasco Road, Yolo Central, Kiefer or Highway 59.
- **It rarely finds a plume that is not listed:** 1 day of 17, which is within the pass mark.
- **Its rates are low,** about a third of the published ones.
- **No estimate changes.** The 34 days stay out.

## Still to do

- **Nothing is changed to make the test pass.** Adjusting the search after seeing the answer would
  make the test worthless. A better search would need its own pass mark, fixed in advance.
- **Read NASA's data use policy** and confirm the terms. The page could not be opened automatically.
