# Plain surfaces in the playable renderer

The adaptive cartridge reached **20.7–20.8 visible FPS at the Hangar start** and **22.0–22.3 at the Phobos Lab start** during 30-second turns. It kept the original weapon, actors, sound and collision active. A five-sample prototype reached **30.5–30.8 FPS at the Phobos Lab start**, but draws a landing corpse through the Hangar stairs. The computer room still runs below 10 FPS in both builds that passed the stair tests. [Adaptive cartridge](../build/doom-adaptive-spans.gbc) · [Side-by-side gameplay](../build/sector-spans-gameplay.mp4) · [Matched screenshots](../build/sector-spans-comparison.png)

| Dithered + color, visible FPS | Release | Sector spans | Adaptive spans | Five-sample prototype |
| --- | ---: | ---: | ---: | ---: |
| E1M1 Hangar start, 30 seconds, left and right | 16.89–17.02 | 18.55–18.62 | 20.74–20.84 | 28.70–28.77 |
| E1M5 Phobos Lab start, 30 seconds, left and right | 20.21–20.44 | 22.10–22.30 | 21.97–22.33 | 30.53–30.79 |
| Computer room, six seconds, left and right | 4.81–5.14 | 5.64–6.64 | 5.97–6.30 | 12.78–13.44 |
| Computer room, six seconds, turn right and fire | 4.81 | 4.65 | 4.31 | 13.11 |
| All nine mission starts, mean of 18 six-second turns | 14.77 | 15.09 | 17.46 | 21.49 |
| 28 matched plain-wall sector centers, mean six-second right turn | 11.19 | 12.25 | 11.00 | 13.53 |

The room-center sweep selects sectors with two uninterrupted opaque wall runs, at least half the perimeter eligible, and sufficient standing room at the center. Other rooms and actors can be visible through openings. Five of the 33 original release trials left gameplay before the six seconds elapsed. The means in the last row use the same 28 completed release locations in each build. The CSV preserves every attempt. [Episode measurements](../build/sector-spans-turns.csv) · [Thirty-second turns](../build/sector-spans-long-turns.csv) · [Combat, door and textured-mode measurements](../build/sector-spans-gameplay.csv)

## What the cartridges draw

- **Sector spans**, the engine in the main project, compiles opaque wall intervals from the nine original maps. At a fixed camera it can project the distance and shade of an uninterrupted face directly. It keeps the full horizontal sampling, live floor and ceiling heights, material colors and sprite depth lanes. The floor shader reuses its native shade rows. When turning, the fine map window can stay in place until a ray actually needs geometry beyond it. The engine then restarts the unpublished frame in the new window. [Cartridge](../build/doom-sector-spans.gbc) · [Wall compiler](../tools/room_spans.py) · [Native wall lookup](../plugins/phobos/engine/src/states/room_spans.c)
- **Adaptive spans** starts eligible dithered views with ten background samples across 160 LCD pixels. Wall and floor colors come from the level. A door probe selects the detailed pass. A height discontinuity or an uncertain portal crossing during the simple pass makes the engine repaint the same unpublished frame with the detailed renderer, including its per-column sprite clipping. Guns and actors retain independent projection. This speeds up many starts, while scenes that repeatedly require the detailed pass can lose time. The shaded appearance can change as a turn moves between those paths. [Cartridge](../build/doom-adaptive-spans.gbc) · [Buildable project](../build/adaptive-spans-project/project.gbsproj)
- **Five-sample prototype** draws five 32-pixel-wide structural samples, keeps a centered collision window during turns and skips gameplay iterations with no new command or input edge. Each actor still has its own size and screen position. The coarse wall depth and missing stair silhouette allow visible leaks. The comparison shows the red landing corpse and missing treads. [Diagnostic cartridge](../build/doom-wide-spans.gbc)

Both gameplay builds passed the five visual regression cases, including the unobstructed pillar and both stair approaches. The stair tests hid every landing object in 15 lower views and showed the corpse in 21 views above the crest in each rendering mode. Both Hangar riflemen stayed visible through 1,440 standing and turning refreshes. The sector build also passed the full-width check on both LCD pages across all nine starts. These are emulator measurements. Physical Chromatic frame times have not been measured.

## Reproduction

The measurements count consecutive changes to the 160 × 112 playfield at the Game Boy LCD refresh rate. The HUD is excluded. Each trial settles for 90 refreshes before holding the specified inputs. World page flips are recorded separately. The combat trials also check sound output and ammunition. The video preserves the native LCD timing, shows independent runs with the same inputs and uses audio from the sector-span cartridge.

From the cartridge project directory, run the following with PyBoy, Pillow, NumPy and the episode IWAD available. The native project includes the generated tables.

```sh
python experiments/benchmark_sector_spans.py --rom build/doom.gbc build/doom-sector-spans.gbc build/doom-adaptive-spans.gbc build/doom-wide-spans.gbc --room-table-rom build/doom-sector-spans.gbc --wad /path/to/doom1.wad --output /tmp/episode.csv
python experiments/benchmark_sector_spans.py --rom build/doom.gbc build/doom-sector-spans.gbc build/doom-adaptive-spans.gbc build/doom-wide-spans.gbc --room-table-rom build/doom-sector-spans.gbc --wad /path/to/doom1.wad --output /tmp/long.csv --starts-only --refreshes 1800 --missions 1 5
python tests/test_stairwell_depth.py --rom build/doom-adaptive-spans.gbc --wad /path/to/doom1.wad
```

For the five-sample diagnostic source, apply the [wide-sample changes](wide-spans.patch) to a copy of the earlier [cached-room project](../build/cached-rooms-project/project.gbsproj). Applying the [adaptive changes](adaptive-spans.patch) on top reproduces the packaged adaptive project.
