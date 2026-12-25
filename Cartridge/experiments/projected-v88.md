# v88 · Projected textures

[Textured Play video](../build/graphics-v88/final/Textured-Play-v88.mp4) · [Walkway in motion](../build/graphics-v88/final/walkway.mp4) · [Four-way viewer](../build/graphics-v88/final/compare.html) · [Still comparison](../build/graphics-v88/final/texture-views.png)

In the supplied X clip around 00:37–00:40, the floor and ceiling joints track the room as the player turns. The clip provided the visual target. Its implementation was unavailable for verification. [Benj Edwards' BX3D overview](https://www.bxfoundry.com/bx3d/) describes a separate example of using precomputed views and shared tiles on an 8-bit console. This project uses its own code and procedural patterns.

## Selecting a renderer

Fast Play remains the default. At the title press **B** once to select **Textured Play** or twice for **Textured**, then press **Start**. In the game press **Start**, cycle the quality label with **A**, then press **Start** again. The next options are Dithered, Dithered + Color, Geometry Only and Fast Play.

**Textured** keeps the existing wall sampler, fine geometry and sector lighting. It already had precomputed planes. The new projected panel joints replace the older noisy texture fit on the standard deck and ceiling. Other materials, including special floors at liquid edges, retain their existing drawing rules. This improves alignment cues without speeding up the expensive wall and visibility work.

**Textured Play** uses the very same projection tables with the cached renderer. It retains the moving actors, weapon, doors, wall switches, HUD and shoreline contours. The 20 × 28 geometry samples, eight broad wall material groups and simplified wall patterns come from Fast Play. This is the speed/quality compromise. It does not sample every wall texture in the detailed renderer. Fast Play itself keeps its previous four-phase floor.

## Implementation

- The generator projects a 64-unit repeating grid for 64 bearings across a half turn and 32 sub-tile positions. Reversing both coordinates covers the opposite direction. Each of 32 blocks contains a 128-byte dictionary index and 64 views of 160 cells. The two renderers share the same 331,776 bytes already budgeted for the deck.
- The generator fits the strongest joint to each 8 × 8 tile using the perpendicular distance and slope of the projected line. One direction has priority at crossings to avoid drawing false junctions. Only 13 ceiling and 14 floor patterns plus two solid tiles are needed. The CGB reflects these horizontally and vertically.
- During Textured Play those 29 tiles occupy bank 1 IDs 227–255. The HUD, switch and actor slots remain separate. The renderer uses a 160-byte temporary buffer at DE60 in the current render page, then paints only complete slab tiles before wall controls and actors. The foreground palette uses the darker pair of inks. Partial tiles at edges keep their original shading.
- The grid still uses discrete angle and position steps and one dominant joint per tile. Short seams can end early, especially on diagonals. The table uses a nominal flat surface at a fixed camera height. The technique does not increase geometric sampling or pre-render a level.

## Trials

Mean absolute RGB errors are measured against 16 matched PC captures, per color channel in the 0–255 range. Tile error averages the colors within each 8 × 8 block before taking the absolute difference. The first four prototypes used experimental relinks. The release measurements use the Chromatic export.

| Trial | Pixel error | Tile error | Finding |
| --- | ---: | ---: | --- |
| v87 Textured | 26.10 | 22.32 | Existing projected grain |
| 1 | 23.07 | 17.05 | Shared the old texture tables with cached geometry. 13.60 visible updates/s, but distracting mottling |
| 2 | 23.15 | 17.43 | Angle-dependent panel joints. Breaks at crossings and overly bright floors |
| 3 | 23.13 | 17.36 | Explicit crossing tiles produced extra bars at oblique angles |
| 4 | 22.30 | 16.47 | Kept the long seam, lowered foreground brightness, added sparse fasteners |
| v88 Textured | 25.78 | 22.04 | Improved 14 views, unchanged in two |
| v88 Textured Play | 22.30 | 16.47 | Improved 12 views over v87 Textured |
| v88 Fast Play | 22.07 | 16.31 | Same scores as v87 Fast Play |

The seven additional Hangar PC views hide the weapon and actors. The cartridge retains the weapon. Color alone does not measure the continuity of the walkway or movement. Textured Play scored worse than v87 Textured on the walkway (12.99 to 16.43), E1M3, E1M7 and E1M8. The detailed Textured walkway improved slightly to 12.90. The four-way viewer includes all 16 positions.

## Speed and verification

PyBoy ran five movement and combat routes in each of nine maps for up to 300 refreshes per route, with sound emulation off. A changed viewport can include the weapon and enemies. A world update counts a background flip. A held direction can continue after the player hits an obstacle, which can lower the flip count. These numbers are emulator measurements. No hardware timings were taken.

| Renderer | Visible changes/s | While firing | World flips/s | Lowest visible route | Routes below 10 flips/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| v87 Textured | 0.86 | 0.94 | 0.56 | 0.20 | 45 |
| v88 Textured | 0.86 | 0.94 | 0.56 | 0.20 | 45 |
| v88 Textured Play | 13.73 | 13.99 | 11.99 | 9.955 | 9 |
| v88 Fast Play | 14.58 | 14.77 | 12.83 | 10.35 | 7 |

The slowest visible Textured Play route was forward and right on map 6. Its lowest world rate was 2.01 flips/s under forward fire on map 8. The longest unchanged viewport lasted 251 ms. No input queue overflow was observed. Ten updates per second are not guaranteed.

- The official cartridge is 8 MiB with an MBC5 mapper. SHA-256 is `775578e9eec4dbdb2e439747aae1c05c6a850dfe02a0c7c71c2d7f22c059c63f`.
- Checked all 32 table blocks against the ROM. Compared all tile and attribute positions across 36 staged poses with actors hidden. Verified 2,094 projected cells, 28 patterns and all four flip combinations. The remaining cells matched Fast Play.
- Verified the initial status panel in all six settings, all eight key inventories in five gameplay settings, camera preservation, movement and map heading. Fast Play passed its 3,640 tile-pair checks. Both cached modes passed the panel and crossing tests. The ledge actor stayed visible for all 348 moving refreshes in Textured Play and the stationary player took damage.
- The 21.68-second video starts from the title using controller input and records 15 shots. The short side-by-side clip shows two staged approaches and a stationary attack at real speed against v87 Fast Play. Frames are silent and include all repeated LCD refreshes.

## Reproduction

Use the [project build steps](../../README.md) to regenerate the imported data with the updated `tools/deck.py`. Inside `Cartridge`, the comparison needs the previous ROM, local game data and PC captures. The crossing test reads the local geometry fixture from `build/optimization-lab/round4`.

```sh
export PYTHONPATH=experiments/panorama:experiments/scene-tiles:tests:tools
ROM=build/graphics-v88/textured-play-v88.gbc
OUT=build/graphics-v88/final
mkdir -p "$OUT"
python tests/test_cartridge.py --rom "$ROM"
python tests/test_status_panel.py "$ROM" "$OUT/hud" --initial-only
python tests/test_projected_deck.py --rom "$ROM" --wad "$WAD"
python tests/test_fast_colors.py --rom "$ROM" --wad "$WAD" --output "$OUT/colors.json"
python tests/test_fast_panels.py --rom "$ROM" --wad "$WAD" --mode 7 --output "$OUT/projected"
python tests/test_ledge_crossing.py "$ROM" "$OUT" --projected
python tests/record_gameplay.py "$ROM" "$OUT/Textured-Play-v88.mp4" --projected
python tests/compare_fast_views.py --before build/doom-fast-v87.gbc --after "$ROM" --wad "$WAD" --rooms build/source-bsp/pc-reference --out "$OUT" --labels v87 v88 --modes 0 7 --benchmark
```

Use `--modes 0 0` for the detailed comparison and `--modes 5 5` for the Fast Play regression with separate output folders.
