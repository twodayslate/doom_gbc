# Faster map refills, diagonal collision and floor edges

The [v115 cartridge](results/builds.csv) spends **20.2% less time refilling the local collision map** than [v114](../scanout/README.md). The reduction was 14.1% for refills triggered by movement and 38.0% for the initial loads in this sample. Refills happen intermittently. Continuous play gained two displayed frames over 810 refreshes, from **26.69 to 26.84 FPS**.

## Gameplay

[Gameplay FPS](results/timing.csv) counts completed background page switches per second on the native 8 MiB MBC5 build in PyBoy 2.7 with sound, weapon, actors, simulation and both cache layers active. Primary routes can use stored views. Offset routes exercise the secondary grid renderer. Each test uses 300 LCD refreshes except the walk and two climbs, which use 150 each. Each route has equal weight in its group.

| Test | v114 FPS | v115 FPS |
|---|---:|---:|
| Primary turn | 35.040 | 35.040 |
| Primary fire | 34.642 | 34.642 |
| Primary fight | 29.067 | 29.466 |
| Primary walk | 33.447 | 33.846 |
| Primary walkway | 32.253 | 32.452 |
| Primary stairs | 33.846 | 33.846 |
| **Primary mean** | **33.049** | **33.215** |
| Grid straight | 31.855 | 31.855 |
| Grid curve | 27.674 | 27.674 |
| Grid reverse | 31.656 | 31.656 |
| Grid fight | 21.104 | 21.104 |
| Grid walkway | 18.914 | 19.113 |
| Grid stairs | 19.909 | 20.307 |
| **Grid mean** | **25.185** | **25.285** |
| **[Continuous play](results/continuous.csv)** | **26.693** | **26.841** |

The [continuous controller sequence](results/controls.csv) gained one switch in each of its two forward segments. The [frame trace](results/frames.csv) measured 54,262 T-cycles of simulation per stair interval, down from 58,420. The six-route grid mean improved 0.4%. The grid fight stayed flat and the green walkway remains under 20 FPS.

## Work removed

* **Map refills.** The [bank 1 routine](refill115.asm) uses complete forecast rows when available. Otherwise it clips each 8-block row to the signed map origin and level dimensions before reading the directory. Upper-bank blocks now go straight into the 64 × 64 collision window. The old staging buffer holds the temporary bank wrapper. It keeps interrupts disabled while MBC5 bit 8 is set, restores the caller's bank, and reuses a two-row copy loop for high banks, low banks and empty blocks. Existing slide order, resident IDs, input polling and sight openings are preserved.
* **Diagonal contact.** For unit normals (1, 1) and (1, −1), the [bank 250 check](diagonal115.asm) uses a sum or difference for the signed distance. Grazing at ±32 remains clear. Larger displacements and other slopes use the original full calculation. All [1,548 diagonal checks](results/foot-checks.csv) together took 24.0% fewer cycles, including the fallback. The [additional signed tests](results/diagonal-checks.csv) measured a 73.8% reduction for cases within the shortcut's limits.
* **Wet and dry strips.** The [bank 236 loops](strips115.asm) use the east neighbor once, continue through a known solid interior and exit immediately at a clipped edge. Wet runs check the south tile before looking east. Transitions still use the original lookup table. On [95 identical walkway buffers](results/shore-trace.csv), this pass fell from 26,087 to 24,320 T-cycles per draw, down 6.8%. The other five samples had no wet or dry markers and their isolated costs were unchanged.

| [Native refill profile](results/window-checks.csv) | Samples | v114 mean T-cycles | v115 mean T-cycles |
|---|---:|---:|---:|
| Initial load | 8 | 448,887 | 278,235 |
| Movement | 31 | 338,541 | 290,829 |
| All complete refills | 39 | 361,176 | 288,246 |
| Row scatter within those refills | 39 | 197,135 | 121,920 |

These timings include interrupts and any pending display work. Of the 39 refills, 33 were faster. All 4,096 cell bytes, 128 resident ID bytes and the active records for 519 sight openings matched. An [independent synthetic test](results/row-guards.csv) exercised 240 more windows with widths from 1 to 72, empty rows, partial forecasts, both directions, guarded destinations and ROM data on either side of 4 MiB.

## Choosing a schedule

The [first trials](results/trials.csv) included the previously rejected [v105 direct copy](results/direct-checks.csv). It cut refill time but dropped grid combat from 21.104 to 20.506 FPS under the previous schedule. The new row code and two-row copy also needed retiming. The change column uses d for diagonal contact, r for the directory loop, m for direct copying and s for shoreline runs.

