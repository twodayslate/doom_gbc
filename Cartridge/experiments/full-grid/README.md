# Full first-level camera cache

The **Relief** test cartridge gives every mapped first-level cell a valid camera lookup. It fits the original 8 MiB MBC5 budget. The 1,209-refresh replay went from 267 hits in 374 draws to 400 in 400. It still showed 14.92 different scene frames per second. Some walks became choppier. This remains an isolated Fast Play experiment using the [Packed control](../pattern-bank/README.md) and the pinned v84 gameplay harness. The regular project and its web preview are unchanged.

The [Glide follow-up](../continuous/README.md) tests smoother movement across the coarse grid and more precise tile edges.

## Scope of the 100% result

All 17,276 initially open cells and 36 door cells were exercised on the emulated CPU. Doorway cells use the corresponding door open. Coverage counts entries in the sector grid. Some mapped positions may be physically inaccessible to a player of nonzero radius. Actors, weapon and game logic run live.

| Spacing in world units | Mapped 16 × 16 cells | Stored camera positions |
|---|---:|---:|
| 8 × 8 | 458 | 1,832 |
| 16 × 16 | 676 | 676 |
| 16 × 32 | 1,274 | 641 |
| 32 × 32 | 14,904 | 4,445 |
| Total | 17,312 | 7,594 |

Neighbors only share a sample within the same sector. Coarse groups use their center or a member cell if the center would cross a boundary. The grid supports all headings via 64 stored bearings per position. The existing 20 hardware columns choose bearings using their actual ray offsets. Position and bearing quantization remain visible.

- For each pose the tracer marks any of four doors reached by a ray. Each affected pose gets one variant per visible fully open door, 3,279 variants in total. 109 nearby groups also store intermediate states, another 1,029 variants. Proximity requires one relevant door and all samples within 84 units. Only the shortest wrapped arc covering the changed bearings is stored alongside each base pose.
- If the only moving door is far behind the frustum, it can be ignored. The guard uses ±26 yaw units around each cardinal direction plus a 48-unit position margin outside the door bounds. A visible, partially moved door without a stored height still calls the live renderer. The router also guards against multiple changed doors, including newly exposed doors behind the first. Optical isolation of the separate entrance door is checked when compiling.
- Other levels, map view, active floor motion, changed floor heights and absent entries use the live renderer. A permanent floor change can keep the rest of a playthrough on the live path. The spatial result and the measured replay do not establish 100% hits in every gameplay state.

## How it fits

The tracer uses the existing 80 × 56 material samples, two depth samples per tile column and a separate rising-floor clip. The compressor fits 61,186 distinct four-byte column records to 4,096 representatives with frequency-weighted farthest-first selection. It penalizes changes to depth, height and material class and preserves the rising-floor clip class. Across 761,728 column references, 57.72% match the original four bytes exactly. A successful lookup can still show a different surface.

A packed ID uses a low byte and a shared high nibble. Each 360° base view takes 96 bytes plus door headers. Bank 305 holds the 16,384-byte record table. A 37 × 23 directory in bank 255 maps to 372 populated 256-byte pages. Pages, poses and door patches consume 919,340 of 925,184 bytes in the remaining scene pools. The separate top-level directory takes 1,702 bytes. Small bank tails use page alignment, a guard after nonempty data and symbol checks. The linker checks vacant bytes and rejects overlaps. As in earlier experiments, the Fast Play harness reassigns 40 detailed-renderer data banks. The 8 MiB size does not imply that the detailed renderer and these tables can coexist.

## Experiments

1. A 7,252-position first attempt yielded 394/401 replay hits and 13.14 scene FPS. The moving door behind the player triggered the last seven misses. Reallocating samples to connected strips and guarding offscreen doors reached 401/401 and 14.92 FPS on the next grid.
2. A 7,172-position build exposed how repeated positions affect motion. The six unobstructed additional walks showed 6.72–16.43 FPS. [First walks](coarse-walks.csv) include a blocked seventh start.
3. Packing smaller bank tails freed room for 314 more positions in selected broad passages. Splitting 32-unit blocks along the main travel axis brought those six walks to 13.44–17.92 FPS. Perpendicular and offset control walks exposed the remaining coarse steps. Adding 108 positions around the stair approaches restored 8-unit coverage there. The final six walks show 13.44–18.66 FPS.
4. World keeps the previous artwork. Finish removes repeated bright strokes in the four-tile strips but flattens walls. Soft fits 38 spare material codes to boundary slopes using resident patterns and hardware flips. This introduced a serrated waterline. Relief keeps the original water and ceiling contours, softens floor seams, shades upright supports, carries a tread through a gap within its span, and breaks up cabinet stripes. All changes are precomputed. No new pattern streaming occurs during play.
5. Stronger palette and tread penalties in the compressor introduced walkway gaps and yielded 25.068 mean RGB error. Sixfold emphasis on fine samples yielded 24.869 and less stable silhouettes. The ordinary weights yielded 24.786 before the final tread adjustment and 24.818 afterward. These experiments used the same eight local reference viewpoints for inspection. Reference images never enter the compiler.

