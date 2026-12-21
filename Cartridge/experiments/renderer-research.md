# What slows down crowded Doom GBC fights

The projectile-search build introduced a faster collision search for both enemy missiles and player rockets in every map. In the default dithered + color view, the Hangar computer-room launcher test went from **1.37 to 1.99 visible FPS** over 24 seconds at the center starting heading. Four additional launcher encounters also improved. That cartridge still falls well short of 20 FPS in crowded fights. [Playable cartridge](../build/doom-projectile-search.gbc) · [Measurements and all 13 prototype patches](../build/renderer-research-data.zip)

The subsequent build tested three audio layouts and addressed repeated chaingun target scans. [Combat timing and current ROM](combat-timing.md)

## What the other games do

Kweepa published the GBC source alongside the ROM in DoomA8. Its 128 × 112 wireframe renderer rotates shared world coordinates once per view, assembles vertices from those results, and draws the edges of rooms and objects. The gun uses hardware sprites. Each new picture requires clearing a 3,584-byte buffer and transferring it to VRAM. The author identifies entity transforms and waiting for the transfer as major costs. Shared-coordinate transforms are relevant to a future room renderer. Adopting that entire drawing path would also change how our walls and monsters look. [GBC project and performance notes](https://github.com/Kweepa/DoomA8/tree/360b92cb369a6c31402df42e16869ec9bb074436/gbc) · [Renderer assembly](https://github.com/Kweepa/DoomA8/blob/360b92cb369a6c31402df42e16869ec9bb074436/gbc/render.asm) · [Framebuffer and transfer code](https://github.com/Kweepa/DoomA8/blob/360b92cb369a6c31402df42e16869ec9bb074436/gbc/fb.asm)

I ran both cartridges at their respective Hangar starts, with sound active, for 720 consecutive LCD refreshes per input. The table counts changes per second in two strips of scenery within their shared viewport. A weapon flash can change the center while the room is still. For example, Kweepa's central view changed 20.90 times/s while turning and firing, while the strips changed 11.20 times/s. Enemies or effects entering the strips can still affect this measure. The start rooms and turn speeds differ between games. [Matched emulator captures](../build/reference-doom-turn.png) · [Reproduction script](benchmark_reference_doom.py)

| Hangar start | Turning right | Turning right and firing |
| --- | ---: | ---: |
| Kweepa’s Doom GBC | 10.70 | 11.20 |
| Our current ROM | 24.31 | 22.65 |

The earlier *Tyrannosaurus Tex* prototype test reached 26.71 peripheral changes/s in its tank room. It combines hardware sprites with background tiles to form part of the tank and gun, changes sprite lists by screen band and sends a fixed batch of tile patterns per update. That prototype has no recorded game audio and its benchmark used different crops and rooms. Its result establishes what that scene achieved on an emulated CGB. [Instrumented prototype comparison and developer interview](tyrannosaurus-tex.md)

## Where the time goes

In 12-second computer-room runs, the cartridge's timer interrupt consumed **18.05%** of elapsed emulated cycles with the pistol, **14.37%** with the chaingun and **42.07%** with the launcher. It samples buttons, advances Doom's clock and mixes sound effects. Temporarily bypassing the mixer while retaining button and clock sampling reduced this interrupt to 1.60%. The launcher rose from 1.49 to 3.65 visible FPS. This diagnostic stops the voice cursors and changes the timing of the subsequent fight. It isolates the size of the opportunity and also shows that substantial work remains elsewhere. [Timing, voice counts and raw measurements](../build/renderer-research-data.zip)

Foreground samples show a different distribution for each weapon. During chaingun fire, 12.1% landed in wall-column drawing and 9.4% in the hitscan candidate loop. With the rocket launcher, 8.8% landed in missile movement, 4.7% in sprite tile compositing, 4.1% in background tile lookup and 4.0% in native sprite painting. These are samples of interrupted foreground instructions and exclude time inside the interrupt. Each profile contains 4,114 samples. [Symbol-level profiles](../build/renderer-research-data.zip)

## Which experiments paid off

| Technique | Result in our engine | Decision |
| --- | --- | --- |
| Skip distant projectile targets using an ordered register-based scan | All five dithered + color launcher checks improved. Other weapon frame counts were identical in the 18-case, three-mode sweep. One short textured launcher run dropped from 3.98 to 3.57 FPS. | Included in the shared projectile code. |
| Use a quarter-square multiplication table and scan shootable actors directly | Chaingun FPS rose at all three extended Hangar headings, from 6.43/6.14/5.93 to 7.34/7.63/7.05. The 12-second pistol test dropped from 6.64 to 6.06 FPS. | Keep the table and search as candidates for a chaingun-specific experiment. |
| Unroll sprite-row draws; reject empty tiles or screen bands | The pistol run produced 363 transparent tiles among 709 compositor calls. A late empty-tile check still cost more than it saved. Unrolling the row drawer took the pistol from 6.64 to 5.56 FPS. | Measure transparency at asset import, before projecting or scaling the sprite. |
| Precompute line-of-sight exclusions from Doom's REJECT data | The IWAD excluded 12 of 278 real monster sight checks at sampled encounters across nine maps, including zero of eight in the Hangar computer room. All 12 excluded checks were blocked in the live engine. | Low priority for these encounters. These counts cover AI sight only. |
| Shorten the mixer arithmetic while keeping the same averaging and clamping rules | Interrupt time in the 12-second launcher run fell from 42.07% to 40.15%. The full view rose from 1.49 to 1.58 FPS, while the peripheral rate stayed at 1.41. | Experimental. The expensive three-or-more-voice path needs a larger change. |
| Advance explosion sight samples using integer increments and remainders | The short default-mode rocket test rose from 1.49 to 1.74 FPS. Gains varied across the additional headings. | Kept as a separate patch. |

The multiplication and scaler experiments draw on Kweepa’s Wolf64 breakdown and Wolfenstein 3D’s height-specific compiled draw routines. The visibility experiment tests the original Doom REJECT table as one inexpensive application of conservative precomputed visibility. Doom’s block-local object iterators also suggest how to avoid scanning the entire target list when a shot travels only a short distance. [Wolf64 technical breakdown](https://kweepa.itch.io/wolf64/devlog/1632375/tech-breakdown-for-wolf64) · [Wolfenstein 3D scaler source](https://github.com/id-Software/wolf3d/blob/master/WOLFSRC/WL_SCALE.C) · [Teller and Séquin’s SIGGRAPH paper](https://www.cs.princeton.edu/courses/archive/spring01/cs598b/papers/teller91.pdf) · [Doom sight checks](https://github.com/id-Software/DOOM/blob/master/linuxdoom-1.10/p_sight.c) · [Doom object iteration](https://github.com/id-Software/DOOM/blob/master/linuxdoom-1.10/p_maputl.c)

## What changed in the playable ROM

Every projectile half-step now calculates one bounding box. A register-based scan finds the next potentially overlapping object in the existing target order. The engine then applies its original owner, type, radius and height checks. Lists exceeding 96 bodies retain the full active-list path. A live comparison with a reference search checked 1,262 returned offsets across Hangar, Toxin Refinery and Phobos Lab. All agreed, including 21 matches. A raised-barrel rocket hit, species rules, infighting, splash damage, all nine starts' gunfire propagation, eight simultaneous sounds and all 64 one-refresh trigger taps passed the existing emulator checks. [Engine change](../plugins/phobos/engine/src/states/combat.c) · [Combat checks](../tests/test_combat_thinkers.py) · [Weapon checks](../tests/test_weapons.py) · [Damage and sound checks](../tests/test_audio.py)

| Rocket launcher, dithered + color | Previous visible FPS | Current visible FPS | Current peripheral FPS |
| --- | ---: | ---: | ---: |
| Hangar computer room, starting heading 188 | 1.74 | 1.91 | 1.53 |
| Hangar computer room, starting heading 220 | 1.37 | 1.99 | 1.70 |
| Hangar computer room, starting heading 252 | 1.53 | 1.74 | 1.49 |
| Toxin Refinery, enemy pair | 0.50 | 0.58 | 0.50 |
| Phobos Lab, enemy pair | 0.25 | 0.33 | 0.33 |

The three extended textured Hangar launcher tests recorded 3.40/3.69/3.32 FPS before and 3.40/3.69/3.77 afterward. In grayscale, two extended headings improved and one fell from 1.99 to 1.91 FPS. A higher total view count can include a flash, an enemy animation or a palette change. Both frame measures and ammunition spent are available for each run. [Full results](../build/renderer-research-data.zip)

## Next experiments

1. **Reduce the work per three-to-eight-voice audio packet.** Test precomputed sample contributions in a layout that supports direct accumulation and avoids per-sample unpacking. Compare every 32-sample packet against the current mixer at each voice count and gain. Measure the moving scenery with all effects audible.
2. **Build a shared spatial index for moving targets.** Use it for hitscan rays and projectile half-steps. Preserve the original traversal priority for overlapping targets, and update membership when actors move, die or change solidity. Run the existing infighting, intervening actor, raised barrel and splash fixtures before comparing the slow paired encounters. [Original Doom block iteration](https://github.com/id-Software/DOOM/blob/master/linuxdoom-1.10/p_maputl.c)
3. **Encode transparent sprite runs at import.** Begin with foreground poses and explosions that overflow the hardware sprites. Skip the source runs before scaling and keep the live ledge, wall and sprite depth tests. The launcher produced 567 empty compositing calls among 1,790. Only 31 nonempty calls ended completely hidden by a later opaque tile, which makes simply reordering final tiles less attractive. Sanderson’s RP2040 Doom describes clipping before drawing and grouping columns that share source data. Its processor and display hardware differ substantially from the CGB. [RP2040 Doom renderer](https://kilograham.github.io/rp2040-doom/rendering.html)

## Reproduction

Use the project’s PyBoy environment and a local Episode One WAD. The reference ROM is the committed doomgbc.gbc at DoomA8 revision 360b92cb369a6c31402df42e16869ec9bb074436, SHA-256 f3e2d4234e78380da33a994b7f38b71cfc11ce96047c413054f7b9c64d0b6411. The new cartridge SHA-256 is 66cae20f9854506a91af94988932db8110ad510d9c03dbfcceaf643065095bda. [Reference release tree](https://github.com/Kweepa/DoomA8/tree/360b92cb369a6c31402df42e16869ec9bb074436)

```sh
python experiments/benchmark_reference_doom.py --reference /path/to/doomgbc.gbc \
  --rom build/doom-projectile-search.gbc --wad /path/to/doom1.wad --output reference.csv
python experiments/benchmark_equipment.py --rom build/doom-projectile-search.gbc \
  --wad /path/to/doom1.wad --label shipped --output equipment.csv
```

All timings use the emulated CGB refresh rate, 4,194,304 / 70,224 Hz. Reference runs use the center 128 × 112 of both LCDs and count peripheral changes at x=16–39 and 120–143, y=35–79. The combat benchmark uses the full 160 × 112 view and its existing wider side strips. All 13 prototype builds ran the same 18 short combat cases. For the five additional launcher encounters, Hangar uses 1,440 refreshes per heading and the other two maps use 720. Combat tests keep health topped up so the level can run through repeated close explosions. Short trials seed ammunition at 200/80/80 and extended trials at 200/200/200. Live enemies, damage, sound, movement and firing remain active. Physical Chromatic frame timing still needs measurement.
