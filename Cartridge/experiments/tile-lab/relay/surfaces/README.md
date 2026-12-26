# Surface tiles on the cached first level

**Play `both.gbc` in Shared Tiles.** Press Start at the title. This experimental cartridge keeps the [20-column grid](../columns/README.md) and all 1,336 guarded 160-column views. The main improvement is in how the grid depicts metal walls, doorways and computer cabinets. A separate fix prevents the input timer from corrupting tile transfers during combat. The GB Studio export, controls and quality menu are unchanged.

## Measurements

All builds are [8 MiB MBC5 cartridges](results/builds.csv). The measurements below use PyBoy 2.7.0 in CGB mode. Gameplay runs include sound processing. The hardware timing of these changes remains untested.

| [Summary](results/summary.csv) | Previous 20 | Walls | Floors | Both |
|---|---:|---:|---:|---:|
| PC 4×4 match across 123 grid views | 33.51% | 35.43% | 33.51% | **35.43%** |
| Exact RGB555 equality on those views | 1.80% | 2.33% | 1.80% | 2.33% |
| Wall pixels | 34.41% | 37.92% | 34.41% | 37.92% |
| Boundary pixels | 32.77% | 36.07% | 32.77% | 36.07% |
| PC 4×4 match at primary cache hits | 36.23% | 36.23% | 36.23% | 36.23% |
| Desktop match across 1,734 replay draws | 60.60% | 60.23% | 60.60% | 60.23% |
| First-level geometry hits on replay | 100% | 100% | 100% | 100% |
| Continuous controls FPS | 21.38 | 21.53 | 21.46 | 21.53 |
| Mean FPS on six movement and combat routes | 17.92 | 17.79 | 17.92 | 17.79 |
| Computer fight FPS | 14.73 | 14.53 | 14.73 | 14.53 |
| Walkway FPS | 11.75 | 11.95 | 11.75 | 11.95 |
| Stair climb FPS | 13.54 | 13.54 | 13.54 | 13.54 |

The [fixed-camera test](results/accuracy.csv) suppresses the primary directory in emulator memory to exercise the second layer. It compares 160 × 112 backgrounds at the same poses, averaging PC source pixels in 4 × 4 blocks and allowing two steps per RGB555 channel. No HUD, actors, brightness adjustment or image registration enter this score. With the PC block filter disabled the match rose from 32.58% to 34.33%. With the primary directory enabled, all 123 sampled poses use the original detailed frames.

The [entrance](results/views.csv) went from 22.49% to 31.21%, the stair landing from 44.70% to 50.90%, and the open door from 44.80% to 50.06%. Only 19 of 123 grid views reached 50%, up from 17. The computer room still scored 29.19%. [Lower walls](results/surfaces.csv) regressed from 17.38% to 15.70%. These labels describe where the PC image places a surface, so a new wall pattern can affect a pixel the PC classified as floor.

The project's desktop projector is a separate reference. Agreement on 120 rotated cameras rose from 41.45% to 42.99%. The independent [full route](results/holdout-summary.csv) lost 0.37 percentage points, with 568 improved draws and 789 worse. Every [replay draw](results/holdout.csv) preserved depth, clipping, material and light. Twenty used the primary cache, 1,714 used cached geometry, and none needed live traversal. Only the first level has that grid.

[Continuous play](results/continuous.csv) counted 292 completed flips in 810 refreshes, up from 290. Many early views use the primary cache. The [six-route mean](results/timing.csv) gives equal weight to offset, curved, reverse, combat-offset, walkway-offset and climb-offset. These runs mostly use the grid. The fight and walkway differences are one flip each over 300 refreshes. The test repeats identical input durations with and without instrumentation. Game state can diverge across ROMs. The [longest hold](results/visible-controls.csv) without a 1% image change was still 804 ms during continuous controls.

## What changed

