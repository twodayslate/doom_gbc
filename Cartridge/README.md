# DOOM GBC

A native Game Boy Color adaptation of **Knee-Deep in the Dead**. The cartridge contains all nine shareware maps, including Military Base. It boots directly in a CGB emulator or from a compatible flash cartridge.

See the [source checkout instructions](../README.md) for the first build. This development log also links to local build outputs, reference captures and older experiments. Those files stay on the machine that produced them.

## Shared Tiles, v90

Press **Start** for Shared Tiles on a fresh boot. **B** at the title or **A** on the map cycles through Shared Tiles, Textured Play, Textured, Dithered, Dithered + Color, Geometry Only and Fast Play. The ROM works without a host, controller recording or precomputed route.

The [native mode](plugins/phobos/engine/src/states/shared_cells.c) projects 20 columns, then matches the resulting walls, floors, steps and ceilings to the 240 patterns and five base palettes adapted from the [Hangar video](experiments/tile-lab/README.md#host-assisted-hangar-replay). It preserves tile flips, sector lighting and the live panel and foreground passes. The [desktop player](experiments/tile-lab/README.md#play-the-hangar-projection-interactively) computes the video’s finer projection for interactive E1M1. It uses the current camera and moving sectors. Only the recorded video can use future frames for smoothing.

The [live strip comparison](experiments/tile-lab/relay/README.md) tests 20 and 40 live rays against the [160-column cache](experiments/tile-lab/wide/README.md). It includes matched PC views, replay coverage, input timings, a smaller lookup table and checks on every mission. The linked experiments leave the standard build unchanged.

### Cartridge layout

The atlas and base palettes occupy 3,880 bytes in MBC5 bank 498. The E1M6 surface directory moved to bank 499. Both banks are reserved from PCM overflow. Bank 249 holds a 4,352-byte lookup of final tile and attribute pairs. A separate 6,144-byte table serves as the offline test reference. The [generator](experiments/tile-lab/native.py) matches projected patterns to the shared library in advance. All four generated includes are tracked. Normal builds need no tile training or replay files.

The world and HUD share physical palette assignments. Steel uses slot 2, blue uses 3 and the neutral ramp uses 5. The keycard can use the blue ramp's fourth ink because the native material table leaves that ink free. A dark panel inset moved from tile 87 to 226 in VRAM bank 1. The foreground compositor restores borrowed bank-zero tiles from the same backing data used at startup.

### Wider projection

The [column experiments](experiments/tile-lab/wide/README.md) compare the live renderer with 20, 40, 80 and 160 precomputed columns. The additional build step produces two 8 MiB cartridges with the existing Shared Tiles controls. The 160-column projection with a 20-ray fallback averaged 20.57 FPS over a continuous opening test. Using a 40-ray fallback averaged 16.44 FPS and dropped to 7.17 FPS during an uncached walk. The standard GB Studio export keeps the live renderer.

### Surface detail

The [surface tests](experiments/tile-lab/finish/README.md) compare the default renderer with the previous live cartridge and two separate reference images per camera. The new material lookup uses 92 repurposed pattern slots for door runners, stair edges, equipment and wall panels. The largest improvements in motion are on the staircase and walkway. The renderer still projects 20 columns.

### Previous live renderer update

The [movement and shading measurements](experiments/tile-lab/lanes/README.md) compare the preceding default with its earlier live build. Turning improved from 22.90 to 24.69 world FPS in PyBoy. Walking and climbing averaged 13.94 and 12.34 over the first 150 refreshes. Five-second averages of 8.36 and 7.57 include over two seconds stationary against a wall. The updated tile writer also passed checks across all nine maps. The earlier v90 results below describe the initial release.

### Original v90 results

The original 8 MiB CGB build passed 45 PyBoy movement and combat trials, five routes per mission with 300 LCD refreshes each. [Measured routes](experiments/shared-v90/routes.csv) and [matched view errors](experiments/shared-v90/views.csv) include the v89 Textured Play baseline. The tests used the same nearby encounter on each map with emulator audio output disabled. These figures measure the native ROM. No physical cartridge was timed.

| Metric | Textured Play v89 | Shared Tiles v90 |
| --- | ---: | ---: |
| Visible updates per second | 12.86 | 11.46 |
| World redraws per second | 11.16 | 9.82 |
| Slowest route, visible updates per second | 8.96 | 8.16 |
| Routes below 10 visible updates per second | 1 | 9 |
| Mean absolute RGB error across 16 PC comparisons, lower is better | 21.99 | 22.28 |

The extra material pass costs time. Nine routes missed the 10 FPS target. The largest color regression was the E1M4 start. Eight of the 16 views improved, including the entrance and foot of the stairs. The first trial tinted empty key sockets and made the blue card green. Restoring the palette assignments and room lighting fixed the inventory checks and brought mean RGB error down from 24.29.

The [atlas test](tests/test_shared_tiles.py) verified 252 complete maps and 60,240 resident patterns over 251 page swaps. It also deliberately lent all 171 eligible bank-zero tiles to the foreground and verified their restoration. Other tests covered title and map switching on all nine missions, key inventories, turns, firing, panel activation, ledge visibility and projection. The [interactive test](tests/test_shared_play.py) verified free movement, firing, 29 new views and restoration of native lighting when returning to Textured Play.

From this directory, with a matching debug build and a local IWAD, run the following checks.

```sh
python tests/test_shared_tiles.py --rom build/doom.gbc
python tests/test_shared_play.py --rom build/doom.gbc --wad "$WAD"
python tests/test_cartridge.py --rom build/doom.gbc
python tests/test_geometry_quality.py --rom build/doom.gbc
```

## Shared wall tiles, v89

[8 MiB cartridge](build/graphics-v89/textured-play-v89.gbc) · [Gameplay](build/graphics-v89/final/Textured-Play-v89.mp4) · [16 views](build/graphics-v89/final/compare.html) · [Five trials and results](experiments/wall-views-v89.md)

Press **B** once at the title for **Textured Play**, then **Start**. Wall panels now use a shared library of 64 tiles selected by direction, distance, surface and hit position. This adapts the tile-sharing idea from the [BX3D demonstration](https://www.bxfoundry.com/bx3d/) in Phobos. Across 16 poses, average color error fell 1.4%. Across 45 routes, visible updates fell from 13.73 to 12.86 per second. Fast Play was the default in v89.

### Complete Hangar replay

[Full video with chapter markers](build/hangar-full/Hangar.mp4) · [Controller sequence and recorder](tests/record_hangar.py)

The v89 Textured Play run starts at the first visible level frame and ends with the completed tally. It includes the armor staircase in both directions, two computer-room soldiers, the corridor and walkway fights, the courtyard, the shotgun, the timed lift and the last enemy near the exit. The game reports **100% kills (6/6), 29% items, 100% secrets (3/3)** and a time of 2:14. The 2:27 recording retains all 8,765 LCD refreshes through the results screen. Each frame is enlarged sixfold. The mixer routes only the effects channel to the recording.

Reproduce from this directory with the pinned local v89 ROM, PyBoy 2.7.0, NumPy and FFmpeg. The script boots from memory, supplies controller input and checks the six deaths, armor pickup, shotgun and final tally. It never reads a save or changes any actor placements. The [host-assisted replay](experiments/tile-lab/README.md#host-assisted-hangar-replay) uses the same controller sequence with externally supplied shared-tile backgrounds. The original v89 recording above runs entirely from the cartridge.

```sh
python3 tests/record_hangar.py build/graphics-v89/textured-play-v89.gbc build/hangar-full/Hangar.mp4
```

## Projected textures, v88

[8 MiB cartridge](build/graphics-v88/textured-play-v88.gbc) · [Gameplay](build/graphics-v88/final/Textured-Play-v88.mp4) · [Walkway comparison](build/graphics-v88/final/walkway.mp4) · [16 scenes](build/graphics-v88/final/compare.html) · [Tests and results](experiments/projected-v88.md)

Press **B** once at the title for **Textured Play** or twice for **Textured**. Both use the same precomputed floor and ceiling projections. Textured Play combines them with Fast Play’s simplified walls and averaged 13.73 visible updates/s and 11.99 background redraws/s over 45 emulator routes. Textured retains detailed walls and remains slow.

## Fast Play floor perspective and edges, v87

[8 MiB cartridge](build/graphics-v87/fast-play-v87.gbc) · [Walkway before and after](build/graphics-v87/final/walkway.mp4) · [Gameplay](build/graphics-v87/final/Hangar-v87.mp4) · [Compare PC, v86 and v87](build/graphics-v87/final/compare.html) · [Trials and measurements](experiments/relief-v87.md)

Press **Start** to play. The brown path has sloped edges against toxic liquid. Floor seams advance as you move. Across 45 emulator routes the viewport changed 14.65 times per second on average and the world background updated 12.90 times per second.

## Fast Play textures and controls, v86

[8 MiB cartridge](build/graphics-v86/fast-play-v86.gbc) · [Watch gameplay](build/graphics-v86/final/Hangar-v86.mp4) · [Compare PC, v85 and v86](build/graphics-v86/final/compare.html) · [Switches in use](build/graphics-v86/final/controls.png) · [Measurements and tests](experiments/textures-v86.md)

Press **Start** to play and **B** near a switch to use it. Look for recessed metalwork, door rails, blue equipment cabinets, darker stone and a red control on the barrier at the start of map 8. Large switches have a moving handle and a status light.

Mean absolute color error fell from 25.27 to 22.62 across 16 comparisons with PC captures. Thirteen improved. The entrance lights, open shutter and start of map 6 still need work. Average visible updates per second fell from 15.24 to 14.88 over the 45 PyBoy routes.

## Fast Play lighting and perspective, v85

[8 MiB cartridge](build/graphics-v85/fast-play-v85.gbc) · [Watch gameplay](build/graphics-v85/final/Hangar-v85.mp4) · [Hangar comparisons](build/graphics-v85/final/hangar.png) · [All nine map starts](build/graphics-v85/final/episode.png) · [Measurements](experiments/graphics-v85.md)

Press **Start** for Fast Play. Metal panels, stair edges, water and toxic liquid have new colors and patterns. Neutral surfaces brighten in well-lit sectors. Fine lines on the nearest floor and ceiling tiles suggest depth without drawing over steps or shorelines.

Across 16 matched views, average per-channel error fell from 30.71 to 25.27. In 45 movement and combat runs, visible updates averaged 15.24 per second in PyBoy, down from 15.38 in v84. The biggest remaining problems include missing wall details at the start of map 8 and coarse diagonals.

## Fast Play ledge visibility, v84

[Download the 8 MiB cartridge](build/doom-fast-v84.gbc) · [Browser export](build/web-v84.zip) · [Compare with PC Doom](build/height-v84/comparison.png) · [Watch the crossing](build/height-v84/crossing.mp4) · [Test report](build/height-v84/README.md)

Press **Start** to play with Fast Play selected. At the brown zigzag walkway in Hangar, look up and left. The imp is visible from the approach and can throw fireballs from the platform. A thin line marks the exposed top of tall ledges.

Fast Play now loads nearby terrain with elevated sight lines in mind across all nine maps. Over six short approaches in the emulator, the imp was visible on 348 of 348 display refreshes, up from 95. Both versions averaged 15.38 visible updates per second across 45 movement and combat tests.

## Fast Play performance, v83

[Download the 8 MiB cartridge](build/doom-fast-v83.gbc) · [Browser export](build/web-v83.zip) · [Gameplay with sound](build/response-v83/fast-play-v83.mp4) · [Compare two fights](build/response-v83/comparison.mp4) · [Test report](build/response-v83/README.md)

Press **Start** to play. Use the D-pad to move and turn, **A** to fire, **B** to interact, **Select** to cycle weapons and **Start** to toggle the map.

Fast Play now reads ahead in the map directory, caches sprite poses and fits more simulation work into the wait for the next display refresh. In PyBoy, 37 of 45 routes improved, four were unchanged and four slowed down. Visible updates averaged **15.4 FPS** across these runs, with **29.6 FPS** turning at the first spawn. First visible turn response stayed at 117 ms in the median test. One map 8 stress run fell to 9.78 FPS. The 20 FPS combat target remains open.

## Fast Play performance and depth, v82

[Download the 8 MiB cartridge](build/doom-fast-v82.gbc) · [Browser export](build/web-v82.zip) · [Gameplay with sound](build/depth-v82/fast-play-v82.mp4) · [Compare two fights](build/depth-v82/comparison.mp4) · [Test report](build/depth-v82/README.md)

Press **Start** to play. Use the D-pad to move and turn, **A** to fire, **B** to interact, **Select** to cycle weapons and **Start** to toggle the map.

The new Fast Play renderer distinguishes [stair treads from risers](build/depth-v82/materials.png) and [dry walkways from liquid](build/depth-v82/surfaces.png). [Three encounters](build/depth-v82/encounters.png) show the new backgrounds behind live enemies.

In PyBoy, 43 of 45 route averages improved. Fast Play averaged **14.90 visible FPS** in movement and combat, and **29.57** turning at the first spawn. The lowest regular run was 11.15 FPS. Varying the start time exposed one map 8 fight below 10 FPS and three 301 ms pauses on map 6. The 20 FPS combat target remains open.

## Fast Play textures, v81

[Download the 8 MiB cartridge](build/doom-fast-v81.gbc) · [Browser export](build/web-v81.zip) · [Watch before and after](build/materials-v81/comparison.mp4) · [Compare the artwork](build/materials-v81/materials.png) · [Test report](build/materials-v81/README.md)

Press **Start** for Fast Play. Doors have broad hazard stripes and steel ribs. Computer racks have recessed screens and vents. Stair edges cast a thin shadow, and metal walls and floors have different surface patterns. These changes apply across all nine maps. The separate Textured setting is unchanged.

The opening turn averaged **29.47 visible FPS**. Across 45 short combat and movement runs in the emulator, Fast Play averaged **14.25 visible FPS**, the same as v80. Use the D-pad to move and turn, **A** to shoot, **B** to interact, **Select** to cycle weapons and **Start** to toggle the map.

## Status bar, v80

[Download the 8 MiB cartridge](build/doom-fast-v80.gbc) · [Browser export](build/web-v80.zip) · [Before and after](build/status-v80/comparison.png) · [Watch gameplay](build/status-v80/fast-play-v80.mp4) · [Test report](build/status-v80/README.md)

The new steel panel keeps all 160 × 112 pixels of the play area. Health and armor show percentages. AMMO follows the equipped weapon and stays blank for the fist and chainsaw. The six ARMS numbers light up as you collect weapons. Keycards stack on the right.

Press **Start** for Fast Play. Move and turn with the D-pad, fire with **A**, change weapons with **Select** and toggle the map with **Start**. At an interactive door or switch, the **B** prompt temporarily replaces ARMS.

## Fast Play frame pacing, v79

[Download the 8 MiB cartridge](build/doom-fast-v79.gbc) · [Browser export](build/web-v79.zip) · [Watch before and after](build/pacing-v79/stalls-v79.mp4) · [Gameplay with sound](build/pacing-v79/fast-play-v79.mp4) · [Test report](build/pacing-v79/README.md) · [Experiment log](build/pacing-v78/README.md)

Press **Start** for Fast Play. The D-pad moves and turns, **A** fires, **B** opens doors and activates switches, **Select** changes weapons, and **Start** toggles the map.

Across 45 short emulator runs, the longest unchanged view fell from 419 to 268 ms. Fast Play averaged **14.32 visible FPS** and 12.80 background updates per second. The lowest route average was 10.35 visible FPS. In 91 runs with varied input timing, four map 6 fights still had a 301 ms pause. The changes apply across all nine maps.

## Weapon motion and enemy visibility, v77

[Download the 8 MiB cartridge](build/doom-fast-v77.gbc) · [Browser export](build/web-v77.zip) · [Compare weapon changes](build/motion-v77/switches-v77.mp4) · [Watch gameplay](build/motion-v77/fast-play-v77.mp4) · [Map 8 firefight](build/motion-v77/v77/fight.mp4) · [Test results](build/motion-v77/README.md)

Press **Start** for Fast Play. Use the D-pad to move and turn, **A** to shoot, **B** to open a door or activate a switch, **Select** to change weapons and **Start** to toggle the map.

Weapons now move by their individual heights when switching. The longest gap without a weapon sprite fell from 36 refreshes to two in the six-switch test. Fast Play now discards objects outside the display margin before choosing which six objects to draw. The selection routine used 4.35% fewer cycles across 144 matched views.

Fast Play averaged **14.24 visible FPS** across 45 short emulator runs with enemies and sound. Background updates averaged 12.70 FPS. One route fell below 10 FPS. Map 8 averaged 9.955 FPS while advancing and firing, down from 10.353. Across 13 different starting times in that fight, the average rose from 10.81 to 10.92. The longest unchanged picture across the 45 standard runs lasted 419 ms.

## Fast Play update, v76

[Download the 8 MiB cartridge](build/doom-fast-v76.gbc) · [Hangar gameplay](build/frame-budget/fast-play-v76.mp4) · [Synchronized combat comparison](build/frame-budget/synchronized-v76.mp4) · [Performance and verification](build/frame-budget/README.md)

**Press Start for Fast Play.** Use the D-pad to move and turn, A to fire and B to open a door or operate a switch. In the browser, Start is Enter, A is Z and B is X.

The engine checks fewer actors in detail, reuses sprite projections when the view is still and skips railings that remain behind the camera. It also fixes a long-range projection error and keeps display redraws from changing how the player slides along an obstacle.

Fast Play averaged **13.92 visible FPS** across 45 short emulator runs with sound and enemies on nine maps. The lowest route average was 10.15. The count includes changes to the gun and actors and excludes the HUD. Background updates averaged 12.47 FPS.

Frame pacing still varies. Two of 13 starting times in the map 8 firefight averaged below 10 FPS. The longest gap during movement was 435 ms on map 5. In the synchronized clip, v72 is on the left and v76 is on the right. Both simulations start firing on the same game tick. The full report includes each route, the input timings and the 29 verification checks.

## Gameplay update, v72

[Download the 8 MiB cartridge](build/doom-fast-v72.gbc) · [Watch the 20-second emulator run](build/play-audit/fast-play-v72.mp4) · [Read the gameplay audit](build/play-audit/README.md) · [Compare all 45 routes](build/play-audit/comparison.csv)

**Press Start to play in Fast Play.** Press B on the title screen to cycle the display setting. During play, press Start for the map, A to change the setting and Start to return. Fast Play has two simultaneous sound sources. The more detailed views support up to eight but can fall below one visible frame per second in a crowded fight. Geometry Only disables actors for diagnostics.

All gameplay views now share the same collision and supporting-floor checks. A player whose feet are still on a walkway can cross the lip of a pool without taking premature damage. Pickup height, projectile origin, hit detection and blast visibility follow the supported body height. Moving sectors skip ticks that cannot change the surface, transition a lift or play a sound. Slow views can process one additional batch of queued input before drawing.

Fast Play averaged 13.2 visible FPS in 45 emulator runs across all nine maps. Four averaged below 10 FPS, down from six in v70. Advancing while firing on map 8 was slowest at 7.57 FPS. The recorded door route reached 16.25 visible FPS. See the [audit](build/play-audit/README.md) for the measurement method, regressions and remaining PC differences.

## Earlier builds

The default settings and button sequences below apply to the named builds.

## Fast Play cache across all nine maps, v70

[Cartridge, 8 MiB](build/doom-fast-v70.gbc) · [Compare maps](build/whole-cache/coverage.html) · [Measurements and test procedures](build/whole-cache/README.md)

Press **B twice** at the title to select **Fast Play**, then **Start**. The renderer caches ray intersections during turns and reuses projected indoor columns across positions. Grilles and railings now keep the correct face list when the display updates. The other quality settings remain available.

In the emulator, turning at the nine starting positions averaged 24.60 FPS, up from 22.67. Turning and shooting averaged 13.35 FPS, up from 12.39. The mixed door replay was about even at 16.45 FPS, and six of 45 encounter routes still averaged under 10 FPS.

## Fast Play directional lighting, v68

[Cartridge, 8 MiB](build/doom-fast-v68.gbc) · [Gameplay video](build/quality-v68/fast-play-v68.mp4) · [33 PC comparisons and nine combat views](build/quality-v68/comparison.html) · [Measurements and limits](build/quality-v68/README.md)

Press **B twice**, then **Start** to use Fast Play. Walls now take their colors from the surface each ray reaches. Trim on the stairwell walls follows the projected floor height. The default remains Dithered + Color.

Average color error dropped 10.7% across 33 views. The median turn-and-fire rate was 12.14 FPS in PyBoy. 7 of the 45 total routes averaged below 10 FPS.

## Fast Play materials, v67

[Cartridge, 8 MiB](build/doom-fast-v67.gbc) · [Gameplay video](build/quality-v67/fast-play-v67.mp4) · [33 PC comparisons and nine combat views](build/quality-v67/comparison.html) · [Measurements and limits](build/quality-v67/README.md)

Press **B twice**, then **Start** to use Fast Play. Doors, stairs, metal walls, computer bays and waste now have distinct surface patterns. Open skies have a rotating mountain backdrop. The default remains Dithered + Color.

Average color error dropped 8.0% across 33 views. The median turn-and-fire rate was 12.64 FPS in PyBoy. 5 of the 45 total routes averaged below 10 FPS.

## Fast Play color update, v66

[Cartridge, 8 MiB](build/doom-fast-color-v66.gbc) · [Compare 33 PC and handheld views](build/quality-v66/color-comparison.html) · [Color measurements and timing](build/quality-v66/README.md)

At the title, press **B twice** to select **Fast Play**, then **Start**. The default remains Dithered + Color. Fast Play now shades floors using the surface under each visible span. It distinguishes blue carpet, green waste and brown walkways, lights the edges of low risers and uses gray panels for doors. It still omits the detailed textures.

The 18 turn-and-fire runs had a median of **12.74 FPS**. Four of the 27 other movement tests averaged below 10 FPS in PyBoy. See the linked comparison for remaining sky, wall and lighting differences.

## Previous Fast Play, v65

**[Full cartridge, 8 MiB](build/doom-fast-v65.gbc)** · [Combat benchmarks and experiments](build/quality-v65/README.md)

From the title, press **B twice** until the quality line says **FAST PLAY**, then press **Start**. In the browser, use **X, X, Enter**. During a game, open the map with **Start**, tap **A** until it says **FAST PLAY**, then resume with **Start**.

Fast Play keeps enemies, pickups, combat and sound active. It renders the world with coarse shaded geometry and colored actors. It drops wall textures, material colors, switch art and detailed surface edges. Use one of the detailed views when you need those landmarks. Geometry Only still suspends the actors.

The selection order is **Dithered + Color → Geometry Only → Fast Play → Textured → Dithered → Dithered + Color**. Dithered + Color remains the default.

With enemies and sound active, **114 of 117 Fast Play runs averaged at least 10 visible FPS** in PyBoy. Across 18 equal-duration turn-and-fire routes on the nine maps, the median improved from **2.50 FPS in [v64](build/quality-v64/README.md) to 13.65 FPS**. The [first fight played from the title](build/quality-v65/native.json) reached **13.47 FPS** after opening the door.

The three slower runs were backing up and turning left on E1M3 (7.96 FPS) and moving forward while firing on E1M6 (9.76 FPS) and E1M8 (7.56 FPS). Short pauses can still exceed 100 ms. These are averages of changed gameplay images excluding the HUD. See the [full measurements and tradeoffs](build/quality-v65/README.md).

Fast Play limits the size and number of hardware sprites, mixes two simultaneous sound effects, and spreads enemy decisions over multiple tics. Enemy reactions in crowds, distant targeting and movement near obstacles can differ from the other settings.

## Previous quality selector, v58

**[Full cartridge, 8 MiB](build/doom-quality-v58.gbc)**

- At the title screen, tap **B** to cycle quality. From the default, one tap selects **Geometry Only**. Release B, then press **Start** to play.
- During play, press **Start** for the automap. Tap **A** to cycle quality. Press **Start** or **B** to resume in the selected view.
- The order is **Dithered + Color → Geometry Only → Textured → Dithered → Dithered + Color**. The same selection applies to all missions until you change it or restart the cartridge.

Geometry Only is a walkthrough mode. It hides actors and the weapon, suspends combat, and keeps doors, movement and environmental hazards active. Select any of the other three views to resume gameplay at your current location. Starting a mission in Geometry Only leaves your existing checkpoint alone.

Button tests passed for switching into and out of Geometry Only on all nine maps. The [emulator measurements](build/optimization-lab/round4/quality-v58/checks.json) show 34.11–34.31 distinct FPS on basic geometry turns and 22.40–34.51 FPS on the tested travel routes. [Gameplay turns with actors](build/optimization-lab/round4/quality-v58/episode.log) remain slower at 0.50–8.96 FPS. The same [depth and outline differences](build/optimization-lab/round4/quality-v58/audit.png) remain in the faster view.

## Previous rapid geometry build, v57

**[Full cartridge, 8 MiB](build/doom-rapid-geometry-v57.gbc)** · [Video with real input](build/optimization-lab/round4/v57/native-inputs.mp4) · [Detailed results and limitations](experiments/optimization-lab/round4/README.md)

This build introduced the actor-free geometry renderer for all nine maps. The full ROM targets Game Boy Color with an 8 MiB MBC5 cartridge and 32 KiB battery RAM. The header declares rumble support. No physical hardware was tested.

With sound enabled, the geometry tests reached **34.11–34.31 distinct FPS** on basic turns, **22.40 descending stairs**, **23.64 ascending**, and **23.64 opening and crossing a door**. These are PyBoy measurements of native LCD motion. Regular gameplay still uses its prior renderer and measured only 0.50–8.96 FPS during short dithered-color spawn turns. The new grid trades depth accuracy for speed. [Seven fixed comparisons](build/optimization-lab/round4/v57/audit.png) show the remaining differences.

The optional [4 MiB geometry-only cartridge](build/rapid-geometry-4MiB.gbc) starts geometry with **Start** and keeps all nine maps. It omits combat and full-game checkpoints.

## Previous precision renderer, v56

The previous experimental cartridge is **[v56](build/doom-exact-arithmetic-v56.gbc)**. Hangar’s **geometry-only diagnostic mode** uses the original Doom BSP with exact bounded arithmetic and earlier rejection of invisible wall endpoints. Hold **B+Start** at the title screen to try it. All nine maps remain in the 8 MiB ROM; normal textured gameplay, actors and other maps retain their previous renderer.

**The 30 FPS target remains unmet.** Sound-enabled basic-room turns reach **12.5–15.1 distinct visible FPS**, up from v52’s 10.1–11.9. Nine fixed views use 8.7–26.8% fewer drawing cycles with identical canvas, depth and LCD output. Entrance turns reach 9.3–9.6 FPS and the computer-room turn 4.8. The stair-walking test reaches only 2.1 FPS; input delay remains.

[Every round-three attempt and decision](experiments/optimization-lab/round3/README.md) · [Exact official artifact and final checks](build/optimization-lab/round3/retained-v56/final-results.json) · [Previous retained v52](experiments/optimization-lab/round2/README.md) · [Earlier experiments](experiments/optimization-lab/README.md).

The exact official v56 passes seven strict geometry fixtures, 636 boundary comparisons, 18 mission-start comparisons and seven scenes under three-voice sound stress. These are bounded tests, not full-level readability or 1:1 pixel-fidelity claims. Four existing conservative boundary fallbacks remain. The source path omits masked middle textures, actors and the weapon; it is not integrated with textured gameplay.

The alternate convex-portal renderer was implemented and tested in eleven native variants. It helps the computer room and open doorway, but remains slower than equally optimized BSP in six of nine fixed views and every basic-room turn. The [report](experiments/optimization-lab/round3/portal-results.md) retains the mesh, code, proofs, failures and measurements. The earlier full-game/floor candidate remains [v45](build/doom-floor-depth-v45.gbc).

This run used the native emulator and left the existing browser session intact.

## Earlier build history

The following paragraphs preserve measurements from older cartridges and test protocols. Their references to “current” or “previous” describe those historical builds; the audited candidate and its current limitations are above.

The earlier engine audit repaired shared wall, floor and ceiling joins across all nine maps, including the missing Hangar landing strip and deferred walls overwriting nearer floors. In the unchanged PC crest survey, diagnostic candidates decrease from 374 to 130 of 861 views; 47 of 507 checks at body-clear reference-eye cameras still fail, and a textured Toxin Refinery join has a confirmed palette-remapping regression awaiting a follow-up build. The official v12 experiment was **not promoted to the playable browser preview**: the actorless toxic-pool turn measures 1.39 FPS in Dithered + color, 1.59 textured and 1.49 grayscale, versus 1.89 in the baseline. [Experimental ROM](build/doom-edge-joins-v12.gbc) · [Fixes, exact artifact hashes, evidence and remaining limits](experiments/edge-joins.md)

The current build rejects off-cone actors before projecting first-shot targets, using generated bounds and an ordered native iterator. In 1,728 controlled comparisons across all nine maps, every target list matched and the median per-query cycle saving was about 77%. Full-game chaingun encounters improved from a mean of 2.78 to 3.54 visible FPS, with Toxin Refinery regressing. Busy fights remain below 20 FPS. [Current ROM](build/doom-aim-bounds.gbc) · [Measurements, checks and new renderer research](experiments/aim-bounds.md)

The preceding combat build mixes overlapping sound effects in the same ROM bank as their samples and reuses target projections across shots at the same camera pose. [Previous ROM](build/doom-combat.gbc) · [Side-by-side gameplay](build/combat-timing-comparison.mp4) · [Performance and fidelity checks](experiments/combat-timing.md)

The projectile-search build speeds up collision searches for player and enemy projectiles across all nine maps. In a 24-second Hangar computer-room turn with the rocket launcher, the default view improved from 1.37 to 1.99 visible FPS. In that fight the sound-mixing timer consumed 42% of the preceding build’s clock. Crowded fights remain below the 20 FPS target. [Playable ROM](build/doom-projectile-search.gbc) · [Research, tradeoffs and comparison with Kweepa’s GBC port](experiments/renderer-research.md)

The preceding hardware-sprite build draws nearby barrels with hardware sprites. A 24-second Hangar turn beside a barrel improved from 9.25 to 10.49 visible FPS in dithered + color. All six weapons use hardware sprites for the gun, hand and flash. The shotgun pump now preserves monster hearing. [Playable ROM](build/doom-weapon-objects.gbc) · [Weapon and object comparisons](experiments/weapon-objects.md)

The preceding build grouped close soldiers into horizontal sections when their projected height fit the screen. In a twelve-second Hangar computer-room turn while firing, visible FPS increased from 5.97 to 6.80. The Hangar entrance turn held at 25.72 FPS. All measurements use a CGB emulator. [Soldier-split ROM](build/doom-sprite-splits.gbc) · [Before-and-after gameplay](build/sprite-splits-gameplay.mp4) · [Sprite layout comparisons](experiments/sprite-splits.md)

The previous wall-renderer build reached **25.7–25.9 visible FPS at the Hangar start** and **29.5–29.6 at the Phobos Lab start** over 30-second turns. It draws wider wall columns during turns, keeps Doom's floor materials and restores the detailed view when turning stops. [Wall-renderer experiments and episode results](experiments/native-posts.md)

The **adaptive span renderer** reached 20.7–20.8 visible FPS at the Hangar start and 22.0–22.3 at the Phobos Lab start over 30-second turns. Both Hangar riflemen and the armor stairwell passed the visibility checks. The computer room still measures 6.0–6.3 FPS while turning. [Play the adaptive cartridge](build/doom-adaptive-spans.gbc) · [Renderer comparisons, video and measurements](experiments/sector-spans.md)

The shared renderer now clips sprites against raised floors, follows the original sector under the player on stairs, and draws each ceiling through its actual opening. Tests cover all five reproduced artifacts in Phobos Lab, Military Base and Nuclear Plant. [Compare the original game, the previous cartridge and the fixes](build/episode-artifact-fixes-before-after.png) · [Watch the Phobos Lab stair climb and descent](build/phobos-lab-staircase.mp4).

The full-game turning benchmark counts changes to the 160 × 112 gameplay area on each emulated LCD refresh. It holds Left or Right for three seconds with the level’s actors, weapon and sound active. The CSV also counts world-page flips, so actor animation can be distinguished from newly drawn scenery. Movement and weapon timing use a separate 35 Hz clock. [Matched Hangar turns](build/live-turn-performance.csv) · [Before-and-after video at game speed](build/engine-performance-before-after.mp4) · [Episode One interaction audit](EPISODE_PARITY.md)

Before the geometry-only renderer was added, the cartridge averaged **9.66 visible FPS** across 24 Hangar turns, up from **8.34**. Across 54 turns facing pairs of enemies in all nine missions, the average rose from **5.76 to 6.01 FPS**. None of the 78 turns sustained 20 FPS. The textured Hangar entrance came closest at 19.91 in both directions. Four matched start-to-exit runs improved from 5.74 to 6.48 FPS pooled over their play time. In a fifth run the previous cartridge reached Nuclear Plant and the new run ended in combat. These are CGB emulator measurements. [Every episode encounter](build/live-episode-performance.csv) · [All five route starts](build/hangar-route-performance.csv).

Across 1,318 cameras in all nine maps, the dithered + color sweep found zero sky tiles on confirmed indoor ceiling samples, down from 188. Ceiling shade seams extending at least 24 LCD pixels appeared in zero views, down from 56. Agreement on classified surface samples changed from 95.61% to 95.52%. The score measures floor, wall, sky and ceiling identity at sampled tile centers. [Before-and-after measurements for every camera](build/episode-artifact-fixes.csv).

The full-height renderer experiment increased the Hangar computer-room right turn from 4.81 to 6.80 FPS in dithered + color. Across 54 episode encounter turns the average rose from 6.02 to 6.15 FPS. A separate geometry diagnostic kept the complete game simulation active and reached 29.53 FPS at the entrance and 19.41 FPS in the computer room before drawing actors. [Playable experimental ROM](build/doom-cached-rooms.gbc) · [Measurements and comparison video](experiments/cached-rooms.md)

## Play

Open [the latest cartridge](build/doom-fast-v65.gbc). Press **Start** for Hangar, or **Select** on the title screen to choose a mission. In the mission menu, Left and Right select a map, A deploys and Select resumes the last mission-start checkpoint.

On the title screen, **B** (**X** in the browser) cycles quality. **Start** (**Enter**) launches the selected view. Geometry Only fills the 160 × 112 playfield above the HUD on all nine maps.

The earlier full-width build averaged **30.86–33.02 visible FPS** over six sustained Hangar turns in a CGB emulator. Its exit-corridor walk averaged **32.35 FPS**, while backing off the armor landing averaged **17.42 FPS**, down from **21.15** with the narrower view. These are historical build/protocol results, not current v43 guarantees. [Historical full-width measurements](build/hangar-full-width-performance.csv) · [Previous 128-pixel measurements](build/hangar-geometry-performance.csv).

The 8 MiB cartridge includes 49 sound effects converted from the original shareware WAD. The wave channel mixes up to eight simultaneous effects at four-bit resolution and about 10.9 kHz, while the pulse channels play the level music. The sound-effects build averaged 14.14 distinct FPS on the full Hangar route in PyBoy. The visual-clutter pass averaged 12.88 distinct FPS on that route with audio enabled, compared with 13.15 for the preceding weapon-animation build. The audio preview features a pistol, a shotgun, a door, and a pistol fired while the door is moving. [Listen to the cartridge recording](build/doom-sound-preview.wav).

Barrels have 20 hit points. Their explosion deals up to 128 points of damage to the player, monsters and nearby barrels, with distance falloff, sight blocking and armor absorption. Explosions, player pain, ordinary death and extreme death use their corresponding Episode One recordings. World sounds also follow the moving sector, including a lift's two starts and stops, a door closing and a repeatable switch returning. Intermission tallies use the original pistol and explosion sounds. During crowded fights, the mixer uses source, distance and Doom’s sound priorities to decide which effects remain audible. The recordings are resampled for the GBC, and the PC game's stereo positioning and randomized pitch are absent. [Hear a shotgun, a barrel and the surviving player's pain grunt](build/barrel-and-player-pain.wav).


| Hardware input | Action | Browser keyboard |
| --- | --- | --- |
| Up / Down | Move forward / backward | Arrow keys |
| Left / Right | Turn | Arrow keys |
| B + Left / Right | Strafe | X + arrow keys |
| A | Tap to attack. Hold to keep firing while moving or turning | Z |
| B | Open a door or operate a switch in front of you | X |
| Select | Cycle through acquired weapons | P |
| Start | Open or close the automap and pause play | Enter |

All six weapons use the original DOOM attack sequences on a 35 Hz clock. The pistol fires once per tap and the chaingun fires twice when two rounds are available. The shotgun completes its pump even if you release the trigger. Select queues the next owned weapon, and the current weapon finishes its attack before lowering. An empty weapon switches to a loaded one using Episode One’s priority order. [Watch all six weapons beside PC DOOM](build/doom-weapon-comparison.mp4) · [Original weapon states](https://github.com/id-Software/DOOM/blob/master/linuxdoom-1.10/info.c).

The default quality is **Dithered + Color**. Press **Start** to open the automap, **A** to cycle views and **Start** to resume at the same spot. In the browser, use **Enter → Z → Enter**. The setting carries across missions until the cartridge restarts.

**Dithered** renders the scene in grayscale. Wall orientation and distance control a fixed 2 × 2 dither, and the floor darkens toward the horizon. **Dithered + color** uses the same geometry and shading with the game's color palettes. **Textured** adds the original wall markings, floor panels and outdoor sky. [Compare seven camera positions with PC Doom](build/three-view-modes.png) · [Watch all three modes under the same inputs](build/three-view-modes.mp4).

The gold arrow on the automap marks your position. Its bright tip points in the direction you are facing.

In the four gameplay views, walk over supplies and colored keycards. Activate the exit switch to advance with your inventory. Battery-backed RAM records the start of each mission. A new game or mission selection replaces that checkpoint.

## Rendering and performance

The v45 floor-shading measurements are in the [floor report](experiments/floor-depth.md). The preceding v43 source binding and remaining architecture work are recorded in the [engine audit](experiments/engine-audit-fixes.md). Earlier results below use their linked cartridges and protocols and should not be combined into a current whole-game FPS claim.

The engine precalculates the endpoints of two-sided grilles at each of the 256 camera headings. The sprite compositor reuses scaled pixel rows, and collision checks consult the nearby original map lines through a block cache. The renderer still draws intersecting sprites and see-through walls against the live scene. [Kweepa’s Game Boy Color renderer](https://github.com/Kweepa/DoomA8/blob/main/gbc/render.asm) · [Slitherine on precalculation in Tyrannosaurus Tex](https://www.nintendoworldreport.com/interview/1732/chattin-with-slitherine).

### Earlier builds and fidelity measurements

The floor renderer follows changes in height, paving and sector lighting along each ray. This keeps the armor pedestal from casting false vertical bands across Hangar’s landing. The landing stays continuous across 81 sampled rows in each dithered mode. [Compare the landing in PC Doom and both cartridges](build/landing-floor-before-after.png).

The Hangar stairwell uses the same ledge clipping as every other room. Each visible riser hides the portion of a more distant sprite below its crest. The renderer retains up to fifteen sector crossings per ray, so the upper room's ceiling and back wall can remain visible beyond a long flight. From 45 camera positions on three lines up the stairs, the two dithered modes matched PC Doom on 3,519 of 3,729 floor, wall, ceiling and sky samples around the opening. An earlier build matched 3,370. Checks against PC Doom isolate the corpse and each armor pickup while the camera turns near the top step. All three modes keep these objects hidden below the landing and reveal them as the sightline clears. [Compare sprite visibility below and above the top step](build/stair-sprite-occlusion.png). [Compare PC Doom and both cartridges](build/stairwell-depth-comparison.png) · [Watch the climb and descent beside PC Doom](build/stairwell-depth-walk.mp4).

Across 1,318 matched camera positions in all nine missions, the two dithered modes agreed with PC Doom on 95.63% of classified surface samples. The benchmark classified 99.76% of the reference samples and measures the type of surface at each tile center. The updated ROM rendered 15.75–16.29 distinct FPS during left and right turns at Hangar's entrance in Dithered + color, and 11.20–11.61 in the computer room. [Episode surface measurements](build/flat-depth-audit.csv).

The shared sprite renderer can keep five small poses in spare OBJ tile memory. When a scanline fills, the renderer keeps the strips that fit in hardware and blends the remaining strips into the background. Crowded views reuse actor projections while the camera is in the same place. Moving monsters check nearby spatial buckets for blockers. Grounded enemies check their full footprint against the original map lines, monster barriers and live floor heights. At Hangar’s zigzag, the imp follows its raised ledge and the rifleman follows the dry walkway. [Compare both cartridges and PC Doom](build/hangar-zigzag-enemies.png)

On the CGB clock in PyBoy, full left and right turns at one paired-enemy encounter per mission improved from 8.04 to 10.03 distinct FPS in Dithered + color, from 8.15 to 10.01 in Dithered, and from 8.03 to 9.88 in Textured. The rates pool distinct gameplay images over elapsed refreshes. The full Hangar route improved from 13.14 to 14.64 distinct background FPS. The slowest paired encounter in Dithered + color was Phobos Lab at 5.23 FPS across both turns. [All 54 matched turns](build/episode-turn-pacing.csv) · [Side-by-side gameplay on the same clock](build/episode-renderer-before-after.mp4).

With textures enabled, the renderer samples the original two-dimensional wall art at four distances. Near the player, indoor ceilings show Doom’s CEIL3_5 panels and metal floors show FLOOR4_8 plates. These two shared flats stand in for the episode’s many sector-specific surfaces. The importer projects their seams at each camera bearing and position, then fits them to 27 resident tiles that the GBC can mirror horizontally and vertically. Outdoors, the SKY1 panorama retains shading within the two mountain ranges. [Compare four camera positions with the previous cartridge and PC Doom](build/texture-restoration-before-after.png) · [Watch both cartridges under the same inputs](build/texture-restoration-in-motion.mp4).

Across 72 matched camera positions in all nine missions, the mean gameplay-pixel match with the 4 × 4 PC reference rose from 41.27% to 42.15%. The number of views meeting 50% went from 30 to 29. These samples match the camera, while enemies in the two engines can be in different positions. With sound enabled, the restored cartridge averaged 12.93 distinct FPS on the complete Hangar route in PyBoy. The previous cartridge averaged 12.89 on the same benchmark. The controller continues aiming at the exit switch after it stops walking.

Stairs share the same pixel-height clipping in both texture settings. The renderer uses both ends of a riser when it fits inside one tile, and keeps the horizontal tread visible when looking down. At the Hangar entrance, one tile can contain dry floor, the blue border and the lower carpet. Across six front-facing camera positions, all 240 sampled floor pixels agreed with the IWAD's visible material in each texture setting. The preceding cartridge matched 155 of those 240 samples with textures on. These counts cover the front edge of the recess. [Compare the cartridges and PC Doom](build/hangar-height-reference.png) · [Compare textures off](build/hangar-height-off.png) · [Watch the crossing, climb and descent](build/hangar-height-walk.mp4)

Each wall switch uses its original pair of Doom patches. The cartridge selects tiles for the projected width and height separately, so both lamps and the lever remain visible on an angled wall. Small panels have versions offset by three LCD pixels to keep the lamps positioned within an eight-pixel column. Each map loads its own tile dictionary once. The screen test observes the upper lamp dim and the lower lamp light after pressing B. A separate Command Control check operated a repeatable lift switch and observed it reset. [Compare three views with PC Doom](build/hangar-switch-comparison.png) · [See the exit switch change state](build/hangar-switch-activation.png)

Hangar's computer cabinets preserve the dark blue CRT glass and steel uprights from COMPTILE. The distant ray map consults live sector heights, so opening the door at the end of the zigzag reveals the lit room behind it. A narrow doorway can now trigger one extra ray within an eight-pixel column. On the exit approach, one four-pixel half shows the nearer jamb and the other shows the recessed bronze door. Both halves keep their own depth for sprite occlusion.

The renderer projects a visible walkway edge from the original Doom map line and draws its slope inside an 8 × 8 tile. Across five fixed Hangar views, the overlap between the cartridge and PC dry-path masks increased from 89.82% to 90.20%. The denominator is the union of the masks on PC-classified floor and liquid pixels. In the pictured approach, overlap rose from 88.7% to 90.1%. [Compare both cartridges and PC Doom at identical camera poses](build/hangar-edge-comparison.png)

The four square Hangar supports use separate lit and shadow faces sampled from the original BROWN1 texture. The raised blue border and recessed center have separate floor materials. At a distance, their thin risers use the projected edge inside a tile. The higher-contrast palette applies to sectors touching a support. At the spawn camera the four posts averaged 30.5 brightness levels above their neighboring walls, up from 6.5 on a 0–255 scale. [Compare identical camera views](build/hangar-column-comparison.png) · [Watch the approach beside PC Doom](build/hangar-column-approach.mp4)

In Hangar's stairwell, each silver ELEC column stands on a copper pedestal. The pedestal's lit face follows the same direction as in PC Doom. Native-pixel rails follow the dark steel walls, and lighter olive panels mark the upper landing. Each of the seven steps rises 16 map units. The camera covers each rise in two eight-unit increments, keeping the columns and walls aligned during the climb. [Compare the stairwell before and after with PC Doom](build/hangar-depth-before-after.png) · [Watch the climb alongside PC Doom](build/hangar-depth-climb.mp4)

At the marked camera, 26 of 27 sampled points along the original stair edges have a visible highlight and shadow within four LCD pixels of the projected STEP6 edge. The pedestal faces differ by 22.6 luminance points on a 255-point scale, up from 7.7 on the preceding cartridge.

Turning back from the armor platform refreshes the nearby map before its boundary can block movement. The upper landing shows the exposed edge of the first drop. On four straight approaches, 14 of 17 sampled points on that edge landed within four LCD pixels of the original map projection. Controller tests crossed all seven steps facing forward and backward. PyBoy displayed 23.44 distinct FPS in Hangar's opening combat and 22.56 FPS from spawn through the exit. [Compare the blocked view with the corrected cartridge](build/hangar-descent-before-after.png) · [Watch the descent with a map of the route](build/hangar-descent.mp4)

The renderer projects floor boundaries from the live heights on either side of each ray crossing. A face-on grid boundary shares one perpendicular distance across screen columns. Floors at different heights can show an edge even when both use the same material. The camera samples walkable ground ahead and eases downward on a descending flight. Hangar’s upper landing uses the original map geometry. In emulator tests, leveling the floors removed the tread edges and returned the horizon to level. A second test covers the same-material westward descent in Toxin Refinery. [Compare the previous and current cartridges](build/hangar-terrain-depth.png) · [Watch the descent](build/hangar-terrain-descent.mp4)

PyBoy measured 13.62 distinct gameplay FPS on the recorded Hangar turn and descent, up from 13.18. Opening combat measured 20.23 FPS and the spawn-to-exit route measured 21.24 FPS, down from 22.91 and 22.37 respectively. The 24 FPS target remains open.

### Earlier door and walkway benchmark

| PyBoy test | Previous distinct FPS | Current distinct FPS |
| --- | ---: | ---: |
| Hangar walking and turning | 24.47 | 24.24 |
| Same movement while firing | 24.12 | 24.01 |
| Hangar start to exit with combat and doors | 24.38 | 22.67 |
| Nuclear Plant opening combat turn | 24.47 | 24.35 |

The Hangar exit benchmark displayed 934 distinct backgrounds in 2,461 LCD refreshes and advanced to Nuclear Plant. The full route falls below the 24 FPS target. The median interval was two refreshes (33.5 ms), and the longest was eight (134 ms). Opening combat sequences across the nine missions ranged from 24.01 to 33.01 distinct FPS in PyBoy. Physical Chromatic timing remains unverified.

A separate 36.2-second Hangar recording preserves 2,163 gameplay refreshes. Each refresh was compared against PC Doom at the same camera pose and sector heights, with the reference downsampled in 4 × 4 blocks. A pixel counts as a match when each RGB555 channel is within two levels. The mean play-area match was **54.51%**, up from 53.36% on the preceding cartridge's own recording. **1,305 of 2,163** refreshes reached the 50% target. The lowest match was 2.99%. Actors and weapon animations run independently in each engine. [Watch the cartridge run](build/hangar-current-gameplay.mp4) · [Compare the door, walkway and exit approach](build/hangar-current-landmarks.png)

### Previous cartridge and source-image experiments

The [half-height gameplay experiment](experiments/half-height.md) compares the release renderer with a full-width 160 × 56 playfield, doubled scanlines and additional tile sharing. It includes a playable ROM, matched combat and door captures, and timings with sound enabled.

| Source block | Walkway shape overlap | Distant door retains a 2 × 2 patch | Switch retains a 2 × 2 patch on approach |
| --- | ---: | ---: | ---: |
| 4 × 4 | 93% | 39 / 39 | 11 / 11 |
| 6 × 6 | 90% | 24 / 39 | 11 / 11 |
| 8 × 8 | 87% | 7 / 39 | 11 / 11 |
| 12 × 12 | 83% | 2 / 39 | 3 / 11 |
| 16 × 16 | 79% | 0 / 39 | 0 / 11 |
| 24 × 24 | 70% | 0 / 39 | 0 / 11 |
| 32 × 32 | 64% | 0 / 39 | 0 / 11 |

These are PC source-image reductions along a controller-driven cartridge run. Each color block is the average of its original pixels. For the shape measurements, a block belongs to a surface when at least half of it is covered by the visible surface in the original PC image. Walkway overlap is the area shared by the original and reconstructed walkway divided by their combined area. The door and switch checks look for four adjoining landmark blocks in a square. Consecutive identical camera poses count once. The switch mask covers the bounding rectangle of the changing control on the switch texture. At activation distance, the switch retained the patch in 25 of 25 poses at 16 × 16, one at 24 × 24, and zero at 32 × 32. The percentage measures retained geometry. The recording shows the available lighting and color cues as well. [Watch the comparison](build/hangar-block-readability.mp4) · [Inspect the same views](build/hangar-block-readability.png) · [Per-pose measurements](build/hangar-block-readability.csv)

On the preceding cartridge, 88.0% of the sampled PC sludge area showed green and 6.0% of the PC walkway showed green, compared with 51.5% and 9.3% in the previous run. The median brightness difference between the exit door and its jambs increased from 1.6 to 49.9 on a 0–255 scale. These figures use corresponding approaches on the two runs. Each cartridge frame is compared against its own exact PC camera pose and sector heights.

That cartridge matched 42.62% of the gameplay pixels on average against the 4 × 4 reference, including enemies and the weapon. Of 2,115 captured refreshes, 694 reached the 50% goal. The minimum was 7.08%. The separate start-to-exit performance run advanced to Nuclear Plant with 910 distinct backgrounds over 2,320 LCD refreshes, averaging 23.43 FPS in PyBoy. The median interval was two refreshes and the longest was nine. Physical hardware timing remains unverified.

### Earlier build recordings and benchmarks

![The nine mission starts captured from the cartridge in map order, from Hangar in the upper left to Military Base in the lower right.](build/mission-starts.png)

The cartridge uses one renderer for all nine missions. The floor painter follows material changes along each view ray, so a raised brown walkway can cross a green toxic pool several times in the same room. The computer cabinets use the shape and shading of their original Doom textures. The blue Hangar recess and blue lamps retain their own palette. Pickups scale with the height of the original sprite. The D-pad is sampled on a 35 Hz clock. Holding a direction accelerates the marine, releasing it lets him coast, and sustained turns accelerate after the first few tics.

The paired recording follows the cartridge camera through the Hangar entrance, computer room and zigzag walkway. The PC views come from Doom's software renderer running the same shareware IWAD through DoomGeneric. The camera path is synchronized and each engine runs its own actors. The still comparison uses identical map coordinates and headings. [Watch the comparison](build/doom-hangar-comparison.mp4) · [Watch the full GBC run with sound](build/hangar-gameplay.mp4) · [DoomGeneric source](https://github.com/ozkl/doomgeneric)

![Four Hangar landmarks as seen in PC Doom, the previous cartridge and the revised cartridge.](build/performance-comparison.png)

Twenty eight-pixel columns cover the 160 × 112 play area. Wall edges can meet the floor or ceiling partway through a tile, but diagonal silhouettes still show steps and distant openings can disappear between rays. Close doors can fill much of the screen before they lift.

PyBoy 2.7.0 measured these averages at emulated Game Boy Color speed. These earlier tests counted visibly different backgrounds.

| Test | Average distinct FPS |
| --- | ---: |
| Hangar walking and turning | 26.97 |
| Same movement sequence while holding Fire | 23.67 |
| Hangar start to exit with combat and doors | 24.23 |
| Mission-start tests while holding Fire across all nine maps | 22.10–31.96 |

The exit benchmark displayed 944 distinct backgrounds in 2,327 LCD refreshes. The median interval between published views was two refreshes (33.5 ms). The longest was nine (151 ms). Nuclear Plant had the slowest mission-start combat test at 22.10 FPS. Physical Chromatic timing is unverified.

Thing placement follows the original medium difficulty flags. The engine supports the fist, pistol, shotgun, chaingun, rocket launcher and chainsaw, five enemy types, projectile and hitscan combat, explosive barrels, pickups, keyed doors, sector switches, secret-exit routing and a two-voice arrangement of each map's music. The two Barons have 1,000 health each. Killing both lowers the arena wall. The teleporter leads to the damaging room that ends the episode. Enemy AI, lighting, and eight-unit sector heights are handheld adaptations. The marine collides with original map lines using a 16-unit radius. Sight and projectile clipping sample the sector grid. Several original linedef behaviors are approximated. This release covers Episode One.

### Earlier build pixel fidelity

The target is a match on at least 50% of the gameplay pixels **in every frame**. The benchmark area-averages the PC play area to 160 × 112, then compares pixels at the same screen coordinates. A pixel matches when its red, green and blue channels each differ by at most two steps on the Game Boy Color's 0–31 scale. The weapon and enemies count. The status bar is scored separately.

On the Hangar route, 48 of 2,323 gameplay refreshes passed. The average was 28.65%, with a low of 5.79% and a high of 66.12%. Exact 5-bit colors matched on 3.43% of pixels on average. The PC reference followed the displayed cartridge camera and moving sector heights. Each engine ran its own actors and weapon animations. [Compare the worst, median and best frames](build/hangar-pixel-fidelity.png) · [Scores for every refresh](build/hangar-pixel-fidelity.csv)

To check a new build, run the following from the cartridge directory with PyBoy, NumPy and Pillow installed. It boots all nine missions and scores their starting views against saved PC frames from the shareware IWAD. It exits with status 1 if any view falls below the target. Only Nuclear Plant passed in that build. For a captured route, use `--gbc` and `--pc` with paired lossless RGB frame arrays in NumPy format. [Mission entrance scores](build/mission-start-pixel-fidelity.csv)

```sh
python3 tests/benchmark_fidelity.py --reference-grid native --mission-starts build/doom.gbc
```

#### Downsampling and landmark checks

`--reference-grid pc-2x2` averages each block of four original PC pixels into one, giving a 160 × 84 play area. Nearest-neighbor scaling then aligns it to the 160 × 112 cartridge viewport. `--reference-grid aligned-2x2` first aligns the PC frame to the viewport, then averages it to 80 × 56 and displays each sample as a square of four pixels. Both options score the original cartridge framebuffer against the resulting reference.

| PC reference | Average match over Hangar | Gameplay refreshes reaching 50% |
| --- | ---: | ---: |
| Original benchmark | 28.65% | 48 / 2,323 |
| 2 × 2 blocks in the original PC image | 28.67% | 50 / 2,323 |
| 2 × 2 blocks in the aligned image | 29.18% | 65 / 2,323 |

At eight seconds, the computer-room door loses the lower warning stripe that distinguishes its metal face from the adjacent panels. Farther on, both pixelated PC views preserve the bend in the path and the bright doorway near the exit. [Watch all three views at gameplay speed](build/hangar-downsampling.mp4) · [Inspect the landmarks](build/hangar-landmarks.png)

The PC software renderer recorded which visible pixels belonged to the sludge flats, the brown walkway flat and the door texture after sprite occlusion. A PC reference block counted toward a material only if at least three of its four original pixels belonged to that material. The instrumented PC replay produced the same RGB frames as the original capture.

- Across 597 refreshes from 17 to 27 seconds, 51.5% of the marked sludge pixels appeared in the GBC sludge palette. Green also covered 9.3% of the marked safe path. At 23.99 seconds the cartridge missed all 242 marked sludge pixels and colored 374 safe-path pixels green.
- Across 120 refreshes from 31 to 33 seconds, the median brightness difference between the exit door's sides and its center was 21.1 on PC and 1.6 on GBC, on a 0–255 scale. Each frame uses the visible PC door panel and the strips immediately flanking its bounding box. Each strip is one third of the panel width, with a minimum of two pixels. The cartridge is sampled at the same coordinates. [Scores and material counts by refresh](build/hangar-landmark-scores.csv)

## Source and build

Open [project.gbsproj](project.gbsproj) in GB Studio 4.3.2. The native **DOOM first person** scene type and its GBDK C and SM83 source live in [plugins/phobos/engine](plugins/phobos/engine). The level geometry and assets are compiled data. The visual scene editor supplies the startup scene.

Generate the banks first. Then build the selected project with the ModRetro Chromatic plugin's **rom_build**, or run the official CLI from this directory.

```sh
gb-studio-cli make:rom project.gbsproj build/doom.gbc
```

To regenerate the banks, use Python 3 with Pillow and NumPy and a local copy of the Doom 1.9 shareware IWAD. The importer targets Episode One and its asset names.

```sh
python3 tools/import_episode.py /path/to/DOOM1.WAD
python3 tools/close_poses.py /path/to/DOOM1.WAD --engine plugins/phobos/engine
```

The source IWAD used for this build has MD5 `f0cefca49926d00903cf57551d901abe`. The script reads it in place. The cartridge contains converted game data.

With PyBoy installed, the first check covers movement across all 256 headings and compares live pistol and world sprite tiles with the source art during combat. The wall check compares the displayed CGB background with independent intersections against the original linedefs. It covers the distant entrance wall, the shared corner beside the door, the height of the door frame three distances from a diagonal wall, and which floor is visible on either side of the toxic walkway.

```sh
python3 tests/test_cartridge.py --wad /path/to/DOOM1.WAD
python3 tests/test_walls.py --wad /path/to/DOOM1.WAD
python3 tests/test_stairwell_depth.py --wad /path/to/DOOM1.WAD
python3 tests/test_audio.py --wad /path/to/DOOM1.WAD
python3 tests/test_weapons.py --wad /path/to/DOOM1.WAD
python3 tests/benchmark_fps.py
python3 tests/benchmark_geometry.py --rom build/doom.gbc --wad /path/to/DOOM1.WAD --min-turn-fps 30
python3 tests/benchmark_fps.py --combat --mission 2
python3 tests/benchmark_route.py --wad /path/to/DOOM1.WAD --min-fps 24
python3 tests/benchmark_live_turns.py --rom build/doom.gbc --wad /path/to/DOOM1.WAD --min-fps 20
python3 tests/benchmark_live_turns.py --rom build/doom.gbc --wad /path/to/DOOM1.WAD --episode --min-fps 20
```

### Episode-wide regression audit

Run these checks from the cartridge directory. The sprite attack-pose check uses the matching symbol file from a native build with debug artifacts enabled.

```sh
python3 tests/test_episode_consistency.py --wad /path/to/DOOM1.WAD --jobs 4
python3 tests/test_sprite_visibility.py --rom build/doom.gbc --wad /path/to/DOOM1.WAD --symbols build/doom.gbc.debug/symbols.noi
python3 tests/benchmark_episode_turns.py --rom build/doom.gbc --wad /path/to/DOOM1.WAD
```

Across all nine missions, the episode test compares collision sectors, camera horizons and wall depths at 1,318 positions with textures on and off. It checks imported sector and object data against the IWAD and compares selected wall rays with the original linedefs. The controller tests cover 415 interactive lines, 664 stair and ledge crossings, the secret route, teleports and the boss ending. Four interaction fixtures open adjacent geometry to stage the approach. Each mission also has a two-enemy encounter where removing each actor in turn verifies that both contribute pixels on every sampled display refresh. [See three fixes in the cartridge before and after the audit](build/episode-audit-before-after.png).

The audited native ROM averaged 14.47 distinct FPS on the full Hangar route, compared with 14.44 on the preceding build. During the sampled Toxin Refinery encounter, turning right averaged 4.05 FPS with textures and 4.13 FPS without them. Six of the nine entrances reached the 50% gameplay-pixel target against the PC reference. Command Control scored lowest at 10.12%. These measurements use PyBoy at emulated GBC speed. [Per-mission results](build/episode-audit.csv).

## Credits

Original DOOM game data, level designs, graphics, music and sound effects belong to their respective owners. The source for the local conversion was id Software's shareware release. The MIT notice in this project applies to the GB Studio starter material. [Shareware release archive](https://ftp.fu-berlin.de/pc/games/idgames/idstuff/doom/doom19s.zip)

Slitherine described using assembly, precomputed tables and self-modifying code for Tyrannosaurus Tex. In the preserved March 2000 prototype, a display routine at ROM offset `0x1C45` transfers 40 tile patterns and two 512-byte map blocks. Interrupt handlers at `0x26DF` and `0x26FF` schedule changes of hardware sprite lists at scanlines 72 and 104. These observations come from disassembly of that prototype. This Doom renderer uses its own graphics and display code. [Slitherine interview](https://www.nintendoworldreport.com/interview/1732/chattin-with-slitherine) · [Prototype provenance](https://www.nintendoplayer.com/unreleased/tyrannosaurus-tex/)

Steve McCrea’s Doom 8-bit uses a wireframe view to bring Doom to the Game Boy Color. [Game Boy Color port development notes](https://kweepa.itch.io/doom6502/devlog/1807591/doom-for-game-boy-color-released)
