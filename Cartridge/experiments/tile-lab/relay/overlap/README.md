# Drawing the next frame during the display wait

The [v111 native Game Boy Color build](results/builds.csv) raised continuous play from **25.00 to 25.73 FPS** and the six-route grid average from **23.19 to 24.55 FPS**. The largest gain came on the straight approach, from 27.87 to 31.46 FPS. The walkway and stairs still fall below 20 FPS.

## What changed

In v110 a completed background could wait for the LCD while the CPU processed commands and prepared the next camera. At the end of camera preparation the CPU stopped to present that background, even when much of the current screen was still being scanned out.

The [new scheduler](overlap111.asm) lets Shared Tiles start drawing into the opposite WRAM bank while the completed background waits. A page must be presented before the next HUD or object pass can reuse the staged sprite data. The other graphics modes keep the camera boundary.

* On a grid projection both column loops now check the display deadline between rays, when the renderer has restored the ROM bank. The next ray selects its own cartridge RAM bank. The code also services a pending page before long floor preparation, fallback rendering and tile packing.
* On a precomputed view the decoder can present after its directory lookup or between rows. It restores cartridge RAM bank 3 before reading the directory and saves both row cursors during an upload. The row call runs after the decoder restores the low and high ROM bank selectors and reenables interrupts.
* The [linker](build111.py) checks the v110 hash and displaced instructions. The grid check uses 16 bytes following the boot DMA source. Neither the cache corpus nor the cartridge size changed. The cartridge remains 8 MiB with MBC5 and 32 KiB RAM.

## Gameplay results

[Timing](results/timing.csv) counts completed background page switches per emulated second. The twelve tests use both cache layers with simulation, objects and sound running. Walk and climb each cover 150 LCD refreshes. Other individual routes cover 300. Means weight each route equally.

| Route | [v110](../slopes/README.md) FPS | v111 FPS |
|---|---:|---:|
| Grid straight approach | 27.873 | 31.456 |
| Grid curve | 25.484 | 26.877 |
| Grid reverse and turn | 28.271 | 31.058 |
| Grid computer fight | 19.909 | 20.307 |
| Grid walkway | 18.516 | 18.516 |
| Grid stairs | 19.113 | 19.113 |
| **Grid mean** | **23.194** | **24.555** |
| Primary turn | 34.642 | 35.040 |
| Primary firing | 33.049 | 34.045 |
| Primary computer fight | 26.877 | 26.877 |
| Primary walk | 31.855 | 33.049 |
| Primary walkway | 30.859 | 31.257 |
| Primary stairs | 32.253 | 32.651 |
| **Primary mean** | **31.589** | **32.153** |
| [Continuous controller run](results/continuous.csv) | **24.997** | **25.734** |

The continuous run delivered 349 frames over 810 LCD refreshes, up from 339. Counting actual [visible changes](results/visible-controls.csv) gave 351 versus 340, including HUD and sprite updates. [Five recorded routes](results/visible-motion.csv) gained 7, 18, 1, 1 and 2 visible changes respectively, with no increase in their longest holds.

The [21 additional starting angles](results/headings.csv) averaged 19.27 FPS, up from 19.07. Thirteen improved and six tied. The stairs lost one frame each at headings 124 and 132. The longest hold increased from 117 to 134 ms in the grid fight at heading 222. At stair heading 124 it fell from 100 to 84 ms.

## Where the time went

The [frame trace](results/frames.csv) found 29,036 CPU T-cycles spent waiting per grid interval, down **38.9%** from 47,494. This is the mean of the six route means. Primary wait fell from 45,330 to 35,343 cycles. The grid projection itself rose slightly from 117,177 to 117,609 cycles per interval.

[Grouping by scanline](results/windows.csv) measures each completed page from the end of object drawing. The bin populations change because the new schedule changes when subsequent work finishes.

| LCD line when ready | v110 pages | v111 pages | v110 wait per page | v111 wait per page |
|---|---:|---:|---:|---:|
| 0–31 | 438 | 351 | 69,403 | 34,524 |
| 32–63 | 329 | 351 | 45,416 | 32,768 |
| 64–95 | 215 | 293 | 31,090 | 27,232 |
| 96–127 | 192 | 282 | 23,250 | 24,622 |
| 128–143 | 162 | 141 | 11,667 | 11,680 |
| 144–153 | 106 | 78 | 94,613 | 102,438 |

