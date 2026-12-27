# Faster depth and floor projection on Game Boy Color

The [v107 cartridge](results/builds.csv) reduced the time to draw geometry by **1.77%** across 246 matched draws. The six routes that rely on the secondary grid rose from **22.53 to 22.76 FPS**. The stair and combat recordings each showed one additional visible update. The walkway gained one completed frame but no extra visible updates. Continuous play held at **25.00 FPS**.

## Gameplay results

[Timing](results/timing.csv) counts completed background page flips per emulated second with sound, actors, weapons and both cache layers active. The primary cache supplies full-width projections. Other camera positions use the secondary grid. Each mean gives six routes equal weight. Stairs and the primary walk run for 150 LCD refreshes, the other routes for 300.

| Scenario | [v106](../blank/README.md) FPS | v107 FPS |
|---|---:|---:|
| Offset turn | 27.475 | 27.475 |
| Walk and turn | 24.886 | 25.086 |
| Reverse and turn | 27.674 | 27.873 |
| Computer fight | 19.511 | 19.909 |
| Green walkway | 16.923 | 17.122 |
| Stair climb | 18.715 | 19.113 |
| **Secondary grid mean** | **22.531** | **22.763** |
| **Primary cache mean** | **31.423** | **31.457** |
| Primary turn | 34.443 | 34.642 |
| Primary firing | 33.049 | 33.049 |
| Primary computer fight | 26.877 | 26.877 |
| Primary green walkway | 30.461 | 30.461 |
| [Continuous controller run](results/continuous.csv) | 24.997 | 24.997 |

* [Video measurements](results/visible-motion.csv) count changes between consecutive captured images. Walking while turning went from 124 to 125 changes, climbing from 46 to 47 and fighting from 98 to 99. The turn stayed at 138 and the walkway at 85. A completed page can repeat the same image. The [810-refresh controller recording](results/visible-controls.csv) still had 340 changes in 809 intervals and an unchanged stretch of 804 ms against an obstacle.
* Across [21 nearby headings](results/headings.csv), the mean rose from 18.317 to 18.487 FPS. Eleven improved, seven tied and three lost one completed frame each. The losses occurred on stair heading 126, walkway heading 27 and combat heading 222. Visible changes improved on nine, tied on ten and fell on stair heading 124 and combat heading 222.
* [Queued displays](results/queue-checks.csv) missed the first available blank 22 times, up from 21. The grid walkway rose from 4 to 8 misses. No page missed two blanks. All 832 queued snapshots survived unchanged until upload. All 1,426 switches landed during vertical blank.

## Which calculations could be shared?

The [neighbor comparison](share107.py) measured 49,928 height lookups in v106. For the [47,433 with a column to the left](results/sites.csv), 36,624 used the same height at the corresponding site and occurrence. Only 8,535 matched both height and corrected depth. Requiring the same clipping limits left **7,780 matches, or 16.4%**. Missing occurrences count as misses. Only 402 of 4,817 [nonempty clipping lists](results/adjacent.csv) matched their neighbor. The walkway had 41 matches in 1,397 lists.

The existing wall cache already reuses complete unobstructed wall strips. A general cache across adjacent columns would need to check and replace entries even when the depth changes. This experiment measured reuse potential and left those columns independent. Instead, the new floor code reuses the depth from the projection it just completed.

## Native changes and cost

The [fixed-pose profiler](results/stages.csv) forces grid rendering and measures CPU cycles per draw, including bank switching and interrupts. The [whole draw](results/profile.csv) includes packing, surface details and tile writing. Gameplay timings above include simulation and display waits as well.

| Stage | v106 cycles | v107 cycles | Saved |
|---|---:|---:|---:|
| Ray projection | 26,764 | 25,829 | 3.49% |
| Sector crossing | 17,170 | 16,666 | 2.93% |
| Floors | 26,066 | 25,302 | 2.93% |
| Terminal walls | 28,193 | 28,099 | 0.34% |
| Geometry total | 132,774 | 130,431 | 1.77% |
| Whole draw | 214,988 | 212,603 | 1.11% |

* The [ray loop](ray107.asm) uses the Game Boy CPU's HL register pair to advance the destination on each record access. DE addresses the depth and tangent tables. The resident code shrank from 211 to 206 bytes. Its camera operands are [linked](ray107.py) to the new positions. The [path audit](results/cells.csv) checked 412,672 stored paths. The longest has 25 records, safely below the 64 that would advance HL to the next page.
* The [sector reader](cross107.asm) tests the high bit of the sector tag in carry and reads the corrected depth through DE. The intervening loads preserve carry. Both terminal and intermediate records use the same correction. The hidden-ceiling branch now joins the floor comparison at $41C7.
* The [floor pass](floor107.asm) reconstructs the support table index from the low byte of the height lookup. Shifting the packed depth and height parity right with carry set supplies the distance table bias. The dry stair edge also uses the caller's existing visibility test to avoid saving the previous bottom.
* The [wall pass](wall107.asm) keeps an exposed floor on the straight path and branches to the clamp for a closed opening. Testing the other orientation first averaged 22.464 FPS in an early trial. Reversing the orientation and adding the clamp change averaged 22.531. A shortcut that skipped the last width check failed with a clipped opening at rows 19 and 20, depth 68. The final build keeps that check.

