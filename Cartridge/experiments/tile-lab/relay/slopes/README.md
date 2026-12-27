# Height projection and frame timing on Game Boy Color

The [v110 native cartridge](results/builds.csv) drew **93 frames on the grid walkway** over 300 LCD refreshes, up from 91. That raised the walkway from 18.12 to **18.52 FPS**. The six-route grid average rose from 23.03 to **23.19 FPS**. Continuous gameplay stayed at 25.00 FPS. The gains depend on both the shorter geometry routines and when the renderer hands a finished frame to the display.

## Gameplay

[Timing](results/timing.csv) counts completed background page flips per emulated second. Both caches, gameplay, enemies and sound remain enabled. Primary routes generally reuse a precomputed background. Grid routes generally project cached sector paths at runtime. Each average weights six routes equally. Walk and climb cover 150 LCD refreshes each, the other individual tests cover 300.

| Route | [v109](../flight/README.md) FPS | v110 FPS |
|---|---:|---:|
| Grid straight approach | 27.873 | 27.873 |
| Grid curve | 25.285 | 25.484 |
| Grid reverse and turn | 27.873 | 28.271 |
| Grid computer fight | 19.909 | 19.909 |
| Grid walkway | 18.117 | 18.516 |
| Grid stairs | 19.113 | 19.113 |
| **Grid mean** | **23.028** | **23.194** |
| Primary stairs | 31.855 | 32.253 |
| Primary walkway | 31.058 | 30.859 |
| Primary computer fight | 26.877 | 26.877 |
| **Primary mean** | **31.556** | **31.589** |
| [Continuous run](results/continuous.csv) | 24.997 | 24.997 |

* The [display trace](results/queue-checks.csv) recorded 1,442 completed frames across the 12 routes, five more than v109. Primary stairs gained a frame and the primary walkway lost one. The grid gained five frames. Queued pages missed their first available refresh 23 times, up from 17, including five on the grid walkway, up from three. No queued page missed two consecutive refreshes. Every observed flip occurred during vertical blank.
* A page flip can repeat an image. Comparing [consecutive recorded images](results/visible-motion.csv), the grid walkway went from 91 to 92 changes and the curve from 126 to 127. Stairs went from 47 to 46. The grid fight and straight approach held steady. The [continuous recording](results/visible-controls.csv) had 340 changes, down from 341, on the same 339 completed pages over 810 refreshes. None of the longest holds changed.
* Among [21 starting angles](results/headings.csv), 12 gained frames, seven tied and two lost one frame each. Walkway headings 27 and 32 fell from 18.117 to 17.918 FPS. Mean FPS across all angles rose from 18.885 to 19.065. Ending health matched at every angle.

## Where geometry got cheaper

The [fixed cameras](results/stages.csv) force two redraws at each of 123 poses. The CPU counts include bank switches and interrupts. The moving tests below use actual gameplay and can visit different intermediate poses as timing changes.

| Mean CPU cycles per fixed redraw | v109 | v110 | Saved |
|---|---:|---:|---:|
| Ray projection | 25,741 | 25,262 | 1.86% |
| Ceiling changes | 15,858 | 15,753 | 0.66% |
| Floor changes | 25,416 | 25,128 | 1.13% |
| Terminal walls | 28,040 | 27,790 | 0.89% |
| All grid geometry | 130,401 | 129,243 | 0.89% |
| [Full draw through tile writing](results/profile.csv) | 213,625 | 212,489 | 0.53% |

The [moving profile](results/frames.csv) shows a 0.96% reduction in geometry cost across the six grid routes. Walkway geometry fell from 151,999 to 149,448 cycles per frame interval and the whole interval fell from 458,797 to 450,350. Stair geometry fell from 164,411 to 162,781, but display waiting grew by about 5,200 cycles there.

* The [ray kernel](ray110.asm) stores each candidate sector as it streams through the ray. A closed shutter overwrites that value. The usual case of increasing distance proceeds directly to the next store. A shorter distance takes a separate branch to preserve depth order.
* The [height code](slopes110.asm) keeps both extreme height clamps separate from in-range projections. A rising floor restores the projection address directly into the registers used to draw a fractional crest. The wet-edge routine chooses its colors and clips the visible face without repeating the general material selection. The engine still records an edge for sprite occlusion when paint is hidden.
* The [wall code](terminal110.asm) shares a comparison between the terminal dispatcher and the wall phase calculation. It takes advantage of the six permitted wall inks and the four-byte alignment of duplicate depth samples. The [linker](terminal110.py) checks the ink set.
* The [selected settings](build110.py) move the main upload cutoff from line 98 to 104, the extra command cutoff from 64 to 76 and the start of polling from 112 to 111. Camera preparation still uses line 104. No room or camera coordinates control these decisions.

