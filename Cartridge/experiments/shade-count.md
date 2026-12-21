# Floor tone count and performance

Reducing the number of floor tones does not meaningfully improve the current engine's performance. One through four tones use the same lookup-and-copy work. The experimental shading bypass saves only **0.24–0.55% of drawing cycles** at the six matched cameras; it also changes edge rounding during some staged stair-height changes, so it is not a drop-in replacement.

|Setting|Meaning|Drawing cost versus four tones|
|---|---|---|
|0|Uniform floor, shading work bypassed|0.24–0.55% lower|
|1|One flat tone, existing lookup pipeline|Essentially unchanged; 0–0.13% higher|
|2|Two distance tones|Essentially unchanged; 0–0.13% higher|
|3|Three distance tones|Identical in these fixed-camera samples|
|4|Four distance tones, current v45|Reference|

[Actual native frame comparison](../build/shade-count/comparison.png) · [Complete measurements](../build/shade-count/results.json)

I would retain four tones. Fewer tones lose floor-depth cues without a useful speed gain. Even the specialized zero-shading case leaves the two Central Processing turn fixtures near 15 visible FPS. There is no consistent improvement in the actual timed routes.

## Why

The floor ramp is generated ahead of time. During rendering, selecting a tone is a table read, regardless of whether that table contains one color or four. The same number of map cells is written. Fewer tones can remove a mixed-tile shortcut, requiring an extra wall-foot write; this explains the tiny increases in some one- and two-tone cases.

The zero case removes the height/table work from generic floor fills, skips the floor-height guard for uniform opaque floors and stamps the constant wall-foot family directly. This is a deliberately optimized off case rather than merely a flat-looking table. Its native constant-fill helper costs 152 + 8N cycles, versus 256–272 + 40N for N floor bands in the regular helper. The geometry renderer does far more work outside these small floor fills, so the whole-draw saving remains below 0.6% here.

The earlier 35-to-15 FPS turn regression is not proportional to the number of tones. The controlled one-, two-, three- and four-tone trials all remain around 15 FPS in those views. The expensive fallback renderer and the input trajectory remain the larger problem.

## Method and scope

These are diagnostic variants of the exact official v45 cartridge, not new release builds. The four-tone control is byte-identical to v45. Counts one through three change only the 2,048-byte floor-ink table, 112-byte wall-foot table and global checksum. Zero additionally replaces three fixed-size native code regions; every modified byte and cartridge hash is recorded in the [variant manifest](../build/shade-count/variants.json). All routine addresses, projection tables, maps, materials and other gameplay code remain fixed. The base symbol file is used only as an address map, not claimed as authenticated source-debug artifacts for modified ROMs.

Thirty fixed-camera cases cover six views and all five settings, with eight completed world draws per case. The camera does not move, sound emulation stays enabled and geometry mode omits actors and the weapon. The six views are two Central Processing rooms, Nuclear Plant, Hangar's computer room, the doorway-rise and the star-portal room. Actual unhooked LCD captures accompany every case.

Thirty separate unhooked real-time route cases cover two basic rooms and the computer room, with alternating turns and walking. Each lasts 900 native LCD refreshes, about 15.07 seconds; turns alternate every eight refreshes and walking every 60. World-page publication FPS and distinct visible-image FPS are separate fields. Small timing changes can move the camera into different expensive views, so these rates are retained separately from the matched-camera CPU comparisons.

The zero and one-tone images match exactly at all six natural camera poses. Independent native checks validate 168,520 calls across the zero/one fill and wall-foot kernels, with full surrounding memory canaries and balanced stack returns. The optimized constant fill briefly uses two extra stack bytes; it is restricted to this diagnostic geometry experiment. [Native proof](../build/shade-count/constant-native-proof.json) · [Independent image parity](../build/shade-count/independent-image-parity.json)

An additional 15 paired stairwell captures stage the camera height at three positions, each at its natural eye height and four nearby offsets. Eight pairs differ by 8–160 pixels along ceiling/wall boundaries. The zero variant bypasses a guard that otherwise selects the generic contour renderer, exposing different edge rounding. These are synthetic height tests, not physical walking. Consequently, the zero variant's timing is a diagnostic result for the combined bypass, not a measurement of removing shading while preserving every geometry pixel. It has not been promoted to the engine. [Height comparison evidence](../build/shade-count/height-parity.json) · [Largest difference](../build/shade-count/height-parity/comparison-stairs120-offset+2.png)

The zero-shading ROM also boots and turns in the public native emulator; that recording is retained. The production engine, default four-tone setting and existing browser session have not been changed by this experiment. Physical hardware timing is unverified.
