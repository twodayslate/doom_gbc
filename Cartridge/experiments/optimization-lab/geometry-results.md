# Geometry optimization experiment results

## Baseline and measurement

Timing boundary for full native drawing trials: `draw_performance` entry to `finish_frame` entry. The `finish_frame` body and subsequent publication are excluded; actual LCD FPS is measured separately in the [final report](README.md). Interrupts occurring inside that interval are included.

Official v49 ROM: `82506d364f04d3fd7716ebf3bef1398ff87de151d3512bdfed82bfcca1538afd`. Frozen runtime: `source-v49.c` (`318667f453142b33b7fff0c3124bd9dc3ab9b8ec74d7fc4cba84220d81c99523`). Native release compilation uses `--std-sdcc11 --max-allocs-per-node50000`; no speed-only compiler flag is introduced.

Full native experiments measure the complete source draw at nine fixed original-map camera poses, sound enabled and actors hidden. Every accepted result compares all source-canvas bands, terminal depths and actual LCD pixels. These are target CPU-cycle measurements, not host timing or gameplay FPS. The isolated module linker authenticates the baseline external entry and bank bounds. These ROMs are diagnostic module relinks; the merged source needs an official build and interrupt/stack validation.

Positive percentages in the first table mean fewer draw cycles. Transform-table reports below use speed change `(before/after−1)`, explicitly labeled.

## Full native compiled-geometry variants

| Variant | Entrance | Computer | Basic69 | Basic0 | Stairs bottom | Stairs top | Toxic walkway | Door closed | Door open |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| source-axis-multiply | +3.46% | +3.76% | +1.98% | +1.91% | +9.08% | +8.50% | +0.94% | +3.37% | +8.28% |
| compact-nodes | +0.74% | +3.00% | +1.61% | +1.40% | +0.74% | +0.75% | +0.83% | +0.81% | +1.37% |
| source-compiled | +1.79% | -0.32% | -0.17% | -0.31% | +1.74% | +5.44% | +11.73% | +1.60% | +1.61% |
| compiled-fast-compact | +6.02% | +6.45% | +3.42% | +3.00% | +11.50% | +14.59% | +13.51% | +5.86% | +11.30% |
| fused-dictionary | +6.41% | +6.75% | +3.65% | +3.27% | +12.42% | +15.43% | +13.45% | +6.19% | +12.36% |
| bbox-behind | -3.01% | +16.47% | -7.06% | -6.02% | -2.48% | -4.78% | -3.89% | -3.58% | +0.22% |
| bbox-frustum-external | -6.57% | +16.58% | -15.44% | -12.47% | -7.27% | -11.25% | -3.50% | -7.75% | -3.92% |

All63 successful variant/scene comparisons are exact for canvas, terminal depth and full LCD. Raw per-scene cycle counts and identity hashes are in `build/optimization-lab/compiled-geometry/experiment-index.json`; each variant also has `identity.json`, `measure/report.json`, individual `.npz` captures and `comparison.json`.

| Scene | v49 cycles | Fused dictionary cycles | Reduction |
|---|---:|---:|---:|
| entrance | 944,208 | 883,700 | 6.41% |
| computer | 2,347,460 | 2,189,028 | 6.75% |
| basic69 | 468,304 | 451,196 | 3.65% |
| basic0 | 472,540 | 457,088 | 3.27% |
| stairs-bottom | 5,245,936 | 4,594,284 | 12.42% |
| stairs-top | 3,101,072 | 2,622,588 | 15.43% |
| toxic-walkway | 2,901,352 | 2,511,192 | 13.45% |
| door-closed | 921,860 | 864,792 | 6.19% |
| door-open | 5,848,028 | 5,125,364 | 12.36% |

### Layout and decisions

