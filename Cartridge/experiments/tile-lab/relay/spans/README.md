# Hangar floor, wall and ceiling spans

The experimental cartridge at `Cartridge/build/shared-v90/spans/both.gbc` uses **6.23% fewer raster cycles** than the [tile writer build](../writer/README.md). The six-route average increased from **19.51 to 19.74 FPS**. The largest improvement was on the walkway. Combat still averaged 16.53 FPS.

Press Start for Shared Tiles. The [two builds](results/builds.csv) are 8 MiB MBC5 images. Only the first mission's grid rasterizer in bank 115 and the global checksum changed. The primary backgrounds, other missions' live renderers and regular GB Studio export remain unchanged.

## Gameplay

[Timing](results/timing.csv) counts completed background page flips per emulated second. PyBoy 2.7.0 ran in CGB double speed with both cache layers, game logic, actors, weapon and sound enabled. Six routes start slightly off the primary cache positions. The climb lasts 150 refreshes and the others 300 each. Each route contributes equally to the mean. Physical hardware was not timed.

| Route | Previous FPS | New FPS |
|---|---:|---:|
| Walkway turn | 13.140 | 13.737 |
| Stair climb | 15.131 | 15.529 |
| Computer room fight | 16.525 | 16.525 |
| Reverse | 24.886 | 25.285 |
| Offset turn | 25.882 | 25.882 |
| Curved movement | 21.502 | 21.502 |
| **Six-route mean** | **19.511** | **19.743** |
| Separate continuous run | 22.195 | 22.269 |

At [seven starting angles each](results/headings.csv) for the stairs, walkway and fight, 13 of 21 comparisons improved and seven tied. One combat start at heading 222 fell from 16.525 to 16.126 FPS. The average across these 21 tests rose from 14.866 to 15.055 FPS. The [continuous test](results/continuous.csv) gained one flip in 810 refreshes, during the [final turn while firing](results/controls.csv).

Both standard fights fired 13 shots and held the same playfield for as long as 184 ms. The first ammo drop came at 184 ms instead of 201 ms. The first heading change came at 33 ms instead of 17 ms. The final health was 28 instead of 34. These are time-based input runs and their game states can diverge. Fixed-camera comparisons below control for those differences. The longest repeated playfield stayed at 134 ms on the walkway and 151 ms on the stairs. The [motion recording](results/visible-motion.csv) also measures changes covering at least 1% of the playfield. The longest gap by that measure in [continuous play](results/visible-controls.csv) remained 804 ms.

## Changes and measurements

[Baseline probes](cost96.py) split up 246 forced grid redraws at 123 camera positions, with a second run checking the cycle totals at the original [stage boundaries](results/stages.csv). [Detailed intervals](results/span-costs.csv) include interrupt time. [Fill helpers](results/span-fills.csv) are part of those intervals. [Span lengths](results/span-lengths.csv) count four-pixel bands.

| Work per grid draw | Previous T-cycles | New T-cycles | Saved |
|---|---:|---:|---:|
| Ceiling crossings | 22,362 | 17,921 | 19.86% |
| Floor crossings | 31,402 | 27,180 | 13.45% |
| Terminal walls including adjacent surfaces | 34,547 | 32,874 | 4.84% |
| Entire rasterizer | 160,558 | 150,561 | 6.23% |
| Full grid interval through tile writing | 248,674 | 238,741 | 3.99% |

[Per-draw times](results/profile-draws.csv) improved on 242 of 246 draws. The closed and open door views each took 196 more cycles on both draws. The [204 redraws with multiple height changes](results/profile.csv) saved 5.89% in rasterization and 3.83% overall.