Pages completed during vertical blank can have insufficient time left for the transfer. The [whole-page trace](results/slack.csv) counts 25 visible-period pages that missed a blank, down from 30. The narrower [queued-page test](results/queue-checks.csv) counts 20 misses out of 891, down from 23 out of 872. No queued page missed two blanks. Primary combat rose from two to five misses, while the grid walkway fell from five to zero. All 1,496 observed page switches took place in vertical blank.

## Experiments and choice

An early prototype allowed the next entire draw to run without internal display checks. On the straight approach alone it missed 113 blanks. An initial column and row check reduced the total across twelve routes to 64, with a 24.42 FPS grid mean. This prompted separate limits for starting a lookup and for the longer work around each loop. A one-tick weapon guard also let the first ammo update slip by 33 ms at some starting delays. The original two-tick guard stays in place.

| [Linked variant](results/speed.csv) | Primary FPS | Grid FPS | Queued misses |
|---|---:|---:|---:|
| v110 | 31.589 | 23.194 | 23 |
| Next draw setup only | 31.655 | 23.227 | 33 |
| Setup and grid checkpoints | 32.286 | 24.355 | 28 |
| Setup and primary row checkpoints | 32.286 | 23.360 | 23 |
| Both paths at initial limits | 32.286 | 24.322 | 26 |
| Both paths at selected limits | 32.153 | 24.555 | 20 |

The [52 initial runs](results/trials.csv) and [48 follow-ups](results/refine.csv) cover 99 distinct ROMs with one repeated configuration. Both CSVs reproduced byte for byte. The two highest grid scores of 24.6542 FPS missed 31 and 32 blanks. The selected build preserved or improved all twelve standard route rates while bringing queued misses below v110.

The selected cutoffs are LCD lines. Initial queueing ends at 102, extra commands at 76, camera admission at 104 and the late simulation check begins at 114. Pending pages can enter the lookup before 98, continue after a primary hit before 100, and advance between grid columns before 122 or primary rows before 126.

## Correctness and limits

* [Queue checks](../frames/verifyqueue98.py) verified all 891 queued snapshots against their uploads. The next draw began with a pending page 368 times. The checks cover page identity, maps, attributes, detail tiles, sprite tiles, OAM and the HUD boundary.
* [Moving background checks](results/overlap-checks.csv) found v110 camera and sector matches for 1,291 of 1,498 v111 draws. All 1,291 matched the visible tile numbers and attributes, including 179 that served a display request during rendering. Unmatched draws are excluded. [Raw projection checks](results/raw-bands.csv) compared 2,092 draws and 1,171,520 bands.
* All [394 matched screenshots](results/pixel-parity.csv) were identical. Across 123 poses the [downsampled PC comparison](results/accuracy.csv) remained 38.0797% on the grid within two RGB555 steps per channel and 2.4996% exact. Only 20 grid views reached 50% tolerance. Primary agreement remained 36.2266%. All [1,734 replay draws](results/holdout-summary.csv) used a cache. This sample cannot establish coverage of every possible pose.
* [Input replay](results/input-checks.csv) matched 5,194 ticks. All [12 delayed starts](results/start-delay.csv) retained the same first turn, first ammo update, shot count and final health. [Menu tests](results/resume.csv) cycled all three graphics modes. The separate ModRetro PyBoy 2.7 session also checked movement in both directions, turning, shooting and map return on the final ROM. No physical hardware test was performed.

## Next bottleneck

The [grid stage](results/frames.csv) still takes 164,027 cycles on stairs and 150,221 on the walkway. The [isolated stage profile](results/stages.csv) puts walls, ray traversal and floor drawing near 25,000–28,000 cycles each across the test set. Time those three on multi-height views specifically. The new display checks help least when a frame already spends most of its time on geometry.

## Reproduce

Follow the [v110 prerequisites](../slopes/README.md#reproduce). From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/overlap/run.sh all
```

Set `PYTHON` to choose the interpreter. The runner supports `build`, `windows`, `queuecheck`, `trials`, `verify`, `check`, `compare` and `video` separately. FFmpeg is needed for the videos. Use `Cartridge/build/shared-v90/overlap/both.gbc` and press **Start** for Shared Tiles. The same directory contains `motion.mp4`, `controls.mp4` and `pc-before-after.png`. This is the native experiment. The GB Studio browser export is unchanged.