- Primitive0/±1 signed16 multiply specialization: code6766→6825B, no extra data; retain. Independent7340 native multiplication/ABI cases pass.
- Compact nodes: disk nodes28→12B, data15296→11520B, code6766→6762B. Preserve original child order and the existing28B runtime node workspace; retain.
- Separate compiled normal/plane descriptors:5856B in another upper bank, code6567B. The extra copy causes small regressions in basic/computer fixtures; superseded by fusion.
- Separate compiled descriptors plus primitive multiply and compact nodes:6401B code, data11520B+5856B. Broad improvement but two bank payloads; superseded by fusion.
- Fused dictionary:6472B code and15020B total geometry in original bank462. Each segment is12B: original8B plus normal ID and signed24 plane. Dictionary143×4B follows the732 segments. Removing unused node boxes saves3776B; metadata adds3500B. This is the chosen geometry-data winner.
- Behind-camera bbox culling: all9 exact, computer16.47% better, basic rooms6–7% worse. Reject global enable.
- Four-plane frustum bbox culling: external helper595B, source6568B; all9 exact. Computer16.58% better, basic rooms12–15% worse and most others3.5–11.3% worse. Reject global enable. Extra BANKED helper overhead is included; a hypothetical same-bank version is not claimed.

Fused record ABI: node disk12B while workspace remains28B; segment workspace grows8→12B; depth movesA4BE→A4C2 and its naked helper/static assert change together. Plane decoding sign-extendsA429..A42B. The expired node buffer stages non-axis normals. Four direct normal IDs are(-1,0),(0,1),(0,-1),(1,0). Normals use actual source split endpoints. Plane constants range−816384..868720 for Hangar, within signed24. Source linedef shade orientation and original live sector ownership remain unchanged. No initial door heights or dynamic solidity are compiled.

## Isolated arithmetic kernels

`compiled-geometry/probe.py` uses11,398 actual source-segment/camera/yaw inputs. Transformed endpoints are staged before timing, so this deliberately excludes endpoint transforms, full traversal and rasterization. Five variants preserve exact fields, caller SP, ROM bank and canaries.

| Kernel | Mean target cycles | Axial mean | Diagonal mean |
|---|---:|---:|---:|
| baseline | 15740.3 | 12271.3 | 25593.3 |
| axis | 9379.9 | 3570.2 | 25881.3 |
| compiled | 12018.5 | 11997.3 | 12078.5 |
| compiled_axis | 5765.4 | 3451.2 | 12338.5 |
| compiled_basis_hit | 5657.1 | 5645.0 | 5691.7 |

A real upper-bank8→16B record copy adds224cycles (932→1156). Kernel speedups were therefore followed by the full native variants above instead of being treated as frame-rate gains. The separate7340-case primitive multiply proof includes extreme signed operands and stack/bank/canary checks (`build/optimization-lab/fast-multiply-proof/report.json`).

## Shared coordinates and precomputed transform tables

Hangar has467 vertices but only150 unique X and122 unique Y coordinates. Independent proof covers358656 host transforms,78456 native all-vertex transforms and729 native sparse real-visit transforms.

| Variant | Pooled full-draw speed change | ROM table | Scope |
|---|---:|---:|---|
| camera-only-full | -1.01% | 0B | all Hangar yaws |
| axis-quarter-rom-full | +0.10% | 53,040B | all256 Hangar yaws |
| axis-octant-paired32-full | +1.91% | 71,808B | all256 Hangar yaws;33 paired first-octant products |
| basis-quarter-rom-fixture-full | +4.32% | 14,944B | fixture-selected phases; exact baseline fallback at other yaws |

| Transform variant: full-draw speed change | Entrance | Computer | Basic69 | Basic0 | Stairs bottom | Stairs top | Toxic walkway | Door closed | Door open |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| camera-only-full | -1.24% | -0.59% | -1.86% | -1.86% | -0.90% | -1.14% | -0.81% | -1.07% | -1.14% |
| axis-quarter-rom-full | -0.57% | -0.10% | -1.73% | -0.62% | -0.69% | -0.91% | +1.00% | -0.16% | +1.36% |
| axis-octant-paired32-full | +0.66% | +0.46% | -0.83% | -0.73% | +1.89% | +2.14% | +2.19% | +0.49% | +3.15% |
| basis-quarter-rom-fixture-full | +2.43% | +1.33% | +0.03% | +1.48% | +4.41% | +5.09% | +4.35% | +1.63% | +6.44% |

