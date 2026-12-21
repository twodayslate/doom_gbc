# Shared original-map plane boundaries

The base grid renderer approximated many irregular shorelines, steps and
portals at 16-unit cell crossings. A material-filtered overlay corrected selected waste
banks, but could not consistently preserve the original finite edges or share
their depth with the wall and sprite renderers.

## Source geometry and shared rendering

`tools/plane_geometry.py` imports original two-sided boundaries when floor,
ceiling, paving, lighting or moving-plane state can change. It uses the same
canonical sector IDs as `import_episode.mapdata`. Once an irregular boundary
selects a sector pair, **all** original segments of that pair are retained,
including aligned segments. This prevents replacing an approximate crossing
without retaining another part of the same pair. A one-hop junction closure
also includes eligible aligned pairs incident to those segments' vertices.
Without that closure, a raster cell can briefly visit a third sector: removing
its approximate exit then loses the actual aligned exit at the same junction.

The nine maps contain 984 retained segments. The generated
`include/plane_geometry.inc` and `src/data/plane_art.c` store 15,532 bytes in
physical bank 511: ten-byte map headers, twelve-byte finite-edge records,
sector offsets and sorted one-byte adjacency lists. The largest directory is
602 bytes. Boundary ownership and plane projection depend on sector geometry,
not texture IDs. `plane_edges.c` projects a bounded visible set once per view;
`plane_reconcile.c` rebuilds the floor crossing stream and shares foreground
crests with wall and sprite clipping. Existing aligned crossings retain their
ordinary path outside the imported junctions.

The opaque grid distance is a cell-entry estimate. Finite source crossings
retain a six-bin (24-world-unit) allowance, rounded up from the 16-unit cell
diagonal, while native crossings keep the original cutoff. Shared source
crests include rising faces, using the same row table and exclusive above-eye
cap as native portals. The helper reads that table with an explicit banked
copy because its pointers address the column renderer's ROM bank.

The old shoreline runtime, generated data and headers are archived under
`experiments/legacy-shore-overlay`. Production no longer invokes those overlay
passes. The generic renderer still uses the shared integer math helpers.

Geometry selection and depth are independent of object, texture and map names.
This does not mean every display path has the same pixel quality. The fine
four-pixel floor compositor currently supports only the high brown/low green
material pair (native palettes 1 and 6); other materials use the shared coarse
depth correction. The geometry-only diagnostic consumes the same portal-depth
queries and far-wall projection, but retains its own coarse floor painter.
One-sided opaque walls still use the grid marcher, not original finite-wall
intersections. These limits prevent claiming exact geometry in every view.

## Work reuse and memory ownership

`plane_edges.c` retains at most 35 source candidates at a fixed X/Y/mission,
reusing relative endpoints and reciprocal plane coefficients while turning.
Live floor, ceiling and material state is read again when projecting each view.
A denser pose uses the original uncached scan; it never uses a partial cache.
The cache occupies SRAM bank 3 B600..B82F, also used by the stationary backdrop.
Both backdrop writers and mission setup invalidate CEC5 before reusing it;
B830 remains the backdrop-valid byte. The sector directory ends before B2C0,
where compositor metadata begins.

The fixed-WRAM addresses are documented in `include/plane_memory.h`.
PCM owns CE10..CE8B, including its live 32-byte mix buffer at CE60 and
executable bank-switch trampoline at CE80. Hitscan owns CE8C..CE99. Plane
depths, query state and pose-cache metadata occupy CEA0..CECB, below the
runtime stack that starts at CFF0. The initial integration incorrectly reused
PCM's buffer and trampoline; overlapping mover sounds then crashed the ROM.
The replacement allocation leaves full sound mixing enabled. The Nuclear
Plant donut interaction is retained as an explicit regression case, together
with a check that the PCM trampoline survives sector rendering.
Mission setup invalidates the cache after its deeper stack work, and a full
redraw forces fresh source preparation before consuming any frame metadata.
The final artifact passed 1,200 refreshes of the donut plus held Attack,
consuming all 50 bullets and retaining the mixer trampoline through 6,799
extended-mixer interrupts. The deepest sampled stack pointer was CF1A,
78 bytes above CECB; this is measured headroom for that stress case, not a
proof of a universal stack bound.

