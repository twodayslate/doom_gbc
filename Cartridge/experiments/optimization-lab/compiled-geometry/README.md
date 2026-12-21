# Compiled geometry and spatial-culling experiments

All full variants use the frozen v49 source and the same nine fixed camera fixtures, with sound enabled and actors hidden. The native release compiler uses `--std-sdcc11 --max-allocs-per-node50000`. Each successful full variant compares every source-canvas band, terminal depth, and actual LCD pixel to v49. Measurements count emulated CPU cycles within the complete source draw. They do not establish gameplay FPS.

Timing boundary for full native drawing trials: `draw_performance` entry to `finish_frame` entry. The `finish_frame` body and subsequent publication are excluded; actual LCD FPS is measured separately in the [final report](../README.md). Interrupts occurring inside that interval are included.

| Variant | Draw-cycle saving across9 scenes | Exact canvas/depth/LCD | Decision |
|---|---:|---|---|
| source-axis-multiply | 0.94% to 9.08% | All9 pass | Merge primitive0/±1 specialization |
| compact-nodes | 0.74% to 3.00% | All9 pass | Merge compact nodes |
| source-compiled | -0.32% to 11.73% | All9 pass | Superseded by fused dictionary |
| compiled-fast-compact | 3.00% to 14.59% | All9 pass | Superseded by fused dictionary |
| fused-dictionary | 3.27% to 15.43% | All9 pass | Merge; one-bank data and all9 improvements |
| bbox-behind | -7.06% to 16.47% | All9 pass | Reject globally; basics regress6–7% |
| bbox-frustum-external | -15.44% to 16.58% | All9 pass | Reject globally; basics regress12–15% |

A positive saving means fewer native cycles. Negative values are regressions. Per-scene cycles, hashes, code sizes and payload changes are retained in each variant directory under `build/optimization-lab/`. `build/optimization-lab/compiled-geometry/experiment-index.json` collects the exact records.

The fused winner stores12B disk nodes,12B segment records and143 primitive normal pairs in15020B of the original physical bank462. It removes3776B of unused node boxes and adds3500B of compiled wall metadata:732×4B plus143×4B. Its source module is6472B versus6766B. The runtime workspace node remains28B; segment growth shifts the native depth offset explicitly toA4C2. Dictionary normals come from the actual split endpoints; signed24 plane values range−816384..868720. Dynamic doors and sector heights remain live runtime data.

## Kernel evidence

`probe.py` exercises11,398 actual segment/camera/yaw inputs, with transformed endpoints staged before the measured kernel. All5 arithmetic variants match exactly and preserve caller SP, ROM bank and scratch canaries. Mean cycles: baseline15740; axis9379; compiled normals/plane12018; compiled plus axis5765; cached-basis-hit5657. This is an isolated kernel result, not a full-frame gain. Actual upper-bank widening8→16B copy overhead was224cycles. `prove_fast_multiply.py` separately verifies7340 native0/±1/general signed16 multiplication cases and ABI state.

## Failed or non-winning attempts

- Inline C axis and inline C compiled-axis variants passed the arithmetic proof but exceeded the isolated-module bank boundary; failure logs and source are retained. They were replaced with the compact primitive multiply helper.
- The first full-frustum implementation also exceeded the boundary. Moving its helper into an authenticated unused ROM tail enabled a complete nine-scene test; most scenes became slower.
- The initial arithmetic fixture used the wrong Game.x offset; its failure was retained, the fixture was corrected, and all cases were rerun. An initial negative-normal compiled-axis implementation exposed a compiler reload problem; explicit source loads/branches fixed it before the accepted proof.
- Full bbox/frustum culling saves about16.5% in the computer-room fixture but adds more overhead than it removes in the two basic rooms and most other fixtures. It is not enabled.

## Reproduction and scope

Use the scripts in this directory and `experiments/optimization-lab/native_variant.py`; generated diagnostic ROMs are module relinks against v49, not official builds. The baseline source is `experiments/optimization-lab/source-v49.c`; the frozen data is `build/source-bsp/hangar-v49.bin`. The linker now also freezes the v49 header. Final source/data integration requires an official build and independent safety checks.

Shared-coordinate and large transform-table experiments are documented separately in `build/optimization-lab/transform_tables/README.md` and `summary.json`; their kernel gains did not translate into a sufficiently broad full-draw win.

The production opt-in compiler is `tools/source_bsp_optimized.py`. Its independent test expands preserved segment and node fields back to schema1 and verifies original-WAD geometry, split-endpoint plane equations, normal ranges, signed24 limits, dictionary bounds, writer allocation and linked bytes. E1M8 exceeds the signed24 plane range and is rejected by this compact format; its unchanged schema1 data remains supported.
