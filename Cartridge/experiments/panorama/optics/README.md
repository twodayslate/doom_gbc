# Panorama alignment probe

This 32 KiB Game Boy Color cartridge isolates two camera problems using three orange beacons and cyan wall guides. It uses original calibration artwork and runs independently of the game. Nothing in the release build imports the probe.

## Run it

From the repository root, run `./Cartridge/experiments/panorama/optics/run.sh`. The script defaults to the ModRetro Chromatic macOS toolchain. Set `PYTHON` to a Python executable with Pillow and PyBoy and `LCC` to GBDK's compiler to use a different installation.

The script regenerates the lookup table and graphics, compiles the ROM and exercises it with emulated controls. Look in `Cartridge/build/panorama/optics/` for `optics.gbc`, `results.json`, two native frames and `comparison.png`. The comparison crops out the control panel and enlarges the viewport 4× with nearest-neighbor scaling.

| Input | Action |
| --- | --- |
| Left / Right | Pan the camera |
| Up / Down | Move the center target closer or farther in steps of eight units |
| A | Toggle both projection and distance rules |
| B | Open or close the center gate |
| Start | Reset to the corrected view with the gate open at a target depth of 352 |

## What changed

The backdrop assigns equal horizontal space to equal changes in bearing. Pinhole projection bends the relationship between bearing and horizontal position. In the starting view the outer beacons land at x = 31 and 129, seven pixels inside their guides at 24 and 136. A symmetric 113-byte table maps the pinhole coordinate back to the panorama using `round(atan(abs(x - 80) / 80) * 320 / pi)` as the offset from center. Rounding the initial coordinate to a whole pixel limits precision.

The baseline hides all beacons beyond 176 units. The alternate rule preserves this near range and extends the limit for larger shapes to `clamp(10 * width, 176, 352)`. The multiplier comes from an 80-pixel focal length and an eight-pixel projected width. The 52-unit center target still spans about 12 pixels at 352 units. A separate gate test hides it at depths greater than 192 when closed.

## Measurements

The compiled ROM was checked in PyBoy in CGB mode. The pan test checks sprite positions in object attribute memory and verifies a lit pixel at each target core in the framebuffer. It uses 33 pan positions and includes guides with centers from x = 8 through 152. The table compares the same outer targets in both modes, excluding the center because the baseline hides it.

| Outer target measurement | Pinhole | Angular |
| --- | ---: | ---: |
| Matched observations | 46 | 46 |
| Maximum absolute error | 7 px | 1 px |
| Mean absolute error | 5.804 px | 0.065 px |

Including the center, all 79 corrected observations stayed within one pixel of the guide. All 140 visibility checks passed across 35 depths from 128 through 400, two gate positions and two modes. The center was visible at 352 and hidden at 360 in the corrected open view. Closing the gate hid the target at 200 and kept it visible at 192. The ModRetro emulator also displayed the corrected, baseline and closed-gate views.

The gate is a single opaque depth test for the middle target. The distance sweep uses equal axis distance and forward depth. The probe does not test arbitrary wall clipping, diagonal range estimates, full gameplay, physical hardware or frame rate.

## Record the comparison

After building, run `python3 Cartridge/experiments/panorama/optics/record.py` from the repository root with the same Python environment. The script requires FFmpeg with libx264 on the executable path. It writes a silent 18.55-second video to `Cartridge/build/panorama/optics/optics-comparison.mp4`.

Two PyBoy instances run the same ROM with different projection settings. After mode selection, both receive identical inputs. The script checks horizontal scroll on every frame and compares the range digits and expected center sprite visibility during pauses. It enlarges each complete framebuffer 5× with nearest-neighbor scaling. The labels and progress bar sit outside those frames.

The first pan shows the alignment error. At roughly 8 seconds the center target reaches 176 units. At 11 seconds the gate closes. The target then approaches the gate at 192 units before moving away and reappearing when the gate opens. The 1,108 frames use the emulated display refresh rate, which does not measure game rendering performance.
