# Wider Shared Tiles projection

The [build script](run.sh) produces two standalone 8 MiB MBC5 cartridges. Both use the existing Shared Tiles option. Press Start at the title. The normal GB Studio export remains the 20-column input to the script.

* **dense160.gbc** uses 160 projected columns at 1,336 exact camera states in the first mission and 20 live rays elsewhere. This is the faster build.
* **hybrid.gbc** uses the same projected backgrounds and 40 live rays elsewhere in Shared Tiles. This removes the 20-ray background fallback. It costs a second live geometry pass and still uses 20 groups for clipping steps and 20 tile positions per row.

Both run the game, actors, shooting, sound, switches, HUD and controllers on the cartridge. The desktop program runs during the build. Neither ROM needs it during play. Tests used PyBoy with sound emulation. Physical hardware remains untested.

## What the extra columns buy

[Each of the 123 fixed views](results/dense-views.csv) is deliberately present in every cache. This measures the quality ceiling when a view is available. For generalization use the independent replay below. The original live build and the projected builds have identical atlas and palette capacity.

| Background | Desktop match | PC match, 4 × 4 | Exact PC, 4 × 4 | PC boundary match | PC views at 50% or better |
|---|---:|---:|---:|---:|---:|
| Live 20, before | 45.73% | 34.90% | 1.61% | 36.22% | 19 |
| Precomputed 20 | 80.20% | 35.73% | 3.71% | 39.45% | 14 |
| Precomputed 40 | 85.40% | 35.87% | 3.57% | 40.43% | 14 |
| Precomputed 80 | 89.53% | 36.13% | 3.56% | 41.42% | 14 |
| Precomputed 160 | 92.24% | 36.23% | 3.66% | 41.46% | 15 |

[Pixel scores](results/dense-accuracy.csv) use 160 × 112 backgrounds with actors and the HUD excluded. A match allows a difference of two RGB555 levels in every channel. Exact uses equality in RGB555. PC 4 × 4 uses block averages from the aligned PC reference. The full-resolution PC comparison goes from 33.70% to 34.77%. Desktop uses the existing assisted projector with this revision's tiles and palettes, so it is an easier target than the PC. PC images and reference colors never enter the fitter.

Precomputing at the old width adds 34.46 percentage points against the desktop. Going from 20 to 160 precomputed columns adds another 12.05 points. The latter change adds only 0.50 points against the PC. Thin lines, angled walls and monitor banks gain definition. Dark surfaces still merge, and the walkway ledge can lose contrast under the enemy. Fewer fixed views reach 50% PC agreement than before.

## Speed and coverage

[Controller timings](results/dense-timing.csv) count published background pages per emulated second, including live gameplay. Walk and climb use 150 LCD refreshes before running into a wall. The other tests run for 300 refreshes. These six windows had no cache misses. A second run traces the dispatch and checks that the measurements repeat.

| World FPS | Live 20 | Precomputed 20 | 40 | 80 | 160 |
|---|---:|---:|---:|---:|---:|
| Turn at spawn | 24.69 | 33.45 | 33.45 | 33.45 | 33.45 |
| Turn and fire | 20.71 | 32.05 | 32.25 | 32.25 | 32.25 |
| Walk | 13.94 | 29.47 | 29.07 | 29.07 | 29.07 |
| Climb | 12.34 | 27.48 | 27.48 | 27.48 | 27.48 |
| Turn by the green walkway | 11.15 | 23.89 | 24.09 | 24.09 | 24.09 |
| Computer room fight | 13.54 | 23.69 | 23.69 | 23.69 | 23.69 |

The columns describe the source projection. A hit decodes 280 tile and attribute pairs at every width. The new timings measure that decode and the rest of the game. They cannot predict the speed of casting 160 live rays.

[Longer 300-refresh recordings](results/dense160-motion.csv) include time held against a wall. The walk and climb average 16.13 and 15.73 FPS, up from [8.36 and 7.57](results/before-motion.csv). A repeated background can stay on screen without a new drawing pass.

[Continuous play from Start](results/controls.csv) uses only buttons. The first straight walk improved from 12.23 to 23.32 FPS and the following turn with gunfire from 17.92 to 27.87. After moving off those positions the next walk ran at 13.14 FPS with live 20 and 7.17 FPS with live 40. The 810-refresh average was 15.85 FPS before, 20.57 with dense160 and 16.44 with hybrid. [All four widths](results/widths.csv) use the same commands. Cache counts track draw dispatches and can differ by one from the page flips within a time window.

[Moving comparisons](results/dense-motion-accuracy.csv) replay the observed position and heights on the previous build at each distinct view. With 160 columns, desktop agreement on the walk rose from 50.91% to 81.85%, the stairs from 56.08% to 85.70%, the walkway from 69.18% to 85.49%, and the fight from 50.96% to 87.33%. The moving door stayed at 21.08% with no hits. The routes include reversals and turns. Their camera samples can change with rendering speed.

