# Live wall strips on Game Boy Color

The [full first-level grid](grid/README.md) combines Glide, Relay and the 160-column cache. It includes map-wide coverage checks and comparisons with the single-pass ROM.

The [single-pass follow-up](single/README.md) keeps the 160-column cache and integrates strip selection into the final tile writer on misses. It includes isolated fallback timings, PC pixel measurements and a replay across the first level.

The two standalone test cartridges draw from live rays at every camera position. **Relay 20 is the more practical experiment.** It cleared 10 world FPS on the movement and combat tests. The 40-ray build ran below 7 FPS in combat and offered essentially the same PC pixel agreement. The [160-column cache](../wide/README.md) is still faster at the tested locations and shows finer geometry on a hit. The standard GB Studio build remains unchanged.

## Results

All four cartridges are 8 MiB. The [build hashes](results/builds.csv) identify the ROMs used for the figures and videos. The ROMs ran in PyBoy with Game Boy Color timing. The ModRetro plugin also validated the two new headers and booted both files through movement, turning and gunfire. No physical cartridge was tested.

| World FPS | Stock live 20 | Cached 160 | Relay 20 | Relay 40 |
|---|---:|---:|---:|---:|
| Continuous play from Start | 15.85 | **20.57** | 14.53 | 8.19 |
| Turn at spawn | 24.69 | 33.45 | 21.10 | 10.95 |
| Turn and fire | 20.71 | 32.25 | 17.92 | 10.15 |
| Computer room fight | 13.54 | 23.69 | 12.54 | 6.97 |
| Walk from spawn | 13.94 | 29.07 | 12.74 | 7.17 |
| Climb stairs | 12.34 | 27.48 | 11.95 | 6.37 |
| Turn by the green walkway | 11.15 | 24.09 | 10.95 | 5.97 |
| Turn 32 units away from spawn | 24.69 | 24.29 | 20.31 | 10.75 |
| Walk and turn | 18.32 | 17.92 | 16.72 | 8.96 |
| Reverse and turn | 20.11 | 20.11 | 17.92 | 9.96 |

[Continuous play](results/continuous.csv) counts world page flips over 810 refreshes after starting normally. Each [control sequence](results/controls.csv) ran twice with identical counts. The [scene tests](results/timing.csv) start each cartridge at the same pose, enable sound and apply the same inputs without emulator hooks. They time 300 refreshes except walking and climbing, which use the first 150 to avoid waiting at a wall. The [five-scene video](results/motion.csv) runs all scenes for 300 refreshes, including time spent stationary. This lowers its walk and climb averages. Independent runs can advance to different states during combat. All timing runs had zero input queue overflow.

### Pixel agreement

The viewport is 160 × 112. Compare backgrounds at the same coordinates with actors, weapon and HUD excluded. A match allows a maximum difference of two levels in **each** RGB555 channel. Exact agreement requires equality in all three. The PC 4×4 reference averages blocks of the original 320 × 168 PC image before alignment. The desktop reference is this project's high-resolution geometry projector using the cartridge atlas. It is a different target from the PC game.

| Test | Stock live 20 | Cached 160 | Relay 20 | Relay 40 |
|---|---:|---:|---:|---:|
| PC 4×4, 123 cameras | 34.90% | 36.23% | 34.23% | 34.22% |
| PC 4×4, exact | 1.61% | 3.66% | 1.73% | 1.76% |
| PC, direct alignment | 33.70% | 34.77% | 33.26% | 33.27% |
| PC 4×4 views meeting 50% | 19 | 15 | 20 | 20 |
| Desktop, 123 cameras | 45.73% | 92.24% | 42.55% | 42.62% |
| Desktop, 120 shifted headings | 45.47% | 45.47% | 42.32% | 42.25% |
| Desktop, 1,734 replay draws | 60.08% | 60.38% | 61.08% | 60.99% |
| Desktop, exact replay | 28.06% | 28.54% | 27.90% | 27.83% |
| Desktop, 1,714 cache misses | 59.98% | 59.98% | 61.02% | 60.93% |

* All [123 inspection poses](results/accuracy.csv) were deliberately included in the cache. The 92.24% figure measures reproduction of our desktop projection at those poses. See [per-view scores](results/views.csv) for exceptions. Relay 20 scored 80.52% against PC 4×4 at the stair bottom and 26.42% in the computer room. The cached build scored 69.70% and 29.15% respectively. Only 20 of 123 Relay 20 views met the 50% PC target.
* [Rotating the camera](results/angles.csv) by three yaw ticks (4.22 degrees) and excluding any position and yaw still in the cache left [120 views](results/angles-views.csv). Here the cache fell back to the existing 20-ray renderer.
* [Replay](results/holdout-summary.csv) restores [1,734 recorded Hangar draw states](results/holdout.csv) from a separate run on each cartridge. Only 20 draws hit the cache (1.15%). Live switch cells are excluded from all comparisons for that draw. The two live strip builds improved tolerant desktop agreement slightly on this route. Exact agreement went down. No corresponding PC frames exist for this route. It measures visual coverage independently of timing.

