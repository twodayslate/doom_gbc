# v119 · Door surfaces and motion

This build updates both Shared Tiles renderers for the Hangar. Press **Start** to play and **B** near a door to use it. [The baseline](../density/README.md) is v118’s combined cartridge with the 160-column primary cache and 40-ray Relay grid. Both cartridges are 8 MiB MBC5 images.

## What changed

The previous projector measured the closed texture from the nearby ceiling, then reversed its vertical coordinate when the door moved. The [aligned projector](../../projector.cpp) measures height from the moving lower edge at every lift height. It respects the horizontal and vertical offsets of the door faces and the vertical phase of the surrounding panels. Fixed tracks remain anchored to the floor.

[The artwork](art119.py) uses procedural steel, a recessed service hatch, red indicators and an amber warning band. No PC frame is used to generate tiles. The wide and narrow pressure doors use different panel layouts. The secret door retains its wall finish. The sealed entrance has a stationary shutter without an activation light.

* **Primary cache.** [The fitter](primary119.py) uses the same intersections for color and surface coverage. It picks one tile row per warning band, flips a tile on both axes when necessary to adjust its height, and limits red to cells with lamp coverage. It preserves the hardware switch and keycard slots. Of 1,336 guarded views, 427 saw an affected surface and 375 changed. The [repacked maps](results/cache.csv) changed 12,098 cells and left 29,376 bytes free in the paired cache allocation.
* **Relay grid.** [The cartridge routine](relay119.asm) uses the wall tangent and door orientation to pick a vertical strip on each ray. It samples the moving edge at the live fractional height. [The strip tables](relay119.py) reuse two existing door slots and keep a thin indicator when just one of the two neighboring rays sees it. This path changes moving doors only. Its stationary entrance and fully open corridor in the matched views are unchanged.
* **Scope.** The four moving sectors are 4 and 76 (wide), 81 (narrow exit) and 68 (concealed). The [interactive desktop player](../../play.py) opts into the aligned projector. Legacy comparisons retain their original five-field wall data. Missions 2–9, other graphics modes and the standard GB Studio export use separate rendering paths and retain their existing artwork.

## Measured pixels

Each cell gives **close / exact** percentages for the [matched backgrounds](results/views.csv). The PC playfield is averaged in 4 × 4 blocks and aligned to 160 × 112. Close permits an error of at most two levels in each five-bit color channel. Exact requires all three channels to match. Actors, weapon and status bar are excluded. The door face alone uses the [15,008 forward-facing pixels](results/regions.csv) identified by the PC surface labels. The whole view includes the side walls.

| PC comparison | Primary v118 | Primary v119 | Relay v118 | Relay v119 |
|---|---:|---:|---:|---:|
| Closed door face | 42.38 / 7.00 | **57.32 / 11.95** | 48.94 / 9.79 | **65.44 / 15.52** |
| Closed full view | 36.14 / 5.86 | **54.97 / 11.56** | 44.19 / 8.50 | **58.01 / 13.30** |
| Open full view | 45.21 / 11.69 | **52.47 / 13.28** | 48.45 / 11.61 | 48.45 / 11.61 |
| Sealed entrance | 33.73 / 7.58 | **54.98 / 14.15** | 33.37 / 7.20 | 33.37 / 7.20 |
| [All 123 views](results/accuracy.csv) | 40.70 / 6.48 | **41.09 / 6.59** | 43.89 / 7.30 | **44.00 / 7.33** |

The primary directory serves all 123 test cameras. The second comparison bypasses that directory in emulator memory to exercise Relay at the same positions. Seven primary scores improved and 113 tied. Three declined by less than 0.17 percentage points (`portals-004`, `portals-006`, `portals-075`). On Relay the closed view improved and the other 122 were identical. The [direct PC resize](results/views.csv) skips the preliminary block average. On that measure the closed full view rose from 35.50% to 53.50% primary and from 43.40% to 57.77% Relay.

