# Hangar projection and frame pacing

The [v126 cartridge](results/builds.csv) uses **1.96% fewer projection cycles** than v125, averaging 250,470 cycles for the two passes over a view. Of 246 draws, [234 were faster and 12 were slower](results/check-bands.csv). This saves about 0.60 ms per draw at double speed. The six routes that rely on dynamic geometry went from **15.76 to 15.83 FPS**. Continuous play held at **21.83 FPS**.

This is an optimization to the first level's fallback renderer. The primary cache, art, field of view, resolution, controls and other eight missions are unchanged. The 8 MiB MBC5 build modifies banks 20 and 115 plus the global checksum. The GB Studio browser export remains separate.

## What changed

* [Sky](sky126.py). Neighboring sectors can share a continuous skyline despite different ceiling heights. Once the materials match, the renderer clips against the current opening and skips the second material check. The 25 distinct sky columns use nine eight-row prefixes and six six-row suffixes. The builder generates short store sequences for those sections and fills the uniform lower rows. An opening that hides part of the skyline copies just the visible rows from a compact table. A first prototype unpacked two-byte masks for cropped spans and averaged 254,281 cycles. Keeping raw rows for those spans reduced the sky-only trial to 253,353.
* [Rays](kernel126.asm). The camera chooses the integer or fractional adjustment once per axis before tracing the fan. Each axis has its own output path. Passing the column index in C and keeping the exact bearing in L avoids two repeated loads. The full build averaged 251,548 cycles before this handoff and 250,470 after it. The resident routine still fits in 211 bytes. [A separate timing check](results/check-ray.csv) includes the extra camera setup and verifies all 9,840 output records.
* [Floors](floor126.py). The builder marks tall dry steps and checks each combination of crest height and depth. The runtime skips the second floor projection only if every possible lower surface would be below the viewport. Both flags share spare bits in the existing tables. Water, small rises, uncertain cases and the final height page keep the general calculation. An earlier conservative guard saved 386 cycles per draw. Testing rises of three units or more separately saved 651.

## All combinations

[Projection cost](results/cost.csv) uses 123 cameras, two paired draws per camera, and entry and exit probes only. [Gameplay rates](results/variants.csv) come from separate emulator replays with both caches enabled. Fallback FPS counts completed background flips on the six geometry-heavy routes. Visible FPS counts changes to the displayed image. All builds averaged 33.28 FPS on the six primary routes.

| Version | Cycles per draw | Saved | Fallback FPS | Visible FPS | Continuous FPS |
|---|---:|---:|---:|---:|---:|
| v125 | 255,475 | — | 15.761 | 15.662 | 21.826 |
| Sky | 253,353 | 0.83% | 15.795 | 15.662 | 21.826 |
| Rays | 253,383 | 0.82% | 15.861 | 15.761 | 21.900 |
| Floors | 254,824 | 0.25% | 15.828 | 15.695 | 21.826 |
| Sky and rays | 251,246 | 1.66% | 15.861 | 15.761 | 21.900 |
| Rays and floors | 252,633 | 1.11% | 15.828 | 15.761 | 21.826 |
| Sky and floors | 252,576 | 1.14% | 15.828 | 15.695 | 21.826 |
| **v126 with all three** | **250,470** | **1.96%** | **15.828** | **15.728** | **21.826** |

The combined build minimizes total projection work. The sky-and-ray build produced one additional flip in 810 refreshes but dropped from 11.15 to 10.75 visible FPS on the stair approach at heading offset −1. All three together retained 11.15 on that approach and tied the highest mean visible rate across [21 starting headings](results/variant-headings.csv). In the [v125 and v126 comparison](results/headings.csv), five headings improved, fifteen tied, and combat at offset −1 dropped from 12.94 to 12.74 visible FPS. Average visible FPS across those headings rose from 11.90 to 11.95.

## Where players see the difference

| [Route or action](results/timing.csv) | v125 FPS | v126 FPS |
|---|---:|---:|
| Turn on the fallback route | 20.905 | 21.104 |
| Curved walk | 17.520 | 17.520 |
| Reverse | 20.108 | 20.307 |
| Combat on the fallback route | 12.941 | 12.941 |
| Green walkway | 11.547 | 11.547 |
| Stairs | 11.547 | 11.547 |
| [Opening doors with actors](results/approaches.csv) | 16.160 | 16.160 |
| Opening doors in isolation | 17.926 | 18.125 |
| [Walking through doors](results/walk.csv) | 13.998 | 13.998 |
| [Continuous play](results/continuous.csv) | 21.826 | 21.826 |

Every [measured route average](results/budget.csv) exceeded 10 FPS. The slowest door walk averaged 10.45 FPS, and the stair route still held one image for 201 ms. Frame delivery depends on the LCD refresh boundary and the rest of the game loop. The same short input sequence can gain or lose a whole flip after a small timing change.

The [stage profile](results/profile.csv) attributes 57,568 cycles to tracing and projecting rays, 51,870 to finishing walls, 45,274 to floor changes and 33,008 to ceilings. Rays remain the largest individual cost. Ceiling work fell by 6.87%, ray work by 3.93% and floor work by 1.50%. Final wall time rose by 417 cycles. The profile charges intervening interrupts to the active stage. Separate checks include camera setup outside the projection interval.

## Image and cartridge checks

* [246 matched backgrounds](results/matched-static.csv), [246 actor and HUD images](results/hud.csv) and [133 common door heights](results/matched-lifts.csv) were pixel-identical to v125. Against the [4 × 4 averaged PC reference](results/accuracy.csv) at 160 × 112, the primary renderer scored 53.68% close and 9.60% exact. Fallback scored 47.23% close and 7.86% exact. Close allows two RGB555 steps in each channel.
* [103,936 sky spans](results/check-sky.csv) cover all 256 bearings and all 406 nonempty intervals in 28 rows. The emulator compared each result against the v125 data, including guard bytes, stack balance and page crossings. The [height tests](results/check-transitions.csv) checked 14,820 mixed cases and 17,920 additional step cases. [18,385 wall cases](results/check-wall.csv) passed.
* [1,536 axis checks](results/check-ray.csv) exercised signed coordinates and repeated changes in camera fraction. All [361 passes at 16 door approaches](results/check-phases.csv) selected the expected direction table. The [path audit](results/check-coverage.csv) covered all 825,344 stored paths. Both caches together [handled all measured Hangar route requests](results/coverage.csv). [Missions 2–9](results/check-missions.csv) continue to use the live renderer.
* ModRetro validated the cartridge header. A separate PyBoy run covered boot, forward and reverse movement, turning while firing, opening the map and returning to play. Physical hardware remains untested.

## Reproduce

Use the [project setup](../../../../../README.md#build-from-source), RGBDS, the local reference inputs and Python with NumPy, Pillow and PyBoy. Set PYTHON to that interpreter if needed. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/stream126/run.sh all
```

Use `build stream126` for just the combined cartridge. The complete run builds all seven variants, checks the linked cartridge, validates or regenerates the baseline, captures gameplay, and runs the stage, combination and heading comparisons. The `sweep` stage uses the output of `variants`. Use `force-before` to regenerate v125 captures. ROMs, gameplay comparisons and reference images stay local under `Cartridge/build/shared-v90/stream126/`.
