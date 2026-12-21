# Episode One interaction audit

The reference is single-player *Knee-Deep in the Dead*, using the Doom 1.9 shareware IWAD on Hurt Me Plenty. All nine maps are included. The strongest agreement is in map triggers, secret and damage sectors, and initial object placement. Combat and movement can still produce different encounters on PC and Game Boy Color.

## Current release, v84

The [ledge visibility tests](build/height-v84/README.md) compare the first map's elevated imp with [two archived PC views](build/height-v84/comparison.png). Fast Play now keeps the raised floor and the imp inside the live map during all six tested approaches. Restored sight lines let enemies attack earlier, so fights can diverge from v83. The change uses a map-wide placement rule. Moving enemies and changing sectors can still create sight lines outside the sampled positions.

## Fast Play performance, v83

The [Fast Play audit](build/response-v83/README.md) compares v83 with v82. After aligning the first input, all 45 runs matched across 7,829 shared ticks for the tracked player and object data. Tests checked the predicted map directory against 2,512 entries and compared the nearby trigger lists with full rebuilds across 50 refills. The [timing tests](build/response-v83/v83/turn-response.csv) still show a median 117 ms to the first visible turn. Changes to the timing of input can change the outcome of a fight.

## Fast Play performance and depth, v82

The [Fast Play audit](build/depth-v82/README.md) covers nearby object lists, sector lookups, projection and frame timing. After aligning the first consumed command, the 45 runs matched v81 on all 7,831 shared ticks for the tracked fields. The [sector comparison](build/depth-v82/v82/branches.log) checked 645 live queries against full tree searches on all nine maps. Timing differences can still change which tick receives an input. The tests measure consistency with v81 and leave the original game comparisons below in place.

## Fast Play textures, v81

The [Fast Play texture comparison](build/materials-v81/README.md) covers the native tile changes. Across 1,210 refreshes in the opening route, the tracked player state, sprite attributes, status strip and audio samples matched v80. The comparison is between two Game Boy Color builds. The materials use repeating tiles and do not reproduce continuous perspective texture mapping.

## Status bar, v80

The [status bar comparison](build/status-v80/README.md) covers the new counters, weapon grid, keys and interaction prompts. The six weapon slots follow the cartridge's Select order. The 160-pixel layout shows the current weapon's ammunition and omits the PC reserve table. The comparison images show v79 and v80 running in a Game Boy Color emulator.

## Frame pacing, v79

The [frame pacing audit](build/pacing-v79/README.md) compares v79 with v77 on all nine maps. After aligning the first movement or fire command, all 7,816 common ticks matched on the tracked player and object state. Starting a single tick earlier can change a fight. The timing checks cover the Game Boy Color releases. Comparisons with PC fixtures are described separately below.

## Weapon motion and visibility, v77

The [v77 audit](build/motion-v77/README.md) covers weapon changes, visibility, sprite clipping and frame timing. With the first command aligned by elapsed level tick, eight timed map 8 comparisons found no differences from v76 in position, health, ammo, weapon mode, input or the tracked actor records. The 31 checks cover specific cases on the cartridge. The older PC comparisons below retain their original scope.

## Interaction audit, v72

The [v72 audit](build/play-audit/README.md) reports its native tests and separates comparisons with PC fixtures from regression tests against previous GBC builds. Fast Play is now the default. Its two simultaneous sounds and budgeted monster updates affect crowded encounters. The eight-source audio checks select Dithered + Color.

The supporting floor now controls sector contact and player body height. Each gameplay mode passed the 39-secret and 88-damage-sector tests, including a separate controlled pulse while stepping off a toxic-pool walkway. The four timed weapons matched the PC refire intervals in game ticks. Quantized movement still differs by a few map units in the tested turns.

## Earlier interaction audit

## Cartridge results

The native combat regression runs the cartridge in PyBoy. It stages an off-camera rifleman whose bullet hits an imp. The imp acquires the rifleman as its target and injures him. A second fixture intercepts a fireball with another imp and checks that it explodes without hurting the second imp or the marine. A third fires a rocket at an offset barrel on a floor 48 units higher and checks the flight and impact. Shots fired at each of the nine player starts reached exactly the sectors connected through open portals under Doom’s sound-blocking rule. Holding forward for 20 tics and releasing moved the marine 167 map units in both implementations. Walking while turning ended two units from the PC coordinate on each axis. An eight-rifleman volley checks the actual four-bit waveform delivered to wave RAM against the eight source streams. With all eight occupied, a ninth alert leaves the gunshots audible and a ninth gunshot takes a slot. [Native combat tests](tests/test_combat_thinkers.py)

