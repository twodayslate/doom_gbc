# First-level projection width on the Game Boy Color

**Use `w20.gbc` for play.** The faster 20-column path kept the previous image and gained five completed frames over 810 LCD refreshes. All six movement and combat tests stayed above 10 FPS. At 40 columns the fight dropped to 7.96 FPS and the walkway to 6.37 FPS. Higher widths gained less than 0.2 percentage points against the desktop renderer on the replay and lost ground against the original PC images.

These are four postlinked test cartridges built on the [full first-level grid](../grid/README.md). The standard GB Studio export and quality menu are unchanged. Press Start for Shared Tiles. Width applies to the second cache layer in Hangar. The first layer still returns the same 1,336 detailed backgrounds. Other missions use the regular live renderer.

## Results

The [summary](results/summary.csv) links the build names to [ROM sizes and hashes](results/builds.csv). All five cartridges are 8 MiB. Tests used PyBoy with sound enabled for gameplay. No physical cartridge timings were collected.

| Test | Before 20 | Optimized 20 | 40 | 80 | 160 |
|---|---:|---:|---:|---:|---:|
| Hangar replay coverage | 100% | 100% | 100% | 100% | 100% |
| Continuous play FPS | 21.02 | **21.38** | 16.74 | 14.31 | 12.98 |
| Mean FPS across six movement and combat tests | 17.25 | **17.92** | 9.29 | 4.94 | 2.56 |
| Turn near spawn | 24.29 | 24.49 | 12.15 | 6.37 | 3.19 |
| Walk and turn | 18.91 | 19.91 | 10.35 | 5.38 | 2.79 |
| Reverse and turn | 21.70 | 23.10 | 11.75 | 6.37 | 3.39 |
| Computer room fight | 14.34 | 14.73 | 7.96 | 4.18 | 2.19 |
| Stair climb | 12.74 | 13.54 | 7.17 | 3.98 | 1.99 |
| Green walkway | 11.55 | 11.75 | 6.37 | 3.39 | 1.79 |
| PC 4×4 match on the grid | 33.51% | 33.51% | 33.41% | 33.13% | 32.94% |
| PC 4×4 exact RGB555 equality on the grid | 1.80% | 1.80% | 1.84% | 1.86% | 1.88% |
| PC without block averaging on the grid | 32.58% | 32.58% | 32.44% | 32.13% | 31.93% |
| Desktop match on 120 rotated views | 41.45% | 41.45% | 41.15% | 40.29% | 39.77% |
| Desktop match on 1,734 replay draws | 60.60% | 60.60% | 60.71% | **60.78%** | 60.75% |

### Which FPS reflects normal movement?

[Continuous controls](results/controls.csv) start in a favorable part of the cache. Across 13.56 seconds, all builds completed 152 flips in the first two segments and started 154 exact draws overall. Then the cameras left those views. For example, during forward movement in segment four, the optimized 20-column version delivered 12.74 FPS and the 160-column trial delivered 2.79. A [whole-run average](results/continuous.csv) hides this drop.

The six rows after the mean in the table start away from the primary cache. Only the reverse test hits it once. [Raw timings](results/timing.csv) count completed background page flips per emulated second. Runs use 300 refreshes except the climb and exact-cache walk, which use 150. Each run without tracing must match its instrumented repeat. Differences of one flip are about 0.20 or 0.40 FPS. Identical buttons and durations allow the game simulations to diverge. The scores use fixed poses separately.

[Visible changes](results/visible-motion.csv) count an update when 1% or more of the view differs from the last counted image. The longest hold on the walkway was 134 ms at optimized 20 and 670 ms at 160. All [continuous recordings](results/visible-controls.csv) include an 804 ms hold. These are separate from page flips. Faster average rendering does not guarantee lower input latency. In the offset fight the first ammo decrement took 184 ms before, 201 ms at optimized 20 and 469 ms at 160.

### What changes on screen?

[Pixel scores](results/accuracy.csv) use the 160 × 112 background, excluding the HUD, weapon and actors. Agreement allows an absolute difference of two or less in every 5-bit RGB channel. Exact equality allows zero. PC 4×4 averages square blocks of the 320 × 168 PC viewport before alignment. All 123 PC camera poses are in the primary directory. With both layers enabled every build scores the same **36.23%** PC 4×4 agreement and **92.24%** against the desktop renderer at those poses. The grid comparison suppresses only the primary directory in emulator memory. Timed runs, rotated views, [offset actor scenes](results/offset-actors.csv) and the replay keep it intact.

At [individual PC poses](results/views.csv), 20 → 80 improved the entrance from 22.49% to 28.04%, the stairs from 79.56% to 81.49% and the walkway from 75.81% to 77.08%. The open door fell from 44.80% to 40.96% and the computer room from 28.92% to 25.78%. At higher widths the fitted tiles soften the step corners, sometimes erase stair edges and break up the blue panels. The PC match exceeded 50% on 17 of 123 views at 20 columns, 16 at 40 and 80, and 13 at 160.

