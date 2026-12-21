# Continued renderer experiments, round two

The retained official cartridge is **[v52](../../../build/doom-source-tables-v52.gbc)**, SHA256 `a452ce42c4794df8799f059673def8a4a7d672172a2d0cd684fa4056f092a9ea`. **The 30 FPS target remains unmet.** Matched basic-room turns reach **10.09–11.88 distinct visible FPS**, versus v50’s 8.56–9.42. Nine complete fixed-pose draws use **8.2–27.2% fewer cycles**, with identical canvas, depth and LCD output. [Final bound results](../../../build/optimization-lab/round2/retained-v52/final-results.json).

These are **Hangar actor-free geometry-mode** experiments. Normal textured gameplay, actors and other missions retain their previous renderer. The retained changes combine exact depth trees, native ray arithmetic, fused opaque painting, batched infinitesimal boundary ownership and removal of a proven redundant canvas clear. This continues the [first optimization laboratory](../README.md); all attempts and failures below remain available.

## Baselines and measurement rules

- Region-ordering experiments deliberately use frozen **v49**, SHA256`82506d364f04d3fd7716ebf3bef1398ff87de151d3512bdfed82bfcca1538afd`, so their certified program interpreter can reuse the original schema1 ABI. Their results are not additional gains on top of v50.
- Band, ray, reciprocal, opaque-paint and stair experiments use frozen official **v50**, SHA256`d6f01a97d5e90868b619b0d4f40ebaabb6b89f35cf5e54471e5346ed5d4fc286`. [v50 final evidence](../../../build/optimization-lab/final-results.json).
- Full-draw timings count target CPU cycles from **`draw_performance` entry to `finish_frame` entry**. The `finish_frame` body and subsequent publication are excluded; interrupts within the measured interval are included. Full-draw fixture captures settle through real publication before comparison.
- Actual visible FPS counts distinct LCD images during input-driven, sound-enabled trials. World-page publications are separate. Neither is host emulator throughput or the reciprocal of a fixed-camera kernel time.
- Standalone arithmetic/drawing kernels measure matching native entry/return, without active audio/LCD interrupts. Host proofs, native kernels, diagnostic relinks, official project builds, cached-hook feasibility and actual input trials are labeled separately.

## Experiment index and decisions

