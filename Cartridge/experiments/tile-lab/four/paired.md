# Pair every compressed background with exact depth

The independent D experiment saves its own 560-byte surface map because the native renderer still needs it. When using C and D together, the compressed map already supplies the entire background. Keeping the second map limits D coverage and repeats the camera and sector checks.

[paired.py](paired.py) replaces the C directory with one table containing both pointers per key. [The assembly](depth.asm) checks the exact pose and all floor and ceiling pairs once. A hit restores depth and step clips, then decodes the matching map into the live surface buffer. The uncompressed map is never staged. A miss goes through the normal rasterizer and clears the map pointer before calling the ordinary shared-tile path. Panels and actors still use the live foreground pass. The independent D-only diagnostic builds byte-for-byte identically.

The paired build covers the exact same 324 keys as C. They include every spawn heading, 38 sampled forward positions and neighborhoods of the seven camera controls, with duplicates removed. The 324 depth records use 48,453 bytes. The joint directory uses 5,952 bytes and 340 bytes for two sets of sector heights. It replaces the old 8,192-byte map index and keeps both sets of guards. The extra upper-bank code uses 128 bytes in bank 256 and 139 in bank 498.

After the matrix run, execute `python experiments/tile-lab/four/paired_checks.py` from Cartridge with the matrix Python path. The check compares decoded maps with live projector outputs and checks native depths, materials, tangents, face codes and active step clips independently.

- All 648 draws across 324 distinct keys matched both references. Zero entered the BSP.
- An off-camera floor, off-camera ceiling, door height or coordinate change rejected each paired lookup. Restoring that byte recovered both hits.
- All 123 measured backgrounds and 21 complete gameplay frames matched the C-only build exactly. A pre-decode surface buffer may contain old data because decoding now supplies the entire background.
- In a 300-refresh PyBoy run at spawn, turning hit 174 of 174 draws for 34.44 visible FPS. Turning and firing hit 168 of 168 at 33.25 FPS. Walking straight from spawn hit 13 of 44 for 10.35 FPS. These are measurements of C paired with depth alone. Any extra live rendering work on a miss can alter the sampled route and timing.

The heading sweeps 192–205 and 216–229 both hit the paired cache at spawn. The second range only forces misses in the independent D experiment. Coverage during movement remains the constraint.
