# Shared tiles in E1M1

The 20.24-second controller replay went from **14.62 to 15.61 world updates per second**. The cache served only 32 of the 316 draws. The largest gains came during turns at fixed positions. The entry walk also improved where we stored the entire straight approach. Walking the zigzag still averaged 9.95. The approach to the computer room wall got slower. Keep this experiment separate from v84.

Run `Cartridge/experiments/scene-tiles/run.sh` to reproduce the study. Open the copy of this report in `Cartridge/build/scene-tiles/` for the generated files.

[Matched play video](comparison.mp4) · [Three visual treatments](comparison.png) · [Original art with view cache](direct.gbc) · [Shared floor trial](atlas.gbc)

## How to try it

Use a color emulator with MBC5 support. Press Start from a fresh boot in the default Fast Play setting. Turn in place at spawn. Walk directly forward, then back along the same line. Turning after leaving the spawn point or stepping sideways usually returns to live rendering. The extra floor detail in the shared floor trial can visibly switch off there.

The two main diagnostic builds preserve the original start and fit the original 8,388,608-byte ROM size. Both passed the ModRetro Chromatic ROM inspector. I also booted the shared floor build through the plugin and checked Start, forward movement and turning. Testing used PyBoy 2.7.0. Physical cartridge and timing behavior remain unverified.

## What changed