The projected set holds 64 edges. The native floor stream holds 15 crossings
and eight foreground crests per column; its finite-edge collector holds 32
events. Those bounds remain native renderer limits. The fine compositor holds
32 edges and eight height/material groups; overflowing either disables that
entire fine pass and retains coarse rendering. Floor masks can reuse resident
tiles for complete mixed-floor patterns or leave identical solid tiles alone.
The rare generated patterns use the shared tile allocator before actors.

Against a forced uncached scan of the same prototype, all 48 shoreline views
retain identical edge counts, ordering and sector ownership. Coefficient
quantization changes at most 36 dry-mask pixels per 160×112 frame (0.20%); all
original-PC contour and negative-coverage guards still pass. All 48 tested
poses fit the cache, including twelve with 35 candidates. Native arithmetic
checks covered 15,000 signed divisor vectors and 2,000 collector cases.

## Distant closed sectors

The coarse far-map importer previously retained two-sided closed sectors only
when their upper texture looked like a door. This omitted E1M8's raised closed
sector 30, whose visible lower face is BROWN96. `coarse_wall_faces` in
`tools/performance_art.py` now selects every closed portal from its heights,
handles either winding, chooses its exposed upper/lower sidedef and retains
the live opposite-sector test. Open portals remain open.

Only the nine existing far payloads were regenerated, in data packs 0, 2, 13, 14,
16, 28, 31, 99 and 100. Their sizes and pointers are unchanged. Each previous
payload was independently regenerated and matched its existing bytes before
replacement.

Finding that missing wall also exposed a projection limit: the normal fine
projection table stops near 1020 world units, while this wall is about 1440
units away. `far_projection.c` retains the coarse march's full perpendicular
depth before its compatibility clamp. It projects the live wall heights at
that distance and supplies the same depth to sprite occlusion. Both
`performance.c` and the texture-free diagnostic in `geometry.c` consume this
shared span. Fine walls, floor stages and portal projection retain their
existing paths. Four render-bank scratch bytes at D5F8..D5FB hold the far depth
and projected span.

The performance code bank compiled to 0x3FE3 bytes, leaving 29 bytes. The new
far helper compiled to 693 bytes. Pack 130, a 16KB collision-only page read through
`copy_rom`, moved to the freed physical bank 510. Two flagged Level.blocks
pointers and `Banks.finish` preserve that relocation, freeing one complete
auto-bank without changing collision bytes.

## Validation and remaining limits

- `tests/test_plane_geometry_data.py` checks canonical aliases, finite edges,
  plane changes, data layout and bounded indices.
- Junction selection also checks a three-sector vertex with an aligned exit
  and disconnected aligned edges. The 1,443-fixture-camera capacity audit
  requires at most 42 visible source segments, below the 64-entry cache.
- `tests/test_coarse_geometry_data.py` checks raised blocks, arbitrary-material
  closed ceilings, reverse winding, open portals and one-sided walls.
- The independent PC-renderer fixture in `tests/test_plane_geometry.py` checks
  45 material/geometry views. All nine E1M8 pit views now have zero mismatched
  stable floor, sky or wall cells across all three normal display modes.
- `tests/test_stairwell_depth.py` passes all three modes, including hidden
  lower-landing objects, visible corpses, isolated turning views, continuous
  landing shading and ledge movement. The two non-textured modes match
  3,529/3,729 stable upper-room samples from PC Doom on the official artifact.
- All 48 `test_shore_visibility.py` and 24 `test_shore_risers.py` views pass
  after junction closure and shared crest integration.
- `tests/test_geometry_far_depth.py` independently decodes the diagnostic tile
  legend and checks nine geometry-only pit views. Sky shares its ceiling ink;
  all 27 surface checks have zero mismatched stable cells.

At this checkpoint, the general 45-view audit still records the pre-existing
E1M6 and E1M7 limits: E1M6 rays can hit a solid grid cell whose center lies on a
diagonal one-sided wall even when the original ray passes its open half.
Correcting two-sided plane crossings cannot undo that early opaque hit.
E1M7's remaining blue spill occupies 26–31 native pixels at the bottom of mixed
8×8 floor tiles; the coplanar edge needs pixel-level material mixing rather
than painting the whole tile with the blue palette. These require their own
generic finite-wall and partial-tile corrections; they are not texture-quality
problems.

