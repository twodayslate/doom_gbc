# Fast Play v87 · Floor perspective and walkway edges

[Walkway stills](../build/graphics-v87/final/walkway.png) · [Two approaches and an attack](../build/graphics-v87/final/walkway.mp4) · [Gameplay](../build/graphics-v87/final/Hangar-v87.mp4) · [16 PC comparisons](../build/graphics-v87/final/compare.html)

The walkway in the supplied demo around 00:39 suggested testing whether a continuous edge could make the route easier to follow. Fast Play already classified dry ground and toxic liquid separately. The final tile selection saw only two samples from a single column. It drew a series of rectangular steps and lost most of the angle between columns.

## What changed

- The generator precomputes an 8 × 8 edge pattern for each of 256 neighborhoods. The index carries two wet/dry bits from each of three adjacent columns and one bit each from above and below. The sloped parts use a narrow shadow at the boundary. Only compatible foreground samples participate. The same rule runs across maps, without coordinates or camera-specific overrides.
- The renderer keeps the previous column and a 20-byte row of vertical samples while replacing tiles in place. Wall controls and actors draw afterward. VRAM bank 0 holds 122 new patterns in 128 signed tile slots (2 KiB). Bank 1 uses 130 of 160 slots. The original patterns can be reloaded when a background tile borrowed for a sprite is released. The mode switch reloads the appropriate bank contents.
- Slab joints converge toward the horizon. Four precomputed positions of the cross joints are spaced 16 map units apart. Motion along the view direction advances the pattern. Rotating in place preserves its phase. Sparse highlights, recessed ribs and darker joints reduce the previous field of noisy dots.
- The existing 20 × 28 geometry samples still cover 160 × 112 pixels. The new pass approximates the boundary inside tiles. It cannot recover narrow geometry missed by those samples. Seams follow the viewer’s heading and can slide when turning. This is a limited perspective cue. Full world-space texture coordinates, additional rays and a polygon renderer remain unimplemented. Blue water still uses the existing tiled boundary. Collision, actor positions and combat logic are unchanged.

## Trials

Pixel and tile errors are lower when colors are closer to the PC capture. Prototype timings use development relinks. The last row uses the actual web cartridge. A dash means the run skipped timing.

| Build | Pixel error | Tile error | Visible updates/s | Finding |
| --- | ---: | ---: | ---: | --- |
| v86 | 22.62 | 16.42 | 14.88 | Flat wet/dry boundaries and a busy ceiling |
| 1 | 24.86 | 18.54 | — | Bright floors and missing ceiling detail |
| 2 | 23.92 | 17.20 | 13.97 | Strong grid and too much grain |
| 3 | 23.09 | 16.76 | 14.03 | Switching the phase axis on a turn moved the floor |
| 4 | 23.67 | 17.11 | 14.45 | Unrolled the common dry path, entrance too dark |
| 5 | 22.31 | 16.59 | — | Retuned neutral tones and highlights |
| 6 | 22.07 | 16.31 | 14.41 | Accumulated actual forward displacement and restored wall shading |
| v87 | 22.07 | 16.31 | 14.65 | Rebuilt with the Chromatic toolchain and checked the live ROM |

## Matched views

Mean absolute RGB error fell 2.4% across 16 equally weighted camera poses. Eleven improved. The 8 × 8 averages improved by 0.7%. The walkway is one of five regressions in pixel color. Its new edge has more contrast and the floor is darker. The errors measure color and do not establish whether the path is navigable. The seven additional Hangar views use diagnostic PC captures without actors or weapon. The cartridge retains the weapon. The live crossing tests below have actors enabled.

| Camera | Pixel v86 | Pixel v87 | Tile v86 | Tile v87 |
| --- | ---: | ---: | ---: | ---: |
| E1M1 | 18.15 | 17.95 | 13.89 | 14.15 |
| E1M2 | 16.87 | 15.53 | 11.70 | 10.93 |
| E1M3 | 20.84 | 19.39 | 14.27 | 13.20 |
| E1M4 | 33.06 | 31.25 | 27.94 | 26.65 |
| E1M5 | 18.60 | 18.76 | 16.85 | 17.32 |
| E1M6 | 26.09 | 25.98 | 20.86 | 20.92 |
| E1M7 | 23.09 | 24.44 | 18.97 | 20.26 |
| E1M8 | 13.13 | 13.00 | 9.42 | 9.45 |
| E1M9 | 13.98 | 13.48 | 9.39 | 9.10 |
| entrance | 44.49 | 44.58 | 30.05 | 30.64 |
| stairs-bottom | 16.20 | 15.61 | 10.39 | 9.88 |
| stairs-top | 22.76 | 21.38 | 13.90 | 13.52 |
| toxic-walkway | 15.32 | 16.20 | 9.50 | 10.62 |
| door-closed | 32.01 | 29.56 | 21.23 | 19.61 |
| door-open | 26.12 | 26.18 | 19.65 | 20.44 |
| computer | 21.17 | 19.90 | 14.74 | 14.30 |

