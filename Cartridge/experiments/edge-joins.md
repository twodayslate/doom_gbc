# Shared surface joins: audit and fixes

The broken stair landing and ledge were engine faults. A finite crossing could
receive the wrong incoming sector, a coarse ray could miss a real wall beside
an open grid cell, and later tile fills could erase a correctly retained edge.
Textures could not reconstruct that missing or overwritten geometry.

## Renderer changes

The renderer now reconstructs ownership from original finite crossings. It uses
the same integer camera origin and emitted ray direction for source surfaces
and opaque walls. Equivalent sectors can share geometry while retaining their
original material, lighting and vertical texture anchor. Imported wall lists
include all finite one-sided candidates beside open cells, with a small halo
covering the measured difference between the coarse marcher and the exact ray.

Partial boundary tiles retain their actual projected intervals. Nearer walls,
ceilings and horizontal floors clip those intervals before composition. Floor
ownership is tracked separately for each four-pixel half; a matching tile ID
does not establish depth. Ordinary texture fills round inward only when every
affected lane still retains its exact edge. Otherwise they keep coarse fallback.

The v29 queue shares the existing forty fragment slots across all columns.
The former two-slot allocation could evict several disjoint edges in one column
even while most slots elsewhere were unused. Within capacity, allocation never evicts an earlier fragment. When a plain-mode
pool fills, dead commands are reclaimed first. A column with fewer than two
fragments may obtain both actual boundaries of one short face from columns
with more than two. Otherwise a strictly nearer face can replace an eligible
farther fragment in its own column. Donation requires an explicit certificate
that the original offer had a coarse fill in that row, the actual matching
coarse tile and palette, and compatible saved-background lineage. Zero-row
and textured offers cannot donate. Surviving fragments in the same cell retain
the proven live background. Stable in-place compaction preserves allocation
order, owner page, pending writer and flags, and recomputes caller indices.
All disjoint fragments in a cell are composed and published together.
Head/link metadata is tagged with its owning render-buffer page.

A separate fine-floor handoff accepts the current background only when both
four-pixel halves prove that every pixel outside the retained face was
successfully written as horizontal scenery. A failed floor publication or
incomplete coverage cannot grant this authority. The existing masks still
protect only pixels whose actual floor depth is nearer than the face.

An explicit wall-writer protocol tracks the clipped span, column, width and
depth. A queued short wall acknowledges that visit. An intervening unregistered
writer conservatively retires affected old background restoration. This fixes
a native counterexample in which an unrelated wall reused the same coarse tile
pattern and was erased by later composition. Pattern equality alone cannot
establish the intervening writer's identity. A consumer on the wrong render
page also cannot clear the original page's pending writer.

Other drawing paths were audited for this protocol. Projected edge stamps
explicitly rebase strictly matching saved backgrounds. Switches, recessed sides
and treads, door blends, flat steps, ceilings and floors either use a different
VRAM bank or tile IDs outside the bank-zero dither-wall range. Fine floors also
record their actual foreground pixels and depth masks. Actors are drawn after
the deferred surface pass. These exclusions are source/data proofs, separate
from the final-ROM runtime checks.

The index and writer metadata occupy 67 bytes of previously unused SRAM1
between the barrel-fuse table and ray epochs. Existing 240-byte fragment fields
and 80-byte floor masks remain. Callers explicitly restore SRAM bank 0 or 3;
the MBC RAM-bank register is write-only and is never used as readable state.

The fixes select surfaces by geometry, depth and ownership. They do not select
a map number, camera position, staircase or named object. All nine maps use the
shared code. Finite capacities, eight-pixel wall sampling and palette sharing
remain architectural limits.

## Evidence

Final compiled candidate: `build/doom-edge-joins-v29.gbc`, 8 MiB, valid CGB-only MBC5 cartridge.
ROM SHA-256: `e44657c6e6e073f884a03c3060654ca2877ecafda6496d43e3bd97147f280dd0`.
Authenticated NOI SHA-256: `c92dee8f7a53d108c3f13165984422b7c6e58fe511ac35efb5983e197a069ac4`.
The 764-file source/test freeze was unchanged after the build. Later documentation
or test-only changes, if any, are listed separately from the compiled artifact.

The independent fixture contains 287 original-Doom cameras in three modes:
861 published views. Its crest diagnostic finds continuous missing contrast
near independently visible lower-wall edges. It is not a percentage of pixels
matching Doom, a polygon-count oracle, or a whole-game usability pass.

The fixture retains blocked and out-of-map cameras. There are 169 cameras with
a legal body footprint at the reference eye, 41 requiring a raised support
eye, 51 blocked cameras and 26 outside finite sectors. Local body clearance
does not prove route reachability. Strict startup failures remain failures;
longer-wait diagnostic runs retain all original pixel predicates and are
reported separately.

