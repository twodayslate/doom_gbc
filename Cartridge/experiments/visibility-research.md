# Restricted Dread-style visibility preprocessing

This is an offline coverage study, not a ROM benchmark or a claim of frame-rate improvement. The renderer implementation remains unchanged. The [analyzer](analyze_region_fans.py), [per-sector measurements](data/region-fans.csv) and [accepted camera rectangles](data/region-fans-regions.csv) are retained for reproduction.

## Primary source

Dread source drop, revision `d094f08a2faa1ed0d928d6e22404019e447e53a7`:

- [ComputeAllVisibility, ComputeVisibility_Rec and BuildVisDrawLists](https://github.com/Krzysiek-K/Dread-source-drop/blob/d094f08a2faa1ed0d928d6e22404019e447e53a7/dreadtool/src/dread_mapgen.cpp). The compiler opens doors for visibility construction, clips portal beams, splits camera regions, computes ordered visible-line lists, and retains door conditions.
- [Runtime visible-line traversal](https://github.com/Krzysiek-K/Dread-source-drop/blob/d094f08a2faa1ed0d928d6e22404019e447e53a7/dreadmake/src/dread_asm_draw.s).
- [Shared endpoint transforms and line projection](https://github.com/Krzysiek-K/Dread-source-drop/blob/d094f08a2faa1ed0d928d6e22404019e447e53a7/dreadmake/src/dread_asm_lines.s).
- [Generated size-specific scalers](https://github.com/Krzysiek-K/Dread-source-drop/blob/d094f08a2faa1ed0d928d6e22404019e447e53a7/dreadmake/src/dread_codegen.c).

The transferable part is visibility preprocessing. The 68000 arithmetic, Amiga blitter and bitmap layout do not fit this GBC renderer directly.

## Current coverage

The existing [room compiler](../tools/room_spans.py) requires a rectangular sector no larger than 508 units on either axis, all boundary edges on the rectangle, and selects its longest eligible opaque texture run on each side. Only 361 of 1,385 sector records contain any fast-path wall. This counts sectors, not their area or how frequently they appear on screen. Its [native fan](../plugins/phobos/engine/src/states/room_spans.c) computes a restricted arc of distances to those walls.

A whole-sector axis-aligned visibility kernel extends this to only 17 additional sectors and zero additional Hangar sectors. That cheap extension is unlikely to justify a new path.

## First useful restricted test

The following restricted algorithm is our proposed adaptation of visibility preprocessing. It is not an algorithm copied from Dread, and these counts do not measure Dread's renderer.

Partition each sector's bounding box by its vertex x/y coordinates. Keep camera rectangles with width and height at least eight units which lie entirely inside that sector. For every eligible axis-aligned opaque wall segment on a native 16-unit grid plane, take the convex hull of the rectangle's four corners plus the wall's two endpoints. Accept the rectangle-to-wall association only if that hull lies entirely in the same sector.

The geometry check uses exact fractions. It tests the convex hull's interior point using the even-odd sector boundary test, then clips every sector boundary segment against the hull. Any segment entering the hull interior rejects the association. This also conservatively rejects internal/self-referencing boundaries. The source wall uses the existing material exclusions and must exceed 16 units in length. The current compiled longest-run merging is not applied here.

If the hull is inside one sector, every segment from any camera point in the rectangle to any point of the source wall stays in that sector. No floor, ceiling, material, light, portal, grille or other sector boundary can intervene. This permits the existing plain opaque-wall fan to bypass its grid ray for a restricted arc. Keep the existing six-unit endpoint inset and two-bearing clearance. Keep the existing ray fallback for every other bearing, source material, camera position, and dynamic condition.

Candidate associations still need native material-attribute validation, the current distance guard (8..508), image/depth comparison and measured timing before adoption. Coverage alone does not establish a speedup.

| Map | Existing sectors with a fan | Sectors with a candidate region | Added sectors beyond existing | Camera regions |
| --- | ---: | ---: | ---: | ---: |
| E1M1 | 17 | 32 | 16 | 269 |
| E1M2 | 55 | 89 | 36 | 728 |
| E1M3 | 12 | 44 | 35 | 1,020 |
| E1M4 | 27 | 77 | 50 | 807 |
| E1M5 | 23 | 45 | 26 | 1,292 |
| E1M6 | 108 | 158 | 65 | 1,377 |
| E1M7 | 11 | 26 | 18 | 822 |
| E1M8 | 33 | 39 | 8 | 165 |
| E1M9 | 75 | 99 | 24 | 615 |

The candidate covers some rectangle in 609 sectors, including 278 which lack an existing fan. Preserve the old path as well, so the union could serve some rectangle in 639 sectors. It remains partial camera-position and bearing coverage within each sector. The largest sector currently has 666 candidate rectangles; the first Hangar test has at most 81 per sector.

A small initial ROM test can target Hangar only. Use one immutable wall record `{uint16 plane,from,to; uint8 material,shade;}` (8 bytes), region records `{uint16 x0,x1,y0,y1; uint16 wall[4];}` (16 bytes), and a sector directory `{uint16 first_region,count;}` (4 bytes). Select the longest proven wall for each outward direction per region. Missing wall indices trigger the normal ray path. Hangar's 269 region records require 4,304 bytes, plus 340 bytes for its sector directory and wall records. They fit a 16 KiB bank even with one wall record per original linedef. Use 16-bit region counts for later maps.

Cache the current region identity until the player exits its rectangle. Rebuild radial distances at each changed camera position as the present path does. Turning in place reuses the fan. This avoids line sorting, polygon clipping or additional visibility multiplication at runtime. A later offline merge can join adjacent rectangles with the same chosen four wall indices.

## Reproduction

Run from the Cartridge directory with the project's PyBoy Python environment (it supplies Pillow and NumPy). The retained data uses the Episode One WAD with SHA-256 `1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771`.

```sh
python experiments/analyze_region_fans.py --wad /path/to/doom1.wad \
  --output experiments/data/region-fans.csv
```

The main CSV reports per-sector counts and lower-bound camera area. The sibling `region-fans-regions.csv` records all accepted camera rectangles. Neither file measures FPS.

## Proposed aiming-envelope experiment

The earlier inline first-shot prototype measured roughly 38 ms of candidate work in E1M5 after the conservative world-space bounding box was applied. The [current study and controlled timings](aim-bounds.md) retain the exact ROM identities and distinguish query time from frame time. That box is relatively loose when the narrow aim cone lies diagonally across it. A future experiment could retain map-order iteration and reject objects using a tighter table before the exact dot products.

Precompute an outward-rounded X interval for every 64-unit Y band of the cone, including the complete actor-radius and signed-floor envelope. A quarter-turn coordinate rotation could reduce the yaw table to 64 headings. Quantizing the outward X endpoints into 64-unit cells suggests a table of approximately `64 headings × 67 Y bands × 2 endpoint bytes = 8,576 bytes` for the gun range, plus roughly 4.5 kB for the rocket range. These are preliminary storage estimates. The represented range, camera-relative band indexing and sentinel rows need verification before those layouts are accepted.

Copy one heading's intervals to temporary RAM once per candidate list. The ordered iterator can then reject points outside the row's interval before executing either dot product. This idea is unimplemented and unbenchmarked. The native assembly cost, table-copy cost, quadrant rotation, rounded sine norm, negative-coordinate floor behavior and every band edge must be compared with the current iterator. A tighter geometric envelope is useful only if the saved work exceeds its lookup cost. Preserve the original exact filters and target order, and compare the complete candidate lists before measuring FPS.

## Other new primary sources checked

- [Danny Spencer's GBC shader source](https://github.com/nukep/gbshader/blob/94f2726338831294c735caa2e6cd3434a7349209/src/shader.asm) and [technical blog](https://blog.otterstack.com/posts/202512-gbshader/). It patches per-view constants into a WRAM inner loop and run-encodes blank source rows before rendering. Our wall kernel already patches ROM page, U/V stride, palette and format instructions, so patching alone is not a new architectural fix. Its early zero-row encoding supports the separate sprite occupancy experiment. Its lossy logarithmic arithmetic should not replace exact hit tests.
- [mcejp's GBA raycaster post](https://mcejp.github.io/2024/10/16/gba-raycasting.html) and [source](https://github.com/mcejp/GBA-raycaster). It emits per-column sprite spans and generated scaler code, and emphasizes repeatable target-cycle benchmarks. The source-column span representation is relevant to the separate sprite experiment; the GBA performance itself is not evidence for CGB performance.
- [Doom8088's declared tradeoffs](https://github.com/FrenkelS/Doom8088/blob/b3073a2eb2811cd14caba6549694fc3bfcd6dd29/README.md) include removal of floor/ceiling textures and light diminishing. Those are not a compatible default for the current fidelity request. Its lower-detail modes should not be used as a benchmark guarantee for this engine.