| ID | Attempts tested | Outcome and decision | Detailed evidence |
|---|---|---|---|
| C1 | Exact camera-region refinement: occupied convex leaves; entire BSP partitions; full-order deduplication, prefix trie and suffix DAG | 3,731 occupied cells /8,323 full cells certify order, but flat segment-list storage is2,864,448B /6,873,558B before lookup. DAG sharing still exceeds budget. **Capacity rejection** for these flat/list layouts. | [Region report](regions-results.md), [occupied](../../../build/optimization-lab/round2/regions/summary.json), [full](../../../build/optimization-lab/round2/regions-full/summary.json) |
| C2 | Partially evaluate PVS-pruned BSP into per-camera-partition programs, retaining dynamic/tie decisions | 73,153B programs +1,185B directory fit five banks. Independent induction plus893 order probes /2,008 live-height replays pass. Genuine uncached native45 draws and nine LCD/canvas/depth pairs pass. Computer fixed view saves 19.55%, but basics regress0.10–0.71% against **v49**. **Retain research, do not promote.** | [Compiler, native trials and failures](regions-results.md), [proof](../../../build/optimization-lab/round2/regions-program/proof-summary.json), [native comparison](../../../build/optimization-lab/round2/regions-native/comparison.json) |
| C3 | Persistent compiled-program cache; warmed turns; walking/automap invalidation transitions | Native lookup/copy exists, but caller ownership invalidations are **authenticated PyBoy hooks**, and the validity byte overlaps dormant GB Studio actor storage. Warm basic savings only 1.39–1.85% versus v49. **Feasibility only**, not integrated native-cache performance. | [Cache contract and limits](regions-results.md), [warm trial](../../../build/optimization-lab/round2/regions-cached/cache-measure.json), [transitions](../../../build/optimization-lab/round2/regions-cached/cache-transitions.json) |
| B1 | Exact unrolled threshold trees; source-local table; per-segment live-row selection; native tail dispatch | 3,007 native cases /2,097,088 exhaustive host height/depth projections pass. Search median776→288/320 cycles. Local-table object only; hoisted official build and tail diagnostic both tested. Tail variant saves 4.7–18.7% draw cycles versus v50 with nine exact captures. **Keep hoisted/tail approach.** | [Depth attempt log](depth-results.md), [kernel](../../../build/optimization-lab/round2/depth-bands/report.json), [hoisted](../../../build/optimization-lab/round2/depth-bands/hoisted-comparison.json), [tail](../../../build/optimization-lab/round2/depth-bands/tail-measure-comparison.json) |
| M1 | Exact bounded-axis reciprocal: C adapter; compact native adapter; folded coefficient table; literal upper-bank lookup; full combined renderer | C adapter is4.2% slower. Native adapter with real lookup is25.3% cheaper on valid kernel inputs. All14,653,626 actual-axis bounded P/D host cases pass. **Full combined renderer loses to the no-reciprocal version in most views**, so omit reciprocals from retained combination. Hoisted-guard follow-up exceeds the authenticated module bound; no runtime result claimed for it. | [Math/failure log](depth-results.md), [native lookup](../../../build/optimization-lab/round2/depth-reciprocal-lookup/report.json), [domain](../../../build/optimization-lab/round2/depth-reciprocal-lookup/domain-proof.json), [mixed full draw](../../../build/optimization-lab/round2/combined-math/measure-comparison.json), [no-R](../../../build/optimization-lab/round2/combined-no-reciprocal/measure-comparison.json) |
| M2 | Cache four exact yaw/normal reciprocal rows once per frame; compact native staging and guarded dispatch | 20,480 coefficients and 7,876 native guard/depth cases pass; all nine captures exact. Staging costs 10,392 cycles/draw; basics remain 4.21–4.91% slower than matched no-reciprocal control. **Rejected.** | [Cached reciprocal attempts, capacity failure and proof](reciprocal-cached-results.md) |
| R1 | Native ray advance, denominator normalization and quotient staging; same generic exact divider | 5,121 advance and 13,292 depth cases /36,826 native returns pass. Advance320 versus 836 kernel cycles; valid-depth pooled cost28.8% lower. Nine full captures exact; full draws save2.2–5.7% versus v50. **Keep.** | [Independent proof](../../../build/optimization-lab/round2/depth-ray-proof/report.json), [full draw](../../../build/optimization-lab/round2/ray-native/measure-comparison.json), [literal helper](ray_native.inc) |
| D1 | Fuse opaque ceiling/wall/floor drawing into one native pass; hoist live floor-row pointer | 240,565 native cases /481,130 returns pass, including every valid clipping tuple and all row/column/shade/depth dimensions orthogonally. Kernel cost43.5% lower. Ray+opaque full draws save2.6–9.9% versus v50; all nine captures exact. **Keep.** | [Independent proof](../../../build/optimization-lab/round2/depth-opaque-proof/report.json), [full draw](../../../build/optimization-lab/round2/opaque-native/measure-comparison.json), [literal helper](opaque_native.inc) |
| S1 | Accept plane0; zero-near endpoint handling; infinitesimal per-ray initial ownership; batched interval ownership | Plane0/zero-near traversal fixes stair route but misses headings or introduces35 regressions. Initial ownership fixes the ordering cause:632/636 boundary source draws succeed, no new fallbacks. Batched intervals preserve that distribution and raise isolated stair route0.83→1.66 visible FPS, hold98→43 refreshes. **Kept in official v52.** | [Stair diagnosis and attempts](stairs_results.md), [baseline](../../../build/optimization-lab/round2/stairs/boundary-baseline.json), [seed](../../../build/optimization-lab/round2/stairs/boundary-seed.json), [interval](../../../build/optimization-lab/round2/stairs/boundary-interval.json), [route](../../../build/optimization-lab/round2/stairs/interval/route.json) |
| D2 | Remove redundant 560-byte clear; prove interval coverage; poison canvas; force partial fallback | Exhaustive retired-interval coverage and 324 poisoned native draws pass. Basic fixed views save 2.31–2.35% in the isolated comparison. **Kept in v52.** | [Clear report and retained failures](clear-results.md) |
| I1 | Official band+ray+reciprocal mixed build; remove reciprocal; add fused opaque painter; integrate boundary seed | Mixed official build passes nine fixed captures but costs more than no-R in most views. No-R+opaque is the fastest measured combination so far. Batched ownership and clear removal are merged and independently checked in official v52. **Validated and retained as v52; see final section.** | [Combination evidence](#combined-candidate-measurements), [current diagnostic identity](../../../build/optimization-lab/round2/combined-opaque/linked/identity.json) |

No category’s kernel speed is substituted for actual game FPS. A rejected implementation does not disprove the broader idea. The region-cache hook experiment is not mixed into the retained native combination or its performance claims.

## Intermediate combined candidate measurements

The intermediate diagnostic combines hoisted/tail band lookup, generic native ray staging and fused opaque painting, **without reciprocal dispatch or boundary seeding**. Its ROM SHA256 is`dd2d687ffc9ca60272fe7439be324fd40bd04d31b6e12b21b5b5f0e8bd99d5f2`; [identity](../../../build/optimization-lab/round2/combined-opaque/linked/identity.json). It is a diagnostic module relink based on the official mixed-build artifact, not a separately official-built final ROM. Any unused reciprocal data retained from that baseline is not evidence the code uses it.

### Fixed camera costs

All nine v50-to-candidate canvas/depth/full-LCD differences are zero. [Raw comparison](../../../build/optimization-lab/round2/combined-opaque/measure-comparison.json), [five-draw records](../../../build/optimization-lab/round2/combined-opaque/measure/report.json).

| View | v50 cycles | Candidate cycles | Reduction |
|---|---:|---:|---:|
| Entrance |834,180|645,948|22.6%|
| Computer |2,000,836|1,595,784|20.2%|
| Basic69 |415,524|312,748|24.7%|
| Basic0 |420,912|318,136|24.4%|
| Stairs bottom |4,423,628|3,998,440|9.6%|
| Stairs top |2,429,800|2,237,196|7.9%|
| Toxic walkway |2,322,656|1,976,692|14.9%|
| Door closed |817,152|600,964|26.5%|
| Door open |4,953,964|4,504,944|9.1%|

Removing reciprocal dispatch improves basic69 from 352,992 to 330,240 cycles and basic0 from 362,392 to 335,756 before adding opaque fusion. This is why the locally faster reciprocal kernel was not retained. The reciprocal mixed build slightly wins in the two stair fixtures; that exception is preserved in the raw tables rather than described as a universal loss.

### Actual sound-enabled basic-room turns

Each route runs900 LCD refreshes. Visible FPS counts distinct images; world publication counts are separately listed. All four candidate routes remain in play with zero queue overflow. Input delay remains: queue high-water5/5/20/21 and longest world holds9/9/35/35 refreshes. [Candidate input traces](../../../build/optimization-lab/round2/combined-opaque/basic.json), [matched v50 traces](../../../build/optimization-lab/basic-v50.json).

| Route | v50 visible FPS | Candidate visible FPS | Candidate world pages/sec |
|---|---:|---:|---:|
| Basic69 right |9.42|11.81|15.86|
| Basic69 left |9.36|11.48|15.86|
| Basic0 right |9.09|11.28|13.14|
| Basic0 left |8.56|9.76|13.41|

The [official hoisted-band trial](../../../build/optimization-lab/round2/depth-bands/hoisted-basic.json) produced8.96–10.55 visible FPS. The [official reciprocal mixed trial](../../../build/optimization-lab/round2/combined-math/basic.json) produced9.42–10.88. The retained diagnostic is measured independently; individual percentage gains are not added together to predict it.

The separate [mixed-build ten-route run](../../../build/optimization-lab/round2/combined-math/performance.json) still shows 0.83 FPS walking off the landing with a fallback. Its 6.97/7.13 entrance turns and 3.98 computer turn belong to that intermediate build, not the final no-R/opaque/seed combination. The isolated batched-owner route reaches 1.66 FPS without fallback; final integrated performance is below.

## Boundary correctness and original Doom comparison

The stair slowdown exposed an engine bug: at a camera exactly on a portal partition, one shared point-in-BSP sector was assigned to every ray. Opposite-facing rays needed different immediate sectors; the zero-distance portal was rejected and could not repair ownership later. This is a generic boundary/tie problem, not a staircase or object special case.

Both seed implementations select the original sector at `camera + infinitesimal*ray` only on exact partition ties. Live door/floor/ceiling heights remain runtime data. Batched intervals exploit an affine ray-side derivative to share classification work. The native636-view midpoint sweep improves285 successes/351 fallbacks to 632 successes/4 fallbacks without introducing a fallback in an earlier source-success view. The remaining four failure fixtures are retained in the stair report. They are conservative fallbacks, not silently discarded samples.

Boundary images need not match the erroneous v50 baseline. In the separate original-PC check,37 seeded source-success midpoint views with any analytic disagreement were captured at exactly matched pose/eye height. Original Doom semantic surface labels support the native geometry at stable samples; every native-unsupported sample lies in a mixed surface-edge neighborhood. This identifies a shared-sky limitation in the analytic oracle and supports the corrected native seed. It is not a full-frame RGB match or complete level audit. [Original-PC adjudication and scope](stairs_results.md#independent-original-pc-adjudication), [raw PC receipt](../../../build/optimization-lab/round2/stairs/pc-check/report.json).

## Failures retained, rather than counted as successes

- **Camera/order storage:** refined regions, full lists, tries and suffix graphs are certified experiments with capacity failures. The feasible partial programs retain dynamic decisions; no center-order assumption or zero-work interpreter claim is made.
- **Region interpreter builds:** native C stack7,124B, assembly/guards7,004B, reduced guards6,920B and initial cache6,941B exceed the 6,916B diagnostic slot. A6,909B variant fits but fails readiness after900 refreshes because SDCC reloads a fixed-struct offset incorrectly. Explicit native offset setup yields the accepted6,882B uncached result. [Attempt ledger](../../../build/optimization-lab/round2/regions/attempts.json).
- **Region verification harness:** older Python lacks`int.bit_count`, system Python lacks NumPy, and one verifier local shadows its CLI object. Corrected accepted runs use the plugin environment and retain all proof checks.
- **Band proof harness:** static helper names are absent from public NOI, causing the initial lookup to stop. Standalone exports fix observation; production helpers remain static. Source-local/hoisted modules exceed the old8,297B slot and require official allocation; this is not a failed game runtime.
- **Reciprocal C/compiler attempts:** initial baseline32-bit constant multiplication crashes SDCC; explicit ternary branches do not fix it. Isolated staging of16-bit P5 then32-bit shift compiles identical math. The resulting C reciprocal is slower. Native arithmetic wins its kernel, but renderer guards/state loads/lookup cancel much of that benefit. The later hoisted-guard candidate reaches0x7963 past its0x794F authenticated bound, so no runtime guard speed is claimed.
- **Opaque capacity:** first isolated painter reaches0x6072 past next-live0x6069. Keeping relative floor height in a local rather than S.dx yields the accepted8,277B source module; adjacent live code is never overwritten.
- **Stair traversal fixes:** accepting plane0 alone misses exact endpoint headings; explicit zero-near handling introduces35 new boundary fallbacks. Both are rejected despite faster local route numbers. The first seed main accidentally used a concurrently larger band source and safely failed the relinker bound; the accepted main uses the frozen authenticated v50 source.

Every accepted correction was rerun at its relevant level. A failed compiler assertion does not count as a successful renderer test. Sources, logs, ROM identities and native arrays remain under`build/optimization-lab/round2/`; the three detailed reports link their local reproduction scripts.

## Final official v52 validation

[Official build receipt](../../../build/optimization-lab/round2/retained-v52/official-build.json), [validated aggregate](../../../build/optimization-lab/round2/retained-v52/final-results.json), and [aggregation script](summarize_retained.py) bind the inspected 8 MiB GBC-only MBC5 cartridge, matching debug artifacts, and 694 native/asset/compiler/test source hashes. Source-tree identifier `c3218148a1f05776ebad5fa880757dffc7e4e4674769f0f15ec6aab73241a2e4`. No reciprocal coefficient bank or region-program cache is part of the retained build. [v51 checkpoint](../../../build/optimization-lab/round2/retained/final-results.json) retains the prior combined build with canvas clear.

### Complete fixed draws

The corrected shared timing harness requires a source entry, exactly one source pack and no fallback before each finish. It excludes occasional short no-source redraws rather than treating them as completed geometry. The original logs remain; [v50/v51 rerun and correction](clear-results.md#measurement-correction-and-retained-failed-attempts). Five complete draws per fixture are used below; [fresh v50](../../../build/optimization-lab/round2/retained/measure-complete/v50/report.json) and [v52](../../../build/optimization-lab/round2/retained-v52/measure/report.json) samples are sound-enabled. All nine canvas/depth/full-LCD snapshots match exactly. The measured interval excludes the finish body and subsequent publication, so its reciprocal is not gameplay FPS.

| View | v50 cycles | v52 cycles | Reduction |
|---|---:|---:|---:|
| entrance | 834,180 | 639,352 | 23.4% |
| computer | 2,000,836 | 1,589,832 | 20.5% |
| basic69 | 415,524 | 306,168 | 26.3% |
| basic0 | 420,912 | 311,444 | 26.0% |
| stairs-bottom | 4,423,628 | 3,992,012 | 9.8% |
| stairs-top | 2,429,800 | 2,231,392 | 8.2% |
| toxic-walkway | 2,322,656 | 1,971,924 | 15.1% |
| door-closed | 817,152 | 594,744 | 27.2% |
| door-open | 4,953,964 | 4,498,724 | 9.2% |

### Actual input-driven performance

Four sound-enabled basic routes run 900 refreshes each. All remain in play, reach readiness and have zero input queue overflow. Queue high-water marks are 5/5/20/21; longest world holds are 9/8/35/35 refreshes. These remaining stalls are material. [Actual traces](../../../build/optimization-lab/round2/retained-v52/basic.json).

| Route | v50 visible FPS | v52 visible FPS | v52 world pages/sec |
|---|---:|---:|---:|
| basic-hangar-69 right | 9.42 | 11.88 | 16.06 |
| basic-hangar-69 left | 9.36 | 11.88 | 16.26 |
| basic-hangar-0 right | 9.09 | 11.15 | 13.34 |
| basic-hangar-0 left | 8.56 | 10.09 | 13.54 |

The separate [ten-route suite](../../../build/optimization-lab/round2/retained-v52/performance.json) has zero fallbacks: entrance turns 7.63/7.63 FPS, computer turn 3.98 FPS, stair walk 1.66 FPS with a 38-refresh hold, exit corridor walks 4.36/4.98 FPS. v50’s stair walk was 0.83 FPS with a 98-refresh hold. These improvements remain insufficient for the requested 20+/30+ FPS. No hardware ceiling is established by these experiments.

### Correctness, preservation and native play

- [Strict linedef oracle](../../../build/optimization-lab/round2/retained-v52/oracle/report.json): seven fixtures, 3,416 strict geometry/ink cores, 129 depth checks and 3,920 band-publication checks; zero mismatches. Edge neighborhoods, ambiguous inks and masked middle textures remain outside this oracle’s scope.
- [Mission starts](../../../build/optimization-lab/round2/retained-v52/mission-start/report.json): all 18 staged views reach readiness; all 17 unaffected views remain RGB/depth identical to v45. Hangar geometry is the intended change. E1M2 normal’s 247-refresh readiness delay misses the standard deadline as it already did in v45/v50; it is retained explicitly.
- [Compiler](../../../build/optimization-lab/round2/retained-v52/compiler.json) and [linked preservation](../../../build/optimization-lab/round2/retained-v52/linked.json): seven compiler tests and six source/ROM preservation tests pass. The first v51 preservation invocation incorrectly supplied v50 to a test requiring the pre-relocation v45 baseline; [failed receipt](../../../build/optimization-lab/round2/retained/linked-wrong-baseline.json) is kept. Correcting only that argument passes; no assertion was weakened.
- [Final boundary survey](../../../build/optimization-lab/round2/retained-v52/boundary-comparison.json): all 636 source/fallback outcomes match v51, with 632 published source canvases identical. Four unpublished partial-canvas hashes differ after clear removal. Their [fully published legacy LCD/depth](../../../build/optimization-lab/round2/retained-v52/boundary-fallback-lcd-report.json) remain byte-identical. The survey includes some impossible player-radius ledge cameras; it is not every legal location.
- [Final owner helper proof](../../../build/optimization-lab/round2/retained-v52/boundary-owner-proof.json): 772 cameras per ROM, 1,544 real BANKED helper calls, exact owner/count agreement with validated v51, preserved caller SP, camera, heading and SRAM canaries. Production compile-time offsets and the 512-byte state bound protect the separate interval/ray workspace.
- [PCM stress](../../../build/optimization-lab/round2/retained-v52/pcm.json): seven scenes including the exact stair boundary, four draws each, three simultaneous voices. All 28 source returns succeed; no protected-memory changes. Deepest sampled interrupt SP `CF7A` remains 175 bytes above protected end `CECB`. This is bounded safety evidence, not exhaustive or perceptual sound fidelity.
- [Native play/review](../../../build/optimization-lab/round2/retained-v52/public-review.json): actual B+Start boot, forward, right turn and backward inputs were inspected on the exact v52 ROM. Recorded frames 180–846 retain 53 samples with a maximum 15-refresh sampling gap; the returned contact sheet is only four samples. Physical input history is complete. Movement changes the scene, while delayed response remains. The owned recording was finalized as `needs-review` for that limitation and the emulator closed.

The native profile still charges most CPU time to BSP traversal, signed division, and painting; LCD packing is about 3% of the measured stressed aggregate. Those costs are measured attribution, not a claim that any one future rewrite will deliver 30 FPS.

This run used the native emulator and left the existing browser session intact.
