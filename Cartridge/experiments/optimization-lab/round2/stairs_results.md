# Exact-boundary stair fallback experiments

The accepted candidate fixes an initial ray-sector ownership bug. Its batched
interval implementation removes the legacy-renderer fallback, raises visible
output from 0.83 to 1.66 FPS on the reproduced armor-landing walking trial, and
reduces the longest held image from 98 to 43 display refreshes. This is a correctness and worst-case latency
improvement. It does not meet the requested gameplay frame-rate target.

All production files were left untouched by this investigation. Diagnostic ROMs
replace the authenticated v50 source-renderer module and, for the accepted
candidate, add one helper in verified empty ROM space. The parent agent owns
official project integration and its subsequent performance validation.

## Baseline and reproduction

- Official baseline: `build/doom-source-tables-v50.gbc`.
- SHA-256: `d6f01a97d5e90868b619b0d4f40ebaabb6b89f35cf5e54471e5346ed5d4fc286`.
- Original authorized IWAD: `/tmp/doom-sprite-splicing/doom1.wad`.
- Source snapshot: `build/optimization-lab/round2/stairs/baseline/source_bsp.c`.
- Native observation: `stairs_probe.py` and `build/optimization-lab/round2/stairs/probe.json`.
- Trial: original coordinates `(84,-3264)`, yaw 128, hold down for 144 refreshes,
  geometry mode, sound enabled. These are the existing benchmark trial values.

The second native draw starts at original `(134,-3264)`. All twenty rays inherit
sector 24 from the ordinary point-in-BSP classification. Only ten rays close;
the traversal exhausts the entire BSP and returns failure. There is no stack
overflow, table-capacity failure, division failure, or `paint_segment` error.

The camera is exactly on original line 73, `(128,-3264)` to `(160,-3264)`.
Its sectors are 24 (floor -8, ceiling 224) and 36 (floor 88, ceiling 224).
`project_segment` rejects `plane <= 0`, so the zero-distance portal never updates
ownership for the rays entering the opposite side. The incomplete source draw
then runs the slow legacy renderer. Baseline result: two changed frames, one
source success and one fallback, 0.83 visible FPS, longest hold 98 refreshes.

## Attempts and outcomes

| Attempt | Native result | Decision |
| --- | --- | --- |
| Byte-identical standalone relink | 8297 source bytes, same official v50 SHA | Validated harness |
| Accept `plane == 0` | Stair route 1.66 FPS, hold 43; nine ordinary cameras identical | Incomplete, rejected |
| Handle zero-near endpoint edges and nonpositive ray denominators | Stair route 1.66 FPS; boundary source successes 285 to 554 | Rejected: introduces 35 new fallbacks |
| Infinitesimal per-ray initial BSP ownership | Stair route 1.24 FPS, hold 44; boundary source successes 285 to 632, no new fallbacks | Accepted candidate |
| Batch identical ray intervals during initialization | Stair route 1.66 FPS, hold 43; 636 native canvases/results identical to independent-ray seed | Preferred accepted candidate |

### 1. Accepting zero-distance projected portals

`stairs_zero_plane.c` changes only `plane <= 0` to `plane < 0`.
The native trial gives four source draws, zero fallback draws, 1.66 visible FPS,
and a longest hold of 43 refreshes. Nine fixed-camera canvas, depth-buffer and
whole LCD arrays are identical to v50.

This is not sufficient: a portal lying on the camera plane can have both
transformed endpoint depths equal to zero. The earlier endpoint rejection then
skips it regardless of the plane test. This cannot solve all headings.

ROM: `build/optimization-lab/round2/stairs/zero-plane/diagnostic.gbc`.
SHA: `7acf725d246dc075244952211a9bbb981f70e73ee6a5017a63f9c266ff00ad64`.
Source module: 8270 bytes.
Raw fixed-pose, route and observer results are in that directory.

### 2. Processing zero-near edges during traversal

`stairs_zero_near.c` adds exact near-plane endpoint handling, accepts plane zero,
and skips nonpositive ray denominators only on the zero-distance plane.
Both zero-depth endpoints are accepted only if their lateral interval contains
the camera origin. Fully behind edges remain rejected.

