# Hangar fallback lookups · v123

The first level has two kinds of lookup in Shared Tiles. A matching camera, direction and height state selects one of 1,336 paired backgrounds and depth maps. Otherwise Relay looks up the surrounding geometry, adjusts it for the player's position and projects the visible surfaces. The position correction, changing heights, occlusion, enemies and weapon still need work on the CPU. A fully mapped level can therefore run at different speeds from different viewpoints.

## What the cartridge can look up

* [Directory coverage](results/check-coverage.csv) covers 17,312 open cells and 83 optical openings. All 86,975 center and corner probes hit. All 37,069 solid probes, four mode or mission guards and two out-of-bounds probes were rejected. Several cells can share an origin.
* [Geometry validation](coverage123.py) traces all 6,448 stored origins at 128 directions each. All 825,344 paths and 1,955,357 crossing records matched the independent trace at those origins. The test makes no claim of pixel-accurate interpolation between them.
* Across [12 gameplay routes](results/coverage.csv) v122 made 837 primary and 427 grid calls. v123 made 836 primary and 442 grid calls. There were zero full traversals on both runs. Render dispatches can outnumber displayed frames. The separate continuous route made 179 primary and 116 grid calls on v123.
* [Episode smoke tests](results/check-missions.csv) still take the live path on missions 2 through 9. A live renderer is also required if an index is missing. Disabling the paired directory in the emulator exercises the fallback at known primary views.

## Implementation and timing

The [SM83 decoder](decode123.asm) keeps the last two pointer bytes in registers and saves the high byte once per group of eight directions. [All 48 index banks](decode123.py) retain their original group number, slot offsets and compressed streams. [The lookup routine](fan123.asm) keeps one decoded table in the existing 256-byte SRAM page at bank 1, AE00. Three bytes at A346 hold the bank, slot and stream group. The bank is written last. Mode entry resets the key and live dispatch invalidates it before overlapping writes. An exact key hit still runs the normal camera adjustment and projection. No previous image or actor state is reused.

| [CPU test](results/check-decode.csv) | v122 cycles | v123 cycles |
|---|---:|---:|
| First use, mean over 6,448 keys | 12,000.77 | 8,456.14 |
| Second use of the same key | 12,000.77 | 152 |
| [Merge two sets of 20 rays](results/check-fast.csv) | 44,757.85 | 39,218.50 |

The first two measurements isolate the lookup with interrupts off in a temporary emulator image. Each run tests all 825,344 pointers twice. The [merge](fast123.asm) streams matching tags directly, handles differing materials with the resident edge table and keeps the full heading invalidation. [Both pass exits](fast123.py) matched the old implementation on all 246 draws, including surface tags, scratch, attributes and sprite depths. The merge figures include normal interrupt timing.

The [gameplay probe](results/check-fan.csv) found **342 warm hits out of 442 completed fallback lookups** and compared all 56,576 pointer words. It also tested four resets, forced a live traversal, overwrote the shared page and verified recovery on return. [Consecutive keys](results/finish123-origins.csv) are counted separately from actual hits. The latter can include the table already active before each timing window.

| [Gameplay route](results/timing.csv) | v122 FPS | v123 FPS |
|---|---:|---:|
| Turn off the primary route | 19.909 | 20.506 |
| Curved walk | 16.326 | 16.923 |
| Reverse | 19.113 | 19.909 |
| Combat off the primary route | 12.344 | 12.742 |
| Green walkway off the primary route | 10.950 | 11.348 |
| Climb off the primary route | 11.149 | 11.149 |
| Six fallback-heavy routes, mean | 14.965 | 15.430 |
| Six primary routes, mean | 33.315 | 33.282 |
| [Continuous play over 810 refreshes](results/continuous.csv) | 21.384 | 21.679 |

The [10 FPS check](results/budget.csv) passed for every route average, eight door approaches with actors, eight isolated approaches and eight [walks through doors](results/walk.csv). The slowest walk averaged 10.452 changed views per second. The climb held one image for 201 ms. Combat fired 13 shots with the first ammunition change at 218 ms. Route FPS measures background flips per emulated second. The LCD columns count visible changes. Sustained in-game frame rate on physical hardware remains unmeasured.

