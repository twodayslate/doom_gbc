# Exact physical edge DDA: correct in tested geometry, slower overall

This experiment replaces per-portal-column division with exact rational height-edge stepping. It proves that a division-free inner edge loop is possible on the native SM83 without the old Q16 drift. The current implementations are **rejected for performance promotion**: edge setup and carry work outweigh eliminated divisions across the tested map. A separate exact zero-step depth cache has useful frontal-view savings and is being assessed independently by root.

No production files were edited by this agent. All candidates derive from frozen v52[`source_bsp.c`](../../../build/optimization-lab/round2/retained-v52/source_bsp.c), source SHA256`3b67d699e73cd7784ee6c3769e0800fd80988f4d46e097797b113784f31fc549`, using the authenticated[`native_variant.py`](native_variant.py) diagnostic relinker. The baseline ROM is official v52 SHA256`a452ce42c4794df8799f059673def8a4a7d672172a2d0cd684fa4056f092a9ea`.

## Exact physical formulation

For a wall plane P>0, its Q256-camera denominator is affine in column: D(c)=D0+c·Dstep. Let delta=41−8·(live sector height−view floor). The physical vertical edge is:

`Y(c) = 56 + delta*D(c)/(192*P)`.

The first native band center,4b+2, at or below this edge is:

`b(c) = clamp(ceil((delta*D(c)+10368*P)/(768*P)),0,28)`.

Define K=768P. Store an exact signed48 residual N−bK, with constant increment delta·Dstep. Increasing edges subtract K only when crossing a band. Decreasing edges store the residual one boundary ahead and add K only on reverse crossings. The common per-column operation is a six-byte addition and sign check; no approximate reciprocal or per-column edge division is required.

This classification deliberately replaces the old sequence of integer depth truncation, pixel rounding and band rounding. **Byte equality with old edge pixels is not the fidelity gate.** Shared original vertices, horizontal endpoint/near clipping, source traversal, live heights, owner seeding and exact legacy depth division for terminal/shade use remain. The new arithmetic has zero accumulation error relative to the exact physical projection with the source Q256 camera. Its28-band raster and Q256 angle resolution remain separate limitations.

[`edge_math.py`](edge_math.py) checks30,882 host affine spans and617,640 columns against independent direct integer division, including signed32 denominator endpoints and positive P through INT_MAX. The signed48 bound covers P≤INT_MAX, every represented signed32 D(c), and live-height delta−1999..2081. [Host receipt](../../../build/optimization-lab/round3/edge-math/report.json).

## Attempts and native proof

