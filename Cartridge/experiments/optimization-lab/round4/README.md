# Rapid geometry on Game Boy Color

This round measures the native camera, projection, movement, sector simulation and LCD updates with audio enabled. **Geometry mode has no actors, pickups, hand or weapon, and no wall texture pass.** It still responds to input and live doors. The renderer does not replay captured pictures or precomputed routes. Regular play is a separate code path and still runs slowly.

## How to run

In the full build, hold B and press Start at the title. Select opens the mission menu. Hold B when confirming a mission to use geometry. Use the D-pad for movement and turning. Press B near a door to use it. The 35 Hz command clock is unchanged.

## Method

- The control build replaced the drawing module with a return instruction inside its original allocation. The entrance turned over 211 LCD pages in 360 refreshes with zero new images. That places the command and presentation ceiling near 35 FPS. The control is excluded from performance results.
- Relinking the archived v56 source into its own 10,843-byte allocation reproduced v56 byte for byte. This let me time isolated replacements while retaining the native sound interrupt, physics, command queue and display. All published results are reruns on complete builds.
- The basic tests hold each turn direction at each of two existing open-space cameras for 900 hardware refreshes. The counter compares the top 160 × 112 LCD pixels after every refresh at the native emulated clock. A flip to a duplicate image does not count. Testing ran in PyBoy with sound emulation enabled. Neither browser speed nor host throughput enters the measurement.
- The travel tests cover seven actual input sequences. The open-door fixture starts with sector 4 raised. The separate use test starts at map position (1500, −2496) with that sector closed, holds B and Up for 96 refreshes and checks for both a real ceiling change and passage across the threshold. An earlier use trial started 76 units away, outside activation range. The player stopped at the door, so the test was repeated from 36 units away.
- The local reference copy has non-player object eligibility flags cleared. [fixture.py](fixture.py) restores only the medium-skill selection for the test reader from the retained v56 descriptors and verifies all nine missions. The geometry and live game inputs are unchanged. The fixture never enters the ROM build.

## Attempts and results

| Native experiment | Lowest basic turn | Stair descent | Open door walk | Open with B and walk |
|---|---:|---:|---:|---:|
| v56 exact BSP | 12.48 | 2.07 | — | — |
| First ray renderer | 33.85 | 18.25 | — | — |
| Continuous-plane clipping and live floor ramp | 34.38 | 20.32 | 24.06 | 15.55 |
| Moving panel and equal-sector comparison | 34.11 | 19.91 | 24.89 | 18.66 |
| Near-plane alignment and range guard | 34.11 | 19.91 | 23.23 | 18.04 |
| v57 official full build, geometry mode | 34.11 | 22.40 | 25.72 | 23.64 |

The first version had the two wall orientations reversed, fixed floor shades at every eye height and an overbright door. The second version corrected these and skipped projecting the unchanged side of an opening. During the actual use test, the dark upper surface briefly occupied the whole screen as the ceiling rose. A panel now samples horizontal seams relative to the moving bottom edge. A trial comparing both heights inside every ray crossing cost time on stairs. I removed that extra comparison and retained the per-plane test. Near head-on hits use the camera's fractional position to align adjacent posts. The final integration adds a repeated-panel cache and updates moving doors between collision ticks. It moves the canvas away from the collision data and unrolls the fourteen tile writes. The first full build exceeded the relative branch range of the new packing loop. An absolute jump fixed the build.

The 20 projected posts each cover eight horizontal pixels. Each of the 28 vertical bands covers four pixels. Table-driven rays execute in ROM. The handler in switchable WRAM records ordered sector changes and returns to the same ray program. The renderer looks up angle-corrected distance, projects live floor and ceiling heights, and closes each post from both ends. The display receives a complete back page in VBlank. The geometry grid is centered on the camera across all nine maps, so a turn does not reload the grid. The 96-crossing limit is protected by sealed boundaries and a temporary diagonal guard for an off-center cache. The 64-record cap closes a pathological ray at the horizon.

[Generator](tables.py) · [Readable renderer source](raster.c) · [Engine source](../../../plugins/phobos/engine/src/states/source_bsp.c) · [Native build](../../../build/optimization-lab/round4/v57/build.json) · [Emulator input review](../../../build/optimization-lab/round4/v57/public-review.json)

## Accuracy and scope

The full v57 geometry test recorded 34.11–34.31 changed FPS on four basic turns, with at most one queued command. The eighteen map-start and alternate-turn tests measured 34.18–34.84 FPS. The stair and door suite had up to three queued commands, no overflow and a longest unchanged interval of ten refreshes. These averages describe the named inputs. Individual frames can take longer.

The new path trades exact source intersections for a 16-unit grid, quantized angles and depths, and a finite view distance. Distant walls, narrow openings, angled edges and some stair profiles can differ. The reference tests use original map lines and analytical planes. The comparisons show the geometric reference next to the measured LCD. Across seven views the displayed image matched the engine's own 3,920 bands. Against the reference there were **138 structural differences among 3,416 eligible bands**, **735 ink differences** including the intentional door and wall shading, and **38 failed depth checks out of 129**. These are regressions from the exact v56 fixtures. The original v56 cartridge and source remain available. No 1:1 visual equivalence is claimed.

