# Controlled native renderer ladder — v52

The unchanged v52 engine misses 30 FPS even in a convex room. In a real native turn, the quiet empty room publishes 19.91 frames/s (19.25 distinct visible frames/s), the doorway 16.59 and stairs 13.27. Quiet rendering plus packing takes about 91% of the whole CPU window. Three simultaneous native PCM voices introduce a separate, substantial interrupt cost: timer IRQ work rises from about 2.16% to 29.59%, and the three fixtures fall to 13.27 / 11.28 / 9.29 distinct FPS. Bypassing only PCM mixing restores the quiet rates while keeping the actual timer, buttons and 35 Hz simulation producer running.

These are diagnostic fixture ROMs, not a promoted game build. No production source or original-game benchmark was changed.

## Artifacts and reproduction

- Fixture generator: `experiments/optimization-lab/round3/ladder_fixtures.py`.
- Native observational harness: `experiments/optimization-lab/round3/ladder_measure.py`.
- Receipt assertions and summary: `experiments/optimization-lab/round3/ladder_summarize.py`.
- All ROMs, metadata, raw measurements and genuine LCD captures: `build/optimization-lab/round3/ladder/`.
- Main receipt: `measurement.json`; 27 trials, 9 cases with 3 exact repeats each.
- Independent controls: `measurement-unprofiled.json` (9 cases) and `measurement-empty-host-sound-off.json` (3 cases).
- Validated, machine-readable findings: `summary.json`, `noninterference.json`.
- Genuine static preflight view: `preflight-comparison.png`; also separate empty/doorway/stairs PNGs and native canvases.
- Genuine timed views: `{fixture}-{mode}-r0-frame{1,30,60,90}.png`.

Use the installed PyBoy virtualenv Python, not the system Python (the latter does not contain NumPy/PyBoy):

```sh
python3 experiments/optimization-lab/round3/ladder_fixtures.py
python3 experiments/optimization-lab/round3/ladder_measure.py
python3 experiments/optimization-lab/round3/ladder_measure.py --repeats 1 --unprofiled
python3 experiments/optimization-lab/round3/ladder_measure.py --fixture empty --repeats 1 --host-sound-off-control
python3 experiments/optimization-lab/round3/ladder_summarize.py
```

All derived ROMs bind to official v52 SHA-256 `a452ce42c4794df8799f059673def8a4a7d672172a2d0cd684fa4056f092a9ea`. Each derived ROM's exact SHA, geometry blob, active counts and optional three-byte PCM patch are in its adjacent JSON. Symbols are copied unchanged from that exact official artifact.

## Fixture construction and limits

Only source geometry bank 462 is replaced in ordinary fixture ROMs. Compiled renderer code, capacities, offsets and clearing/workspace work remain unchanged: 467 vertices, 236 nodes, 237 leaves, 732 compiled segments, 143 normals, root 235. Unreachable records are zero padded. The 16-byte source header layout and source-data footprint remain valid. There is no recompiled smaller-capacity renderer and no timing hook that skips work.

The empty room is convex with a harmless BSP partition into two leaves of the same sector; its internal same-sector boundary is omitted. The doorway has a 512-unit-wide start room, 128-unit-wide 32-unit-deep opening with lower ceiling, and another room. The stairs add eight 48-unit runs rising in 8-unit increments and a final 64-unit landing. Outward primitive normals and signed supporting planes are compiled, not inferred per frame.

|Fixture|Reachable vertices|BSP nodes|Leaves|Segments|
|---|---:|---:|---:|---:|
|empty|6|1|2|6|
|doorway|12|2|3|16|
|stairs|28|10|11|48|

The native camera starts at (1856,1616), yaw 0. Actors and weapons are hidden with the existing geometry-only mode. Live sector heights are installed once before timing. Original game collision/map records remain intact, so the fixture input is a physical right-button turn in place; this is **not** a synthetic-map walking or collision test. The original player support-sector floor is also 0, matching the fixture camera floor. Setup settles two publications plus 120 LCD refreshes before timing. All setup writes and audio seeding occur outside the timed window.