The first C implementation exceeded the authenticated module allocation by
32 bytes (last byte 0x6088 versus next routine at 0x6069); it was not run.
Replacing only its expensive endpoint comparisons with an equivalent small
native helper reduced the module to 8273 bytes. `stairs_kernel.py` independently
executes that helper in the emulator: all 7561 cases pass, including a Cartesian
set of extreme signed-32 inputs and 1000 random cases. It preserves the stack,
ROM bank, input values and canaries. Kernel receipts are under `stairs/kernel/`.

The route again gives four source draws, no fallback, 1.66 visible FPS and hold
43. Nine ordinary camera arrays stay identical. The broader native midpoint
sweep improves 285 source successes to 554, but introduces 35 fallbacks in views
that previously completed, leaving 82 fallbacks overall. The problem is
ordering: a zero-distance portal can activate ownership after the required
sector's earlier BSP leaf has already been visited. The arithmetic helper is
correct, but the traversal architecture is not safe. This variant is rejected.

ROM: `build/optimization-lab/round2/stairs/zero-near/diagnostic.gbc`.
SHA: `cefee7dcf6b379dcee7a8f07a6ca0b3a1392a2b3f47cf459f2fd0be3ca060594`.
Sweep: `build/optimization-lab/round2/stairs/boundary-zero-near.json`.

### 3. Seed every ray before traversal

Parent proposal, implemented in `stairs_seed_helper.c` and
`stairs_seed_main.c`: retain the original `plane <= 0` rejection and choose each
ray's initial sector from the original BSP at `camera + infinitesimal * ray`.
Only an exactly zero camera-side expression consults the ray derivative. All
nonzero camera-side expressions retain the ordinary point-in-BSP result.
When the derivative is also zero, the original tie remains. No scene, sector,
object, camera-position, or staircase special case is used.

For column c, screen offset s = 8c - 76, Q256 horizontal direction is
`rx = 80*cos - s*sin`, `ry = 80*sin + s*cos`. The side derivative is the cross
product of the BSP partition direction and `(rx,ry)`. Axis-aligned ties use the
same direction/tie conventions as the existing point-side routine.

An ordinary point walk first detects whether any partition tie was encountered.
If no tie occurs, all twenty owners are filled from its one leaf as before. The
twenty independent walks only run when the camera lies exactly on a partition.
The owner-count acceleration table is populated from the selected sectors
before any draw traversal starts. Live floor/ceiling values are still read by
the renderer; no door or moving-height results are cached.

The first standalone main build accidentally used the parent's concurrently
modified larger band source, which ended at 0x6A0C and correctly failed the
relinker's 0x6069 bound assertion. It was never patched into a ROM. The accepted
main is based on the frozen byte-verified v50 snapshot instead.

Diagnostic ROM: `build/optimization-lab/round2/stairs/seed/diagnostic.gbc`.
SHA: `c3144bf688371ac8a36206f50e20310ef5839b043352d10ebf22fe45b28c14a6`.
Adding ABI assertions to the candidate and recompiling preserved this exact SHA.

## Native performance and image evidence

`seed/route.json` records actual changing emulator frames, not a mathematical
draw-rate estimate. Armor-landing walking produces three source draws, no
fallback, 1.24 visible FPS, hold 44. The faster rejected zero-near variants are
not substituted for this accepted result.

The nine fixed-pose actor-free full-draw measurements include sound enabled,
banked helper overhead and complete source packing. All canvas, depth and whole
LCD arrays remain byte-identical to the official v50 arrays in
`build/optimization-lab/final-measure/`. Added ordinary-pose draw cost ranges
from 0.014% to 0.238%. The detailed comparison is `seed/measure-comparison.json`.
These are fixed-camera renderer timings, not complete gameplay FPS.

The ten route trials retain the difficult scenes: entrance turns 6.14/6.30 FPS,
armor-landing turns 3.32/3.32 FPS, computer turn about 3.48 FPS. This isolated
candidate should be combined with the parent's independent math optimizations
and measured again through an official build.

## Boundary coverage and limits

