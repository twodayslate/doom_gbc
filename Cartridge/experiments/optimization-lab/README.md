# Source renderer optimization laboratory

Requested 2026-12-05; completed 2026-12-06. All twelve proposed categories have tested attempts below. Some reached full native renderer trials; others stopped at failed correctness, capacity or kernel-cost tests. Detailed logs retain each alternative and its outcome.

The combined candidate is **[v50](../../build/doom-source-tables-v50.gbc)**, SHA256 `d6f01a97d5e90868b619b0d4f40ebaabb6b89f35cf5e54471e5346ed5d4fc286`. **30 FPS remains unmet.** Sound-enabled basic-room turns improved from **7.6–8.2 to 8.6–9.4 distinct visible FPS**. Nine fixed views use **10.9–21.6% fewer drawing cycles**, with identical canvas, depth and LCD output. [Machine-readable final results](../../build/optimization-lab/final-results.json).

This is the **Hangar geometry-only diagnostic**, entered with **B+Start** at the title screen (X+Enter in the browser). It omits actors, the weapon and material textures. All nine normal missions remain in the cartridge and retain their previous renderer. These results do not establish full-game or all-map performance.

The next round continues with exact depth trees, native ray/opaque drawing, certified camera-region programs and generic portal-boundary ownership. [Round-two experiment ledger](round2/README.md). The tables below remain the historical v50 results.

## Every proposed category

Cycle savings mean fewer cycles. Speed, host work counts and storage estimates are labeled separately in the detailed reports.

| ID | Experiment and alternatives tested | Result and decision | Attempt log |
|---|---|---|---|
| V1 | Exact subtree masks; ROM lookup, SRAM staging, adaptive staging after 32/64 nodes | 1,004B exact metadata. Computer fixture saves up to 21.6%, but short rooms regress; adaptive variants reduce rather than eliminate regressions. Leave disabled. | [Visibility](visibility-results.md) |
| V2 | Whole-camera-region PVS, combined masks, row compression, fixed ordered lists | 21,804B PVS preserves tested output but adds simple-room overhead. RLE grows data. Center-derived ordering fails five valid cameras after 49 replays. Reject fixed lists; no full Dread beam compiler claimed. | [Visibility](visibility-results.md) |
| G1 | Compact hot BSP nodes | Disk nodes 28→12B save 3,776B; 0.74–3% drawing-cycle saving. Original side ties and child order preserved. **Kept.** | [Geometry](geometry-results.md) |
| G2 | Behind-camera and full-frustum bounding-box culling | Computer saves 16.5%; basics regress 6–15%. Inline capacity failure followed by successful external-helper trial. Leave disabled. | [Geometry](geometry-results.md) |
| G3 | Compiled wall normals/planes; separate descriptors, compact fusion, normal dictionary | Separate-bank overhead loses in small scenes. Fused dictionary saves 3.3–15.4% across nine views; fits 15,020B in one bank. **Fused version kept.** | [Geometry](geometry-results.md) |
| G4 | Axis-specialized arithmetic; C and compact assembly variants | 7,340 native multiply cases pass. Exact 0/±1 path saves 0.94–9.08% per fixture; inline C exceeds bank slot. **Compact version kept.** | [Geometry](geometry-results.md) |
| T1 | Eager/lazy shared-coordinate transforms; camera-only subtraction | Lazy kernel saves 31.1% pooled transform work but loses in several sparse scenes and needs 2,448B unallocated RAM. Eager setup loses heavily; camera-only renderer is slower. Not promoted. | [Geometry](geometry-results.md) |
| T2 | Quarter-wave/octant transforms; vertex/normal bases; dense and quantized reciprocals | Four full transform variants: −1.0% to +4.3% pooled speed, with the largest result limited to four phases. Normal-basis kernel wins diagonals. Dense reciprocals exceed space; approximate division changes depths. No table promoted. | [Geometry](geometry-results.md), [Drawing](drawing-results.md) |
| P1 | Q16 wall-edge stepping; native additions versus division | 224 paired host views: 313 differing query pairs and 193 final bands changed. Addition loop establishes local opportunity, not a correct complete renderer. Reject current interpolation. | [Drawing](drawing-results.md) |
| D1 | Counted fill; generated fall-through stores | Counted fill saves 0–0.5%; generated fill saves 0.28–1.56%, exact nine-view output. **Generated version kept.** | [Drawing](drawing-results.md) |
| D2 | Zero-copy tile packing; direct packed floor writes; literal assembly-pack audit | Removing 560B staging copy saves 16.1–17.1k cycles/draw. Direct C writes lose on 315/476 broad spans even when avoided packing is credited. **Zero-copy kept; direct C writes rejected.** | [Drawing](drawing-results.md) |
| D3 | Precomputed live-relative-height floor shade rows | 2,048B table, 544 native cases exact; median floor kernel 6,660→1,388 cycles. Old-slot capacity failure followed by successful official build. **Kept.** | [Drawing](drawing-results.md) |
| I1 | Combine winners; official build; geometry/compiler proofs; timing, input play and PCM stress | Completed on v50. Checks below pass within their scope. Input delay and a walking fallback remain; 30 FPS fails. | [Final evidence](../../build/optimization-lab/final-results.json) |

These twelve categories cover the proposed list and associated alternatives, rather than every future design mentioned while testing. An exact native reciprocal reformulation, a complete Dread camera-region compiler and an assembly direct-output renderer remain unimplemented alternatives.

## Combined measurements

Fixed-pose sound-enabled timing runs from **`draw_performance` entry to `finish_frame` entry**, excluding the `finish_frame` body and subsequent publication. Interrupts inside the measured interval are included. These are native CPU cycles, not complete gameplay FPS or host throughput. Each candidate fixture has five completed draws and zero fallback.

