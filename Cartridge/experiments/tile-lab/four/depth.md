# Exact depth and clip snapshots

This trial asks which geometry work the cartridge can skip without changing the visible surfaces or allowing a live actor to cross a stair edge. It targets the local v90 build in [the earlier mapping study](../mapping/README.md). It leaves the ordinary game source and ROM alone.

## Capture and replay

[depth.py](depth.py) records the input to the shared-tile selector in PyBoy. Each snapshot holds 560 bytes of surface IDs and attributes, 60 bytes of materials, tangents and face codes, 20 depth bytes, a clip length, 20 clip counts and three bytes per active stair edge. A depth byte stores two identical half-column distances in units of four world coordinates. The collector verifies both invariants before encoding. Step records preserve support height, distance and screen height. A single depth value alone would lose the floor transitions.

The 90 views include 14 audit poses, 38 samples from a forward walk in the original ROM, and 38 spawn headings. The first 14 cover the door both shut and open. The other spawn directions fill available bank tails in the range 257–449. Their sizes limit which records fit. The measured run can take a different path through the camera samples as its frame time changes.

| Additional upper-bank use | Bytes |
|---|---:|
| Snapshot payloads | 66,474 |
| Hash directory and camera keys | 1,853 |
| Two sets of 85 floor and ceiling pairs | 340 |
| Bank 256 search and transfer code including padding | 389 |
| Total | 69,056 |

[depth.asm](depth.asm) reuses 170 bytes of fast-pair alignment padding, two lower-bank tails, and the inactive span kernel in render pages 2 and 3. The code splits upper-bank reads so the audio timer can run between batches. The lookup first checks the mission and mode, then the full camera key and all 170 height bytes. A miss resumes the original BSP. A hit restores the native distance pairs, material and projection vectors, surface map and all active occlusion records. The normal shared-tile selector, panels, masked walls, actors, logic, weapons and HUD still run. This makes the depth experiment composable with later tile and map changes.

## Checks

With the other scripts on the four-way experiment's Python path, run `python experiments/tile-lab/four/depth_checks.py` from Cartridge. The test builds an in-memory copy and keeps the PC reference out of the snapshot generator.

- On 180 draws at all 90 stored poses, the instrumented cartridge never entered the native BSP and exactly restored the sampled map, materials, depths and active clip records.
- Changing an off-screen floor or ceiling, door height, coordinate or heading rejected the entry. Each restoration enabled it again.
- All 123 background captures matched v90 exactly. With live actors, 20 of 21 full screens matched at the same refresh. The computer-room soldiers were at a different point in their animation. The game tick counter was one ahead in the trial.
- Forcing 140 page flips at spawn across headings 192–205 went from 11.565 to 29.547 world FPS. Forcing misses at headings 216–229 went from 12.924 to 12.904. The first implementation linearly scanned the directory and achieved 29.135 and 12.014 respectively. A bucket lookup reduced the miss penalty.

These figures describe a controlled emulator test. A full world page is not guaranteed to display a different LCD image, and a turn within the stored headings does not predict the whole level's rate.
