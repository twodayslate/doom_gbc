# Sparse native sprite research

Two source-occupancy experiments were measured against the December 4 combat cartridge. Neither is included in the release. The baked version helps some expensive fights, but the small regressions in other modes prevent a general performance claim.

The measured canonical ROM was `build/doom-combat.gbc`, SHA-256 `8d4769726df3444ccbd8b93f3b1ba02298d3e40504ffa0ae2f0d3ad7463a17fb`. A no-op relink used the same combat objects and matched all nine canonical timing results; its different bank layout has SHA-256 `5f9a6673b8d18be2546827c730ce889f4f9981269dc3cea72fa1e5d8dbd10221`. These experiments predate the subsequent aiming optimization.

## Results

Each run holds Right and Fire for 720 LCD refreshes after 90 warm-up refreshes, from the same Hangar computer-room position and heading used by `benchmark_equipment.py`. Sound, enemies, damage, projectiles and the HUD remain active. Player health is held at 200 to keep close rockets from ending the run. Figures count changed 160 × 112 playfields per second; they are not isolated engine throughput or hardware measurements.

| View | Weapon | Canonical | Runtime masks | Baked masks |
|---|---|---:|---:|---:|
| Dithered + color | Pistol | 7.47 | 6.80 | 7.30 |
| Dithered + color | Chaingun | 6.47 | 6.64 | 6.55 |
| Dithered + color | Rocket | 2.32 | 2.57 | 2.82 |
| Textured | Pistol | 7.55 | 7.30 | 7.47 |
| Textured | Chaingun | 6.89 | 6.72 | 6.72 |
| Textured | Rocket | 4.40 | 4.23 | 4.56 |
| Dithered | Pistol | 6.80 | 6.39 | 6.97 |
| Dithered | Chaingun | 6.30 | 6.89 | 6.97 |
| Dithered | Rocket | 2.41 | 2.16 | 2.41 |

[Raw counts, peripheral changes, ammunition and OAM loads](data/sparse-sprites.csv) contain all 27 runs. Mode values are 0 textured, 1 dithered + color, and 3 dithered. Weapons 1, 3 and 4 are pistol, chaingun and launcher. All runs remained in gameplay and at or below ten hardware objects per scanline. These are genuine held-input measurements; boot success was not treated as an FPS result.

## What changed

Instrumentation of the canonical color fights found 179 completely empty source-pair ranges among 557 native tile shifts with the pistol, 281/714 with the chaingun, and 295/743 with the launcher. Existing hardware-owned strips are zeroed, but their rectangular software fallback still shifts, shades and clips those areas before discovering they contain no pixels.

The runtime experiment derives per-column row masks from existing palette markers and hardware ownership, then skips empty source ranges before `native_row()`. It preserves palette bytes. Its metadata builder compiles to roughly 210 assembly lines and often costs more than the skipped work. Its ROM SHA-256 is `6f8c874fdd15dd45591ea55bbcef03ae0f2d70bee3d02fece7318e207f34b257`.

The baked experiment scans native image records offline and stores exact 18-bit strip occupancy. It covers 4,643 pose addresses, deduplicated to 351 bit patterns. Sorted address directories and replicated pattern pools consume 21,706 bytes in upper ROM banks 506 and 511. An ordinary autobanked helper reads the data with `copy_rom`; a short assembly decoder masks hardware ownership and produces the column row masks in SRAM 3 at B300–B336. `NATIVE_PALS`, native image formats, projected size, patch origins and existing occlusion tests remain intact. A missing metadata entry conservatively retains the source strips.

The baked ROM SHA-256 is `21e3a84fab84738d14e2f75cc3fbd42aa8ae88bf365e7666ed6c26fd3d5b63aa`. A second ROM scan confirmed its address keys were stable after relinking. Its final timing run used no instrumentation hooks. This is not a full visual or episode-wide correctness audit.

## Reproduction and next step

[The standalone research bundle](data/sparse-sprite-experiment.zip) includes the native renderer patch, generated data and helper sources, and a portable Python metadata regenerator. Addresses must be regenerated after linking; the README describes the stabilization check. The source was left out of the released engine. Standard GBDK banked calls cannot directly execute upper-bank code, so these upper banks contain data only.

The next useful architectural experiment is to make sparse source runs part of the imported sprite descriptor, so drawing does not perform an address search. Start with the expensive raw explosions and large patches. [Simon Owen’s sprite compiler](https://simonowen.com/blog/2020/05/04/tile2sam-code/) explains specializing around known empty and opaque regions; [Wolf3D’s scaler source](https://github.com/id-Software/wolf3d/blob/master/WOLFSRC/WL_SCALE.C) combines generated scaler entry points with solid column segments. [RP2040 Doom](https://kilograham.github.io/rp2040-doom/rendering.html) also clips segments before materializing their pixels. These are algorithm references; their processor and display costs differ from the GBC.