| Fixed view | v49 cycles | v50 cycles | Reduction |
|---|---:|---:|---:|
| Entrance | 944,208 | 834,180 | 11.7% |
| Computer | 2,347,460 | 2,000,836 | 14.8% |
| Basic room 69 | 468,304 | 415,524 | 11.3% |
| Basic room 0 | 472,540 | 420,912 | 10.9% |
| Stairs bottom | 5,245,936 | 4,423,628 | 15.7% |
| Stairs top | 3,101,072 | 2,429,800 | 21.6% |
| Toxic walkway | 2,901,352 | 2,322,656 | 19.9% |
| Door closed | 921,860 | 817,152 | 11.4% |
| Door open | 5,848,028 | 4,953,964 | 15.3% |

Actual sound-enabled turns count distinct LCD images over 900 refreshes per route. World-page publications are separate because publishing an unchanged picture does not make motion smoother.

| Actual route | v49 visible FPS | v50 visible FPS | v50 world publications/sec |
|---|---:|---:|---:|
| Room 69 right | 8.10 | 9.42 | 12.54 |
| Room 69 left | 7.83 | 9.36 | 12.61 |
| Room 0 right | 8.16 | 9.09 | 10.29 |
| Room 0 left | 7.57 | 8.56 | 10.75 |

All four routes remain in play with zero input-queue overflow. Queue high-water marks 6/6/23/22 and a 39-refresh longest world hold show delays remain. Raw [v49](../../build/source-bsp/basic-v49.json) and [v50](../../build/optimization-lab/basic-v50.json) traces retain readiness and input diagnostics.

The separate [ten-trial run](../../build/optimization-lab/performance-v50.json) measures entrance turns 6.14/6.30 FPS, computer turn 3.48 FPS and armor-landing turns 3.32 FPS. Backing off the landing remains **0.83 FPS**, with one source draw, one conservative fallback and a 98-refresh longest hold. The basic-room gain must not conceal this failure. The older adaptive renderer remains faster in some complex views.

## Final validation

- [Official build](../../build/optimization-lab/official-build-v50.json) and [native play/review](../../build/optimization-lab/public-play-v50.json) bind the exact v50 ROM. Inspection passes logo/header/checksum checks: 8MiB GBC-only, MBC5, 32KiB SRAM. The owned emulator was stopped and closed. The 54 retained samples have a maximum 15-refresh gap; the returned contact sheet is a subset, not an all-frame visual audit.
- [Native geometry oracle](../../build/optimization-lab/oracle-v50/report.json): seven fixtures, 3,416 strict geometry/ink checks, 129 eligible depths and 3,920 canvas-band publication checks; zero failures. Exclusions include 2.25-pixel transition neighborhoods, endpoint ties and ambiguous physical ink patterns. This is not a whole-frame PC pixel score or a full-level audit.
- [Compiler proof](../../build/optimization-lab/compiler-v50.json): seven tests cover original-WAD nodes, split segments, normals, planes and linked bytes. E1M8 exceeds the compact signed24 plane range and is explicitly rejected by that format; its unchanged normal renderer remains supported.
- [Linked preservation](../../build/optimization-lab/linked-v50.json): six tests, 24,405 original records, 32,963 independent point walks and 11,020 preserved surface payloads. [Mission starts](../../build/optimization-lab/mission-start-v50/report.json): 17 unaffected starts remain pixel/depth identical to v45; Hangar geometry is the intended change.
- [Final comparison](../../build/optimization-lab/final-results.json): nine canvas/depth/full-LCD arrays match v49 exactly. Geometry bank462 contains 15,020B, 276B less than v49. The dictionary has 143 normals; dynamic heights remain live.
- [PCM stress](../../build/optimization-lab/pcm-v50.json): six scenes × four draws, three simultaneous sound voices, every source draw succeeds, no protected-memory changes. Deepest sampled interrupt SP `CF79` is 174 bytes above protected end `CECB`. Bounded stack evidence does not establish exhaustive safety or perceptual audio fidelity.
- [Source freeze](../../build/optimization-lab/final-prebuild.json): all 693 native/assets/compiler/test files match prebuild hashes, with no unexpected source files. Tree identifier `7fb9d976a45bd67a0b74852fb4bba1854bc6b040810322ba90fbf6c371bdb3e2`. [Aggregation script](finalize_report.py) checks snapshots, ROM identity, input outcomes, proofs and source hashes before writing final results.

## Reproduction and retained failures

Baseline [v49](../../build/doom-source-bsp-v49.gbc), SHA256 `82506d364f04d3fd7716ebf3bef1398ff87de151d3512bdfed82bfcca1538afd`: [source report](../source-bsp.md). Frozen v49 source/header and byte-identical baseline relinking preserve isolated reproduction after production advances to schema2. The [composition script](compose_final.py) records the merge; the normal project tool performs the official build.

Use the plugin PyBoy environment for `measure_variant.py`, the native probes and `finalize_report.py`. Sources, diagnostic ROMs, compile/link logs, raw `.npz` snapshots and machine results are retained under `build/optimization-lab/`. Diagnostic relinks are distinguished from official builds. The initial relinker pattern found zero banked calls and failed its assertion safely; the corrected authenticated pattern passed byte-identical baseline relinking.

Detailed logs retain the wrong fixture camera offset, negative-normal compiler reload issue, inline capacity failures, SDCC optimizer failure, generic-C divider timeout and duplicate-hook-removal error. Corrected accepted tests were rerun; harness faults and rejected experiments are not counted as cartridge fixes.

The browser remains on its older paused ROM because its recording-close acknowledgement is unresolved. The ModRetro debugging skill requires “Preserve user play (including paused games), ongoing recordings, and unresolved saves or commands”; native validation preserved that session. No physical cartridge was flashed.