The controller operated all 415 player-activated lines across the episode. The sector tests cover 39 secrets, 88 damaging sectors and 1,938 initial placements. Earlier rendering measurements covered 1,318 camera positions in 1,183 of the 1,385 original sectors, 1,125 wall-depth measurements, 664 stair and ledge crossings and 648 paired-enemy refreshes. The same controller driver navigated Hangar on both cartridges, fought the enemies and used the exit to enter Nuclear Plant. It steered at least once every four LCD refreshes. Including the actors and weapon, the earlier cartridge averaged 7.52 distinct gameplay FPS and the combat-parity build averaged 6.48. The background alone averaged 7.50 and 6.40 distinct FPS respectively. The median interval between displayed world pages rose from six to seven LCD refreshes, and the longest interval rose from 40 to 50. These are PyBoy measurements on a complete route with different encounters. On the combat-parity build a held pistol averaged 0.386 seconds per shot while turning in the crowded Toxin Refinery, against the original interval of 0.400 seconds.

## Findings and fixes

| Interaction | What changed | Evidence |
| --- | --- | --- |
| Doors, lifts, stairs and floor switches | Moving sectors now use their actual neighboring sectors and current heights. Opening a door targets four Doom units below its lowest neighboring ceiling, rounded down to the GBC height grid. Turbo floors use the highest surrounding floor and the original offset. The Nuclear Plant donut moves its pillar and ring and changes the ring material at the end. Slow-moving floors and stairs wait for the corresponding Doom tic before advancing eight map units. | Comparing the previous ROM’s initial destinations with the PC fixture found differences on 342 of 514 sector targets across 256 lines, even after rounding. |
| Secrets and damaging floors | Gameplay now follows the original BSP to distinguish sectors with identical-looking floors. Each original secret grants credit once. Hazard strength comes from the occupied source sector. | The ROM tests visit all 39 secrets, take the first damage pulse in each of 88 damaging sectors and check five ordinary floors previously aliased to a special sector. |
| Teleporters | All three destinations use the original landing position and bearing. Teleportation produces fog at both ends, freezes movement briefly and kills an overlapping enemy at the destination. | All 20 teleport lines are exercised by controller. A separate Phobos Lab fixture places an enemy on the landing pad and tries turning during and after the freeze. |
| Enemies, scenery and pickups | Restored 37 missing scenery placements. Solid monsters, barrels, lamps and pillars block the marine. A movement attempt touches nearby pickups. Empty ammo reserves can trigger a switch to an owned weapon. | At map load the test compares all 1,938 non-start Things with the original medium single-player coordinates and their mapped kinds. Separate controller cases cover solid objects, nonblocking corpses, usable pickups and full inventory. |
| Weapons and projectiles | The shotgun rolls seven pellets independently. Hitscan checks world objects and sector openings, including targets beyond the visible sprite list. Flying projectiles take the initial half-step and advance on Doom’s 35 Hz clock. Player rockets use the original rear-facing MISLA5 image and its vertical anchor. Weapon input is resolved before processing the enemies in view. | A single shotgun discharge damages targets on both sides of the center ray. Tests cover 64 single-refresh trigger taps, held-fire cadence, a seventh target in a crowded view, launch elevation, blast damage and blocked splash. |
| Barrel damage and sound | Barrel explosions use distance, sight and armor. A surviving marine can play the player-pain recording while the explosion is still audible. | At 80 map units an unarmored marine went from 100 to 36 health. At 143 units he went to 99. At 144 units he kept 100. Blocking the blast with a wall also preserved 100 health. [Hear the native cartridge](build/barrel-and-player-pain.wav) |
| Phobos Anomaly | Both Barons begin with 1,000 health. The last death lowers the arena wall after the death animation delay. The final room damages the marine and ends the episode at ten health or below. The finale displays the shareware HELP2 artwork. | The test checks the real Baron records, stages their last hits, observes the gate lower during active play, then independently enters the final room and verifies the living marine reaches the finale. |
| Intermission | Fire or Use finishes the counters, a second press displays the upcoming mission, and the next mission loads after the delay. Start retains the handheld shortcut. | Tests operate normal and secret exits, check retained ammunition, exercise the stat-screen inputs, and check the return from Military Base to Command Control. |

## How the comparison works

The PC probe reloads each map before activating a line, grants the keys for that isolated trial, and calls Doom’s actual Use, Cross or Shoot handler. It records the sector number, kind of moving surface, first destination in map units and speed in quarter-units per Doom tic. The cartridge test drives controller input from both sides where applicable. It also tries locked doors without the key and rejects the wrong button for shoot and walk triggers. Across the 415 controller trials, 27 require a staged prerequisite. These trials first open neighboring geometry, lower a platform to a destination recorded in the PC fixture, or clear obstructing enemies. [PC probe](tests/fixtures/export_pc_actions.c) · [427 recorded lines](tests/fixtures/episode-actions.txt) · [Native controller tests](tests/test_episode_consistency.py)

