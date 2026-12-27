# v122 · Hangar lighting and depth

The most visible fix is at the courtyard opening. A ray starting exactly on a boundary used to skip that boundary, leaving the camera in the wrong sector. The view could fill with a nearby floor and ceiling. The [projector](../../projector.cpp) now checks the direction of the ray against the two sides of the line. It crosses only when the ray points out of the starting sector. The vertical opening still clips solid steps and closed doors. At (608, 1136) facing 192, the outdoor view improved from 17.04% to 70.86% close.

This is an 8 MiB MBC5 build of the existing cartridge experiment. All shading, ray tracing for the paired views and tile selection happen during the build. The cartridge draws the resulting maps and runs the usual game logic, dynamic doors and actors. The standard GB Studio export remains separate.

## What changed

* [Surface generation](material122.py) separates the blue inset from the stone deck, and gives bronze, steel, olive panels, ribs and computer racks distinct finishes. A bright sector keeps its light at a distance. Exposed metal uses a lower gain across the entire panel so its highlights and seams survive together.
* [Tile selection](build122.py) scores projected colors against the actual five resident RGB555 ramps. It penalizes high-contrast scratches and protects 26,412 cells including door panels, lamps, hazard stripes and liquid edges. Four [spare tiles](grain122.py) add grain or small vents to uniform cells completely covered by the corresponding material. They are excluded from the general pattern search.
* [Palette changes](tint122.py) apply to both renderers. [Relay](grid122.py) also retunes the recessed joints in 268 existing wall strip entries. Both use existing banks and draw routines.
* The [rebuilt cache](results/cache.csv) changes 310,537 cells in 1,335 of 1,336 maps. Encoded maps shrink from 368,600 to 302,639 bytes. The allocator reports 95,508 free bytes. Camera keys, visibility data and dynamic state guards remain unchanged.

## PC comparisons

[123 matched viewpoints](results/views.csv) each contribute 160 × 112 background pixels. Close requires every RGB555 channel to differ by at most two levels. Exact requires all three to match. The first comparison averages PC detail in 4 × 4 blocks. The second resizes the PC image directly. The PC captures serve only as evaluation inputs. No capture or camera-specific artwork is embedded in the material generator.

| [Background comparison](results/accuracy.csv) | v121 close | v122 close | v121 exact | v122 exact | Views at least 50% close |
|---|---:|---:|---:|---:|---:|
| Cached, 4 × 4 | 41.13% | 53.68% | 6.61% | 9.60% | 31 → 71 |
| Cached, direct | 39.35% | 51.54% | 6.40% | 8.05% | 25 → 64 |
| Forced Relay, 4 × 4 | 44.00% | 44.64% | 7.33% | 8.24% | 35 → 36 |
| Forced Relay, direct | 42.19% | 42.99% | 6.98% | 7.34% | 29 → 30 |

All 123 primary views improved on both close measures. With 4 × 4 averaging, [wall agreement](results/surfaces.csv) went from 34.64% to 52.88%, floors from 67.34% to 75.07% and lower walls from 18.18% to 28.01%. Low walls and distant geometry remain weak. The audit uses known cameras and does not measure every possible position or heading.

| Primary view, 4 × 4 | v121 close | v122 close |
|---|---:|---:|
| Stairwell | 69.71% | 81.09% |
| Upper landing | 49.46% | 59.37% |
| Outdoor ledge | 30.09% | 44.33% |
| Oblique wall | 39.85% | 47.37% |
| Entrance | 56.07% | 60.26% |
| Computer room | 57.70% | 59.58% |
| Green walkway | 88.74% | 90.09% |
| Open door | 53.85% | 54.72% |
| Closed door | 57.75% | 58.21% |

Forcing Relay bypasses the paired directory in emulator memory. At 4 × 4, 83 Relay views improved, four tied and 36 declined. Boundary agreement fell from 40.79% to 39.95%. Movement can still switch between the detailed and coarser renderers. The [eight HUD captures](results/hud.csv) matched v121 exactly. Actors, weapon and HUD appear in the gameplay sheet and are excluded from the background scores.

## Trials

The intermediate preview percentages below use a local software decode of the primary maps and the same 123 averaged references. Rounding and protected cells can change the last decimal. The tables above use the linked ROM in PyBoy.

| Trial | Close | Outcome |
|---|---:|---|
| Resident color changes alone, emulated | 41.42% | Modest gain with the status colors preserved |
| Initial relighting and material fit | 45.70% | Recovered the blue inset, but left scratches in the floor |
| Stronger midtones and an edge penalty | 48.08% | Fewer stray lines |
| General dither patterns | 48.28% | Rejected visible square patches on steps and metal |
| Boundary correction and revised panels | 51.26% | Restored openings at zero distance |
| Grain limited to fully covered cells | 51.24% | Kept for legibility on large plain surfaces |
| Brighter finish and wide lamp strips | 52.82% | Lamps still too coarse |
| Narrower lamp strips | 52.81% | Better entrance, overexposed bronze at one oblique angle |
| Per-pixel highlight compression | 53.57% | Rejected loss of seam detail |
| Whole-panel exposure by sector | 53.67% | Retained seams and improved the remaining angle |

For Relay the palette-only trial reached 44.28%. A broader six-family adjustment reached 44.48% but darkened lamps and lost 6.36 points at the stairwell. The adopted metal-panel adjustment reached 44.64%.

## Play and verification

| [Emulated FPS](results/budget.csv) | v121 | v122 |
|---|---:|---:|
| Mean of [12 movement and combat routes](results/timing.csv) | 24.02 | 24.14 |
| Slowest route | 10.95 | 10.95 |
| Combat | 29.07 | 29.86 |
| Firing | 34.64 | 34.44 |
| [Continuous run](results/continuous.csv) | 21.38 | 21.38 |
| Slowest [opening with actors](results/approaches.csv) | 12.86 | 12.86 |
| Slowest [open and walk through](results/walk.csv) | 10.45 | 10.45 |

The 10 FPS check applies to run averages. The offset climb still held a frame for 218 ms. Physical hardware and browser timings remain unmeasured.

The [decoder test](results/check-primary.csv) covers 2,672 returns, eleven deliberate misses and eleven restorations. [Synthetic boundary checks](portal122.py) cover 24 views from both sides, including closed doors, raised steps and reversed wall orientation. [Alias repair](check122.py) compares every output byte with the older implementation using identical atlas inputs. The unadjusted input comparison exposed a changed pattern in VRAM, so the reference gets the same four art tiles before execution. The [nine-map smoke test](results/check-missions.csv) checks firing and queue health. Detailed geometry and timing measurements cover the Hangar only.

## Reproduce

Use the [v121 prerequisites](../apertures/README.md#reproduce) and the local PC reference fixtures. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/relief/run.sh all
```

Use `build` for the linked cartridge alone. The other stages are `check`, `before`, `after` and `report`. The benchmark reuses v121 captures only after verifying hashes and timing rows. Use `force-before` to recapture. Find `relief.gbc`, `highlights.png`, `gameplay.png`, `rooms-native.png`, `pc-native.png` and the full measurements in `Cartridge/build/shared-v90/relief/`. ROMs, images and game data stay local.

The [cartridge](results/builds.csv) and maps reproduced byte for byte. ModRetro verified the final header and exercised forward movement, turning while firing, reversing, opening the map and returning to play.
