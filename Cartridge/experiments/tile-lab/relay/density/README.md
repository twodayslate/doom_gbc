# v118 · Hangar directional cache and tile corners

The new cache doubles the stored directions per camera from 64 to 128 in an 8 MiB Game Boy Color ROM. The new edge renderer can put a 4×4 corner inside an 8×8 tile. These are independent changes to the first mission's **Shared Tiles grid**. Each experiment uses the same 40 projected rays as [v117 early merge](../widths/README.md). The 1,336 primary backgrounds, remaining missions and separate GB Studio export keep their existing rendering paths.

**For play, try `edges.gbc`.** It had the highest edge agreement and maintained the baseline frame rate. **For the most accurate cached geometry, try `both.gbc`.** It had the best overall color match. Its largest gains were in the open doorway and upper landing, with a regression at the outdoor ledge. None of the new builds reached the goal of 50% pixel agreement in every view. The existing default remains in place.

## Before and after

| [123 matched PC views](results/summary.csv) | PC 4×4 | Exact RGB555 | Boundary | Direct PC resize | Views ≥50% | Six routes FPS | Continuous FPS |
|---|---:|---:|---:|---:|---:|---:|---:|
| Before · split40 | 43.7239% | 7.2722% | 40.5866% | 41.9927% | 33 | 15.562 | 21.753 |
| Denser cache | 43.7854% | 7.2534% | 40.6312% | 42.0254% | 33 | 14.998 | 21.310 |
| Tile edges | 43.8246% | **7.3340%** | **40.8123%** | 42.0691% | 34 | **15.662** | **21.753** |
| Both | **43.8858%** | 7.2955% | 40.7893% | **42.0726%** | 34 | 14.998 | 21.310 |

The [benchmark](bench118.py) uses 123 matched original PC background frames, 2,204,160 pixels per build. It bypasses the primary directory in emulator memory for the grid comparison. The [scorer](../../../pixel-audit/score.py) averages the PC playfield in 4×4 blocks before alignment to 160×112. A match allows at most two levels of difference per five-bit RGB channel. Exact requires all three channels to agree. The boundary mask comes from [PC surface labels](results/surfaces.csv). Direct resize uses a box filter from 320×168 to 160×112 without the preliminary block average. Sprites, weapon and HUD are excluded from these comparisons. The same fixed set informed development.

| [PC 4×4 match by camera](results/views.csv) | Before | Denser cache | Tile edges | Both |
|---|---:|---:|---:|---:|
| Computer room | 53.38% | 51.86% | 53.24% | 51.50% |
| Closed door | 42.21% | 43.92% | 43.94% | 44.19% |
| Open door | 44.02% | 47.27% | 44.00% | 48.45% |
| Stairwell | 79.86% | 80.26% | 79.98% | 80.52% |
| Upper landing | 49.17% | 49.53% | 52.78% | 52.29% |
| Green walkway | 77.65% | 77.22% | 77.56% | 77.27% |
| Outdoor ledge | 36.94% | 34.77% | 36.47% | 33.83% |
| Entrance | 33.90% | 32.96% | 34.29% | 33.37% |

[Paired results](results/effects.csv) show that both changes improved 62 views, left one tied and reduced agreement in 60. The open doorway gained 4.43 percentage points and the landing gained 3.12. The outdoor ledge lost 3.10 points. Changes use scores before rounding. The blue area is still missing on the right of that outdoor view, and the cabinet stripes in the computer room still have coarse outlines. Across the full set, walls gained 0.27 points while floors lost 0.25.

Primary lookup returned identical backgrounds in all 123 fixed views, with 40.70% agreement against PC 4×4. The [120 additional rotations](results/accuracy.csv) have a project desktop reference only. Agreement against that reference decreased from 40.01% to 39.65%. For comparison, the earlier [20-ray v116](../widths/results/summary.csv) reached 43.97% PC 4×4 and 25.28 FPS on the six grid routes. The new builds improve on the faster **40-ray** prototype. The 20-ray build still leads them on average speed and PC pixel agreement.

## Where density helps

The [geometry audit](geometry118.py) traces four cardinal camera headings with 40 rays each from the center of all 17,395 optical cells, including sight openings. It compares the path selected by each cartridge with a direct trace at the same point and projection angle through the project's optical map. It follows operable portals, before moving-door clipping. These percentages measure geometry within the GBC map, separately from matching PC screen pixels.

| [Measured over 2,783,200 rays](results/geometry.csv) | 64 directions | 128 directions |
|---|---:|---:|
| First surface matches | 86.16% | 89.37% |
| Complete crossing sequence matches | 70.77% | 77.51% |
| Complete sequence at stored origins | 77.59% | 83.34% |
| Complete sequence at offset positions | 69.46% | 76.39% |

The 128-direction lookup corrected 271,317 paths and lost 83,758. Across the [fixed emulator captures](results/check-counts.csv), the 40 rays used an average of 32.16 distinct bearings, up from 16.65. Several bearings select the same stored sequence, so unique paths rose from 10.17 to 14.16. The final wall still has four-pixel height bands and one palette per 8×8 tile. Correcting a ray's path often leaves the visible tile unchanged.

