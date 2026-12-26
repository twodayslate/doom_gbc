# Multiple floor heights in a column

Use `Cartridge/build/shared-v90/posts/both.gbc` for this experiment. Start launches Shared Tiles. This 8 MiB MBC5 cartridge builds on [the lower-wall and stair renderer](../edges/README.md). The standard GB Studio export stays unchanged.

A column that crosses at least two floor boundaries of unequal height now costs **10.51% fewer CPU cycles** on average. With two or more upward steps the saving reaches **14.39%**. The optimized renderer reproduces every tested pixel of the previous build. Matching the PC game more closely remains a separate problem.

## Gameplay speed

[Timing](results/timing.csv) counts completed background page flips in PyBoy 2.7.0 with CGB double speed and audio emulation. Both cache layers, controls, actors and the weapon are active. Physical hardware timing remains unverified.

| Route | Before FPS | After FPS | Gain |
|---|---:|---:|---:|
| Stair climb | 12.742 | 13.538 | 6.25% |
| Computer room fight | 14.335 | 15.330 | 6.94% |
| Walkway turn | 11.946 | 12.742 | 6.66% |
| Six-route mean | 17.753 | 18.316 | 3.18% |
| Continuous play | 21.384 | 21.753 | 1.73% |

The first three rows use the offset starts that exercise the grid. The six-route mean gives equal weight to those and the offset turn, curved movement and reverse routes. Each route runs for 300 LCD refreshes except the 150-refresh climb. The [continuous run](results/continuous.csv) gained five flips over 810 refreshes. Its [first two segments](results/controls.csv) stayed on the primary cache and retained exactly the same counts.

The climb gained two flips, 32 to 34. Its longest stretch with the same playfield grew from 167 to 184 ms. In the fight the longest hold fell from 201 to 184 ms and the first ammo decrease moved from 184 to 201 ms. Both builds fired 13 shots and finished with 34 health. The timing changes can move the player and enemies to different places at the same wall-clock time. Use the stills for visual comparisons.

[Seven starting angles](results/headings.csv) per route check the sensitivity to small camera changes. Offset by −4, −2, −1, 0, 1, 2 and 4 of the 256 headings, the new build gained flips in all 21 paired runs. The climb averaged 12.80 to 13.48 FPS, the walkway 11.89 to 12.54, and the fight 14.45 to 15.22. These trials include the three standard starts.

## Where the time went

The [CPU probe](profile93.py) timed 123 fixed grid cameras twice each. Every column retains the same sequence of height changes and rises. Numbers include interrupts and stalls. A second pass with extra column probes reproduced the same stage times. Column costs measure the rasterizer alone. The whole draw runs from grid raster entry to the writer's final return, excluding game simulation and presentation.

| [Column group](results/profile-columns.csv) | Count | Before T-cycles | After T-cycles | Saved |
|---|---:|---:|---:|---:|
| Flat | 1,120 | 5,152 | 5,013 | 2.71% |
| One change | 1,546 | 8,537 | 7,967 | 6.68% |
| Two or more changes | 2,254 | 14,188 | 12,697 | 10.51% |
| Two or more rises, a subset of the last group | 308 | 18,881 | 16,165 | 14.39% |

[Whole draws](results/profile.csv) averaged 307,707 to 284,423 T-cycles, down 7.57%. Raster time fell 8.61%, tile packing 6.57% and final writes 6.53%. The unchanged floor and shoreline pass measured 2.00% slower. Rasterization still takes about two thirds of the measured time. The stair foot saved 10.81% overall, the raised platform 10.62%, the computer room 15.67% and the walkway 7.53%. [Individual draws](results/profile-draws.csv) include each stage and the number of columns in each group.

## Implementation and trials

1. [Projection](build93.py) stores two adjacent heights together, interleaved at each of 128 depths. A shift and rotate form the lookup address. The integer edge and its fractional crest now share an index. The two fixed trim heights use the same layout.
2. [Crossings](posts93.asm) use the higher projected floor for sprite clipping and boundary drawing. Downward crossings reuse that projection for the near floor. The first map has 85 fixed floor materials, so a small table selects uniform ink or a perspective ramp while heights remain dynamic. Liquid faces retain the shoreline tags.
3. The caster records sprite support before skipping a hidden face. When the higher floor is already behind the lower clip limit, neither floor can paint a new row. An early shortcut advanced directly to the next sector on a hidden rise. At `portals-024` the picture matched but the last two depths changed from 152 to 184 in four-unit samples. The ceiling had just closed the opening. Hidden rises now use the same portal termination check as visible rises.
4. The [packer](pack93.asm) stores the first possible marked band per column. The lower clip limit moves only upward, including when a thin step collapses into one band. This permits 0, 4, 7, 10 or 14 ordinary tile rows before six-bit pair checks start. Rounding down avoids missing either half of a tile.
5. The [writer](strip93.asm) reads joined tile IDs and attributes directly from two aligned pages for all 134 combinations. The linker changes banks 115, 116 and 118 plus the global checksum. The 1,336 primary images, grid directory, input logic, sprite sizes, tile budget and 20 grid rays are unchanged.

