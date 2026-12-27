# Faster shoreline rendering on Game Boy Color

The [v108 cartridge](results/builds.csv) completed **90 frames on the green walkway**, up from 86 over 300 LCD refreshes. That raises the slower grid route from 17.12 to **17.92 FPS**. The recording shows four extra visible changes. Queued pages missed one refresh on this route, down from eight. The faster primary walkway still runs at 30.46 FPS.

## Gameplay

[Timing](results/timing.csv) counts completed background page flips per emulated second with both cache layers enabled. Each mean weights six routes equally. The game uses the primary cache at matching camera positions and the secondary grid elsewhere on these routes.

| Route | [v107](../endpoints/README.md) FPS | v108 FPS |
|---|---:|---:|
| Grid walkway | 17.122 | 17.918 |
| Grid combat | 19.909 | 19.909 |
| Grid stairs | 19.113 | 19.113 |
| Grid mean | 22.763 | 22.962 |
| Primary combat | 26.877 | 27.076 |
| Primary mean | 31.457 | 31.490 |
| [Continuous play](results/continuous.csv) | 24.997 | 24.997 |

* The [motion recording](results/visible-motion.csv) compares consecutive LCD images. The walkway went from 85 to 89 changes in 299 intervals, or 16.98 to 17.78 visible updates per second. The longest hold stayed at 84 ms. The curved route gained one visible update. The fight, stairs and straight approach held steady. [Continuous play](results/visible-controls.csv) gained one visible change with the same 339 completed pages over 810 refreshes.
* Across the [12 standard routes](results/queue-checks.csv), completed frames held or improved on every route. Missed refreshes fell from 22 to 15. The grid climb added one miss. No queued page missed two consecutive refreshes.
* On [seven starting angles per room](results/headings.csv), the walkway averaged 16.92 then 17.61 FPS. Eleven of the 21 tests gained frames, seven tied and three lost frames. Stair heading 129 lost one completed frame with unchanged LCD updates. Combat headings 216 and 224 lost two and one frames respectively. Ending health matched at every angle.

## Why the walkway cost more

[Replaying the same 638 input panels](trace108.py) isolates the native pass from simulation and interrupts. All 6,118 shoreline cells came from the 86 walkway panels. The old code looked up 1,632 full neighborhoods. The new version needed [1,012 lookups](results/shore-trace.csv), a 38% reduction. It completed those panels in 26,048 cycles each on average, down from 35,129. Plain panels in the fight and climb cost 68 and 19 more cycles on average.

The [row code](shore108.asm) starts at the first marked tile. It keeps a pointer to the previous row's edge history while traversing consecutive wet or dry tiles. A dry interior produces the same result for all four vertical inputs. A wet interior still checks the row below. At transitions the original lookup receives the unmodified west and center values. The run stops when a clipped neighbor falls outside the marked area. The [linker](build108.py) checks the table entries and verifies that a floor sample address can cross a page only in row padding.

The [tile writer](writer108.asm) checks lower floor and shoreline tags early. Walls interrupted by sky or another material can enter the consecutive strip writer at rows 1 and 3 as well as row 0. No map coordinates, room checks, new texture data or extra cartridge banks are involved.

| [Grid walkway cycles per completed frame interval](results/frames.csv) | v107 | v108 | Reduction |
|---|---:|---:|---:|
| Surface details including sky and shoreline | 40,009 | 29,705 | 25.75% |
| Tile writing | 56,463 | 52,990 | 6.15% |
| Both stages | 96,472 | 82,695 | 14.28% |
| Total including display waits | 487,432 | 465,570 | 4.49% |

The writer saved 2.24% across the six moving routes. The separate [246 stationary draws](results/profile.csv) showed a cost increase of 3.42% for writing and 0.47% for the complete draw. This tradeoff favors motion. The fixed-pose geometry itself changed by less than 0.05%.

## Selection and experiments

[All eight combinations](results/factorial.csv) were measured under the old and new schedules. The flags are s for sky, e for the row loop and w for the tile writer.

| Configuration | Grid mean FPS | Walkway FPS | Missed refreshes on walkway |
|---|---:|---:|---:|
| v107 | 22.763 | 17.122 | 8 |
| Timing alone | 22.763 | 17.122 | 11 |
| Sky alone | 22.763 | 17.122 | 8 |
| Rows alone | 22.829 | 17.321 | 3 |
| Writer alone | 22.664 | 16.923 | 4 |
| All three under v107 timing | 22.863 | 17.918 | 1 |
| All three under v108 timing | 22.962 | 17.918 | 1 |

