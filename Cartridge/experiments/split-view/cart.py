"""Build diagnostic ROMs from the pinned v84 gameplay harness and new sample tables."""

import hashlib
import sys
from pathlib import Path
import numpy as np
from project import OUT, REGIONS, RAYS, points, DENSE, PREFIX
import fine_grid
import compile_views as link
from scene import m, raw, sym, v84_spare_tiles

HERE = Path(__file__).parent
BASE = 0x5700
DIRECTORY = 0x5C00
FETCH = 0x5B00
DRAW = 0x6400


def router(size, layout=None):
    seq = ["#pragma bank 255", "void route(void) __naked {", "__asm"]

    def emit(code):
        seq.extend(code.splitlines())

    for addr, val in (
        (0xC196, 0),
        (0xC2FE, 0),
        (0xC2FF, 5),
        (0xC1B1, 255),
        (0xCDC8, 255),
        # Every closed door participates, even after a movement finishes.
        *(
            (0xC501 + 8 * i, sec[1] & 255)
            for i, sec in enumerate(m.native)
            if sec[3] & 1
        ),
    ):
        emit(f"ld a,(#{addr})\ncp #{val}\njp nz,02499$")
    offset = DIRECTORY
    regions = layout.regions if layout else REGIONS
    stride = 1 if layout else 2
    skip_op = "jr" if layout else "jp"
    for i, (_, x, y, w, h) in enumerate(regions):
        skip = f"{2300 + i:05}$"
        for addr, origin, limit in ((0xC182, x, w), (0xC184, y, h)):
            emit(f"""ld a,(#{addr})
   sub #{origin & 255}
   ld l,a
   ld a,(#{addr + 1})
   sbc #{origin >> 8}
   cp #4
   {skip_op} nc,{skip}
   swap a
   ld h,a
   ld a,l
   swap a
   and #15
   or h
   cp #{limit}
   {skip_op} nc,{skip}""")
            if addr == 0xC182:
                emit("ld c,a")
        emit("ld l,a\nld h,#0\nld e,l\nld d,h")
        for bit in bin(w)[3:]:
            emit("add hl,hl")
            if bit == "1":
                emit("add hl,de")
        emit(f"""ld b,#0
  add hl,bc
  {"add hl,hl" if not layout else ""}
  ld de,#{offset}
  add hl,de
  jp 02480$
{skip}:""")
        offset += w * h * stride
    assert offset <= DRAW

    def call(fn, how):
        return f"ld e,#{sym[fn] >> 16}\nld hl,#{sym[fn] & 65535}\n{how} {hex(sym['___sdcc_bcall_ehl'])}"

    extra = (
        """ld a,(#0xc184)
  and #8
  rrca
  rrca
  ld d,a
  ld a,(#0xc182)
  and #8
  rrca
  rrca
  rrca
  or d
  add c
  ld c,a"""
        if DENSE
        else ""
    )
    select = """ld a,(hl+)
  or a
  jp z,02499$
  ld b,a
  ld c,(hl)"""
    if layout:
        select, extra = layout.select, ""
    copy = (
        """  .rept 20
   ld a,(hl+)
   ld (de),a
   inc e
  .endm"""
        if not layout
        else layout.copy
    )
    emit(f"""jp 02499$
02480$:
  {select}
  {extra}
  push bc
  ld a,(#0xd525)
  cp #128
  jr nz,02481$
  {call("_prepare_view", "call")}
02481$:
  {layout.guard if layout else ""}
  ld hl,#{FETCH}
  ld de,#0xd600
  ld b,#{size}
02482$:
  ld a,(hl+)
  ld (de),a
  inc e
  dec b
  jr nz,02482$
  ld hl,#0x67c0
  ld e,#0xc0
{copy}
  pop bc
  call 0xd600
  jp {hex(DRAW)}
02499$:
  {call("_render_source_bsp", "jp")}
__endasm;
}}""")
    return "\n".join(seq) + "\n"


