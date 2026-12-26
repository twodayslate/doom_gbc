# Pixel agreement against saved PC views

Glide matches **31.17%** of the play area on the project's 4 × 4 PC reference test across 123 distinct first-level scenery views. **13 of 123** meet the 50% target. Just **5.19%** of pixels have exactly the same five-bit RGB channels. The comparison uses static test poses, heavily weighted toward tricky portals and floor changes. It does not estimate time spent in each room.

## Test sets

| Set | Views | Relief | Glide | Textured Play v89 | Glide at or above 50% |
|---|---:|---:|---:|---:|---:|
| First-level scenery | 123 | 30.24% | 31.17% | 31.01% | 13 |
| Seven landmark views within that set | 7 | 50.72% | 52.35% | 54.16% | 3 |
| Other scenery | 116 | 29.00% | 29.89% | 29.61% | 10 |
| First-level start and three stair approaches, actors enabled | 4 | 53.33% | 55.34% | 58.21% | 3 |
| All mission starts, actors enabled | 9 | 41.32% | 41.57% | 52.99% | 5 |

The last two rows share the first mission start. The cache experiment covers the first level. Other starts exercise the fallback. Actors and weapon animation run separately in each engine. All numbers exclude the HUD.

## How to interpret the percentages

Use [the existing test](../../tests/benchmark_fidelity.py) on the original 320 × 168 play area. Average 4 × 4 blocks of PC pixels, expand the means across their footprints, then align to 160 × 112 with nearest sampling. At each coordinate, shift the RGB bytes right by three bits. All three channels must be within two levels on the 0–31 scale. Each scene has 17,920 tests. A pass requires 8,960 matches. Exact RGB555 allows zero difference after shifting. Exact RGB888 compares the original bytes after spatial sampling. There is no camera shift, color adjustment, or search for a better alignment.

| Sampling on 123 views | Glide match | Exact RGB555 | Passes |
|---|---:|---:|---:|
| Box resize PC to GBC resolution | 30.02% | 5.21% | 10 |
| 4 × 4 PC blocks | 31.17% | 5.19% | 13 |
| 8 × 8 PC blocks | 31.59% | 4.87% | 14 |
| Average both aligned images into 40 × 28 samples | 31.38% | 4.75% | 14 |

The mirrored control scores 26.74% on the 4 × 4 scenery test. It scores 50.51% on the seven landmarks alone. Uniform dark regions and symmetric rooms can score well even with displaced objects. The average absolute RGB channel error on the 4 × 4 scenery set favors v89 at 31.05 against Glide at 40.84 on a 0–255 scale. A pixel over the two-level tolerance has the same effect on the match rate whether it misses by three levels or thirty.

## Captures and controls

The [previous comparison](../continuous/README.md) included the weapon on the GBC side of the room tests. Its ready-made reduced PC views used nearest sampling for rooms and box sampling at spawn. This audit starts from the full saved PC frames for each grid. It compares the [same experimental builds](../continuous/SHA256SUMS) plus the v89 cartridge. No game code changes.

* Four existing actor-hidden PC archives have 166 records. The camera, color and label files are checked against their manifests. Keep the first occurrence of each position, yaw and door configuration, preferring the seven landmark captures. This leaves 7 landmark, 7 extra edge, 108 portal and 1 extra stair view. PC and GBC sector, eye height, coordinates and heading must agree in every scenery view. The open door uses the archived 88-unit ceiling.
* In these views the GBC harness hides actors at spawn and disables hardware objects for one refresh. The test requires exactly 460 changed pixels, all inside the foreground weapon bounds. It retains the underlying background everywhere. The PC references have the weapon hidden. The climb and mission-start sets keep actors and weapons visible.
* [Surface counts](surface-summary.csv) use the PC surface labels resized to 160 × 112 with nearest sampling. Merge wall orientations and keep lower wall faces separate. Any 3 × 3 neighborhood spanning multiple classes is a boundary. The remaining samples are interiors. Counts are weighted by pixel area. The small residual class is left in the total. These compare colors at annotated positions and cannot attribute a miss uniquely to lighting, shape or camera placement.

[Individual scores](frames.csv) · [Grouped statistics](summary.csv) · [Input checksums](SHA256SUMS)

Run `./experiments/pixel-audit/run.sh` from Cartridge with the local ROMs, geometry fixture, PC archives and PNG checks listed in [frames.py](frames.py). The default interpreter is the ModRetro PyBoy environment. Override with `PYTHON`. Results go to `build/pixel-audit`, including per-view surface counts. The script reports failed views without stopping the audit. Unit tests check agreement with the existing benchmark, unsigned arithmetic, exact colors, threshold inclusivity, grid dimensions, mirroring and surface masks. Generated captures stay local.

## Inspect individual pixels

Open `build/pixel-audit/inspect.html` locally. The viewer is self-contained and works offline. Select a build, sampling method and test set, then choose a camera or sort by match. Point to the same location in any panel for the RGB555 values and maximum channel difference. Exact matches are turquoise, differences of one or two levels are dark teal, three to five are amber and larger misses are red. `examples.png` shows four examples. `before-after.png` compares the PC image and both experimental ROMs at 12 poses, with the heat map for Glide.

| Selected 4 × 4 views | Relief | Glide | Glide mirrored |
|---|---:|---:|---:|
| Entrance lights | 33.14% | 34.51% | 34.11% |
| Stairs from below | 63.02% | 66.58% | 66.74% |
| Mid-climb with actors | 34.72% | 38.14% | 28.62% |
| Upper landing | 56.84% | 52.78% | 55.04% |
| Toxic walkway | 80.31% | 82.87% | 78.64% |
| Closed door | 33.97% | 42.49% | 43.45% |
| Open door | 49.68% | 49.22% | 48.36% |
| Computer room | 38.10% | 37.97% | 27.25% |

Glide improved 93 scenery views and regressed in 30. Mirroring Glide actually improved the score in 25 views. The close wall at (1596, −2533) scored 8.15%, the lowest of the 123. The largest concentration of errors is wall interiors, with 733,604 misses. At boundaries the hit rate barely moved, from 23.70% to 23.72%. The dark front wall helps the walkway score well even as its floor edges deviate. The mid-climb view shows a broad brown panel across the center and a missing stretch of treads. The entrance lacks the large bright flanking lights. These tradeoffs are visible in the local sheets.
