"""Link the independent v102 render passes into the pinned v101 experiment."""

from hashlib import sha256

import pack102
import writer102
import shore102
from bench102 import BEFORE, OUT, PIN, VARIANTS


def link(rom, *, pack=True, writer=True, shore=True):
    if not __debug__:
        raise RuntimeError("Enable assertions for layout checks")
    assert sha256(rom).hexdigest() == PIN
    if pack:
        rom = pack102.patch(rom)
    if writer:
        rom = writer102.patch(rom)
    if shore:
        rom = shore102.patch(rom)
    return rom


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    source = BEFORE.read_bytes()
    for trial in VARIANTS:
        selected = {
            name: trial in (name, "both") for name in VARIANTS if name != "both"
        }
        result = link(source, **selected)
        assert len(result) == len(source) == 8 * 1024 * 1024
        (OUT / f"{trial}.gbc").write_bytes(result)
        print(trial, sha256(result).hexdigest())
