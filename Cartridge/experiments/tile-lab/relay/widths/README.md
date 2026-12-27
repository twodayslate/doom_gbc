# v117 · Wider projection on the Hangar grid

The native Shared Tiles renderer can now project **40, 80 or 160 sample columns** when a first-level camera misses the primary background cache. All [four builds](results/builds.csv) fit the same 8 MiB cartridge. The primary cache, other eight missions and GB Studio export retain their existing renderers.

**Use `split40.gbc` to try the wider view in motion.** It was the only wider build to clear 10 FPS on each of the six routes that exercise the grid. For the highest average match to the PC captures use `w40.gbc`. I kept [v116](../chroma/README.md) as the performance baseline. The 0.08 percentage point improvement from full 40 costs half the frame rate.

## Matched comparisons

The [123 background cameras](results/views.csv) cover 2,204,160 pixels per build. The test bypasses primary lookup in emulator memory so all five ROMs draw those views with the grid. It excludes actors, gun and HUD. These are the same tuning views used in v116. The separate gameplay runs include actors, input, sound processing, weapons and both caches.

| [Build](results/summary.csv) | PC 4×4 match | Exact RGB555 | Edge match | PC native match | Views ≥50% on PC 4×4 | Mean grid FPS | Fight FPS | Walkway FPS | Stairs FPS | Continuous FPS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Before · 20 | 43.97% | 7.31% | 40.92% | 42.21% | 35 | 25.28 | 21.10 | 19.31 | 20.31 | 26.91 |
| 40 | **44.05%** | **7.33%** | **41.30%** | **42.22%** | 35 | 12.61 | 10.75 | 9.36 | 9.96 | 20.20 |
| 80 | 43.79% | 7.22% | 40.95% | 41.97% | 34 | 6.50 | 5.58 | 4.78 | 5.18 | 16.89 |
| 160 | 43.52% | 7.12% | 40.84% | 41.75% | 32 | 3.35 | 2.79 | 2.59 | 2.79 | 15.12 |
| 40 · early merge | 43.72% | 7.27% | 40.59% | 41.99% | 33 | 15.56 | 12.54 | 11.55 | 11.15 | 21.75 |

The [scorer](../../../pixel-audit/score.py) counts a match if all three 5-bit color channels differ by at most two levels at the same coordinate. Exact requires zero difference. PC 4×4 averages each 4×4 block of the original 320×168 playfield before alignment to 160×112. Native uses a direct box resize. The edge score uses the [PC surface boundaries](results/surfaces.csv). The [full results](results/accuracy.csv) include the desktop renderer as a separate reference.

| PC 4×4 comparison | Before · 20 | 40 | 80 | 160 | 40 · early merge |
|---|---:|---:|---:|---:|---:|
| Computer room | 58.38% | 50.98% | 49.38% | 49.62% | 53.38% |
| Closed door | 41.34% | 42.69% | 40.90% | 40.84% | 42.21% |
| Open door | 48.82% | 44.38% | 47.50% | 47.36% | 44.02% |
| Stairwell | 78.83% | 81.18% | 80.73% | 81.31% | 79.86% |
| Upper landing | 52.97% | 53.06% | 53.06% | 53.47% | 49.17% |
| Green walkway | 76.62% | 77.17% | 77.20% | 77.05% | 77.65% |
| Outdoor ledge | 38.13% | 37.77% | 36.61% | 36.28% | 36.94% |
| Entrance | 34.17% | 35.10% | 35.52% | 36.23% | 33.90% |

Full 40 improved 65 views, lost 57 and tied one. Wider sampling helped place the sides of the steps and the walkway. Repeated tile fitting erased slats on the computer cabinets and seams on the upper landing. The outdoor view still misses the blue floor on the right. Even 160 columns lost ground in 73 of 123 views.

All 123 primary backgrounds stayed pixel-identical across builds, scoring 40.70% against PC 4×4. At those exact positions normal play still goes through the 1,336-view primary cache. The [offset actor views](results/offset-actors.csv) use ordinary cache selection at nearby coordinates.

## Where the horizontal detail goes

[Measured inside the emulator](detail117.py), averaged over the same 123 cameras. Each view ran twice. Both draws had to produce the same ray data.

| [Distinct values per frame](results/detail-summary.csv) | Angles | Cached bearings | Different sector paths | Depth and sector records | Including texture coordinates |
|---|---:|---:|---:|---:|---:|
| Before | 20 | 16.41 | 10.07 | 16.86 | 18.69 |
| Both 40 builds | 40 | 16.65 | 10.17 | 30.37 | 37.19 |
| 80 | 80 | 16.80 | 10.28 | 52.22 | 73.22 |
| 160 | 160 | 16.99 | 10.39 | 81.58 | 139.11 |

Each cached camera has 64 bearings for a complete turn. A roughly quarter-turn view uses about 17 of them. Several bearings may cross the same sequence of surfaces. The [per-view trace](results/detail.csv) counts full stored paths, then the actual projected records up to the first blocking surface. Even two rays through the same path can produce different depths and texture coordinates.