## Timing experiments

The [trial runner](trials107.py) measured 165 configurations including repeated controls, covering 147 distinct cartridge hashes. The switches are `r` for ray writes, `x` for crossing depth, `c` for stair edges, `s` for support clipping and `w` for the wall clamp. The [32 combinations](results/geometry.csv) used v106 timing. The [48 cutoff trials](results/budgets.csv) varied the two display deadlines. The [37 scheduling runs](results/pacing.csv) and [44 window tests](results/windows.csv) also tracked actual upload deadlines across all 12 routes. Those four tables and both neighbor reports reproduced byte for byte on a second run.

The [four controls](results/factorial.csv) show why the timing change matters. The faster geometry alone saved CPU time, but extra waiting absorbed the saving.

| Geometry | Display timing | Grid FPS | Stairs FPS | Missed blanks |
|---|---|---:|---:|---:|
| v106 | v106 | 22.531 | 18.715 | 21 |
| v106 | v107 | 22.464 | 18.316 | 20 |
| v107 | v106 | 22.531 | 18.316 | 27 |
| v107 | v107 | 22.763 | 19.113 | 22 |

The [linker](build107.py) moved the initial queue cutoff from scanline 104 to 100 and the extra command cutoff from 56 to 64. Simulation now checks for a pending upload from line 114 instead of 126. Camera work can begin before line 104, previously 108. This combination preserved or improved the completed frame count on every standard route. The highest grid mean, 22.829 FPS, missed 39 blanks and dropped the primary walkway below 30 FPS.

## Correctness and limits

* The [dry edge test](crest107.py) runs both native routines with a controlled near-floor result. All [12,152 inputs](results/crest.csv) matched, including 378 recovered thin edges, 4,060 hidden cases and 7,714 solid cases. All [18,385 terminal wall cases](results/wall-checks.csv) passed.
* [25,760 fixed rays](results/records.csv) matched directly. [2,092 geometry draws](results/raw-bands.csv) matched across 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples. All [394 matched views](results/pixel-parity.csv) were pixel-identical to v106.
* [PC agreement](results/accuracy.csv) on 123 grid poses stayed at 38.0797% within two RGB555 steps per channel and 2.4996% exact against the 4 × 4 downsampled reference. Only 20 poses reached 50% within tolerance. The primary cache scored 36.2266%. All [1,734 recorded draws](results/holdout-summary.csv) used a cache. This describes the replay sample only.
* [Thirty input comparisons](results/input-checks.csv) matched 5,185 replayed simulation ticks. First ammo and turn times held at all [12 start delays](results/start-delay.csv). [Nine missions](results/check-missions.csv) fired five shots each with no command overflow. The [resume tests](results/resume.csv) cycled each quality setting three times.
* ModRetro validated the 8 MiB MBC5 header. PyBoy 2.7.0 ran the linked ROM through movement, reversing, firing, the map and returning to play. Physical hardware timing remains unverified.

## Next bottleneck

On the [grid walkway](results/frames.csv), the CPU spent 85,363 cycles per frame interval in simulation, 40,009 adding surface details and 56,463 writing tiles. Surface details cost only 8,043 cycles in the fight and 9,681 on the stairs. The next experiment should profile the shoreline neighbor lookup and tile writes together while checking every water boundary and the eight missed uploads on this route.

## Reproduce

Follow the [v106 prerequisites](../blank/README.md#reproduce) and run from the repository root.

```sh
Cartridge/experiments/tile-lab/relay/endpoints/run.sh all
```

Use `build` for the native images only. The [runner](run.sh) also accepts `adjacent`, `crest`, `trials`, `verify`, `stages`, `compare`, `video` and the earlier verification tasks. The [layout test](bench107.py) pins v106 and limits edits to banks 20, 115 and 238, the fixed timing operands and checksum. The two linked images differ in 435 bytes.

Open `Cartridge/build/shared-v90/endpoints/both.gbc` and press **Start** for Shared Tiles. The directory also holds `motion.mp4`, `controls.mp4` and `pc-before-after.png`. The GB Studio browser export is unchanged.
