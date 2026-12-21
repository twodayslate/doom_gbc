# Exact band projection, round two

These are experiments against official v50. No production change was made by this subtask; full candidates are handed to the root agent for serialized official builds. Source-local helpers target the repeated banked `geometry_source_band` calls, while the separate root subtask investigates depth division.

## Attempts

| Attempt | Result | Decision / evidence |
|---|---|---|
| Read v50 phase profile | In basic-room fixtures, banked band dispatch uses6.6–7.7% exclusive drawing time and the two threshold searches use another5.4–5.6%. Constant live-height/row calculation repeats2–4 times per touched ray. | Target call/dispatch and repeated row selection; [profile](../../../build/optimization-lab/pcm-v50.json) |
| Generate exact unrolled14-threshold decision trees | Native3,007 row/depth cases,6,014 old/new returns, zero mismatches. Positive median776→288 cycles, negative776→320. The native tree changes control flow but reads the exact existing thresholds. | Kernel retained; [generator/proof](depth_bands.py), [report](../../../build/optimization-lab/round2/depth-bands/report.json) |
| Independently compare threshold table to analytic height projection | Every relative height−32..31 and depth1..32767:2,097,088 host cases exact. Source nearest rounding, clipping and band quantization reproduced independently. | Confirms table semantics rather than only comparing two searches of the same data. This is correctness, not target FPS. |
| Initial native proof used static functions | Function addresses absent from public NOI; harness stopped with KeyError before accepting any native result. | Test-harness failure retained as`attempt0-static-symbol.log`; standalone probe exports names and all accepted cases reran. Production helpers stay static. |
| Source-local tree/table, per-call live row selection | Release object compiles:10,818B versus v50 source module8,297B. Eliminates the banked dispatch for relative heights in range; outside range calls original exact fallback. | Full candidate retained; exceeds old isolated module slot and requires official linker allocation. No frame-rate claim from object size/kernel. |
| Source-local tree/table with per-segment live row keys | Release object compiles:10,910B. Selects2–4 row keys once per projected segment using live floor/ceiling and current view floor; appends four16-bit keys without moving depthA4C2. | Root is running official full-ROM comparison. Outside-range keys encode original sector/plane for unchanged exact fallback. |
| Hoisted keys plus naked dispatch tail calls | Replaces per-call C row selection with DE key/BC depth tail dispatch; no extra native stack or SRAM scratch in the pointer path. Exact generated tree retained. | Release object compiles:10,886B. Candidate retained for follow-up full-ROM comparison. A kernel gain does not certify full compiled renderer behavior. |

## Retained artifacts and scope

Source generator:[`depth_candidates.py`](depth_candidates.py). Native source/object/logs live under`build/optimization-lab/round2/depth-bands/` as`local-source`, `hoisted-source`, `hoisted-tail-source`. Candidate source hashes are recorded in`candidates.json`. Baseline source SHA256`50b426b6b0e903f8859cad900fc76161074c5ff68056164adc48fa2b5fe473ad`.

The generated tree timing excludes caller banking, live-height/key selection, traversal, draw setup, publication and simulation. It is not actual game FPS. The native proof runs real release-compiled SM83 instructions on the plugin PyBoy environment, covering every threshold±1 and several clip/depth extremes. The independent exhaustive sweep is host arithmetic, separately labeled. Full native LCD/canvas/depth, memory and input measurements are required before promotion.

## Exact bounded-axis reciprocal follow-up

The first reciprocal approximation experiment in round one lacked an exact native correction and did not model shifted divisors. This follow-up explicitly restricts dispatch to original unit normals0..3, unshifted positive P≤13,107 and D≤65,535. All other segments retain the existing generic divide. It is not a proof for diagonal or normalized/floored divisors.

For P5=5P, the exact numerator is N=P5<<12. Overflow is detected first: `(P5>>3)>=D` iff the quotient is at least32,768. Normalize D into Dn∈[32,768,65,535] with shift s, and precompute R=floor((2^31−1)/Dn). The estimate is `(P5*R)>>(19−s)`. R underestimates2^31/Dn by at most1. For a valid quotient, P5<8D; therefore estimate error before flooring is less than Dn/65,536<1. One exact comparison `(q+1)*D<=N` repairs every possible one-low quotient. Depth0 is clamped to1 exactly as before.

