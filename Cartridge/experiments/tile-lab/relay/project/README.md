# Faster height projection on Game Boy Color

The [v103 cartridge](results/builds.csv) averages **21.77 FPS** on six moving Hangar routes, up 1.23% from [v102](../reuse/README.md). Combat and stairs each gained two visible updates in the video. The green walkway remains below 20 FPS. This is a CPU optimization. All 394 fixed views have identical pixels.

## Gameplay

[Timing](results/timing.csv) counts completed background flips per emulated second with actors and sound enabled. Both cache layers are available. The first six routes exercise the secondary grid and have equal weight in the mean. Stairs run for 150 LCD refreshes, each other route for 300. The continuous run is a separate 810-refresh test.

| Route | v102 FPS | v103 FPS |
|---|---:|---:|
| Offset turn | 27.276 | 27.475 |
| Walk and turn | 23.294 | 23.891 |
| Reverse | 27.076 | 27.076 |
| Computer fight | 18.516 | 18.914 |
| Green walkway | 16.126 | 16.126 |
| Stairs | 16.724 | 17.122 |
| **Six-route mean** | **21.502** | **21.767** |
| Primary-cache fight | 25.683 | 25.683 |
| Primary-cache walkway | 26.678 | 26.877 |
| [Continuous play](results/continuous.csv) | 23.449 | 23.522 |

The [video frame comparison](results/visible-motion.csv) counts changes between consecutive LCD samples. The fight showed 95 changes instead of 93 and the stairs showed 42 instead of 40. The walkway still showed 81 changes, with an 84 ms longest hold. The [continuous video](results/visible-controls.csv) had 319 visible changes in both builds, including the same 804 ms unchanged view against an obstacle. A background flip can repeat the previous picture.

Across [21 difficult headings](results/headings.csv) the mean rose from 17.245 to 17.406 FPS. Eleven improved and nine tied. Walkway heading 24 lost one flip, from 16.326 to 16.126 FPS. Its visible change rate stayed at 16.126, but the longest hold rose from 84 to 100 ms. This is a separate starting angle from the main walkway route.

## What changed

The [neighboring ray measurements](results/repeat-sites.csv) covered 51,476 v102 projection loads. Of 48,909 loads with a left neighbor, 40,719 had a corresponding lookup at the same site and ordinal. Counting missing ordinals as misses, 37,620 shared a height, 8,692 shared both height and depth (17.8%), and only 7,932 also shared the clipping bounds. Only 345 of 4,559 nonempty [clip lists](results/repeat.csv) matched. A general reuse table would need to check most entries and replace them frequently.

* [Ray kernel, bank 20](kernel103.asm) handles the guaranteed first record separately, avoiding a loop branch on short rays. Doubling a tag tests for a terminal in carry. The range sentinel still has its own path. The [linker](kernel103.py) moves the cell reader by three bytes and updates the WRAM copy and operand addresses.
* [Height changes, bank 115](planes103.asm) project the lower far ceiling first. If it is already clipped away, the near ceiling is hidden as well. The [linker](build103.py) checks this ordering for all 40 levels at each of 128 depths. Visible adjoining sky sectors share a paint pass. Moving shutters retain the two-edge test. Descending floors keep the sprite cut even when the floor itself is hidden, skipping ramp setup. Rising floors defer saving registers until the projection is in range.
* [Page scheduling, bank 238](build103.py) changes the initial and extra-command cutoffs from LCD lines 72/48 to 82/60. Weapon timing and actor cadence are unchanged. The [queue checks](results/queue-checks.csv) recorded 19 of 757 queued pages missing one refresh, previously 16 of 695. No queued page missed two. All measured flips were inside VBlank.

## CPU cost

The [246 fixed redraws](results/stages.csv) use the same cameras on each cartridge. The probe includes both paths into the floor test and checks the duration against a replay without internal hooks. Values are mean CPU T-cycles.

| Stage | v102 | v103 | Change |
|---|---:|---:|---:|
| Ray kernel | 27,610 | 26,873 | −2.7% |
| Crossings | 17,410 | 17,105 | −1.8% |
| Ceiling | 17,349 | 15,802 | −8.9% |
| Floor | 26,516 | 25,894 | −2.3% |
| Terminal wall | 29,619 | 29,834 | +0.7% |
| Raster total | 138,371 | 135,089 | −2.4% |
| [Including packing, relief and writing](results/profile.csv) | 220,587 | 217,286 | −1.5% |

On the [moving routes](results/frames.csv) the grid fell from 125,879 to 122,998 cycles per interval, including a drop from 179,015 to 173,551 on the stairs. Waiting fell from 57,799 to 55,372 cycles. The full interval fell from 405,648 to 399,594. The sample counts vary as gameplay advances.

## Experiments

