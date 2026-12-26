# Shared scenery spans on Game Boy Color

This tests the [renderer headroom proposal](../panorama/HEADROOM.md) on six independent 8 MiB MBC5 cartridges. **Keep the playable v89 build as it is.** The experiment speeds up motion and combat inside the sampled regions. Textured Play still gives a closer image in seven of the eight reference views. The largest remaining speed limit on the mixed route is coverage.

A [follow-up material experiment](SURFACES.md) adds distance shading and surface detail while keeping the dense depth records.

## Which change mattered?

At 80 samples, moving the camera between 8-unit grid points almost doubled the visible walking rate relative to the 16-unit grid. The two variants published 33.35 background pages/s in the entry hall. With 16-unit spacing, a lot of those pages showed exactly the same scene. Raising horizontal detail alone barely changed the update rate or the reference error.

All rates below count distinct background changes per emulated second. The standard v84 Fast Play column controls for the gameplay harness. v89 is the current Textured Play comparison. The last two columns both use 80 horizontal samples.

| Test | v89 | v84 | 16-unit grid | 8-unit grid |
| --- | ---: | ---: | ---: | ---: |
| Entry turn | 24.89 | 30.06 | 34.84 | 34.84 |
| Walk straight | 13.44 | 14.93 | 15.43 | 29.37 |
| Turn and fire, two soldiers | 18.91 | 22.40 | 30.61 | 31.61 |
| Walk and fire, two soldiers | 9.77 | 10.86 | 15.20 | 23.89 |
| Turn beside stairs | 17.67 | 22.65 | 33.85 | 33.85 |
| Climb stairs | 10.93 | 13.11 | 13.84 | 25.49 |
| Turn at closed door | 26.13 | 31.61 | 34.84 | 32.10 |
| Turn and fire in computer room | 13.44 | 15.43 | 25.63 | 25.14 |
| Turn and fire on zigzag | 9.95 | 11.70 | 24.64 | 24.39 |
| Walk toward elevated enemy | 7.21 | 8.24 | 10.30 | 14.42 |
| Mixed input, 1,209 refreshes | 11.41 | 12.94 | 12.89 | 14.57 |
| Same replay, 611 refreshes with directional input | 18.08 | 20.33 | 21.41 | 24.05 |

The denser build passed the 20/s directional-input target and 15/s walk-and-fire target in these tests. The full 20.24-second replay stayed below 20/s. It includes firing in place and pauses. Only 134 of 350 draws hit the new path in a separate instrumented replay. The longest unchanged view lasted 3.10 seconds at a fixed pose. Restricting waits to contiguous directional input gave 151 ms on the replay. Walking and firing produced a **218 ms** gap between refreshes 3 and 16, spanning six player poses. Three intervening background swaps repeated the same picture. The 150 ms goal remains open.

## Quality and space

| ROM | Grid spacing | Horizontal samples | Material error | Surface group error | RGB error | RGB error over tile averages |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Textured Play v89 | live | | | | 23.94 | 16.73 |
| view20 | 16 | 20 | 1.48% | 0.74% | 27.87 | 20.22 |
| view40 | 16 | 40 | 4.41% | 2.35% | 27.86 | 20.32 |
| view80 | 16 | 80 | 5.28% | 2.90% | 27.82 | 20.27 |
| dense20 | 8 | 20 | 1.97% | 1.27% | 28.01 | 20.30 |
| dense40 | 8 | 40 | 4.83% | 2.94% | 27.97 | 20.61 |
| dense80 | 8 | 80 | 5.74% | 3.46% | 27.86 | 20.57 |

Material and surface group errors compare the decoded classifications with each build's own uncompressed rays, before fitting hardware patterns. Group error merges several wall finishes. A low score can still hide detail lost at coarse sampling. RGB columns report mean absolute channel differences on a 0–255 scale across eight matched PC stills. Lower is better. The last column averages colors in each 8×8 cell before measuring. Neither metric is a pixel-match percentage.

At the zigzag, dense80 reduced RGB error from 16.27 to 15.38. In the stairwell it increased from 15.34 to 23.26 at the foot and from 21.08 to 27.43 at the landing. The nearest door reads as a shutter, but its metal surface and the beams around the landing lose detail. The computer banks become a continuous dark panel. The door-open reference exercises the live fallback. The comparisons stage fixed poses and hide actors except in the entry view. The video keeps actors active. Matching inputs can produce different positions, headings and damage because the simulation sees inputs at different times.

### How it works

