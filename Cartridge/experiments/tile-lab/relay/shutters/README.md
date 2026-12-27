# v120 · Smoother Hangar doors

This experiment builds on [v119](../doors/README.md). Press **Start** to play in Shared Tiles and **B** to operate a door. Both [cartridges](results/builds.csv) use 8 MiB MBC5. The changes target the Hangar's 160-column primary cache and 40-ray Relay path. The standard GB Studio export and desktop player are separate builds.

## What the player sees

The first door now starts moving about 134 ms sooner. Its warning stripe stays together more often at an angle. The steel rails have recessed fasteners, and the cached view has clearer panel borders, lamp housings and side returns. The concealed wall keeps its plain finish.

The [opening test](results/opening.csv) starts at the B press with normal gameplay, both caches, actors, weapon and HUD. The [per-frame log](results/lifts.csv) records the actual projected height and changed pixels in the 160 × 112 playfield. Every counted update changed the image. Watched and uninstrumented runs produced identical frames and timing.

| First door | v119 | v120 |
|---|---:|---:|
| First LCD change after B | 15 refreshes (251 ms) | 7 refreshes (117 ms) |
| Distinct moving updates | 8 | 10 |
| Last completed page flip | 62 | 65 |
| Fully open on the LCD | 63 refreshes | 66 refreshes |
| Updates per second through last flip | 7.71 | 9.19 |
| Updates per second including final scanout | 7.58 | 9.05 |

The extra intermediate views smooth the start. The complete opening takes three more display refreshes, about 50 ms. The simulation still advances collision on the original four-tic schedule. The opening remains below 10 FPS.

## What changed in the renderers

* [Cached metal surfaces](primary120.py) use procedural shading in face coordinates, including separate wide and narrow pressure plates, the recessed wall and the fixed entrance shutter. Only neutral metal on the plates gets new shading. The [repack](results/cache.csv) changed 5,127 cells in 228 of the 1,336 cameras compared with v119. It saves 171 bytes, leaving 29,547 bytes in the paired allocation. The other change counts in that CSV refer to the common v118 source. Neither renderer reads the PC images to generate tiles.
* [Live trim](rails120.py) reuses an existing bolt tile and keeps the slots aligned across shared narrow and wide profiles. Stronger grooves and repeated bright edging interfered with the panel outlines. The selected treatment trades a small amount of exact color agreement for legible fasteners.
* [Stripe placement](phase120.asm) measures down from the upper edge of the warning band. A 180° tile rotation places the center at either 2.5 or 5.5 pixels within a row while retaining the diagonal direction. The crossover depends on the projected step. It uses the final free door profile code and needs no additional VRAM tile. The four-pixel aperture samples still clip independently.
* [Motion and reuse](speed120.asm) let Shared Tiles redraw intermediate positions on the Hangar. The first fractional height is available while the collision plane is still closed. The routine checks the active flag before consulting door state. Within one pass, identical unclipped strips reuse the already painted part of an earlier ray. Each key includes profile, signed height and depth. Clipped rays bypass reuse, and the eleven records are invalidated before each pass. The two depth lanes remain independent. Geometry keeps its existing redraw rule. Other missions get no extra redraws.

## Stripe placement at an angle

The [42 camera tests](results/slopes.csv) cover seven headings on each side of sectors 4, 76 and 81. The concealed wall has no stripe. The harness isolates each leaf, reads the amber pixels and compares their centers to the projected line seven world units above the sill. This is a geometric test. These angles have no matched PC captures.

| [Full angular sample](results/stripes.csv) | v119 | v120 |
|---|---:|---:|
| Visible stripe columns | 311 | 365 |
| Interior breaks between visible columns | 10 | 0 |
| Steps of at least 8 pixels | 41 of 259 | 6 of 323 |
| Average absolute vertical error | 2.45 px | 1.60 px |
| Worst step | 8 px | 8 px |

On the [same 311 visible columns](results/matched-stripes.csv), error fell from 2.45 to 1.65 px and large steps from 41 to 6 out of 259 pairs. The common subset omits the newly filled positions. Its gaps are inherited from that selection. The remaining full-tile jumps can still be seen at some headings.

A preliminary flip measured from the bottom reduced jumps but pushed average error to 3.95 px. The [threshold sweep](results/phase-trials.csv) compares the top-relative adaptive rule with 13 fixed cutoffs. Several fixed values tied on this set at distance 82. The selected adaptive rule also uses the sample distance as the player moves.

## Pixel comparisons

