# Exact Q256 multiply: a measured renderer improvement

The source engine calls a generic sixteen-round signed16 × signed16 multiply even when its second operand is a Q256 sine/cosine value. This experiment preserves the complete signed16 input domain and accelerates the bounded cases. No production files were edited.

The candidate derives from frozen v52 source SHA256 `3b67d699e73cd7784ee6c3769e0800fd80988f4d46e097797b113784f31fc549`. The original math include is frozen as [`edge_q256_base.inc`](edge_q256_base.inc), SHA256 `49efa3c389a93bef5faf832156ed0c4075d4c02c99a4ccc5e25c3fc871523ec8`, so later shared-header edits cannot silently change the proof. [`edge_q256.py`](edge_q256.py) creates the source-local candidate and full replacement include [`edge_q256.inc`](edge_q256.inc).

After the original exact sign/magnitude conversion, magnitude0 returns zero; magnitude256 shifts the input by one byte; magnitudes1..255 use eight unsigned24-bit rotate/add rounds. Larger factors retain the original sixteen-round unsigned32-bit loop. The original signed32 correction and first-operand0/+1/−1 specialization remain. This changes arithmetic cost, not projection, clipping, geometry, depth format, actor behavior, or map tables.

For the eight-round loop, let v be the normalized value magnitude, f the8-bit factor and T the combined HL:C register value. After i rounds its invariant is `T=floor(f/2^i)+v*(f mod 2^i)*2^(8−i)`. Each conditional addition followed by rotation preserves it; at i=8 the register value is exactly v·f. Copying H/L/C into the returned E/B/C with D=0 restores the32-bit magnitude before the original sign correction. There is no reciprocal or rounding approximation.

## Native proof and kernel timing

[`edge_q256_proof.py`](edge_q256_proof.py) compiles both original and candidate backends plus both first-operand dispatchers into one native SM83 probe ROM. Independent direct host multiplication supplies the expected signed32 result. All513 factors from−256 through256 are tested at11 signed16 value boundaries, including−32768, plus5000 bounded random cases and5030 full16 boundary/random cases. This is15,673 cases and62,692 native returns. It passes exact results, return SP, source-state preservation, scratch canaries outside the intentionally used AFEF sign byte, and unchanged ROM bank window. [Receipt](../../../build/optimization-lab/round3/edge-q256/proof/report.json), [probe C](../../../build/optimization-lab/round3/edge-q256/proof/probe.c), [compile log](../../../build/optimization-lab/round3/edge-q256/proof/compile.log).

| Backend input group | Original mean cycles | Candidate mean cycles | Interpretation |
|---|---:|---:|---|
| Magnitude1..255, first value outside0/±1 | 1404.21 | 816.21 | 588 cycles saved per call |
| Factor0, first value outside0/±1 | 1334.67 | 164.80 | Short zero result |
| Factor±256, first value outside0/±1 | 1374.40 | 274.40 | 1100 cycles saved per call |
| Magnitude>256, first value outside0/±1 | 1446.40 | 1486.51 | Guard costs40–48 cycles |
| Existing first-value0/±1 dispatcher | 106.67 | 106.67 | Unchanged |

The probe disables LCD/timer/PCM interrupts. These are kernel intervals only and exclude callers, banking, render setup, publication, simulation and user-visible frame rate. Coverage is dense over the intended bounded factors, not exhaustive over all2^32 input pairs.

## Actual call distribution

[`edge_q256_trace.py`](edge_q256_trace.py) observes the unmodified authenticated v52 ROM in the established nine sound-enabled, actor-free native views. Only backend calls that survive the existing first-operand0/±1 specialization appear. [Trace](../../../build/optimization-lab/round3/edge-q256/trace.json).

| View | Backend calls | Factor0 | Factor±256 | Magnitude1..255 | Full16 fallback |
|---|---:|---:|---:|---:|---:|
| Entrance | 36 | 16 | 16 | 0 | 4 |
| Computer | 73 | 0 | 0 | 45 | 28 |
| Basic69 | 11 | 0 | 4 | 5 | 2 |
| Basic0 | 14 | 0 | 0 | 12 | 2 |
| Stairs bottom | 282 | 129 | 129 | 5 | 19 |
| Stairs top | 220 | 96 | 96 | 9 | 19 |
| Toxic walkway | 259 | 0 | 1 | 191 | 67 |
| Door closed | 24 | 10 | 10 | 0 | 4 |
| Door open | 430 | 178 | 178 | 5 | 69 |

This indicates more opportunity in long axis-aligned views than the simple target rooms; it is not a full-renderer speed prediction. The first trace-harness attempt used unsupported PyBoy DE/BC properties; callbacks failed and the empty counts were rejected. The corrected harness reads separate D/E and B/C bytes and requires nonempty traces. [Correction record](../../../build/optimization-lab/round3/edge-q256/trace-harness-correction.txt).

## Capacity and compaction attempts

