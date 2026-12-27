# Projectile and monster updates on Game Boy Color

The [v109 cartridge](results/builds.csv) spends **35.4% fewer cycles per projectile update** in the walkway test. Over 300 LCD refreshes the primary cache completed three more frames on the walkway, the secondary grid completed one more and primary combat lost one. The continuous run stayed at 339 frames over 810 refreshes.

## Gameplay

[Timing](results/timing.csv) counts completed background page flips per emulated second with both caches enabled. The two sets of six routes exercise different camera positions. Primary routes can use precomputed backgrounds. Grid routes generally need to project the cached geometry. Each mean weights its six routes equally.

| Route | [v108](../shore/README.md) FPS | v109 FPS |
|---|---:|---:|
| Primary walkway | 30.461 | 31.058 |
| Primary combat | 27.076 | 26.877 |
| Primary mean | 31.490 | 31.556 |
| Grid walkway | 17.918 | 18.117 |
| Grid combat | 19.909 | 19.909 |
| Grid stairs | 19.113 | 19.113 |
| Grid straight approach | 27.674 | 27.873 |
| Grid mean | 22.962 | 23.028 |
| [Continuous play](results/continuous.csv) | 24.997 | 24.997 |

The [motion recording](results/visible-motion.csv) counts changes between consecutive LCD images, including overlays. The grid walkway went from 89 to 91 changes in 299 intervals. Its longest hold was still 84 ms. The approach gained one change. The curve, stairs, grid fight and [continuous recording](results/visible-controls.csv) held steady.

The [starting angle test](results/headings.csv) measured seven headings in each of three rooms. All seven walkway runs gained frames, averaging 17.61 then 18.09 FPS. Across all 21 runs, 12 gained frames, five tied and four lost frames. The climb lost one each at headings 127, 130 and 132 and the fight lost one at 219. Ending health matched at every heading.

## Where the time went

The [simulation profile](results/simulation.csv) measured 132 calls averaging 18,461 cycles before and 133 averaging 11,923 after. The grid walkway advanced 174 and 175 game ticks respectively. Each call updates the live projectiles for that tick. The [breakdown](results/projectile-trace.csv) starts and stops inside bank 242 and excludes the bank call overhead and initial launches. The different frame schedules also shift interrupt timing.

| Mean cycles per projectile update | v108 | v109 |
|---|---:|---:|
| Gather nearby bodies | 1,144 | 884 |
| Scan projectile slots | 1,683 | 781 |
| Motion and step control | 3,204 | 1,751 |
| Contact search and impact handling | 7,211 | 4,080 |
| Whole routine inside bank 242 | 18,347 | 11,809 |

The first trace found a potential target in only 32 of 309 searches. The [projectile code](shot109.asm) now rejects distant targets before preparing a hit. It compares X before reading Y, keeps the horizontal bound in registers between candidates and preserves the original search order and signed edge cases. Fractional movement carries directly into the whole coordinates. Both half-steps, odd vertical velocities, sector lookups and height tests remain in effect.

The slot scan visits all 16 IDs in order across both memory regions. It moves survivors only when an expired effect leaves a hole. The final scan still catches new effects created during damage. A direct two-byte copy handles cached body pointers. Stale indices still use the full search.

The [monster scheduler](ai109.asm) uses a table for the existing update intervals and directly transfers three bytes of state per actor. It retains the full iteration path, queue and allocation checks. On the grid fight the AI portion fell from 9,347 to 7,934 cycles per game tick. No room-specific logic or additional ROM banks were needed.

## Display timing and experiments

| [Grid walkway cycles per frame interval](results/frames.csv) | v108 | v109 |
|---|---:|---:|
| Simulation | 81,470 | 67,907 |
| Grid geometry | 151,860 | 151,999 |
| Waiting for the display | 27,434 | 34,166 |
| Full interval | 465,570 | 458,797 |

Simulation saved 13,563 cycles per interval. Waiting for the display took 6,732 more, absorbing about half the savings. Across the 12 standard routes, the [queue trace](results/queue-checks.csv) counted 1,433 then 1,437 displayed pages. Missed refreshes rose from 15 to 17, including one to three on the grid walkway. No queued page missed two consecutive refreshes. All page flips stayed within vertical blank.

