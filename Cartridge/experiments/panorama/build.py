"""Native performance experiments. Only patch lab copies of the specific v84 build.
The dense variants also repurpose detailed-view data banks."""

import json
import hashlib
import angle80
import paint
import slide
import fine_grid
import light
import numpy as np
from geometry import AREA, HERE, OUT, X0, XCOUNT, Y0, YCOUNT, trace
import compile_views as link
from scene import raw, sym

link.work = OUT / "native"
link.work.mkdir(exist_ok=True)
ROUTER = 0x5800
DIRECTORY = 0x5C00
EXTRA = DIRECTORY - 400
STUB = 0x5A00


def router(angles, dense, stub):
    def check(addr, expected):
        return f"ld a,(#{addr})\ncp #{expected}\njp nz,01899$"

    # Divide by 16 after subtracting the room rectangle origin.
    def cell(addr, n, limit):
        return f"""ld a,(#{addr})
            sub #{n & 255}
            ld l,a
            ld a,(#{addr + 1})
            sbc #{n >> 8}
            cp #4
            jp nc,01899$
            ld h,a
            ld b,h
            ld c,l
            add hl,hl
            add hl,hl
            add hl,hl
            add hl,hl
            ld a,h
            cp #{limit}
            jp nc,01899$"""

    def call(fn, instruction):
        return f"ld e,#{sym[fn] >> 16}\nld hl,#{sym[fn] & 65535}\n{instruction} {hex(sym['___sdcc_bcall_ehl'])}"

    sub = (
        f"""ld a,e
        cp #22
        jr nz,01882$
        ld h,b
        ld l,c
        srl h
        rr l
        res 0,l
        ld de,#{EXTRA}
        add hl,de
        jr 01883$
01882$:
"""
        if dense
        else ""
    )
    return f"""#pragma bank 255
void room(void) __naked {{
__asm
        {check(0xC196, 0)}
        {check(0xC2FE, 0)}
        {check(0xC2FF, 5)}
        {check(0xC1B1, 255)}
        {check(0xCDC8, 255)}
        ld a,(#0xc1af)
        sub #37
        cp #4
        jp nc,01899$
        {cell(0xC182, X0, XCOUNT)}
        ld e,a
        {cell(0xC184, Y0, YCOUNT)}
        {sub}
        ; One table entry per 16x16 cell. Row stride is 80 bytes.
        ld l,h
        ld h,#0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld b,h
        ld c,l
        add hl,hl
        add hl,hl
        add hl,bc
        ld d,#0
        add hl,de
        add hl,de
        ld de,#{DIRECTORY}
        add hl,de
01883$:
        ld a,(hl+)
        or a
        jp z,01899$
        ld b,a
        ld a,(hl)
        rrca
        ld d,a
        and #127
        add #64
        ld h,a
        ld a,d
        and #128
        ld l,a
        ; Center a 20-column window on the rounded yaw and wrap the ring.
        ld a,(#0xc197)
        add #{4 if angles == 32 else 2}
        rrca
        and #{124 if angles == 32 else 126}
        sub #20
        and #127
        or l
        ld l,a
        push hl
        push bc
        ld a,(#0xd525)
        cp #128
        jr nz,01884$
        {call("_prepare_view", "call")}
01884$:
        ld hl,#{STUB}
        ld de,#0xd600
        ld b,#{len(stub)}
01885$:
        ld a,(hl+)
        ld (de),a
        inc de
        dec b
        jr nz,01885$
        pop bc
        pop hl
        call 0xd600
        jp 0x7c00
01899$:
        {call("_render_source_bsp", "jp")}
__endasm;
}}
"""