| Attempt | Result | Decision / evidence |
|---|---|---|
| Dense synthetic denominator/boundary host proof | 1,374,388 cases across D1..65,535, many quotient boundaries and seeded P values exact. | Correct within stated bounded domain; native implementation still required. |
| Initial C baseline construction | Release SDCC optimizer crashes on `(uint32_t)load16*20480ul`. Replacing ternary returns with explicit branches did not repair it. Isolating each function locates the baseline expression. | Failures retained as`attempt0-sdcc-optimizer.log`, `attempt1-explicit-branches.{c,log}`, and`isolate-*`. Harmless rewrite stages16-bit P5 then casts/shifts32 bits by12; identical integer math compiles. |
| C reciprocal adapter with two unsigned multiplies | 7,112 native cases exact with SP and scratch canaries preserved. Median5,752 cycles versus baseline5,512; total39,896,692 versus38,291,892. Reciprocal/shift were pre-staged. | Reject this C adapter:4.2% slower even before lookup. Retain[initial C report](../../../build/optimization-lab/round2/depth-reciprocal/c-report.json). |
| Compact native adapter, byte-sized variable-shift shortcuts, same exact correction | Same7,112 cases/21,336 total kernel returns exact across baseline/C/native; native median3,372 cycles. On7,025 valid cases, native23,633,220 cycles versus37,463,312 baseline,36.9% fewer. | Native adapter retained for full lookup test. [Source](depth_reciprocal_asm.inc), [generator/proof](depth_reciprocal.py), [report](../../../build/optimization-lab/round2/depth-reciprocal/report.json). Lookup still excluded at this stage. |
| Generate all actual axis coefficients and fold orientation into yaw | Four unit-normal orientations fold into relative yaw;256×20×3=15,360B, fits one upper bank. All5,120 entries generated;20,480 axis/yaw/column equivalences pass.1,118 distinct positive D, maximum28,272. | [Data](../../../build/optimization-lab/round2/depth-reciprocal-lookup/axis-reciprocal.bin), table SHA256`5ca35ab1c3acc24b76e2ecd2b6971978587e4a165c177d08afdd3ba602e8209f`. |
| Exhaustive actual-axis P/D host domain | Every P1..13,107 against all1,118 positive renderer denominators:14,653,626 exact results, including overflow sentinels;12,927,743 valid quotients,1,319,154 require one correction. | [Independent domain proof](depth_reciprocal_domain.py), [result](../../../build/optimization-lab/round2/depth-reciprocal-lookup/domain-proof.json). This is arithmetic coverage, not gameplay performance. |
| Literal production upper-bank lookup + caller index + native adapter | Actual physical bank497, unchanged production`copy_rom`,1,600 native inputs/4,800 returns; coefficients, outputs, SP, scratch boundaries and restored ROM window all exact. Valid median4,216 versus6,212 baseline; valid total6,351,720 versus8,501,512,25.3% fewer. Lookup/index adds904 cycles versus staged native adapter. | [Lookup probe](depth_reciprocal_lookup.py), [report](../../../build/optimization-lab/round2/depth-reciprocal-lookup/report.json). Includes actual MBC5 upper-bit switching and return restoration; standalone has no active timer/audio sources. |
| Full renderer candidates | Generated from authenticated frozen v50 source, with axis-only guard and unchanged divide fallback. A second candidate combines independently tested hoisted-tail band work. Table allocation497 and full official compile/proof remain root-owned. | [Generator](depth_reciprocal_candidate.py), [candidate metadata](../../../build/optimization-lab/round2/depth-reciprocal-lookup/candidate.json). No whole-renderer FPS or PCM-stack claim until official native tests pass. |

Standalone kernel timings are function-entry to matching native return, excluding command polling. The lookup trial includes its literal index arithmetic,3-byte ROM transfer and bank restoration. Plane/denominator inputs are caller-staged; final source adds normal-orientation dispatch and renderer state loads. The kernel’s25.3% improvement therefore must not be described as a25.3% frame-rate improvement. Full-ROM input and PCM stress remain required.

## Independent generic ray staging proof

The root’s[`ray_native.inc`](ray_native.inc) replaces C field copies/addition and positive depth staging/normalization with literal native operations. It retains the same`shore_divide` for the generic quotient. This separate probe independently recompiled the literal helper, with static offset assertions, and compared against host integer semantics plus a release-C baseline. It made no production edits.

