# Hangar rasterizer

Use `Cartridge/build/shared-v90/raster/both.gbc` for the optimized cartridge. Press Start for Shared Tiles. This experiment changes the first mission's 20-ray geometry path in ROM bank 115. The [previous build](../posts/README.md), the regular GB Studio export, all 1,336 primary backgrounds and the other missions' live renderers stay intact. Both cartridges use 8 MiB and MBC5.

**Raster time fell 15.38% and the six-route mean rose 5.25%.** Wall and ceiling changes accounted for most of the savings. All tested pictures at the same camera coordinates match the previous cartridge exactly.

## Gameplay

[Gameplay timing](results/timing.csv) counts completed background page flips per emulated second in PyBoy 2.7.0 with sound and CGB double speed. The two cache layers, game logic, actors and weapon are enabled. No physical cartridge was timed.

| Measurement | Before FPS | After FPS | Change |
|---|---:|---:|---:|
| Stair climb | 13.538 | 14.335 | +5.89% |
| Walkway turn | 12.742 | 13.140 | +3.12% |
| Computer room fight | 15.330 | 16.126 | +5.19% |
| Six-route mean | 18.316 | 19.279 | +5.25% |
| Continuous play | 21.753 | 21.974 | +1.02% |

The first three tests start slightly off the primary cache positions. The six-route mean also includes the offset turn, curved movement and reverse routes with equal weights. The climb runs for 150 refreshes and the other five for 300 each. All 21 [paired trials at seven starting angles](results/headings.csv) improved. Across those starts the climb averaged 13.48 to 14.73 FPS, the walkway 12.54 to 13.06 and the fight 15.22 to 15.98.

The [continuous run](results/continuous.csv) gained three flips over 810 refreshes. [Two input segments](results/controls.csv) used only the unchanged primary cache. The most demanding segment, walking forward after turning, rose from 13.54 to 13.94 FPS. These runs can reach different positions at the same elapsed time.

Frame delivery remains uneven. In the isolated controller tests the longest run of identical playfield pixels shrank from 184 to 151 ms on the stairs and grew from 117 to 134 ms on the walkway. It stayed at 184 ms in combat. Both fights fired 13 shots and ended with 34 health. The [recorded motion](results/visible-motion.csv) uses a separate 1% visible-change threshold. The longest gap under that threshold in the [continuous recording](results/visible-controls.csv) remained 804 ms. Neither measure guarantees a minimum frame rate.

## Where the CPU time went

[Stage probes](stages94.py) split 246 forced grid redraws at 123 camera positions into consecutive intervals. Measurements include stalls and interrupts. A second pass timed each redraw without the inner probes. The totals matched for every redraw. Both cartridges processed the same 4,920 columns, 15,884 records and 7,672 ceiling changes.

| [Mean T-cycles per redraw](results/stages.csv) | Before | After | Reduction |
|---|---:|---:|---:|
| Ceiling changes | 36,078 | 22,229 | 38.39% |
| Terminal wall and adjacent surfaces | 42,524 | 34,246 | 19.47% |
| Column finish and depth writes | 16,115 | 11,802 | 26.76% |
| Crossing records and floor tests | 20,264 | 18,831 | 7.07% |
| Floor changes | 31,408 | 31,180 | 0.73% |
| Geometry fetch and projection | 31,334 | 31,416 | −0.26% |
| Raster total including setup, bounds and return | 189,685 | 160,517 | 15.38% |
| [Grid raster entry through final tile write](results/profile.csv) | 284,423 | 255,303 | 10.24% |

The geometry fetch code itself is unchanged. Small timing differences in that interval include the effects of interrupts. Terminal walls, geometry fetch and floors each still cost more than 31,000 cycles per draw. Raster work accounts for about 63% of the measured grid pipeline. The isolated wall interval includes the adjacent floor, ceiling, door or trim work, where needed. Its cost per frame is still the largest inside the rasterizer. The final tile writer outside that interval takes another 46,700 cycles per redraw.

## Changes and experiments

