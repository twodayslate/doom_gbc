# Actor drawing and first-shot latency on Game Boy Color

The [v101 build](results/builds.csv) reached **21.14 FPS** across six moving routes, up 2.74% from [v100](../walls/README.md). Continuous play reached **23.15 FPS**. The computer room still runs below 20 FPS on the secondary grid. These are PyBoy measurements with the native cartridge, sound and enemies enabled. Physical hardware remains untested.

Start `Cartridge/build/shared-v90/objects/both.gbc` with **Start** for Shared Tiles. This is a linked experiment. The GB Studio export, source assets and earlier builds are unchanged.

## Gameplay

[Route FPS](results/timing.csv) counts completed background flips per emulated second. Each of the six routes below has equal weight. The angle sweep and continuous run are independent checks.

| Route | v100 FPS | v101 FPS |
|---|---:|---:|
| Offset turn | 26.280 | 27.076 |
| Walk and turn | 22.298 | 22.896 |
| Reverse and turn | 25.882 | 26.479 |
| Computer room fight | 17.321 | 18.117 |
| Green walkway | 15.330 | 15.529 |
| Stair climb | 16.326 | 16.724 |
| **Six-route mean** | **20.573** | **21.137** |
| [21 difficult starts](results/headings.csv) | 16.212 | 16.667 |
| [Continuous play](results/continuous.csv) | 22.711 | 23.154 |

Sixteen starts improved and five tied. The offset fight fired 13 shots on each build. Time to the first ammo change fell from 184 to 167 ms. The worst hold in the 12 timed routes fell from 167 to 134 ms. In the [video samples](results/visible-motion.csv) the same fight improved from 17.18 to 18.18 visibly different images per second. The [continuous recording](results/visible-controls.csv) still includes an unchanged view for 804 ms on both builds. During those 48 refreshes the player holds forward at (1856, 896), the command count advances from 219 to 246, and turning moves the view again.

## What changed

The [actor trace](results/actor-costs.csv) follows complete passes through bank 241, including time spent calling other banks. The weapon alone accounted for one third of the offset fight's object cost. Across the six routes, average [object time per displayed interval](results/frames.csv) fell 24.2%, from 31,651 to 23,991 CPU cycles.

| Computer fight, cycles per actor pass | v100 | v101 |
|---|---:|---:|
| Weapon and setup | 23,664 | 20,541 |
| Visible list scan | 4,632 | 1,024 |
| Projected height | 10,095 | 1,802 |
| Picture lookup | 8,159 | 3,814 |
| **Whole pass, including remaining work** | **70,941** | **52,367** |

- [Scanning](scan101.asm) indexes the two nine-byte records directly and checks the signed screen interval once. [Height projection](height101.asm) combines the near limit and projection flag in one byte, then uses the verified nine-bit scale range. Far division is still expensive.
- [Image lookup](picture101.asm) checks existing atlas entries locally. A hit falls from 4,651 to 796 cycles. Index and size misses cost an extra 312 and 332 cycles respectively. The [weapon code](gun101.asm) checks both existing VRAM pages, caches unshifted layouts and reads the strip count from a 48-byte table derived at link time. A repeated layout falls from 1,428 to 615 cycles. The two active pages remain separate.
- [Gunshot alerts](alert101.asm) read a sector's adjacency list in one bank switch. An interrupt-protected 43-byte reader runs from a temporary stack frame, restoring the code bank before interrupts resume. The loader uses 48 more bytes of stack on a cold lookup. The maximum list is 16 edges. Both flood passes still check live heights, carry sound across at most one sound barrier and accumulate heard bits. Cached calls retain their previous path. The [nine-map test](results/alert-checks.csv) fell from 33,112,912 to 8,427,248 cycles across 72 calls. This saved 74.5% on that mix of calls. It does not recur on every shot.
- The [tile writer](writer101.asm) orders strip pages by traversal and handles common floor tags early. Average moving cost fell 4.2%, from 50,623 to 48,479 cycles. The [fixed-camera test](results/profile.csv) went the other way, from 40,098 to 40,886 cycles. The [seven writer trials](results/writer-trials.csv) include the rejected static ceiling shortcut and early join tests.
- The [game loop](build101.py) refreshes the stationary shortlist on every actor step. It also sends a finished frame immediately when the weapon timer has one or two ticks remaining. This avoids queuing the frame behind an expensive shot. Other frames use the previous scanline limits of 72 and 48.

## Selection and tradeoffs

