# v116 · Hangar lighting, materials and projection

The [v115](../panels/README.md) grid used similar shades for several surfaces that should read differently, particularly the blue computer cabinets, metal frames and steps. The largest visual improvement came from changing the light levels. The largest remaining CPU cost is projecting grid columns with changes in floor height.

This is the native Shared Tiles experiment. The [build](build116.py) produces an 8 MiB cartridge with the existing controls and save layout. It leaves the separate GB Studio export alone.

## What changed on screen

The [material compiler](finish116.py) revises the RGB555 colors for steel, warm trim, olive walls, blue equipment and sector lighting. Both cache paths use these colors. The Hangar grid also gets 15 new 8 × 8 two-bit patterns in the existing 29 extension slots. Recessed cabinets, door rails, metal seams and riser faces use the same material rules at every camera position. The patterns occupy existing VRAM slots and use the existing draw calls.

When a wall pattern loses its slot, the compiler finds the closest of the 240 base tiles over four orientations by squared ink error. It excludes ink 3 where the status digits share the equipment palette. The two tiles used by the riser lookup stay reserved. Three shades of the metal HUD frame also change because they share a palette with the scenery. The capture test checks exactly which HUD pixels changed.

The [camera comparison](results/views.csv) uses 123 fixed background views with sprites and HUD excluded. Each view has 160 × 112 pixels. A match allows a difference of at most two levels in each five-bit channel after 4 × 4 sampling of the PC image. Exact counts require all three channels to agree. The same views informed the color choices, so these scores measure the tuning set. No PC screenshots are embedded in the cartridge.

| [PC reference](results/accuracy.csv) | v115 | v116 |
|---|---:|---:|
| Grid with primary lookup bypassed | 38.08% | 43.97% |
| Grid, exact RGB555 | 2.50% | 7.31% |
| Grid views reaching 50% | 20 / 123 | 35 / 123 |
| Grid with native PC sampling | 36.83% | 42.21% |
| Primary cache | 36.23% | 40.70% |
| Primary cache, exact RGB555 | 3.66% | 6.48% |
| Primary views reaching 50% | 15 / 123 | 28 / 123 |

Grid agreement rose in 113 views, fell in nine and tied in one. The primary cache improved in 115, declined in four and tied in four. The [surface breakdown](results/surfaces.csv) shows how much the sky contributed. Sky rose from 37.00% to 52.18%, walls from 38.05% to 41.21%, floors from 31.45% to 35.58% and boundaries from 40.48% to 40.92%. Lower walls slipped from 41.64% to 41.31%. Silhouettes still have the grid's 20-column resolution.

| Grid view in the comparison sheet | v115 | v116 |
|---|---:|---:|
| Computer room | 30.14% | 58.38% |
| Closed door | 39.87% | 41.34% |
| Open door | 49.78% | 48.82% |
| Bottom of stairs | 79.88% | 78.83% |
| Upper landing | 50.85% | 52.97% |
| Green walkway | 75.82% | 76.62% |
| Outdoor ledge | 30.37% | 38.13% |
| Entrance | 31.21% | 34.17% |

### Choosing the artwork

The [isolated trials](results/art-trials.csv) all run on the same optimized CPU code. The seven landmarks in this test are the first seven camera fixtures. The sheet also shows an eighth view outdoors.

| Build | Grid match | Seven landmarks | Mean absolute error |
|---|---:|---:|---:|
| v115 artwork | 38.0797% | 51.0786% | 28.7369 |
| Colors alone | 43.9878% | 55.2559% | 28.3614 |
| Patterns alone | 37.9134% | 51.1480% | 28.8672 |
| Colors and patterns, selected | 43.9694% | 55.8745% | 28.3388 |
| Also add ridge highlights | 43.9713% | 55.8729% | 28.3236 |

Dense vents, repeated metal grooves and heavy riser stripes made the lower wall and stair outline harder to read in early tests. The selected version limits those details. It trails color alone by 0.0184 percentage points overall while improving the landmarks and reducing average color error. The [ridge trial](sky116.py) added repeating highlights for a gain of only 0.0019 points, so it stays off. [All twelve routes](results/art-timing.csv) had identical game and frame timing results with the old and new art on the same CPU code.

