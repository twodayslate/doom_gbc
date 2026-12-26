# Lower walls and stair edges in Shared Tiles

Use `build/shared-v90/edges/both.gbc` for the stair test. Start launches Shared Tiles. The separate `risers.gbc` build has flatter stair faces and the highest average match to the PC reference. These options are [8 MiB post-link experiments](results/builds.csv) based on the [resident surface build](../surfaces/README.md). They leave the regular GB Studio build unchanged.

## Results

All gameplay measurements count completed background page flips in PyBoy 2.7.0 with CGB and audio emulation. They include player movement, foreground work and combat. Physical cartridge timings remain untested.

| [Measurement](results/summary.csv) | Previous | Materials | Contours | Both |
|---|---:|---:|---:|---:|
| PC 4×4 match, 123 secondary grid views | 35.43% | 38.17% | 36.43% | 38.08% |
| Exact RGB555 equality | 2.33% | 2.53% | 2.18% | 2.50% |
| Lower wall pixels | 15.70% | 42.04% | 27.09% | 41.64% |
| Boundary pixels | 36.07% | 41.37% | 35.98% | 40.48% |
| Floor pixels | 31.02% | 31.42% | 31.00% | 31.45% |
| PC 4×4 match on primary cache hits | 36.23% | 36.23% | 36.23% | 36.23% |
| Desktop replay match, 1,734 draws | 60.23% | 60.88% | 60.15% | 60.87% |
| Continuous play FPS | 21.53 | 21.53 | 21.38 | 21.38 |
| Six-route mean FPS | 17.79 | 17.82 | 17.75 | 17.75 |
| Computer fight FPS | 14.53 | 14.53 | 14.34 | 14.34 |
| Walkway FPS | 11.95 | 11.95 | 11.95 | 11.95 |
| Stair climb FPS | 13.54 | 12.74 | 12.74 | 12.74 |

The [PC test](results/accuracy.csv) uses the same 160 × 112 background cameras as the previous experiment, with the primary directory disabled in emulator memory only for the forced grid test. A match allows up to two RGB555 levels on every channel. The PC reference uses 4 × 4 downsampling. Only 20 of 123 views reach 50% agreement with both changes. The [lower-wall mask](results/surfaces.csv) covers 193,264 pixels, about 8.8% of the test. This is a targeted improvement.

In the [individual views](results/views.csv), 75 scores rose, 41 were unchanged and seven fell. The largest gains were close views of the stair sidewall, including 45.39% to 88.63% at edges-011. The raised platform at portals-008 went from 25.22% to 35.68%. The bottom stair camera moved only from 79.75% to 79.88%. The upper landing fell from 50.90% to 50.85%, the open door from 50.06% to 49.78%. The walkway remained at 75.82%. The largest loss was 0.57 percentage points at portals-013.

Against the project's separate desktop renderer, 120 rotated cameras lost 1.79 percentage points. The [independent replay](results/holdout-summary.csv) gained 0.64 points, with 364 better and 296 worse draws. Of all 1,734 draws, 20 used the primary cache, 1,714 the secondary grid and zero live traversal. [Depth, clip, material and light records](results/holdout.csv) matched throughout. Coverage describes first-level geometry. It does not imply that every possible position has a 160-column image.

The [six-route mean](results/timing.csv) weights offset, curved, reverse, combat-offset, walkway-offset and climb-offset equally. The combined version lost two flips over the 150-refresh stair climb and one in the 300-refresh fight. Its [continuous run](results/continuous.csv) lost two flips over 810 refreshes. The [longest hold](results/visible-controls.csv) without a 1% visible change remains 804 ms. The [stair hold](results/visible-motion.csv) shortened from 167 to 151 ms. These runs use fixed input durations, so positions can diverge. The comparison stills use fixed cameras.

## What changed

