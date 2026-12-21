# Floor depth shading

[v45 cartridge](../build/doom-floor-depth-v45.gbc) · [Original Doom / v43 / v45](../build/floor-depth-v44/floor-before-after-v45.png) · [Staircase comparisons](../build/floor-depth-v44/stairs-before-after-v45.png)

Geometry mode previously used two floor inks separated at a fixed screen row. Portal floors used a single near-floor ink regardless of their height. The new ramp uses four tones, from a dark distant floor to a lighter dithered foreground. Each span uses its actual source floor and the live camera height, including height easing on stairs. The same rule applies throughout the maps.

The projection uses the existing 160 × 112 lens, horizon 56 and eye 41 world units above the camera base. Tone boundaries are perpendicular distances of 128, 256 and 512 world units. A generated 2,048-byte ROM table provides the final ink for each height and four-pixel band. Above-eye entries provide initialized dark background; existing riser and portal geometry still determines the visible faces.

Ordinary flat opaque spans retain their prebuilt row-copy shortcut. Height transitions and portal floors use the shared ramp. A separate 112-byte lookup selects exact wall-foot tiles, preserving the corner between the floor and wall. The change adds 48 resident geometry tiles in VRAM bank zero; the HUD uses bank one. It allocates no additional working RAM and generates no tiles during play.

## Actual performance

The final version costs about **0.5% more at two matched cameras**. The first trial cost about 1.25%; the wall-foot lookup removed most of that overhead. These CPU measurements do not establish whole-game FPS.

The timed turn regression is real and remains unresolved. Small timing changes shift the sampled turn trajectory beyond the narrow range where the plain-room shortcut is certified. Those views run the much slower general renderer. The added floor-fill helper is not being called in these opaque-room cases. The final version preserves the same pictures as the first trial, but the lookup optimization does not restore the old turn trajectory.

|Geometry fixture|Route|v43 visible FPS|v45 visible FPS|
|---|---|---:|---:|
|Nuclear Plant, room 167|Alternating turn|3.25|6.04|
|Nuclear Plant, room 167|Walking|7.23|7.57|
|Central Processing, room 24|Alternating turn|33.78|15.06|
|Central Processing, room 24|Walking|18.38|18.91|
|Central Processing, room 215|Alternating turn|34.97|15.06|
|Central Processing, room 215|Walking|14.33|15.93|

Each route lasts 900 native LCD refreshes, about 15.07 seconds. Turning switches direction every eight refreshes; walking switches every 60. Actors and the weapon are omitted in geometry mode, with sound emulation enabled. FPS counts changes in the real LCD playfield. The whole-game 20/30 FPS target remains unmet.

[Complete v45 route measurements](../build/floor-depth-v44/performance-v45.json) · [Matched camera/yaw diagnosis](../build/fixes-v39/floor-shading-review/matched-yaw-report-v45.json)

A later [controlled zero-through-four-tone experiment](shade-count.md) found essentially identical drawing cost for one through four tones. Even bypassing the shading work entirely saves only 0.24–0.55% at the six tested cameras. The default remains four tones.

## Validation

- The official native build and ROM inspection succeed. ROM SHA-256: `3ebed983e0e111b9fd578144633e39ac11499de35f9f8ccfa4c0570801a2b86d`. The matching symbol hash is `883bdeebca7541e9d0dc3e79b06abd79fe2e97f46e24401c884eae196a80c15d`.
- All 121,883 native floor-fill cases pass, including every signed floor/camera byte pair and bounded write ranges with canaries. All 2,048 table entries match an independent rational plane-intersection calculation.
- All 15,360 native wall-foot selector cases pass, checking every byte-valued foot, every visible column and all three wall shades against the independent oracle. The full map remains intact outside the selected cell.
- All 111 independent original-map geometry-edge checks still pass. Three actual staircase/landing views were inspected alongside v43. Thirty-six normal gameplay camera/mode comparisons preserve world RGB pixels; this change is specific to geometry mode.
- Twelve ordinary geometry views and three basic-room views have identical world RGB pixels between the first v44 trial and the optimized v45 build.
- The public native emulator recording boots v45, starts geometry mode, turns and walks backward. Those genuine frames were inspected. The recording and exact inputs are retained in [public-play-v45.json](../build/floor-depth-v44/public-play-v45.json).

[Native floor proof](../build/fixes-v39/floor-shading-review/report-v45.json) · [Native edge proof](../build/fixes-v39/floor-shading-review/edge-report-v45.json) · [Official build receipt](../build/floor-depth-v44/official-build-v45.json) · [Summary and source binding](../build/floor-depth-v44/final-report-v45.json)

## Browser state

The native test left the paused browser session intact.
