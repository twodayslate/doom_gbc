# Faster column packing and floor edges on Game Boy Color

The [v102 cartridge](results/builds.csv) averages **21.50 FPS** across six moving Hangar routes, up 1.73% from [v101](../objects/README.md). The biggest gain is on the green walkway. Combat and stairs still run below 20 FPS when the renderer uses the secondary grid. The 8 MiB cartridge runs in PyBoy with sound and actors enabled. Physical hardware remains untested.

## Gameplay

[Timing](results/timing.csv) counts completed background flips per emulated second. The mean weights each of the first six rows equally. Each route uses 300 LCD refreshes except the stairs, which use 150. The last two rows are separate tests.

| Route | v101 FPS | v102 FPS |
|---|---:|---:|
| Offset turn | 27.076 | 27.276 |
| Walk and turn | 22.896 | 23.294 |
| Reverse and turn | 26.479 | 27.076 |
| Computer room fight | 18.117 | 18.516 |
| Green walkway | 15.529 | 16.126 |
| Stair climb | 16.724 | 16.724 |
| **Six-route mean** | **21.137** | **21.502** |
| [21 difficult starting angles](results/headings.csv) | 16.667 | 17.245 |
| [Continuous play](results/continuous.csv) | 23.154 | 23.449 |

Eighteen difficult starts improved and two tied. Stair heading 129 lost one background update, from 16.724 to 16.326 FPS. Both builds still showed 16.326 visibly different frames per second at that heading. The six primary-cache routes bypass the changed grid routines. The primary-cache fight held at 25.683 FPS.

The [walkway video](results/visible-motion.csv) shows 81 visible changes, up from 78. Its longest hold dropped from 100 to 84 ms. The offset fight fired 13 shots with a 167 ms first ammo change on both builds. The longest hold in the 12 timed routes was still 134 ms. The [continuous run](results/visible-controls.csv) separately includes the same 804 ms unchanged view on both versions while holding forward against an obstacle.

## Where the time went

Across [594 moving draws](results/columns.csv), 54,151 of 166,320 tile and attribute pairs already matched the destination. They were scattered. Only 582 of 11,640 columns matched the previous draw on the same display page. That drops to 1 of 1,520 on the walkway and 14 of 800 on the stairs. A neighboring column matched in 1,010 of 11,286 pairs. Checking and saving entire columns would add work on almost every draw. The packer also uses the destination as scratch storage before the writer finishes it.

Instead, the new code uses fixed addresses and the [observed distribution of tiles by row](results/rows.csv). These are [mean CPU cycles per completed interval](results/frames.csv), averaged across the six moving routes. Different builds present different numbers of frames. The [246 fixed draws](results/profile.csv) give a separate measure at equal poses.

| Stage | v101 | v102 | Reduction |
|---|---:|---:|---:|
| Packing | 31,595 | 26,452 | 16.3% |
| Sky and shoreline | 17,953 | 13,825 | 23.0% |
| Final tile writing | 48,479 | 47,811 | 1.4% |
| Whole interval including waits | 414,075 | 405,648 | 2.0% |

* **Packing, bank 116.** The [packer](pack102.asm) specializes all 20 column addresses. Ordinary band pairs go directly to known output cells. Joined surfaces use split address tables and alternate between the tag and attribute planes. The [linker](pack102.py) verifies both source layouts and the two private-buffer page crossings at column 9 row 1 and column 18 row 3, with zero-based indices.
* **Floor edges, bank 236.** The [shore pass](shore102.asm) checks each row independently. Empty rows leave the encoded history intact. For a continuous dry run, vertical neighbors cannot affect the output. Wet runs can skip the full lookup when the southern neighbor is also wet. The [linker](shore102.py) checks these results against the original lookup table. Mixed edges still go through the existing contour routine. Walkway relief cost fell from 49,283 to 39,640 cycles.
* **Tile writing, bank 118.** The [writer](writer102.asm) separates tile and attribute lookup pages. A seven-bit ramp index leaves the high bit available for tint selection. The middle rows favor walls in the branch order. All tags retain a fallback.

## Trials and rejected changes