## Measured results

The [13 trials](times.csv) use the PyBoy CGB clock with sound emulation. Scene FPS counts changes in the visible background indices, excluding repeated pages, palette-only flashes, hardware sprites and the status bar. Software-composited actors may affect this measure. Timing uses no hooks. Separate runs count cache hits. Two combat trials reposition two existing actors in the harness. Endpoints, shots, health and periods of stationary input are in the CSVs.

| Visible scene FPS | Packed | World | Relief |
|---|---:|---:|---:|
| Entry turn | 34.84 | 34.64 | 34.64 |
| Forward | 29.37 | 28.87 | 27.87 |
| Turn and fire | 30.61 | 30.36 | 30.36 |
| Walk and fire | 23.35 | 21.72 | 21.72 |
| Stair climb | 24.77 | 24.77 | 24.77 |
| Computer room | 23.64 | 23.64 | 23.39 |
| Zigzag turn and fire | 22.15 | 21.90 | 21.65 |
| Ledge approach | 14.42 | 13.39 | 13.39 |
| Mixed replay | 14.92 | 14.92 | 14.92 |
| Directional input during replay | 25.12 | 25.51 | 25.51 |

Across the 13 trials Relief hit 1,476 of 1,476 draws. The longest [moving hold](motion.csv) in the replay increased from 184 to 268 ms. In the [extra walks](walks.csv), six longer controls outside or across the finer strips gave 6.72–11.20 FPS despite 100% hits. Sector 67 had no movement on the first attempt. The second moved just 54 units before stopping, with four updates on both cartridges. Neither is a sustained walk. The 10 FPS floor is still unmet.

[Image measurements](images.csv) use eight matched PC views plus three extra spots. In the top 80 rows, count one-pixel-wide luminance peaks or troughs with at least 12 levels of contrast to both horizontal neighbors for at least 12 consecutive rows. This can include intended trim and misses wide bands. Across the matched views, the count fell from 1,185 pixels in Packed to 197 in Relief. World alone had 1,308. RGB mean absolute error on a 0–255 scale went from 24.965 to 24.818. Error after averaging each 8 × 8 tile rose from 18.016 to 18.219. The closed door and stair base are still coarse. Some walls have lost detail.

## Verification and reproduction

[Emulator checks](verification.txt) cover 18,686 cell and subcell lookups, 3,279 fully open variants, 1,024 door height and heading combinations, 2,048 full-turn samples and five returns from forced live draws. All 25,042 cached comparisons matched the compiled records, tiles, palette attributes, depths and clips. The five forced cases cover an active mover, both altered floors, a distant partially open door and a second door revealed by the first. Seven elevated-enemy tests passed. ModRetro validated the header and booted the exact Relief ROM. Forward movement, turning and firing were observed. No physical cartridge was tested.

Run `./experiments/full-grid/run.sh` from Cartridge with the [split-view prerequisites](../split-view/README.md). It builds the preceding controls if absent. Set `PYTHON` to override the interpreter. Set `REUSE_TRACES=1` only when the grid, tracer and column inputs are unchanged. [Checksums](SHA256SUMS) identify the five local ROMs.

Generated files stay in `build/split-view`. Use `Relief.gbc` for the experimental build. `full-coverage.png` plots the sample spacing. `full-reference.png` compares the PC references, Packed and Relief. `full-grid.png` includes the unchanged-art control, and `full-trials.png` shows all five passes. Fixed views hide actors except at entry. `full-grid.mp4` shows nine real-time gameplay trials with actors active, one frame per refresh and no audio. Rates are per-trial averages. The moving-door segment is a functional check.
