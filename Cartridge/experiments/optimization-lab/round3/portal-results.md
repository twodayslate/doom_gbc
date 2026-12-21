# Original-linedef convex portal traversal experiment

This is an isolated architecture experiment. No production source was changed
by this work. The certified portal mesh and native traversal work, but the
best tested exact-arithmetic combination is slower than the equally optimized
BSP renderer in six of nine fixed views and all four actual basic-room
turning trials. Computer/open-door views benefit; basic69 and stairs regress.
Do not promote the portal architecture globally. This result is not evidence
that the performance goal is impossible; it rejects this implementation.

## Baseline and scope

The authenticated baseline is the official v52 ROM
`build/doom-source-tables-v52.gbc`, SHA-256
`a452ce42c4794df8799f059673def8a4a7d672172a2d0cd684fa4056f092a9ea`.
The frozen v52 source and seeder are in
`build/optimization-lab/round2/retained-v52/`. The original shareware WAD hash
is `1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771`.

The candidate replaces only the Hangar source-renderer traversal. Other
missions reject it and use the existing fallback; normal gameplay, actors,
combat, audio, textures and publication are otherwise unchanged. Doors and
floor/ceiling heights are read live. The original bank462 source vertices,
original seeder and generic boundary handling remain present.

## Attempts and retained failures

1. `portal_compile.py` constructed exact rational cells from the original BSP
   cuts and intersected them with source-seg halfplanes. The restricted result
   had 237 cells, 1,220 directed edges, 31 unmapped boundaries, 13 unpaired
   two-sided edges and 26 topology failures. It needed 86 new vertices,
   including 60 fractional vertices, with denominator up to 4,967. The
   unrestricted result had 639 topology failures and 46 unmapped boundaries.
   Both were rejected. Rounded source SEGS and artificial BSP cuts cannot be
   assumed to form a watertight physical portal mesh.
2. `portal_mesh.py` instead built a fresh convex mesh from exact original
   LINEDEFS and sidedef sectors. This avoids guessed leaf-center order and
   rounded source split endpoints. It passed the independent geometry and
   topology certificates described below.
3. The first 144-fixture replay used unperturbed rays and conservative vertex
   ties. Eight cases failed traversal. It is retained in `replay-attempt1/`.
   A symbolic positive-screen-X infinitesimal now implements the native
   half-open projected span convention. The old failure is not counted as a
   passing attempt.
4. The next 144-fixture replay retained four one-band analytic differences at
   thin walkway portals. The original three-probe analytic mask can miss a
   narrow intervening sector. Both original-mask and conservative transition
   counts remain in the records; the candidate was independently compared to
   genuine original-PC captures rather than declaring those differences a
   pass. The intermediate output is `replay-attempt2/`.
5. Native compilation initially hit SDCC's internal `validateOpType` failure
   in the common-owner fast path. Isolated helper-stub and seed-loop probes
   are retained under `native/compile-probes/` and `native/seed-probes/`.
   The common-owner scan now uses explicit small assembly with an existing
   owner-offset ABI guard; the generic existing fill helper fills the cell
   IDs. The compiled module then measured 12,474 bytes, exceeding the exact
   authenticated v52 source slot by 1,771 bytes. No guessed relocation was
   used to claim a native result.
6. A genuine full-project v54 build with that source failed allocator packing:
   a 120-byte automatic code area could not be assigned. The failed-build receipt
   is `portal/official/attempt0-bank-allocation/official-build.json`. The candidate and original
   metadata are retained under `native/attempt0-inline-trig/`.
7. The exact existing 512-byte Q256 sine table was moved from low code into
   the verified-empty bank498 metadata tail. Two `copy_rom` reads load its
   sine/cosine once per draw. This compiled at 11,976 bytes, saving 498 low
   bank bytes including new read code. It still deliberately fails the
   old 10,703-byte bounded slot; a fresh full official linker build is the
   native test target. This second official build succeeded. No maps or
   gameplay data were removed.

## Mesh certificate