The expanded junction data fixes the Hangar landing's missing aligned exit,
which otherwise allowed its corpse to show through the top stair. The broad
shoreline audit also identifies a pre-existing opaque-wall footprint limit at
E1M1 (2936, -3048), yaw224: the last eight-pixel strip samples a distant wall
while several original rays in that strip hit a nearer foreground wall.
Disabling fine contours leaves 32 false dry pixels; composition reduces this
to 24, so the residual is not introduced by the fine floor shader. A complete
258-view diagnostic retains the same 12 opaque-coverage failures before and
after junction/crest integration: both E1M1 poses lose 24 pixels per mode;
E1M6 (-1176, -1720) loses 249 pixels at yaw78 and 343 at yaw94 per mode.
Dry and liquid interiors pass throughout; the full opaque-coverage suite does
not yet pass. Temporary diagnostics collect the existing assertions without
changing the checked-in tests.

## Official artifact and performance

`build/doom-shared-planes.gbc` was built with the plugin's official native
GB Studio CLI, with matching symbols in `doom-shared-planes.gbc.debug`.
SHA-256: `647255aed27e505947ce9164ccaa38e8c8e8dd02450891e273b24c7cbcbeaa0c`.
The 8 MiB CGB-only cartridge passes header and checksum inspection. Direct
native play checked boot, Start, forward movement, right turns and neutral
input; this does not verify browser UI or physical hardware.
The retained native recording is `build/shared-planes-native`, with verified
samples reviewed from frames 360 through 630.

On that exact ROM, `test_stairwell_depth`, `test_shore_visibility`,
`test_shore_risers`, `test_geometry_far_depth` and `test_ledge_visibility` pass.
The 72 elevated-Imp views remain visible, three opaque-wall views remain
hidden, and six silhouette comparisons match the PC fixture. Eight import
tests and five coarse-geometry data tests pass. The full 45-view geometry
audit still fails 24 surface checks at the documented E1M6/E1M7 cases.
The sprite suite passes soldier silhouette/pose/tile-alignment checks but
fails its moving-rocket publication check: the low frame rate jumps past
the intermediate depths that assertion requires. This is not a full-suite
success. Logs and the official artifact identity are retained in
`build/shared-planes-validation`.
All five live cache/audio checks also pass on this SHA: donut, door, floor,
stationary actor redraw followed by turning/movement, and 1,200-refresh
donut/shooting. The door exposes multiple live depth states while source
ownership remains constant. The tested slow floor is outside the view and
uses overflow fallback, so it proves live state/stability rather than visible
cache-hit floor projection. The stationary scene uses hardware actors and
does not take a saved backdrop snapshot; the report marks that path untested.

The actorless right-turn benchmark at original E1M1 (3024, -3278, yaw28)
counts distinct 160×112 playfield images during 600 CGB LCD refreshes
(59.7275 Hz), with actors hidden. It measures **1.89 FPS in each of the three
normal display modes**. Maximum observed per-frame yaw changes are 55, 53 and
55 angle units for dithered+color, textured and dithered respectively. This
remains far below the required playable frame rate. The previous
material-filtered overlay measured 4.38 FPS at this pose; the earlier playable
build measured 11.45 FPS in dithered+color.

The pose cache reduces warm source setup from 5.13 to 3.88 LCD refreshes on
average, but duplicate coarse reconciliation and fine floor composition still
dominate this room. These correctness changes are experimental and have not
replaced the previous playable browser export. Plugin preview status reports
no live owned preview after the server restart; no new browser build was
opened. The source is shared across maps, but neither universal visual parity
nor acceptable performance is established.

Reproduce the actorless turn with:

```sh
python tests/benchmark_plane_turn.py --rom build/doom-shared-planes.gbc --wad /path/to/doom1.wad --report build/shared-planes-validation/performance.json
```

The live cache/audio regression harness uses actual Use and Attack inputs,
without patching mover state or disabling audio:

```sh
python experiments/shared-planes-cache-check.py --rom build/doom-shared-planes.gbc --wad /path/to/doom1.wad --case donut --frames 1200 --shoot --report build/shared-planes-validation/donut-shoot.json
```

Its other cases are `door`, `floor` and `stationary`. Matching official
symbols are found automatically in the ROM's `.debug` directory. Ownership
checks require those symbols; the report distinguishes cached and overflow
poses and whether a stationary backdrop snapshot actually occurred.
