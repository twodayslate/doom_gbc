# Horizontal sampling on the experimental GBC renderer

From Cartridge, run `./experiments/column-width/run.sh` with the local [Glide](../continuous/README.md) inputs and [pixel audit](../pixel-audit/README.md) fixtures. Results and comparison sheets go to `build/column-width`. The lab ROMs are in `build/split-view`. The ordinary project and browser preview are unchanged.

## Whole first-level cache

Each 8-pixel CGB tile now takes two, four or eight rays on the CPU. The original [Glide](../continuous/README.md) took one. Each subsample uses an inverse tangent direction, 1/32 of a heading tick precision and the shared camera displacement. The projection tables round to 64 stored bearings per full turn. On all nine displacement combinations at all 256 headings, the new samples within one tile have at most one bearing transition, including wraparound. The left run length determines the cut. Equal-size runs choose the right-hand center ray for the primary material and existing sprite depth and clip interfaces.

The renderer reads both records on a split. If two span materials differ it checks a table indexed by cut position and two 16-class colors. It uses a resident split pattern only when it approximates those colors more closely than the majority tile. Six equivalent tiles and flips free space for those patterns. The cartridge still has a single four-color palette per hardware tile. The banked assembly and tables occupy padding beyond verified sound sample boundaries. Link checks guard the spare ranges, existing bytes and WRAM budget. Each ROM is 8 MiB.

The first trial incorrectly enabled a pattern-streaming option which also doubled the record stride. It read unrelated columns on alternating tiles. Those results were discarded. The final hook runs after the ordinary four-byte record loop. [Validation](verification.txt) compares the emulator's subsamples, split positions, records, tile numbers, palette attributes, depths and clips to a separate calculation. All 29,628 cached draws per width passed, including five returns from live draws. All seven elevated-enemy checks passed per build. Test ROMs keep the original 40-entry actor depth buffer.

[Pixel scores](scores.csv) · [Image summaries](summary.csv) · [Timing trials](timing.csv) · [FPS and checksums](fps.csv)