The 85 original sectors have 87 outer loops and 11 holes. Hole bridging,
ear-clipping and convex merging produce 442 triangles and then 195 convex
cells, with maximum 12 vertices. The mesh uses 372 original integer vertices
and zero invented vertices. Its 874 directed edges comprise 636 physical
edges and 238 same-sector artificial edges.

The heuristic triangulation is checked independently using exact arithmetic:
85 exact sector-area equalities, 11,391 proper-boundary-crossing tests,
2,622 exact clips of original boundary segments against cell interiors,
391 same-sector overlap checks and 18,524 cross-sector overlap checks. There
are zero triangulation, geometry or adjacency failures. Physical portal
neighbors must have the exact original near/far sidedef sectors; artificial
cuts must stay in the same sector. One-sided walls have no outgoing neighbor.
This is a whole-mesh geometry/topology certificate, not a claim about every
native arithmetic or rasterization case.

The native blob has 195 four-byte cell records, 874 twelve-byte compiled
edge records, 874 one-byte neighbors, 235 four-byte primitive normals, an
85-sector directory and 195 sector-cell IDs. Its mesh bytes total 13,447.
Adding the exact 512-byte trig table yields 13,959 bytes in bank498, leaving
2,425 bytes. Blob SHA-256 is
`70818ed033f524e4c092123f4e4bf82390bd1c9c3d996cbc5f8ef7bd4e307593`.
Metadata and source are `portal/native/metadata.json`, `mesh.bin`, `source.c`.
The relocated-trig source hash is
`db6682550ed993f2e0d10e88b4cc923626acaaf0323ca6ae4ee045d2ba83c215`.

## Traversal and ownership

The mesh contains convex cells. Per-column exits progress monotonically
along each camera ray. Artificial cuts change the cell ID without painting;
physical edges retire ceiling/floor intervals and update the live vertical
aperture. Closed columns never route again. A task carries a cell and a
horizontal interval, and per-column cell IDs reject already-routed or
unrelated columns within that interval. No global near-to-far cell-center
sort is assumed. A bounded task stack and visits guard cause an unpublished
fallback if traversal cannot finish safely.

Point location is included in the prototype cost. The unchanged original
seeder first returns the 20 generic per-ray sectors. If they are common, the
candidate searches that sector's convex cells for a strict interior. A
camera on an artificial seam or physical boundary instead uses exact
plane/ray infinitesimal ownership per column. Sector candidate counts range
from 1 to 14, averaging 2.294. An original source leaf is not assumed to
equal a mesh cell.

Original vertex IDs retain the shared existing projection cache. New
transient SRAM3 locations are A600..A617 and AA30..AA6B, used only after the
original seeder returns. They do not overlap the A800..AA2F canvas, source
state, or other active renderer leases. The independent native audit also
validated all 874 endpoint IDs, sector/neighbor records, primitive normals,
signed planes and sector directories against untouched source data. Maximum
absolute normal component is 57 and maximum absolute plane is 147,360.

Only 20 closed columns can return success and publish. A rejected mission,
seed failure, task overflow, missing exit or mid-frame traversal abort
releases the shared vertex workspace and takes the existing entire-frame
fallback. Native proof of these paths remains a required gate.

## Host replay evidence

`portal_replay.py` tests 2,340 fixtures: 144 fixed camera/live-height/yaw
combinations, 195 cell interior samples at eight headings (1,560 cases),
and 636 retained native boundary poses with their actual eye heights.
The final replay has zero seed failures, zero traversal failures, zero
unclosed frames and zero owner disagreements with independent original-WAD
winding ownership. Runtime was 32.05 host seconds; this is not native speed.

The positive-screen-X perturbation uses denominator 2^96. The independent
integer determinant bound in `epsilon-proof.json` is 2,180,450,877,440,
well below 2^96. Thus it retains every nonzero integer orientation/order
sign inside the authored camera bounds and resolves only exact ties. Live
heights do not enter these XY predicates. Physical depth uses the actual
unperturbed Q256 ray. The final fixtures needed zero vertex-fan handoffs
and zero equal-distance exit ties; exact native camera-on-vertex cases
remain an additional gate.