| Attempt | Result | Evidence |
|---|---|---|
| Initial native signed48 DDA | First proof catches a zero-reduction flag bug: DEC B overwrote the OR result used by the following branch. The first failure and exact source/ROM are retained. Fix restores flags with OR A after the reduction. No renderer was installed from the failed helper. | [Failure](../../../build/optimization-lab/round3/edge-proof/attempt0-zero-test/failure.txt), [failed probe](../../../build/optimization-lab/round3/edge-proof/attempt0-zero-test/probe.c) |
| Corrected native arithmetic/edge helper | PASS:2072 signed32×signed16 products,2525 spans,50500 columns,55097 native returns. Caller SP, source state, other-edge records, scratch bounds and ROM window preserved. | [`edge_native.inc`](edge_native.inc), [`edge_proof.py`](edge_proof.py), [receipt](../../../build/optimization-lab/round3/edge-proof/report.json) |
| Complete physical-edge renderer | Fits original authenticated source slot:9371 bytes. All nine views publish source geometry without fallback. Replaces old band table/trees, clips inactive span ends before setup, computes exact legacy terminal depth only when a column closes, and retains opaque distance shade. Slower in all nine fixed views. | [`edge_candidate.py`](edge_candidate.py), [identity](../../../build/optimization-lab/round3/edge-renderer/linked/identity.json), [raw draws](../../../build/optimization-lab/round3/edge-renderer/measure/report.json) |
| Exact clipped/zero-slope constant edge | Band0 moving farther upward, band28 moving farther downward and all zero-slope edges are constant for every later column. Skip their second product and all additions. PASS on the same2525 spans/50500 columns;263 records prove constant. Fits9451 bytes. Native constant advance52 cycles, ordinary advance568 cycles. All nine arrays exactly match the first physical renderer. Still slower overall versus v52. | [`edge_const.py`](edge_const.py), [`edge_const.inc`](edge_const.inc), [proof](../../../build/optimization-lab/round3/edge-const-proof/report.json), [identity](../../../build/optimization-lab/round3/edge-const-renderer/linked/identity.json) |
| Independent per-segment zero denominator-step depth reuse on frozen v52 | Exact zero increment implies identical numerator and normalized denominator for all represented columns. Reset S.dx cache flags each segment, compute the first eligible depth normally, then reuse only after the caller stores S.depth. Strict diagnostic slot rejects10756 bytes versus10703:53-byte excess retained. Root performs a separate official build to allocate this candidate safely. | [`edge_constant_depth.py`](edge_constant_depth.py), [source/metadata](../../../build/optimization-lab/round3/edge-constant-depth/candidate.json), [capacity failure](../../../build/optimization-lab/round3/edge-constant-depth/linked/capacity-failure.json) |
| Independent zero-step cache native proof | PASS:1696 segments,47852 paired calls, exact rejection/clamping/flag behavior, SP/source-state/scratch/ROM preserved. Constant inputs cost55,667,776→5,810,928 pooled kernel cycles; varying inputs cost55,219,096→56,419,776. These are kernel costs, not game FPS. | [`edge_constant_depth_proof.py`](edge_constant_depth_proof.py), [receipt](../../../build/optimization-lab/round3/edge-constant-depth/proof/report.json) |
| Physical DDA + constant edges + zero-step depth cache | Fits9504 bytes; all nine canvas/depth/LCD arrays equal the first physical renderer. Improves entrance/closed door, but remains slower in both basic target rooms and most complex views. Reject this combination. | [Identity](../../../build/optimization-lab/round3/edge-const-depth-renderer/linked/identity.json), [raw draws](../../../build/optimization-lab/round3/edge-const-depth-renderer/measure/report.json) |

The plain native kernel costs3396 cycles per shared plane basis,14460 median per edge preparation, and528 median per column advance. The setup includes exact wide multiplication, bounded initial quotient and signed residual construction. It is materially more work than the earlier addition-only kernel, which excluded all those costs. The new helpers occupy source-private SRAM3 A700..A7AF, after the separately banked owner seeder has returned, and before the canvas at A800. SourceState offsets/size are compile-time asserted. Standalone timer/LCD sources are disabled; rejected DDA candidates were not subjected to final production PCM/input promotion stress.

## Native renderer costs and terminal depth

Each cost is the median of five actual sound-enabled, actor-free fixed-camera source draws, from `_draw_performance` entry to `_finish_frame` entry. Every candidate has45 accepted source draws, one pack per draw, zero fallback. Finish/publication and full simulation remain outside these timings; none is a gameplay-FPS claim.

| View | Official v52 | Plain physical DDA | Constant-edge DDA | Constant edges + depth reuse |
|---|---:|---:|---:|---:|
| Entrance | 639352 | 673128 | 615348 | 579368 |
| Computer | 1589832 | 1747700 | 1709752 | 1713016 |
| Basic69 | 306168 | 337460 | 339428 | 341656 |
| Basic0 | 311444 | 344304 | 313864 | 316092 |
| Stairs bottom | 3992012 | 4959080 | 4734348 | 4736380 |
| Stairs top | 2231392 | 2833972 | 2757204 | 2756128 |
| Toxic walkway | 1971924 | 2367876 | 2342096 | 2346452 |
| Door closed | 594744 | 649288 | 579116 | 512308 |
| Door open | 4498724 | 4918656 | 4706228 | 4701712 |

The plain DDA costs10.22%/10.55% more cycles in the basics,9.93% more in computer and24.23%/27.00% more in stairs. Constant-edge classification recovers some work but fails to produce a general win. All numbers use the **final v52 baseline**, including its canvas-clear removal; intermediate v51 basic costs were about7k higher and must not be used as the control.

[`edge_profile.py`](edge_profile.py) authenticates private entry bytes against the module listing and profiles actual sound-enabled native draws. [Phase receipt](../../../build/optimization-lab/round3/edge-renderer/phases.json). In Basic69, per draw:

- Exact terminal-depth helper:20 calls,77260 inclusive cycles.
- Shared plane basis:1 call,3396 cycles.
- Height-edge prepare:2 calls,16084 inclusive cycles.
- Height-edge advance:38 calls,25899 inclusive cycles.
- Original wall projection:1 call,43407 inclusive cycles.

