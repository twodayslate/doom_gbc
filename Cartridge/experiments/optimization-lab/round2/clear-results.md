# Complete source-canvas clear removal

The 560-byte canvas clear is redundant for the source renderer's existing all-or-nothing publication contract. Removing it saved about 7,100 native CPU cycles per complete source draw, 2.31–2.35% in the two basic fixed poses. The standalone diagnostic is 17 bytes smaller. This is a small additive improvement, not a 30 FPS result.

This experiment changes only `memset(CANVAS,0,560u)` in the combined opaque/mathematics candidate. No production source was edited by this experiment. Promotion and full official build checks belong to the parent integration.

## Identity and scope

| Artifact | SHA-256 |
|---|---|
| Combined opaque diagnostic baseline | `dd2d687ffc9ca60272fe7439be324fd40bd04d31b6e12b21b5b5f0e8bd99d5f2` |
| No-clear diagnostic | `53cb4719971c1652040baf0c325d517eda29fdde469bcefef955b06e160237a4` |
| Frozen baseline source | `bbacac6ceef12a59842c985a1236af49e25efe1039596930211f2067ecb76004` |
| No-clear source | `17c1486cd9c667bdd923612b5985e1694b0033e7ab83668c46f5db781cb15b2e` |

[Mutation record](../../../build/optimization-lab/round2/clear/mutation.json), [native linker identity](../../../build/optimization-lab/round2/clear/linked/identity.json), and [exact source](../../../build/optimization-lab/round2/clear/source.c). Module size falls from 10,865 to 10,848 bytes. Both diagnostics are independently patched into the authenticated compiled-math base `7761bc4191aca0a2e9399e5cc3874fb1b302fc73732d26d51847a0bb6ca4e7ff`, with the same bank and public entry.

The timing comparison below is between these two matched diagnostics. The separate official v50/v51 comparison later in this report must not be combined with it as if all ROMs were identical.

## Why the clear is unnecessary

The canvas is twenty independent columns, each containing 28 bands. `SourceState` starts with `top=0`, `bottom=28`, and `closed=0`. Its compile-time size bound ends before the canvas at SRAM3 `A800..AA2F`; clearing the state does not clear the canvas.

For each column, maintain this invariant: **every band outside its current open interval has already been written during this source draw**. A column that has closed is never visited again.

For an opaque face, the native helper clamps its ceiling to `c=clamp(nc,lo,hi)` and floor to `f=clamp(nf,c,hi)`. It writes three contiguous intervals `[lo,c)`, `[c,f)`, and `[f,hi)`. These cover the entire previous open interval, including empty ceiling, wall or floor cases.

For a portal, the source draws these intervals, with an interval empty when its start is at least its end:

```
ceiling: [lo, min(hi,nc))
floor:   [max(lo,nf), hi)
upper:   [max(lo,nc), min(hi,nf,fc))   when upper exists and fc>nc
riser:   [max(lo,nc,ff), min(hi,nf))   when ff<nf

next_top    = max(lo,nc, upper_exists ? fc : 0)
next_bottom = min(hi,nf,ff)
```

The union of those writes contains every band removed from the old open interval. If the new interval is empty, the old interval has been covered completely. A shared-sky portal has `fc=nc`; disabling the upper draw then changes no covered band.

[Independent finite-domain set check](clear_coverage.c) exhausts **574,312,172 portal combinations**: every `0<=lo<hi<=28`, all four projected heights independently in `0..28`, and both upper flags. It also checks **341,446 opaque combinations**. There are zero uncovered retired bands. No near/far height ordering is assumed, and the sky case is included as the `fc=nc` subset. [Machine result](../../../build/optimization-lab/round2/clear/coverage.json).

Induction over each column's portal visits preserves the invariant. `closed` increments only for a previously open column, and the only successful return requires `closed==20`. Thus every successful source return has written all 560 canvas bytes, regardless of their initial values. `solid`, `floor_span`, and the opaque helper store their spans without reading old destination pixels. Existing [native opaque-helper equivalence proof](depth_opaque_proof.py) separately validates that assembly writer against its C reference and memory canaries. The band projection functions return indices in `0..28`, including clamped live-height fallback.

