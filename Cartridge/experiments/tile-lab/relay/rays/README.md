# Hangar ray projection and turn cache

The [new 8 MiB cartridge](results/builds.csv) draws the same scenes faster in the first mission's Shared Tiles grid renderer. Projection took **12.4% fewer cycles**, crossing sector boundaries took **7.9% fewer**, and the full grid interval through tile writing took **2.8% fewer**. The gain in play was small. The six-route average rose from **19.74 to 19.78 FPS**. The standard computer fight and walkway each lost one completed frame in 300 refreshes.

Use `Cartridge/build/shared-v90/rays/both.gbc` and press Start for Shared Tiles. This experiment changes banks 20 and 115 and the global checksum of the [span build](../spans/README.md). The primary background cache, other missions' renderers and GB Studio export remain unchanged. All performance measurements used PyBoy 2.7.0 in CGB double speed. Physical hardware was not timed.

## Gameplay

[Gameplay FPS](results/timing.csv) counts completed background page flips per emulated second, with actors, audio, weapons and both caches on. The climb lasts 150 refreshes and the other routes 300. Each contributes equally to the mean. The [heading sweep](results/headings.csv) repeats the three hardest routes at seven starting angles each. Across those 21 comparisons, 14 improved, four tied and three declined.

| Test | Before FPS | After FPS |
|---|---:|---:|
| Offset turn | 25.882 | 25.882 |
| Curved movement | 21.502 | 21.900 |
| Reverse | 25.285 | 25.484 |
| Computer room fight | 16.525 | 16.326 |
| Walkway turn | 13.737 | 13.538 |
| Stair climb | 15.529 | 15.529 |
| **Six-route mean** | **19.743** | **19.777** |
| Seven angles, fight | 16.383 | 16.411 |
| Seven angles, walkway | 13.481 | 13.765 |
| Seven angles, stairs | 15.302 | 15.814 |
| **21-start mean** | **15.055** | **15.330** |
| Separate continuous play | 22.269 | 22.343 |

In the fight, both runs fired 13 shots and ended with 28 health. The first ammo drop moved from 184 to 218 ms. Both had the same [visible update rate](results/visible-motion.csv) of 16.38 FPS using the 1% playfield-change threshold, and the longest hold stayed at 184 ms. [Continuous play](results/controls.csv) gained one flip on the last turn while firing. Its [longest interval below the visual threshold](results/visible-controls.csv) was still 804 ms. These tests use timed inputs, so changes to rendering speed can change the resulting game state.

## Where the time went

The [baseline profile](results/ray-costs.csv) recorded 16,182 projected crossings and 15,884 consumed. Early termination alone could eliminate at most 1.84% of those records. The [profiler](cost97.py) measures the WRAM call from ROM and models its copy and projection instructions separately. The model accounts exactly for 4,646 of 4,920 calls. The remainder is reported separately. The table uses [measured stage boundaries](results/stages.csv), including interrupt and stall time.

| Mean T-cycles per grid draw | Before | After | Reduction |
|---|---:|---:|---:|
| Column setup through entry to selector | 7,600 | 5,920 | 22.11% |
| Ray selector through return to raster bank | 31,506 | 27,598 | 12.40% |
| Sector traversal and height tests | 18,618 | 17,156 | 7.85% |
| Entire rasterizer | 150,561 | 143,859 | 4.45% |
| Full grid interval through tile writing | 238,741 | 231,970 | 2.84% |

All [246 matched draws](results/profile-draws.csv) improved in both raster and total time. The test forces the secondary grid by disabling the primary directory in emulator memory. These intervals exclude camera preparation, game simulation, sprites, sound outside the intervals and presentation. The computer room still took 268,720 cycles on average through the writer. Tile writing and packing together account for about 71,679 cycles on the average grid draw. Profiling complete frame time through presentation would help explain the smaller gameplay gains.

### Implementation

