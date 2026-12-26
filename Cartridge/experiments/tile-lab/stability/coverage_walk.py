"""Measure actual directory coverage on the separate v89 playthrough."""

from pathlib import Path
import struct
from tempfile import TemporaryDirectory

import numpy as np
import delta
import expand
import record_hangar
import window
from evaluate import rom, save
from native_maps import OUT
from samples import OUT as SAMPLES, key_for


def route():
    cameras = []

    def setup(gb):
        def inspect(_):
            pose, state = delta.snapshot(gb)
            cameras.append((key_for(pose, state), state, window.read_origin(gb)))

        gb.hook_register(0xF5, 0x5DF4, inspect, None)

    with TemporaryDirectory(dir=OUT) as d:
        record_hangar.capture(
            Path("build/graphics-v89/textured-play-v89.gbc"), Path(d), setup=setup
        )
    assert (
        b"".join(key + state for key, state, _ in cameras)
        == np.load(SAMPLES / "holdout.npy").tobytes()
    )
    return cameras


def score(tag, cameras):
    data = rom(tag).read_bytes()
    records = set()
    for slot in range(256):
        offset = struct.unpack_from(
            "<H", data, window.BASE + expand.DIRECTORY + slot * 2
        )[0]
        if not offset:
            continue
        bucket = window.BASE + offset
        for j in range(data[bucket]):
            pos = bucket + 1 + 16 * j
            h = window.BASE + struct.unpack_from("<H", data, pos + 14)[0]
            records.add((slot, data[pos : pos + 8], data[h : h + 170]))
    hits = 0
    for key, state, grid in cameras:
        slot = key[0] ^ key[2] ^ key[4] ^ key[7]
        wire = key if tag == "expanded" else key[:7] + bytes([window.guard(*grid)])
        hits += (slot, wire, state) in records
    return dict(
        build=tag,
        records=len(records),
        draws=len(cameras),
        hits=hits,
        percent=round(100 * hits / len(cameras), 3),
    )


if __name__ == "__main__":
    cameras = route()
    rows = [score(tag, cameras) for tag in ("expanded", "steady", "moving")]
    print(rows)
    save("coverage", rows)