| [Isolated change](results/speed.csv) | Mean FPS | Fight | Walkway | Stairs |
|---|---:|---:|---:|---:|
| Original | 21.137 | 18.117 | 15.529 | 16.724 |
| Packing only | 21.303 | 18.516 | 15.529 | 16.724 |
| Shore only | 21.236 | 18.316 | 15.728 | 16.724 |
| Writer only | 21.170 | 18.316 | 15.529 | 16.724 |
| All three | 21.502 | 18.516 | 16.126 | 16.724 |

The [packer trials](results/pack-trials.csv) progressed from unrolled headers through absolute stores and split join addresses. Pilot 4 won. Switching back to full 16-bit increments everywhere gave up roughly 1,000 cycles per draw. The [combination log](results/trials.csv) includes earlier writer variants wr0–wr3, the same variants with packer pilot 3 (pw0–pw3), and three sky loop sizes (s1, s2 and s3 for two, five and four cells per iteration). In the combined cases p uses packer 4, s/t/u select those three sky passes and w selects writer wr2. The suffix w1 selects wr1. The selected build is psw. Early pilots lack separate relief timings.

Five [raster trials](results/raster-trials.csv) changed height projection and clipping. The four that passed the short visual check all reduced standalone FPS. Trial 3 appeared to reach 22.53 FPS with the selected changes but broke the shared upper clip. At camera (1205, 1232, 128), column 5 band 1 changed from 0 to 7. The ray records alone passed, so checking the painted spans was essential.

Combining trial 1 with the selected changes reached 21.57 FPS. Stairs still tied. [Continuous play](results/rise-continuous.csv) fell to 23.375, [difficult angles](results/rise-headings.csv) fell to 17.226 and [late pages](results/rise-queue-checks.csv) rose from 16 to 18. The released experiment keeps bank 115 unchanged. Scratch variants are historical measurements. The runner rebuilds the three isolated passes and the combined cartridge.

## Image quality and correctness

* [394 matched views](results/pixel-parity.csv) had zero pixel changes, including 366 backgrounds and 28 synchronized actor views. All 36 [ordinary six-refresh actor comparisons](results/elapsed-actors.csv) also matched. Replaying [1,363 actor states](results/object-checks.csv) preserved the checked outputs.
* [PC accuracy](results/accuracy.csv) on the forced grid stayed at 38.0797% within two RGB555 steps per channel against the 4 × 4 reference. Exact agreement stayed at 2.4996%. Only 20 of 123 views reached 50% under the tolerance. The [1,734 replay maps](results/holdout-summary.csv) had 100% cache hits and unchanged desktop agreement of 60.8662%. The desktop projector and the PC reference are different comparisons.
* [4,096 packing panels](results/pack-check.csv) matched all 16,777,216 checked WRAM bytes. [1,536 shore tests](results/shore-check.csv) covered both pages and all four floor phases. The [writer](results/writer-check.csv) matched 4,483 panels. The [raw span comparison](results/raw-bands.csv) covered 2,092 draws per build.
* [5,178 replayed command ticks](results/input-checks.csv) matched across 30 cases. All [12 first-shot delays](results/start-delay.csv) reproduced the same results. [16 of 695 queued pages](results/queue-checks.csv) missed one refresh, previously 16 of 669. No page missed two. All [nine missions](results/check-missions.csv) fired five shots each without queue overflow. ModRetro validated the MBC5 header and ran walking, turning, reversing and shooting through emulator frame 808.

## Remaining bottleneck

The moving grid still takes 125,879 cycles per interval on average and 179,015 on the stairs. The [fixed-camera breakdown](results/stages.csv) attributes 29,619 cycles to terminal walls, 27,610 to the grid kernel and 26,516 to floor changes. The next test should measure reuse of projected height and clipping results across adjacent rays before allocating another lookup table. The ceiling regression makes full span comparisons important even when every source ray matches.

## Reproduce

Follow the [v101 prerequisites](../objects/README.md#reproduce). From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/reuse/run.sh all
```

Use `build` for just the linked cartridges. The [runner](run.sh) also supports columns, packcheck, shorecheck, writercheck, components, frames, compare, report and video. The [layout check](bench102.py) pins the previous image and limits changes to banks 116, 118, 236 and the two checksum bytes. The source GB Studio export stays unchanged.

Start `Cartridge/build/shared-v90/reuse/both.gbc` with **Start** for Shared Tiles. The same directory holds `motion.mp4` for timed routes, `controls.mp4` for continuous play, and `pc-before-after.png` for matched PC comparisons. ROMs and media stay local.