The additional `portal_vertex_proof.py` host check initially covered 372
polygon corners in 5,952 fixtures. The final check includes nine collinear
atom endpoints: all 381 serialized edge endpoints at eight headings and
cameras one primitive column-ray vector before each vertex at four cardinal
headings/two columns, yielding 6,096 finite fixtures. Of them,
2,548 reject because some seed rays point outside the authored mesh; 3,548
complete, with 238,813 exact-vs-endpoint exit checks, zero selection or
traversal failures and zero vertex-fan handoffs. Rejections remain explicit,
and this is still host arithmetic evidence rather than native execution.
The original 372-corner attempt is retained under
`vertex-proof/attempt0-poly-corners/`.

`portal_projection.py` independently checks native-style supporting-plane
and half-open projected endpoint selection against Fraction ray/edge exits:
174,692 exit checks over those 2,340 fixtures, zero selection or traversal
failures. This is finite host evidence, separate from the global topology
certificate and pending native behavior.

The analytic oracle still reports 4,809 conservative-core mismatches among
1,072,619 scored bands in 108 cases. They are retained as failures, not
silently excluded. Parent's independent `portal_pc_check.py` captured all
108 cases using the genuine original PC rasterizer, matching all eye
heights, and adjudicated the larger original three-probe-mask mismatch set:
5,267 samples. Of these, 5,248 support the candidate's surface family,
zero favor the analytic alternative, and 19 support neither. All 19 lie in
mixed original-PC square neighborhoods; no stable-square unsupported
sample remains. This supports the host candidate's surface families in
these disagreement samples only. It proves neither RGB fidelity, sector
identity, exact depth, full-frame parity, nor native correctness.

## Work counts, not timing

| Fixed view | Mesh cell visits | Mesh edge tests | Unique cells | Physical surface hits | Historical BSP nodes | Historical projected segs |
|---|---:|---:|---:|---:|---:|---:|
| entrance | 40 | 220 | 2 | 40 | 7 | 8 |
| computer | 66 | 304 | 4 | 66 | 139 | 13 |
| basic69 | 20 | 120 | 1 | 20 | 8 | 1 |
| basic0 | 20 | 80 | 1 | 20 | 7 | 2 |
| stairs bottom | 135 | 681 | 29 | 90 | 75 | 99 |
| stairs top | 69 | 396 | 16 | 42 | 40 | 61 |
| toxic walkway | 95 | 369 | 12 | 64 | 38 | 36 |
| door closed | 40 | 140 | 2 | 40 | 8 | 6 |
| door open | 119 | 494 | 24 | 99 | 160 | 106 |

Mesh counts are exact per-ray host visits/tests; native groups shared
columns into tasks. Historical source counts come from the prior host
model, so they must not be converted into CPU percentages. Basic rooms
already have little BSP work; point-location and task overhead may erase
the expected benefit there. Complex rooms have the larger opportunity.

## Genuine native v54 result

The second full official build succeeded as
`build/doom-portal-experiment-v54.gbc`, SHA-256
`2d4dfff3cf2c66ce10a859f074786237ed94cb1f98fccbc9d10a587fa51fb2c7`.
The artifact gate checks bank498's exact payload/tail and byte-identical
bank462 preservation. Its low-bank source module owns the actual linked
extent bank1 4E03..7CCB; follow-up relinks may only use that exact allocation.
Temporary full-build production inputs were restored by the parent.

The fixed-pose native harness measured five completed source-only draws per
view, requiring one source entry, one canvas pack and zero fallback. Every
view's 560-byte canvas and actual LCD image matches v52 exactly. Eight of
nine depth arrays match; the walkway's two column depths change 447→448 and
465→466 (each duplicated to both half-columns). Both new values equal the
independent exact original-LINEDEF host calculation. This is expected from
using original full linedef support instead of rounded source SEGS and is
retained in `native/walkway-depth.json`, not called universal depth parity.

