# Expanding the paired camera cache

See the [movement follow-up](../stability/README.md) for the flashing in this experiment, the regular renderer fix and the 815-view alternative.

## Findings

The expanded cache fits **773 exact camera and depth pairs** in 8 MiB while keeping all nine missions. This is 2.39 times the previous 324. The green floor fix is also in the regular build. The cache is experimental and requires a separate build. It only accelerates Shared Tiles on the first map.

| PyBoy test | Previous paired | Expanded | Expanded hits / attempts |
|---|---:|---:|---:|
| Spawn turn | 34.64 | 33.45 | 168 / 168 |
| Turn and shoot | 33.45 | 32.45 | 163 / 163 |
| First two seconds walking | 12.94 | 17.92 | 21 / 37 |
| Computer room fight | 12.74 | 23.69 | 120 / 120 |
| First two seconds climbing | 11.45 | 11.95 | 2 / 24 |
| Turn on the zigzag | 10.35 | 10.75 | 8 / 55 |
| Turn 32 units ahead | 20.51 | 20.71 | 0 / 104 |
| Forward and right | 16.13 | 15.93 | 0 / 81 |

These are world pages published per emulated second with sound on. The two short tests last 120 LCD refreshes. The others last 300. A second run with hooks must reproduce the first run's metrics, including actions, health and queues. A draw can straddle the measurement boundary. Both computer fights fired 13 shots, finishing at 10 and 28 health respectively. Timing changes can alter how much damage the player takes. Holding forward for the full five seconds includes roughly two seconds at an obstruction on both walking tests. Those rates were 8.76 → 11.35 on the straight walk and 6.97 → 7.37 at the stairs. The 10 FPS target remains unmet on that longer stair test.

The 123 inspection cameras went from 7 cache hits to 123. The downsampled PC background score rose from **31.62% to 36.20%**. Edge match rose from 30.35% to 41.64% and exact RGB555 agreement from 1.48% to 3.66%. PC captures are averaged in 4 × 4 blocks and resized to 160 × 112. The primary score allows two steps in each five-bit channel. The edge score uses the same tolerance within the PC surface boundary mask. Actors, gun and status bar are excluded. Of the 123 views, 78 improved, 39 declined and six tied. Only 15 reached 50% agreement. The close wall in edges-002 fell from 72.50% to 20.88%.

### Can this cover the entire first level?

No. [The independent playthrough](route_keys.py) supplied 1,734 draw keys with 1,729 distinct poses and height states. The previous set matched 11 draws (0.63%) and the expanded one matched 15 (0.87%). This is an offline exact-key comparison with a completed v89 input recording. It does not claim that the inputs complete the level in these new builds. The generator never reads this recording. Even the recorded route has more than twice as many distinct keys as the cache has entries. The earlier 7,594-position grid alone has 1,944,064 heading combinations before accounting for changing geometry.

In the [strip reuse test](reuse.py) each recorded camera was projected independently. A section matched if a cached section in the same screen row had exactly the same tile numbers, palettes, banks and flips at any horizontal offset. Expanded maps contained 87.65% of the individual tiles, 41.11% of the two-tile groups, 14.63% of the four-tile groups and 1.22% of the full rows. These are offline map matches. Finding a matching strip requires computing the desired output first. It gives no guarantee the underlying geometry or actor depths agree. Short sections keyed by native surface and depth inputs would be a better candidate for further work than adding full turns at isolated points.

## Building the cache

The [previous paired build](../four/paired.md) stored 324 exact camera poses on the cartridge. This trial keeps that set and tests adding the remaining fixed inspection cameras, samples from forward movement, and more turning angles. The generator uses camera coordinates from the audit. It never reads PC image values to select a tile. Scores on these cameras therefore measure known views. Coverage measured against a separate playthrough serves a different purpose.

[The input collector](samples.py) starts from the pinned v90 ROM and P, takes independent live depth and clipping records from v90 and asks the existing projector for each background. The candidate pool has 1,264 entries including 116 new inspection views, 31 movement samples, 35 stair samples, 251 more computer room headings, 251 more walkway headings and 256 headings at the shifted start. The pool is larger than the free cartridge space.

At one stair camera the step records exceed the previous 255-byte limit. The wide collector checks the full length from the 20 lane counts and keeps the low byte only as a consistency tag. Legacy builds still use the earlier guard. No step is truncated.

## First layout

A [map stream](strips.py) reuses strips from the preceding row or the last decoded cell, with 16 shared local tile books and a larger common dictionary. Each tile carries its bank, flip bits and palette. A [geometry stream](zipdepth.py) reconstructs each depth using its face bin, stores exceptions explicitly and run-length encodes the material and clip counts. Backward references share matching step sections within a 4,000-byte chunk. They point at data in the cartridge itself, so jumping between poses requires no previous frame.

The directory in bank 505 checks both coordinates, heading, sector, eye, door and all 85 live height pairs. On a miss the game renders the frame normally. The assembler restores mapper state between groups of reads. A best-fit allocator leaves a guard block at the end of existing data. All addresses depend on the exact v90 build.

Before the additional depth differences and hazard changes, 757 views occupied 219,659 map bytes including 12,288 bytes of dictionaries, 69,027 bytes of geometry and 13,220 bytes of index and guards. In PyBoy, [the joint check](checks.py) verified all 1,514 observed draws for those views, including both live coordinates changing independently and a distant floor, ceiling and door changing and reverting. The held-out route had 15 exact matches in 1,734 draws, up from 11. A guard test that changed the high byte of Y by 17 moved the player outside the level. The corrected test changes the low byte in bounds.