def build(n, variant=None, layout=None):
    link.work = OUT / "obj"
    link.work.mkdir(exist_ok=True, parents=True)
    stem = variant or f"{PREFIX}{n}"
    a = np.load(OUT / f"{stem}.npz")
    img = bytearray(raw)
    fine_grid.lock(img)

    def put(b, addr, data):
        i = b * 16384 + addr - 16384
        assert 0x4000 <= addr and addr + len(data) <= 0x8000
        assert img[i : i + len(data)] == b"\xff" * len(data), (b, addr, len(data))
        img[i : i + len(data)] = data

    if layout:
        count, places = layout.install(put, a)
    else:
        slots = set(fine_grid.locations())
        places = sorted(
            (b, h) for b, h in slots if h % 1024 == 0 and (b, h + 512) in slots
        )
        rows = iter(a["data"])
        directory = bytearray()
        count = 0
        poses = iter(points())
        for p in poses:
            if p is None:
                directory += bytes(2)
                continue
            if DENSE:
                for _ in range(3):
                    q = next(poses)
                    assert (p[0] // 16, p[1] // 16) == (q[0] // 16, q[1] // 16)
            b, h = places[count]
            put(b, h, next(rows).tobytes())
            directory += bytes([b - 256, h >> 8])
            count += 1
        assert count == len(a["data"])
        put(255, DIRECTORY, directory)
    if variant:
        assert DENSE and a["planes"].shape == (2, 256)
        assert a["ink"].nbytes == 40
        img[0x3AEA00:0x3AEA28] = a["ink"].tobytes()
        for page, table in zip((0x5A00, 0x6300), a["planes"]):
            put(255, page, table.tobytes())
    put(255, 0x6800, a["book"].tobytes())
    put(255, 0x7F00, a["nums"].tobytes())
    put(255, 0x7E00, a["attrs"].tobytes())
    assert a["book"].shape == (14, 256)
    if DENSE:
        put(255, 0x7600, a["packed"].tobytes())
    scales = np.cos(
        np.array([4, 16, 24, 30] if DENSE else range(0, 36, 6)) * np.pi / 128
    )
    page = 0x7E - len(scales)
    groups = np.argmin(abs(np.cos(RAYS[:, None] * np.pi / 128) - scales), axis=1)
    put(
        255,
        page << 8,
        np.rint(scales[:, None] * np.arange(256)).clip(1, 255).astype("u1").tobytes(),
    )
    put(255, 0x6780, bytes((page + groups).astype("u1")))
    put(255, 0x67C0, bytes((RAYS + (2 if DENSE else 1)).astype("u1")))

    def assembly(name, addr):
        if layout:
            return layout.assembly(name, addr)
        target = link.work / name
        target.write_text(
            f"#define DENSE {int(DENSE)}\n#define FACETS {int(bool(variant))}\n"
            + (HERE / name).read_text()
        )
        return link.compile_code(target, addr)

    fetch = assembly("fetch.c", 0x4000)
    draw = assembly("draw.c", DRAW)
    f = link.work / "route.c"
    base = layout.base if layout else BASE
    f.write_text(
        layout.router(len(fetch))
        if hasattr(layout, "router")
        else router(len(fetch), layout)
    )
    code = link.compile_code(f, base)
    assert len(code) <= 0x5A00 - base and len(fetch) <= 192 and len(draw) <= 896, (
        len(code),
        len(fetch),
        len(draw),
    )
    put(255, base, code)
    put(255, FETCH, fetch)
    put(255, DRAW, draw)
    slot = v84_spare_tiles(img)
    assert a["atlas"].size == 18 * 16
    img[slot : slot + 18 * 16] = a["atlas"].tobytes()
    # Enter after the ordinary simulation tick and return to the mask and
    # sprite passes. The router tail-calls the stock renderer on a miss.
    site = 0x3AFA9C
    assert img[site : site + 11] == bytes.fromhex("1e e9 21 05 7e cd a7 3e b7 28 4d")
    img[site : site + 5] = bytes([30, 255, 33]) + link.word(base)
    img[site + 10] = 24
    img[334:336] = bytes(2)
    img[334:336] = (sum(img) & 65535).to_bytes(2, "big")
    assert img[:334] == raw[:334] and len(img) == 8388608
    (OUT / f"{stem}.gbc").write_bytes(img)
    print(
        n,
        count,
        len(places),
        len(code),
        len(fetch),
        len(draw),
        hashlib.sha256(img).hexdigest(),
    )


if __name__ == "__main__":
    for n in sys.argv[1:] or (20, 40, 80):
        build(n)
