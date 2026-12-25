# Fast Play lighting and perspective

I compared the playable v84 and v85 cartridges with local PC captures. The test includes the start of each map and seven additional Hangar views. The comparison sheets show the PC view on the left, v84 in the center and v85 on the right.

[Hangar](../build/graphics-v85/final/hangar.png) · [Episode](../build/graphics-v85/final/episode.png) · [Raw errors](../build/graphics-v85/final/views.csv) · [Controller-only gameplay](../build/graphics-v85/final/Hangar-v85.mp4)

## Changes

- Metal panels have darker seams. Stair treads use a quieter brown edge so a continuous lip stands out. Blue water, computer banks, green liquid and hazard stripes have separate patterns.
- The light level of the current sector selects one of two neutral palettes. Moving into a bright sector lifts gray surfaces across the view. Objects and the HUD retain their existing palettes. This approximates room lighting and can miss local highlights.
- Two rows at each end of the picture can use converging seams on uninterrupted paving and ceiling. A step, wall or liquid boundary keeps its own artwork. The seams are fixed to the screen. They give a depth cue without tracking individual floor slabs in the world.
- The tile packer uses 104 bytes of existing alignment space for those four rows. It uses 110 of 112 available patterns. Geometry still has 20 columns and 28 vertical bands. Slanted walls and the walkway outline can still look stepped. No room-specific camera rules or PC image data are used in the renderer.

## Results

The figures below are mean absolute differences per RGB channel, on a scale from 0 to 255. Lower is closer. The first metric compares every pixel. The second averages each 8 × 8 tile before comparing, which is less sensitive to fine dithering.

| View | v84 pixel | v85 pixel | v84 tile | v85 tile |
| --- | ---: | ---: | ---: | ---: |
| Hangar start | 26.92 | 20.37 | 23.23 | 16.18 |
| Entrance lights | 43.20 | 42.92 | 28.61 | 29.35 |
| Stairs from below | 30.09 | 21.47 | 25.45 | 16.42 |
| Upper landing | 27.31 | 24.42 | 19.16 | 15.92 |
| Toxic walkway | 29.38 | 18.32 | 26.87 | 13.17 |
| Closed shutter | 35.99 | 33.65 | 20.06 | 18.04 |
| Open shutter | 28.68 | 25.91 | 20.62 | 17.91 |
| Computer room | 28.42 | 22.53 | 19.68 | 16.07 |
| E1M2 | 24.91 | 19.01 | 20.29 | 13.59 |
| E1M3 | 30.96 | 24.90 | 23.04 | 18.32 |
| E1M4 | 40.50 | 34.79 | 34.89 | 28.63 |
| E1M5 | 27.48 | 19.48 | 26.65 | 17.94 |
| E1M6 | 26.66 | 25.84 | 22.34 | 20.23 |
| E1M7 | 50.59 | 43.27 | 46.85 | 39.10 |
| E1M8 | 19.77 | 13.28 | 18.44 | 11.04 |
| E1M9 | 20.48 | 14.17 | 16.67 | 10.07 |
| **All 16** | **30.71** | **25.27** | **24.55** | **18.87** |

Mean pixel error fell by 17.7% across these views. Each of the 16 improved on that measure. Tile error fell by 23.1% overall, with a small regression at the entrance lights. The averages give each view equal weight, so Hangar contributes half. These are the views used during tuning. The scores describe color agreement only.

In the side-by-side views, the steps are less reflective and the path stands out against the green liquid. The entrance lights still look like horizontal bars. E1M7 has the largest remaining pixel error, with a light gray door where the reference is dark brown. E1M8 illustrates a limitation of the score. The color error fell even though the red wall panel is still missing. Small features and silhouettes need separate inspection.

## Iterations

| Trial | Pixel error | Decision |
| --- | ---: | --- |
| v84 | 30.71 | Playable baseline |
| Darker shared palette | 26.29 | Keep liquid colors and revisit bright rooms |
| Revised metal | 26.02 | Keep panel detail |
| First perspective pass | — | Reject after finding a tile and attribute order error |
| Corrected perspective | 26.08 | Keep for near-field depth despite the small color cost |
| Sector lighting | 25.51 | Keep bright and shaded ramps |
| Softer light strips | 25.27 | Reduce glare and remove a doubled highlight |

## Gameplay checks

The [before](../build/graphics-v85/final/before.csv) and [after](../build/graphics-v85/final/after.csv) measurements use five controller routes per map at a live encounter, up to 300 refreshes each in PyBoy with audio emulation off. These are emulator results. A change in any viewport pixel counts as a visible update, including weapon and sprite animation. A world update counts a buffer flip. Neither counts HUD-only changes toward visible FPS.

| Measurement | v84 | v85 |
| --- | ---: | ---: |
| Mean visible updates/s, 45 runs | 15.38 | 15.24 |
| Mean visible updates/s, 27 firing runs | 15.53 | 15.32 |
| Lowest route average, visible updates/s | 11.15 | 11.35 |
| Mean world updates/s | 13.79 | 13.52 |
| Longest unchanged viewport | 234 ms | 234 ms |

The ledge enemy remained visible on 348 of 348 refreshes across six approaches. A stationary check also verified incoming fireballs and player damage. All 3,080 displayed tile and attribute pairs matched the expected packed output across 11 views, including both brightness states. The silent 21.7-second gameplay recording starts from boot with normal controller inputs. It shows the pool, first door and a two-enemy fight with 15 shots.

## Reproduce locally

Use the [source build instructions](../../README.md) and run the commands below from `Cartridge`. The comparison needs a v84 ROM and the local `tests/fixtures/pc-mission-starts.npz` captures. The optional `--rooms` directory holds seven additional PC renders and their `report.json` camera manifest. The images, original game data, test binaries and generated videos remain local.

The script crops the status bar from the 320 × 200 PC starts and box-filters the 320 × 168 view to 160 × 112. The room captures already use 160 × 112. These seven PC diagnostic views hide actors and the weapon. Their cartridge counterparts hide map actors and keep the weapon visible. The open-door fixture sets the door ceiling to the same height in both views.

```sh
export PYTHONPATH=tests:tools
OUT=build/graphics-v85/final
ROM=build/graphics-v85/fast-play-v85.gbc
mkdir -p "$OUT"
python tests/test_fast_colors.py --rom "$ROM" --wad "$WAD" --output "$OUT/colors.json"
python tests/compare_fast_views.py --before build/doom-fast-v84.gbc --after "$ROM" \
  --wad "$WAD" --rooms build/source-bsp/pc-reference --out "$OUT" --benchmark
python tests/record_gameplay.py "$ROM" "$OUT/Hangar-v85.mp4"
```

The ledge test expects the local geometry fixture at `build/optimization-lab/round4/geometry-fixture.wad`. Run `python tests/test_ledge_crossing.py "$ROM" "$OUT"` where that fixture is available.
