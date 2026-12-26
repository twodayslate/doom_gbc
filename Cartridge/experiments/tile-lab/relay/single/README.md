# Single-pass Relay on cache misses

The [Glide follow-up](../grid/README.md) caches sector paths for the entire first level and keeps this renderer for live tile selection. The report compares both cartridges on the same controls and cameras.

The experimental cartridge keeps all 1,336 entries from [cached 160](../../wide/README.md). Shared Tiles uses the same 160-column background on a hit. On a miss, it traces 20 live rays and writes projected wall details as it selects the final tiles. Press Start to use it in `single.gbc`. There is no extra quality setting. The normal GB Studio export is unchanged.

**Keep this build experimental.** On the continuous control sequence the hybrid produced one more frame in 13.56 seconds. Isolated misses were as fast or slower than the previous fallback. Against the original PC game, the new fallback picked up detail at the foot of the stairs and in the computer room but lost agreement across the 123 views as a whole. It performed better against the project's desktop renderer on the longer Hangar replay.

## Speed

Both [8 MiB cartridges](results/builds.csv) ran in PyBoy with CGB timing and sound enabled. Before is `dense160` with its original live fallback. After is `single` with Relay on misses. FPS counts displayed world page flips per emulated second. The LCD can repeat a world frame. The [scene data](results/timing.csv) also reports distinct LCD images, longest hold, ammo, health and queue state.

| Test | Before FPS | After FPS |
|---|---:|---:|
| Continuous play from Start | 20.57 | 20.65 |
| Turn, hits | 33.45 | 33.45 |
| Turn and fire, hits | 32.25 | 32.25 |
| Computer room fight, hits | 23.69 | 23.69 |
| Walk, hits | 29.07 | 29.07 |
| Climb, hits | 27.48 | 27.48 |
| Green walkway, hits | 24.09 | 24.09 |
| Turn 32 units from spawn, misses | 24.29 | 23.10 |
| Walk and turn, misses | 17.92 | 17.32 |
| Reverse and turn, one hit each | 20.11 | 19.31 |
| Computer room fight, misses | 13.74 | 13.34 |
| Climb, misses | 12.74 | 12.34 |
| Green walkway, misses | 11.35 | 11.35 |

The [continuous run](results/continuous.csv) applied [the same controls](results/controls.csv) for 810 refreshes to each ROM. Before displayed 279 world frames, after displayed 280. Both dispatched 154 hits. Draws in progress can make the dispatch count differ from completed flips. Each scene started at a matched pose and ran for 300 refreshes, or 150 for straight walking and climbing. Moving the initial pose by four units put the fight, climb and walkway outside the cache. Every timing run used the intact directory. A separate instrumented run counted hits and misses. The simulation can diverge during combat even under identical buttons. Neither build overflowed the input queue.

## Pixel agreement

[Aligned scores](results/accuracy.csv) compare the same 160 × 112 background pixels without the HUD, weapon or actors. A match allows at most two levels of difference in **each** five-bit RGB channel. Exact matches require all three channels to be identical. PC 4×4 averages blocks in the original 320 × 168 PC viewport before alignment. The desktop projector uses this project's tiles and palettes and is scored separately.

| Target and camera set | Before | After |
|---|---:|---:|
| PC 4×4, 123 hits | 36.23% | 36.23% |
| PC 4×4, same 123 forced misses | 34.90% | 34.35% |
| PC 4×4, forced misses, exact RGB555 | 1.61% | 1.72% |
| PC without block averaging, hits | 34.77% | 34.77% |
| PC without block averaging, forced misses | 33.70% | 33.39% |
| Desktop, hits | 92.24% | 92.24% |
| Desktop, forced misses | 45.73% | 42.40% |
| Desktop, 120 natural misses rotated by 4.2° | 45.47% | 42.09% |
| Desktop, 1,734 independent Hangar draws | 60.38% | 61.54% |
| Desktop, only the 1,714 misses in that replay | 59.98% | 61.16% |

All 123 PC reference cameras are in the cache. To compare fallback rendering at those exact poses, [the comparison harness](compare_single.py) clears the directory heads in emulator memory for one test only. The forced-miss PC 4×4 mean absolute RGB error fell from 31.85 to 30.02 and the number of views reaching 50% agreement rose from 19 to 21. The target of 50% in every frame remains out of reach for this build.