The [camera results](results/views.csv) report **close / exact** percentages against PC backgrounds averaged in 4 × 4 blocks and aligned to 160 × 112. Close allows two levels per five-bit RGB channel. Exact requires agreement on all three. The matched backgrounds exclude actors, gun and HUD. The primary cache serves all 123 test positions. Relay is tested independently by disabling the primary directory in emulator memory for the forced captures.

| View | Primary v119 | Primary v120 | Relay v119 | Relay v120 |
|---|---:|---:|---:|---:|
| [Closed face only](results/regions.csv) | 57.32 / 11.95 | 59.26 / 13.60 | 65.44 / 15.52 | 65.66 / 15.37 |
| Closed full view | 54.97 / 11.56 | 57.75 / 12.92 | 58.01 / 13.30 | 58.19 / 13.18 |
| Open corridor | 52.47 / 13.28 | 53.85 / 13.29 | 48.45 / 11.61 | 48.45 / 11.61 |
| Fixed entrance | 54.98 / 14.15 | 56.07 / 14.79 | 33.37 / 7.20 | 33.37 / 7.20 |
| [All 123 views](results/accuracy.csv) | 41.09 / 6.59 | 41.13 / 6.61 | 44.00 / 7.33 | 44.00 / 7.33 |

The primary close score rose on five views, tied on 117 and fell 0.067 percentage points on `portals-006`. Relay changed only the closed-door score. Directly resizing the PC capture without the preliminary average gives 53.50% to 56.67% close for the primary closed view and 57.77% to 58.03% for Relay. The [123-view aggregate](results/accuracy.csv) remains well below the 50% target.

## Performance and tests

[Route timing](results/timing.csv) counts completed page flips per emulated second. The two groups use different routes, each averaged with equal weights. All timings retain both cache paths. The [810-refresh input sequence](results/controls.csv) includes movement, turning and firing.

| PyBoy run | v119 FPS | v120 FPS |
|---|---:|---:|
| Six primary routes | 33.15 | 33.12 |
| Six offset routes | 15.00 | 15.00 |
| [Continuous play](results/continuous.csv) | 21.24 | 21.24 |
| Primary combat | 29.27 | 29.07 |
| Offset combat | 12.34 | 12.34 |

The [patch comparison](results/ablation.csv) holds the v119 map cache fixed. Stripe placement alone gave 7.58 FPS, adding rails gave 7.71, and adding only reuse to the visual changes gave 7.47. Fractional redraws with reuse bypassed gave 8.02. The full live combination gave 9.19. Copying two bytes per loop, invalidating depth instead of length, and grouping equivalent left-pass profiles all finished after 65 refreshes in separate trials. None improved the final rate.

A separate [eight-approach test](results/approaches.csv) hides actors and hardware sprites and holds other doors open. Mean opening rate rose from 7.34 to 9.37 FPS. Every side showed an earlier first update. The slowest case remains sector 76 viewed from (3808, 1972) at 5.50 FPS, followed by the reverse side of sector 81 at 6.34. These isolated figures should be compared only within that test.

* [Controller cycles](results/check-cycles.csv) opened and reclosed all four mechanisms from both sides. [Scheduler tests](results/check-schedule.csv) covered 864 combinations of mission, view, door mode and pending redraw.
* [Reuse](results/check-reuse.csv) matched the direct painter in 352 cases, including 132 hits and 88 clipped bypasses. [Native spans](results/check-native.csv) covered 2,048 cases and 15,208 tiles. [Split tests](results/check-split.csv) covered 68,880 decisions and 9,840 depth values.
* [Primary checks](results/check-primary.csv) verified all 2,672 decoder returns and eleven guard misses and restorations. [Projection](results/check-projection.csv), [grid rays](results/check-rays.csv), [atlas](results/check-atlas.csv), [display modes](results/check-modes.csv) and [all nine missions](results/check-missions.csv) passed.
* The ROM rebuilt byte-for-byte. ModRetro verified the header and ran the same image through walking, turning, firing, reversing and opening and closing the map. No physical cartridge timing was measured.

## Reproduce

Use the [v119 inputs](../doors/README.md#reproduce) and a Python interpreter with the benchmark dependencies. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/shutters/run.sh all
```

The [runner](run.sh) supports `build`, `check`, `before`, `after`, `report`, `trials`, `approaches` and `motion`. The [report](bench120.py) verifies hashes and matched poses before combining captures. Source and CSV results are tracked. The ROM, game data, emulator captures and PC references stay local.

Find `shutters.gbc` in `Cartridge/build/shared-v90/shutters/` alongside `pc-native.png` (direct PC resize), `doors.png` (4 × 4 PC average), `angles.png` (both sides of every mechanism), `opening.png` (actual B-button sequence) and `rooms.png` (other environments).