* [Wall compiler](walls91.py) samples in world space, groups full-height projected strips, and fits native 8 × 8 patterns including hardware flips. Steel gets a fixed silver ramp with a narrow warm accent. Door ribs run vertically and computer bays have continuous uprights. The first brighter panel trial fell to 32.50% on the PC grid. Replacing every family lost the olive ribs at the walkway, so the final compiler preserves the olive and dark families across maps. This restored that view from 73.95% to 75.82%. The final 4,096 lookups reference 251 full strips.
* [Tile loader](load91.py) puts 29 additional fixed tiles into bank 1 IDs 227–255 while the LCD is off. A mode change restores the other deck. The extension used 8,283 cells across 322 [replay frames](results/slots.csv) with no per-frame upload. [Isolating the library](results/atlas.csv) shows that most of the gain comes from material design. Fitting the new materials to 240 shapes alone scored 35.47%. The 269-shape version scored 35.43% and keeps the door grooves and cabinet uprights more continuous. It is the visual selection. The extra slots alone changed 0.42% of pixels.
* [Floor compiler](floors91.py) compares each projected joint against the available masks and penalizes endpoints without a neighbor within one pixel across the tile edge. Across 2,048 projected floor layouts the [unmatched fraction](results/seams.csv) dropped from 37.97% to 22.78% with similar ink coverage. The tables serve Shared Tiles and Textured Play. Their size, runtime selection, ceiling rows and liquid geometry are unchanged. The floor-only PC score increased by just 0.0004 percentage points.

### Streaming trials

[Transient masks](stream91.asm) reuse the existing per-page detail slots behind the portrait. If a key already has a tile, another cell can reuse it. Overflow picks the resident tile and its matching attribute. The other missions use resident patterns. The [matched tests](results/pool.csv) gave no reason to reserve actor slots for these masks in the recommended build.

| New masks allowed per frame | PC grid match | Pixels changed vs resident | Mean FPS | Fight FPS |
|---|---:|---:|---:|---:|
| 0 | 35.434% | — | 17.79 | 14.53 |
| 2 | 35.424% | 0.144% | 17.72 | 14.53 |
| 4 | 35.421% | 0.167% | 17.69 | 14.53 |
| 8 | 35.419% | 0.186% | 17.65 | 14.34 |

### One missing row during gunfire

The input interrupt saves one command at 35 Hz in WRAM bank 5. The HBlank display transfer reads the currently selected WRAM bank. During the first two-slot firing trial the interrupt selected bank 5 while the map transfer had 12 blocks remaining. The published tile IDs at offsets 256–275 were all zero. The intended bytes were still present in bank 3.

The [guard](fifo91.py) checks HDMA5 before switching WRAM banks. If a transfer is active, it waits for VBlank or OAM scan so the short store and restore finish before the next HBlank. All new builds include this change. The original 20-column baseline remains untouched.

The [regression run](results/pool-check.csv) recreates the earlier two-slot layout with and without the guard. Both saw the overlap. The unguarded run lost 20 visible cells and the guarded run lost zero. The [display verifier](verify_stream91.py) checked both VRAM map planes and every active detail pattern across seven poses and six firing runs. All four final budgets passed, including 48 shots each. This negative control depends on the pinned ROM and emulator timing.

## Reproduce

Use the [width experiment prerequisites](../columns/README.md#reproduce), local game data, reference captures, RGBDS, PyBoy 2.7.0, NumPy and Pillow. Set `PYTHON` to that interpreter. From the Cartridge directory run

```sh
experiments/tile-lab/relay/surfaces/run.sh all
```

Individual steps are `build`, `check`, `compare`, `pool`, `report` and `video`. The last two need the comparison files. Video also requires FFmpeg. The [linker](build91.py) checks the input hash and free regions. A second build reproduced all six final ROMs byte for byte.

* The [directory checks](results/cells.csv) covered 17,312 cells, 83 openings, 86,975 eligible hits, 37,069 solid rejections, six guards and 412,672 paths. The [primary decoder](results/check-wide.csv) passed 2,672 returns and 11 invalidation and recovery pairs.
* [WRAM guards](results/check-wram.csv) checked 2,654,785 protected bytes around 751 writer calls. [Ray tests](results/check-rays.csv) covered 10,280 rays and nine door heights. [Nine-mission tests](results/check-missions.csv) fired five shots per map with no queue overflow. [Loader checks](results/check-load.csv) verified mode transitions and 1,620 combat refreshes. The four-slot build also ran the full checks.
* The ModRetro emulator booted the final resident cartridge, entered Shared Tiles, walked, turned, fired and backed up. The browser preview of the regular GB Studio build does not load this postlinked experiment.

Local outputs live in `build/shared-v90/surfaces/`. Open `pc-before-after.png` for five PC comparisons, `comparison.png` for the wall and floor trials, `before-after.png` for actors and the weapon, and `motion.mp4` or `controls.mp4` for silent side-by-side LCD recordings. ROMs and media remain local. The repository tracks the compiler, tests and numerical results.