def build(tag, angles, dense, ring=None, scroll=False, full=False, detail=False, art=None):
    if ring is None:
        ring = np.load(OUT / "ring.npz")
    img = bytearray(raw)

    def put(bank, addr, data):
        p = bank * 16384 + addr - 16384
        assert addr >= 0x4000 and addr + len(data) <= 0x8000
        assert img[p : p + len(data)] == bytes([255]) * len(data), (bank, hex(addr), len(data))
        img[p : p + len(data)] = data

    fetch = link.compile_code(HERE / "fetch.c", 0x4000)
    draw = link.compile_code(HERE / "draw.c", 0x7C00)
    compact = angles == 80
    if compact:
        assert full and scroll and not detail
        fetch = link.compile_code(HERE / "pair_fetch.c", 0x4000)
        draw = slide.code("draw", compact=True)
        assert len(fetch) <= 128
        put(255, 0x5B00, ring["ranges"].tobytes())
        slide.patch(img)
    elif scroll:
        fetch, draw = slide.code("fetch"), slide.code("draw")
        slide.patch(img)
    src = link.work / (tag + ".c")
    route = router(angles, dense, fetch)
    if scroll:
        route = slide.pan(route)
    if full:
        route = fine_grid.code(route)
    if compact:
        route = angle80.start(route)
        if art:
            route = route.replace("jp 0x7c00", "call 0x7c00\n        jp 0x5920")
    if detail:
        route = route.replace("jp 0x7c00", "call 0x7c00\n        jp 0x5a70")
    src.write_text(route)
    code = link.compile_code(src, ROUTER)
    assert len(code) <= STUB - ROUTER and len(fetch) <= EXTRA - STUB and len(draw) <= 512
    put(255, ROUTER, code)
    put(255, STUB, fetch)
    put(255, 0x7C00, draw)
    put(255, 0x7E00, ring["table"].tobytes())
    put(255, 0x6C00, ring["patterns"].tobytes())
    avail = [(b, p) for b, lo, _ in link.free_banks() for p in range(lo, 0x8000, 128)]
    if full:
        assert not dense
        fine_grid.lock(img)
        avail = fine_grid.locations()
    directory = bytearray(4000)
    allocated = {}
    maps = {}

    def allocate(row):
        key = bytes(row)
        if key not in allocated:
            b, p = avail[len(allocated)]
            put(b, p, key)
            allocated[key] = bytes([b - 256, (p - 16384) // 128])
        return allocated[key]

    for i, row in zip(ring["ids"], ring["raw"]):
        if dense and i % 40 == 22:
            continue
        if full:
            for j in range(4):
                maps[int(i) * 4 + j] = row[j * 128 : j * 128 + 128]
        else:
            maps[int(i)] = row
        directory[int(i) * 2 : int(i) * 2 + 2] = allocate(row)
    if dense:
        ext = bytearray(400)
        poses = [(1856, Y0 + 4 * i + 2, int(AREA[i // 4, 22])) for i in range(200)]
        a, z, *_ = trace(poses)
        codes = paint.match(ring["profiles"], a)
        for i, row in enumerate(paint.streams(codes, z)):
            ext[i * 2 : i * 2 + 2] = allocate(row)
            maps[2000 + i] = row
        put(255, EXTRA, ext)
    put(255, DIRECTORY, directory)
    seq = bytes.fromhex(
        "1e e9 21 05 7e cd a7 3e b7 28 4d 21 bc d1 36 01 fa fe c2 b7 28 0a 1e ec 21 b9 75 cd a7 3e 18 03 cd 36 71 fa fe c2"
    )
    assert raw.count(seq) == 1
    site = raw.index(seq)
    assert site == 0x3AFA9C
    img[site : site + 5] = bytes([30, 255, 33]) + link.word(ROUTER)
    img[site + 10] = 24
    paint.install(img)
    extra = 0
    if art:
        assert compact and not detail
        assert len(code) <= 0x120
        art.install(img)
        extra = art.overlay(put)
    if detail:
        assert full and len(code) <= 0x180
        light.shapes(img, trim=tag == "trim")
        extra = light.add(put, img)
    img[334:336] = bytes(2)
    img[334:336] = (sum(img) & 65535).to_bytes(2, "big")
    assert len(img) == len(raw) and img[0x100:0x14E] == raw[0x100:0x14E]
    assert (sum(img[:334]) + sum(img[336:])) & 65535 == int.from_bytes(img[334:336], "big")
    (OUT / (tag + ".gbc")).write_bytes(img)
    np.savez(
        OUT / (tag + ".npz"),
        ids=list(maps),
        data=list(maps.values()),
        patterns=ring["patterns"],
        table=ring["table"],
        **({"ranges": ring["ranges"]} if compact else {}),
    )
    fixed = 50 if scroll else 0
    info = dict(
        full=full,
        detail=detail,
        tag=tag,
        sha256=hashlib.sha256(img).hexdigest(),
        angles=256 if scroll else angles,
        dense=dense,
        cells=len(maps),
        rings=len(allocated) * (4 if full else 1),
        capacity=len(avail) * (4 if full else 1),
        code=len(code) + len(draw) + len(fetch),
        used=len(code)
        + len(draw)
        + len(fetch)
        + 4000
        + 400 * dense
        + 4096
        + 512
        + 128 * len(allocated) * (4 if full else 1)
        + 256 * compact
        + fixed
        + extra,
    )
    (OUT / (tag + ".json")).write_text(json.dumps(info, indent=2))
    print(info, flush=True)


if __name__ == "__main__":
    for tag, angles, dense in [("p32", 32, False), ("p64", 64, False), ("fine", 64, True)]:
        build(tag, angles, dense)
    build("slide", 64, True, scroll=True)
