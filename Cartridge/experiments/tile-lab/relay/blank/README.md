# Using display wait time for camera preparation

The [v106 native cartridge](results/builds.csv) completes **339 frames in 13.56 seconds** on the uninterrupted controller run. [v105](../steps/README.md) completed 321. That takes continuous play from **23.67 to 25.00 FPS**. The primary walkway gained the most, rising from 26.68 to 30.46 FPS. The same area outside the primary cache still runs at 16.92 FPS.

## Gameplay measurements

[Timing](results/timing.csv) counts completed background page flips per emulated second with sound, weapons, enemies and both cache layers enabled. Each mean gives the six routes equal weight. The primary cache supplies precomputed views. The secondary grid projects reusable geometry when the camera leaves those views. Each route runs for 300 LCD refreshes except the two climbs and primary walk, which run for 150.

| Route | v105 FPS | v106 FPS |
|---|---:|---:|
| Primary turn | 33.646 | 34.443 |
| Primary fire | 32.452 | 33.049 |
| Primary computer fight | 25.683 | 26.877 |
| Primary walk | 29.466 | 31.855 |
| Primary green walkway | 26.678 | 30.461 |
| Primary stairs | 29.067 | 31.855 |
| **Primary mean** | **29.499** | **31.423** |
| Grid turn | 27.276 | 27.475 |
| Grid walk and turn | 24.488 | 24.886 |
| Grid reverse and turn | 27.674 | 27.674 |
| Grid computer fight | 19.113 | 19.511 |
| Grid green walkway | 16.724 | 16.923 |
| Grid stairs | 17.918 | 18.715 |
| **Grid mean** | **22.199** | **22.531** |

The [controller run](results/continuous.csv) starts from the title and includes movement, two firing sequences and a turn while walking. All five [segments](results/controls.csv) gained flips. The [recorded LCD](results/visible-controls.csv) changed 340 times in 809 intervals, up from 322. The longest unchanged stretch while facing an obstacle remained 804 ms. The [five separate recordings](results/visible-motion.csv) count changes to the visible image between adjacent captured refreshes. A page flip can repeat an image, and the HUD can change independently.

Across [21 nearby headings](results/headings.csv) the mean rose from 17.824 to 18.317 FPS. Nineteen gained flips and two tied. Twenty showed more LCD changes. The walkway at heading 30 tied at 16.525 flips per second but showed one fewer visible change, falling from 16.525 to 16.326 LCD changes per second. The seven stair angles averaged 18.658 FPS, up from 18.032.

## Where the time went

The [display profiler](slack106.py) follows a completed page from the end of object drawing to the LCD switch. It times the wait separately from simulation, camera work and transfer. It also reruns each route without hooks to check the timing. Across [all completed pages](results/slack.csv), the CPU spent **46,946 cycles waiting per page**, down from 58,522, a 19.8% saving. These totals use the rows with path `all` and weight each page equally.

* Previously the last input command could force an immediate wait for the display. [The new scheduler](build106.py) starts preparing the next view when play is active and the LCD is before scanline 108. The view can upload the queued page during its own work. The return path drains anything still pending before the music update. This overlapped 523 camera preparations with pending displays.
* Two checks after the weapon and monster updates can send a queued page when the LCD is on lines 126 through 143. This lets the existing transfer routine catch the upcoming vertical blank before another expensive simulation step. The checks initiated 45 uploads in 3,684 visits.
* Cached play can queue a completed redraw marked 2 under the ordinary display and weapon checks. Initialization marked 1 still goes straight to presentation. The noncached redraw decision is unchanged. The two mid-tick checks and final drain can also service pending pages in other views.
* The initial cutoff remains line 104. An extra command can start before line 56, previously 52. The existing two-tick weapon guard remains active. The code uses a 13-byte helper in the fixed bank at $00F1. An earlier placement ending at $3FFF failed the startup test and was discarded.

[Queue checks](results/queue-checks.csv) recorded 21 queued pages missing the first available blank, down from 28. None missed two. The primary walkway fell from 19 to 9, while the primary fight rose from 1 to 2, walking from 0 to 2 and stairs from 1 to 2. The broader object-to-display trace also includes immediate pages and starts timing earlier. It counted 29 late pages, down from 32. All 1,419 observed switches occurred during vertical blank. The [verifier](../frames/verifyqueue98.py) checked all 858 queued snapshots, including 25 redraws, against the submitted page. It checked background tiles, attributes, sprites and detail data in video memory at the flip.

## Experiments