The main window is 90 actual LCD refreshes, approximately 1.506 seconds, at the native double-speed CPU clock 8,388,608 Hz. Every refresh records elapsed CPU cycles, yaw, page, FIFO counters, and a SHA of the actual first 112 LCD rows. Distinct FPS counts changed LCD images; publication FPS counts real LCDC page changes. Symmetric room views can publish identical images, so both are reported. Nothing substitutes renderer calls for visible frames. Longest holds include the beginning/end window boundary and can include legitimate identical symmetric views.

## Results
|Fixture|Audio|Distinct FPS|Published FPS|Source %|Pack %|Timer IRQ %|VBlank %|Longest hold (LCD refreshes)|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|empty|quiet|19.25|19.91|84.57|6.07|2.16|0.37|8|
|empty|three-voices|13.27|13.94|59.94|4.25|29.59|0.35|11|
|empty|pcm-bypass|19.25|20.57|85.00|6.28|1.90|0.38|8|
|doorway|quiet|16.59|16.59|85.60|5.08|2.17|0.36|8|
|doorway|three-voices|11.28|11.28|60.68|3.61|29.60|0.34|10|
|doorway|pcm-bypass|16.59|16.59|85.55|5.06|1.90|0.36|8|
|stairs|quiet|13.27|13.27|87.25|4.25|2.16|0.35|15|
|stairs|three-voices|9.29|9.29|61.96|2.83|29.59|0.33|19|
|stairs|pcm-bypass|13.27|13.94|87.34|4.25|1.90|0.35|15|

All three repeats of each case match exactly in LCD hashes, CPU cycles, camera, queues, completed functions and exclusive attribution. Across the 27 primary trials, 621 native source renders completed successfully, with no fallback return; 18 more source calls were still in progress at a bounded window end. The harness does not drain those calls after timing. 13,884 timer entries / 13,881 timer completions and 2,430 VBlank completions were observed; the three unfinished timer IRQs are the three doorway/three-voice repeats ending inside the same interrupt. All exclusive categories sum exactly to the full CPU window, including any open function/IRQ at stop.

Representative raw cycles from one repeat (all three repeat exactly):

|Fixture / audio|Whole window|Source|Pack|Timer IRQ|VBlank IRQ|Simulation|
|---|---:|---:|---:|---:|---:|---:|
|empty / quiet|12,640,316|10,689,408|767,880|273,588|47,100|315,952|
|empty / 3 voices|12,640,316|7,576,028|537,516|3,740,484|44,100|315,952|
|empty / PCM bypass|12,640,324|10,744,640|793,476|240,692|47,440|328,256|
|doorway / quiet|12,640,320|10,820,576|641,752|274,092|45,436|315,952|
|doorway / 3 voices|12,640,324|7,670,188|456,880|3,741,652|42,764|309,800|
|doorway / PCM bypass|12,640,312|10,813,520|639,900|240,212|45,436|322,104|
|stairs / quiet|12,640,320|11,029,188|537,516|273,588|43,760|315,808|
|stairs / 3 voices|12,640,320|7,831,988|358,344|3,740,484|41,756|315,808|
|stairs / PCM bypass|12,640,312|11,040,028|537,516|240,692|44,100|328,208|

These are window totals, not equal-work per-frame kernels. The audio interrupt changes which camera angles fit inside the window. Mean native timer duration is approximately 532 cycles quiet, 7,277 with three voices, and 468 with PCM bypass (including actual interrupt entry and RETI). Quiet VBlank/presentation ISR overhead remains below 0.4% of the whole window; CPU tile packing occurs in the separately reported main-thread pack category.

The target 30-FPS budget is 279,620 CPU cycles per complete frame. Quiet average whole-window cycles per publication are approximately 421,344 empty, 505,613 doorway and 632,016 stairs, or 1.51× / 1.81× / 2.26× that budget. These averages include timing-window boundaries and LCD publication cadence; they are not a claim that every frame has that exact cost. The original game's worst route is substantially more complex and remains independently benchmarked in round2; this ladder does not replace that result.

For the empty/quiet case specifically, remaining exclusive categories are simulation 2.500%, render wrapper 1.075%, physical control poll 0.197%, presentation poll 0.091%, and loop/queue/music/wait 2.960%. That final bucket intentionally includes banked queue/audio management and possible idle time, rather than calling it all idle or all unprofiled renderer work.

