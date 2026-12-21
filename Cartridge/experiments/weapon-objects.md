# Hardware sprites for weapons and world objects

Nearby barrels were the best candidate in these trials. In a 24-second turn starting beside a Hangar barrel, the new cartridge displayed 253 different frames in dithered + color. The previous cartridge displayed 223. Both ran the full game with sound enabled. [Playable cartridge](../build/doom-weapon-objects.gbc) · [Previous cartridge](../build/doom-sprite-splits.gbc) · [Matched barrel trials](../build/close-barrel-turns.csv)

| Hangar barrel turn | Previous FPS | New FPS |
| --- | ---: | ---: |
| Dithered | 9.37 | 10.29 |
| Dithered + color | 9.25 | 10.49 |
| Textured | 8.96 | 9.91 |

The engine stores 25 additional projections of Doom's barrel at its original world size. In a staged close-up at depth 44, the previous build drew the visible barrel into the background. The release used 12 hardware strips and zero software pieces. Strips obscured by walls or crowded off a scanline still use the existing clipping and background renderer. The added data occupies 31,036 bytes within the existing 8 MiB cartridge. [Emulator captures with sprite outlines](../build/close-barrel-hardware.png)

## Gun, hand and muzzle flash

All six first-person weapons already use 8 × 16 hardware sprites. The artwork for each pose includes the hand and any muzzle flash. The GBC can display ten sprites on any single scanline, and up to forty across the screen. The gun, monsters and scenery all draw from those slots. [Game Boy hardware reference](https://github.com/gbdev/pandocs/blob/master/src/OAM.md)

| Weapon pose | Current strips | Tighter layout | Visible pixels assigned a different palette or shade |
| --- | ---: | ---: | ---: |
| Pistol at rest | 7 | 6 | 118 of 460 |
| Pistol firing, first flash | 14 | 13 | 28 of 952 |
| Shotgun at rest | 6 | 5 | 128 of 358 |
| Shotgun recoil | 10 | 8 | 185 of 611 |

Repacking the strips reduced the total in those poses while their busiest scanline still used four slots. Exact-color grid and layer variants gave no reduction in strip count. The tighter layouts held the silhouette but made the weapon slower in several firing trials. A separate prototype precomputed the original hardware layout in ROM. Against the hearing-fix-only control, it improved shotgun fire from 6.89 to 7.38 FPS but dropped the pistol from 6.64 to 6.22 and the chainsaw from 7.47 to 6.89 in dithered + color. The release keeps the original weapon artwork and layout. [Visual comparison](../build/weapon-strip-comparison.png) · [Firing trials in all three display modes](../build/weapon-firing-trials.csv)

The two largest shotgun pump poses each upload 640 bytes. In the previous ROM, those uploads overwrote the 32-byte record of which sectors had heard a shot. That record now has its own space in cartridge RAM. The regression checks that monsters can hear shots through exactly the expected open sectors at all nine mission starts and that both large pump poses preserve the record after a single shot.

## Other objects

| Object | What happened in the emulator |
| --- | --- |
| Ammo clip and blue key | Already used two and four hardware strips respectively at depth 80. Both fit without software drawing. |
| Tech pillars and corpses | The prototype used 33 strips for a close pillar and six for a corpse. Both also required software. Two pillars and a barrel in the same view lost pixel detail relative to the same objects drawn alone. The release keeps the existing rendering for those objects. |
| Dropped weapons, armor and projectile effects | A staged shotgun pickup and armor pickup used six strips each plus software in the prototype. A nearby rocket impact needed 21 strips and three software pieces. The extra artwork cost 501,139 bytes and gave no consistent improvement on the tested turns. |

## Firing in the Hangar computer room

| Held weapon, dithered + color | Previous FPS | New FPS |
| --- | ---: | ---: |
| Fist | 8.05 | 8.21 |
| Pistol | 6.64 | 6.64 |
| Shotgun | 6.89 | 7.13 |
| Chaingun | 5.72 | 5.89 |
| Rocket launcher | 1.58 | 1.49 |
| Chainsaw | 7.47 | 7.55 |

Each firing trial holds Right and fire for 720 emulated LCD refreshes, about 12 seconds. Player health is topped up so a point-blank rocket cannot cut the run short. Projectiles, damage processing, enemies and the sound mixer stay active. Visible FPS counts changes to the 160 × 112 playfield. The CSV also counts changes near the sides of the screen, where the centered weapon cannot account for a new frame. The separate six-second object trials use ordinary health and record the actual number of refreshes played, including short runs ended by death. These are PyBoy measurements. [Scene and weapon trials](../build/weapon-and-object-trials.csv)

The release passed the artwork checks for all six weapons, all 998 stored soldier and barrel projections, every one of 64 single-refresh trigger taps, the two-soldier visibility test, six partially hidden barrel silhouettes and the Hangar stairwell. A live sprite-memory trace sampled 460 refreshes in each of the nine maps. Every sample stayed within the ten-sprite scanline limit.

From the cartridge project, using a local Episode One IWAD and the project's PyBoy environment, run

```sh
python3 experiments/benchmark_equipment.py --rom build/doom-weapon-objects.gbc --wad /path/to/DOOM1.WAD --label release --output firing.csv
python3 experiments/benchmark_equipment.py --rom build/doom-weapon-objects.gbc --wad /path/to/DOOM1.WAD --label release --output barrel.csv --barrel-turns
python3 experiments/test_close_poses.py --rom build/doom-weapon-objects.gbc --wad /path/to/DOOM1.WAD
python3 tests/test_combat_thinkers.py --rom build/doom-weapon-objects.gbc --wad /path/to/DOOM1.WAD
```
