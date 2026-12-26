# Project a full view before choosing tiles

This is an independent renderer and timing experiment. [BX3D](https://www.bxfoundry.com/bx3d/) describes a shared 8×8 library across precomputed angles. [Breathing Earth](https://www.bxfoundry.com/breathing-earth-nes/) also prepares walking views and applies ordered dithering. [nes3d](https://github.com/vidstige/nes3d) discusses pattern clustering with flips. These are research references. No code, textures or pictures from the demos are required.

## First trial

The column experiment could move one split inside a tile. Here a pinhole camera traces both axes at twice the output resolution from the local geometry fixture. The renderer walks intersections in depth order for each ray. Portal floors and ceilings clip what is visible beyond them. All 20 material patterns are generated locally from math, including plating, slats, a ridge skyline, instrument lights and separate liquid and step surfaces. An early projection showed solid walls between sectors open to the sky. A shared-sky ceiling now keeps the sky visible above the lower roof. The projector uses only geometry, names identifying surface classes and camera coordinates. The PC framebuffer is kept out of projection and compression.

The encoder chooses one four-color RGB555 palette per tile, projects samples onto its color ramp and applies a fixed dither before matching a 2bpp pattern. A library of straight cuts and solids plus iteratively fitted patterns supports both hardware flips. The training inputs are synthetic views around four positions and along one walk. The 123 audit pictures do not enter training. Some cameras overlap the motion set.

* [CGB transfer](transport/README.md) verifies complete 160 × 112 framebuffer images and the display-only upper bound. This is a standalone diagnostic.
* [Live timing](live/README.md) exercises a five-palette, 240-tile version on the existing v84 timing fixture. One camera group fits at a time. All [1,264 map and depth records and 28 sampled screens](results/mixed-checks.csv) passed verification. [Measurements](results/mixed-timing.csv) include intentionally out-of-range walks. Exclude the longer forward and attack runs because the fallback expects the original artwork.
* The normal project, preview and cartridge remain unchanged. Results are emulated. There is no complete movement cache, live door system or new game release here.