1. The old caster picked every upward face by height alone. The [compiler](profiles92.py) reads lower sidedefs from the local first map and votes by destination sector and rise of 1–2, 3–6 or 7+ height units. Each unit is eight world units. Explicit step textures take precedence, and missing entries use the closest populated bucket. Materials with the same sector and bucket can still alias. The tables use no reference captures or camera coordinates.
2. The [caster](edges92.asm) preserves the existing 20 rays, live portal limits and depth used by actors. It labels exposed half-tiles as body, crest, toe, single step or narrow edge. The contour version checks 1,280 fractional height entries against the existing projector, then chooses a crest profile at draw time. Outside those heights it uses the ordinary crest. Where rounding collapses a step, only a band freshly painted by that crossing can receive an edge. The clip limit itself stays fixed.
3. The packer uses the old pair rules on ordinary columns. Marked pairs index a 64 × 64 lookup, using tag 142 with a temporary attribute byte to select one of 134 resident tile and palette combinations. No new VRAM tiles or per-frame tile uploads are needed. The first-level grid-only caster borrows the unused tail of its cloned material directory. Other missions keep their full directory in the live bank.
4. An early trial processed liquid transitions as plain risers. It recovered 61 short rises but reduced the walkway score to 72.53%. The final version keeps the original two-sample shoreline for all 269 rises from liquid sectors. Of the other 1,142 rises, 881 span a band, 16 recover a narrow edge and 245 stay clipped. The first combined trial scored 37.81% overall and 40.95% on lower walls. Lighter steel, bronze and sector-lit gray body trials scored 37.47%, 36.52% and 37.09% overall. A softer fixed gray crest gave 38.07% before the shoreline fix.
5. The floor scan skips rows without relevant tags and shortens the neighbor test on uniform interiors. In rows 10–13 the shared writer already looks up projected deck tiles. A second lookup page sends ordinary floor directly to the same deck class there. The [isolated trials](results/speed.csv) averaged 17.59 FPS with neither shortcut, 17.55 with the scan, 17.69 with direct deck tags and 17.75 together. All four produced identical pixels at the 123 grid views. The stair run stayed at 12.74 FPS throughout. More speed there will require reducing the cost of the marked columns themselves.

## Verification and reproduction

From the repository root, use the [surface build prerequisites](../surfaces/README.md#reproduce) and the same locally supplied map and comparison data. Set `PYTHON` to the interpreter with PyBoy, Pillow and NumPy. RGBDS builds the assembly and FFmpeg makes the videos.

```sh
Cartridge/experiments/tile-lab/relay/edges/run.sh all
```

Individual commands are `build`, `check`, `compare`, `components`, `report` and `video`. The [linker](build92.py) checks the source ROM hash, ranges and patch bytes before writing. The regular build and earlier measurements stay in place.

- [Portal test](verify_rises92.py) compared 1,411 rises. It checked 5,549 marked bands, 63,331 unchanged bands and the actual tile and attribute writes. Both center posts at the stair foot showed seven spans, at pixel rows [88,108), [64,80), [52,64), [44,52), [36,44), [32,36) and [28,32).
- [Relief test](verify_relief92.py) compared 256 synthetic panels across four animation phases, including identical runs, dry and wet edges, padding and both WRAM banks. All 1,081,344 bytes matched. A negative control that skipped ordinary tag 148 failed on plain floors.
- [Directory probes](results/cells.csv) covered 124,050 cases, including 86,975 eligible hits. The [primary decoder](results/check-wide.csv) passed all 1,336 entries. [Projection checks](results/check-rays.csv) covered 10,180 rays and nine door heights.
- [Mission runs](results/check-missions.csv) fired five times on each of the nine maps without overflow. The combined build protected [2,637,110 bytes of writer state](results/check-wram.csv) and checked [745 displayed maps](results/check-display.csv) against staged tile and attribute data. The ModRetro emulator also ran the combined cartridge from the title, moved through the starting room, turned, fired and reversed.

The [comparison harness](bench92.py) writes local files under `Cartridge/build/shared-v90/edges/`. Open `pc-before-after.png` for the PC and both cartridge generations, `comparison.png` for the individual experiments and `before-after.png` for actor views. The gameplay recordings are `motion.mp4` for the four isolated routes and `controls.mp4` for the continuous run. The generated cartridges, captures and source game assets stay local.
