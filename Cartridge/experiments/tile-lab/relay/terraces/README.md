# Floor projection and display timing

The [v112 native cartridge](results/builds.csv) completed **352 frames in 810 LCD refreshes**, up from 349 in [v111](../overlap/README.md). Continuous play rose from 25.73 to 25.96 FPS. The visible change was smaller. The same sequence gained one distinct view. Both the grid walkway and the grid stairs remain below 20 FPS.

## Where the time went

I traced [six moving cameras](results/moving.csv) through the native projection code. The trace excludes the LCD presentation routine, checks cycle accounting on every completed pass and repeats the run without hooks. In v111 the walkway spent 46,864 of 150,692 cycles per pass on floors. The stairs spent 51,395 of 164,214. Both are about 31%. The floor total includes drops, riser setup, wet surfaces and dry surfaces.

The [SM83 floor routine](terraces112.asm) still records the original height, distance and projected row for sprite clipping. It then compares the projected row with the remaining bottom limit. A hidden drop can immediately advance to the next sector. A visible span that crosses the top boundary uses the original clamping routine. Other visible spans reuse the length from the first comparison. The same test runs wherever the grid renderer encounters a descending floor.

The [linker](build112.py) also lets the renderer continue five more LCD scanlines before checking out a pending display page at two points. The limit between grid columns moved from 122 to 127. The limit after the cache lookup moved from 98 to 103. The game loop, polling line, cache entries, sprites and artwork are unchanged. [Layout checks](bench112.py) restrict changes to those two operands, the two floor code ranges in bank 115 and the cartridge checksum.

| Moving route | Drop cycles v111 | Drop cycles v112 | Projection cycles v111 | Projection cycles v112 |
|---|---:|---:|---:|---:|
| Walkway | 18,215 | 17,980 | 150,692 | 150,128 |
| Stairs | 9,922 | 9,504 | 164,214 | 163,122 |

Movement samples different poses as frame timing changes. On [246 fixed draws](results/stages.csv), projection averaged 130,221 → 130,146 cycles, a saving of only 0.06%. [Mean grid wait](results/frames.csv) fell 5.4%, from 29,036 to 27,460 cycles per displayed interval. Most of the gain comes from fitting work into the display schedule.

## Frames delivered

[Route benchmarks](results/timing.csv) use the normal simulation with actors, sound and both cache layers. FPS counts completed background page switches per emulated second. Each route lasts 300 refreshes except the two climbs and primary walk, which last 150. Means weight routes equally.

| Route | v111 FPS | v112 FPS |
|---|---:|---:|
| Grid straight | 31.456 | 31.656 |
| Grid curve | 26.877 | 27.076 |
| Grid reverse | 31.058 | 31.058 |
| Grid computer fight | 20.307 | 20.307 |
| Grid walkway | 18.516 | 18.715 |
| Grid stairs | 19.113 | 19.511 |
| **Grid mean** | **24.555** | **24.721** |
| Primary turn | 35.040 | 35.040 |
| Primary firing | 34.045 | 34.045 |
| Primary computer fight | 26.877 | 27.276 |
| Primary walk | 33.049 | 33.049 |
| Primary walkway | 31.257 | 31.456 |
| Primary stairs | 32.651 | 33.049 |
| **Primary mean** | **32.153** | **32.319** |
| [Continuous play](results/continuous.csv) | **25.734** | **25.956** |

The [uninterrupted recording](results/visible-controls.csv) counts a new view when at least 1% of the upper 160 × 112 pixels differ from the last counted view. It rose from 351 to 352 changes. The longest gap was 804 ms in both runs. At refreshes 164–212 the player position stayed fixed through the end of the forward input until the turn began.

* The [five recorded grid routes](results/visible-motion.csv) gained one visible change each on the straight, curve and stairs. The walkway and fight held steady. The longest gap on the curve grew from 67 to 84 ms. The primary walk lost one visible change in the separate twelve-route benchmark.
* [Queued display updates](results/queue-checks.csv) that missed a blanking interval rose from 20 of 891 to 26 of 892. No queued page missed two. All queued payloads matched at upload and page switches occurred on LCD lines 146–151.
* On [21 additional headings](results/headings.csv) the mean rose from 19.274 to 19.331 FPS. Six gained, twelve tied and three lost one frame each at grid fight headings 218, 219 and 222. The longest hold on stair heading 132 fell from 100 to 84 ms.

