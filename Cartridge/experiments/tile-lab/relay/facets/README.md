# Faster terminal walls and missile movement on Game Boy Color

The [v104 cartridge](results/builds.csv) delivers **21.97 FPS** across six moving Hangar routes, up from [v103](../project/README.md) at 21.77 FPS. The largest gain is on the stairs. The walkway, stairs and computer fight all remain below 20 FPS on the secondary grid. This is a native performance change with identical output in 394 fixed views.

## What changed in play

[Gameplay FPS](results/timing.csv) counts completed background page flips per emulated second with actors, weapons, sound and both caches enabled. Each of the first six routes has equal weight. The climb uses 150 LCD refreshes, the other five use 300 each. The last three rows are separate tests.

| Route | v103 FPS | v104 FPS |
|---|---:|---:|
| Offset turn | 27.475 | 27.276 |
| Walk and turn | 23.891 | 23.692 |
| Reverse | 27.076 | 27.276 |
| Computer fight | 18.914 | 19.113 |
| Green walkway | 16.126 | 16.525 |
| Stair climb | 17.122 | 17.918 |
| **Six-route mean** | **21.767** | **21.967** |
| Primary-cache walkway | 26.877 | 27.076 |
| Primary-cache fight | 25.683 | 25.683 |
| [Continuous play](results/continuous.csv) | 23.522 | 23.596 |

Two turning routes each lost one flip. The offset turn still produced the same number of visible changes. The curved route lost one visible update. The longest hold in each of the twelve timed routes stayed unchanged. The [21 difficult headings](results/headings.csv) averaged 17.539 FPS, up from 17.406. Eleven improved, five tied and five lost a flip. One visible change was lost at stair heading 129 and at combat headings 219 and 222. Visible FPS across those 21 starts rose from 17.264 to 17.416.

## Where the time went

A terminal wall is the last surface hit by a ray. Its drawing routine also fills the floor and ceiling still visible through the opening. The [fixed-camera breakdown](results/stages.csv) measures 246 redraws at the same poses, including interrupts. The [overall cost](results/profile.csv) adds packing, relief and tile writing to the raster time.

| Mean CPU T-cycles per fixed redraw | v103 | v104 | Reduction |
|---|---:|---:|---:|
| Terminal walls and their adjacent surfaces | 29,834 | 28,235 | 5.36% |
| Column output | 10,832 | 9,847 | 9.10% |
| Grid rasterizer | 135,089 | 132,578 | 1.86% |
| Grid through tile writing | 217,286 | 214,774 | 1.16% |

The [moving route profiles](results/frames.csv) include different numbers of frames as the simulation advances. Grid work fell from 122,998 to 120,592 cycles per interval. Simulation fell from 50,573 to 48,515. The complete interval fell from 399,594 to 394,748 cycles.

* [Wall drawing, bank 115](walls104.asm) keeps the floor height relative to the eye and the first exposed row in registers across floor painting. Both trim samples share an interleaved table address. Each sample still tests the visible limits before writing. A striped terminal wall jumps directly to column output after its last band. Shared brushes and the moving shutter path keep their original entry points. The [moving wall trace](results/wall-costs.csv) measured 681 to 399 cycles per trim call across 2,325 and 2,329 calls respectively.
* [Column output, bank 115](walls104.asm) retains the axis flag during material lookup. Doubling the packed orientation and depth byte discards the flag and indexes the same two-byte distance. Partial openings still use their original phase helper. Both sprite depth samples are written.
* [Projectile movement, bank 242](flight104.asm) computes the shot and flight pointers once, reuses them on the second half step, and compares signed floor and ceiling heights directly. The existing sector search, target collision loop, splash damage and sound handling remain in place. The [simulation trace](results/simulation.csv) measured 21,783 to 18,233 cycles per missile update on the walkway across 131 and 132 calls. This is a 16.3% reduction. It counts calls to the missile update routine, which can advance several shots in one call.
* [Display scheduling, bank 238](build104.py) moves the first queue cutoff from LCD line 82 to 78, retaining line 60 for extra commands and the existing weapon window. Across [12 routes](results/queue-checks.csv), 15 of 745 deferred pages missed one refresh, down from 19 of 757. No page missed two. All observed flips were in VBlank.

## What worked together

| [Build](results/speed.csv) | Mean FPS | Fight | Walkway | Stairs |
|---|---:|---:|---:|---:|
| v103 | 21.767 | 18.914 | 16.126 | 17.122 |
| Walls and output | 21.900 | 19.113 | 16.126 | 17.918 |
| Projectile setup only | 21.801 | 18.914 | 16.326 | 17.122 |
| Height test only | 21.767 | 18.914 | 16.126 | 17.122 |
| Both projectile changes | 21.734 | 18.914 | 15.927 | 17.122 |
| Timing only | 21.701 | 18.914 | 15.927 | 16.724 |
| Walls and projectiles | 21.967 | 19.113 | 16.525 | 17.918 |
| All three | 21.967 | 19.113 | 16.525 | 17.918 |

