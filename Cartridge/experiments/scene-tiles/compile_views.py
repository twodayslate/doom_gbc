"""Link a native diagnostic copy of a byte-identified v84 build. The only
edits are a branch, free space, reserved tile slots and the global checksum."""

import hashlib
import json
import struct
import sys

from scene import ROOT, D, X, load, raw, sym

sys.path.insert(0, str(ROOT / "experiments/optimization-lab/round3"))
from native_variant import BIN, ihex, run

work = D / "native"
work.mkdir(exist_ok=True)


# In these banks the compiled payload ends before the start of the archive.
# Leave an extra 128 bytes untouched after the last occupied byte.
def free_banks():
    for bank in range(256, 512):
        p = bank << 14
        used = len(raw[p : p + 16384].rstrip(b"\xff"))
        lo = 0x4000 + ((used + 255) & ~127) if used else 0x4000
        if 0x7C00 - lo > 3400:
            yield bank, lo, 0x7C00 - lo


def compile_code(src, addr):
    obj = work / (src.stem + ".o")
    run([BIN / "lcc", "-c", "-o", obj, src], obj.with_suffix(".log"))
    lk = obj.with_suffix(".lk")
    lk.write_text(
        "\n".join(
            [
                "-mj",
                "-i " + str(obj.with_suffix(".ihx")),
                "-b _CODE_255 = " + hex(addr),
                str(obj),
                "-e",
            ]
        )
        + "\n"
    )
    run([BIN / "sdldgb", "-nf", lk], obj.with_suffix(".link.log"))
    code = ihex(obj.with_suffix(".ihx"))
    assert min(code) == addr and addr <= max(code) < addr + 16384
    return bytes(code[i] for i in range(addr, max(code) + 1))


def word(n):
    return struct.pack("<H", n)


def archive(frames, base):
    data = bytearray(len(frames) * 2)
    # A view is twenty links. Identical views, shape runs and depth records
    # share space independently, even across dissimilar floor/door profiles.
    cache = [{}, {}, {}]
    symbols = {}

    def intern(kind, key):
        d = cache[kind]
        if key not in d:
            d[key] = word(base + len(data))
            data.extend(key)
        return d[key]

    pc = {}
    for i, frame in enumerate(frames):
        links = []
        for c in frame:
            if c not in pc:
                codes = bytes(symbols.setdefault(z, len(symbols)) for z in zip(c[:14], c[14:28]))
                pc[c] = intern(1, intern(0, codes) + c[28:])
            links.append(pc[c])
        data[2 * i : 2 * i + 2] = intern(2, b"".join(links))
    tables = b"".join(bytes(z[k] for z in symbols).ljust(256, b"\xff") for k in (0, 1))
    return data, tables, list(map(len, cache)) + [len(symbols)]


def distribute(views):
    # Split panoramas into contiguous ranges and use the largest holes first.
    free = sorted(free_banks(), key=lambda b: -b[2])
    out = []
    for name in views:
        frames = views[name]
        start = 0
        while start < len(frames):
            if not free:
                raise ValueError(("out of banks", name, start))
            cost = len(archive(frames[start:], 0)[0])
            ok = [b for b in free if b[2] >= cost]
            slot = ok[-1] if ok else free[0]
            free.remove(slot)
            bank, base, cap = slot
            low = start
            high = len(frames) + 1
            while low + 1 < high:
                mid = (low + high) // 2
                if len(archive(frames[start:mid], 0)[0]) <= cap:
                    low = mid
                else:
                    high = mid
            assert low > start
            data, table, counts = archive(frames[start:low], base)
            out.append((name, start, low, bank, base, bytes(data), table, counts))
            start = low
    return out


ROUTER = 0x5800
STUB = 0x7F80


