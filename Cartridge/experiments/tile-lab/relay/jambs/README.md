# Faster stair drawing and a safer display switch

The [v113 native build](results/builds.csv) reduced the cost of drawing dry stair risers by **13.3%** during the climb. The player sees a smaller difference. [Continuous play](results/continuous.csv) rose from 352 to 353 completed frames in 810 refreshes, or **25.956 → 26.029 FPS**. The stairway and walkway remain below 20 FPS on the secondary grid.

## What changed

The [wall trace](results/wall-times.csv) follows the last surface hit by a ray through its adjacent ceiling, floor and wall. In v112, 1,534 of the 1,808 non-door wall hits on the walkway had partially covered openings. These cannot reuse the whole-wall cache.

The selected build uses four changes, identified by `bfsx` in the experiments.

* **b** speeds up the [floor shade copy](jambs113.asm). It increments the low byte of the destination between stores. The [linker](build113.py) checks that bands 12 through 27 stay on one memory page for all 20 private columns and 64 shared slots. Two private columns span pages earlier in the column, outside these writes.
* **f** gives the floor at the end of a ray its own material dispatch. The existing clipped start and height select the shade strip or solid material. The shorter [v112 strip table](../terraces/build112.py) makes room in bank 115. The projection, trim and wall material stay the same.
* **s** uses the [projected stair crest](risers113.asm) to avoid a second clipping test on exposed dry risers. The linker checks monotonic projection for all 40 input heights at every depth. The ordinary clip routine still handles crests at or above the top limit. The one-band edge, hidden surface and sprite support data are preserved.
* **x** rechecks the LCD line immediately before a late transfer. [The new guard](blank113.asm) runs only on the line-147 branch. The v112 frame deadlines and cache data are unchanged.

### Why the display guard matters

During tuning, four combinations switched the background at line 0 in LCD mode 2 on the walkway. The renderer had sampled line 147 when no extra tile upload was pending. By the time it decided to start copying, that reading could be stale.

[Replaying the four failures](results/boundary.csv) with only the guard added removed all four out-of-blank switches. The affected tests delayed a frame rather than risk changing the image during scanout. In the selected build, all switches in the twelve standard routes occurred on lines 146–151. This check addresses the observed failure on experimental schedules. It does not establish that the released v112 build showed it.

## Timing

[Gameplay measurements](results/timing.csv) count background page switches per emulated second with both caches, simulation, actors, weapons and sound running. The two climbs and primary walk use 150 refreshes each. All other individual routes use 300. Route means give each route equal weight.

| Route | [v112](../terraces/README.md) FPS | v113 FPS |
|---|---:|---:|
| Grid straight | 31.656 | 31.656 |
| Grid curve | 27.076 | 27.276 |
| Grid reverse | 31.058 | 31.058 |
| Grid fight | 20.307 | 20.307 |
| Grid walkway | 18.715 | 18.715 |
| Grid stairs | 19.511 | 19.511 |
| **Grid mean** | **24.7205** | **24.7538** |
| **Primary mean** | **32.3192** | **32.3192** |
| **Continuous** | **25.956** | **26.029** |

* [Continuous visible updates](results/visible-controls.csv) rose from 352 to 354. A change counts when at least 1% of the upper 160 × 112 pixels differ from the last counted image. The [five recordings](results/visible-motion.csv) gained one change each on the curve and walkway. Straight, climb and combat held steady. The longest holds were unchanged on these recordings.
* [Display timing](results/queue-checks.csv) shows 30 of 898 queued frames missed one blanking interval, up from 26 of 892. None missed two. Payloads matched at upload. These delays are distinct from switching outside vertical blank.
* The [21 additional starts](results/headings.csv) averaged 19.369 FPS, up from 19.331. Seven gained frames, ten tied and four lost frames. Visible change rates improved on ten and fell on one, walkway heading 27. The longest hold rose from 84 to 100 ms at stair heading 124 and fell from 134 to 117 ms at fight heading 219.

### Where the savings went

| CPU T-cycles | v112 | v113 |
|---|---:|---:|
| Moving stairs, dry risers per projection | 21,378 | 18,531 |
| Moving stairs, whole projection | 163,122 | 159,350 |
| Moving walkway, terminal surfaces per projection | 35,467 | 34,455 |
| Moving walkway, whole projection | 150,128 | 149,403 |
| Fixed views, all floors | 25,122 | 24,218 |
| Fixed views, terminal surfaces | 27,677 | 27,687 |
| Fixed views, whole projection | 130,146 | 129,154 |

