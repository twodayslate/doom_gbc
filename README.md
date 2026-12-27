# DOOM GBC

A Game Boy Color project for the nine maps of Episode One. The [Phobos engine](Cartridge/plugins/phobos/engine) uses GBDK C and SM83 assembly inside a GB Studio project. Press **Start** at the title to play with **Shared Tiles**, the default on all nine maps. Press **B** once before starting for Textured Play. During play, press **Start** to open the map and **A** to cycle quality.

The [v90 notes](Cartridge/README.md#shared-tiles-v90) cover the cartridge renderer and its performance. The [interactive desktop player](Cartridge/experiments/tile-lab/README.md#play-the-hangar-projection-interactively) uses the full background projector from the latest Hangar video. The two share the same 240 patterns and five base palettes. The ROM computes the view with its own coarser geometry.

Shared Tiles now keeps the green hazard floor distinct from dark walls. The [paired cache experiment](Cartridge/experiments/tile-lab/sections/README.md) measures 773 precomputed views, including a separate full-route coverage test. The standard build includes the liquid fix and retains live geometry. The [live renderer tests](Cartridge/experiments/tile-lab/lanes/README.md) cover wall shading, direct tile writes, movement, combat and the full first-level camera replay.

[Surface detail and comparisons](Cartridge/experiments/tile-lab/finish/README.md) show the new default against the earlier cartridge, desktop renderer and PC reference. It reuses the existing 240 slots for clearer doors, stairs and equipment.

The [wide projection builds](Cartridge/experiments/tile-lab/wide/README.md) use up to 160 horizontal samples at 1,336 guarded Hangar views. Both fit in 8 MiB. Outside the cache, `dense160.gbc` draws 20 live rays and `hybrid.gbc` draws 40. The [first-level replay](Cartridge/experiments/tile-lab/wide/results/coverage.csv) hit only 1.15% of those camera requests. Run `Cartridge/experiments/tile-lab/wide/run.sh build` with the linked surface ROM and symbols to produce both variants.

The [Relay experiment](Cartridge/experiments/tile-lab/relay/README.md) selects preprojected wall strips from live geometry. Over the same continuous controls, 20 rays reached 14.53 FPS, 40 reached 8.19 FPS and the 160-column cache reached 20.57 FPS. The report separates exact camera hits from ordinary movement and compares each build with both the PC game and our desktop renderer.

The [single-pass Relay experiment](Cartridge/experiments/tile-lab/relay/single/README.md) keeps all 1,336 cached views and uses live projected strips on a miss. Continuous play measured 20.65 FPS versus 20.57 before. Uncached turns slowed from 24.29 to 23.10 FPS. The report includes matched PC views and a separate 1,734-draw replay against the desktop renderer.

The [full first-level grid](Cartridge/experiments/tile-lab/relay/grid/README.md) adds cached sector paths to the 160-column and Relay renderers. It covered all 17,312 mapped cells and served every draw of the 1,734-camera replay. Of those draws, 20 used exact backgrounds and 1,714 used cached geometry. Continuous play reached 21.02 FPS. The report covers the pixel accuracy tradeoff, cartridge tests and reproduction steps.

The [cached projection width trials](Cartridge/experiments/tile-lab/relay/columns/README.md) keep full first-level coverage at 20, 40, 80 and 160 columns. The optimized 20-column cartridge preserved every replay frame and raised the six-route mean from 17.25 to 17.92 FPS. The walkthrough, matched PC scores and controller timings explain why the higher widths remain experiments.

The [surface tile trials](Cartridge/experiments/tile-lab/relay/surfaces/README.md) add vertical door grooves and computer cabinets, join floor seams and protect display transfers during input sampling. The recommended experimental cartridge is `both.gbc`. Grid agreement with downsampled PC views rose from 33.51% to 35.43% at 17.79 FPS across six movement and combat routes. The report also covers the small regression against the desktop replay and the cost of streaming additional tiles.

The [lower wall and stair trials](Cartridge/experiments/tile-lab/relay/edges/README.md) use map materials and finer step edges on the first-level grid. Lower-wall match rose from 15.70% to 41.64% across 123 PC comparisons. The combined build averaged 17.75 FPS over six routes and 12.74 FPS on the climb.

The [multi-height column tests](Cartridge/experiments/tile-lab/relay/posts/README.md) cut raster time by 10.51% for columns with several floor changes. The climb improved from 12.74 to 13.54 FPS and the computer room fight from 14.34 to 15.33 FPS. All 394 fixed images and 1,734 replay tile maps matched the previous build.

The [Hangar rasterizer trials](Cartridge/experiments/tile-lab/relay/raster/README.md) skip hidden ceilings and reduce repeated work on wall columns. Raster time fell 15.38%, with the six-route average up from 18.32 to 19.28 FPS. The first-level replay kept identical backgrounds and 100% cache coverage.

The [Hangar tile writer](Cartridge/experiments/tile-lab/relay/writer/README.md) checks consecutive wall tiles and calculates edge shading only when needed. It uses 14.3% fewer writer cycles. The six-route average rose from 19.28 to 19.51 FPS, with the stair climb up from 14.34 to 15.13 FPS. All 394 fixed views and 1,734 replay maps matched.

The [Hangar floor, wall and ceiling tests](Cartridge/experiments/tile-lab/relay/spans/README.md) reduced raster time by 6.23% while preserving all 394 fixed views. The walkway rose from 13.14 to 13.74 FPS, the stair climb from 15.13 to 15.53 and the six-route average from 19.51 to 19.74. Combat stayed at 16.53 FPS.

The [Hangar ray and turn-cache trials](Cartridge/experiments/tile-lab/relay/rays/README.md) reduced projection time by 12.4% and total grid time by 2.84%. The 21-start average rose from 15.06 to 15.33 FPS. The standard fight and walkway each lost one frame over 300 refreshes. All 394 fixed views and 1,734 replay maps matched the previous build.

The [Hangar frame timing tests](Cartridge/experiments/tile-lab/relay/frames/README.md) raised the six-route mean from 19.78 to 20.21 FPS and the walkway from 13.54 to 14.53. The longest extra wait for a queued page dropped from five refreshes to one across 12 routes. All 394 fixed views and 1,734 replay maps matched the previous build.

The [sector crossing and enemy sight tests](Cartridge/experiments/tile-lab/relay/crossings/README.md) raised the six-route mean from 20.21 to 20.44 FPS. On the walkway, sight checks cost 61% fewer cycles and gameplay rose from 14.53 to 15.13 FPS. Across 21 difficult starts, 18 improved and three tied. Curved movement lost one frame over 300 refreshes.

The [wall cache and surface projection tests](Cartridge/experiments/tile-lab/relay/walls/README.md) raised the six-route mean from 20.44 to 20.57 FPS. Wall rendering took 9.33% fewer cycles. All 394 fixed views and 1,734 replay maps matched the prior build. Combat, stairs and continuous play held steady.

The [actor and sound propagation tests](Cartridge/experiments/tile-lab/relay/objects/README.md) raised the six-route mean from 20.57 to 21.14 FPS. The offset computer fight rose from 17.32 to 18.12 FPS. Its longest hold fell from 167 to 134 ms. Three timed screenshots changed enemy poses. Replaying 1,335 identical actor states reproduced every checked sprite byte.

The [column packing and shoreline tests](Cartridge/experiments/tile-lab/relay/reuse/README.md) raised the six-route mean from 21.14 to 21.50 FPS. The green walkway improved from 15.53 to 16.13 FPS. Stairs held at 16.72 FPS and one stair heading lost a background update. All 394 fixed views matched the previous build.

The [height projection and ray tests](Cartridge/experiments/tile-lab/relay/project/README.md) raised the six-route mean from 21.50 to 21.77 FPS. Combat reached 18.91 FPS and stairs reached 17.12 FPS. The walkway held at 16.13 FPS, with one starting angle losing a frame. All 394 fixed views matched the previous build.

The [wall drawing and projectile tests](Cartridge/experiments/tile-lab/relay/facets/README.md) raised the six-route mean from 21.77 to 21.97 FPS. Stairs reached 17.92 FPS, the green walkway 16.53 and combat 19.11. Two turning routes lost one flip each. All 394 fixed views matched the previous cartridge.

The [movement and sector lookup tests](Cartridge/experiments/tile-lab/relay/steps/README.md) cut walking CPU time by 17.4% over 1,718 commands. The six-route mean rose from 21.97 to 22.20 FPS. Walking while turning reached 24.49 FPS and seven stair angles averaged 18.03. The primary walkway lost 0.40 FPS and more queued pages missed one refresh. All 394 matched views stayed identical.

The [native display scheduling tests](Cartridge/experiments/tile-lab/relay/blank/README.md) moved camera preparation into the display wait. Continuous play rose from 23.67 to 25.00 FPS. The six primary routes averaged 31.42 FPS and the secondary grid averaged 22.53. The grid walkway still ran at 16.92 FPS. All 394 matched frames remained identical.

The [ray and floor projection tests](Cartridge/experiments/tile-lab/relay/endpoints/README.md) reduced geometry drawing time by 1.77%. Grid gameplay rose from 22.53 to 22.76 FPS. The fight reached 19.91 FPS, stairs 19.11 and the walkway 17.12. Continuous play held at 25.00 FPS. All 394 matched frames remained identical.

The [shoreline and tile writer tests](Cartridge/experiments/tile-lab/relay/shore/README.md) cut those stages by 14.28% on the grid walkway. It rose from 17.12 to 17.92 FPS with four more visible updates. The grid mean reached 22.96 FPS and continuous play held at 25.00 FPS. All 394 matched images stayed identical.

The [projectile and monster tests](Cartridge/experiments/tile-lab/relay/flight/README.md) cut the average projectile update cost by 35.4%. The primary walkway rose from 30.46 to 31.06 FPS and the grid walkway from 17.92 to 18.12 FPS. Primary combat lost one frame over 300 refreshes. Continuous play held at 25.00 FPS and all 394 matched views stayed identical.

The [height projection and timing trials](Cartridge/experiments/tile-lab/relay/slopes/README.md) raised the grid walkway from 18.12 to 18.52 FPS and the six-route grid mean from 23.03 to 23.19 FPS. Continuous play stayed at 25.00 FPS. All 14,820 isolated height transitions and 394 fixed views matched the previous build.

The [display timing tests](Cartridge/experiments/tile-lab/relay/overlap/README.md) reduced time waiting for the LCD by 38.9% on the grid. The six-route average rose from 23.19 to 24.55 FPS and continuous play from 25.00 to 25.73 FPS. All 394 matched screenshots stayed identical. The grid walkway and stairs remain below 20 FPS.

The [floor projection and display tests](Cartridge/experiments/tile-lab/relay/terraces/README.md) raised continuous play from 25.73 to 25.96 FPS. The grid stairs reached 19.51 FPS and the walkway 18.72 FPS. All 394 matched screenshots stayed identical. The continuous recording gained one visible update, and six more queued frames missed their first display window across the twelve route tests.

The [stair, wall and display experiments](Cartridge/experiments/tile-lab/relay/jambs/README.md) reduced dry stair drawing time by 13.3% during the climb and fixed four late screen switches found in testing. Continuous play reached 26.03 FPS. Grid stairs and the walkway held at 19.51 and 18.72 FPS. All 394 matched screenshots stayed identical.

The [v114 display scheduler](Cartridge/experiments/tile-lab/relay/scanout/README.md) cut average display wait by 22.5% across twelve routes. Continuous play reached 26.69 FPS and primary combat reached 29.07 FPS. It fixed a screen switch during active drawing on the green walkway. All 394 matched screenshots stayed identical.

The [v115 collision map and floor optimizations](Cartridge/experiments/tile-lab/relay/panels/README.md) cut movement-triggered map refill time by 14.1%. Continuous play reached 26.84 FPS, grid stairs 20.31 and the green walkway 19.11. All 394 matched screenshots stayed identical. The report covers the frame pacing tradeoff and tests at matched combat start times.

The [v116 lighting, materials and projection tests](Cartridge/experiments/tile-lab/relay/chroma/README.md) raised grid pixel agreement with the downsampled PC reference from 38.08% to 43.97% across 123 views. Continuous play reached 26.91 FPS. The six grid routes still averaged 25.28 FPS. The report separates color and pattern changes from CPU savings and includes the scenes that regressed.

The [v117 projection width tests](Cartridge/experiments/tile-lab/relay/widths/README.md) run the Hangar grid at 40, 80 and 160 rays. Full 40 reached 44.05% agreement with the downsampled PC frames versus 43.97% at 20. Merging before shading raised the 40-ray average from 12.61 to 15.56 FPS, with 43.72% agreement. The report includes matched scenes, gameplay timing and a trace of where extra detail disappears.

The [v118 direction and tile edge trials](Cartridge/experiments/tile-lab/relay/density/README.md) double the stored directions per camera to 128 within 8 MiB. Exact agreement with direct traces through the GBC map increased from 70.77% to 77.51%. At 40 projected rays, the combined build improved downsampled PC pixel agreement from 43.72% to 43.89% at 15.00 FPS. The edge-only build reached 43.82% at 15.66 FPS.

The [v119 Hangar door update](Cartridge/experiments/tile-lab/relay/doors/README.md) anchors the warning stripe and recessed panels to the moving lower edge in both Shared Tiles renderers. The closed-door view improved from 36.14% to 54.97% color agreement in the primary cache and from 44.19% to 58.01% in Relay. Continuous play reached 21.24 FPS. The report covers the slower 7.71 FPS opening, all four door mechanisms and checks on both sides.

The [v120 Hangar door tests](Cartridge/experiments/tile-lab/relay/shutters/README.md) found no remaining gaps in the warning stripe across 42 angled views. Large steps fell from 41 to 6 on matched columns. The first visible movement after B arrived eight refreshes sooner. Opening improved from 7.71 to 9.19 FPS, with continuous play at 21.24 FPS. The report includes both sides of each door and the remaining slow cases.

The [v121 Hangar performance tests](Cartridge/experiments/tile-lab/relay/apertures/README.md) cleared 10 FPS on all eight approaches with actors enabled. The slowest opening rose from 4.90 to 12.86 FPS and the slowest walk-through from 4.48 to 10.45 FPS. Close moving doors and travel through the grille corridor can temporarily use one centered ray per tile. All 246 stationary frames matched v120.

The [v122 Hangar lighting and depth update](Cartridge/experiments/tile-lab/relay/relief/README.md) fixes views on sector boundaries and refits the cached backgrounds to the cartridge palettes. Agreement with the 4 × 4 averaged PC references rose from 41.13% to 53.68% across 123 views. The 12 movement and combat routes averaged 24.14 FPS in PyBoy. Run `Cartridge/experiments/tile-lab/relay/relief/run.sh build` for this 8 MiB cartridge.

The [v123 Hangar fallback](Cartridge/experiments/tile-lab/relay/finish123/README.md) reuses decoded directions, speeds up new lookups and restores the blue inset at the outdoor ledge. The six fallback-heavy routes averaged 15.43 FPS, up from 14.97. Agreement with the 4 × 4 averaged PC reference rose from 44.64% to 47.23%, with lower scores on some edges. The [route audit](Cartridge/experiments/tile-lab/relay/finish123/results/coverage.csv) distinguishes full camera hits from mapped geometry.

The [v124 projection and tile tests](Cartridge/experiments/tile-lab/relay/bake124/README.md) move angle, height, material and door setup work into ROM. Fallback routes averaged 15.66 FPS, up from 15.43. Continuous play reached 21.83 FPS. Both paths preserved every pixel at 123 matched cameras. The fallback still scores 47.23% close and 7.86% exact against the averaged PC reference.

The [v125 dynamic projection tests](Cartridge/experiments/tile-lab/relay/project125/README.md) saved 1.87% of projection cycles and preserved all 123 matched views on both renderers. Fallback routes rose from 15.66 to 15.76 FPS. Continuous play stayed at 21.83 FPS.

The [v126 sky, ray and floor tests](Cartridge/experiments/tile-lab/relay/stream126/README.md) compare all seven combinations. The combined cartridge cut Hangar projection cost by 1.96% with identical matched images. Fallback routes averaged 15.83 FPS and continuous play held at 21.83 FPS. The longest stair pause was still 201 ms.

## Build from source

Use GB Studio 4.3.2, Python 3, NumPy, Pillow and your own local copy of the Doom 1.9 shareware IWAD, `DOOM1.WAD`. The importer expects that edition's map and asset names. The reference IWAD has MD5 `f0cefca49926d00903cf57551d901abe`.

From the repository root, set `WAD` to the local file path and generate the cartridge data.

```sh
cd Cartridge
python3 -m venv .venv
. .venv/bin/activate
python -m pip install numpy pillow
WAD=/path/to/DOOM1.WAD
python tools/import_episode.py "$WAD"
python tools/close_poses.py "$WAD" --engine plugins/phobos/engine
```

Open [project.gbsproj](Cartridge/project.gbsproj) in GB Studio and export a ROM, or use the GB Studio CLI from the same directory.

```sh
mkdir -p build
gb-studio-cli make:rom project.gbsproj build/doom.gbc
```

The target is an 8 MiB Game Boy Color cartridge with an MBC5 mapper. The IWAD, generated game banks, ROMs, browser exports, recordings and saves stay local. The [license notice](Cartridge/LICENSE) covers the GB Studio starter material. Original game data belongs to its respective owners.

## Controls

| Button | Action |
| --- | --- |
| D-pad | Move forward and backward, turn left and right |
| A | Fire, or change quality on the map |
| B | Interact with doors and switches, or change quality at the title |
| Select | Cycle weapons |
| Start | Start the game or toggle the map during play |

## Check the build

The [tests](Cartridge/tests) include emulator checks for movement, combat, visibility and scrolling. For the visibility test, export matching debug symbols alongside the ROM.

```sh
python -m pip install pyboy
python tests/test_ledge_visibility.py --rom build/doom.gbc --wad "$WAD" --symbols build/doom.gbc.debug/symbols.noi
```

The [v89 wall report](Cartridge/experiments/wall-views-v89.md) covers a BX3D-inspired shared tile library for Textured Play. Press **B** once at the title, then **Start**. Across 16 views the mean RGB error fell from 22.30 to 21.99. Visible updates averaged 12.86 per second across 45 routes.

The [v88 projection report](Cartridge/experiments/projected-v88.md) compares shared floor and ceiling textures on the two renderers. Press **B** once at the title for Textured Play or twice for the detailed Textured view. Fast Play was the default in v88.

The [v87 floor and walkway report](Cartridge/experiments/relief-v87.md) covers six trials with sloped path edges and moving floor seams. Mean color error fell 2.4% across 16 views, with five regressions including the walkway. The 8 MiB cartridge averaged 14.65 visible updates and 12.90 world redraws per second across 45 emulator routes.

The [v86 texture report](Cartridge/experiments/textures-v86.md) covers new metal, stone and console patterns, working wall controls and their occlusion tests. Across 16 matched PC views, mean color error fell by another 10.5% from v85. In 45 PyBoy routes, visible updates averaged 14.88 per second. The cartridge still fits in 8 MiB.

In v85, Fast Play adjusts neutral surfaces to the light in the player's sector. Floor and ceiling lines converge toward the horizon. Across [16 comparisons with PC captures](Cartridge/experiments/graphics-v85.md), mean absolute color error fell by 17.7% from v84. The ledge enemy stayed visible on all 348 sampled LCD refreshes across six short approaches. The 45 PyBoy movement and combat runs averaged 15.24 visible updates per second. Hardware timing remains unverified.

The [development log](Cartridge/README.md), [episode audit](Cartridge/EPISODE_PARITY.md) and [experiments](Cartridge/experiments) document earlier builds. Historical comparisons and some test scripts refer to local captures, test fixtures and previous ROMs outside the source checkout.
