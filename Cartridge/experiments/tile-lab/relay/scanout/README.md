# Using the display wait during movement and combat

The [v114 native cartridge](results/builds.csv) delivered **26.69 FPS** during continuous gameplay, up from 26.03 in [v113](../jambs/README.md). Combat improved most. The primary fight rose from 27.28 to 29.07 FPS. The grid fight rose from 20.31 to 21.10. The scheduler also fixed a reproducible screen switch during visible scanout on the green walkway.

## Where the time went

The [frame trace](results/frames.csv) measures CPU clocks between successive background switches with simulation, actors, weapons and sound enabled. Across the twelve standard routes, equally weighted, the average display wait fell **22.5%**, from 31,010 to 24,025 T-cycles per interval. The primary firing test spent 31,250 cycles waiting, down from 50,518. Primary combat spent 36,119, down from 52,915. Turning alone spent 1,271 more cycles waiting and held its frame rate.

| [Gameplay route](results/timing.csv) | v113 FPS | v114 FPS |
|---|---:|---:|
| Primary turn | 35.040 | 35.040 |
| Primary fire | 34.045 | 34.642 |
| Primary fight | 27.276 | 29.067 |
| Primary walk | 33.049 | 33.447 |
| Primary walkway | 31.456 | 32.253 |
| Primary stairs | 33.049 | 33.846 |
| **Primary mean** | **32.319** | **33.049** |
| Grid straight | 31.656 | 31.855 |
| Grid curve | 27.276 | 27.674 |
| Grid reverse | 31.058 | 31.656 |
| Grid fight | 20.307 | 21.104 |
| Grid walkway | 18.715 | 18.914 |
| Grid stairs | 19.511 | 19.909 |
| **Grid mean** | **24.754** | **25.185** |
| **[Continuous play](results/continuous.csv)** | **26.029** | **26.693** |

Each route runs for 300 LCD refreshes except the walk and the two climbs, which use 150 each. Both caches are enabled. The continuous run starts at boot and uses the [same controls](results/controls.csv) for 810 measured refreshes. It completed 362 background switches, up from 353. Counting [visible changes](results/visible-controls.csv) of at least 1% of the 160 × 112 view gave 364 versus 354. In the [five recorded routes](results/visible-motion.csv), the grid fight gained five visible updates and the climb held at 48. No longest hold increased in those five recordings.

## What changed

* **Late frames.** The [scheduler](scanout114.asm) queues eligible frames that have already missed the last safe transfer start. It can process commands and prepare the opposite buffer while waiting for the next blank. The uncached redraw path still uses its original zero/nonzero test.
* **Firing.** The two-tick guard used to wait on every short weapon delay. A pistol or shotgun already in a nonzero attack pose must return through the initial pose before firing again. Those recovery frames can overlap the next command. The guard remains for pose zero and the other weapons. The scheduler admitted 122 recovery frames across the twelve routes.
* **Monster updates.** Before a sight test or chase, a pending upload can run during lines 100–143. The new code restores the target bank and address before the original call. The [call trace](results/actor-calls.csv) verified stack arguments, stack pointer, WRAM bank and banked destinations for 214 operations, including 26 interruptions. The search branch did not run in these routes. It shares the sight helper with the attack branch.
* **Display safety.** In [two reproductions](results/late-trace.csv) the line counter still read 147 at the last check. Both uploads started on 148 and a timer interrupt on 149 delayed the screen switch until line 0, LCD mode 3. One occurred in an experimental schedule. The other occurred in the released v113 ROM at walkway yaw offset +6, frame 491. Blocking line-147 starts alone [fixed both](results/boundary.csv). The selected build also queues eligible pages from line 147 onward. The line-144 through line-146 tile limits remain unchanged.

The [linker](build114.py) uses space after the v98 projectile jump and the v109 actor stride table. The selected schedule uses 112 for initial queue admission, 88 for extra commands, 110 for the simulation poll, 104 for the camera limit, 100 for actor checks and 115 for the general pending-frame poll. The earlier general poll also applies while waiting for input. The two cartridges differ in 89 bytes including checksum changes. The cache data and 8 MiB MBC5 size are unchanged.

## Choosing the schedule

The [initial trials](results/trials.csv), [actor checkpoints](results/checkpoints.csv), [poll timing](results/polls.csv) and [refinement](results/refine.csv) cover 269 runs across 264 distinct ROM hashes. Each run includes the standard routes, queue checks and the continuous controller sequence. The initial table uses w for late queueing, r for recovery and g for the stricter transfer guard. Later trials add s for sight checks and c for chase checks.