The comparison baseline is `doom-shared-planes.gbc`, SHA-256
`647255aed27e505947ce9164ccaa38e8c8e8dd02450891e273b24c7cbcbeaa0c`.
The earlier comparison v27 artifact has SHA-256
`11b46f59d1713e0e99051aad8adfad212bfc4c99af53e625e8cc721495b654ed`.
The immediate v28 predecessor has SHA-256
`dcfe5f5908dd8fb87477031b181ffa3e790071ee573f71b6c46d1b5298bfe6ac`.
Native captures retain untouched 160×112 RGB; enlargements use nearest-neighbor
sampling. Staged cameras and hidden authored Things are recorded as test setup.
Full native playback is checked separately from staged static views.

The literal GBDK native fixtures pass 579 global queue contracts and 682
capacity/background contracts. An intermediate fixture failure is retained:
its scalar record oracle did not yet include the narrowly proved fine-background
grant. The corrected oracle retains the original floor-mask cases, with 320
independent literal old/new mask parity cases. This is an ownership-expectation
change, not a reduced depth-mask requirement.

On the authenticated whole-game ROM, all 861 linked-list observations had zero
structural errors; their hooked and unhooked BG and screen RGB were identical.
The longest list was eleven fragments; the queue reached its forty-slot limit.
Thirty-three finite-hit cases made 730 exact commits, and nine retry cases made
312 calls, with all 42 instrumented/uninstrumented RGB pairs equal.

The difficult M5 view retains 37 actual fragments and publishes 34 distinct
hardware cells. The published tile, attribute and pixel bytes match front VRAM;
pixels outside the eligible face union remain intact. Five nearby poses in all
three modes were also captured and visually inspected. Partial red material
still maps to the existing gray support palette: the removed red spill is not
a claim of faithful red hue preservation. All 17 selected textured targets are
bit-identical to v28. The separately staged-live M9 capacity targets restore case231's six missing
samples and case246's six newly lost samples in color and gray. Raw hazardous-floor
fixture views can die during settling; their figures must not be used as live
geometry evidence without checking actual game mode and health. Case246 retains
three isolated corner-sampling misses already present in v27.

The strict 24-view riser check passes. The 48-view shore check retains its strict
180-refresh startup failure; a separately labelled 900-refresh readiness diagnostic
passes all original scene predicates. The same longer-wait stair diagnostic finds
81 continuous landing rows per plain mode, with all landing objects hidden in
15 lower views, 21 visible corpse checks, and isolated turn samples. The original
artifact suite still rejects one M5 view through its legacy tile-ID classifier;
actual RGB captures show four steps, including the top composite tile. The
original walking test also fails in all three modes: the displayed front page
still has floor height16 after ascent when actual support is56. Independent M2/M9
ceiling, M9 pillar and M5 ceiling-seam families pass their original assertions.

Bounded native safety checks cover 24 view/mode combinations over 8,400 LCD
refreshes, plus six cache/overlay cases over 1,680 refreshes. The first18 cases
retain their natural actor or explicitly staged lease setup. Six M9 stress views
require disclosed actor hiding and held health to avoid dying on damaging floors.
All 848 reserve returns, 243 compactions, 1,827 real PCM interrupts inside the
helper, 170 actual mask resets and observed memory/bank/owner guards pass. The
minimum measured stack margin is13 bytes; this is sampled safety, not a proof
for every execution path.

Native public playback covers a recorded930-refresh boot, start, forward,
turn/fire and release sequence. All returned contact sheets were visually
reviewed; a pinned recorded turn interval has verified endpoints and complete
recorded controller delivery. Long unchanged frames and delayed view response
remain. This playback fails playable acceptance, and its temporary session is
closed. The user's paused browser session is preserved.

The raw full861 survey produced88 flags, including two new case232 flags.
Actual saved native state revealed20 dead/nonplaying v29 views: the helper held
health during two page flips but released it during the final120 settling ticks.
Raw death-screen frames remain recorded and cannot establish scenery parity.
Both unchanged ROMs were therefore rerun with exactly the same disclosed HP100
staging continued through final settling. All861 views per ROM remained alive
and playing. The original crest predicates and tolerances were unchanged.

The controlled comparison has86 flagged views in both v27 and v29, with exactly
the same flag set: three reference-eye views out of507, no raised-support flags
out of123, fifteen blocked synthetic views and68 outside bounded sectors.
Individual missing samples change1697→1695: one legal M2 camera gains a second
isolated miss in each plain mode, and four isolated gray misses disappear in
an M7 camera. There is no continuous missing-edge increase in this fixture.
The six controlled231/232/246 comparisons were visually inspected: their missing
counts remain0/1/3 respectively in both plain modes. The corrected health staging
is now in the permanent test helper; its two-line postbuild test-only change
and this documentation update are listed in the final source manifest. Compiled
engine inputs and the inspected cartridge are unchanged.

This is a bounded fixture result. It does not establish that every game frame
is understandable or that all remaining visual issues are fixed.

## Bounded behavior and acceptance