| View | v52 cycles | Portal cycles | CPU reduction |
|---|---:|---:|---:|
| entrance | 639,352 | 786,728 | -23.05% |
| computer | 1,589,832 | 1,324,236 | 16.71% |
| basic69 | 306,168 | 378,744 | -23.70% |
| basic0 | 311,444 | 296,944 | 4.66% |
| stairs bottom | 3,992,012 | 6,941,104 | -73.87% |
| stairs top | 2,231,392 | 2,963,892 | -32.83% |
| toxic walkway | 1,971,924 | 2,429,352 | -23.20% |
| door closed | 594,744 | 648,872 | -9.10% |
| door open | 4,498,724 | 3,758,340 | 16.46% |

Negative reduction means slower. Fixed draw cycles include setup/traversal
and pack but exclude the publication finish body and are not gameplay FPS.
Full output is in `native/fixed9/{report,comparison}.json`.

Actual 900-refresh turning trials with native sound emulation and ordinary
simulation enabled produce the following changed-LCD frame rates. Page
publications are recorded separately and are not substituted for new images.

| Room/direction | v52 changed LCD FPS | v54 changed LCD FPS | v54 page publications/s |
|---|---:|---:|---:|
| basic69 right | 11.879 | 11.415 | 14.866 |
| basic69 left | 11.879 | 11.547 | 14.866 |
| basic0 right | 11.149 | 10.950 | 13.671 |
| basic0 left | 10.087 | 9.822 | 13.538 |

All four stay in play with zero input queue overflow; maximum pending queue
reaches 20 in basic0. These results include seeding and task setup and do
not approach 30 FPS. The candidate is rejected for promotion.

Native call/stage profiling in `native/profile/report.json` explains the
regressions. Seeder-entry to first task costs 47,780 cycles in basic69 and
37,792 in basic0. Stairs bottom setup is 115,568 of 6.94 million cycles, so
seed caching cannot fix that room. The traversal processes 54 tasks across
29 distinct host cells, projects 309 edges, calls read_vertex 618 times and
copy_rom 746 times. Repeated arrivals make it revisit cells; a naive portal
graph does not automatically minimize work. Backface rejection still comes
after endpoint projection. Follow-ups will measure early-plane rejection
and coalescing pending tasks with the same cell, retaining per-column masks.

The independent audit in `ladder_vertex_results.md` subsequently checked
3,810 native vertex cases: 2,322 successful source renders and 1,488
conservative fallbacks, zero errors and zero bad successful publications.
It observes 108,350 physical-ray samples and 111,362 portal-column routes,
checking exact cell-entry continuity and strict forward progress (including
artificial exits). All 762 interior through-vertex fixtures succeed. Raw
evidence is `portal/vertex-audit/`. This is native routing/depth validation;
it is not a complete-level image equivalence claim. No production promotion
is made.

## Bounded native follow-ups

`portal_iterate.py` relinks only into the authenticated official v54 source
extent, preserving metadata498 and original-data462 bytes. Each accepted
candidate is tested with five completed source draws per each of nine
fixed views. The first five variants all have exact v54 canvas and LCD
hashes, 45 source packs and zero fallback. Depth arrays are retained too.

* `cull`: supporting-plane rejection precedes endpoint transforms. It cuts
  v54 stairs bottom 6.94M→6.50M cycles and top 2.96M→2.70M, but basic69
  grows 378,744→384,044. This is not a general speedup.
* `cull-share`: shares the already-present normal-loader helper to reclaim
  109 code bytes. It fits at 11,841 bytes; runtime is nearly identical to
  cull, with small call overhead. This is mainly allocation headroom.
* `cull-coalesce`: the first combined pending-task-coalescing candidate
  exceeded the exact slot by 57 bytes and was rejected without relocation.
  Sharing the normal helper allowed `cull-share-coalesce` at 11,924 bytes.
  Pending tasks with the same cell merge their bounds, retaining per-column
  ownership to clip holes and stale columns. Stairs bottom drops further
  to 5.66M and walkway to 2.12M; neither beats v52 for those views.
