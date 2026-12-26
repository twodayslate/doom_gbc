# Hangar renderer experiments

The biggest performance gain came from sharing the visibility data and the background for an exact camera pose. The paired build turned at **34.64 world FPS** at spawn. Moving 32 units forward removed all the hits and the same turn ran at **20.51 FPS**. The current game runs at 22.70 and 21.10 respectively. None of the trials consistently raised overall visual accuracy. The shipping game is unchanged.

## Four factors and two additional tests

[The matrix](matrix.py) builds all 16 on/off combinations of the four changes below, including untouched v90. Two more builds combine the caches into a single lookup. All measurements use diagnostic copies of the existing local 8 MiB ROM. Each runs its own Game Boy CPU code in PyBoy. The host prepares data offline and measures the emulator. It does no rendering for the running trials.

- **S · Wall slopes.** [The table generator](surfaces.py) projects two joints 24 world units above and below the eye into a 64-entry depth table. [The SM83 loop](slopes.asm) uses the difference in adjacent wall depths to orient a seam within each eight-pixel column. It limits replacements to eligible wall strips, skips the bright steel palette and keeps a neutral joint across large depth jumps. Two unused atlas slots hold mirrored line variants. The first trial darkened bright surfaces, so the reported revision protects them. These seams add perspective cues. They leave the underlying 20-ray geometry in place.
- **E · Sub-tile edges.** A second inverse-depth table projects a floor 41 units below eye height into eight possible scanline phases. It adjusts eligible mixed wall/floor tiles only in the matching row. The compiler separately preserves narrow stair lips and weights the horizontal and vertical gradients of the existing wet/dry contour masks. There are no room coordinates in either surface effect. The floor estimate is approximate when the remote floor differs in height.
- **C · [Compressed neighboring views](delta.md).** Nearby poses share bank-local dictionaries. The 324 maps take 118,952 bytes plus 8,532 bytes of directory and state checks. A hit takes priority over S and E. A miss uses the selected live effects. Coverage includes every heading at spawn, samples from one straight walk and neighborhoods of seven control views. It is intentionally concentrated.
- **D · [Cached depth](depth.md).** Restore the live surface inputs, paired depths and active step clips for 90 stored poses and skip geometry traversal on a hit. A miss renders normally. The background matched v90 at every test pose. One of 21 foreground comparisons differed by a tick of soldier animation.
- **P · [Paired caches](paired.md).** The compressed map replaces the redundant 560-byte intermediate map and a joint directory checks the camera and heights once. The same 324 poses now include depth. All 648 observed draws across those keys matched the compressed maps and native depth and clip inputs. Changing geometry rejected the cached entry.
- **SEP · All four with paired caches.** Use P for exact hits, S and E elsewhere. SECD in the original matrix instead uses the two caches independently.

## Results

These rates count world pages published per emulated second. Walk covers the first 120 refreshes from spawn. Other columns use 300 refreshes. The +32 control uses the identical turn input from 32 map units ahead of spawn. Turn and fire is at spawn. Fight starts with live soldiers in the computer room. The stair route holds Up from the lower stairs and includes time facing an obstruction.

| Trial | PC match | PC edges | Turn | +32 | Walk | Turn and fire | Fight | Stairs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| stock | 31.78% | 30.01% | 22.70 | 21.10 | 11.95 | 18.12 | 12.74 | 6.97 |
| S | 31.75% | 29.96% | 22.30 | 19.11 | 11.95 | 17.52 | 12.14 | 6.77 |
| E | 31.69% | 29.87% | 22.50 | 19.91 | 11.95 | 17.92 | 12.54 | 6.77 |
| C | 31.62% | 30.35% | 22.50 | 20.71 | 11.95 | 17.72 | 12.54 | 6.77 |
| D | 31.78% | 30.01% | 25.09 | 21.10 | 11.95 | 20.11 | 12.74 | 6.97 |
| SECD | 31.51% | 30.08% | 24.49 | 18.52 | 12.44 | 19.51 | 12.14 | 6.77 |
| P | 31.62% | 30.35% | 34.64 | 20.51 | 12.94 | 33.45 | 12.74 | 6.97 |
| SEP | 31.51% | 30.08% | 34.64 | 18.71 | 12.44 | 33.45 | 11.95 | 6.77 |

The independent depth cache hit 27 of 126 draws in the starting turn. P hit 174 of 174, then 13 of 44 on the longer walk, three of 65 geometry attempts in the fight and none on the stair route. The five-second walk includes roughly two seconds without a visible change. It averaged 7.57 world FPS on stock and 8.76 on P. It is not a sustained walking benchmark. The 140 forced redraws at 14 starting headings are a separate microbenchmark. P measured 29.86 there. Normal turns can publish faster because they can reuse work that forced redraws invalidate.

All controller runs had sound on and were repeated with instrumentation. The harness requires the instrumented replay to reproduce the original timing and gameplay measurements. It checks for queue overflow and premature exits. Game state is live. Even identical held inputs can give different monster timing, travel distances and damage. Both builds fired 13 shots in the room, but the current game finished with 34 health and P with 10. No physical cartridge test was performed.

### Where the pictures differ

The audit uses [the existing PC capture set](../../pixel-audit/frames.py). Each 320×168 background is averaged in 4×4 blocks and resized to 160×112. The counts exclude the weapon, actors and HUD. A match is within two levels of every RGB555 channel. Edge accuracy restricts that test to a 3×3 neighborhood crossing a PC surface boundary. Brightness affects both scores. Exact RGB555 is reported separately in the CSV.

Only seven of 123 test backgrounds are compressed map hits. The other 116 stayed pixel-identical to v90 in C and P. E raised the lower stairs from 70.02% to 72.14%. The compressed walkway went from 63.50% to 87.16% but lost the ledge under the enemy. The computer room's floor stripes converge more clearly while its match fell from 38.11% to 28.55%. The closed door fell from 47.41% to 21.42%. Aggregate PC match did not improve. Only 12 stock views and 13 all-four views reached 50%.

The paired cache is worth pursuing for reusable or frequently visited geometry. At a minimum, new entries should be tested with camera positions excluded from the cache generator. The abrupt changes in background detail between hits and misses and the different combat outcomes need attention before a release.

## Evidence and reproduction

- [All 16 trials](results/summary.csv) and [two paired builds](results/paired_summary.csv) include ROM hashes, tolerance and exact scores in percent, number of changed backgrounds, number passing 50% and world FPS.
- [Controller runs](results/controller.csv), [paired runs](results/paired_controller.csv) and [offset control](results/offset.csv) include visible LCD changes per second and world page flips per second, health, shots, queues and cache counts. Counts can differ by one at the measurement boundary when a draw is in progress.
- [Per-camera results](results/poses.csv) contain all 1,968 comparisons for the 16 builds. A blank edge value indicates no PC boundary in the mask. P matches C backgrounds and SEP matches SEC. The joint test asserts that equivalence.

From Cartridge, use the local Python environment, toolchain, ROM with symbols and PC fixtures described in [the mapping study](../mapping/README.md). No v89 training run is required here. Run without disabling Python assertions.

```sh
PYTHON=python3 sh experiments/tile-lab/four/run.sh
```

Open `build/shared-v90/four/compare.html` to inspect all cameras and switch builds. The same folder holds the PNG sheets and CSV files. With FFmpeg available, [movie.py](movie.py) also records a silent real-time comparison of stock and P. It writes every LCD refresh and checks page counts against the timing runs. Captures, generated ROMs, data tables and the rendered viewer stay in the ignored build directory.
