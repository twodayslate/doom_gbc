"""Post-link surface library trials against the optimized v90 grid cartridge."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import sys
import build_columns90
from compile_relay import checksum, PAGE
import fast20
import load91
import walls91
import floors91
import fifo91

BASE = build_columns90.OUT / "w20.gbc"
PIN = "15c69922e640a9064cb31c4117ecb4223b78b9e4dcb773f379bd5a91bc46a7c4"
OUT = BASE.parent.parent / "surfaces"


def assembly(limit):
    assert 1 <= limit <= 8
    path = Path(fast20.__file__).with_suffix(".asm")
    _, key, source = path.read_text().partition("DEF Shade EQU")
    assert key
    source = key + source

    def change(old, new):
        nonlocal source
        assert source.count(old) == 1
        source = source.replace(old, new)

    change("Writer:\n    ld e,0", "Writer:\n    call Reset\n    ld e,0")
    change(
        "        inc b\n        ld a,[bc]\n        ld [de],a\n        res 1,d\n.advance{d:y}",
        "        inc b\n        ld a,[bc]\n        bit 7,a\n        call nz,Resolve\n        ld [de],a\n        res 1,d\n.advance{d:y}",
    )
    source += "\n" + Path(__file__).with_name("stream91.asm").read_text()
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(
            ["rgbasm", "-Werror", "-D", f"LIMIT={limit}", "-o", "x.o", "-"],
            input=source.encode(),
            cwd=p,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-n", "x.sym", "-o", "x.bin", "x.o"], cwd=p, check=True
        )
        labels = {
            name: int(pc, 16)
            for pc, name in re.findall(r"\w+:(\w+) (\S+)", (p / "x.sym").read_text())
        }
        return (p / "x.bin").read_bytes(), labels


def link_stream(d, t, limit):
    buf, symbols = assembly(limit)
    old, ref = fast20.assembly()
    assert ref["KernelEnd"] <= 0xD6B1

    def put(bank, addr, data, fill=255):
        start = (bank - 1) * PAGE + addr
        end = start + len(data)
        assert addr + len(data) <= 0x8000 and addr >= PAGE
        assert d[start:end] == bytes([fill]) * len(data), (bank, hex(addr))
        d[start:end] = data

    def part(bank, start, end):
        return buf[
            (bank - 1) * PAGE + symbols[start] : (bank - 1) * PAGE + symbols[end]
        ]

    pos = 118 * PAGE
    end = ref["WriterEnd"] - PAGE
    assert d[pos : pos + end] == old[2 * PAGE : 2 * PAGE + end]
    d[pos : pos + end] = b"\xff" * end
    assert symbols["WriterEnd"] <= symbols["Reset"]
    put(118, symbols["Writer"], part(2, "Writer", "WriterEnd"))
    put(118, symbols["Reset"], part(2, "Reset", "ResolverEnd"))
    put(118, 0x46C0, t.fallback)
    put(
        118,
        0x4700,
        bytes(i + j for i in (152, 192) for j in (0, 1, 2, 3, 20, 21, 22, 23)),
    )
    put(118, 0x47C0, t.dynamic)
    put(234, symbols["Submit"], part(3, "Submit", "SubmitEnd"), 0)
    put(116, symbols["Stage"], part(4, "Stage", "StageEnd"))
    put(116, 0x5400, t.masks)
    p = 233 * PAGE + 0x7B77
    assert d[p : p + 25] == bytes.fromhex(
        "1e ec 21 e6 73 cd a7 3e fa fe c2 b7 c2 19 7e 21 17 d2 36 ff 21 ef d5 36 00"
    )
    d[p : p + 3] = bytes([0xC3]) + symbols["Submit"].to_bytes(2, "little")


def link(rom, t, limit=0, *, original_trial=False):
    d = bytearray(load91.apply(rom, t.extras))
    if limit:
        link_stream(d, t, limit)
    table = t.stream if limit else t.resident
    data = (
        t.selectors + table
        if original_trial
        else walls91.preserve(rom, t.selectors, table)
    )
    assert len(data) == 0x2C00
    d[118 * PAGE + 0x1400 : 119 * PAGE] = data
    return checksum(d)


def main(args):
    if not __debug__:
        raise RuntimeError("Assertions required for checked linking")
    OUT.mkdir(parents=True, exist_ok=True)
    rom = BASE.read_bytes()
    assert sha256(rom).hexdigest() == PIN
    rom = fifo91.protect(rom)
    floors = floors91.apply(rom)
    t = walls91.compile_tiles(rom)
    for name in args or ["walls", "floors", "both", "stream2", "stream4", "stream8"]:
        if name.startswith("stream"):
            data = link(floors, t, int(name[6:]))
        else:
            assert name in ("walls", "floors", "both")
            data = (
                floors
                if name == "floors"
                else link(rom if name == "walls" else floors, t)
            )
        assert len(data) == 512 * PAGE
        (OUT / (name + ".gbc")).write_bytes(data)
        print(name, sha256(data).hexdigest())


if __name__ == "__main__":
    main(sys.argv[1:])
