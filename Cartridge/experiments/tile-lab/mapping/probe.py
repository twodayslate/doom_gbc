"""Build an isolated, camera-keyed diagnostic from an exact v90 ROM copy."""

import hashlib
import struct
import subprocess
from pathlib import Path
import numpy as np
from capture90 import (
    ROM,
    WAD,
    OUT,
    capture,
    shots,
    LiveHangar,
    Camera,
    Mission,
    Wad,
    VIEW_SHARED,
)
from capture90 import original_cells
from native import read


def bake():
    data = ROM.read_bytes()
    level = Mission(data, Wad(WAD), 1)
    rows = [s for s in shots()[0] if s.background][:7]
    cam = Camera(data, level, 1, sound=False, readiness_refreshes=900)
    live = LiveHangar(ROM, WAD, Path(str(ROM) + ".debug/symbols.noi"))
    live.attach(cam.gb)
    states = {}
    items = []
    try:
        views = []
        for s in rows:
            x, y, yaw = s.camera[:3]
            views.append((x - level.ox, level.oy - y, yaw, s.opened))
        views.extend((1856, 1616, yaw, ()) for yaw in range(192, 206))
        for x, y, yaw, opened in views:
            cam.view(x, y, yaw, VIEW_SHARED, hidden=range(level.objects), opened=opened)
            if live.error:
                raise live.error
            pose, state = next(reversed(live.projector.maps))
            assert pose[:3] == (x, y, yaw)
            assert len(state) == 170
            states.setdefault(state, len(states))
            key = struct.pack(
                "<HHBBBb", x, y, yaw, pose[3], ((pose[4] - 41) // 8) & 255, state[9]
            )
            items.append(
                (key, states[state], live.projector.maps[pose, state].tobytes())
            )
    finally:
        cam.gb.stop(save=False)
    print("sector snapshots", len(states), "views", len(items), flush=True)
    assert len(states) == 2
    buf = bytearray(
        b"".join(np.frombuffer(s, "u1").reshape(85, 2).T.tobytes() for s in states)
    )
    directory = bytearray()
    for key, num, frame in items:
        directory.extend(key + struct.pack("<HH", 3880 + num * 170, 3880 + len(buf)))
        buf.extend(frame)
    return buf, directory


def build():
    data = bytearray(ROM.read_bytes())
    assert (
        hashlib.sha256(data).hexdigest()
        == "fab555513a10e7f6246d8a2d1e6c8911947e315f30e4a4989a78186ab78ea3a0"
    )
    subprocess.run(
        [
            "rgbasm",
            "-Werror",
            "-o",
            OUT / "probe.o",
            Path(__file__).with_name("probe.asm"),
        ],
        check=True,
    )
    subprocess.run(
        ["rgblink", "-o", OUT / "probe.bin", "-n", OUT / "probe.sym", OUT / "probe.o"],
        check=True,
    )
    code = (OUT / "probe.bin").read_bytes()
    offset = 249 * 16384
    # The unused bank-zero palette-4 pages are reclaimed only in this local probe.
    assert data[offset : offset + 3] == bytes.fromhex("2100d0")
    original_cells(data)  # Validate the historical lookup address and contents.
    tables = read("fast_color_data.inc", "fast_pairs")[176:].reshape(-1, 5, 256)
    assert not np.any(tables[:, [1, 3], :] & 15 == 4)
    buf, directory = bake()
    data[offset : offset + 3] = code[0x4000:0x4003]
    data[offset + 0x43B : offset + 0x53B] = code[0x443B:0x453B]
    assert len(directory) == 252
    data[offset + 0x103B : offset + 0x103B + len(directory)] = directory
    start = 498 * 16384 + 3880
    assert len(buf) == 12100 and set(data[start : start + len(buf)]) == {255}
    data[start : start + len(buf)] = buf
    data[0x14E:0x150] = b"\0\0"
    data[0x14E:0x150] = (sum(data) & 65535).to_bytes(2, "big")
    (OUT / "probe.gbc").write_bytes(data)
    return bytes(data)


if __name__ == "__main__":
    data = build()
    d = capture(False, data)
    np.savez(OUT / "probe.npz", **d)
    n, h = [np.load(OUT / (x + ".npz")) for x in ("native", "live")]
    for i, name in enumerate(d["names"]):
        expected = h["lcd"][i] if i < 7 else n["lcd"][i]
        diff = (d["lcd"][i] != expected).any(axis=2).sum()
        if i < 7 or diff:
            print(name, diff, flush=True)
    np.testing.assert_array_equal(d["lcd"][:7], h["lcd"][:7])
    np.testing.assert_array_equal(d["lcd"][7:], n["lcd"][7:])
