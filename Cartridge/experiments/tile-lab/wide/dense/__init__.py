"""Pack repeated yaw sweeps without repeating the camera metadata."""

from pathlib import Path
import re
import struct

import depth
import expand
import window

# tools/doom_sounds.py emits the PCM packets first, followed by ".ds" fill
# up to $6c00, then gain tables and the mixer. These are *not* bank tails.
# Use the actual packet directory rather than guessing from runs of $ff.
SOUNDS = Path("plugins/phobos/engine/include/sound_directory.inc")
GAINS = 0x6C00


def fills():
    from doom_sounds import NAMES, PCM_BANKS

    clips = re.findall(r"{(\d+), sfx(\d+)\+(\d+), (\d+)}", SOUNDS.read_text())
    assert len(clips) == len(NAMES)
    ends = {}
    for low, index, addr, packets in clips:
        bank = 256 + int(low)
        assert bank == PCM_BANKS[int(index)] and bank != expand.BANK
        assert int(addr) == ends.get(bank, 0)
        ends[bank] = int(addr) + 16 * int(packets)
    for bank, used in ends.items():
        start = expand.PAGE + used
        assert start <= GAINS
        if start < GAINS:
            yield bank, start, GAINS


def combat_fills(buf):
    # tools/combat_maps.py append_rows() pads the end of each packed row
    # pool with zeros up to the directory of reversed 16-bit pointers.
    def bounds(bank, count, width):
        assert count and width and 2 * count < expand.PAGE
        stop = 0x8000 - 2 * count
        page = (bank - 1) * expand.PAGE
        rows = struct.unpack_from(f"<{count}H", buf, page + stop)
        start = max(rows) + width
        assert expand.PAGE <= min(rows) < start <= stop
        assert buf[page + start : page + stop] == bytes(stop - start)
        return start, stop, min(rows)

    for i in range(9):
        # The first adjacency pointer follows 128 bytes of spawn headings
        # and one 16-bit offset per sector (tools/monster_senses.py).
        sense = 440 + i
        first = struct.unpack_from("<H", buf, sense * expand.PAGE + 128)[0]
        sectors, tail = divmod(first - 128, 2)
        assert not tail and 0 < sectors < 256
        bank = 274 + i
        start, stop, first_row = bounds(bank, sectors, (sectors + 3) // 4)
        yield bank, start, stop
        # A visibility row starts immediately after one 3-byte pointer
        # per movement block (tools/monster_geometry.py). Clearance uses
        # 64 two-bit cells per block in the corresponding senses bank.
        blocks, tail = divmod(first_row - expand.PAGE, 3)
        assert not tail
        start, stop, _ = bounds(sense, blocks, 16)
        yield sense, start, stop


class Space(expand.Space):
    def __init__(self, buf):
        super().__init__(buf)
        self.padding = dict()
        for bank, start, stop in fills():
            page = (bank - 1) * expand.PAGE
            assert buf[page + start : page + stop] == b"\xff" * (stop - start)
            assert all(k != bank or b <= start or a >= stop for k, a, b in self.chunks)
            self.chunks.append((bank, start, stop))
        for bank, start, stop in combat_fills(buf):
            assert all(k != bank for k, _, _ in self.chunks)
            self.padding[bank] = start, stop
            self.chunks.append((bank, start, stop))

    def reserve(self, bank, addr, n):
        ptr = super().reserve(bank, addr, n)
        if bank in self.padding:
            # depth.insert checks $ff. Convert only the allocation, leaving
            # any unused padding byte-identical to the original cartridge.
            first, last = self.padding[bank]
            assert first <= addr and addr + n <= last
            base = (bank - 1) * expand.PAGE + addr
            assert self.buf[base : base + n] == bytes(n)
            self.buf[base : base + n] = b"\xff" * n
        return ptr


def search(source):
    """Add indirection to the existing reader and preserve all its guards."""
    # Given exact x,y and the checked ceiling, bucket equality implies
    # heading equality. Omit only the yaw, explicitly checking the ceiling.
    for old, new in [
        (
            ".scan\n    push hl\n",
            """.scan
    ld a,[hli]
    ld c,[hl]
    inc hl
    push hl
    ld h,c
    ld l,a
""",
        ),
        ("ld a,[$c197]", "ld a,[$c521]"),
        ("    pop de\n    ld de,$d440", "    ld c,[hl]\n    pop hl\n    ld de,$d440"),
        (
            "    ld a,[hli]\n    ld h,[hl]\n    ld l,a\n    ld de,$c500",
            f"    ld l,c\n    ld h,${expand.GUARDS >> 8:02x}\n    ld de,$c500",
        ),
        ("ld de,10+FIELDS", "ld de,FIELDS"),
    ]:
        assert source.count(old) == 1
        source = source.replace(old, new)
    return source


def directory(buf, rows, grids, dp, mp):
    # Eight-byte witnesses cover x, y, ceiling, sector, eye and grid. Each
    # also carries one offset into the shared sector height page.
    directory = bytearray(512)
    states = {}
    cameras = {}
    buckets = {}
    assert expand.GUARDS & 255 == 0
    for k, (state, _) in rows.items():
        assert len(k) in (8, 9) and len(state) == 170 and k[7] == state[9]
        x, y = struct.unpack_from("<HH", k)
        guard = window._checked_guard(x, y, tuple(grids[k]))
        assert len(k) == 8 or k[8] == guard
        wire = k[:4] + bytes([k[7], k[5], k[6], guard])
        offset = states.setdefault(state, len(states) * 170)
        if offset > 255 or expand.GUARDS + offset + 170 > expand.SEARCH:
            raise MemoryError("Height witnesses exceed the guard page")
        if wire not in cameras:
            cameras[wire] = (expand.DIRECTORY + len(directory), offset)
            directory.extend(wire + bytes([offset]))
        addr, actual = cameras[wire]
        assert actual == offset
        slot = k[0] ^ k[2] ^ k[4] ^ k[7]
        buckets.setdefault(slot, []).append(struct.pack("<H", addr) + dp[k] + mp[k])
    for slot, entries in buckets.items():
        struct.pack_into("<H", directory, slot * 2, expand.DIRECTORY + len(directory))
        directory.append(len(entries))
        directory.extend(b"".join(entries))
    if expand.DIRECTORY + len(directory) > expand.GUARDS:
        raise MemoryError((len(cameras), len(rows), len(directory)))
    depth.insert(buf, expand.BANK, expand.DIRECTORY, directory)
    for state, off in states.items():
        depth.insert(buf, expand.BANK, expand.GUARDS + off, state)
    return len(directory) + 170 * len(states)
