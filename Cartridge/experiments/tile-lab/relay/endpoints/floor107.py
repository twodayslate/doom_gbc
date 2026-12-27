"""Reuse the projected depth and simplify visible dry floor crests in bank 115."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from compile_relay import PAGE, checksum
from rgb102 import assemble


# Pin only the ranges overwritten by this patch. The ray reader and the
# terminal wall routine can change independently in the same ROM bank.
SUPPORT = (
    (
        "Drop",
        0x401A,
        0x4072,
        "d19c635169b966fb382678cc09d0b3d8cf54dcaffa6c0cf479f724b525b19001",
    ),
    (
        "Rise",
        0x4CBA,
        0x4CFB,
        "5682a30b04a9a59501f6dc12da7331813e193a66d99c93fc100666ee7b80326e",
    ),
)
CREST = (
    (
        "Face",
        0x422C,
        0x424F,
        "eea79e57e3084961c64fa44f3e07b5f1bf839638442bca88f05e3fc9a8facc48",
    ),
    (
        "Visible",
        0x5620,
        0x5690,
        "9357db94539f3fa2930c5f250549ca9dab2f63c17ce3c13b950049ade45cea00",
    ),
)


@lru_cache(maxsize=1)
def code():
    return assemble(Path(__file__).with_suffix(".asm"))


def patch(rom, *, clips=True, crest=True):
    if not __debug__:
        raise RuntimeError("Enable assertions for native link checks")
    assert len(rom) == 512 * PAGE
    out = bytearray(rom)
    binary, sym = code()
    base = 114 * PAGE
    if crest:
        # Both branches to the hidden exit precede all dry face writes.
        assert rom[base + 0x4687 : base + 0x468F] == bytes.fromhex(
            "c1 f0 a1 ba 38 38 28 36"
        )
    if clips:
        # Projection leaves its packed lookup address intact at clip entry.
        for addr in (0x4010, 0x4CAA):
            assert rom[base + addr : base + addr + 5] == bytes.fromhex("f0 a3 17 6f 7e")
    for key, lo, hi, digest in (SUPPORT if clips else ()) + (CREST if crest else ()):
        end = sym[key + "End"]
        assert sym[key] == lo < end <= hi
        assert sha256(rom[base + lo : base + hi]).hexdigest() == digest, key
        out[base + lo : base + end] = binary[lo:end]
    return checksum(out)