`stairs_boundaries.py` executes **636 real native draws**: 159 integer midpoints
of two-sided original linedefs, each with four cardinal headings. The authored
sector clearances on each side must be at least 56, and sectors must differ.
The source-pack/fallback hooks classify actual native output. This is distinct
from the separate host replay in `stairs_seed_host.py`.

| Variant | Source successes | Fallbacks | Newly introduced fallbacks |
| --- | ---: | ---: | ---: |
| Official v50 | 285 | 351 | — |
| Zero-near traversal | 554 | 82 | 35 |
| Initial ray ownership | 632 | 4 | 0 |

The seed rescues 347 views. Existing source-success canvases change in 67 exact
boundary views. They are not claimed byte-identical. The separate host replay
predicts the same 632 closed/4 incomplete distribution but is not counted as
additional native coverage.

These midpoint cameras deliberately include edge ownership stress cases. Some
cannot be legal player-radius positions, especially tall ledge boundaries.
They do not prove all map locations, all angles, vertices, dynamic states,
gameplay interactions, or all legal player cameras are covered.

Four conservative native fallbacks remain and are explicitly retained:

| Original linedef | Camera x,y,yaw | Closed rays in host replay |
| --- | --- | ---: |
| 41 | 1280,-3088,0 | 19 |
| 196 | 2848,-3560,128 | 19 |
| 197 | 3192,-3436,192 | 15 |
| 229 | 2704,-3840,64 | 19 |

## Independent original-PC adjudication

The analytic epsilon-ray oracle scores strict vertical-band cores only when the
eye is strictly inside that ray's immediate sector; zero-distance vertical
faces and endpoint ties are excluded. Its hit distances are restored to the
original camera after the epsilon is used to select ownership. An earlier
version perturbed exact distance-shade thresholds; raw baseline and zero-near
reports retain those older shade comparisons. Their source/fallback counts
remain valid. The final seeded report uses the corrected origin distances.

Of the 347 rescued **native** frames, 324 have zero eligible analytic-core
mismatches. The remaining 23 account for 1639 mismatching samples. This is not
324 host-renderer frames and is not a complete image-fidelity claim.

