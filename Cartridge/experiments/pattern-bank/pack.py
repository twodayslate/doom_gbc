"""A two-level native index. All data remain within MBC5's 512 ROM banks."""

import os
from pathlib import Path
from project import REGIONS
import cart
from extend_grid import EXTENDED, cells

HERE = Path(__file__).parent
PASS = 0x6040
PATTERNS = set(range(405, 413))
NAMES = ["Library", "Reuse", "Edges", "Coverage", "Packed"]


class Layout:
    base = 0x56C0
    # Keep the fetch kernel in the renderer buffer between hits.
    # The live renderer overwrites its prefix when it takes the buffer.
    guard = (
        """ld hl,#0xd600
    ld a,(hl+)
    cp #0x11
    jr nz,02487$
    ld a,(hl+)
    or a
    jr nz,02487$
    ld a,(hl+)
    cp #0xd7
    jr nz,02487$
    ld a,(hl)
    cp #0x7b
    jr z,02488$
02487$:"""
        if not os.getenv("ALWAYS_COPY")
        else ""
    )
    copy = """  ld b,#20
02483$:
    ld a,(hl+)
    ld (de),a
    inc e
    dec b
    jr nz,02483$
02488$:"""
    # Each directory entry covers two cells. Low bits mark which of the
    # two are populated. The X half selects a 128-byte offset in fetch.c.
    select = """bit 0,l
    res 0,l
    ld a,(hl+)
    ld b,a
    ld c,(hl)
    jr nz,02485$
    bit 0,c
    jp z,02499$
    ld a,c
    and #252
    jr 02486$
02485$:
    bit 1,c
    jp z,02499$
    ld a,c
    and #252
    or #2
02486$:
    ld c,a
    ld a,(#0xc184)
    and #8
    rrca
    rrca
    rrca
    or c
    ld c,a"""

    def __init__(self, name):
        self.regions = EXTENDED if name in ("Coverage", "Packed") else REGIONS
        self.detail = name != "Packed"
        self.reuse = name != "Library"

    def compile(self, name, address, defs=""):
        source = cart.link.work / name
        where = cart.HERE if name == "draw.c" else HERE
        source.write_text(defs + (where / name).read_text())
        return cart.link.compile_code(source, address)

    def assembly(self, name, addr):
        if name == "fetch.c":
            return self.fetch + self.upload
        opt = f"#define PATTERN_PASS {PASS}\n" if self.detail else ""
        return self.compile(name, addr, f"#define DENSE 1\n#define FACETS 1\n{opt}")

    def install(self, put, a):
        self.fetch = self.compile(
            "fetch.c", 0x4000, f"#define DETAIL {int(self.detail)}\n"
        )
        assert self.fetch[:4] == bytes.fromhex("11 00 d7 7b")
        self.upload = b""
        if self.detail:
            self.upload = self.compile("upload.c", 0x4000)
            code = self.compile(
                "cache.c",
                PASS,
                f"#define UPLOAD {0xD600 + len(self.fetch)}\n#define REUSE {int(self.reuse)}\n",
            )
            assert PASS + len(code) <= 0x6300
            put(255, PASS, code)
        records = a["records"]
        per = 16384 // records.shape[1]
        assert len(records) <= 15 * per
        banks = set(range(305, 305 + (len(records) + per - 1) // per))
        for b in sorted(banks):
            offset = (b - 305) * per
            put(b, 0x4000, records[offset : offset + per].tobytes())
        artbanks = PATTERNS if self.detail else set()
        for b in artbanks:
            offset = (b - 405) * 1024
            put(b, 0x4000, a["library"][offset : offset + 1024].tobytes())
        slots = set(cart.fine_grid.locations())
        places = sorted(
            (b, h)
            for b, h in slots
            if b not in banks | artbanks and h % 1024 == 0 and (b, h + 512) in slots
        )
        mapping = {
            tuple(p): key.tobytes()
            for p, key in zip(a["poses"], a["index"].reshape(-1, 64), strict=True)
        }
        directory = bytearray()
        count = 0
        rows = list(cells(self.regions))
        for left, right in zip(rows[::2], rows[1::2], strict=True):
            if not (left or right):
                directory += bytes(2)
                continue
            b, h = places[count]
            mask = bool(left) + 2 * bool(right)
            directory += bytes([b - 256, (h >> 8) | mask])
            for j, cell in enumerate((left, right)):
                if cell:
                    put(b, h + 512 * j, b"".join(mapping.pop(p) for p in cell))
            count += 1
        assert not mapping and cart.DIRECTORY + len(directory) <= PASS
        put(255, cart.DIRECTORY, directory)
        return count, places


def build(name):
    assert name in NAMES
    cart.build(80, name, Layout(name))


if __name__ == "__main__":
    import sys

    for name in sys.argv[1:] or NAMES:
        build(name)