[Seven visual comparisons](../../../build/optimization-lab/round4/v57/audit.png) · [Reference results](../../../build/optimization-lab/round4/v57/frames/report.json) · [Full build input tests](../../../build/optimization-lab/round4/v57/basic.json) · [Travel](../../../build/optimization-lab/round4/v57/travel.json) · [Nine maps](../../../build/optimization-lab/round4/v57/episode.json)

The ordinary dithered-color game still uses the previous renderer and compositor. Its short 120-refresh turns from the nine spawn positions measured 0.50–8.96 changed FPS. Those tests include actors. They cannot establish how much time each individual subsystem uses. No physical cartridge was flashed.

## Cartridge builds

Use [the full v57 cartridge](../../../build/doom-rapid-geometry-v57.gbc) for a compatible 8 MiB MBC5 cartridge. Its native header declares Game Boy Color only, MBC5 with rumble, 32 KiB battery RAM and 512 ROM banks. The header and global checksums passed. The size is 8,388,608 bytes including bank padding. The [MBC5 hardware reference](https://mgba-emu.github.io/gbdoc/#mbc5) describes the controller's ROM addressing. Check the specific cartridge's capacity, mapper and save support. The emulator results do not establish flash or electrical compatibility with any particular device.

The [web build](../../../build/web-rapid-geometry-v57/rom/doom-gbc.gbc) differs at six bytes from the debug-symbol build. I ran the same four basic turns, travel trials and map checks against that file independently. It reproduced the same basic and travel FPS. The [web results](../../../build/optimization-lab/round4/web57/checks.json) are emulation measurements of the web export's ROM. The actual browser preview opened in a separate tab, preserving the existing session.

The optional [4 MiB build](../../../build/rapid-geometry-4MiB.gbc) starts in geometry mode on Start. Select opens the nine-map menu. It excludes normal gameplay, texture banks and full-game checkpoint loading. It retains the live map, collision, doors, transitions and sound data that the geometry path needs. The unchanged title art still lists both Start and B+Start. Both enter geometry here.

[compact.py](compact.py) stages a separate official project. Attempt one needed nested aggregate initializers. Attempt two collided with the resident GB Studio code in bank 1. Attempt three moved sample bank 257 to 149 and adjusted the three audio references. The other retained high data banks map to their low eight bits. I checked all 74 fixed payloads against the full image, accounting for three relinked addresses in the audio interrupt. The compact cartridge has a valid header, 4,194,304 bytes and a passing global checksum. Four basic turns measured 34.11–34.31 FPS, all 18 episode samples measured 33.85–34.84 FPS and the slowest travel trial measured 22.40. The live door use test measured 24.89.

All nine compact grids, actor descriptors, line actions and sector records match the full build. Seven fixed cameras match its LCD pixels, canvas and depths exactly. Of 36 timed states across nine maps, 33 matched. On map four the walk ended three units left and one unit up in the compact build. The offset persisted through the reverse and turn. The input durations are in refreshes, so these comparisons also include command scheduling differences.

[Compact build receipt](../../../build/optimization-lab/round4/small/build.json) · [Compact checks](../../../build/optimization-lab/round4/small/checks.json) · [Cross-build comparison](../../../build/optimization-lab/round4/small/compare.json) · [Input review](../../../build/optimization-lab/round4/small/public-review.json)

## Captures and replay

[Full v57 video](../../../build/optimization-lab/round4/v57/native-inputs.mp4) · [Video measurements](../../../build/optimization-lab/round4/v57/capture.json) · [Compact video](../../../build/optimization-lab/round4/small/native-inputs.mp4)

The video joins six separately staged camera runs. Each chapter contains every LCD refresh including repeats, with 5× nearest-neighbor scaling and no interpolation. The emulated audio is high-pass filtered and amplified for playback. The two short turns in the video each run for 180 refreshes and reach 33.51 FPS. The reported basic benchmarks run 900 refreshes per direction.

From the cartridge folder, use a Python environment containing PyBoy, NumPy and Pillow. The video command also requires FFmpeg. The label passed to the check script must be a fresh directory name. For the compact check, the third argument points to the generated bank layout stored next to the staged compact project.

```sh
python3 experiments/optimization-lab/round4/check_rom.py build/doom-rapid-geometry-v57.gbc recheck-full
python3 experiments/optimization-lab/round4/check_rom.py build/rapid-geometry-4MiB.gbc recheck-small --layout compact3
python3 experiments/optimization-lab/round4/capture.py recheck-full build/doom-rapid-geometry-v57.gbc
```

To rebuild the renderer after changing tables or assembly, run [tables.py](tables.py) and copy its generated rapid.c to plugins/phobos/engine/src/states/source_bsp.c before running the native builder. The public function keeps its older name for callers and the timing hooks. The earlier precision renderer is preserved in [v56 source](../../../build/optimization-lab/round3/retained-v56/source_bsp.c). Intermediate module relinks were experimental. In particular the final integration requires the new packing address and collision changes together. Use the full native project for that build.