1. Trace finite level boundaries through variable-height openings at build time. Classify surfaces from the existing geometry metadata. A view contains 56 vertical bands. Each 8-pixel hardware column combines one, two or four angular samples. The 80-sample option is a sampling budget. Tile sharing and rounded bearings can still merge adjacent details.
2. Reduce material patterns to 254 entries. Cluster short vertical sequences independently, and select among stable resident shapes and 18 procedural patterns in unused slots. Two more entries provide shutter bands. No PC reference pixels enter this process.
3. Each 16×16 map cell uses 1,024 bytes in either format. The baseline stores 128 bearings with four span indices, two wall depths and a lower clip per bearing. The dense format stores four viewpoints, each with 64 bearings. Each four-byte record selects three spans and a joint pair of depths and lower clip. Both fit 868 cells in 872 available slots, using 888,832 bytes for the records. The dense version samples 3,472 positions.
4. Native SM83 code reads 20 records per view, writes 280 tile numbers and attributes, and passes 40 perspective-adjusted depths plus up to 20 lower clips to the existing sprite pass. Controls, damage, enemy movement and sound run on the pinned v84 harness. This lab copy uses 40 detailed-mode data banks and locks the harness to Fast Play. Its coverage is five rectangles in map one. Active doors, changed door heights, moving floors and out-of-range positions go to the existing live renderer.

The compact depth table introduces median, 95th-percentile and maximum errors of 12, 40 and 272 world units against the original four-unit radial samples. Active lower clips differ by 2, 7 and 26 screen pixels at the same percentiles. The camera grid, angle quantization, single lower edge and limited cosine table add other errors. Arbitrary altered geometry and all-map correctness remain unverified.

## Iteration log

- A first version borrowed 208 live background patterns. It ran at 34.84/s turning and 14.66/s advancing and firing. Repeated riser lines made the tall ledge resemble stairs and a tiled grille obscured the door. It also overwrote graphics needed by the fallback. Discarded.
- Reused stable hardware shapes, reserved 18 new patterns, distinguished short steps from tall platforms, separated shutter bands, and disallowed diagonal primitives on straight wall joins. The 16-unit grid still repeated frames when moving forward.
- Packed four nearby viewpoints into the same storage. A stack-order bug in the first decoder produced vertical bars. Restoring the column counter before opening the depth table fixed the corruption. The independent native lookup test now covers both layouts.
- The first compact depth fit hid the elevated enemy for six refreshes on one movement route and three on another. Refitting the representatives six times reduced the 95th-percentile wall error from 56 to 40 units. Equal weighting still lost the stationary enemy. Tested above-horizon seed weights of 1.25, 1.5, 1.75, 2, 2.25, 2.5, 4 and 7. The 1.5 weight retained the 40-unit result and passed the seven ledge runs. Larger weights could increase overall wall error to 88 units at the 95th percentile. No actor or room coordinates enter the fit.
- Added a distinct sill to high openings and checked every initially closed door before trusting cached geometry. Repeated all six builds and both controls.

## Validation and reproduction

Run `./experiments/split-view/run.sh` from Cartridge with the [panorama prerequisites](../panorama/README.md), the existing v89 Textured Play ROM, PC comparison fixtures and ffmpeg. Set `PYTHON` to override the local Chromatic toolchain interpreter. Generated ROMs, reference pictures and video stay in `build/split-view`. The script rebuilds the six ROMs and produces `comparison.mp4`, `comparison.png`, the full `contact.png`, timing and image CSVs, test logs and hashes.

- [Timing results](timings.csv) use the PyBoy CGB clock with sound emulated. Decode the active 160×112 background on each page swap. Count changes in visible palette indices, excluding the HUD, hardware sprites, repeated pages and palette-only flashes. Software-composited objects can affect the background. Timings use no hooks. A separate run counts hits and draws.
- [Input windows](motion.csv) count changes occurring while a direction is held. A delayed draw can cross an input boundary. [Image errors](images.csv) include each pose separately.
- Each build checks every stored position at one heading and all 256 headings at five locations. The checks compare the native tile, palette, depth and clip output to the compiled tables. All 20,700 sampled draws across six ROMs matched. This verifies decoding. A lossy table can still assign the wrong surface.
- Each ROM also checked 192 transitions back to the live renderer against v84, eight live door states and seven ledge runs. The moving tests retained at least eight warm enemy pixels per refresh. The stationary test recorded incoming projectiles and health loss.
- The comparison video shows successive gameplay trials at native speed, one encoded frame per LCD refresh, without audio. The two-soldier trial temporarily relocates two actors in the test harness. The ROM itself keeps its original spawns. ModRetro's emulator also booted dense80 and accepted movement, turning and fire. No physical cartridge was tested.

The next useful test is to keep the denser sampling only where it improves motion, preserve precise depths at openings, and let the detailed renderer supply the surface artwork. Measure the blend at cache boundaries and during the first shot before expanding coverage.