| Schedule | Continuous frames | Primary FPS | Grid FPS | Queued frames missing a blank |
|---|---:|---:|---:|---:|
| v113 | 353 | 32.319 | 24.754 | 30 |
| Late queueing alone | 356 | 32.618 | 24.787 | 41 |
| Recovery alone | 359 | 32.518 | 24.854 | 30 |
| Both with the stricter guard | 360 | 32.950 | 24.854 | 45 |
| Peak finalist | 364 | 33.116 | 25.185 | 16 |
| **Selected early poll** | **362** | **33.049** | **25.185** | **12** |

The [queue probe](results/queue-checks.csv) counted 1,170 queued pages. At the end of the walk one page was still pending. All 1,169 completed uploads matched their snapshots, including the map, attributes, hardware sprites, tile data and object positions. The raw LCD counter wrapped 76 times. Of those, 64 pages entered after the transfer cutoff and targeted the next blank. Twelve missed the first available blank and none missed two. The independent [whole-page check](results/slack.csv) counts all pages ready during visible scanout. Those misses fell from 33 to 16. All 1,536 standard screen switches fell on lines 146–150.

The [additional angle tests](results/angles.csv) applied six yaw offsets to each standard route. All 8,836 switches in the selected build occurred during blanking. It missed 91 queued display windows across those 72 tests, compared with 117 for the peak finalist. That margin was worth two frames in the continuous run.

The [v113 walkway failure](results/angles-failed.csv) leaves 71 paired results. Their average rose from 26.471 to 27.009 FPS. Of those pairs, 58 improved, 12 tied and one grid climb at +9 slowed from 21.502 to 21.104 FPS. The longest hold grew from 134 to 167 ms on the primary climb at −9 and from 84 to 100 ms on the grid climb at −6. The regular [21-heading sweep](results/headings.csv) gained frames in 17 cases and tied in four. Its grid climb at +4 had a longer hold, from 84 to 100 ms.

## Verification

* [14,652 isolated decisions per ROM](results/decisions.csv) checked the linked branches with injected scanline values, all six weapon types and cached and uncached redraw rules. This fixture supplies no FPS measurements.
* [394 matched screenshots](results/pixel-parity.csv) had zero changed pixels. All [1,402 comparable moving backgrounds](results/overlap-checks.csv) matched, including 294 interrupted by presentation. The other 136 moving draws had no matching baseline state. The [geometry trace](results/raw-bands.csv) covered 2,092 draws and 1,171,520 bands.
* The [4 × 4 PC reference](results/accuracy.csv) stayed at 38.0797% grid agreement within two RGB555 levels per channel and 2.4996% exact. Primary agreement stayed at 36.2266%. All [1,734 replay draws](results/holdout-summary.csv) used a cache. These are sampled views.
* [5,196 replayed simulation ticks](results/input-checks.csv) matched. Across [12 firing start delays](results/start-delay.csv), shot count, health, first input and turn timing stayed equal. Four first ammo changes arrived one refresh earlier. All [nine missions](results/check-missions.csv) fired five shots each with no input overflow.
* ModRetro validated the native cartridge header. A separate PyBoy 2.7 session checked forward and backward movement, both turns, firing, the ammo counter and map return. The map transition briefly showed a white screen. No physical cartridge was tested. The separate GB Studio browser export is unchanged.

## Remaining cost

The grid still uses about 161,000 T-cycles per stair interval and 149,000 on the walkway. Waiting now takes about 22,000 on each. The [walkway simulation](results/simulation.csv) and [grid projection](results/frames.csv) remain the largest opportunities on these sub-20 FPS routes.

## Reproduce

Follow the [v113 prerequisites](../jambs/README.md#reproduce). From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/scanout/run.sh all
```

Use `build` alone to link the ROMs. Set `PYTHON` to the interpreter with PyBoy and the benchmark dependencies. The [runner](run.sh) exposes `trials`, `checkpoints`, `polls`, `refine`, `angles`, `actorcalls`, `decisions`, `boundary`, `queuecheck`, `compare` and `video` separately. Run `compare` before `video`. FFmpeg is required for videos.

Open `Cartridge/build/shared-v90/scanout/both.gbc` and press **Start** for Shared Tiles. The same folder contains `motion.mp4`, `controls.mp4` and `pc-before-after.png`.
