# Distance and surface readability

This is a separate 8 MiB diagnostic cartridge built on [dense80](README.md). It leaves the playable project and all six original experimental ROMs unchanged. The starting point was five areas where the stored geometry still distinguished adjacent surfaces but flat fills made them run together.

The [shared pattern tests](../pattern-bank/README.md) use this build as their baseline and isolate the effects of streaming tiles and extending camera coverage.

## What changed

- Full ceiling and floor cells now select perspective seams with one shared vanishing point. Two 256-byte tables index the visible position. Mixed cells still draw their edges. The plane pattern is screen-relative and can slide when turning.
- A four-column sequence follows the heading of the camera across wall panels, recessed metal, structural rails, pool rims and shutter hardware. This is quantized to four yaw units. Close surfaces can still move in visible steps.
- The compiler merges identical vertical strips and fills available slots with room and distance variants. It selects popular variants first. The same sector and distance rules apply to all sampled regions. All 222,208 depth record indices and the packed depth table match dense80.
- The original procedural patterns replace the previous lab's 18 spare tiles. Resident geometric primitives provide the other shapes. The shared background palette also affects live fallback views, including the open door. Actor palettes stay unchanged.

## Results

Across the [eight fixed camera views](material-images.csv), mean absolute RGB error fell from 27.86 to 24.96 against the local PC references. Seven views improved. The computer room rose from 23.14 to 23.46. Averaging each 8×8 tile before comparison lowered the overall error from 20.57 to 18.02, with gains in five views. The two door views and computer room regressed on this coarser measure. The shipping comparison build v89 scores 23.94 and 16.73 respectively. These are error measurements on a 0–255 scale. They do not measure comprehension or establish visual equivalence.

| Distinct backgrounds per emulated second | dense80 | Material pass |
| --- | ---: | ---: |
| Turn at start | 34.84 | 34.84 |
| Walk straight | 29.37 | 29.37 |
| Walk and fire | 23.89 | 23.35 |
| Climb | 25.49 | 24.77 |
| Computer room turn and fire | 25.14 | 23.64 |
| Zigzag turn and fire | 24.39 | 22.40 |
| Mixed replay including pauses | 14.57 | 14.52 |

[Full timing data](material-timings.csv) follows the [baseline methodology](README.md). Only 127 of 351 instrumented replay draws hit the cache. The walk-and-fire case still had a 218 ms gap. The video is silent and contains seven real-time emulator trials with fixed starting poses and matching inputs. Two soldiers are relocated for one test. Different update schedules can lead to different final poses.

## Trials and checks

1. A first set of perspective seams leaked diagonals onto walls because mixed cells referred to replaced patterns. Reassigned those references, softened the small markings and separated horizontal and vertical edges.
2. Reusing duplicate spans enabled depth shading and a second ceiling treatment. The first dark wall treatment lost the ledge. The next version restored contrast between the rim, support and fluid. Highlighting every stair seam produced dashed edges on raised platforms, so only exposed top rows get a bright nose.
3. The heavier shutter and repeating console supports increased the closed-door and computer-room errors to 32.20 and 25.11. Lighter metal panels and narrower supports reduced these to 30.42 and 23.46. The computer banks still need more depth separation.
4. Checked 4,752 native draws against independently decoded records, 192 cache exits against the base renderer's tile, attribute, depth and clip data, and eight moving door states. The six moving ledge trials retained the elevated actor on every refresh. The stationary test showed projectiles and health loss. The ModRetro emulator booted the final ROM and accepted walking, turning and shooting inputs. Physical hardware remains untested.

Run `./experiments/split-view/surfaces.sh` from Cartridge with the [baseline inputs](README.md). It reuses the dense80 data if present. The results appear under `build/split-view` as `densePaint.gbc`, `materials.png`, `materials-small.png`, `materials.mp4` and the accompanying CSV and log files. No reference art is used for pattern generation.

Tested ROM SHA-256 is `dc15db67b2f60e2982c9bc26e399aebede71380b54a8ab43a9feb7bcccc857ee`.
