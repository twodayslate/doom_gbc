"""Exercise the terminal wall phase of both cartridges on PyBoy's SM83.

Patch only the boot path and the boundary immediately before Publish in
memory. The implementation from $42fc to that boundary runs unmodified.
Poison the private and shared columns separately to detect writes outside
the aperture, stale reads and unintended writes through a shared pointer.
"""

import argparse
import csv
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import pack

from pyboy import PyBoy

from bench100 import BEFORE, OUT, PIN
from compile_relay import PAGE, checksum

BASE = 114 * PAGE
STACK = 0xCF00
EPOCH = 70
PRIVATE = bytes(range(0x80, 0x80 + 36))
SHARED = bytes(range(0xC0, 0xC0 + 40))
SAVED = bytes(i % 16 for i in range(28))


@dataclass(frozen=True)
class Case:
    group: str
    top: int = 0
    bottom: int = 28
    z: int = 45
    floor: int = 14
    ceil: int = 25
    axis: int = 0
    phase: int = 32
    near: int = 0
    far: int = 255
    state: str = "empty"
    mismatch: int = 0


def cases():
    # Every legal aperture, including fully closed ones.
    for top in range(29):
        for bottom in range(top, 29):
            for axis in (0, 16):
                for phase in (0, 12, 28):
                    yield Case("aperture", top, bottom, axis=axis, phase=phase)
                yield Case("distance", top, bottom, z=68, axis=axis)
                yield Case("void", top, bottom, axis=axis, far=254)
        for bottom in range(top):
            for axis in (0, 16):
                for far in (254, 255):
                    yield Case("crossed", top, bottom, axis=axis, far=far)
    for floor in range(-2, 43):
        for z in range(128):
            yield Case("trim", z=z, floor=floor, ceil=floor + 14, axis=(z & 1) * 16)
    for axis in (0, 16):
        for phase in range(256):
            for z in (0, 54, 55, 67, 68, 127):
                yield Case("material", axis=axis, phase=phase, z=z)
    for near in range(85):
        for z in (0, 27, 55, 68, 127):
            for top, bottom in ((0, 28), (2, 23), (14, 14)):
                yield Case("sector", top, bottom, near=near, z=z)
    for angle in range(256):
        yield Case(
            "sky", near=5, z=angle % 128, ceil=(angle % 36) - 2, axis=(angle & 1) * 16
        )
    for state in ("reuse", "hit", "stale", "collision"):
        for mismatch in range(4):
            for z in range(128):
                yield Case(
                    "cache",
                    z=z,
                    axis=(z & 1) * 16,
                    phase=(0, 12, 28)[z % 3],
                    state=state,
                    mismatch=mismatch,
                )


def material(c):
    # Compute v99's slot independently of the code under test.
    side = c.axis >> 4
    if c.far == 254:
        return 0x34
    if c.z >= 68:
        return 0x34 + side
    if c.z < 55:
        if c.phase % 64 < 12:
            return 0x45 if side else 0x54
        if c.phase % 64 < 28:
            return 0x14 + side
    return 4 + side