This proves independence from initial canvas contents under the renderer's stated band and completion invariants. It is not a claim that sampled screenshots prove all geometry correct.

## Publication and fallback

In `view_cache.c`, `geometry_source_pack()` runs only inside the branch where `render_source_bsp()` returned success. Source failure releases its workspace and enters the complete legacy renderer, optionally rebuilding its heading cache first. No partial source canvas is packed. The canvas has no persistence contract across frames: the next successful source frame again writes all 560 bands.

Legacy plane projection and fine edges reuse this SRAM. They use fresh counts/records, rather than treating the source canvas as initialized image data: `prepare_plane_edges()` resets `PLANE_COUNT`, compaction publishes its new `FINE_COUNT`, and guard masks are explicitly copied. The old source path already left arbitrary partially painted bytes on an abort; its clear did not establish a persistent legacy buffer contract.

[Native fallback fixtures](../../../build/optimization-lab/round2/clear/fallback.json) exercise both actual non-Hangar map rejection and a conservative source-depth failure after a surface has already been painted, in all three modes. The depth fault hook waits until a legitimate nonzero ink exists and a subsequent native depth load occurs. In each poisoned abort, 28 bands were already changed before rejection. Both variants enter legacy rendering, never source-pack those aborted canvases, and produce identical final LCD pixels and depths. The fault is host-injected only for correctness testing; it contributes no performance evidence. The branch reasoning above covers the other source early-return sites; these fixtures are not presented as exhaustive runtime inputs.

## Native poison checks

[Verifier](clear_verify.py) poisons all 560 SRAM canvas bytes at every authentic source entry with `FF`, `A5`, or an index-varying sequence in `80..FF`. None is a valid ink. It compares every successful packed canvas and depth array with the matched baseline, then compares the settled LCD image.

All nine fixed poses, all three modes, and all three poison patterns pass. This covers **324 poisoned successful source draws**, **181,440 poisoned bands**, and 81 poisoned scene/mode snapshots. An additional 108 unpoisoned baseline source draws also pass. Every packed band is a valid ink; canvas, depth and LCD differences are zero. [Poison matrix](../../../build/optimization-lab/round2/clear/poison.json), [final verification log](../../../build/optimization-lab/round2/clear/verify.log).

Hook callbacks collect failures and assert outside the PyBoy callback boundary, because PyBoy can log and swallow callback exceptions. The final results use this corrected failure handling.

## Complete native draw timings

Sound is enabled; actors are hidden; five complete source draws are measured at each fixed pose. The interval starts at `draw_performance` entry and ends at `finish_frame` entry. It includes source drawing and source packing but excludes `finish_frame` body/publication and ordinary simulation. These numbers are CPU costs, not gameplay FPS.

| Pose | Baseline cycles | No-clear cycles | Saved |
|---|---:|---:|---:|
| Entrance | 645,892 | 638,788 | 1.10% |
| Computer | 1,595,784 | 1,589,032 | 0.42% |
| Basic 69 | 312,384 | 305,176 | 2.31% |
| Basic 0 | 318,136 | 310,668 | 2.35% |
| Stairs bottom | 3,998,476 | 3,991,372 | 0.18% |
| Stairs top | 2,237,196 | 2,230,000 | 0.32% |
| Toxic walkway | 1,976,692 | 1,969,552 | 0.36% |
| Closed door | 601,376 | 593,860 | 1.25% |
| Open door | 4,504,944 | 4,497,840 | 0.16% |

[Matched complete-draw comparison](../../../build/optimization-lab/round2/clear/comparison.json), [baseline samples](../../../build/optimization-lab/round2/clear/baseline-complete/report.json), [candidate samples](../../../build/optimization-lab/round2/clear/measure-complete/report.json). Every scene's canvas, depth and final LCD snapshot matches exactly. Interrupt phase explains the small spread in saved median cycles. Stair-bottom excludes one short no-source finish in the baseline and two in the candidate, while retaining five complete draws each.

## Actual turn measurements

These are real controller-driven 900-refresh, sound-enabled geometry-only measurements, with the benchmark actor-hiding switch left at its default. The geometry diagnostic itself omits world actors and the weapon. Each row spans 15.0684 emulated seconds. World FPS counts background-page publications; changed LCD FPS also includes palette/OBJ changes. A background publication need not represent a distinct newly rendered view.

