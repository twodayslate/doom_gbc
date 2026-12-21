# Lazy endpoint projection preserves spans and reduces native work

This experiment avoids calculating exact horizontal quotients for vertices already outside the horizontal view. It retains exact transformed lateral/depth values, shared world vertices, near clipping, the vertex cache, terminal depth and the existing half-open column rasterization. No production source or retained-v56 artifact was edited by this agent.

The starting source is frozen v52 SHA256 `3b67d699e73cd7784ee6c3769e0800fd80988f4d46e097797b113784f31fc549`. [`edge_lazy.py`](edge_lazy.py) retains each source-local candidate. Root's earlier front-plane cull is a separately measured transformation, so results below compare the lazy+front candidate to the front-only control as well as preserving v52 output.

## Exact observable outcome

The original front-facing endpoint computes `screen=clamp(ceil(80*l/z)+80,-64,224)`. Source geometry only consumes this cached screen value when selecting a directed segment's clipped half-open column span. If `l<=−z`, the original screen is at most0; if `l>=z`, it is at least160. Both regions lie beyond the actual column centers4..156. The candidate stores−64 or224 directly for those cases. Behind-camera endpoints retain their original behavior: screen0 is stored, and segment projection uses the same−64/224 defaults based on depth sign.

Inside `−z<l<z`, the signed truncating quotient is−79..79, and its exact ceil is−79..80. A signed16 quotient is therefore sufficient, and adding80 needs no old offscreen clamp. The ceiling increment still requires a nonnegative staged numerator and a nonzero magnitude remainder. `shore_divide` preserves its input at AF20..AF23 and leaves the magnitude remainder at AF28..AF2B; reading the numerator sign from AF23 replaces a larger signed32 comparison. Zero numerator has zero remainder, so including sign-clear zero in that condition changes nothing. The interior division is exact; there is no reciprocal or altered depth buffer.

The representable source transform satisfies `abs(l),abs(z)<=32768*(256+256)=16777216`: it adds/subtracts two signed16 coordinate differences multiplied by bounded Q256 coefficients. Thus `abs(80*l)<=1342177280`, within signed32. This reachable-domain bound is necessary; the experiment does not claim equivalence for arbitrary full32 inputs that overflow the original scale.

[`edge_lazy_math.py`](edge_lazy_math.py) proves the observable directed span rather than equality of intentionally changed offscreen screen values. It covers every reachable projected category:289 old clamped screen integers, the second possible representation of screen160, and behind-camera endpoints. All84,681 ordered pairs of291 categories match, including both endpoints offscreen, reversed directions, one or both endpoints behind and exact boundary ties. Another200,000 random pairs plus directed near-boundary pairs bring the total to341,135. The host trial independently emulates truncation, the staged sign-byte test, remainder correction and bounded quotient. [Host receipt](../../../build/optimization-lab/round3/edge-lazy/math.json).

Shared-cache equivalence follows from the actual consumers: only `project_segment` reads `A/B->screen`, followed by the proven directed clipping. Each cached vertex retains the same x/y/z/l and one immutable representative of its projected category for the draw. Pairwise span equality therefore applies to every later directed occurrence, including opposite-direction shared edges. Cache validity/reset and all other consumers remain unchanged.

## Attempts and native proof

| Attempt | Native source bytes | Result |
|---|---:|---|
| Original lazy C, signed32 interior q | 10739 | Strict v52 extent10703 rejects36-byte excess. With front cull:10713, rejects10. Sources retained. |
| Proven interior signed16 q | 10737 | Rejects34-byte excess. With front cull:10711, rejects8. Sources retained. |
| Signed16 q plus preserved staged numerator sign byte | 10706 | Pure candidate still exceeds original extent by3 bytes. With front cull:10680, safely links inside the authenticated extent. |
| Lazy plus previously tested axis-normal tables | 10700 | Fits, retained as a capacity-only alternative. No separate renderer/FPS acceptance claimed for this combination. |
| Lazy + front cull + exact Q256 multiply | Source prepared for root | Root owns larger-extent relinking, short-divider addition, official build and final combination validation. No official build run by this agent. |

All capacity failures use the authenticated original module boundary; no adjacent code is overwritten. [Pure size attempts](../../../build/optimization-lab/round3/edge-lazy/attempts.json), [front combination attempts](../../../build/optimization-lab/round3/edge-lazy-front/attempts.json), [final linked identity](../../../build/optimization-lab/round3/edge-lazy-front/linked/identity.json), [capacity-only axis identity](../../../build/optimization-lab/round3/edge-lazy-axis/linked/identity.json).