## Experiments

[All combinations](results/factorial.csv) of ray, wall and height code ran under both schedules. CPU savings alone did not consistently land ahead of the next refresh. The chosen build gave the best grid mean in this test and preserved the primary turn rate.

| Configuration | Grid mean FPS | Fight FPS | Walkway FPS | Stairs FPS |
|---|---:|---:|---:|---:|
| v109 | 23.028 | 19.909 | 18.117 | 19.113 |
| Timing alone | 22.995 | 19.710 | 18.117 | 19.113 |
| Ray alone | 22.995 | 19.909 | 18.117 | 19.113 |
| Walls alone | 22.962 | 19.710 | 18.117 | 19.113 |
| Height changes alone | 22.962 | 19.710 | 18.117 | 19.113 |
| All geometry under v109 timing | 23.028 | 19.710 | 18.316 | 18.715 |
| All geometry under v110 timing | 23.194 | 19.909 | 18.516 | 19.113 |

The [runner](trials110.py) records 321 distinct cartridge hashes across these tables, including the eight combinations under two schedules. The flags are r for rays, d for dispatch, t for alternating stripes, u for distance writes, w for wet faces, b for floor projection, h for the lower ceiling and p for the experimental ramp copier.

1. [32 geometry trials](results/pilot.csv) varied the ray, wall, wet edge, floor and ceiling changes independently under v109 timing.
2. [132 cutoff trials](results/screen.csv) tested the grid fight, walkway and stairs. [30 finalists](results/finalists.csv) covered all 12 routes.
3. [The alternative ramp copier](results/ramps.csv) advanced the floor destination automatically, trading setup work for cheaper writes. Adding it to the other changes under v109 timing reduced grid combat geometry from 119,008 to 118,520 cycles. It dropped the walkway from 18.316 to 17.918 FPS and the curve from 25.484 to 24.886 FPS. It remains available for experiments only.
4. [110 display windows](results/windows.csv) compared both copiers and [28 nearby schedules](results/fine.csv) checked all routes. Polling at 110 and 111 gave the same peak grid mean. The latter preserved one extra primary turn frame.

## Checks

* The new [native crossing test](verify110.py) compared [14,820 cases](results/edge-checks.csv) with the same heights, depths, clip capacities and output buffers. Both builds produced the same painted bands, aperture, crest position and exit. A separate calculation verified each height, distance and projected row placed in the sprite clipping list, including the eight-entry limit.
* [25,760 fixed rays](results/records.csv) matched directly and the moving rays passed the reference model. The [geometry comparison](results/raw-bands.csv) covered 2,092 draws with 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples per variant. All [394 synchronized views](results/pixel-parity.csv) were pixel-identical to v109.
* Against [123 downsampled PC views](results/accuracy.csv), grid agreement stayed at **38.0797%** within two RGB555 steps per channel and 2.4996% exact. Primary agreement was 36.2266% within tolerance. In the [first-level replay](results/holdout-summary.csv), 20 draws used the primary cache and 1,714 used the grid. All 1,734 sampled views hit a cache.
* [Thirty input comparisons](results/input-checks.csv) matched 5,193 simulation ticks. [Twelve start delays](results/start-delay.csv) preserved the turn timing, shot counts and ending health. The ammo counter first changed one refresh later at delays 2 and 3. All [nine missions](results/check-missions.csv) fired five shots each without overflow.
* The [8 MiB MBC5 image](results/builds.csv) differs from v109 in 438 bytes. ModRetro validated the cartridge header. PyBoy 2.7.0 exercised boot, forward movement, reversing, firing, turning, the map and resuming. Physical cartridge timing remains unverified.

## Next bottleneck

The largest stage on the stairs remains geometry at 162,781 cycles per interval. The six grid routes also average 47,494 cycles waiting for the display. A useful next test is to split that wait by the scanline at which the page becomes ready and measure how much next-frame work can run safely while the completed page is waiting. Watch the first ammo change and late pages alongside FPS.

## Reproduce

Follow the [v109 prerequisites](../flight/README.md#reproduce) and run from the repository root.

```sh
Cartridge/experiments/tile-lab/relay/slopes/run.sh all
```

The [runner](run.sh) accepts a Python executable through `PYTHON`. Use `build` to link five cartridges, then `edges`, `records`, `verify`, `stages`, `frames`, `trials`, `compare` or `video` to repeat individual checks. FFmpeg produces the videos. Open `Cartridge/build/shared-v90/slopes/both.gbc` and press **Start** for Shared Tiles. The same directory holds `motion.mp4`, `controls.mp4` and `pc-before-after.png`. The separate GB Studio browser export is unchanged.