The physical ray oracle incorrectly caps some shared-sky transitions with a
far ceiling below the eye. Original Doom handles a shared sky differently:
the wall code reconciles the projected upper boundary across two sky sectors,
and sky visplanes ignore sector height when merged. See authoritative
[r_segs.c](https://github.com/id-Software/DOOM/blob/master/linuxdoom-1.10/r_segs.c)
and [r_plane.c](https://github.com/id-Software/DOOM/blob/master/linuxdoom-1.10/r_plane.c).
The raw analytic disagreements remain preserved rather than silently removed.

`stairs_pc_check.py` captured the **original PC Doom rasterizer** at every one of
the 37 seeded source-success midpoint views with any analytic disagreement
(23 rescued, 14 previously completed). It uses the original IWAD, hides actors
and weapon for surface inspection, and preserves authored geometry. All 37
native and PC camera positions, angles, and eye heights match exactly.

The PC engine emits semantic surface labels, and genuine PC framebuffer/native
emulator images are saved per view. Surface families adjudicate geometry only;
they do not claim exact RGB, texture, distance-shade, or pixel correspondence.
The sampling accounts for PC 320x168 versus native 160x112 aspect and excludes
stable-core claims when PC labels mix within ±2.25 native vertical pixels.

| Scope | Samples | PC supports native only | Both | Neither | PC supports analytic only |
| --- | ---: | ---: | ---: | ---: | ---: |
| 23 rescued mismatch views | 1639 | 1632 | 0 | 7 | 0 |
| All 37 mismatch views | 2220 | 2204 | 7 | 8 | 1 |

Every native-unsupported sample is in a mixed PC surface-edge neighborhood.
There is no stable PC semantic counterexample in these 37 captured views.
This supports the native boundary result and identifies the sky limitation in
the analytic oracle; it is not a proof of all geometry accuracy.

Raw receipts: `build/optimization-lab/round2/stairs/pc-check/report.json`,
including original WAD, diagnostic WAD, PC executable, camera track, raw RGB,
surface-label and native ROM hashes. Per-view `*-comparison.png`, `*-pc.png`,
`*-native.png`, semantic NPY and canvas NPY files are in the same directory.
Example: `line30-yaw64-comparison.png` demonstrates the shared-sky disagreement.
`line276-yaw128-comparison.png` retains the single analytic-only edge sample.

## Production integration recipe and exact ABI

Apply the owner initialization changes in `stairs_seed_main.patch` to the
current production renderer instead of replacing it wholesale with the frozen
experimental main. Add `stairs_seed_helper.c` as a normal banked source module,
rename the lab symbol if desired, and let the official linker assign its bank.
The fixed bank-255 tail placement is only a diagnostic v50 relinking technique.

The helper must be called with SRAM bank 3 selected, after SourceState is zeroed
and its current cos/sin fields are initialized. It returns success/failure,
leaving the same SRAM bank selected. The caller retains the existing
`release_workspace()` fallback on failure. It reads authenticated original BSP
nodes and leaves through `copy_rom`, with node/leaf bounds and depth guard 32.

The shared SourceState base is 0xA400. Compile-time offset assertions in the
candidate main protect every field accessed by the helper:

| Field | Offset | Absolute address |
| --- | ---: | ---: |
| node | 0x00 | 0xA400 |
| leaf | 0x1C | 0xA41C |
| owner[20] | 0x9E | 0xA49E |
| cs | 0xB2 | 0xA4B2 |
| sn | 0xB4 | 0xA4B4 |
| dx / ray x scratch | 0xB6 | 0xA4B6 |
| dy / ray y scratch | 0xB8 | 0xA4B8 |
| nx low byte / tie scratch | 0xBA | 0xA4BA |
| owner_count[256] | 0xDF | 0xA4DF |

The ray/tie scratch fields are overwritten by the subsequent segment projection
before their normal meaning is needed. State is 482 bytes before the parent's
additional tail fields, bounded to the 1024-byte workspace. The canvas starts
at 0xA800 and is not helper scratch.

Diagnostic main: physical bank 246, 0x4000..0x5FD7 inclusive, 8152 bytes;
its external entry is 0x5DC7. The next routine starts at 0x6069 and is never
overwritten. Diagnostic helper: physical bank 255, 0x6B00..0x6F6A inclusive,
1131 bytes; external entry 0x6E47. Every helper destination byte was verified
0xFF in v50 before patching. `seed/identity.json` records this range and hashes.

## Reproduction tools

Use the plugin's `toolchain/.local/pyboy-venv/bin/python` interpreter. Commands
below run from `Cartridge/` with that interpreter as `python`:

```sh
python experiments/optimization-lab/round2/stairs_probe.py
python experiments/optimization-lab/round2/stairs_variant.py build/optimization-lab/round2/stairs/baseline/source_bsp.c build/optimization-lab/round2/stairs/baseline
python experiments/optimization-lab/round2/stairs_kernel.py
python experiments/optimization-lab/round2/stairs_seed_host.py
python experiments/optimization-lab/round2/stairs_seed_build.py
python experiments/optimization-lab/measure_variant.py --rom build/optimization-lab/round2/stairs/seed/diagnostic.gbc --out build/optimization-lab/round2/stairs/seed/measure --draws 5
python experiments/optimization-lab/round2/stairs_boundaries.py --rom build/optimization-lab/round2/stairs/seed/diagnostic.gbc --output build/optimization-lab/round2/stairs/boundary-seed.json
python experiments/optimization-lab/round2/stairs_pc_check.py
```

`stairs_variant.py` is a reusable strict v50 standalone source-module relinker,
with `build(src, out, extras=None)`. It authenticates all external symbols from
the baseline NOI, asserts module start/end against the existing next routine,
patches the single public banked call and global checksum, and preserves a
native symbol receipt. It does not allocate lower banks or modify production.

## 4. Batched interval seeding

The parent proposed and requested this follow-up. `stairs_interval_helper.c`
replaces twenty repeated tree walks with one walk over contiguous column
intervals. A nonzero camera-side expression sends the whole interval to the
same child. On an exact tie the ray derivative is affine in column; equal
endpoint sides send the interval together, differing sides use binary search
for the exact split with the original zero-derivative tie rule preserved.
Each leaf fills a contiguous owner range and updates its count by range length.

`stairs_interval_main.c` contains the same initial-owner changes plus a strict
`sizeof(SourceState) <= 512` compile-time assertion. The interval task record is
four bytes and has its own size assertion. The private 32-entry task stack is
SRAM3 0xA600..0xA67F; cached twenty signed x/y ray directions occupy
0xA680..0xA6CF. This source-draw path must remain mutually exclusive with any
future geometry-program cache using that private space.

`interval/tree-proof.json` audits the exact compiled v50 BSP bytes: all 236
nodes and 237 leaves are reached once, maximum depth 18. Disjoint interval
splits cannot revisit a node, so the helper bounds total node visits to 236 and
all node/leaf indices. Pending tasks are disjoint nonempty intervals of twenty
columns, giving an additional bound of nineteen pending tasks; the explicit
stack check still guards capacity 32. Malformed input returns failure.

Diagnostic ROM: `build/optimization-lab/round2/stairs/interval/diagnostic.gbc`.
SHA: `96ec56adef4bd02476b1a93d0a958d92573c3718606b623e9b87d84b361b2691`.
Main is the same 8152 bytes and external entry as the independent-ray candidate.
Helper is 1657 bytes, physical bank255 0x6B00..0x7178 inclusive, entry0x6E7D.
Only authenticated v50 0xFF bytes were used. Official integration should use a
normal separate BANKED source file and its linker-assigned bank.

The full native boundary sweep is repeated, not inferred from the old helper:
all 636 source/fallback results and canvas hashes exactly match the earlier
candidate. This includes all four retained conservative fallback fixtures and
all PC-adjudicated midpoint images.

`stairs_interval_proof.py` additionally executes the old and new native helpers
through their real BANKED calls for 772 cameras per ROM: the 636 midpoint views,
eight fixed poses and 128 deterministic nearby points with noncardinal angles.
Across **1544 native calls**, all twenty owner bytes and all 256 count bytes
match exactly. Every call returns success and preserves the caller stack
pointer, player camera/heading, cos/sin inputs and canaries at SRAM3 0xA5FF,
0xA6D0 and 0xA7FF. Count arrays also match histograms of their twenty owners.
Raw input/output arrays and timings are retained in `interval/owner-proof.json`.

Aggregate helper cycles across the 772 cameras fall from 436917976 to 65664612,
an 84.97% reduction. Individual new/old helper ratios range from 0.0925 to
1.0316. This isolated helper cycle result is not complete gameplay FPS.

The actual ten-route benchmark is repeated in `interval/route.json`: the armor
walk now produces four changed frames and four source publications, zero
fallback, **1.66 FPS, hold43**, matching the speed of the rejected unsafe
zero-plane variants while retaining the safe output and broad fallback fix.
The other nine route trial frame rates remain unchanged relative to the
independent-ray candidate. Ordinary non-tied calls add only four native cycles.

The final <=512-state asserted rebuild preserves the exact interval ROM SHA.
Five complete draws at each of the nine fixed poses are rerun with sound on;
all nine canvas, depth and whole LCD arrays are exactly identical to official
v50. Receipts are `interval/measure/report.json`, the nine NPZ snapshots, and
`interval/measure-comparison.json`. There are no source fallbacks in these
fixed-pose measurements.

Commands for this follow-up:

```sh
python experiments/optimization-lab/round2/stairs_interval_build.py
python experiments/optimization-lab/round2/stairs_interval_proof.py
python experiments/optimization-lab/round2/stairs_boundaries.py --rom build/optimization-lab/round2/stairs/interval/diagnostic.gbc --output build/optimization-lab/round2/stairs/boundary-interval.json
python experiments/optimization-lab/measure_variant.py --rom build/optimization-lab/round2/stairs/interval/diagnostic.gbc --out build/optimization-lab/round2/stairs/interval/measure --draws 5
python tests/benchmark_source_bsp.py --rom build/optimization-lab/round2/stairs/interval/diagnostic.gbc --wad /tmp/doom-sprite-splicing/doom1.wad --output build/optimization-lab/round2/stairs/interval/route.json
```