| Scene / turn | World FPS before → after | Changed LCD FPS before → after |
|---|---:|---:|
| Basic 69 / right | 15.86 → 16.13 | 11.81 → 11.95 |
| Basic 69 / left | 15.86 → 16.26 | 11.48 → 11.81 |
| Basic 0 / right | 13.14 → 13.54 | 11.28 → 11.08 |
| Basic 0 / left | 13.41 → 13.54 | 9.76 → 9.82 |

All four candidate runs remain in play with zero input queue overflows. The slight changed-LCD decrease in basic 0/right is retained: faster publication does not imply a monotonic change in distinct-screen counts along a timing-dependent controller route. [Candidate run](../../../build/optimization-lab/round2/clear/basic.json), [matched diagnostic baseline](../../../build/optimization-lab/round2/combined-opaque/basic.json). This remains well below the requested 30+ FPS basic-room gameplay target.

## Measurement correction and retained failed attempts

1. The original generic timing harness counted any `finish_frame` reached after draw entry, including occasional roughly 3,996-cycle redraws that never source-packed. Original logs remain in `clear/measure` and the previous combined candidate folders. The corrected [shared harness](../measure_variant.py) requires a source entry, exactly one source pack, and no legacy fallback before recording a sample. It reports excluded finishes explicitly. All figures above use the corrected complete-only measurements.
2. An initial abort at the ninth native depth load successfully selected fallback but preceded any canvas surface write. A stricter assertion exposed this limitation. [Failed refinement log](../../../build/optimization-lab/round2/clear/verify-abort-before-write-failure.log) is preserved. The final fixture delays until a legitimate colored surface has actually been written, then verifies partial-canvas fallback in all modes. No renderer defect was inferred from this fixture failure.
3. While adding that stricter check, PyBoy swallowed the callback assertion and the native frame continued. The final verifier records callback errors and raises them outside the callback, avoiding a false pass. Both full poison and fallback matrices were rerun afterward.
4. An early progress estimate of 3.6–3.8% basic-room savings used the wrong comparison and was corrected before promotion. The matched complete-only result is 2.31–2.35%.

## Official v50 / v51 completion-filter rerun

At the parent's request, the corrected generic harness also reran frozen official v50 and the validated v51 checkpoint, separately from the no-clear diagnostic. [Official comparison](../../../build/optimization-lab/round2/retained/measure-complete/comparison.json) and [v50](../../../build/optimization-lab/round2/retained/measure-complete/v50/report.json) / [v51](../../../build/optimization-lab/round2/retained/measure-complete/v51/report.json) contain identities and all samples. Each has five complete draws at all nine poses, with zero canvas, LCD or depth differences. v51 excludes one short stair-bottom finish. CPU savings are 22.50% entrance, 20.21% computer, 24.58% basic 69, 24.23% basic 0, 9.60% stairs bottom, 7.87% stairs top, 14.77% walkway, 26.30% closed door and 9.05% open door.

## Reproduction

From `Cartridge`, use the installed plugin's Python environment for NumPy/PyBoy:

```
python experiments/optimization-lab/round2/clear_make.py
cc -O3 experiments/optimization-lab/round2/clear_coverage.c -o build/optimization-lab/round2/clear/coverage
build/optimization-lab/round2/clear/coverage
python experiments/optimization-lab/round2/clear_verify.py
python experiments/optimization-lab/measure_variant.py --rom build/optimization-lab/round2/clear/linked/diagnostic.gbc --out build/optimization-lab/round2/clear/measure-complete --draws 5
python tests/benchmark_engine.py --rom build/optimization-lab/round2/clear/linked/diagnostic.gbc --wad /tmp/doom-sprite-splicing/doom1.wad --output build/optimization-lab/round2/clear/basic.json --scenes basic-hangar-69 basic-hangar-0 --modes 1 --routes right left --refreshes 900 --readiness-refreshes 900 --queue-protocol --geometry
```

`clear_make.py` relies on the pinned `math_variant.py` base and current compatible generated headers. Rebuilding a different official base requires updating and revalidating that identity contract; it must not silently substitute an unrelated ROM.
