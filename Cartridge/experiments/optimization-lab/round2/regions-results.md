# Certified ordering and partial BSP evaluation, round 2

The goal is to remove repeated traversal/ordering work without the failed assumption that a camera leaf's center has the same BSP ordering everywhere in that leaf. These are isolated compiler/native diagnostics against official v49; no production source is edited.

## Attempts

| Attempt | Actual result | Decision |
|---|---|---|
| Exact refinement within the original convex occupied leaves | 237 leaves split into3,731 camera cells, certified at712,677 relevant node/cell side checks. All3,731 PVS-filtered orders are distinct. Flat segment IDs cost2,864,448B; leaf IDs716,408B, before lookup. | Correct strict-interior representation; fails available ROM budget. A boundary camera needs original side tie handling, rather than arbitrarily selecting an adjacent order. |
| Same refinement over full BSP camera partitions inside whole map bounds | 8,323 cells,1,659,108 side checks,6,873,558B flat segment IDs or1,667,431B leaf IDs. Lookup alone82,756B. | Capacity failure even before draw lists; full split/list storage is not practical in the current five-bank budget. |
| Deduplicate full orders, prefix trie, suffix DAG | No duplicate full orders in either arrangement. Occupied-leaf suffix DAG needs447,159 records with3-byte next IDs:2,235,795B. Full-partition suffix DAG4,703,050B. | Sharing does not fix capacity. A16-bit next-pointer layout cannot address these graphs and is not reported as valid packed storage. |
| Partially evaluate the PVS-pruned original BSP | Constant-order branches compile into concatenated leaf commands. Original dynamic side tests remain for nonconstant/tie planes.237 full-partition programs need73,153B plus1,185B directory, fitting five banks. Mean program308.7B; maximum956B. | Feasible representation; native trial required. |
| Independent whole-region induction and paired replay | 56,169 leaf memberships,35,389 constant nodes at140,508 rational extrema,15,182 empty-child deletions and5,361 retained dynamic nodes.893 vertex/partition-tie/centroid order probes and2,008 camera/yaw/live-height render replays have zero differences. | This checks ordering preservation over the complete original partition; sample equality is additional evidence rather than its certificate. |
| Native C interval stack | Release module7,124B exceeds authenticated6,916B slot; linker rejects before ROM output. | Replace stack push/pop with bounded native helpers. |
| Native assembly stack, repeated operand guards | Module7,004B still88B too large. Removing repeated immutable operand guards gives6,920B,4B too large. | Verify every program operand offline and remove redundant staging; runtime64-entry stack overflow check remains. |
| Native dependent C offset setup | Module6,909B fits. Geometry readiness fails after900 LCD refreshes. Retained ROM/source show corrupt program offsets; release SDCC reloads a16-bit fixed-struct field from its retained high-byte address after storing it. | Failed result retained, no speed claim. Explicit assembly setup is the follow-up. |

## Representation and certificate

A program command byte0..236 draws that original source leaf. `255,node,lenA_u16,lenB_u16` introduces child0/child1 subprograms. Single empty children are removed with the existing conservative whole-region PVS certificates. A branch with two live children is flattened only when its original partition determinant is strictly one sign at every vertex of the convex camera partition. An affine determinant has that sign throughout the convex region. If any extremum is zero, the original node and exact original side/tie test remain.

The camera leaf is still found using the original BSP. Therefore no refined-cell lookup or center-camera guess is used. Original sector ownership, directed leaf segment ordering, dynamic door/floor/ceiling heights and per-ray clipping remain live. For native drawing, whole excluded leaves are omitted; partial-leaf PVS bits are not consulted. This keeps program commands small and can perform extra safe projections compared with segment-level PVS.

Program bytes are staged in source-phase SRAM3`AA30..ADEB` (maximum956B); pending intervals occupy`A600..A6FF`. Existing source canvas is`A800..AA2F`. Immutable program ranges and original source operands are checked offline. Original tree depth18 gives a conservative36-interval bound for either child order, below64 entries. Source-state/offset assertions preserve the old depth ABI; these are diagnostic SRAM allocations, not normal-game global allocations.

The compiler covers the entire original map XY bounding rectangle, including full BSP partition cells. It does not certify out-of-map camera positions. A production integration must retain the original XY bounds or establish collision confinement.

## Evidence and reproduction

- [Exact refinement compiler](regions_compile.py), [occupied-leaf summary](../../../build/optimization-lab/round2/regions/summary.json), [full-partition summary](../../../build/optimization-lab/round2/regions-full/summary.json).
- [Partial-evaluation compiler](regions_program.py), [program summary](../../../build/optimization-lab/round2/regions-program/summary.json), original five program bank binaries and directory in the same output folder.
- [Independent verifier](regions_verify.py), [proof/replay summary](../../../build/optimization-lab/round2/regions-program/proof-summary.json). Host work counters exclude interpreter side tests from `program.nodes`; zero model node visits is not claimed as zero native traversal work.
- [Native generator](regions_native.py), [attempt ledger](../../../build/optimization-lab/round2/regions/attempts.json), retained failed offset ROM/source and diagnosis in `build/optimization-lab/round2/regions/` and `regions-native/`.

Use the installed plugin PyBoy Python for verifier/native measurements. System Python lacked NumPy and its older version lacked `int.bit_count`; both harness failures were corrected and the accepted tests rerun. A verifier variable shadowing the parsed CLI was also corrected before final replay results. Kernel/compiler results establish no gameplay FPS. Native timing uses the same `draw_performance`-entry to `finish_frame`-entry boundary as round1 and excludes the `finish_frame` body/publication.

## True native uncached follow-up