* FIFO scheduling alone has no benefit. FIFO plus coalescing groups more
  converging paths and lowers stairs bottom to 5.27M, top to 2.31M and open
  door to 3.33M. It worsens the walkway to 2.40M. This remains mixed.
  The initial `memmove` implementation could not relink because the official
  baseline has no linked memmove symbol. It was retained as a failure and
  replaced by a native three-byte task-copy loop. Removing the unreferenced
  old BSP `source_side` function reclaimed 331 code bytes; this changes
  allocation only, not runtime behavior.
* Early task-window rejection avoids calculating the ray-plane coefficients
  for a projected edge that cannot cover any incoming column. A static
  review caught unsigned promotion of negative start coordinates in the
  first candidate; those untested builds are retained with rejection notes.
  The signed retry plus FIFO/coalescing reduces stairs bottom to 4.95M,
  top to 2.27M and open door to 3.18M. Basic69 remains 384,676 cycles, so
  the architecture still fails the basic-room goal. Separate window-only
  evidence is retained to avoid attributing every gain to scheduling.

These individual scheduling follow-ups have no actual-gameplay FPS claim.
The working table is
`portal/iteration-cycle-summary.json`, and every variant retains its own
source, authenticated link receipt and fixed9 report. No mixed per-view
best-case table is described as a single build.

## Source-private projection cache: tested and rejected

The first suggested B000..BC00 range was rejected by the independent SRAM
audit: it would overwrite persistent plane/pose/FAN state and the BB00
geometry table. The narrowed lifetime lease is only B000..B4BF: 64 records
of 18 bytes (exact edge ID, start/end and plane/along/across) at B000..B47F,
plus 64 per-draw valid bytes at B480..B4BF. All validity bytes are reset by
native code on every source entry. No guessed persistent epoch or host warm
cache is used. Cached results precede task clipping and live-height paint.

The candidate explicitly rejects calls unless `geometry_only` is set and
`G.bg_pending` is zero. Existing release_workspace invalidation of the
shared S1 vertex epochs and `G.footing_block=65535` is preserved on every
success/failure. These restrictions are essential: the leased range holds
legacy plane directories, actor dictionary content and six actor retirement
limits under other callers. Legacy main-pass directories rebuild before
use, actor tiles reset on the normal paint/transition path, and gameplay
line lists require the retained footing invalidation. This is a conditional
source-lifetime lease, not generally free RAM. The independent analysis is
`ladder_sram_lease_audit.md`. The cache's partial-fallback runtime was not
independently retested; rejection on performance makes promotion unnecessary.

Both cache variants fit the exact v54 slot: 11,749 bytes without coalescing
and 11,870 with FIFO/coalescing. All nine fixed canvases/depths/LCD images
match v54. Caching loses time in most views. With FIFO/coalescing, stairs
bottom grows 5.272M→5.348M cycles, top 2.306M→2.394M, door open
3.328M→3.459M, and basic69 384,144→391,044. Walkway improves
2.399M→2.275M, but task-window rejection without cache already reaches
2.327M and has lower cost in the other views.

Native hit profiling explains this result: 43/220 projection calls hit in
stairs bottom, 6/88 in top, 23/72 in walkway and 4/105 in open door. Basic
rooms, entrance and computer have no hits, so clearing/tagging/storing is
pure overhead there. Actual four 900-refresh turning trials with the
FIFO/coalescing cache produce 11.282, 11.215, 10.618 and 9.888 changed-LCD
FPS, below the v52 baselines. All stay in play with zero queue overflow.
The cache is rejected; there is no production optimization claim.

Persistent memoization of the camera's strict-interior cell was considered
but not implemented in this round. The measured setup budget bounds its
possible benefit, and it cannot address the stair task/edge cost. Any future
attempt must validate an untrusted hint with strict containment or establish
explicit lifetime/initialization/invalidation ownership; exact boundary
poses must retain the generic per-ray seeder. No speedup is claimed for that
unmeasured idea.

## Final exact-arithmetic combination

