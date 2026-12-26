# CGB background transfer benchmark

This diagnostic measures how fast a Game Boy Color can display *prepared* views. The ROM only changes tile maps and optionally uploads up to 56 patterns. It has no geometry calculations, input, camera lookup, sprites, audio, collision or gameplay. It uses both VRAM banks for background tiles and all eight background palettes. Adding other systems would consume some of that space and time.

With RGBDS on PATH, run the following commands from Cartridge using the project's PyBoy interpreter.

```sh
python experiments/tile-lab/transport/bench.py input.npz build/tile-lab/transport/run
python experiments/tile-lab/transport/selfcheck.py
```

## Inputs

| Array | Type | Shape | Meaning |
|---|---|---|---|
| maps | uint8 | N × 2 × 14 × 20 | Tile IDs then attributes. Bits 0–2 choose a palette, bit 3 the VRAM bank and bits 5–6 the horizontal and vertical flips. |
| tiles | uint8 | T × 16 | 1–512 resident Game Boy 2bpp patterns, low bitplane first on each row. Pattern 256 starts VRAM bank 1. |
| palette | little-endian uint16 | 8 × 4 | RGB555, red in the low five bits. |
| extra (optional) | uint8 | N × K × 16 | Replace the last K patterns every frame for K from 0 to 56. These slots remain reserved even if the input includes all 512 resident tiles. |

The harness streams from 16 KiB MBC5 ROM banks, with no frame spanning a bank boundary. The native map stride is 32 bytes. A 20 × 14 view and attributes occupy 896 bytes after padding. The compiled ROM starts at the first view and loops automatically.

| Replacements | Static slots | Replaced slots | Bytes/view | Views per bank | Max views in 511 banks |
|---:|---:|---:|---:|---:|---:|
| 0 | 512 | None | 896 | 18 | 9,198 |
| 32 | 480 | 480–511 | 1,408 | 11 | 5,621 |
| 56 | 456 | 456–511 | 1,792 | 9 | 4,599 |

## Measurement

`bench.py` independently decodes every input tile, attribute and palette and compares all 17,920 RGB pixels per frame with the PyBoy screen in the top 112 lines. It also verifies the first frame after looping. The LCD changes map pages every VBlank. One-based frame IDs stamped during active display identify completed views separately from the next page selection. Emulated time uses 4,194,304 dots per second divided by 70,224 dots per refresh. A visible change requires at least one changed RGB pixel, including the last-to-first transition. Repeated images contribute elapsed time. Sound emulation is disabled.

The output directory contains `transport.gbc`, `frames.npz` (array `frames` of N × 112 × 160 × 3 uint8), `timing.csv` and `summary.json`.

The installed PyBoy GDMA path copies data without charging CPU cycles. A separate timing estimate checks that the bulk transfers fit. [Pan Docs on VRAM DMA](https://raw.githubusercontent.com/gbdev/pandocs/master/src/VDMA.md) gives 16 double-speed M-cycles per 16-byte block. [LCD timing](https://raw.githubusercontent.com/gbdev/pandocs/master/src/Rendering.md) allows 4,560 dots, or 9,120 double-speed T-cycles per VBlank. Bank changes occur outside VBlank. Between detecting line 144 and publishing the page, the CPU executes up to three transfer setups of at most 112 T-cycles each, plus polling latency, page selection, register saves and the overrun check. The estimate reserves 1,200 T-cycles for that work including transfer startup margin. The 56-pattern path writes bank 1 from $8C80 through $8FFF in VBlank. It checks STAT mode 1 after publication because LY can read zero during the final VBlank line.

| Display data | GDMA blocks | GDMA T-cycles | With margin | Available |
|---|---:|---:|---:|---:|
| Maps | 56 | 3,584 | 4,784 | 9,120 |
| Maps + 32 patterns | 88 | 5,632 | 6,832 | 9,120 |
| Maps + 56 patterns | 112 | 7,168 | 8,368 | 9,120 |

The 56-pattern self-check also builds a PyBoy-only control with 1,804 NOPs added before publication, consuming 7,216 T-cycles to model the missing stalls plus 16 T-cycles per transfer. The standard benchmark always builds the unpadded ROM. Never flash the padded test binary, since a physical CGB already charges the stalls. Physical hardware timing remains unverified. The figures only describe the cost of transferring a fully prepared display list.

## Abstract controls

RGBDS 1.0.4 and PyBoy. All seven self-checks published one page per refresh, verified the loop and produced zero mismatched pixels.

| Frames | Extra patterns | Case | Visible changes/s |
|---:|---:|---|---:|
| 1 | 0 | Constant screen | 0.00 |
| 127 | 0 | Random maps, flips and colors | 59.73 |
| 127 | 32 | Random maps with replacements | 59.73 |
| 127 | 56 | All replacements visible with adjacent static tile 455 | 59.73 |
| 127 | 56 | Same control including simulated DMA stall | 59.73 |
| 256 | 0 | Pairs of duplicate frames | 29.86 |
| 2,818 | 32 | Cross MBC5 bank 255 into 256 and 257 | 59.73 |
