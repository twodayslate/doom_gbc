# Smoother motion between stored cameras

**Glide** is an 8 MiB MBC5 test cartridge based on [Relief](../full-grid/README.md). Six walks across the coarse grid averaged **18.91 visible scene changes per second**, up from 7.84. The longest unchanged view in those walks fell from 318 to 184 ms. The full replay was almost unchanged. These measurements apply to the pinned Fast Play harness. The regular project and web preview are unchanged.

See the [pixel audit](../pixel-audit/README.md) for 123 scenery views with consistent PC sampling and matched foreground visibility.

## What changed

The old lookup could return the same 20 columns for several consecutive camera positions even with a perfect cache hit rate. Glide uses the player's displacement within a shared rectangle to adjust the bearing of each column. A build-time table gives the direction of a point 272 units down the player's ray as seen from the stored camera. The cartridge looks up one of 64 bearings and uses the corresponding record for both the image and sprite occlusion. All 256 headings at the center retain the original bearing selection.

On each 32-unit shared axis the three ranges are 0–9, 10–21 and 22–31, represented by offsets of −11, 0 and +11. Short axes stay centered. Fine samples and incomplete rectangles keep the original lookup. The change applies across the grid, with no position-specific drawing rules. It approximates parallax at one distance. Nearby walls, newly revealed surfaces and crossings between different stored cameras can still jump.

The two fixed high bits of the address and a spare flag describe the axes. A helper at 0x62A8 in bank 255 selects a page through WRAM byte 0xD6DA. Nine 256-byte pages in bank 306 leave 3,540 bytes of aggregate scene storage before fragmentation. The fetch code uses 185 of 192 reserved bytes. The previous control still builds with the same checksum.

For edges, the compiler checks 4 × 4 material samples for each tile across all occurrences of the same span. It chooses horizontal or sloping silhouettes and hardware flips for ceiling, walkway and pool boundaries. A second pass on the five lower rows fits individual column records using spare span entries. It reassigned 157 references. Recesses in the wall rails give a visible motion cue, with continuous hazard stripes and fewer vertical seams over the landing. No extra tile uploads are required for these shapes.

## Results

[Timing trials](times.csv) use PyBoy at Game Boy speed with sound emulation. Scene FPS counts changes in the indexed 160 × 112 background. It excludes the HUD, hardware sprites and changes to palette colors alone. Software actors can still affect the count. Timing runs use no hooks. Separate instrumented runs count hits. Both builds get the same inputs, with small differences in final pose possible. Two combat fixtures reposition existing enemies.

| Trial | Relief | Glide |
|---|---:|---:|
| Six walks across or outside fine strips | 7.84 | 18.91 |
| Same walks, at least 1% of pixels changed | 7.84 | 16.42 |
| Six walks along denser lanes | 14.81 | 14.56 |
| Forward from entry | 27.87 | 28.37 |
| Climb stairs | 24.77 | 24.77 |
| Turn and fire | 30.36 | 30.36 |
| Walk and fire | 21.72 | 21.72 |
| Computer room, turn and fire | 23.39 | 23.39 |
| Zigzag, turn and fire | 21.65 | 21.65 |
| Ledge approach | 13.39 | 13.39 |
| Mixed replay, 1,209 refreshes | 14.92 | 14.97 |
| Replay during directional input | 25.51 | 25.61 |

[Walk results](all-changes.csv) use 80 refreshes per route. Both starts in sector 67 hit geometry and are excluded from both groups as in the earlier analysis. The six coarse walks range from 17.17 to 20.90 FPS on Glide. Across those walks, the mean of the median nearest matching edge distances fell from 4.30 to 1.64 pixels. This metric also responds to changes in detail and visibility. Both runs had 12 jumps affecting at least a quarter of the scene. The longest [moving pause](motion.csv) in the mixed replay stayed at 268 ms. A sustained frame rate everywhere remains unproven.

[Short pixel reversals](all-reversals.csv) are a warning about shimmer. A changed background pixel returned to its old index within five refreshes 3.45% of the time in the coarse control walks and 12.42% on Glide. Genuine moving details can also cause this. A stalled frame never triggers a reversal. See [metric definitions](changes.py).

[Geometry tests](geometry.csv) compare cache selection with fresh traces from the same engine before tile compression. They sample 1,280 seeded positions in initially open rectangular groups over all 256 headings. Material disagreement fell from 8.488% to 7.474%. Mean absolute radial depth error fell from 31.693 to 28.291 world units and the 95th percentile from 120 to 76.

[Eight matched PC views](images.csv) show a small overall improvement. Mean absolute RGB error on a 0–255 scale fell from 24.818 to 24.671 and error after 8 × 8 averaging fell from 18.219 to 17.939. The earlier thin vertical stripe detector flagged 197 pixels before and 162 after, all remaining in the open doorway. The closed door and walkway gained. The upper landing lost green bars but moved farther from the reference colors, as did the computer room. These static poses give identical images for the camera-only change. Use the video to judge movement.

## Experiments

[All 16 builds](summary.csv) separate art from camera changes.

* Arc used four offsets on each axis with 128 angle bins at radii 120, 176 and 224. Arc120 reached 25.88 FPS on coarse walks, with 28.12% quick reversals there and 47.24% on the denser lanes. Depth error rose to 36.005. The extra changes made this a poor choice.
* Center and Even tried 176, 224, 272, 320 and 384 units using the three centered offsets. Even adds half a heading tick. Center272 kept 18.91 FPS with 12.14% reversals before the art changes. Center320 slightly improved depth error and reduced reversals, with fewer substantial changes and an extra large jump. Center272 gave the best balance for this test.
* EdgesOnly retained 7.84 FPS in coarse regions, isolating the source of the large gain. A lower threshold of 0.28 for replacing lower edges squared off a ledge for a negligible RGB gain. Glide uses 1.75. Plain identical rails held the view for up to 285 ms at the bend and 167 ms by the door. Restoring a small recess brought both to 67 ms.

## Verification and reproduction

[CPU checks](verification.txt) compare the cartridge output with an independent reconstruction of the selected rays, tiles, attributes, depths and clips. All 29,628 cached comparisons passed, including 4,586 new displacement and angle cases and five returns from live draws. All 17,312 mapped cells remain covered under the [original door and floor conditions](../full-grid/README.md). The 13 timing trials recorded 1,475 hits in 1,475 draws, including 399 of 399 in the mixed replay, with zero reported overflows. Dynamic states outside the table still use live rendering. Seven elevated-enemy checks passed. ModRetro validated the header, booted the final build and accepted movement, turning and fire. Physical cartridge timing is untested.

From Cartridge, run `./experiments/continuous/run.sh` with the local [split-view prerequisites](../split-view/README.md) and existing PC reference frames. Set `PYTHON` to override the interpreter. The script builds missing controls, then creates the [16 ROMs](SHA256SUMS), tests and media in `build/split-view`. Check with `(cd build/split-view && shasum -a 256 -c ../../experiments/continuous/SHA256SUMS)`.

Open `Glide.gbc` for the experimental build. The silent `continuous.mp4` contains 11 live gameplay trials at one frame per refresh including repeats. Labels give trial averages. Opening the door is a functional check. The stills hide actors except at entry. Use `continuous-pairs.png` for four examples, `continuous-all.png` for all 11 and `continuous-reference.png` for the eight PC comparisons.