The explicit offset helper fixes the native C reload failure. The diagnostic ROM is `eb22488979a1d0ae622a53c315c501679442daa416750756cef3d7382d2d5232`, with6,882B source code. All45/45 fixed native source draws complete without legacy fallback; all nine full LCD/canvas/depth captures match v49 exactly. No caller-ownership hooks are used in this version; the program is copied every draw.

| Scene | v49 cycles | Native uncached cycles | Saving |
|---|---:|---:|---:|
| Entrance |944,208|952,476|−0.88%|
| Computer |2,347,460|1,888,472|19.55%|
| Basic69 |468,304|471,652|−0.71%|
| Basic0 |472,540|473,024|−0.10%|
| Stairs bottom |5,245,936|4,989,000|4.90%|
| Stairs top |3,101,072|3,000,196|3.25%|
| Toxic walkway |2,901,352|2,770,852|4.50%|
| Door closed |921,860|922,184|−0.04%|
| Door open |5,848,028|5,408,352|7.52%|

Evidence: [ROM identity](../../../build/optimization-lab/round2/regions-native/identity.json), [five-draw medians](../../../build/optimization-lab/round2/regions-native/measure/report.json), [exact comparison](../../../build/optimization-lab/round2/regions-native/comparison.json), [actual900-refresh turn traces](../../../build/optimization-lab/round2/regions-native/actual-fps.json).

## Persistent cache: harness-assisted feasibility only

The cached diagnostic renderer itself contains native lookup/copy/cache logic and explicit invalidation on source abort and non-Hangar rejection. **Caller-side ownership invalidations remain authenticated PyBoy hooks, not cartridge instructions.** The hooks do not advance emulated CPU cycles. This is a feasibility experiment, not a production performance claim or a completed cache integration.

Validity is stored at WRAM`C2FB`; native compilation proves `sizeof(Game)==0x1FB`, with `trial_support` at`C2FA`. The cached region and byte length persist in the SourceState tail outside its per-draw memset. However, the official NOI also locates GB Studio's dormant `_actors` backing array at`C1FE`, spanning this region. Therefore `C2FB` is **not globally free RAM**. A production reservation requires the same custom-scene exclusive ownership that permits the existing Game/sector overlays; the size assertion alone is insufficient proof that no other engine object can run there.

The ownership contract invalidates at asset/level preparation, geometry reinitialization, `game_panel`, every legacy `render_columns` entry, non-source `draw_performance` dispatch, player collision, use/actions, actor/aim scratch owners and cache refill. In particular `player_sector` can load `MONSTER_LINES` at SRAM3`AA00`, overwriting program bytes even when movement stays in one camera leaf. A guessed epoch/tag would be unsafe. The hooks use exact v49 entry addresses and verify their original eight-byte ROM prefixes. Their list and identity are retained in the cache measurement receipt.

The initial cached module was6,941B,25B over the diagnostic slot. Removing immutable source endpoint-index guards already established by the original-WAD compiler proof gives6,912B. Runtime64-entry pending-stack bounds remain. The resulting diagnostic ROM is `fee4d8072b1ec760e481253444dea0ee7f0b14a816c7d106689fa19c085c1f96`.

All nine warmed five-draw fixtures have zero program copies, exact full LCD/canvas/depth output and1.39–1.85% basic-room cycle savings versus v49; computer saves19.99%. The cold copy and first lookup are excluded from these warmed medians. This small basic-room improvement costs74,338B of metadata.

| Actual900-refresh turn | v49 visible FPS | Native uncached | Cached hook feasibility |
|---|---:|---:|---:|
| Basic69 right |8.10|8.30|8.36|
| Basic69 left |7.83|8.30|8.30|
| Basic0 right |8.16|8.49|8.56|
| Basic0 left |7.57|7.63|7.76|
| Computer right |2.99|3.38|3.45|
| Computer left |2.92|3.38|3.38|

These are matched v49 experiments, **not gains on top of v50**. The computer baseline was freshly measured for900 refreshes; it must not be mixed with the earlier360-refresh2.82FPS trial. All six runs remain in play with zero queue overflow. Cached turns perform0 copies across167/167/137/144/53/52 draw entries respectively, with no player-collision owner calls. Turning does not invalidate this cache every35Hz in the tested geometry-only loop.

The real-input ownership-transition test does invalidate while walking:29 draws stage29 programs on the forward leg,23/23 on the backward leg. Automap entry clears validity; resuming stages one fresh program. At every sampled refresh where validity is set, the cached region, length and entire program match the compiler output. This demonstrates the hook-assisted contract; it does not substitute for native invalidation stores in the project.

Evidence: [cache trial](regions_cache_test.py), [transition test](regions_cache_transitions.py), [native warmed measurements and authenticated owner entries](../../../build/optimization-lab/round2/regions-cached/cache-measure.json), [cached turn traces](../../../build/optimization-lab/round2/regions-cached/cache-actual-fps.json), [transition observations](../../../build/optimization-lab/round2/regions-cached/cache-transitions.json), [combined final comparison](../../../build/optimization-lab/round2/regions/final-comparison.json). [Canary test](regions_canaries.py) covers564 guard bytes around source program/stack memory at each fixture, with the cached variant labeled as hook-assisted.

**Decision:** retain the compiled program approach as a correct complex-view candidate, but do not promote it this turn. The uncached native implementation regresses basic fixed views slightly; the warmed cache only saves1–2% there and its caller invalidations/scene-specific validity reservation are not integrated. It consumes almost the entire five-bank metadata budget, competing with the parent's reciprocal-table experiment. Neither variant establishes30FPS. No production files or user browser sessions were changed by these trials.
