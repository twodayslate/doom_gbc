# Doorway walls and the Phobos Lab star

The reported scenes are E1M7 `(400, -248, 88)` and the reverse doorway
`(56, -464, 152)`, plus E1M5 `(-760, 1240, 192)` and `(-776, 1352, 192)`.
Coordinates and eye height are matched to the original Doom software renderer.
Native screenshots retain the actual 160 × 112 viewport pixels.

## Independent baseline diagnosis

`tests/test_wall_straightness.py` intersects the original IWAD linedefs and
projects the original floor and ceiling heights. It checks the original finite
wall segments separately, so a real room corner cannot be mistaken for a bent
wall. Painter output and the final displayed pixels are measured separately.

In the v29 baseline, 96 painter edge measurements across six camera poses and
three modes pass, with a maximum error of 1.515 native pixels and no direction
reversals. All 18 hooked/unhooked full LCD frames are identical. However, 44 of
48 plain-mode floor color measurements exceed the two-pixel extension limit:
the wall's palette colors pixels three to seven rows beyond the actual wall.
All ten horizontal trim checks fail the separate rail consistency guard.
Ceiling and textured RGB classifiers have explicitly limited coverage; the
painter measurements do not substitute for final color verification.

The panel rail shader separately quantizes its starting V, per-row stride, and
joint lookup. A real seam can therefore jump backward or disappear between
adjacent columns despite an accurate wall silhouette. An isolated SM83 probe
checks the replacement three-bit remainder calculation against independent
division for all 24,320 stride/phase combinations.

The E1M5 star is actual concave sector geometry: ten original edges surrounding
sector 56. All ten edges survive import. Its red `FLOOR6_1` paving previously
became the same generic gray plane class as the surrounding stone. The source
chroma classifier restores a distinct red class without selecting a map,
sector number, or decorative shape. It identifies three red sectors across the
nine maps. Canonical sector aliases and finite edge counts remain unchanged.

At the distant camera, the original star is only about three native scanlines
deep. Whole eight-pixel floor rows can erase it even with the right color.
Closer views and distant views must therefore both be inspected.

## Reproduction and limits

`experiments/capture-wall-portal-fixes.py` verifies the retained v29 screenshot
hashes before comparing a candidate. Then
`experiments/add-original-doom-comparisons.py` adds the real Doom reference
column. Any 900-refresh startup wait is explicitly diagnostic, not a passed
readiness or performance requirement. Actor hiding and fixed cameras are
capture setup; the ROM geometry and rendered pixels are not edited.

The native fragment contract probe includes both boundaries of tall room
walls in modes 1 and 3, at widths one, two and four. It verifies that pixels
outside the true wall interval retain their saved background. Its current
585 checks pass. Whole-game visual, audio, stack and performance validation
remain separate from this isolated probe.

The sound-enabled actor-free v29 timing baseline is retained in
`build/wall-portal-audit/performance-before.json`: doorway turns are
0.50–0.83 published FPS, portal turns 0.50–0.66, and Hangar entrance turns
1.33–2.82. These rates remain unacceptable; visual repairs alone do not meet
the earlier performance targets.

## Combined v33 trial: remaining failures are not waived

The official v33 ROM is `build/doom-wall-portal-v33.gbc`, SHA-256
`baa5d76f951aca669004c00e3a6168b67d6b982a2f8b9d29eb58efe072d48d67`.
Its header and 8 MiB size were independently inspected. The native adapter
passes 190 panel/queue contracts, including the actual BANKED panel to
unbanked queue-core ABI. The full straightness oracle reports 96/96 painter
edges and 10/10 rails passing; all 18 hooked/unhooked LCD frames match.
Final floor color-contiguity failures improve from 44/48 to 10/48. Those ten
are still failures: tracing finds inconsistent dark floor shading at the
same scanline in the same original sector. Ceiling color patches extending
two to five pixels beyond the true wall are also still present. Correct
projected coordinates do not by themselves certify the final picture.

The close ceiling star is visible, but its distant ceiling and portions of
the textured ceiling are rejected by an overly narrow resident-tile check.
Red side-wall stipples are separately traced to authentic `REDWALL1` lower
faces whose coarse footprint needs the same finite concave bounds. These
are pending fixes, not acceptable visual results.

All 21 v33 native captures and their actual original Doom columns are in
`build/wall-portal-audit/v33-comparisons`. The timing trial remains poor:
`performance-comparison-v33.json` records 70 changed frames over 4,320 LCD
refreshes, versus 83 in v29. It does not meet the requested frame rate.

## Verified v35 result

