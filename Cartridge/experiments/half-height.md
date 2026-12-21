# Half-height gameplay renderer

This experimental cartridge renders the Hangar playfield at 160 × 56 logical pixels and displays each row twice at 160 × 112. It preserves the original horizontal ray sampling, camera, actors, player weapon, HUD and sound. The weapon and HUD retain their native vertical resolution.

The world already shares wall and floor patterns through the Game Boy tile map. The experiment also composites software sprites in four logical rows per tile. It compares the finished pattern with the tile immediately to its left, keeps each tile's palette separate and expands a unique pattern into eight hardware rows when uploading it. Alternating the vertical sample phase on world surfaces preserves checkerboard shading.

## Measured results

Each test runs the two ROMs from the same E1M1 starting pose with the same held inputs for 360 emulated LCD refreshes, about six seconds. Both machines simulate the original actors independently with sound enabled. Visible FPS counts changes to the 160 × 112 gameplay image. The CSV also records background page flips, the longest held frame, ammunition used and audio activity.

| Scene and input | Dithered + color, release → experiment | Textured, release → experiment |
| --- | ---: | ---: |
| Computer room, turn right | 4.81 → 5.97 | 7.47 → 7.96 |
| Computer room, turn left | 5.14 → 6.80 | 7.63 → 7.63 |
| Computer room, turn right and fire | 4.81 → 3.82 | 5.97 → 5.48 |
| Entrance, turn right | 17.25 → 17.09 | 19.41 → 19.58 |
| Two soldiers, fire in place | 4.65 → 5.48 | 9.46 → 6.47 |
| Hangar door, use and move forward | 3.32 → 2.82 | 4.98 → 4.48 |

During the computer-room right turn, the experiment spent 43.4% of emulated cycles drawing the world and 31.5% drawing objects. Turning and firing shifted those shares to 33.3% and 40.5%. The dedicated frame presentation routine used 5.6% and 6.4%, respectively. These are elapsed emulated cycles inside each routine, including its callees and any interrupts. The nested column renderer and software sprite compositor have separate entries in the profile.

The new adjacent-tile shortcut executed six times during the right turn and three times during the firing turn. Existing tile sharing was already substantial. In the initial computer-room frame, 144 of the 266 horizontal neighbor pairs referenced the same pattern and VRAM bank.

The screenshots retain the stair edges, the doorway opening and both soldier silhouettes. The soldiers lose facial detail, thin wall seams grow thicker and a closed door is still difficult to recognize up close. Removing each soldier independently confirmed that each contributed visible pixels across 36 consecutive refreshes in each tested view. The door opened with B and the player crossed its sector with Up. The published background tiles had identical scanline pairs in all four captured poses.

A separate full-turn regression check still exceeds its 31-unit heading-step limit in Dithered + color. The release ROM reached a 36-unit jump and the experiment reached 35. The fixed-duration FPS trials include those stalls.

[Play the experimental cartridge](../build/doom-half-height.gbc) · [Watch the side-by-side run with sound](../build/half-height-gameplay.mp4) · [Compare still frames](../build/half-height-comparison.png) · [Frame counts](../build/half-height-performance.csv) · [Cycle profile](../build/half-height-phases.csv)

## Reproduce

From the cartridge directory, make a fresh experimental project copy and apply the renderer patch. The commands below use a new temporary directory and the GB Studio CLI.

```sh
variant=$(mktemp -d)
cp -R assets plugins project project.gbsproj "$variant/"
patch -d "$variant" -p1 < experiments/half-height.patch
gb-studio-cli make:rom "$variant/project.gbsproj" "$PWD/build/doom-half-height.gbc"
python3 tests/benchmark_half_height.py --baseline build/doom.gbc --rom build/doom-half-height.gbc --wad /path/to/DOOM1.WAD --output build/half-height-performance.csv
```

For cycle profiling, build both ROMs using the Chromatic plugin with `captureDebugArtifacts: true` so each has a matching `.gbc.debug/symbols.noi`. The benchmark and profiler use PyBoy, NumPy and Pillow.

```sh
python3 experiments/profile_half_height.py --rom build/doom.gbc build/doom-half-height.gbc --wad /path/to/DOOM1.WAD --output build/half-height-phases.csv
```