The [moving replay](results/holdout-summary.csv) compares against the separate desktop projector with its original colors. Agreement there fell from 60.87% to 60.71%, including a drop from 94.65% to 81.37% on the 20 primary hits. All 1,734 sampled draws used a cache, with 1,714 using the grid. Primary tile maps, depth, clipping, material and light indices matched. This sample cannot establish coverage at every possible player position.

## CPU work and pacing

* The [projector](project116.asm) lets the two floor painters return directly to the terminal wall caller. Turn-cache copies test the high bit of each record's fourth byte to detect the last record.
* The [packer](pack116.asm) keeps the SRAM bank register address in DE. A complete cached wall has no marked rows, so the packer can skip its WRAM flag read. Private columns still check the first marked row. The [source check](results/pack-sources.csv) verified 38,280 posts across both builds. The [randomized test](results/pack-check.csv) compared 16,777,216 bytes across 4,096 panels in two WRAM banks.
* Across [246 fixed draws](results/profile.csv), packing fell from 26,726 to 26,358 T-cycles per draw, a 1.38% saving. Raster time fell 0.11%. The complete grid path through the writer fell 0.26%, from 212,297 to 211,752 T-cycles.
* The [individual changes](results/speed.csv) yielded 25.218 FPS for projection and 25.252 for packing on the six grid routes. A [39-setting sweep](results/schedules.csv) moved the extra command cutoff from scanline 94 to 96, keeping the other v115 cutoffs. The combined build averaged 25.285 FPS. [Missed blanking intervals](results/queue-checks.csv) fell from 18 to 14 over twelve routes. No queued page missed more than one interval.

| [Completed screen updates per second](results/timing.csv) | v115 | v116 |
|---|---:|---:|
| [Continuous controls](results/continuous.csv) | 26.841 | 26.914 |
| Six primary routes, mean | 33.215 | 33.215 |
| Six grid routes, mean | 25.285 | 25.285 |
| Grid computer fight | 21.104 | 21.104 |
| Grid walkway | 19.113 | 19.312 |
| Grid stairs | 20.307 | 20.307 |
| Grid reverse | 31.656 | 31.456 |

Continuous play gained a single completed frame in 810 refreshes. Ten of twelve routes tied. The [21 nearby headings](results/headings.csv) averaged 20.089 FPS, up from 20.042. The worst hold there remained 134 ms. [Motion](results/visible-motion.csv) and [continuous input](results/visible-controls.csv) results separately count frame changes covering at least 1% of the playfield. The [frame trace](results/frames.csv) still shows about 161,000 projection T-cycles on the stairs and 148,000 on the walkway. Removing work from those multi-height columns remains the main opportunity.

## Checks and reproduction

The [CPU-only build](results/cpu/builds-scores.csv) uses the new schedule with v115 art. All [394 matched captures](results/cpu/pixel-parity.csv) stayed pixel-identical. The [final build](results/builds.csv) allows the [intended art differences](results/art-changes.csv). All four new binaries matched v115 on [2,092 geometry draws](results/raw-bands.csv), including 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples.

The final cartridge passed [5,220 replayed input ticks](results/input-checks.csv), [11,840 rays](results/check-rays.csv) and [877 display pages](results/check-display.csv). [All nine missions](results/check-missions.csv) fired five shots each without input overflow. ModRetro validated the cartridge. A separate PyBoy 2.7 session checked forward and reverse movement, turning, three rounds fired and opening and closing the map. The brief white map transition flash remains. Physical hardware was not tested.

Follow the [v115 prerequisites](../panels/README.md#reproduce) and set `PYTHON` to the interpreter with the emulator and benchmark dependencies. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/chroma/run.sh all
```

Use `build` for cartridges only. The [runner](run.sh) also exposes `pack`, `schedules`, `isolate`, `parity`, `verify`, `scores`, `replay`, `time`, `controls` and `report`. Run `video` with FFmpeg after gathering the measurements. The outputs live in `Cartridge/build/shared-v90/chroma/`. Launch `both.gbc` and press **Start** for Shared Tiles. The folder also contains `pc-before-after.png`, `motion.mp4` and `controls.mp4`. Only code, documentation and numerical measurements are tracked.