[Component measurements](results/speed.csv) isolate each change. Actor drawing alone reached 20.805 FPS, the writer 20.606, hearing 20.573 and timing 20.473. Timing alone slowed the offset fight. The combination gives smoother delivery during shooting.

The [31 trials](results/object-trials.csv) include baseline, feature combinations and scheduling alternatives. After the @ sign the four values give the scanline deadline, extra-command cutoff, weapon timer window and number of actor updates before refreshing a still view. The writer plus actors reached 21.170 FPS but one deferred page missed six blanks. Adding hearing reached 21.203 FPS and reduced the worst miss to three blanks. That build still took 218 ms for the first ammo change in the primary-cache fight. The selected 72/48/2/1 build reached 21.137 FPS, took 167 ms, and missed at most one blank per queued page. A 65/48/2/1 trial reduced missed blanks further but lost a stair frame and lowered the mean to 21.070 FPS.

[Queue checks](results/queue-checks.csv) verified all 1,337 completed uploads. Sixteen of 669 deferred pages missed one blank, versus 18 of 753 before. No queue overflow occurred.

## Visual and gameplay checks

- The [PC comparison](results/accuracy.csv) still scores **38.0797%** within two RGB555 steps per channel at 4 × 4 downsampling, **2.4996%** exact, over 123 forced grid views. This measures backgrounds. The primary cache scored 36.2266%. All [1,734 replay maps](results/holdout-summary.csv) matched v100, with 20 primary hits and 1,714 grid hits. This establishes coverage of the recorded run.
- All 366 background images matched. The original [six-refresh test](results/elapsed-actors.csv) matched 25 of 28 scored actor images. Three computer-room captures changed by 438, 652 and 438 pixels. Faster startup and the shorter stationary refresh interval change which enemy pose is on screen.
- A [separate diagnostic](synced101.py) expires the stationary list once on both builds at command 28 and captures the first LCD scan after command 29 reaches OAM. All [28 paired actor images](results/synced-actors.csv) matched under those conditions. The [394-image report](results/pixel-parity.csv) uses those synchronized images. No speed test uses this override. Replaying [1,335 actual actor passes](results/object-checks.csv) from identical emulator state also matched all staged sprite tiles, OAM and checked metadata byte for byte.
- [30 input runs](results/input-checks.csv) matched across 5,170 replayed simulation ticks, including movement, ammo, health, objects and projectiles. With ordinary refresh-timed input, 29 of 30 runs ended with the same health. The primary-cache fight sampled the first turn at tick 26 instead of 24. Turning took 33 ms instead of 17 ms and health ended at 10 instead of 28. In [12 starting delays per build](results/start-delay.csv), health matched at every common first-command tick. Both builds ended at 10 HP when starting at tick 26.
- Tests covered [80,320 scans](results/scan-checks.csv), [35,385 heights](results/height-checks.csv), [6,400 atlas lookups](results/picture-checks.csv), [6,720 weapon transitions](results/gun-checks.csv), [4,483 tile panels](results/writer-check.csv) and [2,092 raw draws](results/raw-bands.csv). All [nine missions](results/check-missions.csv) fired five shots each. ModRetro validated the 8 MiB MBC5 header and ran walking, reverse, turning and firing to emulator frame 971.

## Remaining cost

The [six moving routes](results/frames.csv) still spend about 125,800 cycles per interval in the grid. The stairs take 177,406. The [fixed draws](results/profile.csv) spend 138,382 cycles rasterizing, 31,613 packing and 40,886 writing tiles. A useful next experiment is to skip repacking and rewriting a tile column when its projected bands, palette and destination page are all unchanged. The walkway also spends 100,795 cycles in simulation per displayed interval.

## Reproduce

Follow the [v100 prerequisites](../walls/README.md#reproduce) and run from the repository root.

```sh
Cartridge/experiments/tile-lab/relay/objects/run.sh all
```

The [runner](run.sh) supports separate build, costs, trials, components, starts, objectcheck, compare, report and video steps. The [linker](build101.py) verifies the input hash. The [layout check](bench101.py) limits changes to banks 118, 238, 241 and 247 plus the checksum. The individual writer pilots are historical observations. The trials command rebuilds the 31 combinations using the selected writer.

Builds and media stay in `Cartridge/build/shared-v90/objects/`. Open `motion.mp4` for paired timed routes, `controls.mp4` for continuous play, `pc-before-after.png` for PC comparisons, and `elapsed-cached.png` for the ordinary and synchronized actor frames.
