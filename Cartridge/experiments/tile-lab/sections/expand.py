"""Build the native cache in verified unused upper-bank tails of v90."""

import hashlib
import struct
from pathlib import Path

import depth
import samples
import strips
import zipdepth

OUT = samples.OUT
PAGE = 16384
BANK = 505
DIRECTORY = 0x4810
GUARDS = 0x7E00
SEARCH = 0x7F60


def install(buf, differences, codec):
    src = Path(depth.__file__).with_suffix(".asm").read_text()
    src = zipdepth.transform(src, differences)
    for before, after in [
        ("ld a,242", f"ld a,{BANK - 256}"),
        ("DIRECTORY EQU $5000", f"DIRECTORY EQU ${DIRECTORY:x}"),
        ("ROMX[$7300]", f"ROMX[${SEARCH:x}]"),
    ]:
        assert src.count(before) == 1
        src = src.replace(before, after)
    asm = OUT / "joint.asm"
    asm.write_text(src)
    depth.patch(buf, paired=True, source=asm, output=OUT, search=(BANK, SEARCH))
    codec.patch(buf)


class Space:
    def __init__(self, buf):
        self.buf = buf
        self.chunks = []
        self.sizes = {}
        # Keep the last aligned block of each live bank untouched, even if
        # its last data bytes happen to be $ff. Exclude transfer and index.
        for k in range(257, 512):
            if k == BANK:
                continue
            used = len(buf[k * PAGE : (k + 1) * PAGE].rstrip(b"\xff"))
            start = PAGE + ((used + 16) & ~15)
            if 0x8000 - start >= 80:
                self.chunks.append((k, start, 0x8000))

    def reserve(self, bank, addr, n):
        k, a, b = next(
            r for r in self.chunks if r[0] == bank and r[1] <= addr and r[2] >= addr + n
        )
        self.chunks.remove((k, a, b))
        if a < addr:
            self.chunks.append((k, a, addr))
        if addr + n < b:
            self.chunks.append((k, addr + n, b))
        return struct.pack("<BH", k - 256, addr)

    def put(self, payload, bank=None, addr=None):
        n = len(payload)
        if bank is None:
            found = [(b - a, k, a) for k, a, b in self.chunks if b - a >= n]
            if not found:
                raise MemoryError((self.label, n, self.free(), self.sizes))
            _, bank, addr = min(found)
        ptr = self.reserve(bank, addr, n)
        depth.insert(self.buf, bank, addr, payload)
        self.sizes[self.label] = self.sizes.get(self.label, 0) + n
        return ptr

    def free(self):
        return sum(b - a for _, a, b in self.chunks)


def directory(buf, rows, dp, mp):
    states = {}
    buckets = {}
    for k, (state, _) in rows.items():
        slot = k[0] ^ k[2] ^ k[4] ^ k[7]
        addr = states.setdefault(state, GUARDS + 170 * len(states))
        buckets.setdefault(slot, []).append(k + dp[k] + mp[k] + struct.pack("<H", addr))
    index = bytearray(512)
    for slot, items in buckets.items():
        struct.pack_into("<H", index, slot * 2, DIRECTORY + len(index))
        index.append(len(items))
        index.extend(b"".join(items))
    assert DIRECTORY + len(index) <= GUARDS and GUARDS + 170 * len(states) <= SEARCH
    depth.insert(buf, BANK, DIRECTORY, index)
    for state, addr in states.items():
        depth.insert(buf, BANK, addr, state)
    return len(index) + 170 * len(states)


def build(rows, maps, *, wet=False, differences=True, staged=False):
    buf = bytearray(depth.ROM.read_bytes())
    assert hashlib.sha256(buf).hexdigest() == depth.BASE
    if wet:
        import liquid

        liquid.patch(buf)
    import turbo

    codec = turbo if staged else strips
    install(buf, differences, codec)
    space = Space(buf)
    print("room", space.free(), flush=True)
    # Reserve the global dictionary before allocating the largest chunks.
    space.reserve(strips.BANK, strips.START, strips.SIZE)
    space.label = "depth"
    dp = zipdepth.pack(rows, space.put, differences)
    space.chunks.append((strips.BANK, strips.START, strips.START + strips.SIZE))
    space.label = "maps"
    mp = codec.pack(dict(zip(rows, maps, strict=True)), space.put)
    space.sizes["index"] = directory(buf, rows, dp, mp)
    print("layout", space.sizes, "unused", space.free(), flush=True)
    buf[334:336] = bytes(2)
    buf[334:336] = (sum(buf) & 65535).to_bytes(2, "big")
    assert len(buf) == 8388608
    return bytes(buf), space.sizes


def subset(n):
    rows, groups, maps = samples.load()
    return dict(list(rows.items())[:n]), groups[:n], maps[:n]


def main():
    import sys

    n = int(sys.argv[1])
    rows, groups, maps = subset(n)
    data, stats = build(rows, maps)
    (OUT / f"trial{n}.gbc").write_bytes(data)


if __name__ == "__main__":
    main()