def prepare(m, i, c, flags, displaced):
    eye, x, y, direction = 96 + i % 32, (i * 4) & 255, (i * 12) & 255, (i // 3) & 3
    offset = (c.phase - (x if c.axis else y)) & 255
    if direction & (1 if c.axis else 2):
        offset ^= 255
    col = i % 20
    private = 0xA700 + 28 * col
    regs = bytes(
        (
            c.top,
            c.bottom,
            eye,
            c.z,
            c.near,
            0,
            c.axis,
            offset,
            col,
            private & 255,
            private >> 8,
            95,
            x,
            y,
            i & 255,
            c.far,
        )
    )
    m[0xFFA0:0xFFB0] = regs
    m[0xFFC0] = direction
    m[0xFF9C] = 0xAB
    m[0xD800 + c.near] = eye + c.floor
    m[0xD900 + c.near] = eye + c.ceil
    m[0xC1B1] = 255
    m[3, private - 4 : private + 32] = PRIVATE

    ink = material(c)
    # Displacements can move slots. Compare each implementation with
    # the correct key preinstalled and still require identical pixels.
    shift = 27 * (ink // 16 + (ink % 16) * 16)
    slot = (c.z + (shift if displaced else 3 * ink)) & 63
    addr = 0xB400 + 32 * slot
    tag = 0xA300 + slot
    key = bytes((ink, c.z, c.near, eye))
    age = {
        "empty": 0,
        "hit": EPOCH,
        "reuse": EPOCH - 1,
        "stale": EPOCH - 1,
        "collision": EPOCH,
    }[c.state]
    initial = bytearray(SHARED)
    if age:
        initial[4:8] = key
        initial[8:36] = SAVED
        if c.state in ("stale", "collision"):
            initial[4 + c.mismatch] ^= 1
    m[1, addr - 4 : addr + 36] = bytes(initial)
    m[1, tag] = age
    m[1, 0xA340] = EPOCH
    share = (
        not c.top and c.bottom == 28 and flags[c.near] != 255 and c.state != "collision"
    )

    def read():
        assert bytes(m[0xFFA2:0xFFA5]) == regs[2:5]
        assert bytes(m[0xFFA6:0xFFA9]) == regs[6:9]
        assert bytes(m[0xFFAC:0xFFB0]) == regs[12:]
        assert m[0xFFC0] == direction
        if c.far == 255:
            assert m[0xFF9C] == c.phase, (m[0xFF9C], c.phase)
        ptr = m[0xFFA9] + 256 * m[0xFFAA]
        assert ptr == (addr + 4 if share else private), (
            hex(ptr),
            hex(addr + 4),
            hex(private),
            share,
        )
        local = bytes(m[3, private - 4 : private + 32])
        cache = bytes(m[1, addr - 4 : addr + 36])
        assert m[1, tag] == (EPOCH if share else age)
        assert m[1, 0xA340] == EPOCH
        if share:
            assert local == PRIVATE
            assert cache[:8] == SHARED[:4] + key and cache[-4:] == SHARED[-4:], cache
            if c.state in ("hit", "reuse"):
                assert cache[8:36] == SAVED
        else:
            assert cache == initial
            assert (
                local[: 4 + c.top] == PRIVATE[: 4 + c.top]
                and local[4 + c.bottom :] == PRIVATE[4 + c.bottom :]
            ), local
        bands = cache[8:36] if share else local[4:32]
        assert bytes(m[ptr : ptr + 28]) == bands
        assert all(b < 16 for b in bands[c.top : c.bottom]), bands
        return bands

    return read


def controlled(rom, inputs, flags, displaced=False):
    data = bytearray(rom)
    data[0x100:0x104] = bytes.fromhex("c3 50 01 00")
    # Disable interrupts, enable SRAM, switch to bank 115. Restore SRAM
    # bank 3 before each case and enter with the far sector in A.
    code = bytes.fromhex("f3 31 00 cf 3e 0a ea 00 00 3e 73 ea 00 20")
    setup = 0x150 + len(code)
    code += bytes.fromhex("00 3e 03 ea 00 40 f0 af fe fd c3 fc 42")
    done = 0x150 + len(code)
    code += bytes([0, 0x18, (setup - done - 3) % 256])
    data[0x150 : 0x150 + len(code)] = code
    pos = BASE + 0x446E
    data[pos : pos + 3] = bytes([0xC3]) + pack("<H", done)
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    results, errors = [], []
    read = None

    def stamp(enter):
        nonlocal read
        i = len(results)
        if errors or i >= len(inputs):
            return
        try:
            assert gb.register_file.SP == STACK
            if enter:
                read = prepare(gb.memory, i, inputs[i], flags, displaced)
            else:
                results.append(read())
        except Exception as e:
            errors.append(e)

    try:
        gb.hook_register(0, setup, stamp, True)
        gb.hook_register(0, done, stamp, False)
        for _ in range(300):
            gb.tick(20, False)
            if errors:
                raise AssertionError((len(results), inputs[len(results)])) from errors[
                    0
                ]
            if len(results) == len(inputs):
                return results
        raise AssertionError(("timed out", len(results)))
    finally:
        gb.stop(save=False)


def run(path):
    if not __debug__:
        raise RuntimeError("Tests require assertions")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    flags = old[BASE + 0x4900 : BASE + 0x4900 + 85]
    inputs = list(cases())
    expected = controlled(old, inputs, flags)
    actual = controlled(
        new,
        inputs,
        flags,
        displaced=new[BASE + 0x4955 : BASE + 0x496A]
        != old[BASE + 0x4955 : BASE + 0x496A],
    )
    counts = Counter()
    for c, a, b in zip(inputs, expected, actual, strict=True):
        assert a == b, (c, a, b)
        counts[c.group, c.state] += 1
    with (path.parent / "wall-checks.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            (
                "group",
                "state",
                "cases",
                "compared_bands",
                "before_sha256",
                "after_sha256",
            )
        )
        digest = sha256(new).hexdigest()
        for (group, state), count in sorted(counts.items()):
            writer.writerow((group, state, count, 28 * count, PIN, digest))
    print(f"{len(inputs)} terminal wall cases matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?", default=OUT / "both.gbc")
    run(parser.parse_args().candidate)
