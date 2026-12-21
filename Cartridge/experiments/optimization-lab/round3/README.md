# Renderer replacement experiments, round three

These experiments implement the controlled renderer ladder, exact wall-edge stepping and original-linedef portal decomposition proposed after round two. The retained game starts from official **v52**, SHA256 `a452ce42c4794df8799f059673def8a4a7d672172a2d0cd684fa4056f092a9ea`. The performance targets are **30+ distinct visible FPS in basic rooms** and **20+ in representative stairs/doorways**, with sound enabled. A host proof or isolated kernel is not a completed renderer or gameplay FPS result.

The strongest exact arithmetic combination is retained in official v56 after native validation below. Diagnostic relinks remain experiments; they do not replace the user's paused browser cartridge.

## Controlled whole-frame baseline

The [native fixture ladder](ladder_results.md) is complete. Three exact repeated trials per case produce the following distinct visible FPS:

| Fixture | Quiet native audio | Three simultaneous native sampled sounds |
|---|---:|---:|
| Empty convex room | 19.25 | 13.27 |
| Doorway | 16.59 | 11.28 |
| Eight-step stairwell | 13.27 | 9.29 |

Quiet rendering plus tile packing consumes approximately91% of the full CPU window. Three active voices increase timer IRQ work from approximately2.16% to29.59%; bypassing only the PCM body restores quiet performance while preserving the actual timer, physical input and35Hz command producer. Turning off host APU emulation changes none of the native work. The controls compare every refresh's LCD hash, native cycle count, camera, pages and queues. [Validated summary](../../../build/optimization-lab/round3/ladder/summary.json).

## Exact wall-edge renderer

The [physical edge DDA](edge-results.md) passes host and native arithmetic proofs and the seven established strict geometry fixtures. Its full renderer is slower overall, including the two basic target rooms. Exact48-bit setup and per-edge carry work erase the division savings; clipped-away edge and constant-depth variants do not produce a general win. These candidates are rejected. Original-PC comparison images and all636 boundary results are retained; passing strict surface cores does not establish improved readability.

## Independent constant-depth official build

The zero-denominator-step optimization was also built against the unchanged v52 renderer using real project allocation. Experimental [v53 ROM](../../../build/doom-zero-step-experiment-v53.gbc), SHA256 `42643020672a73b8415f4d6f28224428ae59ec5d22687acbbc29223004cb2cc4`, [official receipt](../../../build/optimization-lab/round3/zero-step-official/official-build.json).

All nine native canvas, depth and full LCD captures remain byte-identical. Fixed entrance, closed-door and open-door draw cycles fall16.81%,20.98% and6.04%; stair views fall2.73–3.89%. Varying-depth views cost approximately0.48–0.83% more. The four actual basic-room turn trials remain mixed at11.81/11.81/10.95/10.22 visible FPS. [Matched comparison](../../../build/optimization-lab/round3/zero-step-official/comparison.json), [actual inputs](../../../build/optimization-lab/round3/zero-step-official/basic.json).

The exact official artifact was booted through the public native emulator, entered geometry mode and received forward/right/backward inputs. Its recorded180–846 interval has complete physical input history and77 retained samples with maximum15-refresh gaps. The recording was finalized `needs-review` because performance remains insufficient, then the owned emulator was closed. [Native review](../../../build/optimization-lab/round3/zero-step-official/public-review.json). This candidate is an isolated experiment, not a claimed30-FPS solution or a browser update.

## Earlier backface rejection

[Plane-before-projection trial](front_cull.py) moves the existing exact supporting-plane test before endpoint transformation and division. Nine fixed canvas/depth/LCD captures and all636 boundary outcomes/canvases match v52. Fixed complex views save up to12.09%; fixed basic views change by less than0.06%. Four actual900-refresh basic turns improve11.88→12.08/12.21 and11.15/10.09→11.41/10.15 visible FPS, with no input overflow. [Fixed results](../../../build/optimization-lab/round3/front-cull/comparison.json), [boundary and actual-input comparison](../../../build/optimization-lab/round3/front-cull/validation/basic-compare.json).

This is a modest generic scheduling optimization. It is not uniformly faster at every camera: one boundary draw regresses19.63% because it now evaluates a supporting plane for endpoints that the previous ordering rejected behind the camera. [Boundary distribution](../../../build/optimization-lab/round3/front-cull/validation/boundary-compare.json). Keep that tradeoff explicit when considering a combination.

## Convex portal alternative

The [portal experiment](portal-results.md) compiles original linedefs into195 certified convex cells. The full native prototype and its performance/correctness audit are tracked there. The initial full-project link ran out of low code-bank space; moving the exact512-byte sine table into the metadata bank allowed a genuine official v54 build without removing maps. The retained analytic mismatches and separate original-PC adjudication remain visible rather than being relabeled as blanket equivalence. Eleven native variants, including task coalescing, queue order, clipping, projection caches and the same cheap arithmetic as the BSP candidate, were tested. The final portal variant wins the computer/open-door views but loses six of nine fixed views and every actual basic turn against equally optimized BSP. It is not retained. The independent [vertex audit](ladder_vertex_results.md) and [SRAM lease audit](ladder_sram_lease_audit.md) document boundary progress and shared-memory constraints.

