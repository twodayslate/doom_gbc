# How much could a new renderer improve?

I would keep the simulation and try a new renderer behind the current camera and controller interfaces. The first milestone would be **20 distinct scenery changes/s on a moving route** and **15 while advancing and firing**, with no unexplained holds over 150 ms. A second milestone would be 24–30 in simple rooms. These are engineering targets. Neither experiment below demonstrates that combination across nine maps.

## Timing under the same input

I ran v89 and the older [90° panorama prototype](GRAPHICS.md) with sound emulation on in PyBoy. The table counts changes in decoded background palette indices per second. HUD and hardware sprite animation cannot raise the count. Repeated views and palette-only flashes do not count. These figures differ from v89's 45-route benchmark of viewport changes and page flips.

| Input | Textured Play v89 | Fast Play v89 | Panorama |
| --- | ---: | ---: | ---: |
| Turn | 24.89 | 27.47 | 34.84 |
| Forward | 13.44 | 14.93 | 28.87 |
| Off-center forward | 13.44 | 14.93 | 28.87 |
| Diagonal | 13.98 | 15.25 | 26.05 |
| Forward and turn | 21.76 | 25.17 | 33.70 |
| Turn by pool | 16.67 | 18.66 | 33.35 |
| Turn and fire | 18.91 | 21.40 | 31.11 |
| Advance and fire | 9.77 | 10.32 | 24.43 |
| Mixed replay, about 20 seconds | 11.41 | 12.40 | 15.17 |

The first eight tests are confined to the entry hall. The firing fixtures stage two live soldiers. The mixed replay starts normally, contains pauses and exits the cached area. Same inputs can produce different final positions and damage. The panorama's longest unchanged background during advance and fire was 218 ms versus 151 ms on Textured Play. The older prototype also uses different artwork, so its speed is a proof of feasibility in one room, not an isolated measurement of a single optimization. The tests ran on an emulator.

The [prototype](README.md) used 902,733 bytes for 6,976 positions. Each position stores 80 angular samples packed into 128 bytes. Sampling four positions for every grid cell with at least 48 units of headroom in the current data gives 17,276 cells on map one and 306,524 across all nine. The resulting records alone would take **8.44 MiB and 149.67 MiB**, respectively. This is a deliberately naive estimate. It includes unreachable space, ignores changes to closed sectors, and assumes no sharing across records. It explains why filling every room at this density is a poor fit for the current 8 MiB cartridge.

## What the display can represent

The [CGB background](https://github.com/gbdev/pandocs/blob/master/src/Palettes.md) normally has eight palettes with four colors each. Each [tile map cell](https://github.com/gbdev/pandocs/blob/master/src/Tile_Maps.md) selects one palette. For this test I allowed a different tile pattern in every 8 × 8 cell and refitted all eight palettes for each still. No sprite overlays, scanline effects, timing, ROM storage or palette sharing between frames were modeled. This is a color experiment, separate from the panorama timings.

The input comprises the same 16 downsampled 160 × 112 PC references as [v89](../wall-views-v89.md). The seven extra room references omit the actors and weapon while the cartridge shows its weapon. For each sample size I averaged rectangular blocks, expanded them at the original position and fitted palettes to reduce mean absolute RGB error. “Within 8” requires all three channels to differ by at most 8 on a 0–255 scale. “Exact” compares the top five bits of each channel. These figures measure pixel color, not whether a player can find a door.

| Input or sample size | Mean RGB error | Within 8 | Exact RGB555 |
| --- | ---: | ---: | ---: |
| Live v89 Textured Play | 21.99 | 23.6% | 5.4% |
| Reference at 8 × 4 | 9.68 | 58.2% | 25.6% |
| Reference at 4 × 2 | 7.78 | 65.6% | 32.3% |
| Reference at 2 × 2 | 6.95 | 68.9% | 34.9% |
| Reference at 2 × 1 | 5.86 | 74.2% | 37.7% |
| Reference at 1 × 1 | 4.49 | 82.6% | 41.7% |

A separate greedy fit optimizing only exact matches covered **74.6%** on average, with a range of 62.1–95.2%. It ignores how wrong the other pixels look. Even with a private four-color palette for every tile, the four most frequent RGB555 colors in each tile cover only 82.1% on average. That upper bound applies to this background-only model. The original [PC source](https://github.com/id-Software/DOOM/blob/master/linuxdoom-1.10/doomdef.h) defines a 320 × 200 screen. These numbers compare only the reduced viewport.

The large gap between v89 and even the 8 × 4 reference model argues for improving perspective, surface placement and lighting before spending the entire CPU budget on finer sampling. I would first test a shared library of wall and floor spans with extra samples at depth discontinuities, plus one depth and clipping model for scenery and actors. Test in the entry hall, the staircase, the moving door, a crowded room and the zigzag. Record motion, occlusion and long holds alongside the color score.

## Reproduce

Use the [panorama prerequisites](README.md) including the pinned v84 base and debug symbols. The study also requires the existing local shaded prototype, v89 cartridge, geometry fixture and PC room captures. The script checks the ROM hashes and writes numeric metrics to `build/graphics-v89/headroom`. No reference pictures enter the game.

```sh
cd Cartridge
export PYTHONPATH=experiments/panorama:experiments/scene-tiles:tests:tools
python experiments/panorama/headroom.py
```
