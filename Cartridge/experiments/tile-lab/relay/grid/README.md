# Full first-level geometry cache

**Every mapped cell in Hangar now has a geometry lookup.** In the independent first-level replay, the cache served 1,734 of 1,734 draws. The previous [single-pass Relay build](../single/README.md) served 20. Both experimental ROMs retain all 1,336 high-detail backgrounds and fit in 8 MiB.

There are two kinds of hit. The existing 160-column cache returned the same 20 exact backgrounds on this route. The new grid supplied the wall and portal sequences for the other 1,714 draws. The cartridge still projects the selected geometry onto 20 screen columns and draws actors, weapons and switches live. A 100% lookup rate does **not** mean 160-column detail at every position. The standard GB Studio export remains unchanged.

## Results

[Before and after hashes](results/builds.csv) identify the two cartridges tested. The hybrid is `grid.gbc`. Press Start for Shared Tiles, which enables both cache layers on the first mission. All nine missions remain playable. This experiment reuses old graphics data banks, so the quality cycle is limited to Shared Tiles, Textured Play and Fast Play. The latter two and missions 2–9 use live traversal.

### Coverage

| Check | Result |
|---|---:|
| Mapped cells with correct camera lookup | 17,312 / 17,312 |
| Additional sight openings with lookup | 83 / 83 |
| Valid CPU lookups at center and four corners | 86,975 / 86,975 |
| Solid cell centers correctly rejected | 37,069 / 37,069 |
| Mode, mission, map and bounds guards correctly rejected | 6 / 6 |
| Stored bearings verified against source traces | 412,672 / 412,672 |
| Independent first-level camera replay | 1,734 / 1,734 |
| Original high-detail cache entries retained | 1,336 / 1,336 |

The [124,050 CPU probes](results/cells.csv) use a temporary startup loop with the real cartridge lookup and actual banked directory. Five points per eligible 16 × 16 cell exercise both sides of every boundary. The lookup only uses the cell indices. The optical openings are for visibility through grilles and similar surfaces. They do not change collision. The set of mapped cells includes some points that a player with a collision radius cannot occupy.

The [replay](results/holdout.csv) restores each camera and sector state from a completed v89 run in a fresh emulator state for each ROM. The continued route through changing doors and floors used zero full live geometry searches in the new ROM. This is a rendering test. The [continuous controls](results/controls.csv) separately measure running gameplay from Start. None of the new panoramas use recorded paths or PC images as inputs.

### Speed

World FPS counts background page flips per emulated second in PyBoy with sound enabled. Each [matched test](results/timing.csv) runs for 300 LCD refreshes, except walking and stair climbs, which use 150. Separate hooked runs check the selected renderer and require identical timings. The offsets deliberately move away from the exact camera cache. Independent game simulations can diverge under the same controls.

| Scenario | Before FPS | After FPS |
|---|---:|---:|
| Continuous play, 810 refreshes | 20.65 | 21.02 |
| Turn near spawn, 32 units away | 23.10 | 24.29 |
| Walk and turn | 17.32 | 18.91 |
| Reverse and turn | 19.31 | 21.70 |
| Computer room fight, offset | 13.34 | 14.34 |
| Stair climb, offset | 12.34 | 12.74 |
| Green walkway, offset | 11.35 | 11.55 |
| Exact cache, turn | 33.45 | 33.45 |
| Exact cache, turn and fire | 32.25 | 32.25 |
| Exact cache, fight | 23.69 | 23.69 |
| Exact cache, walk | 29.07 | 29.07 |
| Exact cache, stairs | 27.48 | 27.48 |
| Exact cache, walkway | 24.09 | 24.09 |

[Continuous play](results/continuous.csv) went from 280 to 285 flips in 13.56 seconds. The hybrid dispatched 154 exact views and 132 grid draws. A frame in progress can make dispatches differ from completed flips. The fourth segment, walking forward after turning, dropped from 13.54 to 12.34 FPS. The measured change for the whole sequence is modest. Projection, relief, clipping, tile selection and combat still run on the CPU.

The [recorded controls](results/visible-controls.csv) showed 20.67 → 21.12 visible changes per second, counting a new view when at least 1% of the 160 × 112 pixels differ from the last counted image. This includes the gun, actors and palette changes. Both builds had an 804 ms hold during the continuous controls. In the [isolated recordings](results/visible-motion.csv), the longest hold was 201 ms in combat on both ROMs. The stair hold rose from 151 to 167 ms. Neither timing harness reported queue overflow.

### Pixel accuracy

[PC and desktop scores](results/accuracy.csv) measure the same 160 × 112 background pixels, excluding actors, the gun and the status bar. A match permits at most two levels of error in **each** RGB555 channel. Exact scores require equality. PC 4×4 averages blocks in the 320 × 168 PC viewport before alignment. The desktop reference uses this project's own higher-resolution geometry and tile library.

| Target | Before | After |
|---|---:|---:|
| PC 4×4, all 123 exact hits | 36.23% | 36.23% |
| PC 4×4, exact layer suppressed | 34.35% | 33.51% |
| PC 4×4, exact RGB555, layer suppressed | 1.72% | 1.80% |
| PC without block averaging, layer suppressed | 33.39% | 32.58% |
| Desktop, 123 exact hits | 92.24% | 92.24% |
| Desktop, 120 naturally displaced headings | 42.09% | 41.45% |
| Desktop, all 1,734 historical draws | 61.54% | 60.60% |
| Desktop, exact RGB555 on the same replay | 28.74% | 29.21% |