The shared pool is finite. A full forty-slot queue retains ordinary coarse
fallback; that can lose an accepted edge refinement when a later coarse write
changes its background. The native full-capacity counterexample is retained
as a documented limitation, not counted as a preservation pass. Unregistered
writers can also conservatively retire an older refinement rather than risk
erasing newer geometry. Neither behavior is a claim of perfect surface parity.

The adaptive contrast helper changes only an actual partial wall face when its
two-row colors blend into the support. It uses exact current world, gray and
registered leased palettes, leaves unknown actor overlays unchanged, and keeps
the same geometry and foreground masks. Whole-tile boundaries bypass it. A
prototype that added a separate band below an aligned crest was rejected because
it introduced an artificial line inside the wall.

Performance and publication latency remain independent acceptance requirements.
Static geometry improvements do not establish responsive movement or 20, 24 or
30 FPS. Native timing counts changed published playfields at emulated CGB speed;
it is not host throughput, input ticks or actor animation. Physical Chromatic
timing remains unverified. Existing user browser state is preserved while the
candidate has not passed full playable acceptance.

The strict startup and stair-walk publication timing failures remain. Basic
Hangar turns measure2.78/2.88 FPS and M5 turns3.11/3.13 FPS, compared with roughly
14–17 FPS for the older shared-planes baseline. A more complex actor-free pool
camera measures0.50 FPS textured and0.60 FPS plain. These are changed published
playfields per emulated LCD second; no20/24/30 FPS target is met. The CGB is
already running in double-speed CPU mode. This candidate is not promoted as a
playable replacement.

Known legal-view limits include gray M2 narrow openings (cases21/57) that need
finer visibility sampling, and textured M9 case287's aligned low-contrast crest.
An eight-pixel center ray cannot correctly assign every four-pixel half beside
a corner. Blindly copying a center-ray span into a half-column was rejected
because it paints through finite walls. Artificial crest bands were likewise
rejected. Source/depth-aware subdivision and a faster publication path remain
necessary for a broader improvement.

## Retained reports

- `build/edge-join-audit/v29-validation.json`: final acceptance and limitations.
- `build/edge-join-audit/v29-generic-renderer-validation.json`: raw and controlled861,
  global list observations, finite hits and retry lifecycles.
- `build/edge-join-audit/v29-boundary-validation-summary.json`: actual publication,
  shore/riser and compiled material/audio/source bindings.
- `build/edge-join-audit/native-safety-v29-summary.json`: bounded native PCM/memory checks.
- `build/edge-join-audit/native-v29-public-playback.json`: failed responsiveness playback.
- `build/edge-join-audit/final-comparison-v29-diagnostic/`: cumulative native before/after.
- `build/edge-join-audit/v29-controlled-v27-pairs/`: six live controlled M9 pairs.
- `build/edge-join-audit/v29-source-final.json`: explicit postbuild documentation/test delta.

## Reproduce

Use the plugin Python environment with PyBoy, NumPy and Pillow from `Cartridge`,
with the same shareware `doom1.wad`. The broad audit exits nonzero if strict
startup or visible crest failures remain. Do not silently increase its timeout.

```sh
python tests/test_surface_joins.py --rom build/doom-edge-joins-v29.gbc --wad /path/to/doom1.wad --fixture tests/fixtures/pc-surface-joins.npz --report build/edge-join-audit/survey.json
python tests/test_stairwell_depth.py --rom build/doom-edge-joins-v29.gbc --wad /path/to/doom1.wad
python tests/test_shore_visibility.py --rom build/doom-edge-joins-v29.gbc --wad /path/to/doom1.wad
python tests/test_shore_risers.py --rom build/doom-edge-joins-v29.gbc --wad /path/to/doom1.wad
python tests/benchmark_plane_turn.py --rom build/doom-edge-joins-v29.gbc --wad /path/to/doom1.wad --frames 600 --report build/edge-join-audit/performance.json
```

## Original Doom comparison screenshots

The final v29 comparison sheets now include a third column captured from the
original Doom software renderer at the same map coordinates, facing direction
and eye height. All seven poses in both GBC ROMs were rechecked: fresh native RGB
matches all fourteen retained color-mode frames exactly, and their published
floor heights match the original renderer's containing sector floor. All original
GBC PNGs remain untouched. The earlier two-column sheets are retained as
`before-after-mode{0,1,3}-gbc-only.png`.

Original Doom full 320x200 screenshots and 320x168 viewport crops are retained
under `build/edge-join-audit/final-comparison-v29-diagnostic/original-doom/`.
The sheets enlarge the original viewport uniformly by2 and GBC frames by3,
preserving each source pixel. Only scene-object skill flags in a separate IWAD
copy are cleared to match the staged GBC views; original geometry and artwork
are retained. The original Doom gun remains visible. Renderer, IWAD, capture
logs and PNG hashes are recorded in `comparison-with-original.json`.

Regenerate these additions without rebuilding or changing a ROM:

```sh
python experiments/add-original-doom-comparisons.py --comparison-dir build/edge-join-audit/final-comparison-v29-diagnostic --wad /path/to/doom1.wad --reference-executable /path/to/instrumented/doomgeneric
```
