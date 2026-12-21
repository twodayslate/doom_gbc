# Faster first-shot queries and the next renderer experiments

The current cartridge rejects objects outside a conservative camera-facing box before projecting possible targets. This applies to fists, chainsaw, guns and rocket autoaim throughout the episode. It keeps the exact projection, actor-radius, sight, hit and target-order rules after that rejection. [Current ROM](../build/doom-aim-bounds.gbc) · [Measurements and verification bundle](../build/aim-bounds-data.zip)

In 1,728 controlled native old/new comparisons, every returned target list was byte-identical, and every new query used fewer cycles. The median reduction per paired query was about 77%. Full-game gains are smaller and vary by encounter. Crowded fights still fall well short of 20 FPS.

## What changed

The former first-shot path inspected every shootable map object and performed expensive software multiplications on most of them. Reusing projections within a batch of weapon ticks helped repeated fire, but each changed camera pose still paid that initial cost. Original Doom's [block-local object iterators](https://github.com/id-Software/DOOM/blob/master/linuxdoom-1.10/p_maputl.c) and Wolf64's [frustum bounding-box collection](https://kweepa.itch.io/wolf64/devlog/1632375/tech-breakdown-for-wolf64) suggest rejecting unrelated objects before the expensive math.

The [importer](../tools/aim_bounds.py) now builds outward-rounded world-space bounds for all four aiming ranges and 64 headings. Remaining quadrants rotate those boxes. It uses exact rational arithmetic and the actual rounded sine-table norm. The bounds also lie inside the previous square range limit. A register-based [six-byte actor iterator](../plugins/phobos/engine/src/states/hitscan.c) applies type, live-state and unsigned position comparisons in map order. Only survivors reach the existing dot products.

The table occupies 2,048 bytes at bank 505:4000. Reading eight bytes per new query keeps that data out of the lower ROM banks needed by executable kernels. Temporary bounds and the end pointer occupy fixed WRAM CE90–CE99, after the mixer trampoline and projection-cache fields. Sprite dimensions, textures, render resolution, target order, random rolls and per-pellet sight checks use the preceding implementation.

This remains a linear scan of actor records. It removes most projections; it does not remove map traversal. Future tighter cone envelopes or a maintained spatial index could reduce that further. The existing ±959 active list cannot replace a 2,048-unit gun query without losing distant targets.

## Controlled native results

Both versions start each test with the same RAM, actors, camera and timer state. The independent oracle compares each version with a fresh projection and compares their full candidate bytes. There are two map positions, 24 boundary/random headings and all four ranges per map, across all nine maps. Timer interrupts remain active. CGB double-speed cycles use 8,388,608 Hz.

| Query range | Median reduction per paired test | Old median cycles | New median cycles |
| --- | ---: | ---: | ---: |
| Fist, 64 | 77.50% | 238,596 | 55,978 |
| Chainsaw, 65 | 77.48% | 238,596 | 56,018 |
| Rocket aim, 1,050 | 76.58% | 538,098 | 110,580 |
| Gun, 2,048 | 76.53% | 797,838 | 163,156 |

The gun medians correspond to 95.11 and 19.45 ms. The reduction column takes the median of individual paired reductions; it is not calculated from the two independent median columns. These measure candidate collection, not a complete frame. [All 1,728 pairs](../build/aim-bounds-check/paired-native.csv) · [Comparison script](check_paired_aim.py)

## Full-game performance

Before is `doom-combat.gbc`; after is the exact official `doom-aim-bounds.gbc`. All rows below use dithered + color, live AI, original sound effects and Right + Fire. The benchmark tops up health so explosions cannot end a test. Hangar's rows use 1,440 refreshes; the other two maps use 720. Distinct changes in the 160 × 112 playfield count as visible frames. Separate peripheral counts exclude the gun. Faster timing lets live fights diverge, so these tests do not isolate candidate collection.

| Encounter and weapon | Before visible FPS | After visible FPS |
| --- | ---: | ---: |
| Hangar computer room, heading 220, pistol | 8.30 | 9.00 |
| Hangar computer room, heading 220, chaingun | 6.76 | 7.67 |
| Hangar computer room, heading 220, rockets | 2.32 | 2.82 |
| Toxin Refinery pair, pistol | 1.66 | 2.32 |
| Toxin Refinery pair, chaingun | 1.83 | 1.58 |
| Toxin Refinery pair, rockets | 1.00 | 1.58 |
| Phobos Lab pair, pistol | 1.83 | 2.07 |
| Phobos Lab pair, chaingun | 1.41 | 2.24 |
| Phobos Lab pair, rockets | 0.83 | 0.75 |

At Hangar's other two starting headings, pistol and chaingun improved. Rockets fell from 2.61 to 2.45 FPS at heading 188 and 2.82 to 2.45 at 252. [All 15 extended cases](../build/aim-bounds-check/long.csv) · [Their baseline](../build/aim-bounds-check/before-long.csv)

Across one 12-second chaingun encounter in every map, the mean rose from 2.78 to 3.54 FPS and the median from 2.41 to 3.48. Eight maps improved; Toxin Refinery regressed. In the 18-case weapon/view sweep, default-mode pistol rose from 7.47 to 7.96, chaingun from 6.47 to 7.47, and rockets from 2.32 to 2.99. Fists fell from 7.13 to 7.05 and shotgun from 7.30 to 7.22. [Nine-map results](../build/aim-bounds-check/episode.csv) · [All weapons and views](../build/aim-bounds-check/equipment.csv)

The ROM still pauses visibly during difficult fights. These are emulated CGB-clock measurements. Physical Chromatic timing is unverified.

## Experiments kept out

The inline-table version improved many cases but uses scarce executable-bank space. The upper-bank data version frees that space and improved the short grayscale rocket case from 2.16 to 2.82 FPS relative to inline. A quarter-square multiplication variant helped some gun and launcher runs but reduced the default short pistol case from 7.96 to 7.47. Those variants and raw results are retained in the measurement bundle; the release keeps the previous exact dot-product implementation.

Two sprite-occupancy approaches skip known empty source ranges before shifting. Runtime metadata was too expensive. Baked metadata reduced that cost, but still regressed three of nine measured cases slightly. Neither is in this ROM. The useful next step is to put sparse source runs directly in imported sprite descriptors so the renderer avoids an address search. [Sparse sprite research and portable prototype](sparse-sprite-research.md)

## Larger renderer opportunity

The current plain-wall bypass contains eligible walls in only 361 of the episode's 1,385 sectors. It requires rectangular rooms. Dread's [visibility compiler](https://github.com/Krzysiek-K/Dread-source-drop/blob/d094f08a2faa1ed0d928d6e22404019e447e53a7/dreadtool/src/dread_mapgen.cpp) shows a more general strategy: preprocess camera regions and visible wall lists before gameplay.

A restricted offline study found safe camera-region/wall associations in 278 additional sectors. Keeping the existing path would give potential partial coverage in 639 sectors. The proof requires the convex hull of a camera rectangle and a wall's endpoints to remain inside one sector. Thus a direct opaque-wall draw cannot skip an intervening portal, stair or floor-material boundary. This is our proposed restricted adaptation, not a port of Dread's renderer. No native FPS result exists yet. Hangar's initial region table needs about 4.3 KiB plus directory and wall records. [Exact coverage study, sources and reproduction](visibility-research.md)

The study also checked Danny Spencer's GBC shader, mcejp's GBA raycaster, Doom8088, Wolf3D and sparse sprite code generation. It separates techniques already present here, useful preprocessing strategies, and incompatible visual compromises. This work makes precomputed visibility the strongest next world-renderer experiment; reducing texture detail alone will not address the remaining simulation and query costs.

## Validation and reproduction

The official build has SHA-256 `dca33bedaf72a7e28526194ea85bd53d0d445096ceda7b9f9b41904c6a2b4b32` and remains 8 MiB. Its bank-505 bytes match the generated table exactly. The preceding combat SHA is `8d4769726df3444ccbd8b93f3b1ba02298d3e40504ffa0ae2f0d3ad7463a17fb`.

The current table passed 1,412,890,880 exhaustive coordinate checks and ten million randomized split-dot, radius, quadrant and wrapped-coordinate checks. In the official ROM, 1,997 new lists containing 2,786 target records matched the reference. A separate sustained test checked all 490 reused lists, containing 1,583 targets, across 929 shots in nine maps. The earlier inline prototype passed 2,003 new lists; that count belongs to its different fight timing.

Infighting, intervening actors, same-species missiles, raised-barrel rocket aim, splash damage and sight blocking, all nine starts' sound propagation, eight-source audio, all 49 source recordings, original weapon cadence and 64 one-refresh trigger taps passed. Direct public-emulator checks covered boot, turning, walking and firing. The browser export is a separate official build of the same project; its live Hangar view was observed. [Validation manifest](../build/aim-bounds-check/validation.json) · [Native list measurements](../build/aim-bounds-check/native_candidates.csv)

From the Cartridge directory with the project's PyBoy Python environment:

```sh
python tools/aim_bounds.py --check
cc -O3 -DAIM_BOUNDS_HEADER='"/absolute/path/to/Cartridge/plugins/phobos/engine/src/data/aim_bounds.c"' \
  experiments/verify_aim_bounds.c -o /tmp/verify_aim_bounds
/tmp/verify_aim_bounds
python experiments/check_new_aim_lists.py --rom build/doom-aim-bounds.gbc \
  --listing build/aim-bounds-check/hitscan.lst --wad /path/to/doom1.wad \
  --output-dir build/new-aim-check
python experiments/check_paired_aim.py --old build/doom-combat.gbc \
  --new build/doom-aim-bounds.gbc --old-listing build/aim-bounds-check/before-hitscan.lst \
  --new-listing build/aim-bounds-check/hitscan.lst --wad /path/to/doom1.wad \
  --output build/new-paired-aim.csv
```

The list checker validates its listing against linked symbols and actual call bytes before running. It starts direct native calls from genuine candidate-entry snapshots and surfaces callback failures. Keep matching debug symbols and listings with each ROM.
