# Entry hall graphics study

The revised panorama brings four brown pillars, a dark equipment wall and a blue basin back into the opening view. It changes the static entry hall in the Fast Play diagnostic ROM. Other rooms, live enemies, pickups, collision, HUD and weapon artwork use the existing game. The release and browser build are unchanged.

Run `./experiments/panorama/art.sh` from Cartridge with the same prerequisites as [the panorama study](README.md). The report copied to `build/panorama` sits next to the generated evidence.

[Previous and revised gameplay](art-comparison.mp4) · [PC and GBC frames](art-comparison.png) · [Three additional views](art-angles.png) · [Test ROM](shaded.gbc) · [Build digests](ART-SHA256SUMS)

## Reference comparison

The pool view uses the first frame from the project's PC mission starts fixture. The rear view uses the optional existing 160 × 112 reference under `build/source-bsp/pc-reference`, which has actors hidden. A fresh checkout without that file produces the pool comparison alone. The reference files are read only by the evaluation script. No reference pixels are in the tile generator. The GBC images are native emulator captures from the same starting position, looking forward and backward.

| Facing | Previous RGB error | Revised | Reduction | Previous error over tile averages | Revised |
|---|---:|---:|---:|---:|---:|
| Pool | 28.08 | 19.41 | 30.9% | 24.24 | 14.06 |
| Entrance door | 59.76 | 45.06 | 24.6% | 42.03 | 30.93 |

The score is mean absolute error per RGB channel on a 0–255 scale over the full 160 × 112 playfield. Lower is closer. The PC start viewport is area-resampled from 320 × 168. The secondary score compares the average colors of corresponding 8 × 8 regions. The weapon and actors are included where present. Two samples cannot establish a level-wide fidelity percentage. The corpse in the PC pool view appears later in the GBC approach. The entrance door still looks wider and has less surface detail. These differences contribute to the scores.

## Design and trials

- **Framing.** The 90° perspective study narrowed the 112.5° panorama and brought the positions of the columns closer to the PC view. The 80 stored bearings use 128 bytes per position. The art build kept this format and the 256 hardware scroll phases.
- **Materials.** The first art pass made all four columns too dark, and repeating the same diagonal floor texture produced arrows. Keeping perpendicular pillar faces separate during compression restored the lit edges. Distance controls which surfaces appear recessed. Shallow water uses a separate boundary pattern to reduce holes at narrow transitions.
- **Floor and ceiling.** A second pass mirrored adjacent cells into small, busy diamonds. Four bearings now form a larger 32 × 16 pattern across two rows. Ceiling seams are spaced separately. The SM83 code changes only the intended background patterns across the visible tiles and one extra scroll column.
- **Lighting.** The first revised door scored 50.45. Alternating the light strip orientation and varying the shading over the height of the metal panels brought it to 45.06. The new artwork replaces only 18 reserved patterns. The existing palette and the live renderer's tiles are untouched.

The final cartridge is 8,388,608 bytes. It reuses 40 data banks from the other graphics modes, leaving Fast Play available in this diagnostic build. The panorama payload occupies roughly 903 kB. Its compressed profiles disagree with 3.54% of the offline material bands. The median, 95th percentile and maximum errors of the packed wall distances are four, 12 and 32 world units relative to the precompressed four-unit distances. Camera snapping, field curvature and the angle correction introduce additional errors. The floor pattern is tied to angle and row, so it can slide during motion.

## Matched controller trials

| Background updates per second | Previous panorama | 90° framing | Revised graphics |
|---|---:|---:|---:|
| Turn | 34.84 | 34.84 | 34.84 |
| Walk | 28.87 | 29.86 | 28.87 |
| Off-center walk | 27.87 | 29.37 | 28.87 |
| Diagonal | 26.05 | 26.05 | 26.05 |
| Walk and turn | 34.98 | 33.70 | 33.70 |
| Pool turn | 33.60 | 33.85 | 33.35 |
| Turn and fire | 30.86 | 31.11 | 31.11 |
| Walk and fire | 23.35 | 25.52 | 24.43 |
| Mixed route | 15.61 | 14.97 | 15.17 |

The timing script counts distinct decoded backgrounds on the emulated LCD clock. The six video cuts preserve all 970 refreshes, including repeated frames, without audio. Two live soldiers are staged during the firing trials only. The longest hold while advancing and firing was still 218 ms. The mixed route used the panorama on 213 of 366 draws. Identical input can produce different game states as the update rate changes. The player finished the mixed route at 58 health in the revised build and 100 in the previous panorama.

The revised build passed 7,232 native lookup checks and 384 comparisons of the first live draw after leaving the panorama. The external ledge test exercised six moving routes and incoming fire. The Chromatic plugin validated the cartridge and ran a boot, movement and firing check. Physical hardware remains untested.

[Before](trim.csv) · [Framing](framing.csv) · [Revised](shaded.csv) · [Color scores](art-metrics.json) · [Lookup checks](shaded-check.log) · [Boundary comparisons](shaded-boundary.log) · [Ledge checks](shaded-ledge.log)

## Continuous gameplay recordings

The two silent MP4 files show the full 160 × 144 game display enlarged 6×. Each run boots its existing cartridge in PyBoy, presses Start and records every display refresh from the first walk across the pool through the door and the fight in the computer room. The recordings use only controller inputs. The soldiers start at their normal positions. No saves, memory changes, diagnostic overlays or interpolated frames are used.

From `Cartridge` with the PyBoy interpreter and FFmpeg with libx264 available, run

```sh
python3 tests/record_gameplay.py build/panorama/shaded.gbc build/gameplay/Hangar-Shaded.mp4 --extra-burst
python3 tests/record_gameplay.py build/doom-fast-v84.gbc build/gameplay/Hangar-v84.mp4
```

The first 1,209 refreshes follow the same controls in both runs. The revised build needed another burst to finish the encounter, so the clips have different endings. The shaded run lasted 23.05 seconds with 18 shots and 58 health remaining. The v84 run lasted 21.68 seconds with 15 shots and 100 health remaining. Both preserve the native display timing, including repeated frames. Neither cartridge includes the standalone optics probe.