[`depth_ray_proof.py`](depth_ray_proof.py) passes **5,121 advancement cases and13,292 depth cases,36,826 native returns**. Advancement covers all pairs of signed extrema/near-extrema plus5,000 seeded signed32 pairs, with an explicit modulo32 expected sum. It confirms original across is copied to denominator and only across/denominator change; the other248 source-state bytes remain unchanged.

Depth covers numerator0..INT_MAX, positive/negative/zero denominator boundaries and seeded inputs, side0..20 plus30/31/32/63, and probes around quotients0/1/32767/32768 and normalization-to-zero. Sentinel0 exactly matches initial D≤0, normalized D=0, or quotient>32767. Valid quotient0 clamps to1. The source-state footprint stays unchanged. Every helper preserves caller SP, AF1F/AF40 scratch-boundary canaries and mapped ROM-window bytes. Negative numerators are outside the positive source-renderer contract and are not claimed.

| Native kernel | Literal helper | Release-C baseline | Result |
|---|---:|---:|---|
| Advance,5,121 cases | 320 cycles each | 836 cycles each | 61.7% fewer kernel cycles |
| Valid depth,5,973 cases | Median5,184;total30,531,292 | Median7,000;total42,861,576 | 28.8% fewer total kernel cycles |
| Nonpositive D,5,210 cases | Median108 | Median356 | All sentinel results exact |
| Normalized-zero D,393 cases | Median1,024 | Median4,528 | All sentinel results exact |
| Quotient overflow,1,716 cases | Median9,968 | Median13,234 | All sentinel results exact |

[Native proof/timing receipt](../../../build/optimization-lab/round2/depth-ray-proof/report.json). Literal helper SHA256`98e65420b178e4c43b4c41a534ca88e75c46feab4b9caf4ebaf229bbdb43fc73`. The complete input sets are retained as binary fixtures. These are entry-to-return standalone kernel timings, without active timer/LCD interrupts; the final integrated ROM still needs sound-enabled input/PCM validation. Root’s separate nine-view full native candidate measurements establish the renderer-level result; the61.7%/28.8% kernel savings are not frame-rate claims.

## Independent fused opaque-painter proof

The root’s[`opaque_native.inc`](opaque_native.inc) paints a clipped opaque column in one pass, with the live floor-row pointer hoisted into the existing S.dy slot. The independent standalone[`depth_opaque_proof.py`](depth_opaque_proof.py) recompiles that literal helper and the original generated fill, then compares with the original C order: ceiling fill0, live floor-row copy, wall fill with orientation/distance shade.

**240,565 native cases,481,130 returns pass**, including:

- All189,225 combinations of0≤lo≤hi≤28 and0≤nc≤nf≤28, with output columns cycling through all20 locations.
- Every relative floor height−34..33 × all20 columns × both axis values × depth1/287/288/32767, on both full-floor and full-wall spans:21,760 cases.
- Every(lo,hi) floor span at every relative floor height, with column/shade cycling:29,580 cases. This includes all zero/nonzero/odd/even span lengths.
- All1,792 used source floor-row bytes independently match the original floor ink rules; clipping−34..33 to−32..31 is included.

Every call compares all560 canvas bytes and16-byte canaries on both sides. The entire256-byte source-state footprint remains unchanged except the intended shade field. Caller SP, scratch boundary canaries and scratch bytes outside the intentionally modified AF30..AF35 range remain intact. Near ceiling≤near floor is an explicit precondition; unsupported inverted plane inputs are not claimed.

Kernel median1,132 cycles versus2,128 for the release-C comparator; total294,240,148 versus521,015,368, **43.5% fewer kernel cycles**. The comparator follows original clipping and fill order, while its relative floor height is caller supplied rather than reloaded from a real game sector. These numbers establish local drawing cost, not whole-frame gain. Root’s separate nine-view renderer trial supplies complete-draw evidence.

[Native receipt](../../../build/optimization-lab/round2/depth-opaque-proof/report.json), literal helper SHA256`e1707677794be1ef698bea7cd22ea2f51520aeea51026ac9f54a20c7ea917b72`. The deterministic input sequence has SHA256`f27b6a8ebf1ea8943ae6bf1a50fd9483a6f5cd5ec1ee54591a65870c71460f81`. Native LCD/timer interrupts are disabled in this kernel test; final integrated PCM/input checks remain required.
