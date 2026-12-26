"""Link the multi-height experiments against the pinned two-cache cartridge."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import fast20
from check92 import DEFAULT as BASE
from compile_relay import PAGE, checksum
from test_episode_consistency import Mission, Wad
from measure90 import WAD

OUT = BASE.parent.parent / "posts"
PIN = "188d1a876c746e0e118dedc46b100a8772e8d29d45016225cfebd10552c02654"


def assemble(prefix, cull):
    src = Path(__file__).with_name("posts93.asm").resolve()
    # Reuse the verified column selector and edge/lighting helpers.
    base = Path(fast20.__file__).with_suffix(".asm").read_text()
    head = base[base.index("DEF Shade EQU") : base.index("\n.row\n") + 6]
    tail = base[base.index("\n.mirror\n") : base.index("WriterEnd:")]
    text = (
        src.read_text()
        + "\n"
        + src.with_name("pack93.asm").read_text()
        + "\n"
        + head
        + src.with_name("strip93.asm").read_text()
        + tail
        + "WriterEnd:\n    ASSERT @ <= $4600\n"
    )
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(
            [
                "rgbasm",
                "-Werror",
                "-D",
                f"PREFIX={int(prefix)}",
                "-D",
                f"CULL={int(cull)}",
                "-o",
                "a.o",
                "-",
            ],
            input=text.encode(),
            cwd=p,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-n", "a.sym", "-o", "a.bin", "a.o"], cwd=p, check=True
        )
        symbols = {
            name: (int(bk, 16), int(pc, 16))
            for bk, pc, name in re.findall(
                r"(\w+):(\w+) (\S+)", (p / "a.sym").read_text()
            )
        }
        return (p / "a.bin").read_bytes(), symbols


def weave(data):
    """Lay out consecutive height pairs as 128 pairs of depth samples."""
    assert len(data) % 256 == 0
    return bytes(
        data[page + 128 * side + z]
        for page in range(0, len(data), 256)
        for z in range(128)
        for side in (0, 1)
    )


def link(rom, *, projection=True, spans=True, writer=True, prefix=True, cull=True):
    assert sha256(rom).hexdigest() == PIN and len(rom) == 512 * PAGE
    assert not prefix or spans
    buf, sym = assemble(prefix, cull)
    data = bytearray(rom)
    patched = []
    start = 114 * PAGE

    def put(pc, blob, expect=None, *, bank=115):
        p = pc + (bank - 1) * PAGE
        q = p + len(blob)
        assert 0x4000 <= pc and pc + len(blob) <= 0x8000
        assert all(q <= lo or p >= hi for lo, hi in patched), (bank, hex(pc))
        patched.append((p, q))
        if expect:
            assert rom[p:q] == bytes.fromhex(expect), (bank, hex(pc))
        data[p:q] = blob

    def section(name, bank=115):
        source, lo = sym[name]
        source2, hi = sym[name + "End"]
        assert source == source2 and hi > lo
        off = (source - 1) * PAGE
        put(lo, buf[off + lo : off + hi], bank=bank)

    if projection:
        # Only the first-level grid caster uses bank 115. The omitted
        # maps' material tables in this bank provide 128 bytes at $5880.
        put(0x5880, rom[start + 0x69E1 : start + 0x6A61])
        put(0x44D3, b"\x80\x58", "e1 69")
        if not spans:
            put(0x4690, b"\x80\x58", "e1 69")
        put(0x6A00, weave(rom[start + 0x6A61 : start + 0x7E61]))
        section("Height")
        section("Trim")
    if spans:
        assert projection
        section("NearPlane")
        put(0x5A00, weave(rom[start + 0x5A00 : start + 0x5F00]))
        for name in ("Support", "Change", "Down", "Visible"):
            section(name)
        # The remaining rising-face call only handles shoreline codes.
        put(0x4260, bytes.fromhex("cd 15 47"), "cd 47 56")
        level = Mission(rom, Wad(WAD), 1)
        assert len(level.native) == 85
        # The first two ramps occupy 22 rows each. Bit 7 denotes a
        # solid ink. Only heights can change on this map, never floor type.
        inks = {1: 22, 6: 0x8A, 3: 0x8C, 0: 0x8C, 2: 0x8D}
        put(0x5980, bytes(inks.get(s[5], 0) for s in level.native))
        section("DeckBand")
        put(0x428D, sym["NearPlane"][1].to_bytes(2, "little"), "ea 46")
    if prefix:
        # Both ends of the per-column flag use a row index instead of a boolean.
        section("FirstMark")
        section("Pack", 116)
    if writer:
        assert sym["Writer.done"] == (2, 0x4430)
        section("Writer", 118)
        # All 134 indices come from bank 116's packed join table.
        pairs = rom[117 * PAGE + 0x4600 : 117 * PAGE + 0x470C]
        assert (
            max(rom[115 * PAGE + 0x6000 : 115 * PAGE + 0x7000]) == len(pairs) // 2 - 1
        )
        put(
            0x4600,
            pairs[::2].ljust(256, b"\xff") + pairs[1::2].ljust(256, b"\xff"),
            bank=118,
        )
    return checksum(data)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions for checked linking")
    OUT.mkdir(exist_ok=True, parents=True)
    rom = BASE.read_bytes()
    for name, args in [
        ("projection", dict(spans=False, writer=False, prefix=False)),
        ("crossings", dict(writer=False, prefix=False)),
        ("prefix", dict(writer=False)),
        ("writer", dict(prefix=False)),
        ("unpruned", dict(cull=False)),
        ("both", {}),
    ]:
        trial = link(rom, **args)
        (OUT / (name + ".gbc")).write_bytes(trial)
        print(name, len(trial), sha256(trial).hexdigest())


if __name__ == "__main__":
    main()
