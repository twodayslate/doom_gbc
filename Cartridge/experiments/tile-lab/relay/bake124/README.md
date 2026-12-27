# Precomputed projection and tile selection on Game Boy Color

The [v124 cartridge](results/builds.csv) averaged **15.66 FPS** across six Hangar routes that mostly use the fallback, up from [v123](../finish123/README.md) at 15.43 FPS. Continuous play gained two frames over 810 LCD refreshes. Combat and the green walkway stayed at 12.74 and 11.35 FPS respectively. This is a speed improvement. The two versions produced **identical pixels** at all 123 matched cameras on both rendering paths.

## What the ROM can answer directly

The [primary directory](results/check-primary.csv) has 1,336 entries for precomputed backgrounds. The [geometry directory](results/check-coverage.csv) maps 17,312 cells to 6,448 camera origins with 128 directions each. The audit checked all 825,344 paths and 1,955,357 crossings. On the [continuous run](results/coverage.csv), 179 requests used the primary lookup and 118 used the geometry lookup. No request needed a full traversal. Requests and displayed frames count different events.

A geometry hit returns the sequence of surfaces a ray may cross. The exact player position, eye height, depth ordering, moving doors and actor occlusion still determine where those surfaces end up on screen. This keeps a moving door or enemy out of the static cache. Other missions still use the [live path](results/check-missions.csv).

* [Angles](angles124.py) compiles 60 selectors for the two 20-ray passes and the single-pass door path. Each of the four fractional bearings gets adjacent pages for the slope, ROM bank and angle correction. [Bank 20](angles124.asm) skips a 20-byte transfer per pass and keeps the camera's full heading for depth.
* [Height projection](bands124.asm) uses a signed 256-entry table to clamp heights and select projection pages at ten sites. It also precomputes the 20 starts of the visibility lists. Packing repeated sky pointers into 128 bytes made room for these lookups and the active-door code in bank 115.
* [Tile composition](compose124.py) compiles 14 row-specific paths and packs 113 material offsets in place. One doubling instruction recovers the offset and flags the special cases. The [writer](compose124.asm) reuses the existing wall strip after an interruption early enough in the column. Tiles, lighting, masks and depth remain unchanged.
* [Door clipping](clip124.py) leaves the 69-byte routine in ROM. [The installer](install124.asm) writes a three-byte branch into the current WRAM bank when a door is active. It also loads the 211-byte camera code in three 70-byte groups and a final byte on a cold buffer. No new ROM banks, extra frame buffers or location-specific exceptions were added.

## Measured costs

| Work measured | Before, cycles | After, cycles | Equivalence check |
|---|---:|---:|---|
| [Angle setup and ray kernel per draw](results/check-angles.csv) | 61,180.54 | 59,242.76 | 25,600 table cases and 9,840 rays |
| [Two projection passes per draw](results/check-bands.csv) | 262,775.56 | 260,202.47 | 14,820 transitions and 492 pass outputs |
| [Tile composition per draw](results/check-compose.csv) | 42,896.99 | 41,681.54 | 68,880 cells and 4,237 synthetic panels |
| [Cold camera installation](results/check-install.csv) | 7,624 | 4,340 | 211 bytes in each WRAM bank |
| [Inactive door setup](results/check-install.csv) | 300 | 140 | 6 bytes in each WRAM bank |
| [Active door setup](results/check-install.csv) | 2,580 | 88 | Relocated code and 3-byte branch |

The first three comparisons use matched captures with one optimization changed at a time. The projection interval includes the ray kernel, so these savings overlap. The last three isolate setup with interrupts disabled and check all seven switchable WRAM banks with guard bytes. The 88-cycle measurement excludes execution of the clip routine. The cold copy only runs when a buffer needs the camera code.

## Cartridge experiments

[All nine builds](results/variants.csv) reproduced byte for byte. The following [route measurements](results/variant-routes.csv) run with the usual two cache layers, movement, sound, weapons and actors enabled. Each of the six routes has equal weight. FPS counts completed background flips per emulated second. LCD FPS counts visible changes. The continuous test runs a separate sequence of inputs.