- [Ceilings and walls](walls94.asm) skip an upper face when the farther ceiling is higher and the nearer one has covered its extent. The linker proves the projected Y values are monotonic across all 40 heights at each of 128 depths. An active door retains the original fractional-height calculation. Empty spans exit early. A table compiled from sector flags distinguishes plain, striped and sky ceilings. The sky still uses the exact bearing, and two adjacent sky sectors share a horizon.
- The terminal wall uses the remaining open interval directly. Solid colors keep the original trim checks. Paired colors preserve the phase of the first and last four-pixel bands. The writer checks whether a whole wall is reusable before switching SRAM banks.
- [Ray records](stream94.asm) use ten aligned distance pages and a per-column output pointer. Four direction tables expand the packed material bytes into the existing packer offsets. A separate table stores the 16-bit world depth for each bin. An intermediate portal needs only its distance and sector. The final surface reads its axis and texture coordinate, including when a rising floor closes the opening early.

| [Independent builds](results/speed.csv) | Six routes | Stairs | Walkway | Fight |
|---|---:|---:|---:|---:|
| Previous | 18.316 | 13.538 | 12.742 | 15.330 |
| Ray records and lookups | 18.549 | 13.538 | 12.742 | 15.529 |
| Walls and ceilings | 18.980 | 14.335 | 12.742 | 15.927 |
| Combined | 19.279 | 14.335 | 13.140 | 16.126 |

Every variant matched all 123 fixed grid images. The [development trials](results/trials.csv) record intermediate ROM hashes and gameplay measurements. The first table and clipping trial averaged 18.914 FPS. Inlining upper projection and specializing wall fills reached 19.279 FPS. Disabling the whole-wall cache in that trial shaved about 266 raster cycles but dropped the mean to 19.146 FPS, so the cache stays enabled. Deferring intermediate texture coordinates and using fixed output pointers then reached 19.212 FPS. Grouping sky writes, trimming the paired loop and checking sky eligibility before an SRAM switch brought the final mean back to 19.279 FPS. The final build tied the inline trial's six-route mean with fewer raster cycles and better averages across the additional starting angles. The inline trial won the single standard climb by one flip.

## Verification

- [Pixel parity](results/pixel-parity.csv) found zero changed pixels out of 7,203,840 across 394 fixed images, including 28 with actors and HUD. The [PC comparison](results/accuracy.csv) uses 123 backgrounds at 160 × 112 with the primary directory disabled for the grid test. Agreement with the 4 × 4 downsampled PC reference stayed at 38.0797% within two RGB555 steps on every channel and 2.4996% at exact equality. Only 20 views reached 50% agreement.
- The [first-level replay](results/holdout-summary.csv) kept 100% coverage with 20 exact backgrounds, 1,714 grid draws and zero live fallbacks. All [tile maps, depth, clipping, material and light records](results/holdout.csv) matched. The separate desktop renderer score stayed 60.8662%.
- [Near-step and matched poses](results/equivalence.csv) plus the [independent sweep](results/sweep.csv) covered 875 poses. All 980,000 tile and attribute bytes, 70,000 depth samples and 33,530 sprite clip records matched.
- The [gameplay replay check](live94.py) disables the primary directory in emulator memory for both builds. It captures the candidate's actual states while moving, reversing, shooting, opening a door and turning. A fresh reference state redraws each request. All [296 completed draws](results/live.csv) matched, including nine door heights and 15 draws during door motion. This test covers both moving and stationary camera cache conditions.
- [Directory checks](results/cells.csv) covered 124,050 probes and [primary checks](results/check-wide.csv) exercised all 1,336 entries. [Ray validation](results/check-rays.csv) compared 10,440 projected records with the independent model. [Nine mission runs](results/check-missions.csv) fired five shots each without queue overflow. The tests checked [763 displayed maps](results/check-display.csv) and [2,704,275 guarded bytes](results/check-wram.csv). ModRetro validated the cartridge header and ran a separate start, walk, turn, shoot and reverse test through frame 698.

## Reproduce

Use the [previous experiment's prerequisites](../posts/README.md#reproduce) and local assets. Set `PYTHON` to the interpreter with PyBoy 2.7.0, NumPy and Pillow. Put RGBDS and optionally FFmpeg on the path. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/raster/run.sh all
```

The runner also accepts `build`, `check`, `live`, `stages`, `profile`, `components`, `headings`, `compare`, `report` and `video`. [The linker](build94.py) checks the source hash, patch bounds and non-overlap. [Build hashes](results/builds.csv) identify the two measured cartridges. Local artifacts under `Cartridge/build/shared-v90/raster/` include `pc-before-after.png`, `before-after.png` with actors, `motion.mp4` for the four timed routes and `controls.mp4` for continuous play. Cartridge images, game assets and footage remain local.