All 123 PC cameras are deliberately in the 160-column directory. To isolate the new grid at those same poses, the comparison suppresses only the first directory in emulator memory for the forced rows. The timed runs, rotated views, offsets and replay keep both directories intact. The [per-view results](results/views.csv) show the computer room rising from 26.19% to 28.92%, the entrance falling from 30.72% to 22.49%, and the open door falling from 47.15% to 44.80%. With the first layer suppressed, 17 of 123 views reached 50% PC agreement, down from 21.

The [replay totals](results/holdout-summary.csv) compare 31,024,128 pixels after masking the union of switch cells. Among grid draws 655 improved, 1,052 declined and seven tied. There are no matched PC frames for this replay. The 60.60% score measures agreement with the desktop projector only. Sharing camera positions and rounding bearings can shift vertical edges, change the visible width of a doorway or pick an adjacent wall. The remaining accuracy gap is significant.

## Design and trials

1. [Glide](../../../continuous/README.md) supplies the idea of a sector-safe panorama and a position-dependent angular correction. The [compiler](fans90.py) groups a complete 2 × 2 block only when the cells share a sector. It splits partial blocks down to individual cells. The 6,448 resulting origins each store 64 bearings. At runtime a 5 × 5 table of offsets selects an adjusted bearing independently for every screen column.
2. The [compressed data](results/banks.csv) describes grid plane coordinates, orientation and the sector on the far side. Rays continue through doors so an open panel can expose more geometry. Identical suffixes share storage within a bank. The [stream test](results/check-coverage.csv) decodes all 977,429 crossings, with up to 25 per bearing. The active streams take 433,784 bytes and the aligned pointers take 825,344 bytes across 78 banks.
3. The [SM83 reader](grid90.asm) checks mission and quality, then selects the panorama from a two-level directory. The current position and original ray angle determine distance and wall texture phase. The game still applies the current eye, sector heights, shutter state and clipping. Short projected crossing lists reuse the existing stationary bearing cache during turns. A [CPU trace](results/check-rays.csv) compared 10,140 rays with an independent reconstruction, including 530 shutter stops and nine door heights.
4. [Bank allocation](banks90.py) checks ownership of 96 lower ROM banks, verifies collision data is separate and retains the upper 4 MiB verbatim. Bank 20 holds the router and parallax tables, banks 21–24 project crossings, 25–30 store the directory pages, and 118 combines the Relay writer and transposed strips. The original comparison ROM builds identically with the local writer option disabled.
5. The initial grid ran at 20.43 FPS continuously and 22.30 FPS turning near spawn. It missed the 83 optical cells. Including them and reusing stationary results raised that turn to 23.69 FPS. An independent ray comparison caught and corrected a one-bin coordinate error near negative crossings. Finally, placing the strip records and writer together eliminated 20 strip copies and bank round trips per grid draw. The [writer regression](results/check-writer.csv) matched all 136,080 tile and attribute pairs over 486 draws against the original writer given identical geometry.
6. A [nine-configuration sweep](results/sweep.csv) varied the trace limit and reprojection radius. The 480-unit limit and 480-unit radius reached 21.46 FPS at 33.00% PC 4×4 with the exact layer suppressed. The selected 944-unit limit and 272-unit radius preserve longer sightlines and gave the highest PC score in this sweep. This selection used the inspection set. The 1,734-draw replay is separate.
7. The [high-detail check](results/check-wide.csv) verified 2,672 decoder returns with 11 state rejections and restorations and no mistimed palette writes. The [combat check](results/check-missions.csv) fired five shots on each map with zero queue overflow. Before patching, clearing the candidate banks and restricting modes produced identical LCD streams in 27 level/mode combinations across 3,240 frames. The ModRetro emulator booted the resulting ROM and showed movement, turning and firing. Tests used emulation only.

## Reproduce

Use the [linked v90 prerequisites](../../wide/README.md#reproduce) and [single-pass inputs](../single/README.md#reproduce) with the generated `sight_portals.inc`, the local geometry fixture, RGBDS, Clang, and Python with PyBoy, NumPy and Pillow. The aligned references and historical run are needed for comparisons. Set `PYTHON` to the interpreter as needed. From Cartridge, run

```sh
experiments/tile-lab/wide/run.sh build   # if dense160 and its full input tables are absent
experiments/tile-lab/relay/grid/run.sh all
```

Individual actions are `build`, `check`, `compare`, `video` and `sweep`. The first command for the grid builds its single-pass input if missing. The video action requires FFmpeg and the preceding comparison data. It verifies that hashes, frame counts and controller counts agree before recording.

Outputs stay in `build/shared-v90/grid/`. Run `grid.gbc` for the experimental cartridge. Open `coverage.png` for the replay map, `before-after.png` for four matched gameplay views, `same-camera.png` for the two fallback paths beside the 160-column and PC views, and `holdout.png` for eight sampled replay frames. The silent recordings `motion.mp4` and `controls.mp4` retain all 1,050 and 810 LCD refreshes respectively. Only source and numeric data are checked in.
