# Original-source BSP geometry experiment

This replaces Hangar’s **geometry-only diagnostic view** with a renderer that consumes the original Doom map’s BSP and directed wall segments. Normal gameplay keeps its existing renderer. All nine Episode One maps, actors, sounds, controls and existing rendering data remain in the cartridge; the new source renderer currently runs only for Hangar geometry mode.

The aim is to fix geometry at its source and measure whether removing the grid marcher and later contour repairs can improve speed. This is not a complete source-based textured Doom port, and it has not established the requested 30 FPS target.

## Architecture and scope

[tools/source_bsp.py](../tools/source_bsp.py) preserves original split vertices, partition planes, child order, subsector ownership and directed near/far sector IDs. Empty same-sector segments are removed; masked middle segments remain represented. Runtime traverses front to back, transforms each used endpoint once per view, and tracks one vertical opening and original sector owner for each of 20 columns. Segments belonging to no open column are skipped. A page is published only when all 20 columns close; an incomplete source pass falls back to the existing renderer.

The output is 160×112 pixels, represented by 20 eight-pixel columns and 28 four-pixel bands. It uses the resident dithered tile alphabet. Wall orientation, floor distance and ceiling/lower/upper faces supply depth cues. This is deliberately a geometry diagnostic rather than textured gameplay. Two-sided masked middle textures are currently ignored in this structural view; their transparency is not implemented.

The camera basis uses signed Q256 sine/cosine data. Source perpendicular depth is not cosine-corrected again. The final band projection uses 64 rows of 14 exact depth thresholds: 1,792 bytes cover relative plane heights −32..31 and depths 1..32767. Heights outside the table retain exact signed arithmetic. The thresholds preserve signed rounding, including negative half ties.

Two original Doom rules are important beyond physical closed-sector geometry:

- When both adjoining ceiling flats are `F_SKY1`, the far ceiling replaces the near ceiling for this boundary’s upper clip. This prevents fake outdoor soffits and permits a higher adjoining sky volume.
- An upper face exists only when the directed near sidedef has an upper texture. Missing upper textures do not create a synthetic opaque face or advance the clip to the far ceiling. Later ceiling rendering fills the exposed area.

These rules use authored sector/sidedef data, with no room IDs or location-specific corrections.

## Cartridge allocation

Hangar source data occupy physical ROM bank 462: 15,296 bytes plus 1,088 unused bytes. Records are vertices 4B, BSP nodes 28B with original child bounds, leaves 4B, and directed segments 8B. Segment flag 4 records upper-texture presence without enlarging the record. The compiler analyzes all nine maps but generates only the allocated Hangar bank.

The existing E1M5 collision-only pack132 moved to physical bank 463 to make a lower code bank available. Its 16,384-byte payload and live nine-bit pointers are checked independently. Existing six upper collision pages and PCM bank 449 remain unchanged. All 11,020 existing resolved surface payloads and metadata are checked across all nine maps; relocated linker directory addresses do not excuse changed surface content.

## Independent validation

[tests/test_source_bsp.py](../tests/test_source_bsp.py) checks 24,405 source records and 32,963 original/native BSP point walks across all nine maps, directed sidedef flags, malformed data rejection, generated literals, linked ROM banks and preserved surface data. Original-WAD coordinates and Doom’s original side selector define the expected result.

[tests/test_source_bsp_render.py](../tests/test_source_bsp_render.py) traces original finite linedefs and analytic horizontal planes independently of production BSP traversal, grid cells, endpoint transforms and projection tables. Seven fixed Hangar views cover the entrance, both ends of the stairs, toxic walkway, closed/open door and computer room. Samples within 2.25 native pixels of a geometric transition, and exact endpoint-tie rays, remain excluded. Identical physical patterns for inks 2/3 are explicitly ambiguous.

The refined reference’s 3,416 strict surface cores were cross-checked against **actual original PC Doom rasterization** at the same world position, angle and eye height: all semantic samples agree. The PC capture retains original textures, hides actors and weapon, and matches the open-door fixture’s live ceiling. The analytic reference is labeled as analytic in comparison images; it is not presented as an actual game screenshot. Capture provenance, images, raw pixels and surface labels are in `build/source-bsp/pc-reference/`.

The old physical-sector reference and its historical v45/v48 reports remain unchanged. It had missed original Doom’s shared-sky and missing-upper rules. The corrected, PC-validated reference uses the following separate results:

| Artifact | Strict cores | Ink errors | Structural errors | Terminal-depth errors |
| --- | ---: | ---: | ---: | ---: |
| v45 baseline |3416|150|88|12|
| v48 intermediate |3416|72|72|0|
| Final v49 |3416|0|0|0|

These are sampled geometry/ink checks, **not a percentage of RGB pixels matching original Doom**. Original PC textures naturally differ from a dithered diagnostic view. v48 was an intermediate experiment and was not promoted as the final solution.

Against that same PC-validated reference, exact-ink agreement improves from 95.609% to 100% and structural agreement from 97.424% to 100%. All 129 eligible terminal-depth rays pass. All 3,920 canvas bands match the physically published LCD ink patterns. These are bounded seven-view results, not a claim that every frame of the level has been checked.

