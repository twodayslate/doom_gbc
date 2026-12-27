# Hangar wall cache and surface projection

The [v100 cartridge](results/builds.csv) averages **20.57 FPS** across six routes, up from **20.44** in [v99](../crossings/README.md). The final wall, floor and ceiling at the end of a ray take **9.33% fewer CPU cycles** in the fixed views. This saves about 2.18% of the grid rasterizer's time. Combat, stairs and the continuous run still have the same frame rate.

Use `Cartridge/build/shared-v90/walls/both.gbc` and press **Start** for Shared Tiles. This experiment updates Hangar's secondary grid renderer in bank 115. The primary cache, game logic, art, input handling, audio and display schedule are unchanged. The normal GB Studio export remains separate. Timings are from PyBoy 2.7.0 in CGB double speed. There are no physical cartridge timings.

## Gameplay

[Gameplay FPS](results/timing.csv) counts background page flips per emulated second. Actors, weapons, sound and both cache layers are active. Each route runs for 300 LCD refreshes except the 150-refresh climb. Each route carries equal weight. The [continuous run](results/continuous.csv) lasts 810 refreshes without resetting the camera.

| Test | v99 FPS | v100 FPS |
|---|---:|---:|
| Offset turn | 26.280 | 26.280 |
| Curved movement | 21.900 | 22.298 |
| Reverse | 25.683 | 25.882 |
| Computer room fight | 17.321 | 17.321 |
| Green walkway | 15.131 | 15.330 |
| Stair climb | 16.326 | 16.326 |
| **Six-route mean** | **20.440** | **20.573** |
| **21 difficult starts** | **16.174** | **16.212** |
| Continuous play | 22.711 | 22.711 |

The [angle sweep](results/headings.csv) runs seven headings each for the fight, walkway and stairs, including their standard starts. Five improved, 13 tied and three lost one flip each. The mean rate of visibly changed frames rose from 15.994 to 16.060 FPS. On the standard offset turn, visible changes fell from 26.280 to 26.081 FPS despite equal page flips. The longest unchanged view across the six routes stayed at 167 ms.

The [queue checks](results/queue-checks.csv) observed 1,308 complete uploads in 12 routes. Of 753 deferred pages, 18 waited one extra refresh, up from 16 of 733. None waited longer. All observed page switches took place on scanlines 146–151 in VBlank.

## Where the time went

At the end of a ray, the renderer resolves the wall material, draws any exposed ceiling and floor, and fills the opening left between them. A complete 28-band column under a solid ceiling can reuse an existing result. Partial openings need their own output so nearer geometry stays intact.

[Baseline probes](results/wall-costs.csv) counted 11,535 completed wall and door encounters during the six moving routes. Of the 20.67 million T-cycles spent here, 7.41 million went to adjacent ceilings and floors, 2.41 million to wall orientation, and 2.80 million to plain and striped wall paint. Timings include interrupts. The [probe](cost100.py) checks each run against uninstrumented gameplay and counts only complete columns.

| Measurement | v99 | v100 |
|---|---:|---:|
| [Whole-column hits](results/wall-cache.csv) in motion | 3,140 of 6,853 | 3,748 of 6,875 |
| Hit rate among eligible columns | 45.82% | 54.52% |
| Conflicts with slots pinned this frame | 927 | 387 |
| Mean cycles per moving wall or door | 1,791.74 | 1,602.85 |
| [Wall stage](results/stages.csv), cycles per fixed grid draw | 32,786 | 29,728 |
| Full rasterizer, cycles per fixed grid draw | 141,444 | 138,365 |
| [Grid through tile writing](results/profile.csv), cycles per fixed draw | 229,522 | 226,504 |

Moving runs can finish different numbers of columns. The fixed test uses 246 redraws of 123 views with equal work counts. Less CPU time does not guarantee an earlier display refresh. Across six moving routes the [average grid cost](results/frames.csv) fell by 3,734 cycles per interval while the average wait increased by 1,656.

### Fewer conflicts without a bigger cache

The old index added three times the material byte to depth, modulo 64. Common materials could land in the same slot at the same depth. For example, both 0x14 and 0x54 added 60. The [new index](walls100.asm) swaps the material byte's nibbles and uses a 21-byte ROM table to add 27 times that value, modulo 64. Those two materials now add 27 and 7. The cache still uses 64 slots. Every hit still checks material, depth, sector and eye height. A conflict with a slot in use this frame still paints into the private canvas.

