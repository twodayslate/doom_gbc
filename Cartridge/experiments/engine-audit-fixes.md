# Engine audit fixes

The tested candidate is [v43](../build/doom-fixes-v43.gbc), an official native GBC build. **The whole-game 20/30 FPS goal remains unmet.**

ROM SHA-256: `b4db29fef575ca16c87ea390920b060f6b5dc1793d4de25159d4d4238697fdc4`. Exact build receipt, matching symbols, source snapshot and measurements are bound in [final-report.json](../build/fixes-v39/final-report.json). The build input snapshot has 694 files and did not change during compilation.

## Confirmed repairs

- Input uses a dedicated 512-command FIFO and atomic 16-bit sequences. It preserves button levels and short taps rather than overwriting the old 32-entry history. At capacity, it reports an explicit overload and supports restart/title recovery.
- Each consumed 35 Hz command advances movement, weapons, AI, projectiles, movers and reusable-button timing in order. The previous four-tic AI cap and discarded debt are removed. Presentation policy reads the last consumed command.
- Exact actor-scale tables live in ROM. FIFO storage uses only WRAM5; live projectile slots in WRAM4 remain intact.
- Audio and combat stack reductions eliminate the reproduced interrupt overwrite of renderer scratch. Exact sound mixing, voice count and gain policy are preserved. The minimum observed final stack margin is 13 bytes; this is a measured bound, not a proof of every possible game state.
- Dense portal lists use indexed adjacency. Tile comparisons and common audio operations avoid repeated loop overhead without changing their output.
- Certified plain source walls bypass the repeated grid/refinement/portal repair pipeline when the complete field is safe. Movement builds a smaller bearing fan; stationary turning can promote it to a full circle. Openings, detailed walls and uncertain geometry retain the general renderer.
- Geometry mode initializes its door-probe state, avoids unloaded material attributes, invalidates styles across mode changes, and uses the same wall-axis convention as finite source geometry. The final axis fix prevents brightness reversal when changing rendering paths.

## Measured performance

Visible FPS counts changes in the actual 160 x 112 LCD gameplay image, not host emulator speed or merely completed drawing work. Each route lasts 900 native refreshes, about 15.07 seconds. These geometry fixtures hide actors and the weapon and keep sound emulation enabled. The walking route alternates direction every 60 refreshes; the turning oscillation alternates every 8.

|Source room|Route|v38 visible FPS|Final visible FPS|
|---|---|---:|---:|
|depth-nuclear-167|oscillate 8|3.72|3.25|
|depth-nuclear-167|right|2.65|2.92|
|depth-nuclear-167|alternatewalk|1.99|7.23|
|depth-central-24|oscillate 8|10.02|33.78|
|depth-central-24|right|6.64|12.94|
|depth-central-24|alternatewalk|3.72|18.38|
|depth-central-215|oscillate 8|3.78|34.97|
|depth-central-215|right|2.65|12.08|
|depth-central-215|alternatewalk|2.26|14.33|

[Actual PC Doom / before / after comparison](../build/fixes-v39/visual/v43-depth-geometry-pc-before-after.png). PC captures use the same source coordinates and floor+41 eye height; actors/weapon are hidden. Geometry, textures and screenshots come from real renderers. The PC view is scaled to the GBC viewport for comparison.

The narrow Nuclear Plant turning fixture regresses. Its safe full fields remain yaw 155..165; the timed route samples more unsupported portal views after scheduling changes. Fixed-camera fan bytes and coverage were checked independently and match the preceding full-fan version. This result remains in the table.

Complex ordinary scenes still require the general renderer. The retained v40-versus-v38 matrix of 12 long turns ranges roughly 0.46–2.54 visible FPS and loses 5% of pooled images. It is historical coverage, not a fresh v43 route run; matched normal-view CPU measurements on v42 equal v40, and v43 changes only geometry-mode shading. At matched cameras and renderer states, normal draw cost is effectively unchanged at the entrance and about 1-3% lower at the doorway/portal. Those are isolated CPU gains, not a whole-game FPS success.

The remaining architecture work is [documented here](../build/fixes-v39/renderer-next-architecture.md): authoritative source geometry and portal traversal, fewer repeated geometry passes, and rendering that does not block input consumption for seconds. Texture or audio micro-optimizations cannot remove that main cost.

## Validation and limits

- 171 ordinary/staircase camera-and-mode comparisons preserve published world RGB pixels relative to v38. Three diagnostic geometry views pass all 111 independent original-WAD wall-edge checks.
- Native proofs cover 2,000 portal merges, 324,073 finite source rays, 4,547 fan/cache contracts, 130,048 angular memberships and 2,560 helper ABI cases. The final wall-axis oracle uses independent source-plane normals; earlier parity-only tests did not detect the inversion.
- [Final gameplay binding](../build/fixes-v39/gameplay-runtime-v43-binding.json) records fresh IRQ-produced command histories on the final cartridge and links the unchanged gameplay code to the full combat, weapon, 64 short-tap, switching, pause/resume and overflow-recovery checks. Logical timing passes; late physical presentation remains.
- [Final audio/memory binding](../build/fixes-v39/platform/integrated-v43-summary.json) records actual IRQ, PCM waveform, FIFO lineage, memory-bank, scratch and stack checks. Earlier full matrices and 5,120 exact mixer cases are retained alongside it.
- Actual buffer ownership checks reject writes to a pending publication page. A clean boot/Start/A replay also confirmed that the suspected stationary wall flicker was entirely inside the animated weapon footprint; terrain ink and attributes stayed fixed.
- The older staircase semantic test still fails its 93% threshold identically on v38/v39 (3438/3729). Its tile-ID classifier treats every bank 0 tile as a wall even when it contains floor/ceiling pixels. The threshold was not relaxed and this was not claimed as a geometric success; actual displayed pixels and independent contours were checked separately.

The final cartridge also passes all 96 existing wall-edge checks, all 72 elevated-Imp views, all 12 geometry buffer-ownership routes and 160 independently checked wall-axis columns. The recorded public emulator smoke test boots, starts Hangar, fires, turns and walks backward on the exact final ROM. After this build, only README documentation changed; all 582 native inputs remain identical.

## Browser preview

The browser remains on its older paused cartridge. The plugin reports `Browser recording close acknowledgement is UNKNOWN`; its unresolved player/recording state was preserved. Native tests and retained public emulator recordings exercise the new ROM, but do not verify an updated browser export. No physical cartridge was flashed.

