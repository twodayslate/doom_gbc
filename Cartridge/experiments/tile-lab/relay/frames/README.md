# Hangar frame timing

The [v98 cartridge](results/builds.csv) averages **20.21 FPS**, up from **19.78** across six Hangar routes. The largest gain came on the walkway, from **13.54 to 14.53 FPS**. In 12 routes the longest extra delay for an already queued page fell from five display refreshes to one. The slowest scenes remain below 20 FPS.

Use `Cartridge/build/shared-v90/frames/both.gbc` and press **Start** for Shared Tiles. The [linker](build98.py) updates code in banks 238, 241, 242 and 247 of the pinned [ray build](../rays/README.md). The ROM is still 8 MiB. The GB Studio export, level data, graphics, resolution, cache size and audio routines are unchanged. Measurements used PyBoy 2.7.0 in CGB double speed. Physical hardware was not timed.

## Gameplay results

[Gameplay FPS](results/timing.csv) counts completed background page flips per emulated second with the weapon, sound, actors and both caches enabled. The six routes get equal weight. The climb lasts 150 refreshes and each other route lasts 300. The [continuous test](results/controls.csv) runs a separate 810-refresh sequence without resetting the camera. The heading test reuses three of the standard starts.

| Test | v97 FPS | v98 FPS |
|---|---:|---:|
| Offset turn | 25.882 | 26.280 |
| Curved movement | 21.900 | 22.099 |
| Reverse | 25.484 | 25.683 |
| Computer room fight | 16.326 | 16.724 |
| Walkway turn | 13.538 | 14.534 |
| Stair climb | 15.529 | 15.927 |
| **Six-route mean** | **19.777** | **20.208** |
| Seven angles, fight | 16.411 | 16.639 |
| Seven angles, walkway | 13.765 | 14.477 |
| Seven angles, stairs | 15.814 | 16.098 |
| **21-start mean** | **15.330** | **15.738** |
| Continuous play | 22.343 | 22.564 |

In the [21 starts](results/headings.csv), 17 improved, three tied and one regressed. The fight at heading 219 dropped from 16.724 to 16.326 FPS. Counting changes on the LCD above the HUD, the 21-start average rose from 15.178 to 15.577 FPS. In the six standard routes the longest unchanged view fell from 184 to 167 ms.

There were tradeoffs in the separate primary-cache tests. Firing while turning lost one frame over 300 refreshes, from 32.253 to 32.054 FPS. In the primary-cache fight the first ammo decrement moved from 167 to 184 ms and the longest hold from 134 to 151 ms. In the grid fight the first ammo decrement moved from 218 to 184 ms. These are gameplay counters. They do not directly measure when a muzzle flash reaches the LCD.

## Where the cycles went

The [profiler](frame98.py) accounts for complete intervals between consecutive page changes. It charges each nested call to its own category so a presentation from inside the simulation does not count twice. The intervals include interrupts and stalls. Each instrumented run had to reproduce the uninstrumented gameplay counters. Means below give each grid route equal weight and are rounded to CPU T-cycles per published frame.

| [Full-frame profile](results/frames.csv) | v97 | v98 |
|---|---:|---:|
| Game simulation | 63,041 | 60,175 |
| View preparation | 23,837 | 22,856 |
| Drawing objects | 36,193 | 31,615 |
| Waiting for the display | 55,677 | 52,334 |
| Grid raster | 131,071 | 131,477 |
| **Whole frame including all other work** | **445,752** | **434,404** |

1. [Actor clipping](clip98.asm) reads edge pairs sequentially and only checks the floor height when a nearer edge could trim the sprite. It preserves the support-height comparison and restores WRAM bank 5. Mean cost fell from 7,625 to 2,036 cycles in [2,582 controlled cases](results/clip-checks.csv).
2. [Projectile and actor scans](sim98.asm) walk the two projectile arrays directly, preserve slot order and rescan after damage can spawn another missile. Actor selection uses a complemented camera delta for the same spatial bins. In [2,840 controlled cases](results/sim-checks.csv), the projectile routines saved 36–60% and the actor filter saved 7.8%.
3. [Publication timing](build98.py) uses a single initial scanline cutoff of 72 in cached play. After a simulation tick, a pending frame can wait for another command only before line 48 and only within the current input snapshot. The final command always publishes a pending page. Forced redraws retain their immediate path, and interrupt handling and the upload routines remain unchanged.

