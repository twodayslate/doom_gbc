# Tyrannosaurus Tex and Doom GBC on the same clock

I downloaded Nintendo Player’s March 2000 *Maze B* prototype and compared its live 3D view with the current Doom GBC cartridge. In roughly six seconds of turning and firing, Tex’s level 3 tank room produced 161 visible changes in the peripheral scenery. Doom’s E1M1 computer room produced 31. The rooms have different geometry and actors. The input, screen regions, measurement duration and emulator were the same. [Prototype and hardware playtest](https://www.nintendoplayer.com/unreleased/tyrannosaurus-tex/) · [Side-by-side recording](../build/tex-doom-turn-and-fire.mp4)

| Room and input | Gameplay picture changes/s | Peripheral changes/s | Background map flips/s |
| --- | ---: | ---: | ---: |
| Tex, level 1 cactus corridor, turn right | 22.56 | 18.91 | 29.86 |
| Tex, level 1 cactus corridor, turn right and fire | 27.04 | 18.91 | 29.70 |
| Tex, level 3 tank room, turn right | 28.54 | 26.71 | 29.70 |
| Tex, level 3 tank room, turn right and fire | 30.69 | 26.71 | 29.70 |
| Doom, Hangar entrance, turn right | 25.38 | 25.38 | 26.71 |
| Doom, computer room, turn right | 5.97 | 5.81 | 5.81 |
| Doom, computer room, turn right and fire | 5.31 | 5.14 | 5.14 |

I also ran the turn-and-fire test at the starting position in each of Tex’s first seven levels. Each produced 27.04 changed gameplay pictures/s. The peripheral result varied from 17.42 to 20.08 changes/s. Moving into the tank room on level 3 exposed more distinct scenery at the edges. Standing still in the level 1 corridor produced zero changed pictures while the game flipped maps 24.06 times/s. [All 20 trials](../build/tex-prototype-cadence.csv)

## What the cartridge did during combat

- In the tank-room recording, the original display routine at bank 0, address `$1C45`, ran 179 times in 360 LCD refreshes. Each call transfers 40 background tile patterns (640 bytes), 512 bytes of background tile numbers and 512 bytes of color attributes. That routine then swaps background maps. The compiled instructions establish the transfer sizes. The live trace establishes how often this path ran.
- I replayed the same tank-room state twice and suppressed the hardware sprite layer on one replay, re-clearing the OBJ-enable bit whenever the game rewrote LCDC. Both replays ended on the same background frame. Part of the green tank and the middle of the weapon remained visible, while the weapon outline and large parts of the tank disappeared. Tex uses **both background tiles and hardware sprites for a single visible object** in this scene. Its active sprite-list buffers held 15, 26 and 8 on-screen entries across three vertical bands at the sampled pose. [Normal image and background-only image](../build/tex-tank-sprite-layers.png)
- Two LCD interrupt paths programmed scanline comparisons for lines 72 and 104. Their instructions at `$26DF` and `$26FF` each ran 338 times during the same 360 refreshes. The handlers select another hardware sprite list during the display. The recorded scene has flat-colored floors and ceilings, repeating wall details, a moving opponent and projectiles. Slitherine also described using precomputed tables and self-modifying assembly. [Developer interview](https://www.nintendoworldreport.com/interview/1732/chattin-with-slitherine)
- In the same Doom computer-room test, drawing the world used 46.2% of sampled cycles, drawing objects used 28.9%, and presenting the result used 5.7%. Our Hangar entrance already produces 25.38 peripheral changes/s. The largest opportunity is reducing the work required to *produce* each busy-room picture. Tex demonstrates a concrete budget worth testing for that work. Matching the DMA copy alone would leave most of Doom’s measured cost in place. [Doom cycle profile](../build/native-posts-profile.csv)

## Measurement

The locally downloaded ROM is 2,097,152 bytes. Its SHA-256 is `4bf0059da50d4f4438fe79ccc18b394e658d800eefa1cb2d0338639cbf0ce185`. The computed cartridge checksum matches the stored value, `$6BD9`. The preservationist documents this prototype’s missing audio. These numbers describe the March prototype running in emulation. The later retail build and a physical Game Boy Color would need separate measurements. [Preservation notes](https://www.nintendoplayer.com/unreleased/tyrannosaurus-tex/)

I verified the title and intro in KiGB. For matched timing I then used PyBoy 2.7.0 for both cartridges. PyBoy resets in Tex’s intro. A one-time debugger hook sets the original script interpreter’s cursor to its level-load command at the first dispatch. The untouched ROM then clears video RAM, selects the level, initializes the game and processes all input and rendering. Starting the renderer directly bypassed that video RAM clear and left bogus letter patterns on the floor. I discarded those runs. At the tank-room pose, I held Up for 58 refreshes from the level 3 start, released it for one and then began the test.

Each trial covers 360 consecutive LCD refreshes at 4,194,304 / 70,224 Hz, or 6.027 seconds. Tex’s original VBlank counter at `$C8C6` advanced 360 times in every trial. Doom runs with actors and sound enabled in Dithered + Color mode. The recording contains every original refresh, including repeats.

- **Gameplay picture changes** count consecutive changes in the 3D view. The crop excludes each game’s permanent HUD. The weapon, enemies, projectiles and any in-world messages may contribute.
- **Peripheral changes** count a refresh once when either of two identical screen regions changes. Both games use x = 0–47 and 112–159, y = 40–95. This excludes the central weapon, messages and HUD. Actors or projectiles crossing those areas can still contribute. A flat wall can also look identical through successive camera angles.
- **Background map flips** count changes in LCDC bit 3. Sprites can change independently between flips. These are three different measurements of the same run.

## Reproduce

From the Cartridge directory, supply the preserved prototype, the current Doom cartridge and the Doom 1.9 shareware IWAD. The optional capture directory receives one raw RGBA stream per game at 160 × 144.

```sh
python3 experiments/benchmark_tex_prototype.py \
  --tex "/path/to/Maze B.gb" \
  --doom build/doom-native-posts.gbc \
  --wad /path/to/DOOM1.WAD \
  --csv build/tex-prototype-cadence.csv \
  --capture-dir /tmp/tex-doom-capture
```
