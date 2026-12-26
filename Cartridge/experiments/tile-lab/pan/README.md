# CGB hardware scrolling benchmark

From Cartridge, use the project's PyBoy interpreter and RGBDS on PATH.

```sh
python experiments/tile-lab/pan/bench.py input.npz build/tile-lab/pan/run
python experiments/tile-lab/pan/selfcheck.py
```

The input contains one circular 640 × 112 strip. `maps` is a uint8 array of shape (2, 14, 80) with tile IDs followed by CGB attributes. `tiles` contains 1–512 native 2bpp patterns of 16 bytes each, using attribute bit 3 for the second bank. `palette` contains 8 × 4 little-endian RGB555 uint16 values, red in the low five bits.

## What runs on the CPU

The ROM loads the patterns, colors and first 20 columns while the LCD is off. It then advances the hardware SCX register by two pixels each VBlank. Every fourth refresh, just before an additional tile becomes visible, it streams 14 tile IDs and 14 attributes to a single column of the 32-column circular background map. The writes use CPU instructions. The startup bulk DMA is outside the timed interval.

The ROM consumes 2,240 bytes per position for 80 columns of map and attributes, plus a shared pattern library and palette. A full revolution takes 320 refreshes. Average map traffic is **7 bytes per refresh** with a peak of 28. These numbers are for turning at one position. They exclude moving between positions, view synthesis, gameplay, sprite clipping, audio and the HUD. A circular crop can have different perspective from an independently projected camera, especially near the left and right edges of the screen.

## Checks

The scene begins at x = 0. SCX wraps after 256 pixels, independently of the strip's 640-pixel period. The second revolution starts at SCX 128. The harness compares all 17,920 visible pixels directly with a CPU crop at each offset through two full revolutions and one final frame. That checks five hardware scroll wraps, both strip seams and 641 captures, using the framebuffer with no emulator hooks. The ROM stamps a frame ID and the display offset during each visible frame. A guard records the LCD line after the final VBlank update.

`frames.npz` stores the first rotation as `frames`, a (320, 112, 160, 3) uint8 array. `timing.csv` reports each displayed view, including refresh holds and the changed pixels relative to the preceding view. The first change compares the wrap from x = 638 to x = 0. `summary.json` gives the display and change rates in emulated seconds. The diagnostic cartridge is `pan.gbc`.

| Abstract input | Changes per second | Last update line | Mismatched pixels |
|---|---:|---:|---:|
| 240 patterns | 59.7275 | 145 | 0 |
| 512 patterns | 59.7275 | 145 | 0 |
| Solid control | 0 | 145 | 0 |

Each control published one offset per refresh. The last update was within the first two lines of [VBlank](https://raw.githubusercontent.com/gbdev/pandocs/master/src/Rendering.md). Physical hardware remains untested.