- **Floors.** Sprite support and clipping used about 44% of the original floor time. The [new routines](spans96.asm) project the upper step once and exit early when its edge falls below the display. On-screen steps still write their depth, height and clipping information before any visibility shortcut. A downward step retains the floor texture row through projection. Aligning both ramps to 16-byte rows simplifies each sample address.
- **Sky.** The [linker](build96.py) found 25 distinct strips among the 64 sky columns. It verifies the 28 visible samples for all 256 angles and uses the recovered space for direct pointers, wall data and code. Where a lower far ceiling continues the same sky, the far projection covers both spans. The linker checks that projected height changes monotonically at each depth. The combined draw is disabled while a door is active.
- **Walls.** The renderer checks upper clipping against the current top before reading the second limit. It looks up near-wall joint colors from the texture phase and orientation. Striped fills use paired stores on aligned addresses, with explicit handling for a single trailing band. Both existing caches remain enabled.

## Experiments and regression checks

The [trial log](results/trials.csv) records eight iterations and their ROM hashes. The first floor attempt reused the far height on the near deck. The raw staircase check caught the error at column 0, band 12. Two trials also wrote the wrong half of a stripe on odd lengths. Those three builds were rejected. The selected implementation restores the near height and uses the original low nibble on the last band.

The merged-sky version averaged 19.710 FPS. Inlining the terminal trim and then testing a direct work-page restore cut isolated raster time further, but averaged 19.677 and 19.611 FPS respectively. The selected build kept the existing trim and bank restoration and achieved the highest measured six-route mean. In [separate component tests](results/speed.csv) the floor changes alone averaged 19.578 FPS and the wall and ceiling changes alone averaged 19.511. All three variants matched the same 123 grid backgrounds.

- [Raw projection checks](verify96.py) cover 523 camera and door states with two cold and two stationary draws each. The [combined](results/raw-bands.csv), [floor](results/floor-raw-bands.csv) and [wall](results/wall-raw-bands.csv) builds each matched 1,171,520 bands, 83,680 depth samples and 27,116 active sprite clip records before tile conversion.
- [Direct CPU tests](paint96.py) compared every legal start and length within 28 bands at two aligned addresses, plus 34 trim heights at all 128 depths. All [16,532 cases](results/paint-check.csv) passed, including 7,232 writes spanning a page boundary.
- [Fixed views](results/pixel-parity.csv) matched all 7,203,840 pixels across 394 images. Against the [4 × 4 downsampled PC reference](results/accuracy.csv), the 123 forced grid backgrounds still matched 38.0797% within two RGB555 steps per channel and 2.4996% exactly. The [first-level replay](results/holdout-summary.csv) used 20 primary backgrounds, 1,714 grid draws and zero live fallbacks. Coverage was 100% on this route. All [tile maps, light, depth, clipping and materials](results/holdout.csv) matched.
- [Matched and nearby views](results/equivalence.csv) plus the [door sweep](results/sweep.csv) covered 875 poses. [Live inputs](results/live.csv) matched 299 redraws including 15 during door motion. [All nine missions](results/check-missions.csv) fired five shots each with no queue overflow. The suite also checked [10,520 rays](results/check-rays.csv), [770 displayed maps](results/check-display.csv) and [2,721,950 guarded bytes](results/check-wram.csv). ModRetro validated the cartridge header and ran a separate walk, turn, shoot and reverse sequence through emulator frame 808.

The next thing to measure is the ray projection kernel together with sector record traversal. They consume about 50,124 cycles per grid draw. In the computer room the complete grid draw still takes about 274,950 cycles, so a higher sustained combat frame rate will require gains beyond the surface fills.

## Reproduce

Use the [previous build's prerequisites and local inputs](../writer/README.md#reproduce). Set `PYTHON` to the interpreter with PyBoy 2.7.0, NumPy and Pillow. Put RGBDS and optionally FFmpeg on the path. Run from the repository root.

```sh
Cartridge/experiments/tile-lab/relay/spans/run.sh all
```

The [runner](run.sh) supports `build`, `cost`, `verify`, `check`, `live`, `stages`, `profile`, `components`, `headings`, `compare`, `report` and `video`. A full run reproduces the final build and its component variants. The trial log preserves measurements from earlier exploratory builds. The ROMs, `pc-before-after.png`, `before-after.png`, `motion.mp4` and `controls.mp4` remain local in `Cartridge/build/shared-v90/spans/`.
