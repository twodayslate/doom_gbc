# Full-height gameplay and the cost of rendering the world

The playable experiment keeps the 160 × 112 world view and all three gameplay rendering modes. Its strongest improvement is turning in the Hangar computer room. Over 54 paired-enemy turns distributed across all nine missions, mean visible frame rate moved from 6.02 to 6.15 FPS. Sixteen turns improved, 25 tied and 13 slowed. The original release remains the default. [Experimental ROM](../build/doom-cached-rooms.gbc) · [Side-by-side gameplay video](../build/full-height-gameplay.mp4) · [Episode measurements](../build/cached-rooms-episode.csv)

## Full gameplay

Each trial started at the same E1M1 position and angle, settled for 90 LCD refreshes and held the same inputs for 360 refreshes (about six seconds). Both emulated games ran independently with damage, firing and audio active. Visible FPS counts changes in the playfield above the HUD. World flips, longest frame holds, ammunition and audio are recorded separately. During a stationary fight the weapon can change when the world map stays on the same page. [Gameplay measurements](../build/cached-rooms-gameplay.csv)

| Scene and input | Dithered + color, release → experiment | Textured, release → experiment |
| --- | ---: | ---: |
| Computer room, turn right | 4.81 → 6.80 | 7.47 → 7.80 |
| Computer room, turn left | 5.14 → 6.47 | 7.63 → 7.47 |
| Computer room, turn and fire | 4.81 → 4.98 | 5.97 → 5.81 |
| Entrance, turn right | 17.25 → 17.42 | 19.41 → 19.58 |
| Two enemies, fire in place | 4.65 → 6.47 | 9.46 → 8.63 |
| Hangar door, use and advance | 3.32 → 2.99 | 4.98 → 5.14 |

During the dithered computer-room right turn, the longest hold fell from 35 LCD refreshes to 31. That still leaves a half-second pause. For the two-enemy firing trial, the longest hold went from 31 to 47 refreshes despite the higher average.

## Changes in the experimental project

- The asset generator precomputes 973 near projections for the three human enemy types, indexed by pose and depth. Each image is split into native 8 × 16 strips grouped into pieces that fit a hardware slot. The same existing depth, stair clipping and per-scanline limits apply. The software compositor draws overflow. The 973 projections decode from the built ROM to the same four shade indices and silhouette as the independently projected source art. They occupy about 935 KiB of previously unused banks in the 8 MiB cartridge.
- The software compositor uses an assembly inner loop to publish changed tiles. A stationary camera can reuse the world tile map and attributes when an actor changes. A camera or sector redraw invalidates that copy. Views with dynamically assigned shoreline graphics use the existing redraw.
- Refilling the nearby collision map handles eight blocks per row in registers. Across 36 cache positions on all nine maps, the time from entry through sealing the outer edge fell by 14.8% in aggregate. All 147,456 output cells in each build matched the decoded level. [Cache measurements](../build/cached-rooms-collision.csv)

The computer-room turn now spends 49.5% of emulated cycles drawing world columns, 13.3% compositing software sprites and 5.5% presenting the frame. The corresponding release shares were 36.7%, 36.5% and 6.4%. These are inclusive samples in independently running fights. [Native cycle profile](../build/cached-rooms-cycle-profile.csv)

## Separating geometry, scenery and game simulation

In the playable candidate, suppressing world actors only during drawing retains the weapon, walls, grilles, thinkers and audio. It raises the dithered computer-room right turn from 6.80 to 8.79 FPS. Bypassing the entire object pass, including the masked foreground and weapon, reaches 9.13 FPS. At the exit grilles, hiding actors alone yields 4.98 FPS. [Pass-by-pass measurements](../build/cached-rooms-sprite-budget.csv)

A separate diagnostic uses the release's simpler full-width span renderer. It loads all 87 Hangar objects, runs the original gameplay and sound, and draws geometry without actor or weapon images. The three span lookup pages were moved away from the game’s projected-actor storage. Shots consume ammunition and enemy attacks reduce health. The six-second clock stops on death. [Diagnostic source patch](geometry-thinkers.patch) · [Simulation measurements](../build/geometry-thinkers-performance.csv)

| Scene, turning right | Geometry alone | Geometry with live game simulation | Geometry with live simulation, turning and firing |
| --- | ---: | ---: | ---: |
| Entrance | 32.19 FPS | 29.53 FPS | 28.04 FPS |
| Computer room | 30.86 FPS | 19.41 FPS | 16.43 FPS |
| Exit grilles | 34.01 FPS | 16.43 FPS | 14.27 FPS |
| Exit passage | 33.02 FPS | 24.39 FPS | 19.74 FPS |

The entrance is close to the 30 FPS target before adding visible actors. For the computer room, even this stripped-down renderer needs more headroom to sustain 20 FPS during combat. The next implementation worth testing is to use span rendering for plain walls and planes in the playable dithered views, preserving the depth and raised-floor masks that the sprite renderer consumes. Door panels, switches and masked grilles still need their detailed paths.

## Reproduction

The [experimental project](../build/cached-rooms-project/project.gbsproj) is ready for the Chromatic native builder. Its [source patch](cached-rooms.patch) applies to a separate copy of the release project. Generate its additional assembly data with the same episode IWAD. The native builder should capture debug artifacts for the symbol-based diagnostics.

```sh
variant="$(mktemp -d)"
cp -R assets plugins project project.gbsproj "$variant/"
patch -d "$variant" -p1 < experiments/cached-rooms.patch
python3 tools/close_poses.py /path/to/DOOM1.WAD --engine "$variant/plugins/phobos/engine"
```

```sh
python3 tests/benchmark_half_height.py --baseline build/doom.gbc --rom build/doom-cached-rooms.gbc --candidate-label cached-rooms --wad /path/to/DOOM1.WAD --output build/cached-rooms-gameplay.csv
python3 experiments/profile_sprite_budget.py --rom build/doom-cached-rooms.gbc --wad /path/to/DOOM1.WAD --output build/cached-rooms-sprite-budget.csv
python3 experiments/benchmark_cache_window.py --baseline build/doom.gbc --rom build/doom-cached-rooms.gbc --wad /path/to/DOOM1.WAD --output build/cached-rooms-collision.csv
python3 experiments/test_close_poses.py --rom build/doom-cached-rooms.gbc --wad /path/to/DOOM1.WAD
python3 experiments/test_native_oam.py --rom build/doom-cached-rooms.gbc --wad /path/to/DOOM1.WAD
```

For the geometry-with-simulation comparison, apply `experiments/geometry-thinkers.patch` to a fresh release project copy, build its ROM, and pass it to `experiments/benchmark_geometry_thinkers.py --live` alongside `--original`, `--wad` and `--output`.