def code_for(groups, keys, ref, stub, overlay=None):
    lines = ["#pragma bank 255", "void probe(void) __naked {", "__asm"]

    def emit(t):
        lines.extend(t.strip().splitlines())

    def check(addr, value, fail="01990$"):
        emit(f"ld a,(#{hex(addr)})\ncp #{value}\njp nz,{fail}")

    for addr, val in ((0xC196, 0), (0xC2FE, 0), (0xC2FF, 5), (0xC1B1, 255), (0xCDC8, 255)):
        check(addr, val)

    for i, (name, k) in enumerate(keys.items()):
        fail = f"{1200 + i:05d}$"
        for j, v in enumerate(word(k[0])):
            check(0xC182 + j, v, fail)
        if name == "walk":
            check(0xC197, 192, fail)
            emit(
                "ld a,(#0xc184)\nsub #128\nld c,a\nld a,(#0xc185)\nsbc #5\njp nz,"
                + fail
                + "\nld a,c\ncp #240\njp nc,"
                + fail
            )
        else:
            for j, v in enumerate(word(k[1])):
                check(0xC184 + j, v, fail)
        for addr, v in zip((0xC1AF, 0xC2D9, 0xC186, 0xC187, 0xC188, 0xC189), k[2:]):
            check(addr, v)
        emit("ld a,c" if name == "walk" else "ld a,(#0xc197)")
        for j, (area, first, last, b, base, *_) in enumerate(groups):
            if area != name:
                continue
            nxt = f"{1300 + j:05d}$"
            if last < 256:
                emit(f"cp #{last}\njr nc,{nxt}")
            if first:
                emit(f"sub #{first}")
            emit(
                f"ld l,a\nld h,#0\nadd hl,hl\nld de,#{base}\nadd hl,de\nld b,#{b - 256}\njp 01980$\n{nxt}:"
            )
        emit("jp 01990$\n" + fail + ":")
    emit("jp 01990$\n01980$:\npush hl\npush bc\nld hl,#0xc500\nld bc,#6")
    for j in range(0, len(ref), 2):
        emit(
            f"ld a,(hl+)\ncp #{ref[j]}\njp nz,01989$\nld a,(hl+)\ncp #{ref[j + 1]}\njp nz,01989$\nadd hl,bc"
        )
    # Cold pages need the same projection tables as the live renderer.
    emit(f"""ld a,(#0xd525)
        cp #128
        jr nz,01983$
        ld e,#{sym["_prepare_view"] >> 16}
        ld hl,#{sym["_prepare_view"] & 65535}
        call {hex(sym["___sdcc_bcall_ehl"])}
01983$:
        ld hl,#{STUB}
        ld de,#0xd600
        ld b,#{len(stub)}
01984$:
        ld a,(hl+)
        ld (de),a
        inc de
        dec b
        jr nz,01984$
        pop bc
        pop hl
        {overlay.assembly() if overlay else "jp 0xd600"}
01989$:
        pop bc
        pop hl
01990$:
        ld e,#{sym["_render_source_bsp"] >> 16}
        ld hl,#{sym["_render_source_bsp"] & 65535}
        jp {hex(sym["___sdcc_bcall_ehl"])}
__endasm;
}}""")
    return "\n".join(lines) + "\n"


def build(tag, views, paint=None, floor=None):
    import overlay

    keys = {name: load(name)[0] for name in views}
    ref = load("entry")[1]
    assert all(load(name)[1] == ref for name in views)
    groups = distribute(views)
    img = bytearray(raw)
    decoder = compile_code(X / "column.c", 0x7C00)
    stub = compile_code(X / "window.c", 0x4000)
    assert len(stub) < 128 and len(decoder) < 512 and stub[2:4] != b"\xe5\xc5"
    src = work / (tag + ".c")
    src.write_text(code_for(groups, keys, ref, stub, overlay if floor else None))
    code = compile_code(src, ROUTER)
    assert ROUTER + len(code) <= STUB

    def put(b, addr, data):
        assert 0x4000 <= addr and addr + len(data) <= 0x8000
        p = b * 16384 + addr - 16384
        assert img[p : p + len(data)] == b"\xff" * len(data)
        img[p : p + len(data)] = data

    put(255, ROUTER, code)
    put(255, STUB, stub)
    if floor:
        assert ROUTER + len(code) <= overlay.START, (len(code), overlay.START - ROUTER)
        assert overlay.START + len(floor) <= STUB
        put(255, overlay.START, floor)
    info = []
    for name, first, last, bank, base, data, tables, counts in groups:
        put(bank, base, data)
        put(bank, 0x7C00, decoder)
        put(bank, 0x7E00, tables)
        info.append(
            dict(
                name=name,
                first=first,
                last=last - 1,
                bank=bank,
                base=base,
                bytes=len(data),
                patterns=counts,
            )
        )
    # Replace the native render call. A hit returns zero and rejoins just
    # before masked faces, preserving the entire live object compositor.
    seq = bytes.fromhex(
        "1e e9 21 05 7e cd a7 3e b7 28 4d 21 bc d1 36 01 fa fe c2 b7 28 0a 1e ec 21 b9 75 cd a7 3e 18 03 cd 36 71 fa fe c2"
    )
    assert raw.count(seq) == 1
    site = raw.index(seq)
    assert site == 0x3AFA9C
    img[site : site + 5] = bytes([30, 255, 33]) + word(ROUTER)
    img[site + 10] = 24
    if paint:
        paint(img)
    img[334:336] = bytes(2)
    img[334:336] = (sum(img) & 65535).to_bytes(2, "big")
    assert len(img) == len(raw) == 8388608 and img[0x100:0x14E] == raw[0x100:0x14E]
    assert (-sum(img[0x134:0x14D]) - 25) & 255 == img[0x14D]
    assert (sum(img[:334]) + sum(img[336:])) & 65535 == int.from_bytes(img[334:336], "big")
    out = D / (tag + ".gbc")
    out.write_bytes(img)
    report = dict(
        sha=hashlib.sha256(img).hexdigest(),
        used=len(code)
        + len(stub)
        + len(floor or b"")
        + sum(v["bytes"] + len(decoder) + 512 for v in info),
        groups=info,
        views=sum(map(len, views.values())),
        router=len(code),
        decoder=len(decoder),
        stub=len(stub),
    )
    (D / (tag + ".layout.json")).write_text(json.dumps(report, indent=2))
    print(
        tag,
        report["views"],
        report["used"],
        len(groups),
        "banks",
        len(code),
        len(decoder),
        flush=True,
    )
    return out


if __name__ == "__main__":
    names = sys.argv[1:] or [
        "entry",
        "computer",
        "walk",
        "zigzag",
        "stairs",
        "door",
        "pool",
        "east",
    ]
    build("direct", {k: load(k)[2] for k in names})
