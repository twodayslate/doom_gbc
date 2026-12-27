# Faster collision and map lookup on Game Boy Color

The [v105 cartridge](results/builds.csv) spends **17.4% fewer CPU cycles on walking** across 1,718 matched commands. On the six secondary-cache routes, the mean rose from 21.97 to **22.20 FPS**. Walking and turning gained 0.80 FPS. The standard stair approach held at 17.92 FPS, though six nearby angles improved. This build still falls short of 20 FPS in the three most demanding scenes.

## What the player sees

[Gameplay timing](results/timing.csv) counts background page flips per emulated second with sound, actors, weapons and both cache layers active. The mean weights the first six routes equally. The stair run lasts 150 LCD refreshes and the other five last 300 each. The primary cache holds full-width projections. The secondary grid projects reusable geometry at other camera positions.

| Scenario | [v104](../facets/README.md) FPS | v105 FPS |
|---|---:|---:|
| Offset turn | 27.276 | 27.276 |
| Walk and turn | 23.692 | 24.488 |
| Reverse and turn | 27.276 | 27.674 |
| Computer fight | 19.113 | 19.113 |
| Green walkway | 16.525 | 16.724 |
| Stair climb | 17.918 | 17.918 |
| **Six-route mean** | **21.967** | **22.199** |
| Seven stair angles | 17.236 | 18.032 |
| Six primary-cache routes | 29.532 | 29.499 |
| Primary-cache walkway | 27.076 | 26.678 |
| Primary-cache fire and turn | 32.651 | 32.452 |
| [Continuous play](results/continuous.csv) | 23.596 | 23.670 |

The [21-angle sweep](results/headings.csv) rose from 17.539 to 17.824 FPS. Ten improved, eight tied and three lost ground on the walkway. At stair heading 129 the rate rose from 16.724 to 17.918 and the longest hold fell from 100 to 84 ms. On the standard secondary walkway the longest hold grew from 84 to 100 ms. The worst hold across the twelve timed tests stayed at 134 ms.

A flip can repeat a picture. The [video check](results/visible-motion.csv) counts changes affecting at least 1% of the 160 × 112 play area. Walking and turning delivered 122 visible changes, up from 119, and the longest gap between those changes fell from 84 to 67 ms. The walkway gained one change. The stairs, fight and offset turn tied. Both versions made [322 visible changes](results/visible-controls.csv) in the continuous test with an 804 ms unchanged stretch against an obstacle.

## Where the time went

The [walking profiler](cost105.py) brackets the actual native calls and includes interrupts and bank changes. These [totals](results/walking.csv) weight each call equally across eight input sequences. A step includes the contact and footprint checks. A footprint check can include a sector lookup. The rows overlap.

| Mean CPU T-cycles per call | Calls per build | v104 | v105 | Saved |
|---|---:|---:|---:|---:|
| Walking, including turns and blocked moves | 1,718 | 25,118 | 20,740 | 17.4% |
| Attempted step | 1,453 | 15,681 | 11,619 | 25.9% |
| Player footprint and support | 1,449 | 12,976 | 8,891 | 31.5% |
| Sector lookup on possible crossing | 162 | 34,312 | 14,551 | 57.6% |
| Movement-triggered map refill | 31 | 359,885 | 322,467 | 10.4% |
| Sector lookup after refill | 31 | 29,151 | 13,703 | 53.0% |

* [Player movement](foot105.asm) extracts 128-unit block coordinates from the high byte and carry. It rejects out-of-map coordinates before indexing. Each overlapping line still contributes both live sector heights. A biased unsigned comparison handles negative floors, headroom and ties. The original diagonal collision arithmetic remains in place.
* [Actor movement](actor105.asm) keeps all nine block-coordinate bits, the existing collision map, monster radii, line flags and drop restrictions. It folds the high and low floors and lowest ceiling together.
* [Sector lookup](tree105.asm) follows the original binary partition tree and saves the deepest common node valid for the whole cell. Axis-aligned dividers use signed differences. Diagonals use two signed 16 × 16 products and a full 32-bit comparison. The cartridge keeps the original banked reads.
* [Map refresh](window105.asm) scans sorted sight openings from the existing lower bound. It stops beyond the final visible row and keeps the count and pointers in registers. Across [39 refills](results/window-checks.csv), including initial setup, that scan fell from 57,747 to 25,708 cycles. All 4,096 map bytes, 128 resident table bytes and 519 active opening records matched at the checked refills.

## Experiments and tradeoffs

Each [isolated build](results/speed.csv) matched 123 static views. The six-route means were 22.033 FPS for player collision, 21.967 for sector lookup, 21.900 for actor collision and 21.967 for opening scans. Combining all four at the old deadlines yielded 22.066 FPS. It reached 18.316 FPS on the standard stair run and 18.914 in the fight.