## Depth differences and staging

The [SM83 depth reader](zipdepth.asm) decodes two face-bin differences per byte. Values 1–15 represent signed changes of −7 through +7 relative to the previous lane. Zero selects an absolute face, including each first lane. An absent face retains the explicit depth that controls sprite clipping. For the same 757 cameras, this cut the depth stream from 69,027 to 65,535 bytes. All 123 measured backgrounds were pixel-identical. The 253-byte kernel fits in the 256-byte WRAM reservation.

A separate [SRAM trial](turbo.asm) stages tokens before switching to the shared dictionary. It costs an extra byte per camera. At 757 cameras, firing while turning went from 32.25 to 32.45 world FPS, but fighting in the computer room fell from 23.69 to 23.49. The final build uses the direct reader.

## Why the liquid disappeared

The native material lookup translated liquid cells through a general brightness fit. Against the dark wall ramp there was very little green left to see. The [native compiler](../native.py) now preserves the wet half of mixed cells across eight profiles. It maps liquid, ripples, dry earth and shadow to a dedicated four-color ramp. The Shared Tiles loader uploads it once with the LCD off. All 39 changed lookup entries use existing tile patterns. This fix is in the normal project for all nine maps. It works on cache misses.

[The projection pass](liquid.cpp) uses the current sector heights and material tags to trace four subpixels per LCD pixel. This accounts for cameras directly on portal boundaries. The projected backgrounds use the same wet and dry shapes. At the bend, a second problem was a gray vertical face between the path and pool. Checking the facing lower wall lets the compiler tint the high part brown and the bottom eight world units green. The lower-wall treatment is specific to the projected path. The ordinary renderer continues to draw the floor using its existing 20 samples.

Three projected variants used the same 773 poses. Applying color to the floor alone scored 36.2090% PC agreement. Adding a ten-unit green band to the lower wall scored 36.1986% and still left a gray upper face. The brown upper face with an eight-unit green border scored 36.2026%. The small color difference was worth keeping to remove the gray patch.

The [angle sweep](walkway.py) reads background pixels directly from the emulated LCD at (3824, 1278). It counts visible green inside the geometric liquid floor footprint where the five-bit green channel is at least 5 and exceeds both other channels by 3 or more. This is a visibility test. It does not score the color of the original PC game. A correctly colored lower wall lies outside the horizontal footprint.

- The regular ROM went from 0 to 256 headings with visible green. The expanded ROM showed green for every heading, including 21 hits and 235 misses. The old paired ROM produced one qualifying pixel over the whole sweep.
- The [offline mask check](validate.py) includes both the floor and the green wall border. Of 1,264 candidate projections, 991 dry views were identical before and after. One of 273 wet views showed only a 1.5-pixel sliver, below the threshold of six pixels per tile. Closing the liquid sectors removed the visible floor at the test camera.
- The rebuilt regular game and the equivalent overlay on v90 produced identical background captures for all 123 poses. Compared with original v90 the change alone affected eight views. The walkway improved from 63.50% to 63.59% PC agreement. The average fell from 31.78% to 31.68%. These measurements are separate from cache expansion.

## Verification and reproduction

The final build adds 16 headings around the zigzag to the 757-view layout. It uses 224,813 bytes for maps and dictionaries, 68,072 bytes for depth, and 13,476 bytes for indexing and guards. The 306,361-byte total excludes code. Another 8,651 bytes are split between unused fragments in the allocation pool. The remaining space is too fragmented to treat as a single bank. Header and global checksum checks passed for the diagnostic. No physical cartridge was tested.

The normal build, v90 and the expanded diagnostic each booted a combat encounter on every map. Each ran for 120 refreshes with right and fire held and zero queue overflows. The mean was 10.56 world FPS for v90 and the regular build, and 10.62 for the diagnostic. The regular ROM SHA-256 was `3c8c8c20b8a379973debb48ed0745754bc97ca2a0158509e88cd0f805e796558`.

- [Build comparison and hashes](results/summary.csv), [controls and hit counts](results/timing.csv), [all camera scores](results/poses.csv), [offline section matches](results/reuse.csv).
- [Decoder verification](results/checks.csv) covers 1,546 expanded draws across all 773 keys. An independent capture validates the tile IDs, attributes, depth, face, material, tangent and active clip records at every stored pose.
- [Projected masks](results/hazards.csv), [actual walkway LCD sweep](results/walkway.csv), [regular build pixel changes](results/production.csv) and [nine-map smoke tests](results/missions.csv).

Start in Cartridge with the pinned ROM, debug symbols, Python environment, PC fixtures and toolchain from [the earlier trials](../four/README.md). First produce the v90 P build and reference files with that study. Keep the pinned v90 ROM unchanged. The independent route test also requires the original local v89 ROM at `build/graphics-v89/textured-play-v89.gbc`. The normal project build can be placed at `build/shared-v90/sections/live.gbc` to include the source-build checks. No generated art, game ROMs, PC screenshots or gameplay recordings are checked in.

```sh
PYTHON=python3 sh experiments/tile-lab/sections/run.sh
```

[The runner](run.sh) writes the results into `build/shared-v90/sections`. Open `hangar.html` to browse all 123 cameras and `walkway.png` for full gameplay screens. With FFmpeg installed, `comparison.mp4` shows 1,140 real-time LCD refreshes from five independent input comparisons. The file is silent. All builds and measurements keep sound emulation enabled for the controller tests. Use `expanded.gbc` for the experimental cache. The project build uses the regular renderer.
