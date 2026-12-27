# Hangar sector crossings and enemy sight

The [v99 cartridge](results/builds.csv) raises the six-route mean from **20.21 to 20.44 FPS**. Enemy sight checks cost 61% fewer cycles on the walkway and 79% fewer in the computer fight. The rest of the frame still limits those scenes to about 15 and 17 FPS respectively.

Use `Cartridge/build/shared-v90/crossings/both.gbc` and press **Start** for Shared Tiles. The [linker](build99.py) patches the [v98 frame timing build](../frames/README.md). The new sight test in bank 238 applies across the episode. The drawing changes in bank 115 apply to Hangar's secondary grid. Both builds use 8 MiB MBC5 cartridges. The regular GB Studio export, assets, input code and publication schedule remain unchanged. All timing is from PyBoy 2.7.0 in CGB double speed. There was no physical cartridge timing.

## Gameplay

[Gameplay FPS](results/timing.csv) counts completed background page flips per emulated second. Weapons, actors, audio and both cache layers are on. The stair test runs for 150 LCD refreshes, the others for 300. The mean weights each route equally. The [continuous test](results/controls.csv) runs for 810 refreshes without resetting the camera.

| Test | v98 FPS | v99 FPS |
|---|---:|---:|
| Offset turn | 26.280 | 26.280 |
| Curved movement | 22.099 | 21.900 |
| Reverse | 25.683 | 25.683 |
| Computer room fight | 16.724 | 17.321 |
| Walkway turn | 14.534 | 15.131 |
| Stair climb | 15.927 | 16.326 |
| **Six-route mean** | **20.208** | **20.440** |
| Seven angles, fight | 16.639 | 17.094 |
| Seven angles, walkway | 14.477 | 15.046 |
| Seven angles, stairs | 16.098 | 16.383 |
| **21-start mean** | **15.738** | **16.174** |
| Continuous play | 22.564 | 22.711 |

Curved movement lost one page flip over 300 refreshes. The [angle sweep](results/headings.csv) covers the three harder scenes, including their standard starts. Eighteen improved and three tied. Counting visible playfield changes above the HUD, the 21-start mean rose from 15.577 to 15.994 FPS. The standard stair run got one more background flip but still measured 15.529 visible changes per second. The longest unchanged view across the six routes remained 167 ms.

## What changed

### Visibility through openings

The [sight routine](think99.asm) keeps the same sampled path through the level. On a transition it compares the higher floor with the lower ceiling. It updates only the slope bounds affected by a height change. Both endpoints must be within the same 1,024-unit sector window, so the sample count fits in seven bits. A short multiply followed by integer division replaces the general wide arithmetic. The signed calculation retains truncation toward zero and the final 16-bit conversion.

| [CPU T-cycles per call](results/think-checks.csv) | v98 | v99 |
|---|---:|---:|
| Controlled opening loop, 1,704 tests | 131,423 | 24,596 |
| Whole sight test on the walkway, 31 calls | 79,686 | 31,055 |
| Whole sight test in combat, 13 calls | 54,186 | 11,302 |

The [test harness](verifythink99.py) runs both cartridges against an independent model. It checks the visibility decision, stopping index and both slope limits, including signed extrema, overflow, sealed sectors and sample counts from 1 through 64. The controlled tests include deliberately long traces. The gameplay rows measure the full sight routine in normal play.

### Floors, sky and column output

The [moving camera probe](results/crossings.csv) counted 3,176 boundaries on the baseline walkway where just the floor changed. The [grid code](grid99.asm) now records the floor edge inside the rise and drop paths. A rise can save the active WRAM bank in a register because the near floor is already on the stack. It still records the edge before visibility rejection so sprites can be clipped correctly.

A sky-to-sky transition with a lower far ceiling and no moving door now goes straight to the known sky painter after projection and clipping. Other transitions retain the general path. The final column routine keeps the column index and material page in registers while writing the two depth samples and the texture metadata. The linker checks the 256 sky pointers before reusing space freed in the earlier sky table work.