## Surface lookups and PC comparison

[The material compiler](surface123.py) relights 967 tile entries across 70 existing strips. It uses the original texture orientation, recessed ribs on warm metal, a separate shadow tone for the floor and subdued grain on low olive ceilings. The sector compiler now sends the raised blue inset to the same blue floor style as the other five blue flats. All four green hazard entries are preserved. These are build-time material decisions with no camera-specific branches. The shared tile data, all primary maps and all 123 tested primary images were unchanged.

[Pixel tests](results/accuracy.csv) compare 123 matched 160 × 112 backgrounds, excluding the HUD and actors. Close allows at most two RGB555 steps on each channel. Exact requires all three channels to match. The PC references are evaluation inputs only.

| Reference | Close v122 | Close v123 | Exact v122 | Exact v123 | Views at least 50% close |
|---|---:|---:|---:|---:|---:|
| Relay, 4 × 4 PC average | 44.64% | 47.23% | 8.24% | 7.86% | 36 → 35 |
| Relay, direct PC resize | 42.99% | 45.04% | 7.34% | 6.67% | 30 → 32 |
| Primary, 4 × 4 PC average | 53.68% | 53.68% | 9.60% | 9.60% | 71 → 71 |

On the averaged reference, [88 views improved, 14 tied and 21 declined](results/views.csv). Mean absolute channel error fell from 27.47 to 26.70. [Floors](results/surfaces.csv) rose from 35.54% to 47.96% close and ceilings from 53.17% to 68.01%. Boundaries fell from 39.95% to 38.39%. Agreement [between primary and Relay](results/consistency.csv) rose from 53.66% to 58.70% at identical cameras. This measures static similarity. It does not measure flicker.

The green walkway improved from 79.38% to 86.43%, the landing from 53.48% to 59.98% and the outdoor ledge from 33.83% to 40.23%. The computer room stayed at 54.82%. The open door dropped from 49.40% to 48.62%. Darker floors help inside and obscure some outdoor paving, especially portals-027. The stepped sky and coarse wall intersections still stand out.

## Trials and decisions

* Rebuilding metal strips from four repeating phases smoothed away narrow grooves. Lifting all gray walls also dropped the stair-base estimate to 64.7% in an offline tile replay. Retaining the original layout and leaving distant steel in shadow restored 79.97% on the cartridge.
* Flattening split tiles to one midtone removed real edge information. The shipping lookup preserves the corner and split tables. Changing the sector classification of the inset raised overall Relay agreement from 47.05% to 47.23% with the same decoder.
* The merge and warm lookup alone reached 17.122 FPS on the curved route but sector 76 briefly repeated a view and the forward door walk averaged 9.955 FPS. Moving epoch clearing to first use alone did not recover it. The faster cold decoder recovered 10.452 FPS on that walk. Keeping the original per-draw clear gave the same walk results with simpler invalidation.
* In the isolated CPU test, jumping directly between two emulator breakpoints could stall the harness. A spacer in the disposable probe separates those hooks. The playable cartridge has neither the test loop nor its breakpoints.

## Reproduce

Use the [v122 prerequisites](../relief/README.md#reproduce), local source material and PC fixtures. Run from the repository root with PYTHON set to the emulator environment if necessary.

```sh
Cartridge/experiments/tile-lab/relay/finish123/run.sh all
```

The individual stages are `build`, `check`, `before`, `after` and `report`. The benchmark reuses v122 captures only after checking hashes, poses and timing rows. Use `force-before` for a fresh baseline. To regenerate the optional per-route origin counts, run `coverage123.py` under the same Python path with both ROM paths.

The local output directory is `Cartridge/build/shared-v90/finish123/`. It contains `finish123.gbc`, `floors.png`, `gameplay.png`, `rooms.png`, `rooms-native.png`, `doors.png` and `highlights.png`. The [8 MiB MBC5 ROM](results/builds.csv) reproduced byte for byte. ModRetro validated the header and ran the linked cartridge through movement, turning, shooting and map return. The separate GB Studio browser export is unchanged. ROMs, source artwork and captures stay local.
