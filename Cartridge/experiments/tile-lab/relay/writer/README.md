# Hangar tile writer

The first mission's grid renderer spends **14.3% fewer cycles writing tiles**. The complete grid draw takes **2.6% fewer cycles**. In gameplay, six routes averaged **19.51 FPS**, up from **19.28** on the [previous cartridge](../raster/README.md). The biggest gain was on stairs. The walkway still runs at 13.14 FPS in the standard test.

The experimental build is `Cartridge/build/shared-v90/writer/both.gbc`. Press Start for Shared Tiles. Both [measured cartridges](results/builds.csv) use 8 MiB and MBC5. The change is confined to bank 118 and the global checksum. It leaves the primary backgrounds, the other missions' live renderers and the standard GB Studio export unchanged.

## Gameplay

[Timing](results/timing.csv) counts completed background page flips per emulated second in PyBoy 2.7.0 with CGB double speed, sound, both cache layers, actors, weapon and game logic active. The six routes start off the primary cache positions. The climb runs for 150 display refreshes, each other route for 300. The mean weights each route equally.

| Test | Previous FPS | New FPS |
|---|---:|---:|
| Stair climb | 14.335 | 15.131 |
| Computer room fight | 16.126 | 16.525 |
| Walkway turn | 13.140 | 13.140 |
| Offset turn | 25.484 | 25.882 |
| Curved movement | 21.701 | 21.502 |
| Reverse | 24.886 | 24.886 |
| **Six-route mean** | **19.279** | **19.511** |
| Separate continuous run | 21.974 | 22.195 |

Curved movement lost one flip. The climb and fight gained two each. Both fights fired 13 shots and ended with 34 health. At [seven starting angles](results/headings.csv) for each of the three demanding routes, 15 of 21 pairs improved and six tied. The climb averaged 14.73 to 15.07 FPS, the fight 15.98 to 16.33 and the walkway 13.06 to 13.20.

The [810-refresh run](results/continuous.csv) gained three flips, from 298 to 301. In its [five input segments](results/controls.csv), the first two used the unchanged primary cache and tied. The remaining three each gained one flip. Elapsed-time comparisons can show different poses because the game is advancing during capture.

Frame pacing still needs work. The longest repeated playfield in each standard test held at 151 ms on the stairs, 134 ms on the walkway and 184 ms in combat. A separate [video measurement](results/visible-motion.csv) counts changes affecting at least 1% of the playfield. The longest gap by that measure stayed at 804 ms in the [continuous clip](results/visible-controls.csv). Neither test establishes a minimum frame rate. No physical cartridge was timed.

## Why the writer was expensive

The writer turns 280 intermediate surface tags into tile IDs and color attributes. [Entry and return probes](tags95.py) measured 246 forced grid draws at 123 cameras. Detailed probes on the previous build reproduced each duration from the two outer hooks. [Static surfaces and walls](results/writer-costs.csv) accounted for 53.5% of writer time before counting row advances or column setup. Of [4,920 columns](results/writer-columns.csv), 1,264 were walls from top to bottom. Those columns alone held 56.2% of all wall cells. Only 558 columns needed a shade calculation for an edge.

[The assembly](writer95.asm) now does the following.

- A solid wall at the top enters a short sequence of wall writes. Each remaining cell must still have a tag in 66–120. A failed check restores the strip index and restarts the ordinary reader at that cell. This preserves narrow openings, changes in height and special surfaces within a column.
- Rows are visited in the order 0, 1, 3, 2, 6, 7, 5, 4, 12, 13, 9, 8, 10, 11. Each step changes a single address bit. Texture phase, projection and palette still use the actual screen row. The [row counts](results/writer-rows.csv) and [tag frequencies](results/writer-tags.csv) guided the branch order. Frequent lower joins and projected floors get short paths with the general case retained.
- [The linker](build95.py) rotates depth and strip lookup indices together so the texture coordinate already occupies the right bits. The writer computes edge shading only on demand. Lower floors write the color attribute while its address is still selected. The ROM layout keeps the join tables, wrapper and all 36 material offsets intact.

### Experiments

The [development log](results/trials.csv) records the intermediate ROM hashes. The first two versions reduced isolated cost but lost ground in gameplay. The last version had the lowest writer cost and highest six-route mean.