## Exact bounded arithmetic combination

The [short-divider report](depth-divide8-results.md) records isolated arithmetic, full-renderer combinations and actual turn results. The strongest combination adds exact Q256 multiplication, off-screen endpoint rejection and earlier supporting-plane rejection. Nine captured canvas/depth/LCD outputs stay identical; actual basic turns improve to 12.48–15.13 visible FPS. The [Q256 multiply](edge-q256-results.md) and [lazy endpoint](edge-lazy-results.md) reports retain the separate proofs, costs and failed capacity attempts. Official allocation and final preservation checks are below. These gains do not meet either target.

## Measurement and artifact rules

- [Authenticated linker](native_variant.py) reproduces the official v52 ROM **byte for byte** when given the frozen original source and seed. [Identity receipt](../../../build/optimization-lab/round3/baseline-relink/identity.json). Replacements are bounded to exact original module extents, not the next public symbol or guessed empty space. Expanded candidates require official allocation.
- Fixed-camera draws use the existing [complete-draw harness](../measure_variant.py): sound enabled, source entry, exactly one source pack, no fallback. Its interval ends at `finish_frame` entry and excludes subsequent publication; its reciprocal is not game FPS.
- Controlled fixture FPS and whole-frame accounting include actual native input, presentation and interrupts. Rendering-only fixtures keep the original gameplay/collision map and rotate in place; they are not complete synthetic gameplay maps.
- The existing original-linedef geometry oracle, live door heights, exact boundary probes and stack/PCM checks remain acceptance gates. An edge moving closer to the physical reference need not be pixel-identical to an older rounded edge.

## Exact depth-reuse experiment

[Native observation script](depth_reuse.py) records original v52 depth-divider arguments without changing native code. [Nine fixed-camera traces](../../../build/optimization-lab/round3/depth-reuse/report.json) show that the two basic rooms each compute 20 quotients for one wall, with 18/19 and 15/19 adjacent quotients unchanged. These repeated values suggest reuse, but do not prove that the required bookkeeping is cheaper.

[Standalone native test](depth_cache_kernel.py) retains a segment's exact quotient and remainder. For the next denominator it updates the residual using a product, performs at most two exact quotient corrections, then falls back to the original divider if necessary. The cache resets per segment and requires its nonnegative signed32 numerator/normalization shift to remain constant. Both variants pass all **481 observed inputs, 12,000 native random-span calls and 41 directed native calls**, preserving inputs, caller stack and cache canaries. Every valid cached return also checks the native denominator, unclamped quotient, exact remainder and valid flag against independent host division: **3,556 complete native cache-state checks** per variant.

The random distribution is explicitly retained: 8,120 calls have an invalid/zero normalized denominator, 840 overflow the accepted quotient range, and 3,040 return a valid depth. It is not exhaustive coverage of signed32 input space. Directed spans additionally exercise zero, one and two quotient corrections in both directions; more-than-two-correction fallback; the `delta > 32767` fallback guard; zero numerator/quotient; quotient and numerator limits; shifted denominator truncation; and invalid-to-valid transitions. Hooks count nested calls to the original divider, proving that the intended fallback branches actually execute. The report binds the exact observed-input JSON payload SHA separately from the observed game's ROM SHA.

| Kernel attempt | Basic69 depth cycles | Basic0 depth cycles | Computer depth cycles | Decision |
|---|---:|---:|---:|---|
| Original native divider | 76,600 | 73,880 | 295,368 | Matched control |
| C recurrence + signed16 multiply | 85,544 | 89,480 | 597,384 | Reject: adapter and correction overhead |
| C recurrence + native unsigned8 multiply when possible | 76,500 | 80,512 | 572,172 | Reject: no useful basic-room gain; complex views regress |

The closed-door kernel improves 44.6% in the unsigned8 version, but that does not justify the regressions elsewhere. This is a generic method's measured failure, not evidence that every form of depth reuse is ineffective. No cache variant is promoted or described as a full-frame speedup. [First report](../../../build/optimization-lab/round3/depth-cache-kernel/report.json), [unsigned8 report](../../../build/optimization-lab/round3/depth-cache-u8-kernel/report.json).

Reproduce with the plugin's PyBoy Python environment:

```sh
python experiments/optimization-lab/round3/depth_reuse.py
python experiments/optimization-lab/round3/depth_cache_kernel.py
python experiments/optimization-lab/round3/depth_cache_kernel.py --fast-u8
```

The standalone kernel disables LCD and interrupts. Its entry-to-return interval includes the function's RET and any fallback calls, but excludes the caller CALL instruction, dispatch/input staging and the per-segment valid-byte reset performed by the host. A real adapter therefore adds reset/integration work; these timings are optimistic relative to that complete cost. Its cycle savings are not added to renderer gains or substituted for input-driven performance. Original reports, source and ROM artifacts are preserved under each kernel directory's `attempt0/`; the expanded checks leave all nine original timing rows unchanged.

## Retained official v56

