# v89 · Shared wall tiles in Textured Play

[Interactive comparison](../build/graphics-v89/final/compare.html) · [Gameplay capture](../build/graphics-v89/final/Textured-Play-v89.mp4) · [Walkway in motion](../build/graphics-v89/final/walkway.mp4)

At the title press **B** once for **Textured Play**, then **Start**. Fast Play remains the default. Pressing **B** twice from the default selects the separate full sampler, called Textured.

## What transfers from BX3D

Benj Edwards describes [BX3D on the NES](https://www.bxfoundry.com/bx3d/) as an experimental scene codec. Its River Fork demonstration uses 32 prepared island views sharing an 8 × 8 tile library on an MMC5 cartridge. I found no public implementation from the author that we could integrate. The cartridge still uses Phobos. This experiment independently applies that tile reuse idea to the surfaces hit by its rays.

The [panorama experiments](panorama/README.md) tested storing room views. In a first-person game the player can move up to a wall at any position. A fixed set of complete pictures would also have to account for door heights, switches and visible enemies. Keeping the existing live visibility pass lets all nine maps use the same small wall library.

## Rendering

1. The ray step records the hit along the wall, corrected depth and face axis in the current render page. The column can come from a cached post or a fresh trace. A reused post gets its own new hit coordinate. A door, a clipped portal or the end of the ray range produces no new wall detail.
2. [The generator](../tools/wall_views.py) estimates the horizontal footprint of a screen column on a wall. Its 768-byte table covers 32 relative directions, eight positions within a repeating 64-unit panel and three depth ranges. Many keys select the same pattern. The full camera orientation and collision positions remain live.
3. [The painter](../plugins/phobos/engine/src/states/wall_views.c) selects among four families of four strips. Each strip uses four vertically stacked 8 × 8 tiles. The resulting 1,024 bytes occupy signed background bank 0 IDs 48–79 and 96–127. The complete library loads on mode entry. The renderer only writes tile IDs and attributes during movement.
4. The painter checks both four-line samples before replacing a whole wall cell. It retains its existing palette. Trim, lights, electronics, the darkest inset surfaces and close alloy fittings keep their dedicated artwork. Switch panels and sprites draw afterward. Software sprite overflow restores borrowed wall tiles from the same ROM library.

The renderer still traces 20 columns. Features can move in eight-pixel steps and the four-tile strips repeat vertically. This is a small surface-detail change. It does not add PC texture sampling, improve the resolution of geometry or eliminate the rendering cost of actors.

## Experiments

Each trial ran in a disposable test ROM with the same 16 camera poses and 45 controller routes. A first attempt at relinking overwrote part of a ray routine and stalled. Moving the experimental code out of that range fixed the harness. The release uses the normal Chromatic build and linker. Only the release figures below describe the delivered binary.

| Trial | Mean RGB error | Mean tile error | Visible changes/s | Observation |
| --- | ---: | ---: | ---: | --- |
| v88 Textured Play | 22.30 | 16.47 | 13.73 | Previous release |
| 1 | 25.54 | 20.59 | 11.66 | A general overlay erased the horizontal entrance lamps and overlit the upper landing |
| 2 | 22.88 | 17.72 | 12.03 | An unrolled column loop helped speed. Filtering by axis still covered the lamps |
| 3 | 21.98 | 16.26 | 12.33 | Kept specialized materials and gave distant panels a darker ramp. Still selected some nonterminal hits |
| 4 | 22.02 | 16.32 | 12.71 | Rejected non-solid end conditions and corrected the tangent direction on the other axis |
| 5 | 22.06 | 16.34 | 12.65 | Extra highlights appeared as repeated speckles on the lit wall. Dropped them |

The release combines the solid-hit rule and material choices from trial 4 with shorter decorative seams on the recessed strips. The comparisons use mean absolute RGB difference on a 0–255 scale. The tile measure averages each 8 × 8 cell before calculating the error. Lower is closer in color. Neither value measures a percentage of matching pixels. The PC room captures omit actors and the weapon. The cartridge keeps its weapon.

## Cartridge results

Compared with v88 Textured Play, mean RGB error fell from **22.30 to 21.99** (1.4%). Mean tile error fell from **16.47 to 16.32**. Eleven views had lower RGB error. Four were identical and one was worse. The largest gain was E1M7, from 24.53 to 21.78. The open doorway went from 26.41 to 26.65. The entrance lights, closed door, computer room and E1M8 opening were pixel-identical. Separate comparisons found no pixel differences in the 16 Fast Play views or the 16 full Textured views.

| Mode | Visible changes/s | Visible while firing | World flips/s | World while firing | Slowest visible route | Routes under 10 world flips/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v88 Textured Play | 13.73 | 13.99 | 11.99 | 11.21 | 9.96 | 9 |
| v89 Textured Play | 12.86 | 13.10 | 11.16 | 10.46 | 8.96 | 11 |
| v89 Fast Play | 14.57 | 14.73 | 12.81 | 11.95 | 10.35 | 7 |

The extra pass costs about 0.87 visible changes/s. Fast Play remains the default. PyBoy ran five routes per map over nine maps, with up to 300 LCD refreshes per route and sound emulation disabled. Three routes per map held fire. Visible changes include gun animation and sprites. World flips count background page changes, even if the camera stops. The slowest visible route was forward and right on E1M6. Moving forward while firing on E1M8 averaged 2.19 world flips/s. The longest unchanged viewport lasted 251 ms. These tests do not establish a 10 fps minimum or physical cartridge timing.

## Verification

- The Chromatic web build produced an 8 MiB GBC-only MBC5 ROM with 32 KiB of cartridge RAM. SHA-256 is `a2b8125fde3ea1fc1e5fd82d167cd614f004b89005c9aa6ce8ea40b1c24cef14`.
- The exact ROM passed the Chromatic emulator smoke test for title selection, starting, walking, turning and firing. The video shows 1,295 refreshes with 15 shots, recorded without sound at native speed.
- The projected-cell test compared every visible tile ID and attribute with the expected result at 60 hidden-actor poses. It covered 5,464 wall cells, three distance ranges, 29 relative bearings, both face axes, both source banks, and 3,267 projected floor and ceiling cells. The combat test checked 1,719 displayed tile patterns across 270 swaps. Cycling through all six rendering options reloaded the wall library and left movement working.
- All seven ledge runs kept the enemy visible. The stationary route recorded fireballs on 121 refreshes and health dropped from 100 to 82. Both cached modes passed the switch tests with 40 visible cases, one occluded case, four activations and a traversal. The control and HUD tests passed.

To regenerate and test, run from the cartridge directory with NumPy, Pillow and PyBoy installed. Set `ROM` and `PREVIOUS` to the v89 and v88 local cartridges and `WAD` to the geometry fixture. The optional room directory contains the existing matched PC captures. Omit `--rooms` for the nine mission starts alone.

```sh
export PYTHONPATH=experiments/panorama:experiments/scene-tiles:tests:tools
python tools/wall_views.py
python tests/test_projected_deck.py --rom "$ROM" --wad "$WAD"
python tests/test_fast_colors.py --rom "$ROM" --wad "$WAD" --output build/colors-v89.json
python tests/test_fast_panels.py --rom "$ROM" --wad "$WAD" --mode 7 --output build/panels-v89
python tests/test_ledge_crossing.py "$ROM" build/ledge-v89 --projected
python tests/record_gameplay.py "$ROM" build/textured-v89.mp4 --projected
python tests/compare_fast_views.py --before "$PREVIOUS" --after "$ROM" --wad "$WAD" \
  --rooms build/source-bsp/pc-reference --out build/graphics-v89/final --labels v88 v89 --modes 7 7 --benchmark
```