The [placement experiment](packing100.py) replays requests to estimate collisions. It compared the original mapping, the new arithmetic rule and two sets of offsets tuned to recorded routes. On 6,865 requests from 18 additional headings the [estimates](results/packing.csv) were 3,476, 3,950, 3,867 and 3,856 hits respectively. The arithmetic rule generalized best. The simulation models pinning and replacement. It cannot reproduce every invalidation or change in gameplay timing. The table above uses actual cartridge hits.

### Project the adjacent surfaces together

The [projection code](planes100.asm) reads the two sector heights using the same index, keeps the wall material in a register and saves registers only when a visible surface needs drawing. It preserves the original clipping and height rounding. A floor ramp copies just the visible suffix of an unrolled sequence of up to 16 writes. The door path retains its own projection logic.

The [isolated builds](results/speed.csv) averaged 20.440 FPS for the cache change, 20.407 for surface projection and 20.573 for both. Each matched the 123 grid views. The [trial log](results/trials.csv) includes placement, partial openings, wall paint, publishing, upper and lower plane projection, alternative branches and unrolled copies. In that log, brush means the wall paint and trim trial, deck means the floor ramp and pub means column output. The bulk solid fill averaged 20.440 FPS and was dropped.

The [candidate tests](results/candidates.csv) check the computer fight and actor frames alongside FPS. The provisional 20.639 FPS build changed 438 pixels on a computer-room enemy. Its first input arrived one simulation tick later, the ammo change appeared at 201 ms instead of 184 ms, and the fight ended at 91 HP instead of 28. Removing the trim rewrite restored the expected timing and image. The selected build keeps v99 wall paint and publication, including trim. It uses the revised opening test, the swapped material rule, full adjacent plane projection and unrolled floor ramp. [Additional angles](results/pilot-angles.csv) and ROM hashes identify the development runs.

## Verification

- All [18,385 controlled wall cases](results/wall-checks.csv) matched. These include closed and crossed openings, both axes, sky exclusions, depth thresholds, camera phase, poisoned buffers, stale tags, reuse and pinned collisions.
- The [raw comparison](results/raw-bands.csv) matched 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples in 2,092 draws. The [ray checks](results/records.csv) passed on 25,760 fixed rays. The [moving clip check](results/crossings.csv) covered 9,820 ledge records across 11,587 columns.
- All [394 fixed images](results/pixel-parity.csv) matched v99 pixel for pixel. Against the [PC reference](results/accuracy.csv), the 123 forced grid views still score 38.0797% within two RGB555 steps per channel and 2.4996% exact at 4 × 4 downsampling. All [1,734 replay maps](results/holdout-summary.csv) were unchanged. The primary cache handled 20 and the grid handled 1,714. This coverage applies to the recorded replay.
- At [5,169 simulation ticks](results/input-checks.csv) across 30 starts, identical commands produced identical movement, health, ammo, object and projectile state. Refresh-driven runs also ended at matching HP for all 30 starts. The standard fight fired 13 shots with the first ammo change at 184 ms on both builds.
- [All nine missions](results/check-missions.csv) fired five shots each without input overflow. Checks covered [785 display maps](results/check-display.csv), [2,778,510 guarded bytes](results/check-wram.csv) and [321 live redraws](results/live.csv). ModRetro validated the 8 MiB MBC5 header and ran movement and shooting to emulator frame 808.

## Remaining cost

The [tile writer](results/profile.csv) averages 40,098 cycles per fixed grid draw, more than any individual raster stage. In the [fight](results/frames.csv), object rendering alone takes about 70,400 cycles per interval. The next useful test is to separate unchanged sprite work, clipping and tile uploads during sustained firing. The stairs still spend about 177,600 cycles in grid rendering per interval.

## Reproduce

Follow the [v99 prerequisites](../crossings/README.md#reproduce). From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/walls/run.sh all
```

The [runner](run.sh) supports separate build, costs, packing, wallcheck, components, headings, compare, report and video steps. The [linker](build100.py) checks the previous ROM's SHA-256 and the [benchmark](bench100.py) verifies that changes stay within bank 115 and the cartridge checksum. The pilot logs describe intermediate builds. Current builds and media stay local in `Cartridge/build/shared-v90/walls/`. Open `pc-before-after.png` for the PC comparison, `motion.mp4` for four timed routes and `controls.mp4` for continuous play.