The retained [v56 cartridge](../../../build/doom-exact-arithmetic-v56.gbc), SHA256 `3752d90547b01862bc34d6d8eb3e37966dc6919fea63064c0817eef464448d3c`, is a fresh official project build of the strongest BSP combination. It adds an exact eight-bit-quotient division path with full-width fallback, exact bounded Q256 multiplication, off-screen endpoint rejection, and earlier supporting-plane rejection. Only `source_bsp.c` changes from v52; there are no new room/object exceptions or map/texture reductions. All nine maps remain in the 8 MiB ROM. The path is still the **actor-free Hangar geometry diagnostic**, entered with B+Start at the title screen; normal textured gameplay and other maps retain their previous renderer.

[Official build](../../../build/optimization-lab/round3/retained-v56/official-build.json) · [Source freeze and every file hash](../../../build/optimization-lab/round3/retained-v56/prebuild.json) · [Machine-readable final gates](../../../build/optimization-lab/round3/retained-v56/final-results.json).

### Measured performance

| Actual input trial, sound enabled | v52 visible FPS | Official v56 visible FPS | v56 world publications/s |
|---|---:|---:|---:|
| Basic69 right | 11.88 | 15.13 | 20.57 |
| Basic69 left | 11.88 | 15.06 | 20.57 |
| Basic0 right | 11.15 | 13.27 | 17.65 |
| Basic0 left | 10.09 | 12.48 | 17.72 |

Each basic trial runs 900 LCD refreshes. All remain in play with zero command overflow. Queue high-water decreases from 5/5/20/21 to 4/4/17/15; longest world holds decrease from 9/8/35/35 to 7/7/29/26 refreshes. Input delay remains. [Actual inputs](../../../build/optimization-lab/round3/retained-v56/basic.json).

The ten established route trials also complete without source fallback. Entrance turns are 9.62/9.29 FPS, armor-landing turns 4.81/4.81, stair walking 2.07, entrance-hall walking 1.66 and the computer turn 4.81. The slowest geometry routes remain unacceptable. [All ten trials](../../../build/optimization-lab/round3/retained-v56/routes.json). Neither the 30-FPS basic-room goal nor the 20-FPS representative stairs/doorways goal is met.

Nine fixed views save **8.74–26.75%** complete-draw CPU cycles, with every captured canvas, closing-depth byte and LCD pixel identical to v52. These timings include native sound/interrupt work but end at `finish_frame` entry; they exclude subsequent finish/publication and are **not FPS**. [Five-draw samples and exact comparisons](../../../build/optimization-lab/round3/retained-v56/fixed9/comparison.json).

### Correctness and preservation

- Seven strict original-linedef fixtures: 3,416 geometry/ink cores, 129 depth checks and 3,920 band-publication checks, zero failures. Edge neighborhoods, ambiguous inks and masked middle transparency remain excluded as documented by the unchanged oracle. [Results](../../../build/optimization-lab/round3/retained-v56/oracle/report.json).
- All 636 portal-midpoint boundary outcomes, sampled oracle records and source canvas hashes match v52: 632 source draws and four unchanged conservative fallbacks. This survey does not compare all 636 LCD/depth buffers. [Comparison](../../../build/optimization-lab/round3/retained-v56/boundary-comparison.json).
- All 18 mission-start views match v52 in LCD/tile/attribute/depth hashes and poses. The 17 unaffected views also match the older full-game baseline. E1M2's preexisting 247-refresh normal-mode readiness delay remains; it finishes within the retained 600-refresh diagnostic limit. [Comparison](../../../build/optimization-lab/round3/retained-v56/mission-start-comparison.json).
- Seven scenes × four source draws under three-voice sampled-sound stress: 28 successful source returns, 3,090 active-audio stack samples, minimum sampled SP `0xCF7A`, zero protected-memory changes. The hooks authenticate against exact compiled source. Sampling is not exhaustive interrupt injection. [PCM summary](../../../build/optimization-lab/round3/retained-v56/pcm-summary.json).
- Six source-data tests preserve all nine maps, 32,963 source point walks, relocated collision descriptors and 11,020 resolved surface records. [Receipt](../../../build/optimization-lab/round3/retained-v56/source-data.json).
- Public native emulator review boots the exact official cartridge, enters geometry mode, then supplies forward/right/backward input. The recorded frame 180–861 interval has complete physical input history and 64 retained images with maximum 15-refresh gaps. This smoke review is finalized `needs-review` because performance and full-level readability remain unresolved; the owned native emulator is closed. [Recording review](../../../build/optimization-lab/round3/retained-v56/public-review.json). An initial request with an invalid `recentFrameCount` was rejected before execution; the successful request uses 60, within the tool's limit.

This run used the native emulator and left the existing browser session intact.

The retained changes lower arithmetic cost while preserving the sampled output. They do not remove the architectural problem: long views still repeat substantial traversal, projection and vertical-aperture painting work. The exact portal prototype tested here does not solve that; its repeated cell work and point-location/projection costs erase its advantages in too many views. Further work needs to reduce the number of native operations per view, then remeasure actual publication and input delay. These results reject specific implementations, not the feasibility of the goal.
