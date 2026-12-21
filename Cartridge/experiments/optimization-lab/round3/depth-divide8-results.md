# Exact short division and combined arithmetic

The eight-round divider accelerates only the exact unsigned 24-bit numerator / unsigned 16-bit denominator case whose quotient fits eight bits. All other inputs tail-call the original signed 32-bit divider with unchanged staged inputs. It replaces only the divider call in `source_ray_depth`; normalization, rejection and returned depth format remain unchanged.

The guard `N >> 8 < D` proves the quotient is below 256. Each round shifts the next numerator bit into the remainder and conditionally subtracts D. A 17th-bit carry necessarily requires subtraction; after subtraction the exact remainder fits 16 bits. No reciprocal or approximate rounding is used.

## Standalone native proof

[Kernel harness](depth_divide8.py) checks all 481 observed v52 ray inputs plus 11,148 directed/random inputs, making 23,258 paired native returns. Results, source inputs, caller stack, protected scratch, ROM window and fast-path remainders match independent host division. There are 5,495 fast and 6,134 fallback/rejected input cases. [Receipt](../../../build/optimization-lab/round3/depth-divide8/report.json).

The probe disables LCD and interrupts. Its entry-to-return timings include the selected divider or fallback but exclude render setup and presentation. Replaying basic69/basic0 depth calls saves 63.4%/61.9%; walkway costs 0.9% more because its divisions take the guarded fallback. These are kernel timings, not game FPS.

An [independent direct-ABI audit](ladder_divide8_audit.py) adds 68,106 native calls, including every denominator 1..65535 with quotient 255 and remainder D−1, plus directed/random fast and signed guard cases. All 67,479 fast quotient/remainder pairs and 627 observed fallback entries match host arithmetic; staged AF20/AF24 inputs remain intact at every fallback entry and return. The native carry-branch hook observes 264,213 seventeenth-bit carries across 33,395 fast cases. Return-stack balance and protected source/canary bytes also pass. [Independent receipt](../../../build/optimization-lab/round3/ladder-divide8-audit/report.json), [review and invariant](ladder_divide8_review.md).

That direct proof also disables LCD/IRQs and changes only helper symbol visibility in its isolated adapter. It exhausts denominators for one quotient/remainder pair, not all 24-bit numerators. IRQ safety is separately source-audited: native PCM saves the live flags/registers, uses fixed CD/CE WRAM, and does not switch SRAM or touch the existing AF28..AF3F divider scratch lease. The new helper adds no stack frame or interrupt masking. This is not instruction-boundary interrupt-injection or physical-hardware proof; sound-on full-renderer tests remain the runtime integration evidence.

## Full-renderer tests

[Renderer harness](depth_divide8_renderer.py) first reproduces official v54 byte for byte. It then places the unchanged v52 BSP renderer plus candidate arithmetic inside v54's authenticated 11,976-byte source allocation. Unused portal metadata remains present in these diagnostic ROMs; they are experiments, not official production allocation. Bank 462 source data and bank 498 metadata are checked unchanged. Any retained combination requires its own official build.

All following nine-view experiments preserve every captured canvas, closing-depth byte and full LCD pixel relative to v52. Five complete native source draws per view include sound and exactly one source pack; the timing ends at `finish_frame` entry. It excludes the finish body and publication and must not be converted into gameplay FPS.

| Candidate | Basic69 drawing reduction | Basic0 drawing reduction | Four actual basic turn visible FPS |
|---|---:|---:|---|
| v52 control | — | — | 11.88 / 11.88 / 11.15 / 10.09 |
| Short divider alone | 16.31% | 14.99% | 13.67 / 13.60 / 12.81 / 11.15 |
| Short divider + Q256 multiply + early plane rejection | 18.69% | 17.42% | 14.47 / 14.60 / 13.14 / 12.34 |
| Above + exact off-screen endpoint rejection | 23.17% | 21.73% | 15.13 / 15.06 / 13.27 / 12.48 |

Actual turns each run for 900 LCD refreshes, with sound enabled and the real 35 Hz command producer, simulation and presentation. Order is basic69 right/left then basic0 right/left. All remain in play with zero input overflow. World-page publication rates are separately recorded; they are higher than distinct LCD-image rates.

The final combination saves 8.74–26.75% drawing cycles across all nine fixed views, including 16.47%/17.66% at the stair bottom/top and 23.51% through the open doorway. Complex scenes remain slow. The basic-room and stairs/doorway performance targets are not met. [Combination fixed comparison](../../../build/optimization-lab/round3/depth-divide8-renderer/lazy-q256-divide8-cull/fixed9/comparison.json), [actual turn inputs](../../../build/optimization-lab/round3/depth-divide8-renderer/lazy-q256-divide8-cull/basic.json).

The four components are generic arithmetic and projection scheduling changes. They add no room, object, sector or camera exceptions. They retain the existing actor-free Hangar geometry diagnostic scope; textured gameplay and other maps continue to use the older renderer.

## Official candidate

The combination is retained in the fresh official [v56 cartridge](../../../build/doom-exact-arithmetic-v56.gbc). Actual performance, all preservation checks and the exact official build/source bindings are recorded in [the round-three report](README.md#retained-official-v56). The diagnostic relink above is not substituted for that final artifact's validation.
