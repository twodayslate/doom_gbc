# Per-draw reciprocal row cache: reject for promotion

This follow-up tested whether staging all four axis coefficient rows once per draw could recover the standalone reciprocal kernel's advantage. It preserves the exact bounded quotient/correction and falls back to the existing generic depth helper outside that domain. It did not edit production files.

The compact candidate preserves all nine fixed-view canvas, depth and LCD arrays exactly, but costs **4.21% and4.91% more cycles in the two basic rooms** than the otherwise equivalent no-reciprocal renderer. The no-reciprocal combination remains the retained choice. This is a completed negative experiment; no actual-input FPS improvement is claimed.

## Implementation and attempts

[`reciprocal-cached.py`](reciprocal-cached.py) derives from the frozen[`combined-math/source.c`](../../../build/optimization-lab/round2/combined-math/source.c), SHA256`6a2fd0015602fd80f11391681cb1976bed3b95087a52507582aa3d27bbb21c8e`. The15360-byte coefficient table remains in physical ROM bank497. Each source draw copies four60-byte rows into source-phase SRAM bank3, A700..A7EF:

| Normal | Relative yaw | Cached row |
|---|---:|---:|
| 0 | yaw+128 | A700..A73B |
| 1 | yaw+192 | A73C..A777 |
| 2 | yaw+64 | A778..A7B3 |
| 3 | yaw | A7B4..A7EF |

A static assertion requires the source state at A400 to end before A700; the canvas starts at A800. The per-ray adapter reads three cached bytes, stages P and D, then enters the same exact two-multiply reciprocal/correction kernel. Native dispatch retains normal<4, positive source plane≤13107, side0 and positive16-bit denominator checks. `project_segment` rejects nonpositive source planes before this dispatch, so those unreachable inputs are outside its contract. Other rays use the unchanged generic helper. The guard handles the reciprocal raw overflow sentinel32768 exactly as the original renderer does: the following depth check rejects it.

| Attempt | Outcome | Retained evidence |
|---|---|---|
| Four unrolled C staging calls plus native SRAM adapter | Compiles/links, but module maximum0x79C1 exceeds the authenticated exclusive bound0x794F by115 bytes. No diagnostic ROM installed. Staging alone generated144 bytes. | [Source](../../../build/optimization-lab/round2/reciprocal-cached/source.c), [compiled assembly](../../../build/optimization-lab/round2/reciprocal-cached/linked/source_bsp.asm), [capacity failure](../../../build/optimization-lab/round2/reciprocal-cached/capacity-failure.txt) |
| Compact native staging loop/index and native exact reachable guard | Fits:11062 bytes,22 bytes below the slot bound. Native staging uses AF27/AF28 only during initialization, before ray scratch use. The existing upper-bank `copy_rom` still restores the caller's mapping after each of four row copies. | [Candidate metadata](../../../build/optimization-lab/round2/reciprocal-cached-compact/candidate.json), [linked identity](../../../build/optimization-lab/round2/reciprocal-cached-compact/linked/identity.json), [source](../../../build/optimization-lab/round2/reciprocal-cached-compact/source.c) |
| Independent native cache, guard, arithmetic and memory proof | PASS:256 staged yaw sets,20480 copied coefficients,7876 depth/guard cases,16008 native returns. | [Proof script](reciprocal-cached-proof.py), [receipt](../../../build/optimization-lab/round2/reciprocal-cached-compact/proof/report.json) |
| Nine-view native full-renderer comparison | All canvas/depth/LCD arrays exact against v50, with five accepted source draws per view and no fallback. Still slower in both basic rooms, entrance, closed door and toxic walkway than the fair no-reciprocal control. | [Raw draws](../../../build/optimization-lab/round2/reciprocal-cached-compact/measure/report.json), [comparison](../../../build/optimization-lab/round2/reciprocal-cached-compact/measure-comparison.json) |

The compact diagnostic ROM SHA256 is`713b1109402b9784985f0acb20cc040e31c0b73adf3f8179e18c1b4a2d35586c`; source SHA256 is`ce4e9c5920b145950599b5770da260290ab7ea891bd32ad28f9d676524a9c4b0`. The isolated linker is[`math_variant.py`](math_variant.py), based on authenticated official mixed-math ROM`7761bc4191aca0a2e9399e5cc3874fb1b302fc73732d26d51847a0bb6ca4e7ff`. The experiment does not overwrite that baseline.

