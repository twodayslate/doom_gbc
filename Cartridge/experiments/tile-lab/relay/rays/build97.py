"""Assemble separate ray projection and sector traversal trials on v96."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import build_grid90
from bench97 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum


def assembly():
    grid = Path(build_grid90.__file__).with_name("grid90.asm").read_text()
    prefix, marker, _ = grid.partition("    ; Distances are sampled")
    assert marker
    # Redirect the four camera stores into the resident instruction operands.
    for slot, operand in [
        ("PhasePage", "Phase"),
        ("FanBase", "Base"),
        ("FanPage", "Page"),
        ("FanBank", "BankNo"),
    ]:
        assert prefix.count(f"[{slot}]") == 1
        prefix = prefix.replace(f"[{slot}]", f"[{operand}+1]")
    source = (
        prefix
        + Path(__file__).with_name("camera97.asm").read_text()
        + Path(__file__).with_name("rays97.asm").read_text()
    )
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(
            ["rgbasm", "-Werror", "-D", "MATERIAL=21627", "-o", "a.o", "-"],
            input=source.encode(),
            cwd=p,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-o", "a.bin", "-n", "a.sym", "a.o"], cwd=p, check=True
        )
        labels = {
            name: int(pc, 16)
            for pc, name in re.findall(r"\w+:(\w+) (\S+)", (p / "a.sym").read_text())
        }
        return (p / "a.bin").read_bytes(), labels


def link(rom, *, kernel=True, traverse=True, turns=True):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    code, lab = assembly()
    out = bytearray(rom)
    if kernel:
        start = 19 * PAGE
        assert lab["GridHit"] == 0x4100 and lab["Select"] == 0x4200
        assert lab["Kernel"] == 0xD600 and lab["ReadCell"] == 0xD609
        assert lab["KernelEnd"] <= 0xD6D4
        assert code[0x405A] == lab["KernelEnd"] - lab["Kernel"]
        assert rom[0x37ED:0x37F4] == bytes.fromhex("ea0fcdea0020c9")
        for a, b in [
            (0x4000, 0x405A),
            (0x405B, 0x4100),
            (0x419B, 0x41A6),
            (0x4309, 0x4318),
        ]:
            assert rom[start + a : start + b] == code[a:b], hex(a)
        out[start + PAGE : start + 0x4400] = code[PAGE:0x4400]
        start = 114 * PAGE
        assert rom[start + 0x4117 : start + 0x411D] == bytes.fromhex("cd00d6c34e41")
        # The kernel now jumps directly to Save instead of returning to this JP.
        out[start + 0x4117 : start + 0x411A] = b"\xc3" + lab["Kernel"].to_bytes(
            2, "little"
        )

        # Move the last sky strip to free a page for the direction lookup.
        # FinishWall ends before $4d80. Sky only uses the first 28 rows.
        def sky(buf, i):
            p = start + buf[start + 0x4E00 + i] + 256 * buf[start + 0x4F00 + i]
            return buf[p : p + 28]

        out[start + 0x4D80 : start + 0x4D9C] = rom[start + 0x5300 : start + 0x531C]
        for i in range(256):
            if rom[start + 0x4F00 + i] == 0x53:
                assert rom[start + 0x4E00 + i] == 0
                out[start + 0x4E00 + i] = 0x80
                out[start + 0x4F00 + i] = 0x4D
            # SRAM2:$a300 maps yaw to the two side bits, including axes.
            out[start + 0x5300 + i] = int(64 < i < 192) | (2 if i >= 129 else 0)
        assert all(sky(rom, i) == sky(out, i) for i in range(256))
        # Use the old ROM throughout, since the packed table overlaps its input.
        for i in range(20):
            a = start + 0x5580 + 4 * i
            p = start + 0x5580 + 2 * i
            out[a : a + 4] = rom[p : p + 2] + bytes(
                [rom[start + 0x55C0 + i], rom[start + 0x55E0 + i]]
            )
        a, b = lab["Bearing"], lab["BearingEnd"]
        out[start + a : start + b] = code[PAGE + a : PAGE + b]
    if traverse:
        a, b = lab["Distance"], lab["DistanceEnd"]
        assert a == 0x419F and b <= 0x41EC
        start = 114 * PAGE
        out[start + a : start + b] = code[PAGE + a : PAGE + b]
    if turns:
        start = 114 * PAGE
        for label in ("Lookup", "Save"):
            a, b = lab[label], lab[label + "End"]
            out[start + a : start + b] = code[PAGE + a : PAGE + b]
    return checksum(out)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    base = BEFORE.read_bytes()
    for tag in VARIANTS:
        rom = link(
            base,
            kernel=tag in ("kernel", "both"),
            traverse=tag in ("traverse", "both"),
            turns=tag in ("turns", "both"),
        )
        (OUT / (tag + ".gbc")).write_bytes(rom)
        print(tag, sha256(rom).hexdigest())