The exact projection threshold table is independently inferred from 2,097,088 rational projection results, including 45 negative half-tie cases: no band mismatches. Compiler/header/data contracts and the full rendered ROM still require separate native checks.

A controlled 18-case mission-start matrix covers normal and geometry views for all nine maps. The 17 views outside the intended Hangar geometry change must preserve the complete 144-line LCD and terminal depths. These fixtures hide actors and are static scenery checks; they do not claim movement, AI, audio or full-level coverage.

The inspected final ROM is `build/doom-source-bsp-v49.gbc`, SHA256 `82506d364f04d3fd7716ebf3bef1398ff87de151d3512bdfed82bfcca1538afd`. Its six linked/compiler tests pass; all 17 expected-preserved mission-start cases remain pixel/depth identical to v45. Final reports are `build/source-bsp/oracle-v49/report.json`, `linked-v49-proof.json` and `mission-start-v49/report.json`.

## Performance

**30 FPS is not reached.** On the GBC CPU clock, final basic-room turns produce 7.57–8.16 distinct LCD frames/sec and 8.89–10.75 world-page publications/sec. The same v45 routes produced 3.85–4.18 distinct frames/sec. Each route lasts 900 LCD refreshes, with sound enabled and input-queue diagnostics. No queue overflow or input-fault exit occurred; worst pending queue lengths remain 7–27 commands, so input delay is still material.

| Matched turning trial | v45 distinct FPS | v49 distinct FPS |
| --- | ---: | ---: |
|Entrance / right|2.99|4.98|
|Entrance / left|2.82|5.14|
|Armor landing / right|4.81|2.65|
|Armor landing / left|5.14|2.65|
|Exit passage / right|2.65|4.65|
|Computer room / right|2.99|2.82|

These are complete-frame routes, not renderer-only estimates. The source renderer always uses 20 eight-pixel columns; legacy geometry turns can widen to 16 pixels. The armor landing and computer room therefore remain regressions against the older adaptive renderer. This candidate is an experimental geometry path, not a promotion of a solved performance architecture. One armor-landing walking draw also takes the conservative legacy fallback and holds the image for 108 refreshes.

The controlled fixed-pose CPU comparison against the intermediate v48 reduces drawing work by 30–39%: entrance 1,546,552→944,140 cycles, computer 3,356,218→2,347,100, basic69 666,346→468,083, basic0 670,222→472,319. The basic draw alone still limits rendering to about 17.8 FPS at 8.389 MHz, before simulation/scheduling. Remaining basic costs include roughly 86k cycles of paint bookkeeping, 78–80k of integer division, 67k of plane-band queries and 43k of tile packing per draw.

Reports: [`basic-v49.json`](../build/source-bsp/basic-v49.json), [`performance-before-after-v49.json`](../build/source-bsp/performance-before-after-v49.json), [`performance-v49.json`](../build/source-bsp/performance-v49.json), [`v49-profile-summary.json`](../build/source-bsp/v49-profile-summary.json). Native two-/three-voice PCM stress completed without changing protected renderer memory; deepest observed SP was CF77, 172 bytes above the protected range. This establishes bounded memory safety evidence, not a subjective audio-quality verdict.

The public native play session booted this exact ROM, entered geometry mode with B+Start, walked forward/back and turned right. Its retained review verifies delivered inputs and genuine sampled frames over 666 refreshes; command response was visibly delayed. The recording is retained as `needs-review` in `build/source-bsp/public-v49`, with receipt [`public-play-v49.json`](../build/source-bsp/public-play-v49.json). Only this temporary native session was closed.

The existing browser preview remains on its older paused ROM: status still reports `closureState: unresolved` and `Browser recording close acknowledgement is UNKNOWN.` The debugging skill says to preserve paused games/recordings and to “resolve unknown outcomes first”; no reload, recovery, browser replacement or physical flash was attempted.

## Reproduce

Use the plugin’s PyBoy Python environment for native checks. The original IWAD is supplied locally rather than committed.

```sh
python tests/test_source_bsp.py --wad /path/to/doom1.wad \
  --rom build/doom-source-bsp-v49.gbc --baseline build/doom-floor-depth-v45.gbc \
  --report build/source-bsp/linked-v49-proof.json -v
python tests/test_source_bsp_render.py --wad /path/to/doom1.wad \
  --rom build/doom-source-bsp-v49.gbc --source-canvas --strict \
  --out build/source-bsp/oracle-v49
python build/source-bsp/mission_start_matrix.py --wad /path/to/doom1.wad \
  --rom build/doom-source-bsp-v49.gbc --out build/source-bsp/mission-start-v49 \
  --baseline build/source-bsp/mission-start-v45
```

Final comparison sheets and input hashes are under `build/source-bsp/comparison-v49/`. The before/after/actual-PC sheet is [`geometry-before-after-original-pc.png`](../build/source-bsp/comparison-v49/geometry-before-after-original-pc.png); the four-column sheet also includes the explicitly labeled [original-WAD analytic reference](../build/source-bsp/comparison-v49/geometry-before-after-all-references.png). Each of the seven fixtures also has its own comparison image.
