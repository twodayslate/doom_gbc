# Forty live rays on Shared Tiles

This isolated experiment uses the exact 7f625a8 cartridge and the new surface library. It computes forty bearings during gameplay, without a camera cache or desktop rendering. The only new precomputed data are angle offsets, 101 joined patterns and a 768-byte lookup. It stays experimental because the second pass consumes about half the available drawing rate for very little visible improvement.

| PyBoy world FPS | 20 live | 40 live |
| --- | ---: | ---: |
| Turn | 24.69 | 12.74 |
| Walk, first 150 refreshes | 13.94 | 7.57 |
| Stairs, first 150 refreshes | 12.34 | 6.77 |
| Turn and fire | 20.71 | 11.15 |
| Computer room fight | 13.54 | 7.57 |
| Walkway turn | 11.15 | 6.17 |

[Timing](results/timing.csv) counts presented background pages under the same controls. Each moving route was repeated to check counts and input queue overflow. [Travel](results/travel.csv) measures the shorter movement windows before reaching a wall. The full 300-refresh walks include stationary time.

| Background agreement, 123 poses | 20 live | 40 live |
| --- | ---: | ---: |
| Downsampled PC | 34.901% | 34.909% |
| PC boundary band | 36.221% | 35.944% |
| Desktop | 45.732% | 45.525% |

[Scores](results/scores.csv) include exact RGB555, average absolute channel errors and views above 50%. The close tolerance is two RGB555 steps per channel. Both desktop comparisons use the same unmodified finish.gbc as the assisted reference. The downsampled PC images average 4 × 4 source blocks before alignment. The candidate atlas changes no reference pixels.

## What the cartridge does

[The assembler](paired.asm) traces the centers of both 4-pixel halves of each tile with two passes through the live renderer. Ray and sky sampling and the wall selector share the current 20 bearing offsets at D42B–D43E. The camera yaw stays fixed. The two rays keep the same parent tile's perpendicular correction row. Each receives separate depth in the existing forty hardware-actor lanes. The twenty floor clip groups and panel host tests still follow the right ray, which can cause inconsistencies at step boundaries.

The left tile and attribute planes occupy SRAM 3 at A300 and A500, left depths at A6C0. A second draw projects the right side and tries to join both halves with a single GBC palette per 8 × 8 tile. [The compiler](dual.py) ranks pairs from 64 headings at each of six training positions. It chooses joins from matching palettes, checks each full tile ID and attribute at runtime, and falls back to the right-hand tile when the library has no match. The samples are development views. The compiler reads material IDs and existing patterns only.

[The replay checks](results/check.csv) verified 246 draws across the 123 pose setups, including all 9,840 depth values and the tile and attribute planes before panel drawing. Of 4,920 depth pairs, 2,508 differed. The two passes disagreed on 13,162 of 68,880 cells. Only 2,110 of those disagreements resolved to a joined tile. The hard limit here is representing both surfaces inside one tile, as well as the cost of tracing and packing twice. Timing this implementation does not predict the cost of a separate precomputed renderer.

## Reproduce

Use the [finish experiment fixtures](../../finish/README.md), RGBDS and the exact local cartridge at `build/shared-v90/finish/finish.gbc` with matching debug symbols. Its SHA-256 is pinned in the compiler because the small native patch uses fixed linked addresses. From Cartridge set `PYTHON` to the PyBoy environment and run `experiments/tile-lab/wide/live40/run.sh`. It produces `dual.gbc`, the `vis.png` comparison and CSVs in `build/shared-v90/wide-live`. The build is for Shared Tiles testing only. No physical hardware was tested.