[Isolated tests](results/speed.csv) averaged 20.108 FPS for clipping, 19.943 for simulation and 19.743 for timing. The [two code optimizations together](results/combined.csv) reached 20.241 FPS before the timing change. With those two edits and the [original scheduler](results/prior-schedule.csv), 813 deferred pages missed 49 refresh opportunities in total and one page missed six. The selected timing gives up 0.033 FPS there to reduce delays. A separate gun experiment paired the clears of invisible sprite rows. It saved 1,136 cycles per upload in the test fight with no FPS change, so it was omitted.

### Choosing the cutoff

The [initial trials](results/cutoffs.csv) varied the turn and movement cutoffs, the redraw guard and the budget for another input. Blank extra fields keep the original single-tick limit. The [combined trials](results/combined.csv) use both code optimizations. A single number keeps the original timing branch with equal turn and movement cutoffs. Two numbers use the new branch. Wait times in those two logs are thousands of cycles. The [broader sweep](results/pacing.csv) counts additional refreshes per route in its last 12 columns.

| [Timing trials](results/budgets.csv) | Grid FPS | Primary FPS | Extra refreshes across 12 routes | Maximum per deferred page |
|---|---:|---:|---:|---:|
| 112 / 72 | 20.374 | 28.570 | 75 | 6 |
| 108 / 56 | 20.407 | 28.603 | 63 | 6 |
| 96 / 40 | 20.341 | 28.503 | 49 | 6 |
| 72 / 16 | 20.108 | 28.503 | 36 | 5 |
| **72 / 48** | **20.208** | **28.636** | **29** | **1** |

The fastest grid setting also led the [21-start cutoff comparison](results/angle-trials.csv) at 15.88 FPS, but held some finished frames for six extra refreshes. At 72 / 48 the [queue probe](results/queue-checks.csv) found 29 late pages out of 709 deferred, down from 44 out of 798 on v97. Extra display periods fell from 48 to 29. These delays start when a finished page enters the queue. They exclude time spent producing the frame. Other routes may have longer delays.

## Correctness

- [Display checks](verifyqueue98.py) found all 709 deferred pages unchanged until submission. All 1,290 complete uploads matched both VRAM maps, sprite attributes, sprite tiles and detail data. Their page changes occurred on lines 146–151 in VBlank. The extra command path ran 61 times, with at most two ticks per queued page observed.
- [Per-command replay](results/input-checks.csv) checked 30 starts. Four combat angles took six more damage in the refresh-driven run. The first turn-and-fire command arrived at command index 24 instead of 23 because the camera readiness test completed one simulation tick later. [Replaying v97's input sequence](verifyinputs98.py) reproduced position, heading, health, ammo, map objects and both projectile arrays on all 5,162 ticks. This diagnostic run is excluded from FPS numbers.
- [Fixed-camera pixels](results/pixel-parity.csv) matched v97 in 394 of 394 views. [Agreement with the PC reference](results/accuracy.csv) remained 38.0797% for 123 forced grid views with 4 × 4 downsampling and a tolerance of two RGB555 steps per channel. Exact agreement was 2.4996%. [All 1,734 replay maps](results/holdout-summary.csv) matched. The primary cache handled 20 and the grid handled 1,714. Coverage is specific to the recorded replay.
- [Direct ray checks](results/records.csv) matched 25,760 fixed rays. [Pre-pack tests](results/raw-bands.csv) matched 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples. The [door sweep](results/sweep.csv) and [312 live redraws](results/live.csv) passed. [All nine missions](results/check-missions.csv) fired five shots apiece without command overflow. Tests verified [780 maps](results/check-display.csv) and [2,760,835 guarded bytes](results/check-wram.csv). ModRetro validated the header and ran a separate movement and shooting test through emulator frame 808.

## Remaining cost

Grid rasterization alone still takes about 163,000 cycles per walkway frame and 184,000 on the stairs. On the walkway the simulation takes another 126,000. The [fixed-camera grid benchmark](results/profile.csv) changed by under 0.1% overall. The next useful measurements are the cost of individual grid crossings and the monster thinking routines inside the simulation. The higher FPS here came from work around the grid renderer.

## Reproduce

Use the [ray build prerequisites](../rays/README.md#reproduce). Put RGBDS and FFmpeg on the path and set `PYTHON` to the interpreter with PyBoy, NumPy and Pillow. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/frames/run.sh all
Cartridge/experiments/tile-lab/relay/frames/run.sh budgets
```

The [runner](run.sh) also accepts `build`, `frames`, `inputscheck`, `queuecheck`, `clipcheck`, `simcheck`, `components`, `headings`, `time`, `controls`, `compare` and `video`. Use `budgets 72/48 108/56` for a custom cutoff comparison. The early pilot logs preserve intermediate runs. Generated ROMs, the PC comparison sheet, `motion.mp4` and `controls.mp4` stay local under `Cartridge/build/shared-v90/frames/`.