## Audio experiment and clock proof

“Quiet” clears eight native voice banks before timing. “Three voices” installs three native `DSBAREXP` clips simultaneously, using the actual v52 PCM packets in physical bank 482, gains 8 and the extended bank convention. Each clip has 575 packets, about 1.685 seconds, exceeding the entire timed interval. They are not retriggered from hooks. All three finish the normal stress window with 60–61 packets remaining, proving mixing stays active throughout.

The PCM-bypass ROM changes only the three-byte mixer-selector load after the input/clock producer into a jump to the existing quiet return tail. That tail turns off NR30 and restores the same saved registers before RETI. It does **not** disable the timer IRQ, remove its clock/input producer, stop VBlank, replace simulation with host inputs, or skip rendering. All three clips remain at 575 packets in the bypass window, proving their mixing body was skipped.

During all measured variants IE remains 5 (timer plus VBlank) and TAC remains 7, with TMA 160. Each interval observes 514 or 515 actual timer IRQ entries and 90 VBlanks; the native producer enqueues 52 or 53 commands depending on the settled timer phase, and physical turning consumes them. No FIFO overflow occurs; the camera remains fixed in position, yaw changes, and at most three commands remain queued at stop. Phase differences explain the one-command differences between variants.

The native PCM mixer consumes roughly 27.4 additional percentage points of the CPU window with three concurrent voices. The basic geometry target therefore needs both a much faster renderer and an audio budget; removing sound alone cannot bring these fixtures to 30 FPS.

## Observational noninterference

All nine cases were rerun without any profiling hooks. Every refresh matches the profiled run exactly in LCD SHA, elapsed cycles, yaw, publication page and command FIFO, as do initial/final state and total visible/publication counts. This is stronger than only comparing the resulting FPS.

All three empty-room audio modes were separately rerun with PyBoy `sound_emulated=False`. The native CPU work, IRQ counts, attribution, FIFO, camera, and every LCD hash/cycle are exactly unchanged. Host APU emulation being off does not disable the game's actual timer IRQ or native PCM mixing.

Function hooks only observe compiled entries and native return PCs/SPs. Fixed-ROM IRQ hooks cover the real vector and decoded RETI sites, handle nesting, and explicitly charge 20 CPU cycles of interrupt entry and 16 of RETI to the IRQ. Exclusive attribution avoids double-counting IRQ work inside renderer calls. Initial measurement PCs are outside IRQ/render work; partial final operations remain included and listed under `open_at_stop`.

## Retained failed attempts

1. The first profiler tried hooks in physical ROM bank 255 for `music_tick`, `pending_commands` and `pop_command`. PyBoy's current breakpoint reinjection maps encoded bank `0xFF` to sentinel `-1`, so those sites hit only once and cleanup fails. This was a tool instrumentation failure, not a game bug. The invalid run is retained as `failed-bank255-empty-quiet-r0.json`, `failed-bank255-measurement-empty-quiet.json` and `probe-attempt2.log`. Those three hooks were removed. Their work is explicitly retained in the loop/queue/music/wait bucket, and all final runs have empty cleanup/failure lists.
2. The initial stress setup mistakenly selected the short `DSGETPOW` clip (245 packets), and its duration assertion stopped the trial before timing. Retained `failed-short-clip-measurement.log` and `failed-short-clip-host-sound-off.log` show the rejection. The final harness uses the verified 575-packet `DSBAREXP` clip. No rejected short-clip stress result is included in the summary.
3. The summary initially assumed exactly 53 producer commands in every settled phase. The doorway bypass legitimately produces 52 in the same 90-refresh window. The retained raw counters/IRQ samples prove both timer and producer remain active; final assertions accept the bounded 52–53 range, rather than forcing a matching phase with a test-only clock change.

## Implication

The next renderer experiment should attack work per visible wall/portal, not interrupts or LCD transfer as the primary quiet-room explanation. The padded fixture ladder now gives a repeatable native comparison under the original capacity and real turn/input loop. Separately, crowded native sound is large enough to justify optimizing the mixer while preserving its input/35 Hz producer; merely turning host sound off is not that experiment. No candidate has yet met 30 FPS in this ladder.
