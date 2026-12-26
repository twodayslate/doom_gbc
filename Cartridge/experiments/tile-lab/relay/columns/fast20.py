"""Link and verify the 20-column projection and direct tile writer trial."""

from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import build_grid90 as grid
from compile_relay import checksum


def assembly():
    # Reuse the route, camera, panorama selection and RAM prefix verbatim.
    # Linking them together resolves the self-modified operand addresses.
    src = Path(grid.__file__).with_name("grid90.asm").read_text()
    prefix, split, _ = src.partition("\nFetch:\n")
    assert split
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        source = prefix + "\n" + Path(__file__).with_suffix(".asm").read_text()
        subprocess.run(
            ["rgbasm", "-Werror", "-D", "MATERIAL=21627", "-o", "direct.o", "-"],
            cwd=p,
            input=source.encode(),
            check=True,
        )
        subprocess.run(
            ["rgblink", "-n", "direct.sym", "-o", "direct.bin", "direct.o"],
            cwd=p,
            check=True,
        )
        labels = {
            name: int(pc, 16)
            for pc, name in re.findall(
                r"\w+:(\w+) (\S+)", (p / "direct.sym").read_text()
            )
        }
        return (p / "direct.bin").read_bytes(), labels


def optimize(rom: bytes, *, projection=True, writer=True) -> bytes:
    """Both switches default on. Disable one to isolate the other in timings."""
    if not __debug__:
        raise RuntimeError("Enable assertions when linking")
    out = bytearray(rom)
    code, lab = assembly()
    page = grid.PAGE
    if projection:
        old, ref = grid.assembly()
        assert rom[0x37ED:0x37F4] == bytes.fromhex("ea0fcdea0020c9")
        assert lab["KernelEnd"] == ref["KernelEnd"]
        assert code[page : page + 0x100] == old[page : page + 0x100]
        assert code[0x4200:0x4318] == old[0x4200:0x4318]
        start = 20 * page
        assert rom[start : start + 0x400] == old[page : page + 0x400]
        out[start : start + 0x400] = code[page : page + 0x400]
    if writer:
        old, ref = grid.local_writer()
        assert lab["Writer"] == ref["Writer"] == page
        start = 118 * page
        for a, b in (("Writer", "WriterEnd"), ("Deck", "DeckEnd")):
            lo, hi = lab[a] - page, lab[b] - page
            oldhi = ref.get(b, lab[a]) - page
            assert lo <= oldhi <= hi <= page
            assert rom[start + lo : start + oldhi] == old[lo:oldhi]
            assert rom[start + oldhi : start + hi] == b"\xff" * (hi - oldhi)
            out[start + lo : start + hi] = code[2 * page + lo : 2 * page + hi]
    assert len(out) == len(rom) == 8 * 1024**2
    return checksum(out)


def verify(before: bytes, after: bytes, *, raster_bank=232):
    """Compare live rays to the independent model and post-write planes to grid."""
    import numpy as np
    from check_grid90 import exercise
    from check_local90 import capture
    from compare_single import shift
    from measure90 import shots

    if not __debug__:
        raise RuntimeError("Enable assertions for verification")
    checks = exercise(after, raster_bank=raster_bank)
    assert checksum(bytearray(after)) == after
    old = grid.local_writer()[1]["Writer.done"]
    new = assembly()[1]["Writer.done"]
    fixed = [s for s in shots()[0] if s.background]
    draws = plane_bytes = 0
    for cases in (fixed, list(shift(fixed))):
        reference = capture(before, (118, old), cases)
        actual = capture(after, (118, new), cases)
        np.testing.assert_array_equal(reference, actual)
        draws += len(actual)
        plane_bytes += actual.size
    return dict(
        **checks, writer_draws=draws, plane_bytes=plane_bytes, differing_bytes=0
    )


if __name__ == "__main__":
    source = grid.TARGET.read_bytes()
    print(verify(source, optimize(source)))
