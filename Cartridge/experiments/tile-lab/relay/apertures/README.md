# Hangar door performance · v121

The [10 FPS test](results/budget.csv) passed on both sides of all four first-level doors in Shared Tiles. With actors enabled, the slowest opening went from **4.90 to 12.86 FPS**. Pressing B and then walking through took the slowest two runs from **4.48 to 10.45 FPS**. These are averages over individual runs in PyBoy. A single frame can still last more than 100 ms.

## Results

| Test | v120 minimum | v121 minimum | v120 mean | v121 mean |
|---|---:|---:|---:|---:|
| [B with actors](results/approaches.csv) | 4.90 | 12.86 | 8.53 | 15.52 |
| B including the final LCD refresh | 4.82 | 12.67 | 8.39 | 15.28 |
| B with actors hidden and neighboring doors open | 5.50 | 13.71 | 9.37 | 17.34 |
| [B then Up with actors](results/walk.csv) | 4.48 | 10.45 | 9.02 | 13.50 |
| [Twelve movement and combat routes](results/timing.csv) | 10.95 | 10.95 | 24.06 | 24.02 |

| Sector and starting coordinates | B v120 | B v121 | B then Up v120 | B then Up v121 |
|---|---:|---:|---:|---:|
| 4 (2292, 496) | 9.19 | 15.67 | 8.96 | 12.44 |
| 4 (2400, 496) | 10.77 | 19.57 | 12.94 | 17.42 |
| 76 (3808, 1972) | 4.90 | 12.86 | 4.48 | 10.45 |
| 76 (3808, 2076) | 9.48 | 15.67 | 9.96 | 15.43 |
| 81 (3808, 2588) | 9.19 | 13.07 | 10.45 | 14.43 |
| 81 (3808, 2692) | 5.27 | 13.78 | 4.48 | 10.45 |
| 68 (3672, 1840) | 9.79 | 15.67 | 10.45 | 13.44 |
| 68 (3784, 1840) | 9.63 | 17.92 | 10.45 | 13.94 |

* [Opening test](bench121.py) starts at B, releases after 16 refreshes and counts only flips that advance the lift and change the 160 × 112 playfield. The denominator ends at the first fully open flip, including the wait for the first update. The LCD shows the page one refresh later. The instrumented and uninstrumented runs must match on flip times and all captured pixels. [Lift samples](results/lifts.csv) include unchanged frames.
* At sector 76 (3808, 1972) the first visible change moved from refresh 13 to 6 and there were 14 distinct updates instead of five. Full opening appeared at refresh 66 versus 62 before, about 67 ms later. The [first door](results/opening.csv) reached fully open four refreshes earlier.
* [Walk test](walk121.py) holds Up starting on refresh 25. It counts changed playfield pages over 120 refreshes, including the initial B press, then allows one refresh to read the last page. The slowest two crossings each produced 21 changes. All eight advanced at least 183 world units. The longest gap in the eight runs was 12 refreshes at sector 68 (3672, 1840).
* All rates use 4,194,304 / 70,224 refreshes per second. The [810-refresh continuous run](results/continuous.csv) went from 21.24 to 21.38 FPS. Primary combat held at 29.07 FPS and offset combat at 12.34 FPS. The primary walkway and offset curve each lost one flip in 300 refreshes. The offset climb still held one frame for 218 ms. No input queue overflow occurred.

## Tradeoffs and experiments

| [Variant](results/trials.csv) | Minimum B FPS | Minimum B then Up FPS |
|---|---:|---:|
| v120 | 4.90 | 4.48 |
| Faster interaction trace alone | 5.19 | 4.48 |
| Reuse the stationary projection, clip doors and use centered rays | 11.33 | 7.96 |
| Defer depth rejection to reuse grilles across a depth change | 11.14 | 7.47 |
| Final projection and clipping with both samples throughout | 8.53 | 7.47 |
| **Final adaptive renderer** | **12.86** | **10.45** |

The [deferred version](extra121.py) matched [55 projection replays](results/deferred.csv) but did less for moving cameras. The released experiment uses the [axial lookup](axial121.py). Replacing twelve short tile reservation fills and special-casing cardinal interaction distances did not improve the slowest crossing. A separate zero-multiply shortcut failed the camera readiness test. All three were discarded.