In the computer view, terminal depth is still20 calls/106068 cycles, but eight bases plus20 edge preparations and175 advances consume about412k cycles. Removing portal divisions therefore does not remove projection, traversal, geometry painting or terminal-depth work. Setup and wide arithmetic dominate this implementation. Phase inclusive costs overlap with their nested arithmetic helpers and must not be summed with those inner helpers again.

The exact legacy terminal quotient is retained for every selected closing wall. Physical edge rounding changes which extremely narrow opening closes two central stair-bottom rays: both ray pairs change725→741. The other38 depth entries in that view and all depth entries in the other eight fixed views remain unchanged. The independent strict depth oracle excludes those narrow rays; this is an explicit physical-clipping difference, not a claim of byte-identical old depth buffers or complete actor-occlusion validation.

The full machine-readable comparison and array checks are generated by[`edge_results.py`](edge_results.py): [summary receipt](../../../build/optimization-lab/round3/edge-summary/report.json).

## Original geometry and actual PC comparison

The plain physical renderer passes the independent strict original-linedef oracle on all seven established fixtures:3416 strict band cores,129 checked depth samples and3920 canvas/publication checks, zero failures. The reference uses original WAD directed lines and analytic planes, not the production BSP/projection tables. [Strict report](../../../build/optimization-lab/round3/edge-renderer/oracle/report.json).

All636 portal-midpoint/cardinal boundary views were also rendered. Source/fallback outcomes exactly match v52:632 source successes and four fallback.520 published source canvases change at physical band edges. No case has more strict analytic core errors than v52; aggregate pre-existing disagreements decrease2293→2292 across38→37 views. Many fixtures lie exactly on a vertical face or at an impossible player-radius position, so this is bounded evidence rather than every legal camera. [Boundary report](../../../build/optimization-lab/round3/edge-renderer/boundaries.json).

[`edge_pc.py`](edge_pc.py) captures actual original-PC Doom RGB and instrumented surface labels, actual v52 LCD frames and actual candidate LCD frames at matching camera/yaw/live heights. Its14 captures include the nine fixed views and five exact-boundary examples. All14 eye heights match. All nine fixed views have zero stable semantic-label mismatches for both before and after. One additional boundary camera is clean; four retain identical pre-existing v52 semantic disagreements, including zero-distance stair risers and a shared-sky boundary. They are **not** certified as matching PC geometry. No DDA-induced stable semantic regression appears in this set. PC labels identify surface families, not native shades/RGB; ink0/7 remain explicitly ambiguous. The first analysis mistakenly omitted floor from ink0's valid families; that harness result is retained as`attempt0-ink0-floor-omitted.json` and corrected from the actual floor rules before acceptance.

[Original PC raw RGB/labels and hashes](../../../build/optimization-lab/round3/edge-renderer/pc-check/report.json). Genuine comparison images, left original PC / middle v52 / right physical DDA:

- [Stairwell bottom](../../../build/optimization-lab/round3/edge-renderer/pc-check/stairs-bottom-comparison.png)
- [Stairwell top](../../../build/optimization-lab/round3/edge-renderer/pc-check/stairs-top-comparison.png)
- [Toxic walkway](../../../build/optimization-lab/round3/edge-renderer/pc-check/toxic-walkway-comparison.png)
- [Open doorway](../../../build/optimization-lab/round3/edge-renderer/pc-check/door-open-comparison.png)
- [Computer room](../../../build/optimization-lab/round3/edge-renderer/pc-check/computer-comparison.png)

Visual inspection of the stairwell and walkway comparisons confirms that this is a small physical edge correction. The existing20×28 geometry resolution still merges stair tread/riser detail into large regions. Passing stable-core checks does not establish improved readability, and these images do not support presenting the DDA as a graphics overhaul.

## Decision

Retain the exact formulation, native proof and comparison artifacts as research; do not promote these DDA implementations. The inner loop is mathematically viable, but replacing cheap band trees with per-edge48-bit setup does not provide the required large whole-renderer gain. Actual-input FPS runs were conditional on a promising fixed-draw result and were not run for rejected DDA variants. The independently built zero-step-depth candidate is a separate optimization with root-owned official full-renderer/input results.