### Storage

Independent two-byte pointers would need 1,650,688 bytes before storing a single sector crossing. Only 1,261,568 bytes are available in the 77 cache banks. The [compiler](build118.py) groups nearby camera origins in X order, shares common path endings across groups of up to eight banks and stores only changes between adjacent directions. A 16-bit reference combines three bank bits with a 13-bit word offset. Sixteen change masks per camera identify 308,761 references. The [bank layout](results/banks.csv) occupies 459,634 bytes of crossing streams and 742,802 bytes of index data and code, for 1,202,436 bytes total in the existing allocation.

The [native decoder](density118.asm) expands the selected camera once per grid draw into the retired turn cache in SRAM bank 1, then reuses it for both ray passes. The fractional yaw lookup stores signed displacements from the coarse yaw. No screenshot data enters the geometry tables. The [round-trip check](results/check-coverage.csv) verifies all 825,344 paths at 6,448 origins and all 25,600 camera shift and angle combinations. The 412,672 even paths match the old cache exactly. The longest new sequence has 31 events, within the 32-entry scratch buffer.

### Tile edges

The [tile fitter](edge118.py) distinguishes projected wall families from floor tags at the same numeric index. It estimates separate upper and lower tones for each four-pixel half, then minimizes color error across the four quadrants. The fit must cost less than 7/16 of repeating the right half. Flat or poorly matched edges retain the original texture. Liquid boundaries continue through the shoreline painter.

The selected contrast cutoff of two RGB555 levels and fit threshold of 7/16 reached 43.8246% PC match and 40.8123% boundary match. Earlier combinations of four levels with 7/16 and three with 8/16 scored 43.8186% and 43.8202% overall. Their boundary scores were 40.6683% and 40.6564%.

Four corner patterns reuse VRAM bank 1 slots 240, 241, 242 and 246. Eleven previous wall-strip references move to nearby base patterns. The [atlas check](results/check-edges.csv) verifies that all 374,080 primary cells avoid those slots. The new tables use 114 of 122 available riser slots. In [246 fixed draws](results/check-split.csv), the combined build merged 5,248 of 68,880 cells. The new corner patterns appeared in 890 cells across 214 draws. The checker also compared all depth lanes and tile reductions.

## Playback and checks

| [Emulated FPS](results/timing.csv) | Before | Denser cache | Tile edges | Both |
|---|---:|---:|---:|---:|
| Turn | 20.71 | 19.71 | 20.91 | 19.91 |
| Computer fight | 12.54 | 12.54 | 12.54 | 12.34 |
| Walkway | 11.55 | 10.95 | 11.55 | 10.95 |
| Climb | 11.15 | 11.15 | 11.55 | 11.15 |
| Longest hold, six routes | 201 ms | 218 ms | 201 ms | 218 ms |

Both caches, controller input, actors, weapon and HUD are enabled for timings. FPS counts completed background page flips per emulated second. The six-route mean weights the turn, walking turn, reverse, fight, walkway and climb equally. The climb lasts 150 LCD refreshes and the others last 300 each. The [810-refresh input sequence](results/controls.csv) spends its first 360 refreshes in primary views. That raises its [overall FPS](results/continuous.csv). The six primary routes averaged 33.22 FPS across all builds. A separate check counts changes covering at least 1% of the playfield in the [five recorded scenes](results/visible-motion.csv) and [continuous controls](results/visible-controls.csv).

[Runtime checks](check118.py) compare [projected rays](results/check-rays.csv) to independent floating-point calculations, including turns and a moving door. All [nine missions](results/check-missions.csv) fired five shots per build without input overflow. ModRetro validated the three new [8 MiB cartridges](results/builds.csv). A separate PyBoy 2.7 session on the combined build checked both turn directions, forward and reverse movement, two shots, switching weapons, climbing the stairs, picking up armor and returning from the map. The white flash during map transitions persists. Physical hardware was not tested.

## Reproduce

Use the [v117 prerequisites](../widths/README.md#reproduce) including the local game inputs and PC captures. Set `PYTHON` to the interpreter with the benchmark dependencies. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/density/run.sh all
```

The [runner](run.sh) accepts `build`, `check`, `geometry`, `scores`, `time`, `controls`, `report` and `video`. The report verifies the ROM hashes used for the three measurement steps. FFmpeg enables video. Open a cartridge and press **Start** for Shared Tiles.

Local output in `Cartridge/build/shared-v90/density/` includes `dense.gbc`, `edges.gbc`, `both.gbc`, the largest gains and loss in `highlights.png`, eight matched scenes in `pc-native.png` and `pc-before-after.png`, and real-time recordings in `motion.mp4` and `controls.mp4`. The baseline is `../widths/split40.gbc` relative to that directory. Only code, documentation and numerical measurements are tracked.