**Independent first-level replay.** [All 1,734 camera states](results/holdout.csv) from the earlier v89 walkthrough were replayed on each ROM. Exactly 20 draws hit the cache, or 1.15%. The test verified one live pass on each dense160 miss and two on every hybrid miss. Against the current desktop projector the scores were 60.08% before, 60.38% for dense160 and 60.27% for hybrid. Each draw counts, including repeats. The comparison excludes the union of native switch cells. This is a renderer replay, separate from a full playthrough on either new ROM. Exact camera reuse leaves most of the level at live quality.

## Implementation and earlier attempts

1. [Live 40](live40/README.md) traces two four-pixel centers in each tile. It nearly halved the turn rate. Even with a precomputed pair lookup, one palette and one pattern have to describe both halves. The [hybrid variant](live40/hybrid.py) fits 64 joins alongside the wider cache. With [hits disabled for testing](results/hybrid-live-accuracy.csv) the hybrid reached 34.95% PC agreement. The second pass supplies the step clips. Its finer wall depths can still disagree with those clips.
2. [First cache](results/timing.csv) stored 713 exact backgrounds and their depth packets. It sampled movement when the old build drew a frame. The faster build skipped those positions. The 160-column walk hit only 5 of 37 draws and the climb hit 9 of 37. [An intermediate 721-view build](results/play-timing.csv) captured command boundaries with no inspection cameras, and covered both straight segments. It had only 15 walkway headings. Expanding that layout to 763 views ran out of contiguous map space.
3. [The final builder](widths.py) includes four full 256-heading turns at spawn, the end of the initial walk, the walkway and the computer room. It also uses straight movement updates and the [fixed inspection coordinates](landmarks.csv). [Command capture](command_views.py) retains a second grid for the stair position reached from two directions. Coverage is exact. No moving object or PC frame is baked into a background.
4. [Geometry](../projector.cpp) and [liquid boundaries](../sections/liquid.cpp) use 20, 40, 80 or 160 independent horizontal centers and two vertical samples per LCD row. Tile fitting disables cross-camera smoothing and reserves the blue keycard ink. The live renderer supplies the depth, material and step packets for sprite occlusion at each pose. All projected widths retain native clipping precision.
5. [The index](dense/__init__.py) shares camera metadata across headings. It checks the current position, yaw, sector, eye height, resident grid and all 85 floor and ceiling pairs. It occupies 13,965 bytes with the two sector records. The 160 build uses 132,725 bytes for depth and 372,339 for compressed maps and tile dictionaries. [Size and hashes](results/dense-sizes.csv) cover all four cartridges. The packer uses known padding inside audio and combat banks and aligned free tails. It checks the base layout before writing. [Integrity checks](check_link.py) cover sound samples, gain tables, mixer and combat data, as well as checksums.
6. Each of the four widths and the hybrid passed [2,672 decoder observations](results/dense-check160.csv), 11 guard rejections and recoveries, seven quality changes and [gunfire in all nine missions](results/hybrid-missions.csv). All observed lighting updates were in VBlank. For decoder validation the test restores moving grid and eye inputs at lookup time. Timed gameplay uses unmodified controls.

## Reproduce

Use the local surface build described in [finish](../finish/README.md), the matching debug symbols and RGBDS, Clang, PyBoy, NumPy and Pillow. The native patch is tied to that linked layout. The base hash is `705f901f7096a98dc27755af20e1d17619adfbc8e90c779a4d038b8777367642`. Only the GB Studio identifier and resulting global checksum can differ. A changed engine or toolchain layout needs revalidation. The scripts refuse to patch an unknown layout.

From Cartridge, use the following local inputs.

* `build/shared-v90/finish/finish.gbc` and `build/shared-v90/finish/finish.gbc.debug/symbols.noi`
* The matching local geometry WAD at `build/optimization-lab/round4/geometry-fixture.wad` or set `GBC_GEOMETRY_WAD` to its absolute path.
* Set `PYTHON` to the PyBoy environment. The full comparison also uses the local PC audit captures, the historical v89 ROM and route, and FFmpeg for the recordings.

```sh
experiments/tile-lab/wide/run.sh build
experiments/tile-lab/wide/run.sh all
```

The first command builds just dense160 and hybrid. The second rebuilds all widths and runs the complete comparison. For individual steps use `widths 40 80 160`, `check 160`, `time`, `compare`, `motion`, `hybrid check`, `holdout`, `freeplay` or `video`. The separate live-only experiment uses `experiments/tile-lab/wide/live40/run.sh`.

All artifacts go under `build/shared-v90/wide`. Open `dense-compare.png` for the PC and desktop comparison, `dense-actors.png` for gameplay, `widths.mp4` for the width comparison and `controls.mp4` for the two fallbacks. The four location tests are in `motion.mp4`. The videos are silent with every refresh included. ROMs, source game data, captures and recordings stay local.
