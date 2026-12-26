# Movement, lighting and the paired cache

The normal project and the [773-view experiment](../sections/README.md) showed different problems. The regular Shared Tiles renderer now changes the neutral palette when it presents the new page. The web preview includes that fix. The alternative cache remains an experiment for the first map. Neither change adds a menu setting.

## What flashed

**Lighting arrived early.** The game wrote the new sector's neutral colors into background palette 5 while it was still displaying the previous room. In a 1,209-refresh controller run, four of five writes started during visible lines and all five preceded the refresh that published the intended page. The renderer now puts a light index in unused attribute column 24 of each render buffer. Both presentation paths read it during VBlank. The new run had 219 draws, 219 page flips, five changes on the corresponding refresh and zero visible-line writes. The last observed flip was on line 150. [Trace](results/light.csv) · [Probe](lighting.py)

The regular build retained the same world FPS on all ten moving input tests. It matched every pixel of all 123 static backgrounds, 21 actor checks and the 256-heading liquid sweep. A bright adjoining sector can still change the whole neutral ramp in a single frame.

**A cache hit could change the entire picture.** The earlier experiment alternated detailed preprojected walls with ordinary live geometry, sometimes multiple times per second. The two paths also applied lighting differently. Deferring palette changes alone cannot reconcile the shape and shading of those walls.

**The same camera can have a different set of loaded map cells.** A fresh camera and a moving camera can have different ray-grid origins at identical coordinates. At (1856, 1353), heading 192, origins (80, 48) and (80, 64) differed in 46 of 280 cells. Reusing the wrong geometry also changes clipping. The [window check](window.py) packs the origin into an existing byte and checks uniqueness over the reachable local neighborhood. Sector 4's ceiling still participates in the hash and the comparison of all 85 height pairs.

## What worked

[The reader](steady.asm) stores the light in the two implied bits of a map address and stages it on the incoming page. [Native map capture](native_maps.py) records the same output as a live draw before switches, HUD or actors. The [moving version](moving.py) adds 21 records from each of two controlled walks. It repeats selection four times since faster rendering changes which intermediate positions are drawn. Sixteen additional records share a camera key with an existing record and use a different grid. These two walks are training routes.

| Test | Regular before and after | Previous cache | Guarded native, 773 | Guarded native, 815 |
|---|---:|---:|---:|---:|
| Opening walk, 120 refreshes | 11.95 | 17.92 | 13.44 | 19.41 |
| Walk, 300 refreshes | 7.57 | 11.35 | 8.16 | 10.75 |
| First 120 stair refreshes | 11.45 | 11.95 | 11.95 | 15.93 |
| Stairs, 300 refreshes | 6.97 | 7.37 | 7.17 | 8.76 |
| Turn at spawn | 22.90 | 33.45 | 33.25 | 33.25 |
| Turn and fire | 18.12 | 32.45 | 32.45 | 32.45 |
| Computer room combat | 12.74 | 23.69 | 24.69 | 24.69 |
| Walkway turn | 10.15 | 10.75 | 10.95 | 10.95 |

World FPS counts actual map page flips at the emulated LCD refresh rate. Numbers above use identical held controls with independent game timing and sound emulation enabled. The longer walks include reaching obstructions. [Full measurements](results/motion.csv)

For each refresh we measured the mean RGB value across the top 80 rows, excluding the weapon and status area. We counted consecutive refreshes with an absolute change of at least 15 on the 0–255 scale. This heuristic includes real changes of lighting and scenery. It can miss local flicker. The five-second walk went from 14 large changes to 2, including the visible transition into the lit area. Over the first two seconds the count fell from 11 to 1. Neither build changed the measured area at rest.

| Variant | Large opening changes | PC agreement | Edge agreement |
|---|---:|---:|---:|
| Earlier projected cache | 11 | 36.20% | 41.64% |
| Projected cache with grid check and synchronized light | 5 | 36.20% | 41.64% |
| Projection only at the two complete sets of 256 headings | 1 | 31.55% | 29.89% |
| Native maps at every hit, 773 or 815 records | 1 | 31.68% | 29.94% |

The two complete sets still switch style on departure. The native variants keep the same style throughout at the cost of some detail. [Scores and hashes](results/score.csv) use the previous 123 known backgrounds and PC 4×4 references. Agreement allows a difference of two five-bit levels per channel. The 815-view variant reproduces the regular backgrounds exactly. During gameplay the animation phase can differ. At the walkway, ten refreshes after camera setup, one sprite was one pixel farther right. Hiding sprites removed the entire difference.

The 815 entries use 127,596 bytes of maps and dictionaries, 75,316 of geometry and 14,148 of directory and guards. The directory is full. The build still fits in 8 MiB. All 1,546 original and 84 additional decoder returns passed the map, depth and clipping checks. The two longer walks produced 43 hits, 30 ordinary misses and 25 rejections due to a different grid. Both builds ran a 120-refresh combat test on each of the nine maps with no queue overflows. [Mission results](results/missions.csv) are emulator checks. Physical cartridge timings remain unverified.

## Where to spend the next effort

1. The [independent route](results/coverage.csv) matched only 12 of 1,734 draws (0.69%) against the 815-entry directory. This compares the actual saved camera, heights and grid from a different v89 playthrough. The earlier 15 matches ignored grid differences. Cache reusable groups of wall and portal intersections by region and direction. Reproject from the current eye and keep exact live checks at moving doors, stairs and occlusion boundaries.
2. [Banked call timings](results/profile.csv) put the live BSP pass at 43.89% of the opening walk and 40.34% of the climb. Measure ray traversal and surface filling separately before changing resolution. On turns the shared tile conversion alone took 15.76%. Test emitting final tile and attribute pairs directly as a second experiment. The profiler charges static helpers and interruptions to the active banked caller. Each instrumented run matched its uninstrumented control.
3. Improve the common live image first. Try stable wall seams and slope-aware edge tiles for depth breaks on stairs, then apply those same tiles when generating cache entries. Require a cached image and its live counterpart to match at the same camera and scene state. Retest on unseen walks, including turns at doors and short reversals through light boundaries.

## Reproduce

Start with the local [sections prerequisites](../sections/README.md) including the original live.gbc and expanded.gbc and their measured arrays. Keep the pinned pre-fix ROMs for comparisons. Build the current native project with debug artifacts at `Cartridge/build/shared-v90/flash/fixed.gbc`. From Cartridge run the following with PyBoy 2.7 and the earlier toolchain.

```sh
PYTHON=python3 sh experiments/tile-lab/stability/run.sh
```

The script leaves results in `build/shared-v90/flash`. The stand-alone experiment is `moving.gbc`. With FFmpeg installed, `after.mp4` shows that experiment alone and `motion.mp4` pairs it with the older flashing build. Both are silent, real-time recordings of the emulated LCD. The project build and web preview use the regular renderer.