## Independent native proof

The standalone proof recompiles the literal candidate helpers plus the literal production upper-bank `copy_rom`, with the actual coefficient bytes in physical bank497. All256 yaw values and all four row orientations are copied natively and compared byte-for-byte against the original table:20480 coefficients. Source state below A700 and16 bytes beyond A7EF remain unchanged.

The7876 arithmetic/guard cases include actual axis directions at64 headings, all four normals and all20 columns; P boundary1/13107/13108/65535/65536/INT_MAX; normal4/255 exclusions; denominator INT_MIN/−1/0/1/65535/65536/INT_MAX; side0/1/20 boundaries; and2000 seeded random cases across all sides0..20 and full signed denominator range. Each eligible synthetic D gets an independently recomputed coherent coefficient. The expected quotient uses direct host integer division, rather than the reciprocal formula. Exactly2582 cases select the reciprocal helper and5294 select generic, matching the host guard. Both raw reciprocal overflow and canonical renderer rejection agree.

Every call verifies caller SP, source-state bytes, cached-row bytes, AF1F/AF40 scratch-boundary canaries and the restored ROM window. AF20..AF3F are the existing intentional arithmetic scratch region. Standalone timer/LCD/PCM sources are inactive; this proof does not certify crowded-fight audio or physical-device timing.

| Native kernel measurement | Cached path | Generic helper control |
|---|---:|---:|
| Stage four rows,256 calls | 10392 cycles every draw | No cache staging |
| Eligible2582 cases | Median3876;total9601228 | Median5888;total14048992 |
| Fallback5294 cases | Median312;total14681008 | Median108;total13967108 |

The eligible kernel saves31.7% of pooled cycles, but the staging and fallback guards remain real frame costs. Kernel savings therefore do not predict a corresponding game frame-rate gain.

## Native full-renderer result

These sound-enabled measurements cover `_draw_performance` entry through `_finish_frame` entry, excluding finish/publication and complete gameplay simulation. Each value is the median of five accepted draws. All45 draws entered the source renderer, packed once and never fell back. All nine actual LCD, canvas and depth snapshots are identical to the frozen v50 captures.

The fair control is **combined-no-reciprocal**, which has the same band and native ray work but lacks reciprocal dispatch. The opaque-fusion combination additionally includes an independent optimization absent from this candidate, so it is listed separately rather than used to attribute reciprocal cost.

| View | No reciprocal cycles | Cached reciprocal cycles | Cached cost change | No reciprocal + opaque cycles |
|---|---:|---:|---:|---:|
| Entrance | 666888 | 676396 | +1.43% | 645948 |
| Computer | 1625052 | 1602264 | −1.40% | 1595784 |
| Basic69 | 330240 | 344132 | +4.21% | 312748 |
| Basic0 | 335756 | 352252 | +4.91% | 318136 |
| Stairs bottom | 4009532 | 3938928 | −1.76% | 3998440 |
| Stairs top | 2260148 | 2236344 | −1.05% | 2237196 |
| Toxic walkway | 2003188 | 2020936 | +0.89% | 1976692 |
| Door closed | 618412 | 634920 | +2.67% | 600964 |
| Door open | 4523332 | 4466832 | −1.25% | 4504944 |

Caching usually improves the earlier per-ray banked-reciprocal renderer by about0.7–4.4%, yet still fails to beat the simpler no-reciprocal control in the basic target rooms. The4×60-byte cache costs10392 cycles before any ray, and ineligible rays pay dispatch overhead without a quotient benefit. Their exact shares within each complete draw are not independently attributed here.

**Decision:** retain the tested no-reciprocal production direction. Do not add opaque fusion to this slower controlled candidate or report a synthetic FPS ceiling as actual gameplay FPS. The actual-input benchmark was conditional on a promising fixed-draw result and was not run; full PCM/input promotion tests are unnecessary for this rejected candidate. The source, capacity failure, native proof and all nine full-renderer captures remain available for later research.