The [104 screening runs](results/movement-trials.csv) use F for player collision, T for sector lookup, A for actor collision, P for sight openings and D for direct map block copying. A blank field is v104. [32 scheduling runs](results/budgets.csv) add the six primary routes and check queued pages. The sweeps overlap. All settings can be reproduced with [trials105.py](trials105.py).

* **Kept the existing block copier.** The experimental WRAM routine read upper-bank tiles straight into the map. [Full refills](results/direct-checks.csv) fell to 282,001 cycles on average, versus 348,237 with only the scan optimized. At the old deadlines the combined build with direct copying averaged 21.933 FPS. Its best scheduling trial reached 22.133 FPS and the computer fight remained slower.
* **Changed the two display cutoffs.** The [linker](build105.py) permits queuing before LCD line 104 and extra simulation work before line 52, previously 78 and 60. The weapon window stays at two. Lines 104 and 108 tied for the best mean with 52. The earlier cutoff missed fewer refreshes. In the [twelve-route trace](results/queue-checks.csv), 28 of 887 queued pages missed one refresh, up from 15 of 745. The primary walkway accounted for 19 of those 28. No queued page missed two and all flips were during VBlank.
* **Rejected a separate cutoff for live projectiles.** [Ten trials](results/shot-gate.csv) improved the primary walkway to as much as 27.475 FPS but every one slowed the secondary walkway. The shipped code uses the same deadlines regardless of room or object.

## Correctness and picture quality

* [Eight scripted movement runs](results/walk-checks.csv) matched position, yaw, support sector, camera floor, motion, health and collision state for all 1,718 commands. They include 34 rises, 27 drops, 120 changes in camera height, 181 blocked ticks and 115 slides.
* [3,821 player checks](results/foot-checks.csv) and [2,768 actor checks](results/actor-checks.csv) matched v104 and their expected results. They exercise live doors, signed heights, grazing edges, solids and diagonal lines. Actor cases force the map response to cover clear, blocked and fallback decisions. [5,616 tree queries](results/tree-checks.csv) across nine missions matched both the sector and all six bytes of cached state.
* [30 input comparisons](results/input-checks.csv) matched 5,180 replayed ticks, including player position, actors and shots. Nine natural starts consumed the first direction one simulation tick later relative to spawn. The old forced replay checked the spawn after the first movement in one stair test and saw X change from 1205 to 1204. Forced replays now capture the real spawn before the first command and compare every subsequent tick. Unforced runs still check position at the end of camera setup. All [12 firing delays](results/start-delay.csv) retained ammo and turn response times. All [nine missions](results/check-missions.csv) fired five times without queue overflow.
* All [394 matched views](results/pixel-parity.csv) had zero changed pixels, including 366 backgrounds and 28 synchronized actor views. A [separate elapsed-time sample](results/elapsed-actors.csv) differed by 62 pixels on the primary walkway. [Synchronized samples](results/synced-actors.csv) matched. Each [raw renderer check](results/raw-bands.csv) compared 2,092 draws, 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples.
* The [4 × 4 PC comparison](results/accuracy.csv) stayed at 38.0797% within two RGB555 steps per channel and 2.4996% exact on the secondary grid. Only 20 of 123 poses met 50% within tolerance. The primary cache held at 36.2266%. All [1,734 replay draws](results/holdout-summary.csv) hit a cache. That sample covers 20 primary hits and 1,714 grid hits. It does not establish coverage of every possible pose.
* ModRetro inspection validated the 8 MiB MBC5 ROM. PyBoy 2.7.0 ran forward and backward movement, turning, shooting, opening the map and returning to play. No physical cartridge test was performed.

## Next bottleneck

On the standard stair route, [simulation](results/frames.csv) fell from 76,428 to 65,663 cycles per frame interval. Display waiting rose from 41,477 to 52,999, absorbing the saving. The grid still takes 169,452 cycles there. Across the six routes, simulation fell from 48,515 to 44,961 while the grid averaged 120,316. The next experiment should trace how much time remains until VBlank at the end of tile writing and how long the next tick costs, especially during projectile updates. Reducing primary-walkway stalls while preserving the faster turns is the first check. The largest [fixed rendering stages](results/stages.csv) are terminal walls, ray projection and floor changes.

## Reproduce

Follow the [v104 prerequisites](../facets/README.md#reproduce) and run this from the repository root.

```sh
Cartridge/experiments/tile-lab/relay/steps/run.sh all
```

Use `build` to link the cartridges only. The [runner](run.sh) also offers `walking`, `walk`, `tree`, `actor`, `foot`, `window`, `direct`, `trials`, `simulation`, `compare`, `video` and the earlier verification tasks. The [layout check](bench105.py) pins v104 and restricts v105 changes to banks 238, 245, 250, 251 and the two checksum bytes.

Open `Cartridge/build/shared-v90/steps/both.gbc` and press **Start** for Shared Tiles. The same directory holds the local `pc-before-after.png`, `motion.mp4` and `controls.mp4`. The GB Studio browser export is unchanged.