| [Isolated build](results/speed.csv) | Mean FPS | Fight | Walkway | Stairs |
|---|---:|---:|---:|---:|
| v102 | 21.502 | 18.516 | 16.126 | 16.724 |
| Height changes | 21.635 | 18.914 | 16.126 | 16.724 |
| Ray kernel | 21.502 | 18.715 | 16.126 | 16.724 |
| Both geometry changes | 21.602 | 18.914 | 16.126 | 16.724 |
| Timing only | 21.436 | 18.516 | 16.126 | 16.724 |
| All three | 21.767 | 18.914 | 16.126 | 17.122 |

* [Eight ray-loop variants](results/kernel-trials.csv) tested bank entry, branch placement, first-record handling, terminal tests and axis order. The t5 loop tied t6 on grid cycles. The t4 loop had higher standalone FPS but lost reverse speed in the fastest combined test.
* [Projection pilots](results/projection-trials.csv) include the baseline, ceiling (ceil1), floor (f1) and combined (cf1) tests. Suffixes 4 and 5 identify the ray loop. The ck and cfk rows add that loop. Further tests covered equal projected rows (eqk), both ceiling directions (du), record order (rec, mix), clamping and branching (dd, cold, hot), sector reuse (skip), metadata writes (pub), aperture size (g, gp), bottom-first clipping (df) and sky merging after or before clipping (sky, pre). Sky pilots used 80/60. Other pilots used 72/48. These are historical measurements. The runner builds the retained changes and isolated variants.
* An [early split-sky build](results/split-stages.csv) with t4 and 80/60 took 13.5% longer on ceilings and 0.58% longer overall on fixed raster draws. That prompted the single sky pass. The final build also uses the t5 kernel.
* The [47 scheduling trials](results/budgets.csv) tested both loops, then refined t5 near the best cutoffs. The 81/60 pair queued one fewer late page but held the walkway image for 100 ms. At 82/60 the hold returned to 84 ms with the same mean. At 83 and higher some pages missed two refreshes. Selection used these routes, so the separate heading tests are important.

## Correctness

* [394 fixed views](results/pixel-parity.csv) matched v102 pixel for pixel, with 366 backgrounds and 28 synchronized actor views. All [36 elapsed-time actor comparisons](results/elapsed-actors.csv) matched as well. [PC agreement](results/accuracy.csv) against the 4 × 4 reference stayed at 38.0797% on the forced grid within two RGB555 steps per channel, 2.4996% exact. Only 20 of 123 views reached 50% within tolerance. Primary-cache agreement was 36.2266%.
* The [1,734 replay draws](results/holdout-summary.csv) used 20 primary and 1,714 secondary hits, with no live fallback. The separate desktop projector comparison stayed at 60.8662%. Coverage here applies to the recorded replay.
* The [raw comparison](results/raw-bands.csv) covered 2,092 draws, 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples per variant. [14,283 lower-ceiling cases](results/upper-checks.csv) covered flat, sky and patterned surfaces at different depths, angles and clipping bounds. A breakpoint-driven prototype stalled during this isolated test. The [final probe](verifyupper103.py) uses a WRAM request flag, checks stack balance and guard bytes and allows three refreshes per request.
* [124,050 directory probes](results/cells.csv), [25,760 fixed rays](results/records.csv), [4,483 writer panels](results/writer-check.csv) and [1,374 actor checks](results/object-checks.csv) passed. The emulator verified [809 display transfers](results/check-display.csv) across nine missions.
* [5,179 command ticks](results/input-checks.csv) matched in 30 cases. All [12 starting delays](results/start-delay.csv) kept the same first ammo and turn timing. Each timed fight fired 13 shots with the first ammo change at 167 ms. All [nine missions](results/check-missions.csv) fired five shots without queue overflow. ModRetro validated the 8 MiB MBC5 header and ran the linked image through frame 882 in PyBoy, including the map, movement, turning, firing and reversing. Physical hardware remains untested.

## Next bottleneck

Terminal walls are the largest individual raster stage and rose by 215 cycles per fixed redraw. Profile the wall lookup, shading and write loops separately before changing them. The green walkway also spends 97,657 cycles per interval in simulation, alongside 156,043 on the grid. Measure the simulation cost with the same command stream to separate trigger and actor work from the changing number of rendered frames.

## Reproduce

Follow the [v102 prerequisites](../reuse/README.md#reproduce). From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/project/run.sh all
```

Use `build` for just the ROMs. The [runner](run.sh) also supports `repeat`, `uppercheck`, `trials`, `verify`, `components`, `stages`, `frames`, `headings`, `compare`, `report` and `video`. The [layout check](bench103.py) verifies the pinned source, reproduces the linked cartridge and limits changes to banks 20, 115, 238 and the two global checksum bytes. The GB Studio browser export stays unchanged.

Open `Cartridge/build/shared-v90/project/both.gbc` and press **Start** for Shared Tiles. The same directory holds `motion.mp4`, `controls.mp4` and `pc-before-after.png`. ROMs, reference images and media stay local.