## Gameplay cost

Five controller routes at an encounter on each map, up to 300 LCD refreshes each in PyBoy with sound emulation disabled. A visible change can come from the weapon or enemies. A world update is a background page flip. Both metrics use the same denominator. The longest hold measures an unchanged viewport. These are emulator results.

| Measurement | v86 | v87 |
| --- | ---: | ---: |
| Mean visible updates/s | 14.88 | 14.65 |
| Mean while firing, 27 routes | 14.98 | 14.78 |
| Lowest route mean, visible | 11.10 | 10.55 |
| Mean world updates/s | 13.12 | 12.90 |
| Mean world updates/s while firing | 12.19 | 12.04 |
| Lowest route mean, world | 2.42 | 2.40 |
| Routes below 10 world updates/s | 7 | 7 |
| Longest visible hold | 234 ms | 234 ms |
| Queue overflows | 0 | 0 |

All seven slow world averages occurred with Up and A held. I repeated those routes and recorded the last refresh where the player coordinates changed and the last background flip. In map 8 the camera stopped translating after refresh 108 of 299. Continuing to fire while stationary lowers the whole-route average. To estimate the size of that effect, the last column divides the number of flips by elapsed time through the last flip. This still includes any earlier pauses. Treat it as a diagnostic estimate.

| Map | Last position change | Last flip | Flips | Flips/s through last flip |
| --- | ---: | ---: | ---: | ---: |
| 1 | 109 | 111 | 34 | 18.30 |
| 3 | 250 | 253 | 26 | 6.14 |
| 4 | 129 | 130 | 34 | 15.62 |
| 5 | 275 | 280 | 27 | 5.76 |
| 7 | 159 | 161 | 32 | 11.87 |
| 8 | 108 | 118 | 12 | 6.07 |
| 9 | 129 | 132 | 22 | 9.96 |

For this check, sample the player position and bit 3 of LCDC after each tick of the same benchmark until the recorded route duration. Maps 3, 5 and 8 still average around six redraws per second even after dropping the final stationary interval. Neither build guarantees 10 new backgrounds every second.

## Checks

- Tested the same 8 MiB MBC5 image opened in Chromatic. The header and global checksums passed. SHA-256 `deb7bec78740f433ac2a9bbd7e467c2cf44943f41ed8bd3ddafa39a225bb33f9`.
- Compared 3,640 displayed tile pairs at 13 poses against an independent traversal of the source samples. The tests saw 15 edge tiles. All four movement phases were reached and rotation alone left the phase unchanged. Cycling the map settings restored the tile banks.
- On the controller route, 4,987 visible pattern checks across 294 displayed pages and 84 different patterns matched the originals. The run did not force sprite overflow into the high bank-0 slots. The 21.68-second silent video preserves the LCD refresh cadence, including repeated frames, and shows 15 shots.
- The raised actor remained visible across 348 moving refreshes on six staged approaches. The stationary check took projectile damage. The short comparison uses two of the same starting poses plus the stationary test. It plays both cartridges at their actual refresh rate, so camera positions can diverge after the first frame.
- Rechecked 40 visible panel poses and a blocked pose at seven angles, activated four controls and traversed a cleared barrier. Panel checks now include the VRAM bank so a floor pattern with the same tile number cannot count as a switch.

## Reproduction

Work inside `Cartridge` with the [project build instructions](../../README.md). Generate the two includes with `python tools/fast_color_tables.py` before building. The checks use local game data, PC captures and the previous ROM. The crossing test expects the geometry fixture at `build/optimization-lab/round4/geometry-fixture.wad`.

```sh
export PYTHONPATH=experiments/panorama:experiments/scene-tiles:tests:tools
ROM=build/graphics-v87/fast-play-v87.gbc
OUT=build/graphics-v87/final
mkdir -p "$OUT"
python tests/test_fast_colors.py --rom "$ROM" --wad "$WAD" --output "$OUT/colors.json"
python tests/test_fast_panels.py --rom "$ROM" --wad "$WAD" --output "$OUT"
python tests/test_ledge_crossing.py "$ROM" "$OUT"
python tests/compare_fast_views.py --before build/doom-fast-v86.gbc --after "$ROM" --wad "$WAD" --rooms build/source-bsp/pc-reference --out "$OUT" --labels v86 v87 --benchmark
python tests/record_gameplay.py "$ROM" "$OUT/Hangar-v87.mp4"
```