| Cumulative changes | Writer cycles per draw | Mean FPS |
|---|---:|---:|
| Previous build | 46,700 | 19.279 |
| Reorder rows, defer edge shade and shorten floor writes | 43,911 | 19.212 |
| Add checked wall runs | 42,121 | 19.246 |
| Reorder common branches and shorten exits | 40,765 | 19.378 |
| Rotate lookup indices and simplify column setup | 40,024 | 19.511 |

The [component comparison](results/speed.csv) also builds the two optimization groups separately on the same revised assembly. With the new dispatch enabled alone, the mean was 19.412 FPS. The lookup and shading group alone reached 19.378 FPS. All three variants matched 123 grid backgrounds. The lookup variant won the standard walkway by one flip.

[Per-draw measurements](results/profile-draws.csv) show the writer got faster on 245 of 246 draws. The second entrance draw took 96 more writer cycles. The [complete grid interval](results/profile.csv) fell from 255,303 to 248,674 cycles on average, including interrupts and bank switching. The 204 draws with multiple height changes saved 14.59% in the writer and 2.61% overall.

[Rasterization](results/stages.csv) still costs about 160,558 cycles per draw, nearly 65% of the total. The next opportunity is to reduce work shared by the wall and floor spans, which together cost about 65,950 cycles. Raster code stayed identical in this experiment. Small timing shifts there include interrupts that land at different points in a draw.

## Verification

- [Writer checks](verify95.py) compared the old and new routines on an emulated CPU in both WRAM banks. All [4,483 panels](results/writer-check.csv) passed, including 246 captured from the game, every tag, 134 join indices, 128 deck positions, 32,768 material/face/phase combinations and exits at each of the 13 possible wall checks. The comparison covers 2,510,480 output bytes and 15,847,405 guard bytes. It excludes the old shade scratch byte at `$D47C`. The [dispatch](results/dispatch-writer-check.csv) and [lookup](results/lookup-writer-check.csv) builds passed the same tests.
- [Fixed-camera comparisons](results/pixel-parity.csv) found zero changed pixels among 7,203,840 across 394 images, including 28 with actors and HUD. The [PC comparison](results/accuracy.csv) used 123 forced grid backgrounds at 160 × 112. Against the 4 × 4 downsampled reference, 38.0797% of pixels were within two RGB555 steps on each channel and 2.4996% matched exactly. Only 20 views reached 50% agreement. Visual fidelity is unchanged.
- The [first-level replay](results/holdout-summary.csv) used 20 primary backgrounds and 1,714 grid draws with zero live fallbacks. All [1,734 tile maps and depth, clipping, material and light records](results/holdout.csv) matched. Coverage refers to this route. Desktop renderer agreement stayed at 60.8662%.
- [Matched and nearby poses](results/equivalence.csv) and [additional samples](results/sweep.csv) covered 875 poses. All 980,000 tile and attribute bytes, 70,000 depth samples and 33,530 sprite clip records matched. [Live input replay](results/live.csv) checked 297 draws against the previous writer, including nine door heights and 15 draws during door motion.
- [Directory probes](results/cells.csv) covered 124,050 cases. The tests also checked [1,336 primary entries](results/check-wide.csv), [10,460 projected rays](results/check-rays.csv), [767 displayed maps](results/check-display.csv) and [2,711,345 guarded bytes](results/check-wram.csv). [All nine missions](results/check-missions.csv) fired five shots each with zero queue overflow. ModRetro validated the header and ran a separate walk, turn, fire and reverse test through emulator frame 698.

## Reproduce

Use the [raster experiment prerequisites](../raster/README.md#reproduce) and local game files. Set `PYTHON` to an interpreter with PyBoy 2.7.0, NumPy and Pillow. Put RGBDS and optionally FFmpeg on the path. Run from the repository root.

```sh
Cartridge/experiments/tile-lab/relay/writer/run.sh all
```

For a shorter test, run `build`, then `verify` and `time` separately. The [runner](run.sh) also supports `tags`, `check`, `live`, `stages`, `profile`, `components`, `headings`, `compare`, `report` and `video`. The build checks the previous cartridge hash before patching. The combined ROM, `pc-before-after.png`, `before-after.png`, `motion.mp4` and `controls.mp4` stay local under `Cartridge/build/shared-v90/writer/`. The repository contains source and numeric results.