[Benj Edwards’s BX3D overview](https://bxfoundry.com/bx3d/) describes preparing views offline and assembling them from reusable tiles. This independent experiment uses the project's own renderer as the offline source. It saves each distinct column of 14 tile and palette pairs, links depth and floor clips separately and reuses identical views within each bank. A native SM83 routine restores the background while the game continues to calculate enemies, weapons, collisions, shots and masked walls live.

The seven positions cover spawn, computer room, stairs, pool, door, eastern hall and zigzag. Each has 256 headings. The walk contains 240 consecutive Y positions at X 1856, facing north. Its overlap with the entry panorama is checked explicitly. This gives 2,032 sampled views and 2,031 distinct camera keys. The cache checks mission, mode, camera position and orientation, sector, eye height, grid origin, door and lift activity, and the initial floor and ceiling heights of all 85 sectors. Off-key views fall back to the live engine. The height guard also rejects views after a door or lift changes the sector heights.

| Trial | View samples | Upper ROM banks used | Bytes in unused bank space | Outcome |
| --- | ---: | ---: | ---: | --- |
| Original art cache | 2,032 | 21 | 227,946 | Closest to v84. Background and depth matched at every sampled key. |
| Solid floor | 1,008 | 18 | 222,188 | Storing floor shapes with each column broke much of the reuse. Only spawn, computer room, walk and zigzag were kept. Floor edges looked jagged. |
| Shared floor | 2,032 | 21 | 238,889 | A separate 7,120-byte table covers 33 orientations and 56 steps. Reflections and a repeating floor recover all 2,032 samples. |

Both art trials also repurpose 288 bytes in 18 reserved tile slots. All three experiments replace the same render call and recalculate the global checksum. The shared version uses twelve stippled floor shapes and six liquid edge shapes with hardware flips. The grey floor is a local perspective cue. It repeats along the entry walk, with phase centered independently at each panorama. The path edge remains an approximation within a single 8-pixel tile and its palette. Only the graphics change. Material boundaries for movement and damage are unchanged.

The first pass bypassed the cache for the first draw on each cold page. Running the engine’s own projection setup before decoding those pages removed the initial visual mismatch. All timings below use that correction.

## Measured world updates per second

| Input and location | v84 | Original art cache | Solid floor | Shared floor | Shared hits / draws |
| --- | ---: | ---: | ---: | ---: | ---: |
| Entry, turn right | 30.06 | 35.04 | 35.04 | 35.04 | 176 / 176 |
| Entry, walk forward | 14.93 | 24.39 | 24.39 | 23.89 | 32 / 48 |
| Entry, forward and back | 14.93 | 31.62 | 31.62 | 31.09 | 177 / 177 |
| Computer room, turn right and fire | 15.33 | 27.08 | 27.08 | 26.48 | 133 / 133 |
| Computer room, turn left and fire | 16.13 | 27.87 | 27.87 | 27.47 | 138 / 138 |
| Computer room, advance and fire to wall | 20.27 | 19.18 | 19.18 | 18.63 | 0 / 34 |
| Same input held for five seconds | 7.37 | 6.97 | 7.17 | 6.77 | 0 / 34 |
| Computer room, advance and turn | 16.92 | 16.92 | 16.92 | 16.52 | 1 / 83 |
| Stairs, turn right | 18.91 | 33.65 | 18.91 | 32.85 | 166 / 166 |
| Pool, turn right | 26.68 | 34.04 | 27.08 | 33.85 | 170 / 170 |
| Zigzag, turn right and fire | 12.14 | 25.28 | 25.28 | 25.68 | 130 / 130 |
| Zigzag, walk forward | 9.95 | 9.95 | 9.95 | 9.95 | 0 / 15 |
| Eastern hall, turn right | 24.89 | 29.47 | 24.69 | 29.27 | 147 / 147 |
| Door, turn left | 32.25 | 34.84 | 32.05 | 34.84 | 175 / 175 |
| Open door and walk through | 15.55 | 15.55 | 15.55 | 15.55 | 0 / 25 |
| Mixed replay from the title | 14.62 | 15.56 | 15.61 | 15.61 | 32 / 316 |

World updates count the background map page changes on the emulated LCD clock. A page can be reused while the player stands still. A page change can repeat a pose. The CSV column `lcd` counts visible changes in the 160 × 112 viewport including the weapon and enemies, excluding the HUD. The mixed replay rose from 16.70 to 17.64 visible changes per second. These are individual deterministic controller trials. No average for the whole level was measured.

In the computer room, holding Up and A brings every build to the same wall at refresh 108. The last background change is at 109. The 300-refresh trial spends the last 191 refreshes at rest, still shooting. The shared build gives 19.31 visible updates per second over that full trial. The shorter trial measures the movement itself.

The video contains five independent trials, with all 919 refreshes retained at the CGB rate and no audio track. Encoder inputs independently recounted each page flip and matched the reported timing. The screenshot rows show the entrance, a rotated entrance and a ledge view from the zigzag. The fixtures place the camera at the initial pose. Only the mixed replay uses ordinary controller input from the title. Timing runs use sound emulation, live AI and no hooks. Identical inputs can yield different actor states, health and final positions at different update rates. The separate instrumentation pass counts lookups.

## Verification and files

- Each cached column was compared on the emulated CPU against its intended tiles, attributes, depth and all floor clips. Modified maps also preserved v84's depth and clip records during compilation. All 12 invalid-state cases took the live path, then the valid control used the cache again. [Original art](direct.check) · [Solid floor](pilot.check) · [Shared floor](atlas.check)
- [Alternating hit and miss test](transitions.log) compared 448 immediate fallback frames per main build at seven locations against v84. There were zero differences in the unmasked background and occlusion records.
- [Ledge crossings](atlas-crossing.txt) kept the elevated enemy visible on six moving routes. A stationary test observed incoming fireballs and damage. [Visibility checks](atlas-visibility.txt) passed 96 elevated views, four opaque wall cases and eight reference silhouettes. No input queue overflow was observed in the timing runs.
- [Baseline](v84.csv) · [Original art](direct.csv) · [Solid floor](pilot.csv) · [Shared floor](atlas.csv) · [ROM hashes](SHA256SUMS) · [Bank placement](atlas.layout.json)

## Reproduction

Use the project's existing v84 ROM, its matching symbols, the local geometry fixture, PyBoy, NumPy, Pillow, FFmpeg and the Chromatic GBDK tools. The script checks the base ROM hash before relinking. It writes diagnostic copies under `Cartridge/build/scene-tiles`. Run `./experiments/scene-tiles/run.sh` from Cartridge. The default Python is the Chromatic environment on macOS. Set `PYTHON` to override that executable.

The next useful performance experiment is to reuse short wall sections across nearby moving viewpoints, with per-column depth and floor clipping recomputed for the current camera. The zigzag approach, moving combat and title replay are the tests that would establish whether it helps.