The old schedule with all three changes lost one combat and one stair frame. The [timing sweep](trials108.py) checked [64 budgets](results/pacing.csv), [42 combinations of display windows](results/windows.csv) and [24 finalists](results/shortlist.csv) on all 12 routes. A separate [120-case screen](results/screen.csv) stopped early on a dropped combat or stair frame. Empty cells are untested. These tables include repeated controls. The selected upload threshold changed from line 100 to 98, the extra command threshold from 64 to 74 and the poll start from 114 to 112. Camera preparation still uses line 104.

Three exploratory logs preserve the earlier tests. The runner reproduces the selected code, individual builds and timing sweeps. The discarded assembly drafts are summarized here.

* [Surface trials](results/surface-pilots.csv) measured two passes. The first called a helper for each sky hit and handled plain floor one cell at a time. It reached 17.52 FPS with the first writer. The second used four inline sky checks, a loop for plain spans and the extended wall stream. It reached 17.92.
* [Writer trials](results/writer-pilots.csv) tested deck fall-through with early high tags (t), early sky ramps (u), wall fall-through from row 4 (a), removing the direct floor tag test (d), reusing carry (g), and high tags after walls (m). Q and P limited early dispatch to rows 11 and 12 onward. B tested joins before walls. F gives the wall stream entry rows. The selected atuF13 took 46,794 cycles on average in isolation, the lowest of the trials.
* [Join trials](results/dispatch-pilots.csv) tested 36 combinations. A branched on tags at least 142 then checked equality. B tested equality first and reused carry. D tested equality then compared 144 separately. T restricted the extra wall entry to row 1 and N added row 2. The best grid mean was 22.929 FPS. These missed counts cover the six grid routes only.

## Verification

* The [independent model](stress108.py) and both cartridges matched across [3,072 cases](results/shore-stress.csv) and 3,244,032 bytes per image. Each phase and WRAM page exercised every neighborhood key on both sides of the flip boundary, plus contradictory padding and skipped rows. The existing [1,536 relief checks](results/shore-check.csv) and [4,483 writer panels](results/writer-check.csv) also matched.
* [2,092 geometry draws](results/raw-bands.csv) matched across 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples. All [394 matched images](results/pixel-parity.csv) were pixel-identical to v107.
* [PC agreement](results/accuracy.csv) stayed at 38.0797% within two RGB555 steps per channel and 2.4996% exact across 123 grid poses against the 4 × 4 downsample. The primary cache scored 36.2266% within tolerance. All [1,734 sampled draws](results/holdout-summary.csv) hit a cache. Coverage applies to this replay.
* [Thirty input comparisons](results/input-checks.csv) matched 5,191 simulation ticks. Across [12 start delays](results/start-delay.csv), the ammo counter changed one refresh sooner twice. Turn timing, health and shot counts matched. All [nine missions](results/check-missions.csv) fired five shots each without overflow.
* The 8 MiB MBC5 image differs from v107 in 1,477 bytes. ModRetro inspected the linked image and PyBoy 2.7.0 exercised forward movement, reversing, firing, turning, the map and returning to play. Physical cartridge timing remains unverified.

## Next bottleneck

Grid geometry still costs 151,860 cycles per walkway interval and 164,396 on the stairs. The [simulation trace](results/simulation.csv) also shows 132 projectile calls over 174 ticks on the walkway, averaging 18,461 cycles per call. A useful next experiment is to measure how many map segments those calls revisit, then compare any early rejection against the original collision position, hit actor and damage tick.

## Reproduce

Follow the [previous build prerequisites](../endpoints/README.md#reproduce) and run from the repository root.

```sh
Cartridge/experiments/tile-lab/relay/shore/run.sh all
```

Use `build` for the six native variants. The [runner](run.sh) also supports `trace`, `stress`, `trials`, `verify`, `queuecheck`, `compare` and `video`. Open `Cartridge/build/shared-v90/shore/both.gbc` and press **Start** for Shared Tiles. The same directory holds `motion.mp4`, `controls.mp4` and `pc-before-after.png`. The separate GB Studio browser export is unchanged.