## Experiments

The [variant tests](results/variants.csv) isolate each change. The [stage comparison](results/speed.csv) also checks 123 fixed views per linked build. In the CSV files the empty flag means unchanged geometry.

| Change | Grid FPS | Walkway FPS | Stair FPS | Decision |
|---|---:|---:|---:|---|
| v111 | 24.555 | 18.516 | 19.113 | Reference |
| r | 24.588 | 18.516 | 19.113 | Overlap the two-color floor strips to free space for the other trials. Little effect alone. |
| t | 24.654 | 18.516 | 19.511 | Clip the dry riser before preparing its material. No gain over d on the stairs. |
| w | 24.588 | 18.516 | 19.113 | Combine a wet floor with its edge. No walkway gain. |
| rdwt | 24.621 | 18.316 | 19.511 | The combined floor paths lost a walkway frame. |
| s | 24.588 | 18.516 | 19.113 | Try a shorter reader for camera groups whose rays avoid known shutters. Kept experimental. |
| sd | 24.687 | 18.715 | 19.511 | Matched d at the original timing. The extra reader and door metadata stayed out of the final build. |
| d | 24.687 | 18.715 | 19.511 | Keep the shorter drop path. |
| New display timing alone | 24.588 | 18.316 | 19.511 | Lost ground on the reverse and walkway routes. |
| **d with new timing** | **24.721** | **18.715** | **19.511** | Selected for the final ROM. |

The dry and wet trials include the shared strips. The shutter experiment assumes the existing map's door list and was timed only. It has no role in the selected cartridge.

Across the variants, [game loop deadlines](results/schedules.csv), [grid and lookup limits](results/deadlines.csv), [refinements](results/refined.csv) and [nearby settings](results/nearby.csv), 204 tests covered 202 distinct ROM hashes. [Another 89 runs](results/boot-trials.csv) used uninterrupted controls from boot. The fastest reached 353 frames. The selected build gave up one of those frames to retain the walkway gain and limit late updates. These settings were selected on these routes. Other paths can perform differently.

## Verification

* [All 14,820 height transitions](results/edge-checks.csv) matched, including 1,610 that added clipping information with no paint. The [raw renderer](results/raw-bands.csv) matched across 2,092 draws, 1,171,520 bands, 83,680 depth samples and 27,116 clipping records.
* [All 1,425 comparable moving backgrounds](results/overlap-checks.csv) were identical, including 246 interrupted for display. The matching key includes the camera and sector heights. This test compared the background before actors and HUD.
* [394 matched screenshots](results/pixel-parity.csv) had zero changed pixels. [PC agreement](results/accuracy.csv) at 4 × 4 downsampling remained 38.0797% on the grid with a two-step RGB555 tolerance per channel, 2.4996% exact and 36.2266% tolerant on primary views. [All 1,734 replay draws](results/holdout-summary.csv) used one of the caches. This is sample coverage.
* [Input replay](results/input-checks.csv) matched 5,199 simulation ticks. [Twelve delayed starts](results/start-delay.csv) retained first turn and ammo timing. [Nine mission checks](results/check-missions.csv) reported no queue overflow. A separate ModRetro PyBoy 2.7 session checked forward and reverse movement, turning, firing and map return. Physical hardware remains untested.

## Reproduce

Use the [v111 prerequisites](../overlap/README.md#reproduce). From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/terraces/run.sh all
```

Use `build` for the cartridge alone. Set `PYTHON` for the interpreter. The runner also supports `moving`, `windows`, `trials`, `tune`, `play`, `verify`, `check`, `compare` and `video`. FFmpeg is needed for recordings. Open `Cartridge/build/shared-v90/terraces/both.gbc` and press **Start** for Shared Tiles. The same directory contains `motion.mp4`, `controls.mp4` and `pc-before-after.png`. This 8 MiB MBC5 cartridge uses 32 KiB of RAM. The GB Studio browser export is unchanged.

## Next measurement

The moving trace still spends about 35,467 cycles per walkway projection on walls. On stairs, dry risers and crest setup together cost 41,243 cycles. Profile the wall span writer and dry riser path separately, comparing equal camera positions and visible changes before accepting any new deadline.
