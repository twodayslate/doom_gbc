# Shared tile map timing

Run from Cartridge using the local Chromatic PyBoy interpreter and the v84 [scene fixture archives](../../scene-tiles/README.md). The Python environment needs NumPy, Pillow and PyBoy. The existing diagnostic linker requires GBDK. The source checkout needs its matching local ROM, symbol table, geometry and scene archives.

```sh
python experiments/tile-lab/live/bench.py <input.npz> build/tile-lab/live/results
```

To test the adapter independently, run `python experiments/tile-lab/live/smoke.py` to generate `build/tile-lab/live/test.npz`. Its deterministic random bitplanes and maps exercise all flip flags and five palette indices. Use those results only to check the transport and timing harness. Measure the intended maps separately for any visual or performance claims.

## Input

| Field | Shape | Contents |
| --- | --- | --- |
| maps | N × 2 × 14 × 20 | uint8. Plane zero indexes the tile dictionary. Plane one uses palette IDs 0–4 and CGB flip flags 0x20, 0x40. |
| tiles | T × 16 | 1–240 native two-bit patterns. Each row stores low and high planes in consecutive bytes. |
| palette | 5 × 4 | RGB555, red in the low five bits. |
| groups | N | Group name for each map. Each group retains its input order. |

Entry, computer, zigzag and stairs use group names `entry`, `computer`, `zigzag`, `stairs`. Each contains 256 maps in increasing yaw order, starting at zero. The `walk` group uses X 1856 and yaw 192, with Y increasing by one from 1408 through 1647. A subset of whole groups is accepted.

## Scope

The experiment replaces the resident background art in a temporary copy of the v84 timing fixture. It uses a separate 8 MiB image per camera group. Each 8 × 8 pattern is resident. A view consists of 280 tile and attribute pairs, a pointer to each column, and the existing depth and clip metadata. A small native loop copies the map into the normal drawing buffer before the live compositor. Tile IDs are remapped to verified ranges in both VRAM banks and palette slots 0, 1, 2, 3 and 5. The atlas is loaded during initialization, so timings omit the cost of switching dictionaries during movement. The images are discarded before running the in-memory tests. No permanent ROM or preview is changed.

* `checks.csv` records the number of CPU map and occlusion checks and the number of separate framebuffer comparisons. For the latter, the harness hides actors and disables hardware objects, then checks all 17,920 pixels against the source map in both indexed and RGB form. The walk sweep preserves the original grid origin.
* `timing.csv` uses the existing [background counter](../../panorama/measure.py) with sound and live actors. The `background` rate records changes to the indexed 160 × 112 background per second of emulated time. It excludes changes confined to hardware sprites, the HUD or palette colors. Software sprites can count. The `lcd` rate includes sprites. These values differ from page flips and host throughput. Hits and draws come from a separate instrumented run.
* `v84` is the live Fast Play renderer. `Glide` uses the pinned [whole-level cache](../../continuous/README.md). All three builds get the same scripted inputs. The starting-room combat fixtures reposition two actors in each build. Rates may change the final actor and camera positions. The stair fixture uses (1035, 1248) at yaw 64. Its coordinates differ from the older column-width test.
* `hold_ms` measures the longest interval between visible changes, including start and end holds. The substantial columns require at least 1% of background pixels to differ from the last counted frame. `reversal_pct_5` follows the [five-refresh rule](../../continuous/changes.py). For each pixel changing A → B, it counts a return to A within five refreshes before any third value appears. Changes in the final five refreshes are ineligible. `palette_reversal_pct_5` ignores the two ink bits. Texture motion and crossing a thin object can trigger reversals, while a frozen image never produces them.
* Use `forward_short` and `attack_short` for 44-refresh walking comparisons, checking that all shared draws hit. The longer `forward` and `attack` diagnostic inputs intentionally leave the available map range. At misses the ordinary renderer expects its original atlas and may display invalid patterns. Exclude those runs from shared-map image and speed claims. These tests establish neither whole-level storage nor sustained free movement.
