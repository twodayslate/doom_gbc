# Faster dynamic projection on the Game Boy Color

The [v125 cartridge](results/builds.csv) reduced the mean cost of a two-pass Hangar projection from 260,343 to 255,475 CPU cycles. That saves **1.87%**, about 0.58 ms at double speed. Projection ran faster on 244 of 246 matched draws. The six fallback-heavy routes improved from **15.66 to 15.76 FPS**. The same 810-refresh input sequence still produced 296 displayed background flips, or 21.83 FPS. All measurements use the emulator.

## What the profile showed

The two half-columns usually cross the same sectors. They rarely agree on the projected distances and texture positions. Of [4,920 pairs](results/pairs.csv), 4,202 had equal sector sequences, including any shutter ID, and only 14 matched in every ray byte. A shared path is insufficient to substitute a completed ray. Both samples remain active. Moving doors retain the existing single-pass path.

[Cycle measurements](results/profile.csv) use two forced geometry draws at each of 123 cameras, including 9,840 rays. The timed interval starts at bank 115 address 4098 and ends at 4503 on each pass. A probe charges elapsed cycles to the most recent stage, including any intervening interrupts. The independent [output check](results/check-bands.csv) measures the same interval with only entry and exit hooks.

| Stage | v124 cycles per draw | v125 cycles per draw |
|---|---:|---:|
| Pass setup | 1,489 | 1,231 |
| Column setup | 8,410 | 7,797 |
| Ray lookup and projection | 61,213 | 59,924 |
| Ray initialization | 4,113 | 3,999 |
| Sector crossings | 28,063 | 27,926 |
| Ceiling changes | 36,243 | 35,444 |
| Floor changes | 46,358 | 45,966 |
| Final wall | 52,632 | 51,453 |
| Depth and material output | 21,822 | 21,736 |
| **Full projection** | **260,343** | **255,475** |

* [Ray lookup](ray125.asm) reads the displacement page, bank group and active sample table directly from the working copy of the projector in WRAM. [The builder](ray125.py) emits three short routines to load the 20 heading offsets for a pass. The separate [ray comparison](results/check-ray.csv) includes that upload in bank 20 and checks 32,238 crossings. This measurement overlaps the profile.
* [Sector crossings](cross125.asm) keep both sector IDs in registers when a rising ceiling adds no pixels. A moving door still checks both ceiling faces. The previous code reloaded the sector pair after every change.
* [Final walls](end125.asm) test the far distance thresholds first, skip the whole-wall cache probe when the upper edge is already clipped, and retain the clipped span across the height lookup.
* [Column setup](setup125.py) replaces a retired fixed angle with a direct index into the active offsets. The height lookup uses the low bit of the selected page to choose the proper row. [Strip initialization](setup125.asm) clears the same eleven entries in groups of three with two remaining.

The largest individual stage is still the ray calculation. Floor and ceiling changes together cost another 81,409 cycles per draw. These stages still depend on the live camera, clipping and current door positions.

## Cartridge trials

[All six variants](results/variants.csv) were built separately and rebuilt to the same hashes. Timing runs use normal cache selection, sound, controls and actors. The extra projection probes above are absent from FPS runs. Background FPS counts completed flips. LCD FPS counts changes visible in sampled gameplay. Each of the six fallback-heavy routes has equal weight.

| Variant | Fallback FPS | Fallback LCD FPS | Continuous FPS | Door approaches with actors |
|---|---:|---:|---:|---:|
| [v124](../bake124/README.md) | 15.662 | 15.562 | 21.826 | 16.186 |
| Rays | 15.728 | 15.629 | 21.900 | 16.021 |
| Crossings | 15.728 | 15.596 | 21.826 | 16.171 |
| Final walls | 15.695 | 15.562 | 21.900 | 16.058 |
| Setup | 15.728 | 15.662 | 21.900 | 16.214 |
| Rays, crossings and final walls | 15.761 | 15.695 | 21.826 | 16.193 |
| **v125 with all four** | **15.761** | **15.662** | **21.826** | **16.160** |

The three-part version had a small advantage on visible fallback updates and [stationary door approaches](results/variant-approaches.csv). The four-part version also reduced setup work and improved one of the [walks through a door](results/variant-walk.csv) from 15.43 to 15.93 FPS without lowering the rate on the other seven. It is the default for this experiment. Short runs can gain or lose a frame as the handoff crosses an LCD refresh boundary.

| [Gameplay test](results/timing.csv) | v124 FPS | v125 FPS |
|---|---:|---:|
| Six primary routes | 33.282 | 33.282 |
| Turn | 20.905 | 20.905 |
| Curved walk | 17.321 | 17.520 |
| Reverse | 20.108 | 20.108 |
| Combat | 12.742 | 12.941 |
| Green walkway | 11.348 | 11.547 |
| Stairs | 11.547 | 11.547 |
| [Eight walks through doors](results/walk.csv) | 13.874 | 13.998 |
| [Continuous play](results/continuous.csv) | 21.826 | 21.826 |

The [21-heading replay](results/headings.csv) varies the initial heading by −4, −2, −1, 0, 1, 2 and 4 units on a 256-unit circle. Across combat, the walkway and stairs, the visible average rose from 11.794 to 11.898 FPS. Ten headings improved and eleven tied. The +4 combat angle dropped from 13.140 to 12.941 background flips per second with no loss of visible changes. The [10 FPS test](results/budget.csv) applies to averages. The slowest door walk stayed at 10.452 FPS and the stair route still held one image for 201 ms.

## Correctness and reproduction

The [PC comparison](results/accuracy.csv) is unchanged. On 123 backgrounds at 160 × 112 against the 4 × 4 averaged reference, the fallback scored 47.23% close and 7.86% exact. The primary path scored 53.68% close and 9.60% exact. Close allows two RGB555 steps per channel.

* All 246 [matched backgrounds](results/matched-static.csv), 246 [actor and HUD images](results/hud.csv) and 125 [shared door heights](results/matched-lifts.csv) matched v124 pixel for pixel.
* [14,820 height transitions](results/check-transitions.csv) and [18,385 synthetic wall cases](results/check-wall.csv) preserved the prior output. All [360 door passes](results/check-phases.csv) used the correct heading and selector.
* The [coverage audit](results/check-coverage.csv) checked all 825,344 stored paths. [The primary and geometry caches](results/coverage.csv) handled every request during the test routes. Missions 2–9 retain the [live renderer](results/check-missions.csv).
* Only banks 20 and 115 and the global checksum changed. ModRetro validated the 8 MiB MBC5 header and ran the cartridge through movement, firing and a map round trip. The separate GB Studio browser export is unchanged. Physical hardware remains untested.

Use the [project build setup](../../../../../README.md#build-from-source), RGBDS, Python with NumPy, Pillow and PyBoy, and the local comparison inputs. From the repository root, with PYTHON set to the emulator environment when needed, run

```sh
Cartridge/experiments/tile-lab/relay/project125/run.sh all
```

The individual stages are `build`, `check`, `before`, `after`, `report`, `profile`, `headings`, `door-trials` and `variants`. Use `force-before` for new v124 captures or `build project125` for only the combined ROM. The local directory `Cartridge/build/shared-v90/project125/` holds the ROM, measurements and comparison sheets. Game data and captures remain local.