| Attempt | Result | Evidence |
|---|---|---|
| Q256 alone, frozen v52 | Compiles to10762 bytes; authenticated original source extent is10703. Rejected diagnostic relink:59-byte excess, no adjacent code overwritten. | [Candidate metadata](../../../build/optimization-lab/round3/edge-q256/candidate.json), [capacity failure](../../../build/optimization-lab/round3/edge-q256/linked/capacity-failure.json) |
| Axis-normal lookup tables alone | Replaces four-value ternaries with two exact signed8 tables. Fits10697 bytes, saving6. All nine canvas/depth/LCD arrays equal v52. Full-draw differences are only0.001–0.026% in this sample; no meaningful speed claim. | [`edge_q256_compact.py`](edge_q256_compact.py), [identity](../../../build/optimization-lab/round3/edge-axis-tables/linked/identity.json), [comparison](../../../build/optimization-lab/round3/edge-axis-tables/comparison.json) |
| Q256 + axis tables + root's separately validated front-plane cull reorder | Compiles to10729 bytes; still26 bytes too large for the strict source slot. Rejected diagnostic relink. This is a combined candidate and must not be attributed to Q256 alone. | [Metadata](../../../build/optimization-lab/round3/edge-q256-compact/candidate.json), [capacity failure](../../../build/optimization-lab/round3/edge-q256-compact/linked/capacity-failure.json) |

## Official full renderer

Root safely allocated the uncombined candidate in official experimental [v55](../../../build/doom-q256-experiment-v55.gbc), SHA256 `5b7847791ed6ebf2a2ddc09dd9af850a8ad3058fae73989e02676bd2af776a2a`. The production source was restored to v52 after the build. [Official receipt](../../../build/optimization-lab/round3/q256-official/official-build.json).

Each following cost is the median of five sound-enabled, actor-free native source draws. The interval is `draw_performance` entry through `finish_frame` entry; publication and simulation are excluded. All nine canvas/depth/full-LCD arrays remain byte-identical to v52. [Raw draws](../../../build/optimization-lab/round3/edge-q256/official-measure/report.json), [matched comparison](../../../build/optimization-lab/round3/edge-q256/official-comparison.json).

| View | v52 cycles | Pure Q256 cycles | Reduction |
|---|---:|---:|---:|
| Entrance | 639352 | 602316 | 5.79% |
| Computer | 1589832 | 1563660 | 1.65% |
| Basic69 | 306168 | 298560 | 2.48% |
| Basic0 | 311444 | 304016 | 2.39% |
| Stairs bottom | 3992012 | 3688092 | 7.61% |
| Stairs top | 2231392 | 2001372 | 10.31% |
| Toxic walkway | 1971924 | 1858684 | 5.74% |
| Door closed | 594744 | 571760 | 3.86% |
| Door open | 4498724 | 4088208 | 9.13% |

Actual native900-refresh turn trials retain physical input, simulation, sound, presentation and queue accounting. Distinct LCD FPS improves 11.879→12.410, 11.879→12.344, 11.149→11.481 and stays10.087 in the four basic routes. Corresponding world-page FPS is16.724/16.724/13.339/13.870. All trials remain in play with no command overflow; the maximum queued commands is5/5/19/20. World publication holds improve9→8, stay8, and improve35→32/35→34 refreshes. Identical-image holds are separately retained in the report; a repeated image is not necessarily an unpublished frame. [Actual input report](../../../build/optimization-lab/round3/edge-q256/basic.json), [matched comparison](../../../build/optimization-lab/round3/edge-q256/basic-comparison.json).

The strict independent original-linedef oracle passes all seven fixtures:3416 strict cores,129 checked depth samples and3920 canvas/publication checks. All636 native portal-midpoint/cardinal probes preserve v52 source/fallback outcomes, published canvas hashes and strict analytic core results:632 source, four fallback. Pre-existing analytic disagreements remain unchanged. The sweep does not retain full depth/LCD arrays for every boundary; those arrays are compared in the nine fixed captures. [Strict oracle](../../../build/optimization-lab/round3/edge-q256/oracle/report.json), [boundary comparison](../../../build/optimization-lab/round3/edge-q256/boundary-comparison.json), [full boundary report](../../../build/optimization-lab/round3/edge-q256/boundaries.json).

The authenticated three-voice sampled-audio stress test completes21/21 source draws across seven fixed/turn/boundary cases. All2825 sampled IRQ stack sites see active audio, minimum sampled SP is0xCF7A, and protected-memory canaries remain unchanged. A first profiler invocation rejected a stale, unrelated `source_bsp-q256` listing before running any timing; the accepted run uses the actual full-candidate listing and authenticates every private hook prefix against the official ROM. [PCM/stack receipt](../../../build/optimization-lab/round3/edge-q256/pcm.json).

Retain this exact arithmetic candidate for combination: it improves measured native rendering without removing detail or changing the captured geometry. Its best basic-room result remains12.410 distinct visible FPS, so it does not meet the30-FPS target. Promotion and combined-candidate decisions remain root-owned.