At parent request, one final no-cache FIFO/coalescing/window candidate adds
the source-local exact Q256 multiply, the guarded exact short depth divider,
and the independently proven lazy offscreen endpoint projection. The
original read_vertex body must mechanically match frozen v52 before the
transplant. Only the one call inside source_ray_depth changes to the short
divider; source-seeder and mesh metadata stay byte-identical. All three
components preserve their exact fallback domains. `portal_final.py`
retains input hashes and the same strict v54 module bound.

The combination fits at 11,874 bytes and produces diagnostic ROM SHA-256
`1f05e063252274e034fb2a18d9b2f602964a4e1dbed6aa568d09d83cd49f6a94`.
Its 45 completed fixed draws produce zero fallback; all nine canvases, depth
arrays and LCD images equal v54. Relative to v52, only the two independently
explained full-linedef walkway depth values differ. This combination's
native routing was not rerun over all 3,810 vertex fixtures; the earlier
v54 routing audit and independent arithmetic/span proofs remain separate
evidence. It is a rejected diagnostic, not a production candidate.

Direct comparison against the parent candidate with the same exact Q256,
lazy endpoint, short divider and early-plane-cull helpers isolates the
architecture question more usefully than comparison to old v52 arithmetic.
The reference is
`depth-divide8-renderer/lazy-q256-divide8-cull/fixed9/report.json`, diagnostic
SHA-256 `938a258480cea3a534e8ec7abcae3808da9c6d290a50cded35f0ea7761f476d4`.
These are two concrete native builds; different table layouts and traversal
setup are part of their measured implementation costs.

| View | Exact-helper BSP cycles | Exact-helper portal cycles | Portal CPU reduction |
|---|---:|---:|---:|
| entrance | 468,352 | 621,756 | -32.75% |
| computer | 1,348,280 | 1,084,436 | 19.57% |
| basic69 | 235,220 | 299,812 | -27.46% |
| basic0 | 243,756 | 231,496 | 5.03% |
| stairs bottom | 3,334,684 | 4,403,736 | -32.06% |
| stairs top | 1,837,252 | 1,975,808 | -7.54% |
| toxic walkway | 1,799,568 | 2,174,080 | -20.81% |
| door closed | 454,952 | 512,832 | -12.72% |
| door open | 3,441,008 | 2,715,668 | 21.08% |

Actual native 900-refresh trials include the simulation, sound and complete
draw/publication work. All eight trials stay in play; neither build records
queue overflow. The four corresponding changed-LCD rates are:

| Room/direction | Exact-helper BSP FPS | Exact-helper portal FPS |
|---|---:|---:|
| basic69 right | 15.131 | 14.202 |
| basic69 left | 15.065 | 14.003 |
| basic0 right | 13.273 | 12.676 |
| basic0 left | 12.476 | 11.946 |

Portal page-publication rates are separately 18.383, 18.449, 16.790 and
17.122 per second; they are not presented as distinct rendered images.
Neither pipeline reaches the user-requested 30 FPS in these actual trials.
The portal's fixed basic0 draw-only ceiling exceeds 30 FPS, illustrating why
a fixed draw ceiling must not be substituted for actual turning FPS.

The direct architecture comparison is retained in
`portal/combined-exact/comparison-same-math-bsp.json`, with native fixed
snapshots and actual input/queue traces under that candidate. The complete
fixed comparison ledger is reproducible with `portal_summarize.py`, producing
`portal/iteration-fixed-summary.json` and `iteration-cycle-summary.json`.
Every accepted scheduling/cache candidate matches v54's nine fixed native
canvases, depths and LCD images. Failed topology, seeding, compiler, linker,
unsigned-window and allocation attempts remain retained separately.

The result favors keeping the optimized BSP renderer for the current
production game. The portal prototype shows a real benefit where the BSP
walk reaches many unrelated nodes, but per-cell edge work, repeated cell
arrivals and setup are a net cost in simple rooms and stairs. A future
hybrid would need a proven generic selection policy and its own ROM-space,
correctness and actual-FPS evidence; the current results do not justify
special-casing these nine views or claiming a complete engine solution.

All paths above are relative to `build/optimization-lab/round3/` unless
they name scripts or the authenticated baseline explicitly.