The [historical replay](results/holdout.csv) compares the project's desktop projector with each ROM after restoring the same camera and sector state for each draw. Matched original PC screenshots are unavailable for this route. Scoring excludes the union of switch cells. Across [31,024,128 pixels per build](results/holdout-summary.csv), optimized 20 reproduced every baseline tile, color attribute, light value, depth, clip and material. At 80 columns 988 frames improved and 714 declined against the desktop reference.

## What changed

* [Projection and writing](fast20.asm) inline the bank selection while maintaining the audio bank mirror, use the carry flag for signed plane displacement, select projected strips in the writer and specialize tile and attribute stores by row. The [private raster](columns90.asm) keeps the target sector in a register and skips redundant cardinal correction. Only grid calls enter it. The original raster stays available to other modes and maps.
* [Isolated trials](results/components.csv) put the six-test mean at 17.25 FPS before, 17.29 with only the faster fetch and 17.85 with only the writer. Together they reached 17.82. Adding the private vertical projection loop raised this to 17.92. The equivalent vertical change raised 40 from 9.19 to 9.29, 80 from 4.88 to 4.94 and 160 from 2.52 to 2.56. The two-decimal differences include refresh quantization. Earlier writer trials kept strip selection in a separate call or expanded the remaining cap and edge logic. The latter consumed 448 more bytes with no extra flips, so the final version retains those helpers.
* [Wider builds](build_columns90.py) run two, four or eight batches of 20 rays through one grid lookup. The sample centers are 4, 2 or 1 screen pixels apart. A 1,024-step turn supplies distinct bearing indices. Octant symmetry fits both plane orientations in eight ROM banks. Angles still select from the same 64 stored paths per panorama using the rounded whole bearing and positional correction. The vertical correction table still uses the host tile's screen position. The old stationary cache uses a whole bearing as its key and could alias fractional rays, so the wider builds bypass it and borrow its SRAM pages for intermediate results.
* [Tile fitting](tilemix90.py) clusters the existing atlas into 64 palette-specific classes and builds 4,096 ordered half-tile joins. Equal tile and attribute pairs pass through unchanged. Otherwise the CPU combines neighbors in a balanced tree and looks up a tile and color attribute for each result. Switches and actors render once. Sprite occlusion keeps two horizontal depth samples per tile and the last pass owns the step records. The live output still uses 20 × 14 hardware cells, 240 patterns and one palette per cell. Repeated fitting loses detail even when the angular sampling is finer.
* The [independent compositor check](check_fold90.py) caught an off-by-one in the reduction order and a depth-copy wrap at address C1FF. Both were fixed before the published runs. The replay reader now records all 40 depth samples independently while retaining the original paired-depth check by default for other experiments.

## Verification

| Check | Result |
|---|---|
| [Directory probes](results/cells.csv) | 17,312 mapped cells and 83 openings per ROM. All 86,975 eligible center and corner lookups returned the correct descriptor. All 37,069 solid centers and six guards rejected. |
| [Geometry](results/cells.csv) | 412,672 traces checked against the source and identical directory and stream banks across builds |
| [Route](results/holdout-summary.csv) | 20 exact hits, 1,714 grid hits and zero live traversals per ROM |
| [Primary entries](results/check-wide.csv) | 2,672 decoder returns per new build, 11 invalidations and recoveries, zero mistimed palette writes |
| [Optimized 20](results/check-writer.csv) | 10,240 rays checked, 486 draws and 272,160 tile and attribute bytes unchanged |
| [Wide projection](results/check-rays.csv) | 16,013, 26,758 and 47,960 actual ray records checked against independent trigonometry across poses, turns and moving doors. Functional door tests hold use through a slow draw. |
| [Tile reduction](results/check-fold.csv) | 206,640 final cells and 29,520 foreground depth samples compared with the independent result, zero differences |
| [Mission smoke tests](results/check-missions.csv) | Five shots on each of nine missions per new ROM, zero queue overflow. Only the first mission uses the grid. |

The ModRetro emulator also booted the optimized 20 build, entered play from the title, walked through the starting area, turned and fired. All coverage claims apply to cached first-level geometry. They do not imply every camera has a pre-rendered frame or that every possible fight has been tested.

## Reproduce

Follow the [grid prerequisites](../grid/README.md#reproduce) first. From the Cartridge directory, with the linked v90 inputs, RGBDS and the existing local references available, run

```sh
experiments/tile-lab/relay/columns/run.sh all
```

Set `PYTHON` to the Python environment with PyBoy, NumPy and Pillow if needed. Individual commands are `build`, `check`, `compare`, `report` and `video`. The video command needs FFmpeg and the timing and control files from the same builds. These are local outputs under `build/shared-v90/columns/`.

| File | Contents |
|---|---|
| `w20.gbc`, `w40.gbc`, `w80.gbc`, `w160.gbc` | Playable cartridges |
| `comparison.png` | Five PC views alongside the grid variants, per-view scores and mean FPS |
| `before-after.png` | Four offset views including actors and the weapon |
| `same-camera.png` | All seven landmarks with the primary layer and PC images |
| `holdout.png` | Eight independent replay samples |
| `motion.mp4`, `controls.mp4` | Five simultaneous LCD recordings with the original 1,050 and 810 refreshes, silent |

Source and numeric results are tracked. Imported assets, screenshots, videos and ROMs stay local.
