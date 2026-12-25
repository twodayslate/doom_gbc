# Fast Play textures and wall controls, v86

[Compare 16 views](../build/graphics-v86/final/compare.html) · [Six examples](../build/graphics-v86/final/highlights.png) · [Switches in use](../build/graphics-v86/final/controls.png) · [Gameplay](../build/graphics-v86/final/Hangar-v86.mp4)

The most visible change is in Computer Station. A bright ribbed surface at the start now reads as a dark brown panel with recessed vertical rails. In Phobos Anomaly, a blank brown wall now has dark masonry and a red control that lights when pressed. Both changes come from the shared Fast Play renderer.

## Drawing surfaces

- The wall rasterizer recovers the position along the wall from each ray hit. It selects a joint, recessed face or broad panel in a repeating 64-unit section. It puts rails on the intact part of a door and invalidates the cached strip when a rail is drawn. The four-pixel bands at the top and bottom keep their clipped silhouettes.
- New two-bit patterns give the computer cabinets small indicator clusters, metal panels a rolled edge, masonry a broken joint and doors recessed red catches. The horizontal planes use low-contrast grain so stair lips remain legible. Three neutral light levels follow the camera sector. Colored liquids, actors and the HUD keep their own palettes.
- The generator uses 158 of 160 available background patterns, up from 110 of 112. Fast Play borrows 48 tile slots from the inactive renderer in VRAM bank 1. Signed tile IDs 128–143 and 224–255 add 768 bytes at mode setup. IDs 32–47 and 144–223 remain reserved for the face and HUD. The ROM stays at 8 MiB. The artwork is drawn from original tile patterns in the generator. The PC captures are used only for comparison.

## Switches and occlusion

Fast Play previously skipped drawing the wall controls. It now projects the existing panel endpoints after the terrain pass and before actors. Narrow controls have bright and dark states. Wider controls have a moving handle, track and status light. The renderer reuses the existing switch state and checks the underlying surface, so the controls clear as barriers move. A nearby upper face can carry a panel when the player occupies the action's front sector.

Checking only the nearest end of a slanted panel leaked part of a handle through a closed door at two oblique angles. The corrected test uses the projected height in each column to estimate reciprocal depth. The 12-unit allowance covers rounding on the collision grid. At one blocked position on map 8, all seven views from −28 through +28 heading units now hide the switch. [Angle sweep](../build/graphics-v86/final/angles.png)

The automated test found 41 usable front-facing poses among 49 panel records. Forty displayed a control and one was occluded. The other eight did not meet the sampling rule for clearance and center height. Four B-button tests exercise two moving handles and two moving barriers. The map 8 test walks through after the barrier clears. These are sampled checks, with actors hidden for inspection.

## Visual iterations

Each trial used the same 16 views. Lower values mean less mean absolute error per color channel on a 0–255 scale. The tile column compares channel averages for each 8 × 8 area before taking the difference.

| Trial | Pixel | Tile | Observation |
| --- | ---: | ---: | --- |
| v85 | 25.27 | 18.87 | Missing wall control and little material separation |
| 1 | 24.19 | 17.94 | Repeated bands and a solid red rectangle |
| 2 | 23.60 | 17.38 | Too much speckling on horizontal planes |
| 3 | 22.95 | 16.78 | Quieter walls and revised neutral tones |
| 4 | 22.67 | 16.43 | Added the middle light level |
| 5 | 22.50 | 16.34 | Lowest color error, but the entrance lost depth |
| 6 and switch pass | 22.62 | 16.42 | Kept recessed edges and more legible controls |

## PC comparisons

The [measurements](../build/graphics-v86/final/views.csv) use all nine map starts and seven additional Hangar poses. The status bar is cropped. The PC starts are box-filtered from 320 × 168 to the 160 × 112 viewport. The other seven PC captures already have the target dimensions. They hide map actors and the weapon. Their handheld counterparts retain the weapon and hide the actors. Hangar accounts for half the sample. These views guided tuning, so the numbers describe these scenes only.

