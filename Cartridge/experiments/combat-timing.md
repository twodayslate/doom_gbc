# Combat frame rate, sound mixing and repeated shots

The current cartridge places each effect, its eight volume tables and its mixer code in the same ROM bank. It also reuses the projected target list when the player fires several times at one camera pose. Both changes apply throughout the episode. [Current ROM](../build/doom-combat.gbc) · [Before-and-after gameplay at game speed](../build/combat-timing-comparison.mp4) · [Measurements](../build/combat-timing-data.zip)

The subsequent build adds conservative first-shot bounds and investigates precomputed visibility for irregular rooms. [Current aiming and renderer research](aim-bounds.md)

## What happens during a fight

On the preceding projectile-search ROM, the timer interrupt consumed 40.04% of the emulated clock in the 12-second Hangar rocket test. In the current build this fell to 27.31%. A controlled test of eight simultaneous voices reduced the mean time from timer entry to the last wave-RAM write from 22,504 to 14,782 CPU cycles. All 3,136 test packets agreed with independent mixing arithmetic, including the final packet of a sound and the resulting cursors. The test covers one through eight voices, all eight gains and all 49 recordings. Sound selection, priorities and sample rate are the same. [Wave-RAM verification](check_mixer_packets.py) · [Mixer code inside each sound bank](../plugins/phobos/engine/include/pcm_bank_mix.i)

The mixer-only build still spent 75.19% of elapsed time in Toxin Refinery and 71.66% in Phobos Lab projecting potential chaingun targets. These percentages include any timer interrupts during that phase. In those two runs, drawing the room took 2.09% and 1.38% respectively. The Hangar pistol test was different. Drawing the world took 51.40%, and drawing objects took 25.81%. These are measurements at specific positions with the trigger and Right held. [Phase traces and raw measurements](../build/combat-timing-data.zip)

Doom weapon states advance on a 35 Hz clock. When drawing takes several ticks, a single weapon update can fire multiple bullets before the camera or monsters move again. The old path projected every shootable map object for each bullet. The new path reuses that list within the update. Each bullet still gets its own random spread and damage roll. The engine discards the list on a hit, a shootable switch interaction, a rocket autoaim pass, or a sound flood that uses the same RAM. Each new weapon update starts with a fresh projection. [Shot projection](../plugins/phobos/engine/src/states/hitscan.c) · [Original Doom weapon actions](https://github.com/id-Software/DOOM/blob/master/linuxdoom-1.10/p_pspr.c)

## Alternative mixer layouts

| Mixer | Three-voice packet cycles | Eight-voice packet cycles | Hangar rocket visible FPS, 12 s |
| --- | ---: | ---: | ---: |
| Previous projectile-search ROM | 11,657 | 22,504 | 1.74 |
| Separate tables for the two samples in each packed byte | 8,824 | 19,016 | 2.41 |
| Additional ROM copies of full-volume effects and attenuated explosions | 9,367 | 20,120 | 2.90 |
| Sample, tables and code in one ROM bank | 7,257 | 14,782 | 2.32 |

The extra-copies version won the short Hangar rocket turn. The shared-bank version was faster across the controlled three-to-eight-voice cases and the launcher tests in Toxin Refinery and Phobos Lab. It supports every effect at every volume using the same code. The 49 packed WAD clips occupy 242,192 bytes distributed over 30 banks. Each bank contains a 4 KiB gain table and a small copy of the accumulation loop. The cartridge remains 8 MiB. [Converted sound layout](../tools/doom_sounds.py) · [Earlier renderer research](renderer-research.md)

## Gameplay results

The previous column uses doom-projectile-search.gbc. The current column includes both the mixer and the shot projection change. All tests use the default dithered + color view unless specified. The 12-second tests are 720 refreshes and the 24-second tests are 1,440. Visible FPS counts changes in the full 160 × 112 playfield, excluding the HUD. The CSV also reports changes at the sides of the room, which exclude the gun. The tests top up player health, keep the actual AI and sound active, and allow the two fights to diverge. Measurements are from PyBoy’s CGB clock. Physical hardware timing is unverified.

| Turning and firing | Previous visible FPS | Current visible FPS |
| --- | ---: | ---: |
| Hangar computer room, pistol, 12 s | 6.64 | 7.47 |
| Hangar computer room, shotgun, 12 s | 7.13 | 7.30 |
| Hangar computer room, chaingun, 12 s | 5.89 | 6.47 |
| Hangar computer room, rockets, 12 s | 1.74 | 2.32 |
| Hangar computer room, rockets, textured, 12 s | 3.57 | 4.40 |
| Toxin Refinery, chaingun, 12 s | 0.50 | 1.83 |
| Phobos Lab, chaingun, 12 s | 0.33 | 1.41 |

The Hangar fist test fell from 8.21 to 7.13 FPS in dithered + color. The gray pistol test fell from 6.89 to 6.80. Longer default-mode rocket turns at starting headings 188, 220 and 252 improved from 1.91/1.99/1.74 to 2.61/2.32/2.82 FPS. These gains still leave long visible pauses in combat. [Complete weapon and encounter results](../build/combat-timing-data.zip)

Across one chaingun encounter per mission, visible FPS rose from a mean of 1.32 to 2.78, and the median rose from 0.75 to 2.41. All nine encounters improved. The Hangar entrance reached 25.72 visible FPS in a simple turn and 22.56 peripheral changes/s while turning and firing.

Across 925 shots the game reused 557 lists. Every one agreed with a fresh scan, including 1,647 projected actors and the empty lists. The all-map check recomputes the ordered target list from every live actor in the map whenever the native game reuses one. It compares the actor, depth, sideways offset and projected radius. The per-bullet hit, intervening wall and damage checks remain in the game. [Projection verification and matched encounter timing](check_aim_projections.py)

## Reproduction

From the Cartridge directory, use the project's PyBoy Python environment and a local copy of the Episode One WAD.

```sh
python experiments/check_mixer_packets.py --rom build/doom-combat.gbc --output packets.csv
python experiments/check_aim_projections.py --rom build/doom-combat.gbc \
  --wad /path/to/doom1.wad --output episode.csv
python experiments/benchmark_equipment.py --rom build/doom-combat.gbc \
  --wad /path/to/doom1.wad --output equipment.csv --label current
```

Use `--timings-only` with the projection benchmark for an earlier ROM. The candidate list uses temporary cartridge RAM whose layout is specific to this engine. The audio test injects deterministic voice cursors and reads the hardware wave RAM after the sixteenth byte is written. Each of the 392 test packets at each voice count also checks all active source pointers and remaining lengths.