| [PC 4×4 forced miss by landmark](results/views.csv) | Before | After |
|---|---:|---:|
| Entrance | 31.76% | 30.72% |
| Stairs from below | 74.23% | 80.08% |
| Top landing | 51.82% | 45.17% |
| Green walkway | 75.99% | 76.47% |
| Closed door | 40.03% | 41.47% |
| Open door | 43.74% | 47.15% |
| Computer room | 14.99% | 26.19% |

The [historical camera replay](results/holdout-summary.csv) had just 20 cache hits (1.15%). This route samples a very different mix of views from the timed controls. The [per-draw comparison](results/holdout.csv) uses 31,024,128 pixels after masking the union of switch cells across builds. Among misses, 961 improved, 707 regressed and 46 tied against the desktop projector. Depth, step clips, lighting and hit decisions matched the baseline. No original PC captures exist for those displaced and replay poses.

## Implementation and validation

1. The [linker](build_single.py) verifies the source image and patch regions. It preserves the 160-column directory, decoder, backgrounds and tile atlas. The new code runs in Shared Tiles only.
2. The [strip compressor](cluster.py) fits 4,096 strips to 256 representative strips, restricting each match to the same material. It minimizes squared RGB555 differences across whole strips. Fitting uses no game cameras or PC captures. An index of 4,096 bytes and 256 aligned records of 32 bytes fit alongside the selector code in bank 450. The strip reconstruction check preserved 95.09% of neutral strip pixels within two levels per channel. That figure only measures compression.
3. The first version read the source bands again for final selection. It ran at 21.50 FPS in the uncached turn. The [surface tables](encode_cells.py) now classify each pair of four-pixel bands once, retaining the relief and liquid states. The [SM83 writer](single.asm) uses these tags to choose between a projected wall, edge, cap or ordinary tile. There is one BSP traversal, a classification stage, the existing relief work and one final tile/attribute write pass. The standalone Relay overlay pass is gone. Each column still incurs a bank switch and strip copy.
4. The [writer comparison](results/writer-check.csv) gave the earlier overlay renderer the same compressed strips for a controlled test. All 136,080 tile/attribute pairs across 486 draws matched. Instrumentation verified one traversal, one pack and one writer with 20 columns per draw.
5. The [cache check](results/cache-check.csv) verified 2,672 returns across all 1,336 entries and zero live traversals on hits, plus 11 guard rejections and restorations, palette timing and seven mode changes. [All nine missions](results/mission-check.csv) fired five shots each without queue overflow. The ModRetro emulator also booted the postlinked ROM and ran movement, turning and shooting. Physical hardware remains untested.

## Reproduce locally

Use the [wide build prerequisites](../../wide/README.md#reproduce) and [Relay inputs](../README.md#reproduce), including the verified linked surface ROM, symbols, local reference captures and historical route. Use Python 3.10+ with PyBoy, NumPy and Pillow, plus RGBDS and Clang on PATH. Set `PYTHON` to the interpreter if needed. FFmpeg enables the videos. Run from the Cartridge directory.

```sh
experiments/tile-lab/wide/run.sh build   # if dense160 and its full input tables are missing
experiments/tile-lab/relay/single/run.sh all
```

Individual actions are `build`, `check`, `compare` and `video`. The checks and replay generate the reference Relay 20 ROM if missing. Run the comparison before video capture so the recorder can verify the ROM hashes and timing. Local outputs live under `build/shared-v90/single/`.

| Output | What it shows |
|---|---|
| `single.gbc` | Playable postlinked cartridge |
| `before-after.png` and `offset-actors.png` | Four and seven matched gameplay views with actors at natural cache misses |
| `same-camera.png` | Both forced misses, shared cache hit and PC 4×4 at seven identical cameras |
| `holdout.png` | Replay samples including standalone Relay 20 and the desktop reference |
| `motion.mp4` | 1,050 LCD refreshes of uncached turning, stairs, walkway and combat |
| `controls.mp4` | 810 LCD refreshes of continuous play from Start |

The recordings are silent and use the native refresh cadence. Only code and numerical measurements are tracked in Git.