The [projector](wide117.asm) runs 2, 4 or 8 interleaved passes of 20 rays. Sample centers are 4, 2 or 1 pixels apart. The [linker](build117.py) installs 1/1024-turn depth and tangent tables and preserves fractional angles during path selection. Each of 25 camera offsets and 256 base yaws encodes the first bearing and the split between adjacent bearings. The build checks all 25,600 fractional choices, including wraparound.

The output is still 20×14 hardware tile cells, each with one palette and an 8×8 pattern. The projected height bands are four pixels high. The sprite compositor gets 40 half-tile depth samples, with the last pass supplying the per-tile vertical clipping list. This limits how closely a sprite can follow a narrow opening. Both approaches reuse scratch space from the rounded turn cache and invalidate its tags. They keep the display handoff guard before temporary writes.

* **Full 40, 80 and 160.** Each pass shades its own tiles. Matching identifiers and attributes pass through unchanged. For different tiles the [compiler](mix117.py) uses eight shapes and six color ramps to fit a pair of half-width samples to a resident pattern. It preserves the shoreline palette and excludes the ink shared with status digits on the blue palette. Merging 160 takes three successive levels of approximation.
* **Early merge at 40.** [Merge material tags](split117.asm) before the expensive final texture pass. A [table built from existing patterns](split117.py) selects a split tile for a high-contrast edge with an acceptable fit. Otherwise the right sample retains its full texture. Wet cells stay with the shoreline painter. Across 246 draws this method inserted 3,332 split cells out of 68,880. Both 40 builds use the same projection.

The earlier [rounded path selection trial](results/rounded-summary.csv) reached 44.00%, 43.66% and 43.47% at 40, 80 and 160. Use `link(..., precise=False)` to reproduce those [builds](results/rounded-builds.csv). Treating equal shape classes as interchangeable reduced those scores to 43.82%, 43.53% and 43.13%. In the early merge prototype, contrast cutoffs of 1, 3, 4 and 7 scored 43.69%, 43.70%, 43.71% and 43.73%. Four retained more stair and cabinet detail than seven. These preliminary trials used rounded path selection.

The next useful experiment would store additional directions just where the sector path changes and preserve thin edges with a dedicated set of split patterns. Increasing sample count alone spends most of the added time repeatedly shading the same surfaces.

## Gameplay and verification

[Timing](results/timing.csv) counts completed background page flips per emulated second. The six-route mean weights turning, turning while walking, reverse movement, the computer fight, the walkway and the climb equally. Runs last 300 LCD refreshes each, except the 150-refresh climb. The six primary routes averaged 33.22 FPS in every build. The [810-refresh continuous run](results/controls.csv) starts with 360 refreshes on primary backgrounds. Its [overall FPS](results/continuous.csv) overstates speed in the grid rooms.

The 160 build held a frame for up to 737 ms on the climb. First ammo change in the grid fight took 151 ms before, 251 ms at full 40, 218 ms at 80, 385 ms at 160 and 218 ms at early merge 40. Controller timing is identical but simulated positions and damage diverge. Use the stills for camera matching. The [motion test](results/visible-motion.csv) and [continuous video test](results/visible-controls.csv) also count visible changes affecting at least 1% of the playfield.

[Validation](check117.py) compares the [ray records](results/check-rays.csv) with independent floating-point projection at fixed cameras, four turns and a moving door. It checks both depth lanes and all 68,880 cells in each build against the expected [full reductions](results/check-fold.csv) or [early merge](results/check-split.csv). The [shared mapping check](results/check-coverage.csv) verified all 412,672 stored paths from 6,448 camera origins. This covers the stored data. It does not test gameplay from every possible position.

[All nine missions](results/check-missions.csv) fired five shots per build without input overflow. ModRetro checked all four cartridge headers. A separate PyBoy 2.7 play session checked moving forward, reversing, turning, firing four rounds and returning from the map in the early merge build. The brief white flash at the map transition remains. Testing used emulation only.

## Reproduce

Follow the [v116 prerequisites](../chroma/README.md#checks-and-reproduction), including the local game inputs and PC references. Set `PYTHON` to the interpreter with the benchmark dependencies. From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/widths/run.sh all
```

The [runner](run.sh) supports `build`, `check`, `detail`, `scores`, `time`, `controls`, `report` and `video`. The report checks all three measurement manifests against the ROMs on disk and rechecks scores for each illustrated view. FFmpeg enables the optional videos.

Outputs are local to `Cartridge/build/shared-v90/widths/`. Press **Start** for Shared Tiles in `w40.gbc`, `w80.gbc`, `w160.gbc` or `split40.gbc`. The comparison sheets are `pc-native.png` and `pc-before-after.png`. The five scenes in `motion.mp4` show identical controls across builds at LCD speed. The uninterrupted input sequence is in `controls.mp4`. The repository tracks source, documentation and numerical measurements only.