The official native build is `build/doom-wall-portal-v35.gbc`, SHA-256
`7fcd5147cfcb4dceac30e6501368dfbb5913e2ecc689336d432a8d276f25ea49`.
Independent ROM inspection validates its 8 MiB GBC-only MBC5 cartridge header.
The matching NOI hash is
`134a93c87ad8db417eeb9a0447945f9c343e3678103348f916943f1317cbdc4a`.
`build/wall-portal-audit/source-v35.json` preserves the pre-build inputs:
772 files, tree hash
`b276c05ed495d4700f5d6772c7c61a53029b01daaf9774a72c637d9343dfc81b`.
This result section was added after the build; it is not part of that freeze.

The shared renderer now retains both partial boundaries of plain walls,
restores their actual saved backgrounds, and preserves ownership when a later
ceiling writer completes a span. Above-eye floors are rejected before they
can paint over a visible lower floor. Horizontal panel rails retain fractional
V phase across strips. These fixes operate on surface intervals and source
heights; no doorway camera or map number selects them.

The star uses the original ten-edge concave sector, including the surrounding
raised gray platform and the ceiling's source light boundary. Fine four-pixel
half-column masks preserve the finite concavity. Source-red floor classification,
a separately leased palette, matching actual-color contrast tables, and dark
lower-face shading distinguish the red top from the vertical side. The lower
face rule requires an actual raised red neighbor and a dim source sector;
goggles, upper faces, panels, and unrelated materials retain their prior shade.
Monochrome mode gives the feature a brighter gray without changing neutral inks.

The unchanged final wall guard passes 96/96 finite silhouettes across six poses
and three modes, maximum error 1.515 native pixels. All 48 plain floor RGB
extension checks pass at the existing two-row limit, compared with 44 failures
in v29. All ten authored rails pass, maximum error 0.604 pixels. The separate
ceiling guard checks 1,624 eligible pixels with zero background-color mismatches;
the same mask found 86 mismatches in v33. All 18 wall and 12 ceiling observer
captures match their unhooked full LCD frames exactly. Final wall-camera RGB
and emitted masks also match the already-correct v34 outputs exactly.
See `build/wall-portal-audit/wall-quality-before-after-v35.json`.

The star's independent source-polygon observer retains all ten edges in both
poses. Floor and ceiling masks are identical across modes 0, 1, and 3 and each
is connected. Pixel-center geometry overlap is 85.0% floor / 87.2% ceiling near,
71.9% / 69.7% far. Every feature pixel is within two horizontal and one vertical
native pixels of the independent projection. These are local geometry-mask
measurements, not whole-frame similarity to original Doom. The observers alter
zero displayed RGB pixels. The distant floor star is only four pixels tall.
See `build/edge-join-audit/star-portal-diagnosis/semantic-v35/`.

The sound-enabled runtime probe drives six cases for 240 LCD refreshes each.
All stack, source-copy, queue ownership, scratch lifetime, and actual-palette
contrast checks pass: 31,515 extended PCM interrupts and 787 contrast oracle
checks, minimum observed SP `0xCEEB`, 31 bytes above the protected renderer.
The tested ROM remains byte-identical. This is a bounded six-case stress test,
not a claim that every game state has been exercised.
See `build/wall-portal-audit/runtime-v35.json`.

All 21 native before/after captures and genuine original Doom reference columns
are in `build/wall-portal-audit/v35-comparisons/`. The original reference uses the
original software renderer through the instrumented DoomGeneric port and the
same shareware IWAD. Native viewport pixels remain untouched. Expected native
strip stair-stepping and four-color texture quantization remain; textured RGB
is explicitly excluded from exact color acceptance.

Performance remains unacceptable. The same 12 sound-enabled, actor-free turn
trials produce 0.33–2.16 FPS in v35, versus 0.50–2.16 in v34. Total changed
frames over 4,320 LCD refreshes are 83 in v29, 71 in v34, and 69 in v35.
Two v35 trials lose one frame relative to v34; ten are unchanged. The worst
hold is 173 refreshes, approximately 2.90 seconds. These visual fixes do not
meet any earlier 20/24/30 FPS target or establish acceptable live gameplay.
See `build/wall-portal-audit/performance-comparison-v35.json`.

The public native clean-boot recording reaches the title, starts a new game,
and visibly turns right. Forward movement was not established by its 180-refresh
input interval. A suspected stationary wall change was rejected by the retained
pixels: both v29 and v35 have zero changed world pixels at frames 1202, 1502,
and 1802; the saved public recording changes only the normal HUD face.
See `public-play-v35.json` and `idle-regression-v29-v35.json` in the audit folder.

A separate official browser export is open at the title screen in Codex's
built-in browser. Its ROM hash is
`10b557b821e57c173b618de1d51a27596cdc93324fdca8a51e321fb1d0d46cbf`.
It differs from the inspected native ROM at exactly six bytes: the four-byte
`_save_signature` authenticated at 0x026D–0x0270 by the native symbols, and the
two-byte global checksum. All executable and asset bytes are identical.
Its header was separately inspected. The old user preview was not reloaded,
and no physical cartridge was installed or flashed.
See `build/wall-portal-audit/web-export-v35.json`.