The [isolated builds](results/speed.csv) each matched 123 static views. Camera overlap provided most of the gain. The extra time checks alone cost more than they saved on the grid. With the new overlap policy they also prevented late uploads.

| Change from v105 | Grid FPS |
|---|---:|
| Cached redraw eligibility alone | 22.232 |
| Camera preparation alone | 22.497 |
| Weapon and monster checks alone | 22.133 |
| Combined at the old extra-command cutoff | 22.531 |
| Combined with the cutoff at 56 | 22.531 |

[Trial code](trials106.py) reproduces all 98 runs across three sweeps, including repeated controls. In each row, `r` enables the redraw change, `v` sets the camera cutoff, and `c` selects checks after the weapon (1), monsters (2) and missiles (4). The remaining letters give the first line to check (`h`), initial queue cutoff (`d`) and extra command cutoff (`e`). The LCD column averages all 12 routes. The three CSVs reproduced byte for byte on a second run.

1. [26 pilot runs](results/pilot2.csv) compared check locations and a shorter redraw test. The short test also changed the noncached decision, so it was rejected.
2. [35 guarded runs](results/scan.csv) included a faster grid average of 22.664 FPS at cutoffs 118 and 64. That trial missed 39 blanks. Camera overlap alone missed 39 as well.
3. [37 timing runs](results/tune.csv) included the selected `r1v108c3h126d104e56`. It had the highest mean visible change rate in this sweep at 26.861 per second. Moving the final cutoff from 52 to 56 kept grid speed steady, increased the primary mean from 31.357 to 31.423 FPS and reduced late queued pages from 24 to 21. A cutoff pair of 100 and 52 reduced misses to 18 but brought the primary walkway below 30 FPS.

## Visual and gameplay checks

* All [394 matched frames](results/pixel-parity.csv) stayed identical, covering 366 backgrounds and 28 synchronized actor views. The [raw geometry comparisons](results/raw-bands.csv) covered 2,092 draws and 1,171,520 bands. The scheduler makes no change to the renderer or artwork.
* [PC frames downsampled in 4 × 4 blocks](results/accuracy.csv) still scored 38.0797% within two RGB555 steps per channel on the grid and 2.4996% exact. Only 20 of 123 grid poses met the 50% tolerance target. The primary score held at 36.2266%. All [1,734 sampled replay draws](results/holdout-summary.csv) used the cache, including 20 primary hits and 1,714 grid hits. Coverage of untested positions remains unknown.
* [Thirty input comparisons](results/input-checks.csv) matched 5,191 simulation ticks. First input timing and final health matched. In the [12 firing start tests](results/start-delay.csv), two ammo updates moved one refresh earlier and two moved one refresh later. Turn latency and final health were unchanged. The standard grid fight first showed an ammo drop at 151 ms, down from 167 ms.
* [All nine missions](results/check-missions.csv) recorded five shots each with no input overflow. [Map transition tests](results/resume.csv) cycled all three selectable qualities three times per build, including turns and firing. Every map opened with the queue cleared and returned to play in the expected view.
* ModRetro validated the 8 MiB MBC5 header. PyBoy 2.7.0 ran movement, turning, firing and map transitions. These timings are emulator measurements. A physical cartridge has not been tested.

## Remaining bottleneck

On the [grid stair run](results/frames.csv) the display wait fell from 52,999 to 32,553 cycles per interval. The grid still used 167,178 of 439,704 cycles there and 153,915 of 489,896 on the walkway. The [246 fixed draws](results/stages.csv) put terminal walls at 28,193 cycles per draw, ray projection at 26,764 and floor changes at 26,066. The next useful test is to reuse projected wall and floor endpoints across adjacent columns where geometry agrees, with exact depth and clipping comparisons at height changes.

## Reproduce

Follow the [v105 prerequisites](../steps/README.md#reproduce), then run from the repository root.

```sh
Cartridge/experiments/tile-lab/relay/blank/run.sh all
```

Use `build` for the native cartridges alone. The [runner](run.sh) includes `slack`, `queuecheck`, `resume`, `trials`, `compare`, `video` and the earlier verification tasks. The [layout check](bench106.py) pins v105 and permits changes within banks 238 and 242, the fixed helper and two checksum bytes. The linked images differ in 75 bytes.

Open `Cartridge/build/shared-v90/blank/both.gbc` and press **Start** for Shared Tiles. The same directory holds `pc-before-after.png`, `controls.mp4` and `motion.mp4`. The GB Studio browser export is unchanged.
