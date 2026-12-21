# Hardware sprite layouts

The playable cartridge uses horizontal groups for close soldiers whose projected height fits the 112-pixel playfield. Each group can span up to three rows of 8 × 16 strips. A taller soldier keeps the previous layout. The rule uses projected size everywhere in the game. The source artwork, screen position and projection scale are identical across the tested layouts. [Playable ROM](../build/doom-sprite-splits.gbc) · [Side-by-side gameplay at actual speed](../build/sprite-splits-gameplay.mp4) · [Annotated rifleman](../build/sprite-split-layouts.png)

## What the experiment measured

We ran 42 configurations, including the previous build. Three grouping rules produced the same ROM, leaving 40 distinct binaries. Each configuration ran six Hangar cases in both textured and dithered + color views. The longer trials added five computer-room camera/input combinations in both dithered views, a firing pair, the entrance and fights elsewhere in the episode. The previous build and selected layout both ran enemy encounters in all nine missions. [504 six-second cases](../build/sprite-splits-trials.csv) · [750 longer cases](../build/sprite-splits-sustained.csv)

| Layout | Color opening turn + fire, visible FPS | Color five moving views, scenery FPS | Grayscale five moving views, scenery FPS | Color / grayscale two-soldier fight, visible FPS |
| --- | ---: | ---: | ---: | ---: |
| Previous layout | 5.31 | 6.34 | 6.61 | 7.47 / 5.31 |
| One 16-pixel row per group | 4.31 | 5.97 | 6.32 | 5.14 / 7.37 |
| Broad sections at every size | 5.97 | 6.59 | 6.40 | 7.63 / 4.73 |
| Broad sections for poses wider than 40 pixels | 6.80 | 6.74 | 6.34 | 7.63 / 6.39 |
| **Broad sections for poses up to 112 pixels tall** | **5.64** | **6.62** | **6.63** | **7.63 / 6.39** |

The selected layout improved average moving scenery in both dithered views and improved sustained firing at the two soldiers in each. In the default color view, the same computer-room right turn while firing for twelve seconds went from 5.97 to 6.80 visible FPS. The side regions that exclude the weapon increased from 5.89 to 6.55 FPS. Over five moving views the average whole-playfield rate increased from 6.49 to 6.77 in color and dipped from 6.66 to 6.63 in grayscale. The longest interval between visible updates in the color right-turn fight increased from 39 to 46 LCD refreshes. A higher average can still include a longer pause.

The six textured cases gave the same visible rates in the previous and selected builds. The default color entrance turn reached 25.72 visible FPS in both over twelve seconds. Sustained enemy-pair turns in Toxin Refinery and Phobos Lab also stayed at 1.58 and 1.41 visible FPS. Sprite grouping alone falls well short of the combat target in those rooms.

A separate diagnostic hid the world actors while keeping the game simulation, sound, world renderer and weapon active. A six-second computer-room right turn increased from 6.64 to 10.12 visible FPS. Bypassing the entire sprite pass produced 9.79 visible FPS and 9.62 background page flips per second. With all actors visible the Hangar entrance produced 25.38 FPS over the same duration. Reaching 20 FPS in the computer room also requires work outside sprite drawing. [Sprite-pass diagnostic](../build/sprite-splits-diagnostic.csv)

## How the groups work

The engine splits each precomputed close pose during asset generation, trims transparent edges and stores the offsets of the groups. The runtime chooses which strips fit the hardware sprite budget and composites overflow in software. Changing group boundaries can change which area requires clipping or CPU drawing. Splitting a group also costs another descriptor read and another pass through visibility and allocation. In the illustrated pose all three layouts cover the same 27 nonempty strips. The previous and selected layouts use three groups. The single-row layout uses six.

The experiments also tried vertical groups, two-column groups, different maximum group sizes, head-first and feet-first order, largest-first ordering and packing around empty space. Other builds assigned exposed strips to hardware when actors overlapped, changed the small-sprite cache order, or added native poses for imps and larger monsters. Separating exposed strips helped one short textured fight but reduced the Toxin Refinery encounter from 1.58 to 1.16 visible FPS. The extra monster poses also failed to improve the Phobos Lab encounter.

All 973 stored projections decoded from the rebuilt ROM matched the source patch at its projected size and in the cartridge palette. Both Hangar riflemen stayed visible for 1,440 consecutive LCD refreshes across standing and turning checks. The stairwell tests covered the hidden landing items, visible corpse and both pillars. Six partially covered barrel silhouettes, a seventh actor firing under sprite pressure, all six weapon animations and 460 refreshes in each of the nine maps passed.

## Reading and repeating the tests

PyBoy runs the actual CGB ROM with sound enabled. Each case starts from a fresh emulator at matching coordinates and heading, allows 90 LCD refreshes to settle, then holds the indicated controls. The short runs last 360 refreshes. The longer runs last up to 720 and stop when the player leaves gameplay. Each CSV records the actual duration. Visible FPS counts changes anywhere in the 160 × 112 playfield. Scenery FPS counts changes in two peripheral 48 × 56 regions outside the centered gun. Actors entering these regions can also count. Background page flips are recorded independently. Physical Chromatic frame pacing has not been measured.

The CSV names for the table rows are `baseline`, `bands`, `rows`, `wide5` and `short7`. The sustained data uses view 1 for dithered + color and view 3 for grayscale. The short tests also use view 0 for textured. Reproduce the selected layout from the Cartridge directory with the Doom 1.9 shareware IWAD and a Python environment containing PyBoy, NumPy and Pillow.

```sh
python3 tools/close_poses.py /path/to/DOOM1.WAD --engine plugins/phobos/engine
# Build project.gbsproj with the ModRetro Chromatic plugin.
python3 tests/benchmark_half_height.py --baseline build/doom-native-posts.gbc --rom build/doom-sprite-splits.gbc --wad /path/to/DOOM1.WAD --output /tmp/split-short.csv --candidate-label short7
python3 experiments/benchmark_sprite_splits.py --rom build/doom-sprite-splits.gbc --wad /path/to/DOOM1.WAD --mode 1 --missions 1 2 3 4 5 6 7 8 9 --label short7 --output /tmp/split-color.csv
python3 experiments/benchmark_sprite_splits.py --rom build/doom-sprite-splits.gbc --wad /path/to/DOOM1.WAD --mode 3 --missions 1 --label short7 --output /tmp/split-gray.csv
python3 experiments/test_close_poses.py --rom build/doom-sprite-splits.gbc --wad /path/to/DOOM1.WAD --soldiers-only
python3 experiments/test_native_oam.py --rom build/doom-sprite-splits.gbc --wad /path/to/DOOM1.WAD
```
