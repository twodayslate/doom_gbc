# Shared Tiles in motion

These measurements compare the live cartridge at c481bc6 with the linked build in [visual.csv](results/visual.csv). Both use the normal title-screen default, native CGB drawing and sound emulation. The separate 815-camera research ROM is outside this comparison. The new cartridge still occupies 8 MiB. The changes use the current camera, scene and materials across all maps.

## Moving with the same controls

| Test | Before | Direct writer | Writer and geometry |
|---|---:|---:|---:|
| Opening walk, 120 refreshes | 11.95 | 12.94 | 12.94 |
| Walk, 150 refreshes | 12.34 | 13.54 | 13.94 |
| Walk, 300 refreshes | 7.57 | 8.16 | 8.36 |
| Start of stairs, 120 refreshes | 11.45 | 11.95 | 11.95 |
| Stairs, 150 refreshes | 11.55 | 12.34 | 12.34 |
| Stairs, 300 refreshes | 6.97 | 7.37 | 7.57 |
| Turn | 22.90 | 24.69 | 24.69 |
| Turn and fire | 18.12 | 21.90 | 22.10 |
| Computer room combat | 12.74 | 13.94 | 13.94 |
| Walkway turn | 10.15 | 11.15 | 11.15 |
| Forward and turn | 16.33 | 17.92 | 18.32 |
| Back and turn | 18.12 | 20.31 | 20.31 |

[World FPS](results/timing.csv) counts background page changes per second in PyBoy at the emulated LCD rate. A second run checks for the same counts and an empty overflow flag. Each test starts at the same camera and holds the same buttons. Faster builds can sample different poses. The 300-refresh walks include reaching obstructions, so compare those separately from open movement. These are short samples. A difference of one page in the longer tests is about 0.20 FPS. Stationary scenery can stay on screen without a redraw.

The [position trace](results/travel.csv) explains the low five-second rates. Both games reach the same final coordinates. In the new build the walk stops on refresh 164 and the climb stops on 177. The last pages arrive at 165 and 180. For direct comparison, the additional 150-refresh window uses the first 2.51 seconds for both builds, before either reaches the wall. It includes all holds in that interval. The position trace also reports FPS through each individual run's last movement.

## What changed

**Tile conversion.** The previous renderer wrote an intermediate floor, then looked up a tile number and attribute separately for every cell. The new writer combines both lookups and reads the deck code directly on the eight outside rows. Two middle rows retain a horizontal flip. The other four middle rows need neither deck codes nor flip handling. [The generator](../pairs.py) checks for conflicting source combinations and emits 17 aligned 256-byte pages. The cartridge table shrank from 6,144 to 4,352 bytes. The complete writer and table occupy 5,120 bytes including alignment, down from 6,203. The dense table remains the offline reference. An earlier version missed tile 148 on a dry floor beside liquid. Including every visible column of every floor phase fixed it.

The middle column uses an isolated in-place experiment on the old executable with the new writer and shading. Only Shared Tiles is valid in that control. The final linked project retains the original floor path for other modes.

**Geometry.** [Three trials](results/grid_trial.csv) moved the crossing table setup out of the per-intersection path (A), reused the projected support edge for clipping and drawing a step (B), and reused the wall tangent and simplified projection indexing (C). B helped most on the climb. The individual geometry trials moved some routes down by one page. Most of the combined gain came from eliminating the extra floor and lookup work. [The final profile](results/profile.csv) still attributes 46.31% of the opening walk and 41.01% of the initial climb to live geometry. The banked-call profiler charges helper calls and interruptions to the active function.

**Cross-frame reuse trial.** [The offline model](reuse_rays.py) tested skipping a sequence of crossings with no sector change. It keyed the first strides by cell, heading quadrant, sector and resident grid. A 64-slot table with four steps hit 15,761 of 33,191 rays on a separate recorded route. Of those hits, 8,044 came from another position. No stale hits appeared in the sample. Each skipped step removes at most 28 clocks. Across 20 rays this saves about 1,064 clocks per draw before any lookup, validation or pointer adjustment. That is under 1% of the geometry budget. The simulated cache stays out of the game. [Policy and stride sweep](results/reuse_rays.csv)

**Shading.** The offline tile matcher now scores changes between adjacent pixels and favors straight edges on flat source rows and columns. It preserves the material's own ramp and protects warning highlights and liquid tiles. Neutral, steel and brown surfaces were [tested individually](results/shade.csv). The complete change updated 630 dense mappings and cost no world frames on the ten input tests in isolation.