All36 transform variant/camera results have exact source canvas and actual LCD equality. Their native full ROM/helper/table identities, scope and per-scene cycles are recorded in `build/optimization-lab/transform_tables/summary.json`.

Camera subtraction alone loses. Eagerly sharing all coordinates has a large setup cost: real draws visit only2–84 distinct vertices (entrance8, computer10, basics2/3, stairs61/42, toxic28, closed door5, open door84). Lazy shared coordinate transforms reduce pooled transform-phase cost31.1%, but regress basic/door/walkway fixtures and require2448B of unallocated runtime RAM. Eager shared preparation loses82.5% pooled in the sparse replay.

Paired octant records retain1.91% pooled draw speed at71808B. Per-vertex basis ROM retains4.32% in a four-phase fixture, but all64 phase symmetry tables would cost239104B32-bit or179328B signed24 for Hangar; the14944B fixture is not a full-yaw allocation. Extra diagnostic BANKED-helper stack has no production PCM signoff, so none of these is promoted.

All9 maps together would need2646912B packed24 per-vertex bases before further deduplication. A shared cross-map/cross-axis879-coordinate dictionary reduces quarter-wave24-bit products to171405B or paired32-bit octant products to232056B, plus27572B vertex indices and2637B directory. These are storage estimates, not measured all9 performance.

## Failures retained

- **inline axis C**: 7429B module exceeds authenticated isolated-module6916B bound; no full runtime result. Evidence: `build/optimization-lab/axis-link.log`.
- **inline compiled-axis C**: 7328B module exceeds6916B bound; no full runtime result. Evidence: `build/optimization-lab/compiled-axis-link.log`.
- **inline full-frustum cull**: 7070B module exceeds6916B bound; external helper variant tested instead. Evidence: `build/optimization-lab/bbox-frustum-link.log`.
- **kernel attempt0**: Wrong fixture camera Game.x offset C17E; corrected to actual C182 before reported results. Evidence: `build/optimization-lab/compiled-geometry/attempt0-invalid-fixture.log`.
- **compiled-axis attempt0**: Compiler reload/ternary produced incorrect negative-normal branch; explicit loads/branches corrected before proof. Evidence: `build/optimization-lab/compiled-geometry/attempt1-compiled-axis-miscompile.log`.

The wrong fixture and miscompiled negative-normal attempts were corrected and all accepted cases rerun. They are not counted as passing experiments. Inline bank-capacity failures have no claimed full-render result; their successful replacement or external-helper result is listed separately.

## Production integration and independent proof

`tools/source_bsp_optimized.py` is the opt-in schema2 compiler/writer. The original `tools/source_bsp.py::compile_map` remains schema1 so all historical scripts, source-WAD tree walks and other mission data remain reproducible. Parent integration selects the optimized importer explicitly and merges the fused runtime with separately measured floor-row/generated-fill/zero-copy-pack work.

`tests/test_source_bsp_optimized.py` derives expected geometry directly from classic WAD vertices, nodes, leaves, segs, sidedefs and original linedefs. It independently expands the preserved compact node fields with original WAD boxes and compact segment prefixes to exact schema1, verifies primitive normals and P at both split endpoints, tests signed16/signed24/dictionary bounds and writer allocation/identity guards, and checks actual linked Hangar bytes. All7 tests pass with all9 maps plus the fused diagnostic ROM. Report: `build/optimization-lab/fused-dictionary/compiler-proof.json`.

Hangar compiled payload is15020B SHA`608dc96777faae016baae06eaf2f8d6f6e6edb6f07041ba47964109de2986b8f`. Other maps remain unallocated for schema2. E1M8 exceeds this format’s signed24 plane range and is explicitly rejected; its unchanged schema1 geometry still passes. Analysis of larger map payloads is not a claim that every map fits one bank.

Reproduce full draw variants with `native_variant.py` and `measure_variant.py`; the former now copies the frozen v49 header as well as the frozen source. The full results establish modest exact draw improvements. They do not establish30FPS gameplay or eliminate the need for subsequent official-build input, interrupt, stack and visual validation.
