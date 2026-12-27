"""Link the actor and tile writer trials against the v100 image."""

from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from bench101 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
import scan101


def assemble(name):
    with TemporaryDirectory() as tmp:
        src = Path(__file__).with_name(name + "101.asm").resolve()
        subprocess.run(["rgbasm", "-Werror", "-o", "a.o", src], check=True, cwd=tmp)
        subprocess.run(
            ["rgblink", "-n", "a.sym", "-o", "a.bin", "a.o"], check=True, cwd=tmp
        )
        lab = {}
        for line in Path(tmp, "a.sym").read_text().splitlines():
            if line.startswith("01:"):
                addr, label = line.split()
                lab[label] = int(addr[3:], 16)
        return Path(tmp, "a.bin").read_bytes(), lab


def height(rom):
    code, labels = assemble("height")
    base = 240 * PAGE
    out = bytearray(rom)
    for i in range(56, 256):
        addr = base + 0x401D + 2 * i
        assert int.from_bytes(rom[addr : addr + 2], "little") < 512
    for name, lo, limit in [("Height", 0x576B, 0x5900), ("Limits", 0x5900, 0x5922)]:
        end = labels[name + "End"]
        assert labels[name] == lo < end <= limit
        out[base + lo : base + end] = code[lo:end]
    return checksum(out)


def gun(rom):
    code, labels = assemble("gun")
    base = 240 * PAGE
    out = bytearray(rom)
    for name, lo, limit in [
        ("Choose", 0x6300, 0x6390),
        ("Counts", 0x6390, 0x63D3),
        ("Remember", 0x63EC, 0x6454),
        ("ClearRows", 0x6454, 0x648E),
        ("Clip", 0x4694, 0x469A),
        ("Count", 0x46C2, 0x46D4),
    ]:
        end = labels[name + "End"]
        assert labels[name] == lo < end <= limit
        out[base + lo : base + end] = code[lo:end]
    counts = labels["Counts"]
    assert counts + 48 == labels["CountsEnd"] and (counts & 255) + 48 <= 256
    for i in range(48):
        off = 0x55A1 + 3 * i
        addr = int.from_bytes(rom[off + 1 : off + 3], "little")
        assert rom[off] == 0 and PAGE <= addr < 2 * PAGE
        n = rom[255 * PAGE + addr]
        assert 1 <= n <= 20 and addr + 3 + n * 37 <= 2 * PAGE
        out[base + counts + i] = n
    return checksum(out)


def alert(rom):
    code, labels = assemble("alert")
    base = 246 * PAGE
    lo, end = labels["Flood"], labels["FloodEnd"]
    assert lo == 0x44FC < end <= 0x47F3
    assert (
        sha256(rom[base + 0x44B2 : base + 0x4803]).hexdigest()
        == "7cac10f41d70fa21b2cefb84114e87899334c135b9a832779bf9886bf021f570"
    )
    for bank in range(440, 449):
        graph = rom[bank * PAGE : (bank + 1) * PAGE]

        # Directory immediately precedes the packed (count,edge...) lists.
        def offset(i):
            return int.from_bytes(graph[i : i + 2], "little")

        first = offset(128)
        n = (first - 128) // 2
        assert n == rom[0x5A3D + 130 * (bank - 440) + 6]
        assert 1 <= n <= 255 and 128 + 2 * n == first
        for j in range(128, first, 2):
            addr = offset(j)
            count = graph[addr]
            assert first <= addr and count <= 16 and addr + 1 + count * 2 <= PAGE
            for k in range(addr + 1, addr + 1 + count * 2, 2):
                assert graph[k] < n and graph[k + 1] <= 1
    data = bytearray(rom)
    data[base + lo : base + end] = code[lo:end]
    return checksum(data)


DEADLINE = 72
EXTRA = 48
WINDOW = 2


def pacing(rom, deadline=DEADLINE, extra=EXTRA, window=WINDOW, cadence=1):
    """Avoid putting a finished image behind a weapon state transition."""
    assert 0 <= extra <= deadline <= 132 and 0 <= window <= 255 and cadence in (1, 2)
    data = bytearray(rom)
    base = 237 * PAGE
    assert data[base + 0x7261 : base + 0x7266] == bytes.fromhex("91 d6 02 30 07")
    # The actor list is invalid after one AI step when stationary.
    data[base + 0x7263] = cadence
    assert data[base + 0x7770 : base + 0x7779] == bytes.fromhex(
        "f0 44 fe 48 38 1a 18 23 00"
    )
    assert data[base + 0x777E : base + 0x7783] == bytes.fromhex("f0 44 fe 30 d8")
    data[base + 0x7773] = deadline
    data[base + 0x7781] = extra
    if window:
        # Redirect the early-scanline path to the v98 gap. Just before an
        # attack, present now instead of first running a potentially long tic.
        assert data[base + 0x7786 : base + 0x7790] == bytes.fromhex(
            "f0 44 d6 40 3e 00 17 b7 28 0b"
        )
        data[base + 0x7775] = 0x7786 - 0x7776
        data[base + 0x7786 : base + 0x7790] = (
            bytes.fromhex("fa a1 c1 3d fe")  # ld a,[G.delay] / dec a / cp window
            + bytes(
                [window, 0x38, 0x779B - 0x778E, 0, 0]
            )  # jr c,send / fall through to defer
        )
    return checksum(data)


def link(rom, *, actors=True, writer=True, hearing=True, timing=True):
    if not __debug__:
        raise RuntimeError("Enable assertions for linking")
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    if actors:
        import picture101

        rom = gun(picture101.patch(height(scan101.patch(rom))))
    if writer:
        import writer101

        rom = writer101.patch(rom)
    if hearing:
        rom = alert(rom)
    if timing:
        rom = pacing(rom)
    return rom


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for tag in VARIANTS:
        rom = link(
            BEFORE.read_bytes(),
            actors=tag in ("actors", "both"),
            writer=tag in ("writer", "both"),
            hearing=tag in ("hearing", "both"),
            timing=tag in ("timing", "both"),
        )
        (OUT / f"{tag}.gbc").write_bytes(rom)
        print(tag, sha256(rom).hexdigest())
