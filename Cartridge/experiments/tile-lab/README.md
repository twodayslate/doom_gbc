# Project a full view before choosing tiles

This is an independent renderer and timing experiment. [BX3D](https://www.bxfoundry.com/bx3d/) describes a shared 8×8 library across precomputed angles. [Breathing Earth](https://www.bxfoundry.com/breathing-earth-nes/) also prepares walking views and applies ordered dithering. [nes3d](https://github.com/vidstige/nes3d) discusses pattern clustering with flips. These are research references. No code, textures or pictures from the demos are required.

See the [four-way cartridge study](four/README.md) for the 16 combinations and paired-cache follow-up. See the [cartridge cache experiment](mapping/README.md) for a direct comparison of 21 stored views, the desktop projector and three alternative tile lookups.

## Play the Hangar projection interactively

On a desktop with Python, PyBoy 2.7.0, NumPy, Pillow and a C++17 compiler named `clang++`, build the current cartridge with debug symbols. Run the [interactive player](play.py) from `Cartridge/` with the same IWAD you used to build the ROM.

```sh
python experiments/tile-lab/play.py --rom build/doom.gbc --wad "$WAD"
```

The player looks for `build/doom.gbc.debug/symbols.noi`. Supply `--symbols path/to/symbols.noi` for a different location. Press **Enter** to start, use the **arrow keys** to move and turn, **A** to shoot, **S** to interact and **Backspace** to cycle weapons.

This desktop option uses the replay’s projector and the patterns and colors stored in the current cartridge. It projects each new camera view using live floor and ceiling heights, including moving doors. You can leave the recorded path. The replay’s smoothing pass uses future frames, so individual tile choices can differ during free play. The game still handles controls, collision, actors, weapon, HUD and sound. The extra projection runs only in the default shared-tile mode in E1M1. Other modes and levels run entirely on the emulated cartridge.

## Host-assisted Hangar replay

[Complete replay](../../build/tile-lab/hangar/Hangar-shared-tiles.mp4) · [Six paired screens](../../build/tile-lab/hangar/compare.png) · [Recorder](hangar.py)

The left column shows the complete v89 cartridge. The right column uses the same 240 patterns, five palettes and projection as the earlier shared-tile gameplay experiment. Each row compares the same refresh from the same joypad sequence. The computer supplies the background maps to PyBoy. The cartridge still runs movement, collisions, attacks, pickups, depth tests, foreground composition, HUD and sound effects. The ROM on disk is unchanged.

1. Replay the existing v89 controller sequence from boot. Read camera position, heading, sector, interpolated eye height and every floor and ceiling at each of 1,734 draws.
2. Project the views on the host. Reuse the existing tile library and stabilize the sequence with clamped endpoints. The camera and moving sector heights together identify each view.
3. Replay the same inputs with the new pattern data in the emulator. Supply the prepared maps before masked surfaces and actors, preserving the live switch. Foreground timing shifted some requests, so the host projected 145 additional states as they occurred. All 1,732 background draws in this pass used the shared library.
4. Verify the actor deaths, inventory, exit and tally. Both runs ended with 6/6 enemies, 3/3 secrets, 29% items and a game clock of 2:14. The exported video has 8,765 refreshes including the results. Its playback cadence cannot establish cartridge throughput because projection, map lookup and transfer are external.

The first trial wrote patterns directly into VRAM. After a crowded fight, 39 patterns had changed because the compositor restored borrowed tiles from its usual backing data. The replay now supplies the new source patterns during initialization and restoration, moves tile 5 to bank 1 slot 116, and keeps the fifth palette consistent across lighting changes. Checks every 200 draws found no changed resident patterns.

For the opening view, compare raw RGB values at every pixel in rows 0–111 of each capture's zero-based frame 160 with frame 0 of the original tile-lab walk. Exact agreement rose from 54.22% to 95.49%. This checks a single shared camera against the earlier experiment. It says nothing about similarity to the PC game. The sequence used to stabilize edges differs between the two tests. The green corridors remain dark.

To reproduce from Cartridge, prepare the usual tile-lab inputs including `rails-live.npz` and the pinned v89 cartridge. Use the PyBoy 2.7.0 interpreter with NumPy, Pillow, clang++ and FFmpeg installed. Allow about 1.3 GiB for both raw captures.

```sh
PYTHONPATH=tests:tools python3 experiments/tile-lab/hangar.py
```

## First trial

The column experiment could move one split inside a tile. Here a pinhole camera traces both axes at twice the output resolution from the local geometry fixture. The renderer walks intersections in depth order for each ray. Portal floors and ceilings clip what is visible beyond them. All 20 material patterns are generated locally from math, including plating, slats, a ridge skyline, instrument lights and separate liquid and step surfaces. An early projection showed solid walls between sectors open to the sky. A shared-sky ceiling now keeps the sky visible above the lower roof. The projector uses only geometry, names identifying surface classes and camera coordinates. The PC framebuffer is kept out of projection and compression.

The encoder chooses one four-color RGB555 palette per tile, projects samples onto its color ramp and applies a fixed dither before matching a 2bpp pattern. A library of straight cuts and solids plus iteratively fitted patterns supports both hardware flips. The training inputs are synthetic views around four positions and along one walk. The 123 audit pictures do not enter training. Some cameras overlap the motion set.

* [CGB transfer](transport/README.md) verifies complete 160 × 112 framebuffer images and the display-only upper bound. This is a standalone diagnostic.
* [Live timing](live/README.md) exercises a five-palette, 240-tile version on the existing v84 timing fixture. One camera group fits at a time. All [1,264 map and depth records and 28 sampled screens](results/mixed-checks.csv) passed verification. [Measurements](results/mixed-timing.csv) include intentionally out-of-range walks. Exclude the longer forward and attack runs because the fallback expects the original artwork.
* The normal project, preview and cartridge remain unchanged. Results are emulated. There is no complete movement cache, live door system or new game release here.

## Second trial and decision

**Use the shared straight-edge library as the next geometry baseline.** The strongest gain was on the reference surface boundaries, where agreement rose from 23.72% to 42.11%. The largest remaining concern is storage and camera transitions. Even the new best overall result left 108 of 123 scenes below 50%. The normal build stays unchanged.

[Accuracy](results/accuracy.csv) · [Individual scenes](results/scenes.csv) · [Matched motion](results/stability.csv) · [Live timings](results/timing.csv) · [Transfer timing](results/transfer.csv) · [Hardware scrolling](results/scroll.csv)

### Static comparison

The [previous audit](../pixel-audit/README.md) defines the scores. PC color is averaged in 4 × 4 blocks, then aligned with the 160 × 112 viewport. The match test allows two RGB555 steps in every channel. Boundary match uses only the 134,702 pixels in the PC surface transition mask. It measures color near edges. The mean absolute error uses the full 0–255 channel range. All 123 views use identical camera coordinates, eye and heading, with the same open-shutter setting. Actors and HUD are excluded. Each trial's RGB comparisons use the captured CGB framebuffer after a separate pixel-exact check against the submitted maps.

| Run | Change from the initial method | Match | Boundaries | Mean error | ≥50% |
|---|---|---:|---:|---:|---:|
| Glide | Existing 20-column control | 31.17% | 23.72% | 40.84 | 13 |
| plain | Project first, no dither | 36.00% | 41.68% | 31.46 | 15 |
| mixed | Fixed ordered dither at 0.34 levels | 35.90% | 41.76% | 31.47 | 15 |
| bold | Stronger dither at 0.91 levels | 35.53% | 40.83% | 31.67 | 12 |
| fine | 480 resident patterns, 32 updates, eight palettes | 35.85% | 40.05% | 31.50 | 12 |
| joint | Choose palette, pattern and flips together | 36.15% | 41.99% | 31.38 | 14 |
| calm | Joint plus neighbor consistency on motion sequences | 36.15% | 41.99% | 31.38 | 14 |
| lit | Lift shadows and retune five palettes | 25.12% | 34.74% | **30.90** | 4 |
| contrast | Raise contrast and darken grooves | 28.73% | 34.23% | 31.89 | 7 |
| stream | High contrast, eight palettes, 456 patterns and 56 updates | 26.45% | 30.35% | 32.48 | 6 |
| trim | Sharpen edges with limited exposure changes | 35.15% | 41.24% | 31.84 | 12 |
| rails | Joint with 44 additional slots reserved for linear details | **36.24%** | **42.11%** | 31.35 | 15 |
| detail | Limited exposure, 456 patterns and 56 updates | 34.19% | 37.74% | 32.00 | 12 |

The 123 views include 108 portal views. On the seven landmarks alone the mean fell from 52.35% to 47.91%. The stairs from below went from 66.58% to 70.08%, and the walkway from 82.87% to 87.16%. The closed door went from 42.49% to 21.42%, and the computer room from 37.97% to 28.55%. Both have newly designed details and different color distributions. Exact RGB555 matches across all scenery fell from 5.19% to 3.66%. The tolerance-based improvement does not imply an exact match.

### Motion

Joint search evaluates 240 patterns × four flips × five palettes, with a penalty for a mismatched tile mean. The motion pass optimizes the choice of the current or either adjacent view's pattern at the same screen position. It penalizes changes in the quantization error and switching tile IDs. The resulting map is deterministic for a given pose, independent of movement direction. Single frames use the spatial score only. The straight-edge variant reserves 44 of the 240 patterns for thin seams and adds a variance penalty on projected areas that are flat along one axis. This is applied without room IDs.

The matched comparison runs 48 poses per segment, across one walk and four turns. For each pixel where the new unsimplified projection changes by at most four 8-bit steps in every channel, count a jump when the output changes by at least 24 in any channel. The source for this mask is our own projection, so this is primarily a compression diagnostic. The pooled jump rate fell from 3.29% for joint to 2.25% for calm. Rails had 2.40% and Glide had 3.55%. The walk alone regressed from 3.26% for Glide to 3.96% for rails. Strong contrast with 56 dynamic tiles reached 12.62% pooled. The [live tests](live/README.md) separately count quick returns to a previous color index. More of those occur in the detailed images, including during the short walk. Inspection in motion still matters.

### Emulated gameplay cost

| Test | Previous Glide | Rails |
|---|---:|---:|
| Turning at entry | 34.64 | 35.04 |
| Turning and firing near two enemies | 30.36 | 31.36 |
| Computer room with fire | 23.39 | 26.63 |
| Walkway with fire | 21.65 | 25.38 |
| Turning on stairs | 30.36 | 34.59 |
| Short walk | 21.72 | 33.94 |
| Short walk while firing | 14.93 | 20.36 |

These are changes to the indexed background per emulated second with simulation and sound enabled. Timed runs use no CPU hooks. Actor positions are controlled for the entry combat tests. The walks last only 44 refreshes, about 0.74 seconds. The largest unchanged interval on that firing walk fell from 184 to 100 ms. In the longer test only 24 of 34 firing draws used the prepared data. The longer trials leave the sampled region and can show invalid fallback graphics. They are excluded from these claims. The temporary images use the earlier depth records, so unchanged clipping data does not guarantee exact alignment of sprites with new surfaces.

### Playing with the live foreground

[Replay inputs and checks](gameplay.py) · [Rates](results/gameplay.csv) · [Per-refresh events](results/events.csv)

Eight independent takes show the shared 240-tile renderer with the existing player, weapon, HUD, AI, damage and pickups. Each starts the v84 timing fixture at a prepared camera. The camera groups are linked separately. The entry walk has no pickups in reach, so three takes temporarily reposition existing objects before boot. The two room fights keep the original actor positions. Only joypad input drives each take after setup. Sound emulation runs during measurement. The video is silent.

| Start (s) | Take | Relocated before boot | Whole clip view/s | D-pad view/s | D-pad background/s |
|---:|---|---|---:|---:|---:|
| 0.00 | Turn at entry | None | 27.57 | 31.49 | 33.66 |
| 1.09 | Walk forward and back | None | 34.06 | 34.27 | 33.29 |
| 3.11 | Collect ammo and armor | Clip and armor | 27.28 | 29.86 | 28.90 |
| 5.24 | Collect, equip and fire shotgun | Shotgun and soldier | 20.71 | 22.18 | 22.18 |
| 8.14 | Walk and fire at two soldiers | Two soldiers | 26.28 | 20.63 | 22.81 |
| 10.65 | Aim and fire in computer room | None | 17.54 | 20.26 | 18.13 |
| 13.33 | Exchange fire with ledge enemy | None | 19.17 | — | — |
| 17.40 | Turn on stairs | None | 19.41 | 29.86 | 31.06 |

View/s counts RGB changes in the top 160 × 112 pixels, including the weapon and actors. The recording retains the entire 160 × 144 LCD. Background/s counts indexed background changes on page flips. Display and page events can fall on opposite sides of an input boundary. D-pad columns count only refreshes with directional input held, including response delay. These samples span just 35–62 refreshes each. The whole clip also includes pauses, recoil and movement after release. The stationary ledge fight reused a single background throughout. Its 19.17 view changes per second measure foreground activity only. None of these figures establishes a sustained frame rate across the level.

Ammo rose from 50 to 60 and armor from 0 to 100. The shotgun supplied eight shells, auto-equipped and spent one shell on a kill. In the moving fight the pistol spent five rounds and picked up five, leaving the counter unchanged overall. Both computer-room soldiers died and player health fell to 88. The elevated enemy launched two type-29 missiles. The first disappeared on the refresh where player health fell from 100 to 91. The second remained active after the enemy died. The enemy is small against a dark wall and the ledge is still hard to distinguish.

Unhooked timing was repeated with separate lookup and fallback probes. The observed player, inventory, enemy and projectile states matched at every refresh. There were 309 completed background draws, zero fallback calls and no overflow flags. A second run reproduced all 1,119 raw LCD frames and both CSVs exactly. This checks selected in-range views in PyBoy. Free traversal between prepared cameras, opening doors and physical hardware remain untested here.

### Why the other performance numbers differ

The [transfer test](transport/README.md) can publish 59.73 prepared screens/s with 56 pattern uploads per frame. It consumes all eight background palettes and both banks. No actors, gameplay, audio or scene selection run in this test. PyBoy skips the GDMA stall. A separate padded control models the cost. The highest-detail path uses approximately 8,368 of 9,120 double-speed VBlank cycles including margin. This makes it a visual upper bound with very little time for other VBlank work.

The [hardware pan](pan/README.md) uses the Game Boy scroll register. A 640 × 112 cylindrical strip provides a full turn. A new 28-byte column arrives once per four refreshes, averaging seven bytes per refresh. Each of four cameras used both a common 240-pattern library and a separately optimized 512-pattern library. All eight tests returned 59.73 visible changes/s with zero errors in 641 checked frames per test. The scroll itself makes no DMA calls. The camera stays fixed. Straight horizontal edges visibly bow at the sides, and crossing to a new position remains untested.

### Storage

One uncompressed 20 × 14 map with attributes takes 560 bytes before depth. Storing all 256 headings at each of the previous grid's 7,594 cameras would require 1,088,675,840 bytes for maps alone. The strips use 2,240 bytes per camera, or 17,010,560 bytes overall before any tile library, depth, doors or game logic. The four per-camera 512-pattern tests additionally need 8,192 bytes of art each. The 240-pattern version shares 3,840 bytes of art across the four positions. A practical follow-up would encode repeated strips and differences between neighboring positions, then measure a real camera handoff with the correct depth and a safe fallback.

## Reproduce

Run `./experiments/tile-lab/run.sh` from Cartridge after preparing the [pinned scene inputs](../scene-tiles/README.md) and [column benchmark captures](../column-width/README.md). The script uses the installed Chromatic PyBoy interpreter or `PYTHON`, NumPy, Pillow, GBDK, clang++, RGBDS and FFmpeg. Outputs go to `build/tile-lab`. No network data is used.

* `quick.png`, `comparison.png` and `more.png` show enlarged unchanged LCD pixels. The full comparison includes the averaged PC reference. The shared result is rails. The 56-update result is stream.
* `motion.mp4` plays the same 240 pose sequence for each renderer at 20 poses per second. It deliberately removes differences in playback speed. `scroll.mp4` shows the four local-library turns in parallel at emulated speed. Both are silent background diagnostics.
* `gameplay/gameplay.mp4` shows eight cuts at the original 262144/4389 Hz with repeated frames intact. `gameplay/gameplay.png` contains six sample screens. To repeat only this test, run `gameplay.py` using the environment in `run.sh` and the existing `rails-live.npz`. The output folder also contains the raw per-take LCD arrays and the two gameplay CSVs.
* The committed CSVs record the named experiments. Binary ROMs, saved reference art, derived visual comparisons and local inputs stay out of source control.

The final rails rerun reproduced the entire timing and validation CSVs byte for byte. The independent decoder and emulator also agreed on all static and motion frames. The ModRetro ROM inspector validated the rails and stream transfer diagnostics, the stream sweep and the local entry panorama. No diagnostic was flashed.
