"""Run the old and new CGB tile writers over identical WRAM inputs.

The test-only launcher enters bank 118 on an emulated CPU. The synthetic
cases stress legal lookup domains independently, including tag combinations
that may never occur on a real map. Real inputs and expected outputs also
come directly from the running baseline cartridge before applying the launcher.
"""

import argparse
from collections import Counter
from contextlib import contextmanager
import csv
from hashlib import sha256
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from pyboy import PyBoy

import bench94
import expand
from measure90 import VIEW_SHARED, camera, shots

BEFORE = bench94.OUT / "both.gbc"
AFTER = BEFORE.parent.parent / "writer" / "both.gbc"
PIN = "d8b7aa3d0bbf1a52d73484334f8767da57ff29b83255a8eee0c73f3716ade8e3"
SHADE = 0x47C
BOOT = """
SECTION "Boot", ROM0[$0100]
    jp $0150
SECTION "Probe", ROM0[$0150]
    di
    ld sp,$fffe
    ld a,118
    ld [$2000],a
    xor a
    ld [$c000],a
    ld a,$a5
    ld [$c001],a
    ld a,9
    ld [$c2ff],a
Wait:
    ld a,[$c000]
    and a
    jr z,Wait
    call $4000
    xor a
    ld [$c000],a
    jr Wait
    ASSERT @ <= $0190
"""


def shim():
    with TemporaryDirectory() as tmp:
        subprocess.run(
            ["rgbasm", "-Werror", "-o", "boot.o", "-"],
            input=BOOT.encode(),
            cwd=tmp,
            check=True,
        )
        subprocess.run(["rgblink", "-o", "boot.bin", "boot.o"], cwd=tmp, check=True)
        return (Path(tmp) / "boot.bin").read_bytes()


def synthetic():
    rng = np.random.default_rng(95)
    y, x = np.indices((14, 20))
    col = np.arange(20)
    for group, count in (
        ("tags", 256 * 4 * 2),
        ("joins", 134 * 2),
        ("deck", 128 * 2),
        ("strips", (256 * 8 * 16 + 19) // 20),
        ("wall_exit", 13 * 2),
    ):
        for i in range(count):
            page = rng.integers(256, size=4096, dtype=np.uint8)
            tags, attrs = page[:1024].reshape(2, 16, 32)[:, :14, :20]
            mats, phases, faces = (page[k : k + 20] for k in (0x4A8, 0x4C0, 0x4E0))
            deck = page[0xE60:0xF00]
            deck[:] &= 127
            mats[:] = 5 * (mats % 8)
            if group == "tags":
                # Every cell sees all tags at each of the four mirror/tint
                # settings, for both the static and solid-wall thresholds.
                tags[:] = (23 * y + 17 * x + i) % 256
                attrs[:] = ((y + x + i // 256) % 4) * 4
                attrs[:] = (attrs & 4) | ((attrs & 8) << 2)
                if i < 1024:
                    faces[:] = 0
                else:
                    faces[faces == 0] = 1
            elif group == "joins":
                tags[:] = 142
                attrs[:] = (i // 2 + 7 * x + 13 * y) % 134
            elif group == "deck":
                # Outer rows select all 128 projected cells in both ramps.
                tags[:] = 148
                deck[:] = (np.arange(160) + i // 2) % 128
                attrs[:] = ((i + x + y) % 2) * 4
            elif group == "wall_exit":
                # Break a full wall at each possible recovery label.
                # Distinct tags on the same row exercise both comparisons
                # around the interval, including joins, ramps and caps.
                faces[faces == 0] = 1
                tags[:] = 66 + (x + y + i) % 55
                tags[1 + i // 2] = np.resize(
                    [0, 65, 121, 136, 137, 142, 143, 148, 156, 255], 20
                )
                attrs[:] %= 134
            else:
                # Enumerate every material, orientation/depth byte and
                # horizontal texture bucket, including no-face columns.
                key = (20 * i + col) % 32768
                mats[:] = 5 * (key // 4096)
                phases[:] = (key % 16) * 4
                faces[:] = (key // 16) % 256
                tags[:] = 66 + (x + y + i) % 55
            assert np.all(attrs[tags == 142] < 134)
            yield group, i, 2 + i % 2, page.tobytes(), None


def generated(rom):
    """Capture actual writer inputs and outputs on all 123 matched views."""
    c = camera(rom)
    gb, m = c.gb, c.gb.memory
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    snapshots = []

    def record(which):
        snapshots.append((which, m[0xFF70] & 7, bytes(m[0xD000:0xE000])))

    try:
        gb.hook_register(118, 0x4000, record, "entry")
        gb.hook_register(118, 0x4430, record, "return")
        cases = [s for s in shots()[0] if s.background]
        assert len(cases) == 123
        for pose in cases:
            snapshots.clear()
            x, y, yaw = pose.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=pose.opened)
            assert [s[0] for s in snapshots] == ["entry", "return"] * 2, pose.name
            for j in (0, 2):
                _, bank, panel = snapshots[j]
                _, end, expected = snapshots[j + 1]
                assert bank == end and bank in (2, 3)
                yield "game", f"{pose.name}-{j // 2}", bank, panel, expected
    finally:
        gb.stop(save=False)


@contextmanager
def worker(rom, boot):
    data = bytearray(rom)
    for a, b in ((0x100, 0x103), (0x150, 0x190)):
        data[a:b] = boot[a:b]
    gb = PyBoy(io.BytesIO(data), window="null", sound_emulated=False)
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        m = gb.memory
        assert m[0xC001] == 0xA5
        returns = []
        gb.hook_register(118, 0x4430, returns.append, 1)

        def process(key, bank, panel):
            returns.clear()
            m[0xFF70] = bank
            m[0xC289] = bank
            m[0xD000:0xE000] = panel
            m[0xC000] = 1
            for _ in range(8):
                gb.tick(1, False)
                if not m[0xC000]:
                    break
            assert (
                m[0xC000] == 0 and returns == [1] and gb.register_file.SP == 0xFFFE
            ), key
            assert m[0xFF70] & 7 == bank, key
            return bytes(m[0xD000:0xE000])

        yield process
    finally:
        gb.stop(save=False)


def compare(key, expected, actual):
    # The shade latch is disposable scratch. All other bytes include
    # both visible planes, the untouched row padding and work tables.
    if actual != expected:
        for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
            if i != SHADE and a != b:
                raise AssertionError((key, hex(0xD000 + i), a, b))


def run(path):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    before, after = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(before).hexdigest() == PIN
    digest = sha256(after).hexdigest()
    counts = Counter()
    boot = shim()
    game = list(generated(before))
    with worker(before, boot) as original, worker(after, boot) as trial:
        for cases in (game, synthetic()):
            for kind, case, bank, panel, expected in cases:
                key = kind, case, bank
                ref = original(key, bank, panel)
                if expected is not None:
                    compare(key, expected, ref)
                compare(key, ref, trial(key, bank, panel))
                counts[kind, bank] += 1
    prefix = "" if path.stem == "both" else path.stem + "-"
    with path.with_name(prefix + "writer-check.csv").open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(
            [
                "group",
                "bank",
                "panels",
                "tile_attribute_bytes",
                "guarded_bytes",
                "before_sha256",
                "after_sha256",
            ]
        )
        for (group, bank), n in sorted(counts.items()):
            out.writerow([group, bank, n, n * 560, n * (4096 - 560 - 1), PIN, digest])
    print("writer parity", sum(counts.values()), "panels", dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=AFTER)
    run(parser.parse_args().path)