| View | v85 pixel | v86 pixel | v85 tile | v86 tile |
| --- | ---: | ---: | ---: | ---: |
| E1M1 | 20.37 | 18.15 | 16.18 | 13.89 |
| E1M2 | 19.01 | 16.87 | 13.59 | 11.70 |
| E1M3 | 24.90 | 20.84 | 18.32 | 14.27 |
| E1M4 | 34.79 | 33.06 | 28.63 | 27.94 |
| E1M5 | 19.48 | 18.60 | 17.94 | 16.85 |
| E1M6 | 25.84 | 26.09 | 20.23 | 20.86 |
| E1M7 | 43.27 | 23.09 | 39.10 | 18.97 |
| E1M8 | 13.28 | 13.13 | 11.04 | 9.42 |
| E1M9 | 14.17 | 13.98 | 10.07 | 9.39 |
| entrance | 42.92 | 44.49 | 29.35 | 30.05 |
| stairs-bottom | 21.46 | 16.20 | 16.42 | 10.39 |
| stairs-top | 24.42 | 22.76 | 15.92 | 13.90 |
| toxic-walkway | 18.32 | 15.32 | 13.17 | 9.50 |
| door-closed | 33.65 | 32.01 | 18.04 | 21.23 |
| door-open | 25.91 | 26.12 | 17.91 | 19.65 |
| computer | 22.53 | 21.17 | 16.07 | 14.74 |
| **Mean** | **25.27** | **22.62** | **18.87** | **16.42** |

Pixel error fell in 13 of 16 views and by 10.5% overall. Tile error fell by 13.0% overall. Entrance lights, the open shutter and the start of E1M6 regressed on both measures. The closed shutter improved per pixel but regressed on tile averages. Color error cannot determine whether a switch is visible. The entrance lights still look like bars, the stair edges are quantized, and the geometry remains 20 columns by 28 bands. The patterns add detail within those boundaries.

## Timing and gameplay

[Before](../build/graphics-v86/final/before.csv) · [After](../build/graphics-v86/final/after.csv) · [Ledge crossing](../build/graphics-v86/final/crossing.csv)

PyBoy ran five controller routes at a live encounter on each map for up to 300 LCD refreshes per route with sound emulation off. A visible update means the viewport changed, which can include weapon or enemy motion. A world update counts a buffer flip. Neither is a measurement on physical hardware.

| Measurement | v85 | v86 |
| --- | ---: | ---: |
| Visible updates/s, 45 routes | 15.24 | 14.88 |
| Visible updates/s, 27 firing routes | 15.32 | 14.98 |
| Lowest route average, visible updates/s | 11.35 | 11.10 |
| World buffer flips/s, 45 routes | 13.52 | 13.12 |
| World buffer flips/s, 27 firing routes | 12.57 | 12.19 |
| Longest unchanged viewport, ms | 234.00 | 234.00 |

No command queue overflow occurred in these runs. The elevated enemy stayed above the visibility threshold on all 348 sampled refreshes over six approaches to the toxic walkway. The silent video is a continuous controller-only run from the start of Hangar. The test suite checks the cartridge header, checksums, lookup alignment, VRAM contents, and all 3,080 tile and attribute pairs at 11 Hangar poses. It checks that changing modes releases the extra tiles and returning to Fast Play reloads the full pattern set.

## Reproduction

Use the [project build instructions](../../README.md) with local game data. Regenerate both texture includes with `python tools/fast_color_tables.py` before compiling. The older cartridge, matched PC room captures and geometry fixture are local inputs. The ledge test expects the fixture under `build/optimization-lab/round4`.

```sh
export PYTHONPATH=tests:tools
ROM=build/graphics-v86/fast-play-v86.gbc
OUT=build/graphics-v86/final
mkdir -p "$OUT"
python tests/test_fast_colors.py --rom "$ROM" --wad "$WAD" --output "$OUT/colors.json"
python tests/test_fast_panels.py --rom "$ROM" --wad "$WAD" --output "$OUT"
python tests/test_ledge_crossing.py "$ROM" "$OUT"
python tests/compare_fast_views.py --before build/doom-fast-v85.gbc --after "$ROM" \
  --wad "$WAD" --rooms build/source-bsp/pc-reference --out "$OUT" --labels v85 v86 --benchmark
python tests/record_gameplay.py "$ROM" "$OUT/Hangar-v86.mp4"
```