### What changed on screen

The stair edges are easier to distinguish from the wall, and the instrument racks have individual panels. The entrance still has a coarser ceiling and the walkway loses some of its diagonal outline. The first implementation shaded the entire front of a raised surface using the terminal wall. In the 40-ray walkway view, a ray through the opening selected a different ramp, producing a striped seam underneath the ledge. The final version leaves full risers (0x33) in the native geometry and changes only selected mixed boundaries. Both live builds retain the elevated enemy and the green floor in this view.

## Implementation and experiments

The [Relay demonstration](https://x.com/directmemoryai/status/2136715777608966310) inspired preprojecting wall strips. This implementation uses the project's existing material functions, BSP, depth and clipping records, and a new SM83 strip writer. It requires no NES code, external renderer or camera directory at runtime.

1. [Build the strips](compile_relay.py) from eight material classes, two axes, sixteen texture phases and sixteen logarithmically spaced distance samples. Each of the 4,096 strips stores fourteen tile/attribute pairs in a 32-byte record. The aligned records use 128 KiB. Four samples per output pixel are fitted to the same 240 patterns and five palettes as the input cartridge. Seven edge profiles have four distance bands each. Projected walls assume a common vertical texture origin. Floor height, eye and portal limits still determine which bands are visible.
2. [Choose the strip during play](projected.asm) using the actual hit tangent, face orientation, material and distance. The Shared Tiles path skips the old wall detail routine. It still prepares the native tile map for the floor, ceiling, openings, doors and other protected cells. An unrolled writer replaces eligible rows, restoring the MBC5 mapping between columns. A separate mask handles rays without a terminal wall. The game continues to draw moving actors, switches and HUD live.
3. [Trace forty bearings](pair40.py) with two staggered passes, one for each four-pixel half of a tile. The projection uses the existing 20-group correction and the second pass owns the step clips. [Join the halves](pair40.asm) when an entry matches both tile IDs and both attributes. Each fitted tile must reduce the combined squared RGB555 error relative to either source. The candidates come from six in-game positions at 64 headings each. They use no PC images. The right pass supplies cells without an accepted join. This limits the visible gain from 40 independent depth lanes.
4. [Test smaller alternatives](results/variants.csv). With all edge profiles disabled, Relay 20 reached 14.60 FPS and 34.10% PC 4×4. Including profiles gave 14.53 FPS and 34.23%. The [128-entry table](results/pair40small.csv) joined 842 of 20,116 differing cells in 246 draws. The [1,024-slot table](results/pair40.csv) held 974 keys and joined 1,536 cells (7.64%). Continuous play fell from 8.41 to 8.19 FPS. The larger lookup improved coverage but had essentially no effect on the pixel score.
5. [Check the writer](check_relay.py) by independently decoding the raw bands, comparing both map planes including row padding, and verifying the original atlas, audio, combat ranges and checksum. Across [738 passes](results/strips.csv), every cell matched and 113,218 protected cells were retained. The 40-ray test also verified 9,840 depth values. [Controller tests](check_play.py) passed seven mode changes per ROM and [18 mission tests](results/check_play.csv), each turning and firing five shots over 120 refreshes.

The expensive part of the 40-ray version is the second geometry and tile pass. A wider join dictionary cannot remove that work. The next useful timing experiment would be to write projected strips directly during native tile selection and reuse the first pass's visibility for adjacent rays where the geometry permits it.

## Reproduce

Use the [linked v90 surface build](../finish/README.md), its debug symbols, the [wide experiment inputs](../wide/README.md#reproduce) and the existing local PC audit captures and historical route. The linker checks the pinned layout before writing. Set PYTHON to the Python executable with PyBoy, Pillow and NumPy. RGBDS and Clang are required. FFmpeg is optional for video.

From the Cartridge directory, run

```sh
experiments/tile-lab/wide/run.sh build   # if wide/dense160.gbc is missing
experiments/tile-lab/relay/run.sh all
```

Individual actions are `build`, `check`, `compare` and `video`. The video action verifies the measured hashes and control counts. Outputs stay under `build/shared-v90/relay/`. Boot `r20.gbc` or `r40.gbc` and press Start. Both run the experiment in Shared Tiles. `r40small.gbc` is the compact dictionary test.

The comparison generates `compact.png` with actors, `before-after.png` with the PC reference, `compare.png` with both references, `angles.png` for cache misses, and `holdout.png` for the replay. The silent recordings `controls.mp4` and `motion.mp4` show all three experimental ROMs side by side at native refresh speed. The repository carries code and measurements only.
