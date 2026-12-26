"""Generate temporally consistent variants of the v90 paired reader."""

from collections import Counter
import hashlib
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import expand
import window
from expand import PAGE
from native_maps import OUT
from trial import expanded


def install(buf, levels):
    with TemporaryDirectory() as t:
        obj = Path(t) / "steady.o"
        rom = Path(t) / "steady.bin"
        subprocess.run(
            ["rgbasm", "-Werror", "-o", obj, Path(__file__).with_suffix(".asm")],
            check=True,
        )
        subprocess.run(["rgblink", "-o", rom, obj], check=True)
        code = rom.read_bytes()
    for bank, segment, addr, length, prefix in [
        (234, 1, 0x716C, 25, "fafbc291"),
        (234, 1, 0x41EA, 22, "00" * 22),
        (244, 2, 0x7746, 3, "cdf475"),
        (244, 2, 0x77CD, 3, "cdf475"),
        (244, 2, 0x7FCF, 49, "ff" * 49),
        (249, 3, 0x4448, 3, "46c5c3"),
        (249, 3, 0x5051, 39, "fafbc2b7"),
    ]:
        dst = (bank - 1) * PAGE + addr
        src = (segment - 1) * PAGE + addr
        assert buf[dst : dst + length].startswith(bytes.fromhex(prefix))
        buf[dst : dst + length] = code[src : src + length]
    # A CPU map address is always 01xxxxxx xxxxxxxx. Use those two
    # implied bits to carry the light without increasing directory size.
    base = (expand.BANK - 1) * PAGE
    seen = set()
    for slot in range(256):
        addr = struct.unpack_from("<H", buf, base + expand.DIRECTORY + 2 * slot)[0]
        if addr:
            for i in range(buf[base + addr]):
                s = base + addr + 1 + 16 * i
                k = bytes(buf[s : s + 8])
                assert k not in seen and buf[s + 13] >> 6 == 1 and 0 <= levels[k] <= 2
                seen.add(k)
                buf[s + 13] = (buf[s + 13] & 63) | (int(levels[k]) << 6)
    assert seen == set(levels)


def build(tag):
    rows, images = expanded()
    native = np.load(OUT / "live.npz")
    lights = np.zeros(len(images), "u1")

    def ring(k):
        return k[:4] + k[5:] + rows[k][0]

    count = Counter(map(ring, rows))
    assert tag in ("palette", "rings", "steady")
    use = np.array(
        [tag == "steady" or (tag == "rings" and count[ring(k)] != 256) for k in rows]
    )
    images[use] = native["maps"][use]
    lights[use] = native["lights"][use]
    data, stats = expand.build(rows, images, wet=True)
    buf = bytearray(data)
    install(buf, dict(zip(rows, lights, strict=True)))
    window.patch(buf)
    buf[334:336] = bytes(2)
    buf[334:336] = (sum(buf) & 65535).to_bytes(2, "big")
    assert len(buf) == 8388608
    data = bytes(buf)
    print(tag, hashlib.sha256(data).hexdigest(), flush=True)
    (OUT / (tag + ".gbc")).write_bytes(data)
    return data, rows, images, stats


if __name__ == "__main__":
    import sys
    import checks

    for tag in sys.argv[1:]:
        data, rows, images, stats = build(tag)
        checks.verify(data, rows, images)