| [Trial](results/speed.csv) | Mean FPS | Climb | Fight | Walkway |
|---|---:|---:|---:|---:|
| Previous build | 17.753 | 12.742 | 14.335 | 11.946 |
| Projection alone | 17.786 | 12.742 | 14.534 | 11.746 |
| Crossings including projection and clipping | 18.250 | 13.140 | 15.330 | 12.543 |
| Crossings plus row skipping | 18.283 | 13.140 | 15.529 | 12.543 |
| Crossings plus direct writer | 18.383 | 13.538 | 15.529 | 12.543 |
| Both additions with hidden faces still processed | 18.184 | 13.538 | 14.932 | 12.344 |
| Both additions with hidden faces skipped | 18.316 | 13.538 | 15.330 | 12.742 |

All variants matched all 123 forced grid views. The direct writer without row skipping won the six-route mean by 0.067 FPS. The combined version had the fastest slowest route, matched its stair speed and narrowly led across the 21 angle tests at 13.747 versus 13.728 FPS. It is the version used for the full comparisons and safety checks. A one-flip difference in the shorter trials is 0.398 FPS.

## Pixel accuracy and verification

- [PC comparison](results/accuracy.csv) uses 123 matched 160 × 112 backgrounds. With the primary cache bypassed in emulator memory, the 4 × 4 downsampled PC match stayed **38.0797%** within two RGB555 steps on every channel and **2.4996%** at exact equality. Only 20 views passed 50%. The full-resolution PC reference scored 36.8343% with tolerance. With the primary cache enabled, the 4 × 4 score stayed 36.2266%.
- [Pixel equality](results/pixel-parity.csv) found zero differences across 7,203,840 pixels in 394 paired fixed images, including 28 with actors and HUD. [Replay](results/holdout-summary.csv) covered all 1,734 camera requests with 20 primary hits, 1,714 grid hits and no live fallbacks. All [tile maps, depth, clip, material and lighting records](results/holdout.csv) matched. Agreement with the separate desktop renderer stayed 60.8662%.
- [Matched and near-step tests](results/equivalence.csv) and the [door and sector sweep](results/sweep.csv) covered 875 poses and 1,750 redraws. All 980,000 tile and attribute bytes, 70,000 depth samples and 33,530 active sprite clip records matched, including eight stacked boundaries in a single column.
- [Grid checks](results/cells.csv) ran 124,050 probes against 17,312 mapped cells. [Primary checks](results/check-wide.csv) exercised all 1,336 views. [Projection checks](results/check-rays.csv) covered 10,280 rays and nine door heights. The [nine missions](results/check-missions.csv) each fired five shots without queue overflow. [Display checks](results/check-display.csv) verified 752 transfers and [WRAM checks](results/check-wram.csv) protected 2,668,925 bytes across writer calls. The ModRetro plugin validated the combined ROM header and ran a separate launch, movement, turn, firing and reverse test through frame 698.

## Reproduce

Use the [previous build prerequisites](../edges/README.md#verification-and-reproduction) and local assets. Set `PYTHON` to an interpreter with PyBoy 2.7.0, Pillow and NumPy. Put RGBDS and optionally FFmpeg on the path. From the repository root, run

```sh
Cartridge/experiments/tile-lab/relay/posts/run.sh all
```

The runner also accepts `build`, `check`, `profile`, `components`, `headings`, `compare`, `report` and `video`. The linker checks the predecessor SHA-256, patch extents and overlap. See [input and output hashes](results/builds.csv). Output goes under `Cartridge/build/shared-v90/posts/`. Open `pc-before-after.png` for matched PC and cartridge views, `before-after.png` for actor views, `motion.mp4` for four timed routes or `controls.mp4` for the continuous input sequence. Generated ROMs, game assets and footage stay local.