| [Mean T-cycles per fixed grid draw](results/stages.csv) | v98 | v99 | Saved |
|---|---:|---:|---:|
| Floor crossings | 27,402 | 26,533 | 3.17% |
| Ceiling crossings | 18,059 | 17,318 | 4.10% |
| Column output | 11,710 | 10,922 | 6.73% |
| Rasterizer | 143,833 | 141,444 | 1.66% |
| [Grid through tile writing](results/profile.csv) | 231,867 | 229,522 | 1.01% |

The 246 fixed redraws cover 123 matched views and include interrupt time. The [full gameplay profiles](results/frames.csv) account for complete intervals between flips. Walkway simulation dropped from 126,109 to 101,900 cycles per frame. Combat simulation dropped from 61,315 to 52,836.

## Trials and tradeoffs

- [Separate builds](results/speed.csv) averaged 20.274 FPS with drawing alone and 20.274 with sight alone. Together they reached 20.440. The number of completed frames is sensitive to when a drawing interval ends relative to VBlank.
- The [component trials](results/trials.csv) use `edges` for ledge recording, `sky` for the upper span shortcut, `publish` for writing column metadata and `think` for enemy sight. The selected build uses all four. The `records` variant changed how boundary data was read. That variant tied the six-route mean but slipped from 16.174 to 16.155 FPS in the [heading comparison](results/angles.csv) and missed one more refresh over 12 routes.
- The [extra copy trial](results/extra.csv) exchanged source and destination registers for sky and ramp copies, using a byte increment on aligned sources. Its combined result fell to 20.341 FPS and a finished page waited up to two extra refreshes. Neither rejected change is in the selected build.

## Checks

- [Moving column checks](crossings99.py) reconstructed 9,786 sprite clipping entries from raw rays across 11,558 completed columns of the new build. The height, depth and projected row matched the live WRAM lists. [Pre-pack comparisons](results/raw-bands.csv) matched 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples. The [door sweep](results/sweep.csv), [320 live redraws](results/live.csv) and [25,760 fixed rays](results/records.csv) passed.
- All [394 fixed views](results/pixel-parity.csv) matched v98 pixel for pixel. The [PC comparison](results/accuracy.csv) remained at 38.0797% within two RGB555 steps per channel and 2.4996% exact across 123 forced grid views with a 4 × 4 downsampled reference. All [1,734 replay maps](results/holdout-summary.csv) matched. The primary cache handled 20 and the grid handled 1,714. The 100% coverage figure applies to the recorded replay.
- [Identical command replay](results/input-checks.csv) matched position, yaw, HP, ammunition, objects and both projectile arrays at all 5,165 simulation ticks over 30 starts. The refresh-driven runs also ended at matching health in every pair.
- [Queue checks](results/queue-checks.csv) verified all 1,304 complete page uploads and 733 deferred pages. Extra display refreshes while waiting to publish a finished page fell from 29 to 16 across 12 routes. The maximum remained one extra refresh. Every observed page switch occurred on lines 146–151 in VBlank.
- [All nine missions](results/check-missions.csv) fired five shots apiece without command overflow. Tests checked [787 display maps](results/check-display.csv) and [2,785,580 guarded bytes](results/check-wram.csv). ModRetro validated the header and ran a separate movement and shooting sequence through emulator frame 808.

## Remaining cost

The grid rasterizer still took about 160,000 cycles per walkway frame and 181,000 on the stairs. Terminal walls and their adjacent planes were the largest remaining [fixed-view raster stage](results/stages.csv) at 32,786 cycles. The next experiment should split wall color selection, reuse checks, adjacent surface painting and trim to find which work can be skipped on partially occluded walls.

## Reproduce

Use the [v98 prerequisites](../frames/README.md#reproduce). Put RGBDS and FFmpeg on the path and set `PYTHON` to the interpreter containing PyBoy, NumPy and Pillow. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/crossings/run.sh all
```

The [runner](run.sh) can also build separately and run `crossings`, `thinkcheck`, `frames`, `queuecheck`, `inputscheck`, `components`, `headings`, `compare` and `video`. The pilot logs preserve intermediate runs. ROMs, the comparison sheet and the two videos stay local under `Cartridge/build/shared-v90/crossings/`.