| 123 background views | Before | After |
|---|---:|---:|
| Within two RGB555 levels per channel | 31.68% | 34.18% |
| Same test at boundaries | 29.94% | 33.36% |
| Exact RGB555 | 1.50% | 1.69% |
| Views reaching 50% agreement | 12 | 17 |

These cameras guided the tuning. The comparison uses the existing 4×4 downsampled PC references and excludes actors, weapon and HUD. The numbers describe development progress and leave a substantial gap to the reference.

## Verification and remaining limits

* [The moving comparison](results/verify-lanes.csv) sampled the linked build under held controls, changing directions, climbing, operating a door and firing. Each of 252 draws was replayed through a fresh copy of the older renderer with the new shading. The comparison included the true resident grid, all sector heights, switches, travel phase, depth, wall faces, tangents, materials, 5,714 active clip records, both tile planes and staged light. All matched. [The geometry-only experiment](results/grid_motion.csv) separately matched the original shading.
* [The longer replay](results/replay.csv) sampled a complete earlier playthrough and passed 1,734 identical sets of inputs to the two drawing routines. They agreed on 485,520 tile and attribute pairs plus 23,006 clipping records across 68 grid origins and 33 eye heights. This measures renderer consistency. The historical cartridge ran the controls to completion. The candidate redrew its cameras separately.
* [The direct writer test](results/writer.csv) compared all 228,200 visible tile and attribute pairs in 815 live draws across nine missions. It also checked the row padding. The atlas test covered 276 maps, 275 swaps and 171 deliberately borrowed slots. The generator reproduces all four checked-in files.
* All 123 backgrounds and 256 walkway headings matched the older renderer with the new shading. All 42 sampled backgrounds from the other six quality settings matched the previous build. In [21 actor views](results/actors.csv), 20 matched exactly. At the sixth refresh in the computer room the right soldier showed a different pose. The 438 changed pixels were inside x 103–127, y 28–64. Both soldiers were present and the background-only comparison passed.
* [The lighting trace](results/light.csv) found all five neutral palette changes tied to page presentation during VBlank. Over 1,209 refreshes, the number of pages rose from 219 to 250. An absolute change of 15 in average RGB across the upper 80 lines occurred once on the longer walk, down from twice. The stair transition moved one refresh earlier, entering the short 120-refresh window. Both longer climbs had one such change. Sector lighting can still change abruptly. This metric can miss local flicker.
* [Nine short combat encounters](results/missions.csv) improved from 10.56 to 11.72 world FPS on average. The fifth mission still ran at 9.46. All ended in active play with no queue overflow. Some single-frame holds grew longer even as average FPS increased. Physical cartridge timing remains unverified.

On the turn test, the old [profile](../stability/results/profile.csv) attributed 27.53% of the run to the tile writer and its caller, including deck work and switches. The new total is 18.46%. [Column timings](results/phases.csv) separate time spent inside the WRAM ray caster, setup and cache handling, and the remaining surface projection, clipping, painting and depth writes. On the long stair run these averaged 2,993, 450 and 10,287 clocks per column respectively. Surface work occupied 74.92% of the measured column loop. On turns only 396 of 2,500 columns required fresh casts and the surface share rose to 81.48%. The next useful test is to reuse painted spans across adjacent columns with matching bounds and materials while keeping independent depth and clip data. The counters include interrupts and exclude work outside the column loop. All 14 instrumented runs matched their uninstrumented controls. Full-scene brightness changes at sector boundaries and coarse diagonal outlines are still visible.

## Repeat locally

Build from the Cartridge directory using the [existing local fixtures](../stability/README.md) and the authenticated symbols for each linked build. The historical inputs include the exact v89 gameplay ROM, the original v90 native ROM and the fixed build from c481bc6. Keep those files under their original names. Rebuilding can change the project identity bytes and checksum. The baseline experiments verify hashes before changing any data.

Save the new project build as `build/shared-v90/lanes/lanes.gbc` with its adjacent `.gbc.debug/symbols.noi`. Use PyBoy 2.7 with NumPy and Pillow, RGBDS on the path for geometry trials and FFmpeg for the optional silent videos.

```sh
PYTHON=python3 sh experiments/tile-lab/lanes/run.sh
```

Outputs stay under `build/shared-v90/lanes`. The files `compare.png`, `motion.mp4` and `after.mp4` show the seven camera comparisons, simultaneous controller runs and the new game alone. The two videos run at LCD speed with repeated frames intact. Only the CSV results and source are tracked.