The 160-column primary cache is unchanged. On a live grid draw the [selector](motion121.asm) normally casts two rays per tile, 40 total. It casts one centered ray per tile when facing a moving door within 80 units of its face, inside its width and within 45 degrees of straight ahead. It also uses that pass under forward or reverse input between the parallel grilles and their approaches while either adjacent door is active and the view is aligned along the corridor. The reduced pass still fills the full display. It temporarily shares depth within each eight-pixel column, which can make angled edges coarser. Left-only and right-only rays shifted the sample away from the middle. The ordinary two-sample grid resumes outside these conditions. There is no new menu setting.

## Engine changes

* [Action selection](view121.asm) uses the cartridge's own angle table and integer intersection tests for short axis-aligned segments. Off-axis segments, unsupported ranges and other missions have the original fallback. Sight and clearance still use the live geometry. [First redraw interaction cost](results/use-cycles.csv) fell from 73,224–95,352 cycles to 8,272–18,488.
* [Grilles](project121.asm) reuse a stationary projection only while its inputs match, including all forty opaque depths. Moving panels supply the upper cut and its depth per lane. A closer grille remains visible. The [hardware actor pass](sprite121.asm) skips hidden uploads and masks partially visible sprites. This fixes the rail, soldier and item showing through a solid panel.
* The [corridor projector](axial121.asm) precomputes distance and fractional rounding for 239 lateral positions and 20 ray slopes per side. Opposite face directions use different rounding. It still reads the original material columns. The guard requires all six faces, the matching sector and eye heights, a supported position, and an axial heading. Other cases run the generic projector. A fully covered grille can bypass projection when all forty cuts cover the deepest possible visible row and the opaque surface is closer. Moving cameras trim a single layer in place after invalidating the uncut entry.
* The direct projector averaged 27,321 cycles versus 161,509 on the same 780 eligible cases. [Grille painting and atlas preparation](mask121.asm) also reduce tile allocation and repeated ownership scans. [Tests](results/check-mask.csv) compare the tile data as well as the resulting map. [Actor occlusion](behind121.asm) tests both possible layers, including a missing first layer.

## Visual checks and limits

All [246 stationary playfields](results/matched-static.csv) matched v120 exactly across 123 primary and 123 forced grid captures. All 16 isolated fully open or closed endpoints matched. The [39 comparable intermediate heights](results/matched-lifts.csv) changed, including removal of the see-through rails. Their changed pixels are differences from v120. There is no matched PC lift sequence.

[PC background agreement](results/summary.csv) also stayed unchanged. Primary measured 41.13% close and 6.61% exact. Forced grid measured 44.00% close and 7.33% exact. The [door face](results/regions.csv) reached 59.26% close on primary and 65.66% on the grid. The reference uses 4 × 4 averages aligned to 160 × 112 and excludes the gun, actors and HUD. Close allows two steps on each five-bit channel and exact requires equality on all three.

The [linked tests](check121.py) cover 2,247 approach decisions, 4,111 action traces, 640 two-layer visibility cases, 384 sprite masks, 4,960 grille clip lanes, [920 projection comparisons and 432 extra clipping comparisons](results/check-axial.csv). The controller tests open and reclose every door on both sides. The [ray audit](results/check-rays.csv) checks centered bearings during motion and still requires every paired sample at static poses. The [nine-mission smoke test](results/check-missions.csv) checks firing and queue health. The door performance target was measured on the Hangar only.

## Reproduce

Use the [v120 prerequisites](../shutters/README.md#reproduce) and run from the repository root.

```sh
Cartridge/experiments/tile-lab/relay/apertures/run.sh all
```

Use `build` alone to link the ROM. Other stages are `check`, `before`, `after`, `report`, `walk`, `use`, `trials` and `budget`. The [budget check](proof121.py) checks hashes, timings and pixel invariants. Find `apertures.gbc`, `opening.png`, `isolated.png`, `pc-native.png`, `doors.png` and `rooms.png` in `Cartridge/build/shared-v90/apertures/`. Captures, game data and the ROM stay local.

The [8 MiB MBC5 image](results/builds.csv) rebuilt byte for byte. ModRetro verified the header and ran the linked image through walking, turning, shooting, reversing and a round trip through the map. Timings are emulated. No physical cartridge or browser timing was taken.
