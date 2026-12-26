# Shared patterns, tile reuse and camera coverage

**Keep the compressed scenery columns and the larger grid.** The control with the original resident art matched 23.35 scene updates/s while walking and firing, accelerated the corridor walk from 24.70 to 29.86 and improved the mixed replay from 14.52 to 14.92. Streaming detail reduced the shooting rate to 21.18 and barely changed average image error. The original material pass and the playable project remain available unchanged.

These are isolated 8 MiB MBC5 experiments on the [previous material pass](../split-view/SURFACES.md). They share its Fast Play gameplay harness, five starting regions, camera projection, live actors and fallback renderer. The coverage test adds three more regions in the first level. Camera samples still use an 8-unit spacing and 64 directions. Every build has the same ROM size.

## What ran

The [shared-pattern demonstration](https://x.com/zarashin_/status/2136412285396722070) motivated the storage experiment. We measured timing on our own cartridges.

1. **Library.** Factor the original 222,208 four-byte columns into 16-bit indices and 21,395 unique records. Original span and depth codes round-trip exactly. Each record gains a four-byte candidate containing a priority, a pattern ID and a packed row and palette. Compile the 8,192 most frequent 4×4 material grids to 8×8 two-bit patterns in banks 405–412. Rank candidates by frequency and agreement across occurrences of the same column. Require at least 55% agreement. Upload the winning patterns on every draw.
2. **Reuse.** Before each upload, compare the selected ID to the slot's current tag. Eight slots in VRAM bank one give each display page four independent patterns. Tile 119 holds the tags. The normal art upload resets them. Identical requests can share a slot and losing requests keep the original span. In the entry turn this reduced 438 transfers to 50, with identical static frames across all eleven views and the same 34.84 FPS. The work of selecting, checking and applying patterns remains.
3. **Edges.** Keep the same hardware budget and change the ranking. Prefer boundaries between surface groups, especially stairs, pools, hazards, walkways and doors. Confidence still matters. This changed 308 pixels at the foot of the stairs and 59 at the zigzag. The stair view still has a broken line across a tread, and the computer view did not change with this step.
4. **Coverage.** Spend the saved space on 592 more camera positions across the corridor, door approach and ledge approach. Freeze existing lookups and append 3,762 new records. Each additional position covers a full turn. Cache hits on the mixed replay rose from 120/345 with edge priority to 262/369. The new areas were selected after looking at misses on this route. The result cannot establish whole-level coverage.
5. **Packed control.** Keep the larger grid and 16-bit indices. Remove all streamed detail, use four-byte records and restore the original resident patterns. Eight existing reference views matched the previous material pass pixel for pixel. In the new regions both expanded variants switch from the live renderer to precomputed views. A visible change of surface detail remains possible at the boundary.

## Measurements

Columns 1–4 are cumulative. The control branches from the expanded layout. Values count distinct visible changes to the background per second in emulated time. Video and LCD refresh rates, duplicate page flips and hardware sprite updates are separate. Software-drawn sprites can change the background. Sound emulation was on. Instrumented counts used separate runs. Movement, shots and final poses can diverge as simulation timing changes.

| Trial | Before | 1 Library | 2 Reuse | 3 Edges | 4 Coverage | Packed control |
|---|---:|---:|---:|---:|---:|---:|
| Start turn | 34.84 | 34.84 | 34.84 | 34.64 | 34.64 | 34.84 |
| Walk straight | 29.37 | 27.38 | 27.38 | 27.38 | 27.38 | 29.37 |
| Turn and fire, two soldiers | 30.61 | 29.12 | 29.37 | 29.61 | 29.61 | 30.61 |
| Walk and fire, two soldiers | 23.35 | 21.72 | 21.72 | 21.18 | 21.18 | 23.35 |
| Stairwell turn | 30.86 | 30.11 | 30.61 | 30.61 | 30.61 | 30.86 |
| Climb | 24.77 | 23.31 | 23.31 | 23.31 | 23.31 | 24.77 |
| Closed door turn | 32.85 | 31.61 | 31.85 | 31.85 | 31.85 | 32.10 |
| Computer room turn and fire | 23.64 | 23.89 | 24.14 | 23.64 | 23.64 | 23.64 |
| Zigzag turn and fire | 22.40 | 20.90 | 20.90 | 21.15 | 21.15 | 22.15 |
| Ledge approach | 13.39 | 13.39 | 13.39 | 13.39 | 14.42 | 14.42 |
| Corridor walk | 24.70 | 24.70 | 24.70 | 24.70 | 29.86 | 29.86 |
| Door approach turn | 32.85 | 32.85 | 32.85 | 32.85 | 31.85 | 31.85 |
| Mixed replay | 14.52 | 14.23 | 14.28 | 14.28 | 14.67 | 14.92 |
| Directional input in that replay | 23.85 | 23.27 | 23.27 | 23.27 | 24.54 | 25.12 |

[All trials](times.csv) include input lengths, endpoints, shots, health, overflow and cache hits. The two-soldier trials relocate two existing actors in the test fixture only. The mixed replay covers 1,209 refreshes, including 611 with directional input. The longest wait during continuous movement fell from 251 to 184 ms with the control. Walking and firing still produced a 184 ms hold. Overall, the 150 ms target remains open. Differences of one update in the short ledge trial are about 1.03 FPS.

[Motion and holds](motion.csv) · [Pattern requests and transfers](dma.csv) · [Per-view measurements](images.csv) · [Cartridge hashes](SHA256SUMS)

## Image and storage limits

Across the eight matched PC reference views the mean absolute RGB error on a 0–255 scale was 24.965 before, 24.909 with the library or reuse, 24.869 with edge priority or coverage and 24.965 on the control. Averaging colors in each tile first gave 18.016 before and 18.009 with all four changes. The sample is small. The three extra views have no PC reference in this fixture. Changed pixel counts measure difference only.

The 8,192 material grids cover 98.23% of the original 3,110,912 projected cells before compression. There are only 5,067 distinct two-bit shapes after palette fitting. The complete expanded dictionary actually references 3,067 IDs representing 2,075 distinct two-bit shapes. It can refine at most one tile per column and four unique patterns per page. During the initial turn, Coverage refined 617 tiles over 175 draws, about 3.5 of 280 tiles per draw. Reserving slots also replaces some static stippling and trim. That explains the flatter walkway. The first test includes both the library and the changes needed to put it on the display.

| Scenery payload | Index or inline columns | Shared records | Streamed art | Total bytes |
|---|---:|---:|---:|---:|
| Before | 888,832 | 0 | 0 | 888,832 |
| Library, Reuse or Edges | 444,416 | 171,160 | 131,072 | 746,648 |
| Coverage | 520,192 | 201,256 | 131,072 | 852,520 |
| Packed | 520,192 | 100,628 | 0 | 620,820 |

These are payload counts. They exclude code, the directory, existing tables and bank alignment. Packed uses 509 of 760 available 1 KiB pairs after reserving the shared records. Coverage uses 509 of 536. Unused slots are distributed across banks. The router has its own size limit. All writes check for free space within the original cartridge.

## Iterations and checks

- The first version copied the fetch routine and ray offsets to WRAM every draw. [Those measurements](always-copy.csv) show a 21.72 walk-and-fire rate for Packed. Checking the four-byte kernel prefix and restoring the routine after live draws raised that rate to 23.35. The full replay dropped slightly from 15.02 to 14.92. To repeat the earlier variant set the environment variable ALWAYS_COPY to 1 when running pack.py directly after generating the tables.
- The first four-byte control used the wrong bank bits. The first pose failed the record check. The corrected version selects a bank per 4,096 records. The streamed variants select a bank per 2,048 records.
- The tests compare the fetched bytes, tile numbers, palette attributes, depth pairs, clipping and every winning tile's VRAM bytes. They exercise each position once plus all 256 headings at one point per region. This totals 26,480 checked draws across the five experimental builds. Each build also passed 192 transitions back to the live renderer, eight moving-door states and seven elevated-enemy tests.
- Upload counts for Reuse, Edges and Coverage come from changed tag pairs between draw entry and sprite composition. The Library build always uploads each requested slot. An earlier hook directly on the WRAM call undercounted transfers and was discarded.
- The ModRetro emulator booted Coverage, walked, turned and fired. Timing comes from PyBoy. No physical cartridge was tested.

## Reproduce

Run `./experiments/pattern-bank/run.sh` from Cartridge with the [split-view prerequisites](../split-view/README.md). The script uses local geometry and gameplay fixtures. Only the comparison stage reads reference images. Generated ROMs, logs and captures stay under `build/split-view`.

- `patterns-pairs.png` shows each change against its immediate predecessor.
- `patterns-all.png` shows eleven views across all six cartridges. Fixed screenshots hide actors except at the starting view.
- `patterns-reference.png` compares the previous and combined builds with the eight PC views.
- `patterns.mp4` shows nine gameplay runs at one video frame per emulated refresh, with actors active and no audio track. Panel rates are the averages of the corresponding input trials. The moving-door clip is a functional check without an FPS label.

The [full-grid follow-up](../full-grid/README.md) tests first-level coverage, door changes, visual artifacts and movement away from the original regions.
