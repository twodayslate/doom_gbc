"""Link the wall cache and adjacent plane experiments against v99."""

from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from bench100 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum


def assemble():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = Path(__file__).with_name("walls100.asm").resolve()
        subprocess.run(["rgbasm", "-Werror", "-o", "g.o", source], cwd=tmp, check=True)
        subprocess.run(
            ["rgblink", "-n", "g.sym", "-o", "g.bin", "g.o"], cwd=tmp, check=True
        )
        lab = {}
        for line in (root / "g.sym").read_text().splitlines():
            if line.startswith("01:"):
                addr, label = line.split()
                lab[label] = int(addr[3:], 16)
        return (root / "g.bin").read_bytes(), lab


def apply_cache(rom):
    code, lab = assemble()
    data = bytearray(rom)
    bank = 114 * PAGE
    ranges = {
        "Seeds": (0x4955, 0x49A0),
        "Phase": (0x42FC, 0x43E7),
    }
    assert {k[:-3] for k in lab if k.endswith("End")} == set(ranges)
    for name, (lo, limit) in ranges.items():
        hi = lab[name + "End"]
        assert lab[name] == lo < hi <= limit
        data[bank + lo : bank + hi] = code[lo:hi]
    # Projection sky flags, door scales and the live depth and
    # material pages must stay intact. The phase LUT uses 8 inks.
    for lo, hi in (
        (0x4900, 0x4955),
        (0x49A0, 0x4D00),
        (0x5400, 0x5525),
        (0x5700, 0x8000),
    ):
        assert data[bank + lo : bank + hi] == rom[bank + lo : bank + hi]
    for ink in set(rom[bank + 0x5400 : bank + 0x5480]) | {0x34, 0x35}:
        swapped = (ink >> 4) + ((ink & 15) << 4)
        index = 0x4915 + swapped
        assert lab["Seeds"] <= index < lab["SeedsEnd"]
        assert data[bank + index] == 27 * swapped % 64
    assert all(not rom[bank + 0x5580 + 4 * i] & 1 for i in range(20))
    return checksum(data)


def link(rom, *, cache=True, planes=True):
    if not __debug__:
        raise RuntimeError("Enable assertions for verification")
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    if cache:
        rom = apply_cache(rom)
    if planes:
        import planes100

        rom = planes100.patch(rom)
    return rom


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    base = BEFORE.read_bytes()
    for tag in VARIANTS:
        rom = link(base, cache=tag != "planes", planes=tag != "cache")
        (OUT / f"{tag}.gbc").write_bytes(rom)
        print(tag, sha256(rom).hexdigest())
