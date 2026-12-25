# Entry hall renderer trials

The [graphics follow-up](GRAPHICS.md) documents the new 90° art trial and its PC comparisons.

The most consistent version for moving around the whole first room is **trim**. The **slide** trial uses much less storage and is faster down the center, but its advantage falls away when the player moves sideways. Keep both as experiments. Neither replaces the v84 release.

[Side-by-side video](comparison.mp4) · [Same-pose comparison](comparison.png) · [Final diagnostic ROM](trim.gbc) · [Build hashes](SHA256SUMS)

This is an independent rendering experiment using the supplied local project and geometry. It does not run the BX3D engine, benchmark an NES or establish how the linked video was made.

## Visible background updates per second

Each entry counts page changes whose **decoded 160 × 112 background** changed, including fine scroll. The counts exclude HUD and hardware sprite movement. A higher page flip rate can hide repeated views. The 32-direction version flipped 34.84 times per second on the turn, yet only 10.75 changes per second reached the background.

| Build | Turn | Forward | Off-center | Diagonal | Walk + turn | Pool turn | Turn + fire | Walk + fire | Mixed route |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [v84](v84.csv) | 30.06 | 14.93 | 14.43 | 15.88 | 26.45 | 18.91 | 22.40 | 10.86 | 12.94 |
| [Previous hybrid](atlas.csv) | 35.04 | 23.89 | 14.43 | 15.88 | 26.45 | 19.16 | 29.86 | 17.38 | 14.03 |
| [32 directions](p32.csv) | 10.75 | 15.43 | 15.43 | 16.52 | 18.77 | 10.70 | 10.70 | 15.75 | 10.57 |
| [64 directions](p64.csv) | 21.50 | 15.43 | 15.43 | 16.52 | 26.88 | 21.15 | 20.66 | 15.75 | 11.26 |
| [Fine center strip](fine.csv) | 21.50 | 31.85 | 15.43 | 17.16 | 26.88 | 21.40 | 20.41 | 25.52 | 12.89 |
| [Strip + scrolling](slide.csv) | 34.84 | 31.85 | 15.43 | 17.16 | 34.56 | 34.09 | 31.11 | 26.06 | 13.98 |
| [Dense room](room.csv) | 34.84 | 29.37 | 29.37 | 26.05 | 34.56 | 34.09 | 31.36 | 23.35 | 15.17 |
| [Lights and seams](lit.csv) | 34.84 | 28.87 | 27.87 | 26.05 | 34.98 | 33.60 | 30.86 | 23.35 | 15.61 |
| [Subtle floor](trim.csv) | 34.84 | 28.87 | 27.87 | 26.05 | 34.98 | 33.60 | 30.86 | 23.35 | 15.61 |

## What changed

1. Project finite map segments offline at 64 bearings per point. Resolve visible floor, ceiling, walls and steps through sector openings. Choose 256 representative column profiles by frequency and weighted material differences. Each ring holds 64 pairs of profile index and approximate wall range. The 32-angle trial samples the same data with larger turns.
2. The initial 16-unit spacing put multiple updates in the same position. Sampling every four units along the center strip worked for a straight walk. It left the walk 36 units to the side at 15.43 updates per second.
3. Draw an extra column and use hardware horizontal scroll to advance two pixels per heading increment. A scanline interrupt holds the HUD still. The 256 heading phases use 64 stored bearings. The first interrupt trial interfered with the input timer guard. The working version allows both interrupts.
4. Sample every eight units in both directions over all 1,744 selected parent cells, for 6,976 camera positions. The simulation still uses continuous in-game movement. The room trial trades some straight-line speed for much better coverage away from the center.
5. The lighting test added lamps and high-contrast diagonal deck seams. The seams made triangles that resembled obstacles. The final trial substitutes faint short marks and less prominent overhead grilles at the same measured cost.

## Limitations

