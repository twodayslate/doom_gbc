# Compressing neighboring background maps

The camera often skips headings during a turn. Sharing a dictionary across adjacent views allows the ROM to jump directly to any stored heading. A chain of frame differences would require decoding intermediate headings or keeping more keyframes.

[delta.py](delta.py) projects the 256 starting headings, 38 first-level walk samples from an ordinary v90 forward run and 30 additional camera/heading/door combinations. The fixed comparison views are deliberately represented. Each pose uses the live projector without future-frame smoothing. The compressor uses the camera and sector state only. The PC reference colors and surface labels are withheld.

Each of ten upper banks gets a 512-byte dictionary of its most common tile ID and attribute pairs. A one-byte token selects a pair, or 255 introduces two literal bytes. The dictionary planes align to the last two pages in the bank. The [SM83 decoder](delta.asm) runs from available WRAM scratch and restores bank 249 between rows so the audio interrupt can run. The directory uses one slot per heading at spawn and a second table with linear probing elsewhere. Every hit requires exact coordinates, heading, sector, eye height, door state and all 85 floor and ceiling pairs. Misses rejoin the ordinary renderer. The cache replaces the background only and retains the existing depth pass.

## Map payload for 324 poses

| Encoding | Bytes |
|---|---:|
| Uncompressed tile IDs and attributes | 181,440 |
| One raw map followed by 323 change masks and replacement pairs | 144,183 |
| A single dictionary for all views | 142,168 |
| Same ten group sizes, shuffled with stride 101 | 140,350 |
| Dictionaries shared by neighbors, running in the ROM | 118,952 |

The final encoding saves 34.4% of the uncompressed map bytes. Its 8,192-byte directory and two 170-byte snapshots bring upper-bank use to 127,484 bytes. The routine reuses two reserved pages in bank 249. The other compression methods were compared for storage only. The shuffled group sizes need not fit the same physical banks.

## Direct checks

From Cartridge with the same [v90 prerequisites](../mapping/README.md), run the following with the PyBoy interpreter.

```sh
export PYTHONPATH=experiments/tile-lab/four:experiments/tile-lab/mapping:experiments/tile-lab:experiments/pixel-audit:tests:tools
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2
python3 experiments/tile-lab/four/delta.py
python3 experiments/tile-lab/four/delta_checks.py
```

The independent delta-only check reads WRAM after native decoding and before the live controls pass. All 324 maps matched their desktop tile IDs and attributes byte for byte. Changing an off-camera floor, ceiling, door height or coordinate rejected a cached view. Restoring each value restored the hit. All 21 actor-enabled LCD frames in the earlier comparison suite matched the interactive projector. The seven fixed background controls matched that projector and the other 116 audit views matched stock. These results establish decoder accuracy and fallback, with coverage biased toward the selected starting poses.