The [timing sweep](results/schedules.csv), [grid and camera cutoffs](results/admission.csv), [refinement](results/refine.csv) and first trials covered 176 runs with 172 different ROM hashes. The [additional angle test](results/secondary.csv) checked nine schedules on 16 difficult approaches each. The gate for extra commands at line 100 had fewer single-blank misses in the standard routes, but held one stair view for 218 ms. Line 94 kept the same standard FPS with a worst hold of 184 ms in that test. The selected [linker settings](build115.py) use 112 for initial admission, 94 for extra commands, 110 for the simulation poll, 108 for the camera, 105 for actor checks and 120 for idle polling. The screen transfer guard from v114 is unchanged.

* The [12-route queue check](results/queue-checks.csv) recorded 18 missed blanks versus 12 before. No queued page missed two. All 1,542 observed switches occurred in VBlank. Across [72 additional starting angles](results/angles.csv), mean FPS rose from 27.077 to 27.198. Thirty-three improved, 29 tied and ten slowed. The worst hold stayed at 184 ms, though the grid stair approach at −9 increased from 167 to 184 ms. Single-blank misses rose from 91 to 112.
* The [21 close starting angles](results/headings.csv) averaged 20.042 FPS, up from 19.871. Fourteen improved, four tied and three grid fight headings slowed. The largest loss was 0.398 FPS at +4.
* A quicker initial load changes which simulation tick receives the first button in tests driven by elapsed refreshes. The grid fight ended at 91 health versus 28 in that test. Across [12 firing delays](results/start-delay.csv), four ammo updates appeared one or two refreshes later. All turn latencies matched and every run fired 13 times. In [19 fights paired by the tick of the first command](results/paired-starts.csv), all 3,893 common ticks, final health and shot counts matched. The controller test varies the real delay before pressing the buttons and leaves game memory untouched during play. Independently, [5,194 replayed commands](results/input-checks.csv) matched v114 exactly.

## Rendering and remaining limits

The [five motion clips](results/visible-motion.csv) also count LCD changes affecting at least 1% of the 160 × 112 playfield. The stair and walkway recordings each gained one visible update. Grid combat lost one. The two other routes tied. Longest holds were unchanged in those clips. [Continuous play](results/visible-controls.csv) showed 366 changes versus 364, with the same 804 ms static view while pushing against an obstacle.

* [394 matched screenshots](results/pixel-parity.csv) were pixel-identical. The [raw geometry test](results/raw-bands.csv) checked 2,092 draws, 1,171,520 bands, 83,680 depth samples and 27,116 clipping triples. All [1,435 shared moving poses](results/overlap-checks.csv) matched, including 284 interrupted draws. The [floor stress test](results/shore-stress.csv) matched the model and both cartridges on 3,072 cases.
* [PC agreement](results/accuracy.csv) with 4 × 4 downsampling held at 38.0797% within two RGB555 levels per channel and 2.4996% exact on the grid. The primary tolerance score held at 36.2266%. All [1,734 sampled replay draws](results/holdout-summary.csv) used the cache. This sample does not establish coverage for every viewpoint.
* [All nine missions](results/check-missions.csv) fired five times without input overflow. The [movement replay](results/walk-checks.csv) matched all 1,718 commands. ModRetro validated the cartridge and a separate PyBoy 2.7 session checked forward and reverse movement, turning, three rounds fired and returning from the map. The existing brief white flash during the map transition remains. Physical hardware was not tested. The separate GB Studio browser export is unchanged.

Grid projection is still the largest expense. The [frame trace](results/frames.csv) shows about 161,000 T-cycles per interval on the stairs and 148,000 on the walkway. On the walkway, floor-edge processing now takes about 28,000 and the tile writer takes 53,000. Further gains need to reduce work done on every projected frame.

## Reproduce

Follow the [v114 prerequisites](../scanout/README.md#reproduce). From the repository root run

```sh
Cartridge/experiments/tile-lab/relay/panels/run.sh all
```

Set `PYTHON` to the interpreter with PyBoy and the benchmark dependencies. Use `build` alone for the cartridges. The [runner](run.sh) exposes `window`, `edges`, `diagonal`, `paired`, `trace`, `stress`, `direct`, `trials`, `schedules`, `admission`, `refine`, `secondary` and `angles` separately. Use `compare` before `video`. Videos require FFmpeg.

Open `Cartridge/build/shared-v90/panels/both.gbc` and press **Start** for Shared Tiles. The same local folder contains `motion.mp4`, `controls.mp4` and `pc-before-after.png`. The source, tests and numerical results are tracked. Cartridges and game media stay local.