Fewer CPU cycles can still mean waiting for the next refresh. The [first trim trial](results/brush-trials.csv) lowered grid work by 1% but increased waiting and lost 0.13 FPS. The same table includes the output rewrite (post), eight-byte solid fills (solid) and their combinations (p, t, s). The larger solid fill did little for the mean and was dropped.

The [48 wall and projectile combinations](results/wall-flight-trials.csv) use a dash for original missile code, i for initialization, a for height admission and ia for both. After testing the baseline and the initial wall changes, later variants added inline trim (in), direct striped output (tail), both (it), and then removed redundant row copies (direct). The h suffix also changed orientation lookup. At the top mean, direct with both missile changes gained a combat update over the orientation alternative, which gained a curved movement update. The retained version prioritizes combat and leaves orientation lookup unchanged.

The [20 timing trials](results/budgets.csv) varied both scanline cutoffs on the combined image. The [test script](trials104.py) reproduces the sweep in the emulator. [Five longer tests](results/cutoffs.csv) compared the standard routes, difficult headings and continuous run with the second cutoff at 60. The 78/60 combination had five fewer late pages than 82/60 and added a primary walkway flip. The 79/60 combination scored 0.019 FPS higher on difficult headings but had four more late pages. Pilot logs are historical measurements. The runner reproduces the retained changes and the isolated builds above.

## Visual and gameplay checks

* The [motion video counts](results/visible-motion.csv) compare consecutive LCD samples. The stair climb showed 43 visible changes instead of 42, the walkway showed 83 instead of 81 and the fight showed 96 instead of 95. The [continuous video](results/visible-controls.csv) showed 322 instead of 319. Both continuous runs held an unchanged view for 804 ms against an obstacle. A page flip can repeat the previous picture.
* All [394 matched images](results/pixel-parity.csv) had zero changed pixels, including 366 backgrounds and 28 synchronized actor views. The [4 × 4 PC comparison](results/accuracy.csv) on the forced secondary grid stayed at 38.0797% agreement within two RGB555 steps per channel and 2.4996% exact. Only 20 of 123 poses reached 50% within tolerance. The primary cache scored 36.2266%. All [1,734 replay draws](results/holdout-summary.csv) hit a cache, 20 primary and 1,714 secondary. This covers the replay sample. Agreement with the separate desktop projector stayed at 60.8662%.
* [18,385 controlled wall cases](results/wall-checks.csv) exercised aperture limits, both axes, sky, distance, trim, material phase, cache reuse and pinned collisions. The [terminal paint test](results/paint-checks.csv) compared 10,848 guarded fills with both calling conventions, including odd tails and page boundaries. The [raw comparison](results/raw-bands.csv) checks 2,092 draws per variant, with 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples. The [moving trace](results/crossings.csv) recorded 10,704 clips over 12,382 columns in v104.
* [Projectile checks](results/flight-checks.csv) covered all 16 slots, 112 initialization cases and 2,304 signed height cases, including 780 admitted and 1,524 rejected moves. The [test](verifyflight104.py) compares native stack and WRAM values with v103 and an independent integer model. It also checks all five reused pointers during 419 live loop visits on the walkway, including 138 second steps.
* [5,179 simulation ticks](results/input-checks.csv) matched under replayed commands across 30 cases. All [12 first-input delays](results/start-delay.csv) preserved first shot and turn timing. Each timed fight used 13 shots with the first ammo change at 167 ms. [All nine missions](results/check-missions.csv) fired five shots without queue overflow. The [display probe](results/check-display.csv) verified 814 transfers. The ModRetro plugin validated the 8 MiB MBC5 image. The PyBoy 2.7.0 session exercised forward, reverse, turning, firing, opening the map and returning to play through frame 890. Physical hardware remains untested.

## Remaining bottlenecks

At the fixed cameras, the terminal stage still costs 28,235 cycles per redraw, followed by the ray kernel at 26,659 and floor changes at 26,075. The moving trace puts the terminal floor fill at about 495 cycles per call. On the stairs the grid takes 170,273 cycles per frame interval. Movement alone takes 31,568 cycles per simulation tick there, compared with 1,086 on the walkway. A useful next test is to separate collision probes, support-sector lookup and movement cache refills inside the walking routine while replaying the same commands. On the walkway, monster logic costs 19,381 cycles per tick versus 13,753 for projectiles.

## Reproduce

Follow the [v103 prerequisites](../project/README.md#reproduce). From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/facets/run.sh all
```

Use `build` for just the native cartridges. The [runner](run.sh) also supports `walls`, `simulation`, `trials`, `wallcheck`, `paintcheck`, `flightcheck`, `verify`, `components`, `stages`, `frames`, `headings`, `compare`, `report` and `video`. The [link checks](bench104.py) pin v103, reproduce the image and restrict differences to banks 115, 238, 242 and the two global checksum bytes.

Open `Cartridge/build/shared-v90/facets/both.gbc` and press **Start** for Shared Tiles. The same directory contains `pc-before-after.png`, `motion.mp4` and `controls.mp4`. These files stay local. The GB Studio browser export is separate and unchanged.