- The new code draws static backgrounds in the opening room of the first map. Outside the selected sectors and during unsupported dynamic states the existing renderer takes over. All eight room tests stayed on the new path. The mixed replay used it on 210 of 372 draws in the final trial.
- Averages hide stalls. In the walk-and-fire trial the longest gap between background changes was 218 ms versus 151 ms in v84. Starting, stopping, position quantization and time spent at rest can all produce holds. The longer replay includes deliberate pauses.
- A 20-column slice spans 112.5 degrees. The live sprite projection remains perspective-based. Pillars and sprites can shift against one another near the edges. The pool edge has visible steps, shadows can break into blocks, and the switch back to the live renderer can change the apparent scale. Decorations are tied to bearing and screen row. Depth uses a coarse angle correction and one representative lower clip per profile.
- Comparing the dense dictionary with its own uncompressed material samples gave 57.17% exact full columns and 3.20% disagreement across the four-pixel bands. These numbers measure compression error only. They say nothing about fidelity to another game.
- Every test ROM is 8,388,608 bytes, MBC5. The final trial consumes roughly 903 kB of internal space for this room, including 892,928 bytes of direction records. It reassigns 40 detailed-view data banks and locks the diagnostic cartridge to Fast Play. Only 48 spare ring slots remain in this layout. The strip trial uses about 252 kB and preserves the other modes. Covering the full game at this density would need a different storage strategy.

## Checks and reproduction

Timing uses the emulated GBC clock at 4,194,304 / 70,224 Hz, sound emulation enabled, with no instrumentation hooks. CSV files include page flips, changed backgrounds, LCD changes including sprites, longest background hold, shots, health, final pose and input overflow. The background check reads both VRAM banks and compares cropped palette indices after tile flips and scroll. It does not count palette-only flashes. A separate instrumented pass reports lookup hits and draws.

Each short trial starts at a fixed pose. The firing trials relocate two live soldiers in memory before startup. The downloadable ROM does not relocate them. Only the mixed route runs from the title through the exit using ordinary controls. Matching input can yield different paths, combat outcomes or health when timing changes. The silent comparison video retains all 970 refreshes of six trials at native speed, including repeats. Each recorded page count was checked against the corresponding timing run.

- [Native lookup sweep](grid-check.log) checks every stored position at one heading and all 256 headings at the entrance per dense build. It checks the intended tiles, attributes, depth, clipping, extra column and scroll request. Matching the records establishes lookup correctness only.
- [Boundary test](boundaries.log) alternates six nearby pairs of points across the western exit, at 64 headings. It compares the first live draw after each hit against v84 with actors hidden. The comparison includes tiles, attributes, depth and clips.
- [Ledge regression](trim-cross.log) exercises six moving routes and an incoming projectile test outside the new room. [Video checks](shots.log) · [Bank allocations](compile.log) · [Geometry](bake.log).
- In the existing Cartridge workspace run `./experiments/panorama/run.sh`. The script needs the v84 ROM and matching symbols, local geometry fixture, sibling scene-tiles and optimization-lab helper code, Chromatic GBDK, PyBoy, NumPy, Pillow and FFmpeg. Set PYTHON to override the default Chromatic interpreter. The script checks the v84 digest before relinking copies. Outputs appear in `build/panorama`.

For the next trial, try sharing unchanging runs of columns between neighboring points and preserving exact depth around openings. Compare storage, background holds, actor alignment and mixed-route speed before expanding coverage.

## 90° framing experiment

Run `python framing.py` in this directory with the same environment as run.sh. Use `measure.py framing`, `check.py framing` and `transition_test.py framing` to repeat the checks. These scripts use the same unmodified base and write to build/panorama.

The previous 20-column panorama covered 112.5°. Storing 80 bearings narrows that span to 90°, consistent with the existing 80-pixel focal distance of the sprite projection at the sides. The panorama still uses equiangular columns, so the projection differs between the middle and the edges. Vertical scale increased from 101 to 116 to compensate for using radial range. A 5/2 pixel pan per yaw tick provides all 256 headings.

Each 128-byte location now stores 40 three-byte pairs. Each pair holds two profile IDs and two four-bit distances. The high half of each ID selects a group of similar profiles. Their individual distance tables share a single 256-byte lookup. The initial fit produced rare errors of 160 world units. A constrained least-squares fit reduced that maximum to 32 with a median of four and a 95th percentile of 16, measured against the four-unit ranges before compression. The host asserts that bound over all 558,080 samples. These figures exclude the error of the approximate angle correction and camera grid.

The geometry-only change recorded 34.84 background updates/s on the turn, 29.86 forward, 29.37 off center, 31.11 turning and firing, 25.52 advancing and firing, and 14.97 on the mixed route. The 7,232 lookup cases and 384 boundary comparisons passed. Quantized depth and a style change on leaving the room remain limitations.