## Movement and frame rate

[Timings](results/timing.csv) count completed display page flips per emulated second, with both caches, game logic, actors, gun and HUD active. Each mean weights the six routes equally. The two groups follow different routes. The [mixed input sequence](results/controls.csv) uses 810 LCD refreshes. The [door test](results/opening.csv) starts at the B press and includes the input delay through the eighth flip.

| PyBoy test | v118 FPS | v119 FPS |
|---|---:|---:|
| Six primary routes | 33.22 | 33.15 |
| Six Relay routes | 15.00 | 15.00 |
| Primary combat | 29.47 | 29.27 |
| Relay combat | 12.34 | 12.34 |
| Mixed continuous controls | 21.31 | 21.24 |
| Close-range opening | 7.83 | 7.71 |

Continuous play lost one flip (289 to 288). Opening took 62 refreshes, up from 61. This short action remains below 10 FPS. At oblique angles Relay still shows 8-pixel steps and the apparent width of an indicator can vary.

## Iterations and checks

The first cached pass reached 47.98% close on the closed view. Correcting the steel and bronze returns raised it to 53.33%. A single phase-adjusted stripe brought it to 54.97%. Giving the sealed entrance its own surface improved it from 35.63% in the first prototype to 54.98%. On Relay, a first pass reached 57.56% closed but doubled the stripe in some close-ups and lost indicators at an angle. Checking the projected feature boundary and retaining single-ray indicators reached 58.01%. Four additional groove and inset treatments scored 55.84–56.77%. Three shorter instruction sequences took 64–65 refreshes to open. The final build keeps the clearer treatment and the 62-refresh loop.

* [Primary decoder](results/check-primary.csv) verified 2,672 native returns and all eleven guard misses and restorations. [Cache identity](results/builds.csv) records the exact ROM hashes.
* [Projection tests](results/check-projection.csv) checked 220 synthetic views across two face widths, two offsets, five sampling settings and eleven heights including a return to closed.
* [Native tests](results/check-native.csv) covered 2,048 SM83 spans and 15,208 tiles. [Split tests](results/check-split.csv) verified the two depth lanes and all 68,880 tile decisions. [Grid rays](results/check-rays.csv) include four turns and nine door heights.
* [Controller cycles](results/check-cycles.csv) used B on both sides of each mechanism and waited through automatic closing. Actors were hidden and the other doors held open to isolate each band. Facing back through the exit can otherwise show a second, distant door. The [separate angle checks](results/angles.csv) use both caches and normal neighboring door states. These supplemental views have no PC scores.
* [All nine missions](results/check-missions.csv) fired five rounds each without input overflow. The [three display modes](results/check-modes.csv) and both launch shortcuts passed. ModRetro validated the cartridge header. A separate emulated play session covered walking, turning, firing three rounds, reversing and opening and closing the map. Physical cartridge timing remains untested.

## Reproduce

Follow the [v118 prerequisites](../density/README.md#reproduce), including the local wide-cache inputs, game data and PC reference captures. Set `PYTHON` to the benchmark interpreter. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/doors/run.sh all
```

[The runner](run.sh) supports `build`, `check`, `before`, `after`, `scores`, `time` and `report`. The [report](bench119.py) verifies both build hashes and matches camera coordinates before combining measurements.

Find `doors.gbc` and the following comparisons in `Cartridge/build/shared-v90/doors/`. The repository tracks source, instructions and CSV measurements. ROMs and reference images stay local.

| Output | Content |
|---|---|
| `pc-native.png` | Original PC views and both cartridge paths before and after |
| `doors.png` | The same views with the 4 × 4 averaged reference |
| `opening.png` | Live LCD captures at five points in the B-button sequence |
| `angles.png` | Eight off-axis views of the four moving doors |
| `rooms.png` | Computer room, stairs, landing, walkway and outside ledge |
