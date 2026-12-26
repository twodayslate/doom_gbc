# Can an 8 MiB cartridge display the desktop projection?

Yes, at each stored camera pose. In PyBoy the diagnostic ROM reproduced every LCD pixel of the interactive desktop projector at 21 poses, including the foreground and HUD. During a normal walk from spawn, none of 37 draws hit those entries. The shipped renderer stays unchanged.

## Where the detail goes

Both paths use 240 shared 8×8 patterns and five palettes. The cartridge samples 20 horizontal positions across the view and builds 28 bands four pixels high. Each tile starts with two material codes. After the detail passes, the final 6,144-byte lookup receives a tile ID, bank and palette, with flips applied to the result. Different stair edges and diagonals can already have the same inputs by then.

The [desktop projector](../projector.cpp) samples the world at 320×224 before choosing tiles for the 160×112 playfield. This gives it more evidence about where a surface ends inside a tile. The [interactive player](../play.py) uses the current view. The recorded video also smooths across future frames, so an exact match to the interactive player can differ from the recording.

## Store complete background maps

[probe.py](probe.py) bakes the seven comparison poses plus 14 consecutive headings at spawn. It stores only tile IDs and attributes, 20 × 14 × 2 = 560 bytes per view. The maps occupy 11,760 bytes. Two sector snapshots add 340 bytes. All 12,100 bytes fit in the 12,504-byte tail of bank 498. The 252-byte directory and [230-byte routine](probe.asm) reuse two unused lookup pages in bank 249 of this particular build.

The routine runs after the native geometry pass. It checks the level, coordinates, heading, sector, eye height, a door height and all 85 floor and ceiling pairs. A hit copies two map planes and restores the projection's neutral light ramp. A miss uses the original shared lookup. Native geometry still supplies occlusion for live actors. Collision, weapon, HUD, enemies and sound continue to run on the emulated cartridge.

All 21 full 160×144 screens matched the interactive projection exactly. In a separate 123-view background test, seven matched the projector and all 116 other views matched stock v90. Changing an off-camera floor or ceiling, door height, heading or coordinate also rejected the cached view. Restoring the value re-enabled it.

### Cost in play

Each controller run starts at spawn with sound enabled for 300 display refreshes. Visible FPS counts LCD changes. World FPS counts scene updates. A separate instrumented replay counted hits and had to reproduce the uninstrumented metrics.

| Held input | Hits / draws | Visible FPS, v90 → trial | World FPS, v90 → trial |
|---|---:|---:|---:|
| Right | 6 / 113 | 22.50 → 22.50 | 22.70 → 22.50 |
| Up | 0 / 37 | 8.36 → 8.16 | 7.57 → 7.37 |
| Right + fire, 13 shots | 6 / 90 | 18.12 → 17.72 | 18.12 → 17.72 |

Forcing 140 redraws across 14 stored headings gave 11.565 world FPS in both builds. Forcing misses gave 12.924 → 12.747. These short emulator runs show no speed gain from replacing only the last stage. They do not measure physical hardware or whole-level performance.

The v90 upper banks have 321,695 bytes of fragmented slack. At most 507 whole uncompressed maps fit if each stays in one bank, before indexing and state checks. The [earlier grid](../README.md) has 7,594 positions. At 256 headings, those maps would take 1,088,675,840 bytes before depth and door variations.

## Try reusable material mappings

[train90.py](train90.py) pairs 1,734 v89 route draws with desktop tile choices. [general.py](general.py) excludes exact test coordinates and headings from the fit. It changes 262 entries in the original table and checks the result in PyBoy. Two offline variants also consider the vertical screen region or four flags for different neighboring materials. They use the same tile library. Their listed sizes assume dense tables.

Across the 123 matched Hangar backgrounds, the PC reference is averaged in 4×4 blocks then resized to 160×112. A pixel matches when every RGB555 channel is within two steps. The edge column uses pixels whose 3×3 neighborhood crosses a PC surface boundary. The metric measures color agreement near edges, so lighting affects it too. Actors, gun and HUD are excluded.

| Method | PC overall | PC edges | Interactive projection |
|---|---:|---:|---:|
| v90 cartridge | 31.78% | 30.01% | 32.37% |
| Desktop projection | 36.24% | 42.11% | 100% |
| Cartridge with 21 stored views, 7 hits here | 31.62% | 30.35% | 35.14% |
| Refit, 6 KiB | 25.58% | 29.74% | 47.81% |
| Four screen regions, 24 KiB, simulated | 24.97% | 31.14% | 47.66% |
| Neighbor differences, 96 KiB, simulated | 26.25% | 30.93% | 47.44% |

Only 12 stock views and 15 desktop views reach 50% agreement with the PC reference. The projected stairs have more distinct treads and the computer room shows converging floor stripes. The toxic walkway loses contrast at the ledge under the enemy. The refits favor desktop colors at the expense of PC agreement. None justify replacing the current default.

The next test should preserve projected heights and slopes before the material lookup. A small set of reusable edge patterns could serve multiple camera positions, with live depth and door tests. Score edge continuity and ledge contrast in motion as well as color agreement.

## Reproduce locally

From Cartridge, run `PYTHON=python3 sh experiments/tile-lab/mapping/run.sh` using Python with PyBoy 2.7.0, NumPy and Pillow. The experiment also uses RGBDS and clang++. It needs the following local inputs.

- `build/shared-v90/native.gbc` and its adjacent `.debug/symbols.noi`. The diagnostic patches absolute addresses, so it checks the v90 SHA-256 in [probe.py](probe.py) before patching a copy.
- `build/graphics-v89/textured-play-v89.gbc` for the earlier route in [record_hangar.py](../../../tests/record_hangar.py).
- `build/optimization-lab/round4/geometry-fixture.wad` and the local PC captures and surface labels used by [the pixel audit](../../pixel-audit/frames.py).

Open `build/shared-v90/mapping/compare.html` for a self-contained slider. The same directory contains the emulator captures, comparison sheets, arrays and diagnostic ROM. All generated files stay local.
