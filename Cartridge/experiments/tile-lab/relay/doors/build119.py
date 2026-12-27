"""Patch the two Hangar renderers on the same v118 cartridge."""

from hashlib import sha256

import art119
from build118 import OUT as PARENT
from columns102 import save
from compile_relay import checksum, PAGE
import primary119

BEFORE = PARENT / "both.gbc"
PIN = "57abfcd0bfa067600331a30d9a1c35951b5e1afe3b85c3d0d95e1b04c4a51e28"
OUT = PARENT.parent / "doors"
TARGET = OUT / "doors.gbc"


def source():
    data = bytearray(BEFORE.read_bytes())
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Expected the v118 combined cartridge. Rebuild density first.")
    return data


def build():
    import relay119

    OUT.mkdir(parents=True, exist_ok=True)
    data = source()
    art119.apply(data)
    stats = primary119.apply(data)
    print("primary", stats, flush=True)
    relay119.apply(data)
    result = checksum(data)
    assert len(result) == 512 * PAGE
    key = sha256(result).hexdigest()
    save(OUT / "cache.csv", [dict(sha256=key, **stats)])
    TARGET.write_bytes(result)
    print(TARGET, key, flush=True)


if __name__ == "__main__":
    build()