| Build | Fallback FPS | Fallback LCD FPS | Continuous FPS |
|---|---:|---:|---:|
| v123 | 15.430 | 15.363 | 21.679 |
| Angles | 15.596 | 15.496 | 21.826 |
| Heights | 15.562 | 15.463 | 21.679 |
| Tiles | 15.430 | 15.330 | 21.753 |
| Angles + heights | 15.562 | 15.396 | 21.826 |
| Angles + tiles | 15.596 | 15.496 | 21.753 |
| Heights + tiles | 15.562 | 15.463 | 21.753 |
| All three | 15.662 | 15.562 | 21.753 |
| All three + resident clipping | 15.662 | 15.562 | 21.753 |
| v124 with faster installation | **15.662** | **15.562** | **21.826** |

The tile change alone saved CPU time but lowered the visible average by 0.033 FPS. The three changes together gave the highest fallback rate. [Eight door approaches with actors](results/variant-approaches.csv) fell from 16.150 to 15.978 FPS in that build. Moving the clip routine recovered part of that loss, reaching 16.096. Faster installation brought the average to 16.186. Individual timings still vary as the workload crosses LCD refresh boundaries.

| [Gameplay](results/timing.csv) | v123 FPS | v124 FPS |
|---|---:|---:|
| Six primary routes | 33.282 | 33.282 |
| Turn away from the primary route | 20.506 | 20.905 |
| Curved walk | 16.923 | 17.321 |
| Reverse | 19.909 | 20.108 |
| Combat off the primary route | 12.742 | 12.742 |
| Green walkway off the primary route | 11.348 | 11.348 |
| Stair climb off the primary route | 11.149 | 11.547 |
| [Eight door approaches with actors](results/approaches.csv) | 16.150 | 16.186 |
| [Eight walks through doors](results/walk.csv) | 13.750 | 13.874 |
| [Continuous run](results/continuous.csv) | 21.679 | 21.826 |

The [10 FPS check](results/budget.csv) passed for every tested route average. The slowest walk through a door averaged 10.452 changed views per second. The [first opening](results/opening.csv) slipped from 16.645 to 16.197 FPS. The climb still held one image for 201 ms. Combat fired 13 shots with the first ammunition change after 218 ms. These tests do not establish a minimum instantaneous frame rate or performance on a physical cartridge.

## Comparison with the PC game

[The PC comparison](results/accuracy.csv) uses 123 aligned backgrounds of 160 × 112 pixels each, totaling 2,204,160 pixels per path. Close means at most two RGB555 steps per channel. Exact requires equality in every channel. PC images are local evaluation inputs. The fallback captures bypass the primary directory in the emulator to test the same cameras on both paths.

| Path and PC reference | Close before → after | Exact before → after | Views at least 50% close |
|---|---:|---:|---:|
| Geometry, 4 × 4 average | 47.23% → 47.23% | 7.86% → 7.86% | 35 / 123 |
| Geometry, direct resize | 45.04% → 45.04% | 6.67% → 6.67% | 32 / 123 |
| Primary, 4 × 4 average | 53.68% → 53.68% | 9.60% → 9.60% | 71 / 123 |
| Primary, direct resize | 51.54% → 51.54% | 8.05% → 8.05% | 64 / 123 |

[Individual scores](results/views.csv) show why the mean needs context. The green walkway scored 86.43% close and only 4.48% exact against the averaged PC image. The dark wall colors agree more often than their fine details. The open door scored 48.62% close and the entrance only 34.30%. The coarse silhouettes, missing highlights and changes between the two renderers remain visible.

There were zero changed pixels in 246 [static comparisons](results/matched-static.csv), 246 [captures with actors and HUD](results/hud.csv) and 122 [isolated door views at shared lift heights](results/matched-lifts.csv). Different update timings can put a moving door or actor at a different position on the same LCD refresh.

## Reproduction

Use the [project build setup](../../../../../README.md#build-from-source) and a local v123 build or its build prerequisites, RGBDS, Python with NumPy, Pillow and PyBoy, and the local PC comparison inputs. Set PYTHON to the emulator environment if needed. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/bake124/run.sh all
```

Stages are `build`, `check`, `before`, `after`, `report`, `door-trials` and `variants`. The baseline reuses v123 captures only after checking file and cartridge hashes. Use `force-before` for fresh captures. To build just the final ROM, run `run.sh build bake124` from this directory.

Local artifacts in `Cartridge/build/shared-v90/bake124/` include `bake124.gbc`, `rooms.png`, `rooms-native.png`, `highlights.png`, `doors.png` and `gameplay.png`. ModRetro validated the 8 MiB MBC5 header and ran the linked cartridge through movement, firing, map entry and return. The separate GB Studio browser export is unchanged. Only source, documentation and measured data are tracked.
