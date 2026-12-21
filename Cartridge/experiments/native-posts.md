# Rendering Doom's walls during turns

The playable ROM reaches 25.7–25.9 visible FPS at the Hangar start and 29.5–29.6 at the Phobos Lab start. In the Hangar computer room a turn while firing reaches 5.3 FPS. The engine still falls short of 30 FPS in ordinary gameplay and 20 FPS in combat. [Playable ROM](../build/doom-native-posts.gbc) · [Before and after in motion](../build/native-posts-gameplay.mp4) · [Three matched stills](../build/native-posts-comparison.png)

## What changed

The default dithered-and-color view now runs the ordinary Doom material renderer on fewer wall columns while turning. Neighboring tiles share one centered ray, including its wall depth and its clipping data for objects. A background column covers 32 pixels on broad surfaces and 16 in cabinet sectors. Hazard shores, nearby doors and staircases can require the native eight-pixel columns. The HUD, gun and actors retain their own pixel positions. Releasing the turn redraws at native detail. Planes reuse precomputed shade rows and the sprite compositor tracks the portion of its tile atlas it actually allocated. The texture setting and the diagnostic geometry view are accessible through their existing controls.

Doom's low-detail routine draws neighboring screen columns from one sample. Wolfenstein 3D accumulates compatible wall columns before drawing them. Rdust's Game Boy engine takes one ray per eight pixels, shares tiles between identical columns and quotes about 28 FPS on a textured walk through its water mill. Its developer reports 22 FPS with floor textures and 30 with textures off. Those figures describe a different map and workload. [Doom column renderer](https://github.com/id-Software/DOOM/blob/master/linuxdoom-1.10/r_draw.c) · [Wolfenstein wall renderer](https://github.com/id-Software/wolf3d/blob/master/WOLFSRC/WL_DRAW.C) · [Rdust's description and measurements](https://www.reddit.com/r/retrogamedev/comments/1y8oo4w/update_on_the_gb_3d_engine_wall_and_floor/)

## Measurements

The baseline is the previous adaptive-span cartridge. The measurements use consecutive changes to the top 160 × 112 pixels at the native CGB refresh rate. Repeated LCD pictures count once. Gameplay includes the level's actors, controls, weapon and sound. Geometry diagnostics remove actors and the weapon. Each gameplay turn starts on a fresh emulator from the same map coordinates.

| Dithered + color, visible FPS | Previous build | Updated engine |
| --- | ---: | ---: |
| Hangar start, 30 seconds, left / right | 20.84 / 20.74 | 25.68 / 25.88 |
| Phobos Lab start, 30 seconds, left / right | 22.33 / 21.97 | 29.57 / 29.50 |
| Computer room, six seconds, left / right | 6.30 / 5.97 | 7.30 / 5.97 |
| Computer room, turning right and firing | 4.31 | 5.31 |
| Computer room, geometry-only right turn | 29.03 | 33.35 |

During the first complete revolution after input, the updated Hangar produces 25.13–25.46 FPS and Phobos Lab 28.87–28.88. Later revolutions produce 25.71–25.97 and 29.57–29.64 respectively. The geometry-only turns at the entrance, armor landing, exit passage and computer room all reach 32.52–33.68 FPS. Geometry-only walking ranges from 17.01 while backing off the armor landing to 31.52 in the exit corridor at walking speed. [First and later revolutions](../build/native-posts-revolutions.csv) · [Matched geometry and gameplay](../build/native-posts-geometry.csv) · [Combat and controls](../build/native-posts-gameplay.csv)

Across 51 six-second cases in all nine maps, 46 remained in gameplay in both builds. Their median increased from 12.45 to 14.35 FPS. Thirty of those matched cases improved, and ten reached 20 FPS. Phobos Anomaly's start regressed from 25.38–25.72 to 23.56 FPS. The CSV retains the five cases that left gameplay in either build. [Episode sweep](../build/native-posts-episode.csv)

In the computer-room right turn the world renderer consumes 47.8% of emulated cycles, drawing the objects 34.9%, and presenting the completed frame 6.5%. Wall-column rendering accounts for 35.1% inside the world renderer. Software sprite compositing accounts for 25.9% inside object drawing. The nested percentages overlap their parent. [Cycle samples](../build/native-posts-profile.csv)

## What the other experiments showed

- Alternating a simple geometry shader and the material shader across one frame left a streak on the Hangar landing. A uniform geometry pass with sprite clipping erased the computer room's brown walkway markings.
- Storing full rendered views by heading had too few useful hits to justify the extra cartridge RAM. Predicting headings that required native detail and publishing ready maps in the VBlank interrupt did little for the two sustained start turns. The interrupt prototype also failed a sprite regression.
- Forcing the whole frame to native detail near a potentially obscured actor dropped the Hangar start to about 19–20 FPS. The shipped path copies the wall silhouette with each drawn post and returns to the native view when the turn stops.
- In the computer-room right turn, reading static floor tiles from ROM cut the software-sprite share from 25.9% to 18.8% and produced 6.97 FPS. The same prototype fell to 4.98 FPS while firing. A two-tile cache reached 5.81 FPS while firing and 5.97 turning right. The delivered ROM uses the compositor that passed the episode and shooting checks. [Six gameplay tests for each candidate](../build/native-posts-trials.csv)

The visibility checks cover both soldiers for 1,440 LCD refreshes, the seventh actor while firing, six partially hidden barrel silhouettes and the Hangar stair crest. The geometry test verifies all 160 LCD columns on both display pages at all nine starts. At the Hangar and Phobos Lab starts, an additional check watches the displayed buffer switch back to eight-pixel columns after releasing the turn in both playable and geometry-only modes. The trigger check registers all 64 single-refresh taps. These checks and rates were obtained on PyBoy. Hardware frame pacing remains unmeasured.

## Reproduce

Build the project with the ModRetro Chromatic plugin or GB Studio. Use Python with PyBoy, Pillow and NumPy, and supply the Doom 1.9 shareware IWAD. Run from the Cartridge directory.

```sh
python3 experiments/benchmark_turn_revolutions.py --rom build/doom-adaptive-spans.gbc build/doom-native-posts.gbc --wad /path/to/DOOM1.WAD --output build/native-posts-revolutions.csv
python3 tests/benchmark_geometry.py --baseline build/doom-adaptive-spans.gbc --baseline-geometry --rom build/doom-native-posts.gbc --wad /path/to/DOOM1.WAD --min-turn-fps 30
python3 tests/test_geometry_width.py --rom build/doom-native-posts.gbc --wad /path/to/DOOM1.WAD --check-posts
python3 experiments/benchmark_sector_spans.py --rom build/doom-adaptive-spans.gbc build/doom-native-posts.gbc --room-table-rom build/doom-sector-spans.gbc --wad /path/to/DOOM1.WAD --output build/native-posts-episode.csv
```