Of the 427 lines, 383 have moving geometry, 20 teleport, nine exit and three change lighting. Twelve continuously scroll textures in the original game. For the 514 moving-sector records, the height comparison uses eight-unit GBC increments. The controller check observes the sector starting to move and compares the live destination or attained endpoint. A PC target already at its quantized destination needs no visible movement. An additional timing test measures first arrival on the cartridge’s 35 Hz simulation clock for 19 moving surfaces. These include a Hangar door, a Nuclear Plant lift, both parts of the donut, a Toxin Refinery platform and all 14 steps on the Phobos Anomaly stair switch. It compares elapsed time to the PC speed and distance inside the GBC height grid. The remaining surfaces have destination coverage. Full trajectories at the PC’s finer height resolution remain unverified.

A second PC probe calls the original pickup handler for 27 item and dropped-weapon variants with depleted, full, and nearly full backpack inventories. All 81 native transactions matched on item consumption, health, armor and its class, keys, usable ammunition, weapon ownership, and backpack state. The native timer test also collects a second radiation suit, partial invisibility, and light goggles while the first is active. It verifies that the pickups refresh their timers, that both 60-second powers and the 120-second goggles expire on schedule, and that a second computer map stays on the ground. [PC pickup probe](tests/fixtures/export_pc_pickups.c) · [Pickup fixture](tests/fixtures/episode-pickups.txt) · [Cartridge comparison](tests/test_pickup_parity.py)

The sector test uses the interior of each original Doom subsector to locate a camera, independently of the gameplay BSP generated for the cartridge. It removes other attackers while measuring individual floor damage. The episode rendering suite compares camera horizons and wall depths across all three display modes, tests stair crossings and checks pairs of enemies. The Hangar route uses continuous controller input from spawn through the exit and into Nuclear Plant. The other levels use isolated approaches to every interactive line. [Sector and progression tests](tests/test_sector_interactions.py) · [Hangar route](tests/benchmark_route.py)

## Remaining differences

- Monsters have individual targets, reaction and pain timers, eight-direction pursuit, sight checks, sector-based hearing and retaliation. Monster bullets can hit bystanders. Same-species fireballs burst on contact without dealing direct damage. Pursuit choices, random-number consumption, and the order of simultaneous attacks can still diverge. Thinker work is limited to nearby actors, and a busy frame can defer some simulation. Spectres use the demon representation.
- The marine uses Doom's walking thrust, turning acceleration and ground friction on a 35 Hz input clock. Movement uses reduced fixed-point precision and axis-based wall sliding. Portal heights change in eight-unit steps. Sightlines sample the sector grid. Rockets search the center and both sides for a visible vertical aim, and missiles test their elevation against bodies, floors and ceilings. The cartridge shares sixteen slots among projectiles and effects.
- Medium single-player placement is covered. Other skill layouts, Nightmare respawning, multiplayer interactions, and every sequence of backtracking and retriggering remain outside the verified coverage.
- The 12 passive wall-scrolling lines have no independently verified animation match. Lighting, screen composition, the intermission and finale presentation are handheld adaptations. The shareware finale goes straight to its artwork.
- Up to eight simultaneous sound sources share the hardware wave channel. The mixer applies Doom's effect priorities, origin replacement and distance cutoff. Distance gain is quantized at sound start, and output is mono at four-bit resolution. The PC's stereo panning, pitch variation and music arrangement differ.

## Reproducing the checks

Use the 1.9 shareware IWAD with MD5 `f0cefca49926d00903cf57551d901abe`. The reference fixture was captured with DoomGeneric revision `e257a09527062bfb986b6e5e0780839b6cbd5b71`. To regenerate it, link the probe into that executable, call `export_actions()` once from `P_Ticker` after level startup, set `PARITY_OUT`, and start with `-warp 1 1 -skill 3`. The fixture SHA-256 is `fc842672184ec26244f27def61bbad70ec301a824b610c1af7561e27a1869086`. [PC reference revision](https://github.com/ozkl/doomgeneric/tree/e257a09527062bfb986b6e5e0780839b6cbd5b71) · [Original Doom gameplay source](https://github.com/id-Software/DOOM/tree/master/linuxdoom-1.10)

From the cartridge directory, run these with the project’s PyBoy, NumPy and Pillow environment.

```sh
python tests/test_episode_consistency.py --wad /path/to/doom1.wad --jobs 4
python tests/test_sector_interactions.py --wad /path/to/doom1.wad
python tests/test_combat_thinkers.py --wad /path/to/doom1.wad
python tests/test_pickup_parity.py
python tests/test_audio.py --wad /path/to/doom1.wad
python tests/test_weapons.py --wad /path/to/doom1.wad
python tests/test_cartridge.py --wad /path/to/doom1.wad
python tests/test_sprite_visibility.py --wad /path/to/doom1.wad --symbols build/doom.gbc.debug/symbols.noi
python tests/test_walls.py --wad /path/to/doom1.wad
python tests/benchmark_route.py --wad /path/to/doom1.wad
```
