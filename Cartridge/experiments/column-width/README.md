# Horizontal sampling on the experimental GBC renderer

From Cartridge, run `./experiments/column-width/run.sh` with the local [Glide](../continuous/README.md) inputs and [pixel audit](../pixel-audit/README.md) fixtures. Results and comparison sheets go to `build/column-width`. The lab ROMs are in `build/split-view`. The ordinary project and browser preview are unchanged.

## Whole first-level cache

Each 8-pixel CGB tile now takes two, four or eight rays on the CPU. The original [Glide](../continuous/README.md) took one. Each subsample uses an inverse tangent direction, 1/32 of a heading tick precision and the shared camera displacement. The projection tables round to 64 stored bearings per full turn. On all nine displacement combinations at all 256 headings, the new samples within one tile have at most one bearing transition, including wraparound. The left run length determines the cut. Equal-size runs choose the right-hand center ray for the primary material and existing sprite depth and clip interfaces.

The renderer reads both records on a split. If two span materials differ it checks a table indexed by cut position and two 16-class colors. It uses a resident split pattern only when it approximates those colors more closely than the majority tile. Six equivalent tiles and flips free space for those patterns. The cartridge still has a single four-color palette per hardware tile. The banked assembly and tables occupy padding beyond verified sound sample boundaries. Link checks guard the spare ranges, existing bytes and WRAM budget. Each ROM is 8 MiB.

The first trial incorrectly enabled a pattern-streaming option which also doubled the record stride. It read unrelated columns on alternating tiles. Those results were discarded. The final hook runs after the ordinary four-byte record loop. [Validation](verification.txt) compares the emulator's subsamples, split positions, records, tile numbers, palette attributes, depths and clips to a separate calculation. All 29,628 cached draws per width passed, including five returns from live draws. All seven elevated-enemy checks passed per build. Test ROMs keep the original 40-entry actor depth buffer.

[Pixel scores](scores.csv) · [Image summaries](summary.csv) · [Timing trials](timing.csv) · [FPS and checksums](fps.csv)

### Results with the moving camera

**Keep the 20-column control.** At 40 columns, 2,734 more pixels matched in 2,204,160 comparisons, a gain of 0.124 percentage points for a loss of 1.93 FPS in the replay. At 80 columns the match rate on surface boundaries peaked. At 160 columns 45 views gained matches and 53 lost matches. All four builds cleared the 50% threshold on just 13 of 123 scenery views.

| Samples across screen | Pixel match | Exact RGB555 | Boundary match | Mixed replay FPS | Forward FPS | Turn FPS | Turn + fire FPS | Walk + fire FPS |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20 (Glide) | 31.165% | 5.189% | 23.718% | 14.97 | 28.37 | 34.64 | 30.36 | 21.72 |
| 40 | 31.289% | 5.181% | 24.263% | 13.04 | 25.38 | 33.25 | 26.63 | 18.46 |
| 80 | 31.274% | 5.165% | 24.359% | 12.60 | 24.89 | 31.66 | 25.38 | 19.00 |
| 160 | 31.201% | 5.137% | 24.291% | 13.09 | 24.39 | 30.26 | 24.39 | 16.83 |

The three variants looked up an average of 16.75, 16.84 and 16.88 distinct bearings per cached draw. The scene data stores just 64 bearings around each of 7,594 cameras. More samples mainly relocate a split within an existing tile. They seldom uncover new geometry. The archived open shutter at 88 units exceeds the cached opening range and uses the same fallback at all widths.

### How to read the comparisons

* The [audit](../pixel-audit/README.md) supplies 123 aligned background pairs, including 108 portal views. This deliberately stresses difficult edges. Each frame contributes equally. Scores exclude the HUD, weapon and actors. Four additional views with actors have separate results.
* Average 4 × 4 PC pixel blocks and align them to the 160 × 112 play area. A match allows at most two of 31 steps per RGB channel. Exact RGB555 allows zero. Boundary scores use the same tolerance on 134,702 pixels whose 3 × 3 neighborhood crosses a reference surface label. That measures color near transitions, not geometric distance. The CSVs also give results for direct box resizing.
* PyBoy runs the same inputs at emulated Game Boy speed with sound enabled. Count changes in the visible indexed background per emulated second, including all elapsed time when the image repeats. HUD, hardware sprites and palette color changes alone do not count. Actors drawn into the background can count. The mixed replay is 1,209 refreshes. The two short firing controls move two existing enemies into range. Final poses can differ with update timing. Separate runs collect cache counters. These are emulator results without a physical cartridge test.
* Open `comparisons.png` for nine scenes or `compact.png` for the landing, walkway and computer room. The same three scenes appear at 5× in `detail.png`. Each crop maximizes changed pixels across the three builds relative to Glide, independent of the PC image. The crops emphasize differences. At the upper landing the 40-column score rises from 52.78% to 54.00%. On the walkway it falls from 82.87% to 82.81% despite the visible change.

## Fixed camera with 1,024 directions

To separate sampling from address reuse, [dense_source.py](dense_source.py) traces the existing geometry in 1,024 directions at each of 52 position and door configurations. It reads the camera coordinates and door case, with no reference pixels entering the compiler. It encodes each vertical strip using the existing materials and 22–163 distinct profiles per camera. [still.py](still.py) loads one camera into memory at a time. Each sample within a view has a unique angular address. CPU reads, split votes, primary profiles and center depth are checked against a separate calculation for each scenery capture. A tile still represents at most two profiles with one palette.

| Samples | Pixel match | Exact RGB555 | Boundary match | Turn FPS | Stair turn FPS | Turn + fire FPS | Computer + fire FPS | Walkway + fire FPS |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20 | 32.309% | 5.551% | 24.876% | 34.84 | 30.86 | 29.61 | 23.89 | 21.40 |
| 40 | 32.575% | 5.558% | 25.977% | 33.25 | 29.61 | 27.38 | 22.15 | 18.42 |
| 80 | 32.560% | 5.507% | 26.764% | 32.65 | 29.37 | 25.38 | 21.40 | 16.92 |
| 160 | 32.540% | 5.478% | 26.683% | 31.26 | 28.37 | 24.39 | 20.41 | 16.67 |

Compare widths **within** this table. These runs use an exact position, a per-camera profile table and a shorter lookup path. They support turning and firing in place only. The 80-column gain of 1.89 percentage points at boundaries yielded just 0.25 points overall. Each width again passed 13 of 123 scenes. Repeating all four sweeps reproduced the scores and timings. A separate rebuild matched all four whole-level checksums.

[Fixed-camera scores](dense/scores.csv) · [Summaries](dense/summary.csv) · [Timings](dense/timing.csv) · Generated sheet at `build/column-width/dense/comparisons.png`

## Implication for the next experiment

In the moving-camera control, 102,754 of 1,517,225 mismatched pixels lie in the reference boundary band. Correcting every mismatch in that band alone would bring agreement to 35.83%. Displaced geometry can also cause errors outside it. Test how much detail is lost when vertical profiles are reduced to tile patterns and palettes, using the same poses and motion controls before increasing ray count again.
