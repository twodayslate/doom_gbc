# Shared Tiles surface detail

This compares the cartridge at 8a7c7ab with the new default. Both use the live 20-column renderer and an 8 MiB MBC5 ROM. Neither cartridge receives a host image or a prerecorded route. The host-assisted Hangar player and the downsampled PC captures are separate visual targets.

## What changed

The old conversion threw away the distinction between several wall surfaces. For example, the monitor racks could turn into a few vertical streaks, and the horizontal stripe on a door could break into short pieces. [The generator](surfaces.py) replaces 92 of the 240 patterns in slots the previous native mapping never used. It supplies 243 explicit material and shape combinations. The remaining cells are refitted by [native.py](../native.py). The number of resident tiles, five base palettes and 4,352-byte packed table are unchanged. The generator reserves the blue keycard ink and the liquid mapping has its own tests.

[The wall pass](../../../plugins/phobos/engine/src/states/wall_views.c) selects a strip for a solid wall from the surface, distance, hit position and direction. The light housings have an emitting face and a ribbed face. The dark side of a monitor keeps its panel shading, with blue strips visible along the trim. Mixed cells still follow projected boundaries. Recessed door runners, continuous caution stripes, tread lips, blue cabinets, directional floor seams and olive panels come from the same tile library on all maps. There are no camera or room overrides.

### Experiments

* Refitting surfaces alone raised close agreement with the desktop from 31.36% to 40.85% in the first offline trial. A second trial reached 45.65% but lost a whole bank of cabinets. These fits used the same development views as the final comparison.
* Choosing slanted step edges from their neighbors bent some flat landings. That experiment was discarded. The shipped edges follow the current projected height, which can still change in whole tile steps.
* The C implementation at 90b5591 put lit panels on both sides of monitors. The head-on view improved. In the moving fight, close agreement fell from 55.06% to 45.60% and world FPS fell from 13.94 to 12.54.
* Keeping the selection loop in registers and testing the ray direction recovered much of the combat cost. A distance threshold and a combined threshold gave similar rates. The directional test keeps the rear face consistent as the player approaches. The aligned cabinets still look too flat when viewed obliquely.

## Visual checks

[Matched captures](matched.py) freeze the desktop renderer to the **old** ROM and library for both comparisons. The live desktop player normally reads the library from its supplied ROM, so pairing it with a new build can also change its output. Repeating the desktop-to-PC measurement with the first revised library moved it from 36.24% to 36.16%.

[123 background views](results/desktop.csv) use the 160 × 112 game area, without the weapon, actors or HUD. A pixel agrees when every RGB555 channel is within two steps at exactly the same coordinates. Exact means zero steps. The PC comparison averages 4 × 4 blocks of the 320 × 168 reference before aligning it to the game area. There is no spatial search, brightening or contrast normalization. The samples cover first-map development cameras.

| Target | Close before | Close after | Exact before | Exact after | Edge before | Edge after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Desktop projection | 31.36% | 45.62% | 12.42% | 20.48% | 36.02% | 44.43% |
| PC reference | 34.18% | 34.90% | 1.69% | 1.61% | 33.36% | 36.22% |

[Individual desktop views](results/desktop-views.csv) include two extra spawn angles excluded from the aggregate. The count of views reaching 50% rose from 14 to 31 against the desktop and from 17 to 19 against the PC. Mean absolute error on an 8-bit channel fell from 30.08 to 24.47 against the desktop and rose from 31.63 to 31.85 against the PC. The door, steep angles and shape of the walkway remain substantial differences.

[The moving comparison](moving.py) takes each distinct camera and set of moving sector heights per route from gameplay on the new cartridge. It replays that state on the previous build, then renders the same view on the desktop without temporal smoothing. It decodes the emulated tile planes before foreground drawing. Repeat positions count once per route. Differences in rendering speed can change which poses are sampled between experiments.

| [Moving views](results/moving.csv) | Distinct cameras | Before | After |
| --- | ---: | ---: | ---: |
| Opening walk | 69 | 41.81% | 49.32% |
| Stairs | 60 | 44.70% | 53.80% |
| Door | 14 | 20.56% | 21.00% |
| Walkway | 50 | 59.91% | 69.53% |
| Computer room fight | 47 | 54.94% | 50.90% |
| All five routes | 240 | 47.63% | 53.31% |

On the [historical first-level route](results/history.csv) the new and previous builds agreed on depth, materials, wall coordinates, lighting and all 23,006 active clipping records from 1,734 draws. For an additional color test, [history.py](history.py) samples every twelfth draw starting at zero, for 145 samples. It excludes interactive panels inherited by the desktop player from the cartridge. Agreement with the frozen desktop renderer increased from 58.08% to 59.83% over the remaining pixels. The historical game completed the route. The current and previous builds replayed its camera and sector states separately. This checks the renderer, with no claim that the same input recording completes the new build.

## Performance

World FPS counts new background pages per second at the emulated refresh rate, with sound emulation. The same held commands can give slightly different camera histories. The combat results measure the entire encounter including game simulation and object drawing. These are PyBoy timings. Physical hardware has not been timed.

| [World FPS](results/timing.csv) | Before | After |
| --- | ---: | ---: |
| Opening walk, first 150 refreshes | 13.94 | 13.94 |
| Climb, first 150 refreshes | 12.34 | 12.34 |
| Walk, full 300 refreshes | 8.36 | 8.36 |
| Climb, full 300 refreshes | 7.57 | 7.57 |
| Turning | 24.69 | 24.69 |
| Turning and firing | 22.10 | 20.71 |
| Walkway turn | 11.15 | 11.15 |
| Computer room combat | 13.94 | 13.54 |
| Mean across nine short combat tests | 11.72 | 11.72 |

[Travel times](results/travel.csv) show when the player reaches a wall. Both longer walks include over two seconds stationary with forward held. In the [nine 120-refresh encounters](results/combat.csv), every trial fired five shots without queue overflow. Mission five still comes in just below ten world FPS.

## Regression checks

* The [strip test](strips.py) passed on 256 draws. It recomputes the direction, depth and affected cells separately at 32 angles from four positions. It compares the full planes, including padding.
* The [packed writer](results/writer.csv) checks the dense mapping across all nine missions. All 227,640 pairs matched in 813 draws. A refresh can end partway through a write. The test now allows one more refresh to check the pending return and still fails if the next draw begins before that return.
* The [geometry replay](results/geometry.csv) compares depth, face, material, tangent, active clipping records and light on the two builds at the same poses. All six other modes also undergo seven background comparisons each.
* [Light tracing](results/light.csv) checks palette writes against the displayed map. No ramp change occurred during visible scanout. The timing table counts differences in mean brightness between adjacent refreshes, including actual scene changes. Large changes still occur during movement.

## Reproduce

Use the [existing test fixtures](../lanes/README.md), including the source reference views, local geometry fixture, historical v89 route, PyBoy, NumPy, Pillow and the desktop projector compiler. The start and end revisions need their own matching debug symbols. From Cartridge, put the old build at `build/shared-v90/lanes/lanes.gbc` and the new build at `build/shared-v90/finish/finish.gbc`. Keep `.gbc.debug/symbols.noi` adjacent to each ROM. Set `PYTHON` to the interpreter and run `experiments/tile-lab/finish/run.sh`.

The output directory is `build/shared-v90/finish`. Open `actors.png` for live HUD and actor captures, `four.png` for the fixed PC comparison and `moving.png` for samples decoded from the captured background planes. With FFmpeg installed, `motion.mp4` compares two independent LCD recordings under the same controls. `after.mp4` contains only the new cartridge display. Both clips are silent and include every refresh.