[Moving camera traces](results/moving.csv) exclude presentation time. They can sample different intermediate poses. The [246 fixed draws](results/stages.csv) show a 3.60% floor improvement, a 0.04% increase in terminal surface time and a 0.76% reduction in total projection time.

The [frame trace](results/frames.csv) explains the flat stair FPS. Across 48 complete intervals the grid work fell by 3,745 cycles per interval, while waiting for the LCD grew by 3,669. Total time stayed within one cycle of 424,270. The next useful experiment is to move independent work into this wait while tracking how many frames miss a blank, especially on the stairs.

## Experiments and checks

[24 renderer variants](results/variants.csv), [column limits](results/scan.csv), [polling refinements](results/refine.csv), [transfer and palette changes](results/display.csv), [late admission rules](results/admission.csv), [the conditional recheck](results/confirm.csv) and [final timing combinations](results/window-trials.csv) produced 448 completed route sets across 446 distinct hashes. The [first rejection](results/scan-rejected.csv) and [three additional rejections](results/refine-rejected.csv) are recorded separately.

| Trial | Grid FPS | Outcome |
|---|---:|---|
| c, shared flat ceiling shortcut | 24.7207 | One extra curve update, one fewer in reverse |
| p, longer alternating wall loop | 24.7205 | No average gain |
| r, compact shade strips | 24.6873 | Used for space in the new terminal path |
| u, inline plain terminal ceiling | 24.6542 | Lost two walkway frames |
| s, isolated dry risers | 24.6873 | Faster drawing, lower fight and reverse FPS |
| f, direct terminal floor | 24.7205 | Walkway improved but reverse lost a frame |
| fsx, direct floor and risers with recheck | 24.7537 | Walkway reached 18.914 FPS |
| **bfsx, selected** | **24.7538** | Fastest measured projection in the [final moving comparison](results/moving-trials.csv), with no loss on any standard route |

The remaining flags are g for a stricter transfer window, v for a shorter map transfer and palette check, l to defer all line-147 starts, and n for a second line read on a wider set of paths. They remain experiments. [128 runs from boot](results/boot-trials.csv) reached up to 355 frames. I chose 353 frames to retain the guard, the original timing limits and all twelve standard route rates. The fsx alternative delivered more walkway page switches but left more CPU time in the stair and walkway projections.

* [18,385 terminal cases](results/wall-checks.csv) and [14,820 height changes](results/edge-checks.csv) matched. The [raw comparison](results/raw-bands.csv) covered 1,171,520 bands and 27,116 clipping records.
* All [1,413 comparable moving backgrounds](results/overlap-checks.csv) matched, including 245 interrupted to present the previous page. [394 fixed screenshots](results/pixel-parity.csv) had zero changed pixels.
* [PC agreement](results/accuracy.csv) with 4 × 4 downsampling stayed at 38.0797% on the grid within two RGB555 steps per channel, 2.4996% exact and 36.2266% tolerant on primary views. All [1,734 sampled replay draws](results/holdout-summary.csv) used a cache. This is sample coverage.
* [Input replay](results/input-checks.csv) matched 5,197 simulation ticks. [All nine missions](results/check-missions.csv) ran without input overflow. The ModRetro PyBoy 2.7 session also verified movement in both directions, turning, shooting and map return on the final ROM. No physical hardware test was performed.

## Reproduce

Follow the [v112 prerequisites](../terraces/README.md#reproduce). From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/jambs/run.sh all
```

Use `build` alone to link the cartridge. Set `PYTHON` to choose the interpreter. For the trial matrix run `trials`, then `tune`, then `play`. The runner also exposes `moving`, `walltimes`, `windows`, `vblank`, `verify`, `check`, `compare` and `video`. The recordings require FFmpeg.

Open `Cartridge/build/shared-v90/jambs/both.gbc` and press **Start** for Shared Tiles. The same directory contains `motion.mp4`, `controls.mp4` and `pc-before-after.png`. The 8 MiB MBC5 cartridge uses 32 KiB of RAM. The separate GB Studio browser export is unchanged.