- [Camera and ray code](rays97.asm) patch the phase page, path address, bank and [signed origin operands](camera97.asm) once per redraw in each buffer's WRAM. The 204-byte kernel ends at the exclusive address D6CC, leaving eight bytes before the first column markers. A negative delta uses the carry from doubling. Forward stores preserve the four-byte depth, axis, offset and sector layout. Terminal traversal reads the axis and offset directly without advancing and rebuilding the cursor.
- The [linker](build97.py) moves one sky strip to free a 256-byte ROM page for direction bits. It verifies all 28 visible rows at every heading. The canvas pointer, correction page and signed angle share one sequential record per screen column. A miss jumps into WRAM and returns directly to the bank 115 save decision. Bank switches preserve the audio interrupt's bank marker.
- The stationary cache uses the same 4 KiB in SRAM bank 1. Each of 128 slots can hold eight crossings. Opposite headings share a slot, so a miss clears the opposite tag before writing. Longer rays are recomputed. Movement and door invalidation still use the existing generation counter.

[Seven trials](results/trials.csv) compared the same inputs. Trial 6 had the best 21-start average and tied for the lowest cold raster cost. Trial 4 led the six standard routes and trial 5 led continuous play. Trial 7 retained four crossings per slot with the final math. The [separate component tests](results/speed.csv) show why hit rates alone cannot predict gameplay speed.

[Repeated-camera timing](results/turns.csv) uses 123 matched views, two cold draws, one fill and one reuse. The versions with four and eight crossings per slot use identical projection code. The wider slots cost 2,664 more raster cycles to fill but saved 6,254 cycles on the next draw. Reuse increased from 1,958 to 2,432 of 2,460 rays. Compared with the original span build, the reused draw dropped from 125,332 to 115,987 cycles.

## Correctness

- [Direct ray tests](results/records.csv) compared 25,760 fixed-camera rays covering 322 poses and all 256 headings and subcell phase pairs. On the reuse draw, hits rose from 5,666 to 6,357 of 6,440. The [independent model](verify97.py) also checked 6,324 moving gameplay rays and 6,440 rays during reverse turns. It verified SRAM tags, direction bits, door state and 233 returns to a slot after looking the opposite way. A range sentinel at the half-coordinate wrap needs the hardware's eight-bit index for its unused tangent byte.
- [Pre-pack comparisons](results/raw-bands.csv) matched 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples over 2,092 redraws. [Fixed views](results/pixel-parity.csv) matched pixel for pixel in all 394 cases. All [1,734 replay maps](results/holdout-summary.csv) matched, with 20 primary and 1,714 grid draws. This is 100% coverage of the replay. [PC agreement](results/accuracy.csv) remained 38.0797% against the 4 × 4 downsampled reference within two RGB555 steps per channel, 2.4996% exact.
- The [cell probes](results/cells.csv), [primary cache](results/check-wide.csv), [nearby poses](results/equivalence.csv), [door sweep](results/sweep.csv) and [306 live redraws](results/live.csv) passed. All [nine missions](results/check-missions.csv) fired five shots without queue overflow. The tests checked [772 display maps](results/check-display.csv) and [2,729,020 guarded bytes](results/check-wram.csv). ModRetro validated the header and ran a separate movement and shooting sequence through emulator frame 808.

## Reproduce

Use the [previous prerequisites and local inputs](../spans/README.md#reproduce). Set `PYTHON` to the interpreter with PyBoy, NumPy and Pillow. Put RGBDS and FFmpeg on the path. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/rays/run.sh all
```

The [runner](run.sh) also accepts `build`, `cost`, `turns`, `records`, `verify`, `check`, `live`, `stages`, `profile`, `components`, `headings`, `compare`, `report` and `video`. It reproduces the selected build, its components and the four-crossing comparison. The trial log preserves intermediate measurements. The ROMs, comparison sheets and videos stay local under `Cartridge/build/shared-v90/rays/`.