| [Combinations](results/factorial.csv) | Primary mean FPS | Grid mean FPS | Grid fight FPS | Grid walkway FPS |
|---|---:|---:|---:|---:|
| v108 | 31.490 | 22.962 | 19.909 | 17.918 |
| Timing alone | 31.457 | 22.863 | 19.710 | 17.918 |
| Projectile changes alone | 31.523 | 22.962 | 19.909 | 17.918 |
| Monster changes alone | 31.390 | 22.962 | 19.710 | 17.918 |
| Both under v108 timing | 31.556 | 22.995 | 19.710 | 18.117 |
| Both under v109 timing | 31.556 | 23.028 | 19.909 | 18.117 |

The [linker](build109.py) selects mnclbkst. The projectile flags cover motion (m), nearby bodies (n), contact (c), slot list (l), batch processing (b) and cached pointer copies (k). The monster flags cover scheduling (s) and state (t). The optional extra display poll after projectiles (x) stayed out. The only timing change moves the cutoff for accepting an extra command from scanline 74 to 64. This recovered a frame in the slower grid fight and cost one in primary combat.

* The [early pilot](results/pilot.csv) tested 64 combinations and 90 timing settings with a two-slot loop before the full scan, batch and copy changes. The underscore marks the unchanged build. The pilot records a discarded version of the code.
* The [trial runner](trials109.py) measures [14 individual and combined trials](results/individual.csv), [154 timing budgets](results/screen.csv), [130 display windows](results/windows.csv), [five finalists](results/finalists.csv), [33 nearby settings](results/fine.csv) and the eight combinations above. These tables include repeated controls. The 18.316 FPS walkway result with thresholds 105 and 82 dropped grid combat to 19.511 and stairs to 18.715 FPS.
* A separate projection experiment unrolled the first three band writes and continued two at a time. It raised grid walkway geometry from 151,860 to 151,876 cycles. Walkway speed fell to 17.719 FPS and the curve to 25.086 FPS. The draft was discarded.

## Verification

* [Projectile tests](results/shot-checks.csv) compared 113 live calls with the same input sequence, including three launches. Both builds hit the player on ticks 86 and 116 and left 91 then 82 health. They also matched on 1,336 isolated cases and 240 slot batches. Additional tests covered [112 setups and 2,304 heights](results/flight-checks.csv) and [all 97 cached pointer counts](results/body-copy.csv) from zero to 96.
* [Monster tests](results/ai-checks.csv) compared 3,444 scheduling cases, 128 state reads and 128 writes. [Thirty input comparisons](results/input-checks.csv) matched over 5,191 game ticks. [Twelve start delays](results/start-delay.csv) gave the same turn and ammunition timing. [All nine missions](results/check-missions.csv) completed five shots each without queue overflow.
* The [geometry checks](results/raw-bands.csv) matched 2,092 draws, 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples. All [394 synchronized views](results/pixel-parity.csv) were pixel-identical to v108. The [replay](results/holdout-summary.csv) covered 1,734 draws with 20 primary and 1,714 grid hits. Coverage applies to this sample.
* [PC agreement](results/accuracy.csv) against 123 downsampled 4 × 4 reference views stayed at 38.0797% within two RGB555 steps per channel on the forced grid, with 2.4996% exact. The primary cache scored 36.2266% within tolerance. This change preserves the visual differences from the PC game.
* The 8 MiB MBC5 image differs from v108 in 1,227 bytes. The ModRetro cartridge inspection and PyBoy 2.7.0 checks covered boot, forward and reverse, firing, turning, opening the map and resuming. Physical hardware timing remains unverified.

## Next bottleneck

Grid geometry takes 152,000 cycles per interval on the walkway and 164,411 on the stairs. The next useful test is to isolate projection setup and reuse across neighboring columns, measuring the whole interval through the display deadline. A faster inner loop alone can still leave the next frame waiting for the same refresh.

## Reproduce

Follow the [v108 prerequisites](../shore/README.md#reproduce) and run from the repository root.

```sh
Cartridge/experiments/tile-lab/relay/flight/run.sh all
```

Use `build` to link the eight cartridges, then `stress`, `ai`, `trace`, `simulation`, `trials`, `verify`, `compare` or `video` for individual tests. The [runner](run.sh) accepts a Python executable through `PYTHON` and uses FFmpeg for video. Open `Cartridge/build/shared-v90/flight/both.gbc` and press **Start** for Shared Tiles. The same directory holds `motion.mp4`, `controls.mp4` and `pc-before-after.png`. This is the native experiment. The separate GB Studio browser export is unchanged.