[`edge_lazy_proof.py`](edge_lazy_proof.py) compiles the exact old/new C projection blocks with the original native scale/divide backends. Independent host integer ceil supplies expected results. It passes6944 directed/random cases and13,888 native returns, including maximum reachable transforms, zero/negative depths, all visible/offscreen screen boundaries and exact `l=±z` ties. Return SP, source state, x/y/z/l and scratch canaries remain unchanged. [Native receipt](../../../build/optimization-lab/round3/edge-lazy/proof/report.json), [probe C](../../../build/optimization-lab/round3/edge-lazy/proof/probe.c).

The isolated offscreen block averages7802→1321 cycles; interior work averages6678→6761, reflecting guard overhead; behind cases cost4 extra cycles. These are standalone kernel intervals with LCD/interrupts disabled, not renderer or gameplay FPS. The full renderer below includes the real cache and source compiler context.

## Complete native renderer evidence

The tested lazy+front diagnostic ROM SHA256 is `a68ab330bb233670a314c9c856a547b130b0cda7ba4e30c60c326e91dd5caf50`. Five sound-enabled, actor-free accepted native draws per camera preserve all nine canvas/depth/full-LCD arrays exactly against v52. The additional reduction below uses the root front-cull-only control; it does not attribute that control's earlier savings to lazy endpoints. [Full draws](../../../build/optimization-lab/round3/edge-lazy-front/measure/report.json), [matched comparison](../../../build/optimization-lab/round3/edge-lazy-front/front-comparison.json).

| View | Front-only cycles | Lazy+front cycles | Additional reduction |
|---|---:|---:|---:|
| Entrance | 638704 | 612632 | 4.08% |
| Computer | 1585944 | 1572116 | 0.87% |
| Basic69 | 306088 | 291996 | 4.60% |
| Basic0 | 311284 | 297396 | 4.46% |
| Stairs bottom | 3860448 | 3804668 | 1.44% |
| Stairs top | 2135512 | 2097416 | 1.78% |
| Toxic walkway | 1953984 | 1907412 | 2.38% |
| Door closed | 591456 | 576820 | 2.47% |
| Door open | 3954688 | 3933428 | 0.54% |

These intervals stop at `finish_frame` entry and exclude subsequent publication and simulation. Their reciprocal is not visible FPS.

Four actual900-refresh native basic-room turn trials include sound, physical input, simulation, presentation and queue accounting. Relative to front-only, distinct visible FPS is12.078→12.410,12.211→12.410,11.415→11.215 and10.154→10.950. The third route's distinct-image rate regresses despite more world publications; that mixed result is retained. World-page FPS improves in all four:16.392→16.923,16.458→16.856,13.538→14.003 and13.870→14.467. All remain in play with no command overflow; queue high water is5/5/18/18. [Actual inputs](../../../build/optimization-lab/round3/edge-lazy-front/basic.json), [matched comparison including holds](../../../build/optimization-lab/round3/edge-lazy-front/basic-comparison.json).

All636 native portal-midpoint/cardinal probes match v52 source/fallback outcome, canvas hash, eye height and strict analytic-core result:632 source, four fallback. Pre-existing analytic disagreements remain unchanged. These boundary reports do not retain full LCD/depth arrays for each view; the nine fixed captures do. The seven strict independent original-linedef fixtures also pass:3416 strict cores,129 checked depths and3920 canvas/publication checks. [Boundary comparison](../../../build/optimization-lab/round3/edge-lazy-front/boundary-comparison.json), [raw sweep](../../../build/optimization-lab/round3/edge-lazy-front/boundaries.json), [strict oracle](../../../build/optimization-lab/round3/edge-lazy-front/oracle/report.json).

The authenticated three-voice sampled-audio stress run completes21/21 source draws across seven fixed/turn/boundary cases. All2828 sampled IRQ stack sites see active audio, minimum sampled SP is0xCF7A, and protected-memory canaries remain unchanged. [PCM/stack evidence](../../../build/optimization-lab/round3/edge-lazy-front/pcm.json).

## Combined source handoff

The requested combined source is [`edge-lazy-q256/source.c`](../../../build/optimization-lab/round3/edge-lazy-q256/source.c), SHA256 `a4f7067049b950e695ddf09e2ca15808448e39cb705fb25f5f9dedd8b2137cf5`. It contains only frozen-v52 source, root's plane-before-vertex cull, exact Q256 arithmetic and the lazy endpoint changes above. [Constituent hashes/scope](../../../build/optimization-lab/round3/edge-lazy-q256/candidate.json). Root subsequently adds its separately proved short-divider backend and owns official v56 validation.

Retain lazy endpoints as an exact generic optimization for combination. This experiment improves fixed native work but is not itself a30-FPS solution, a replacement 3D engine or a graphics change.
