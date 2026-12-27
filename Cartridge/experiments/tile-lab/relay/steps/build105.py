"""Link native movement code into the pinned v104 cartridge."""

from hashlib import sha256
from pathlib import Path
from bench105 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from rgb102 import assemble
import window105

FOOT = {
    "Foot": (0x4897, 0x4A07),
    "Opening": (0x4B7C, 0x4CDF),
    "Advance": (0x4CDF, 0x4CF5),
    "Headroom": (0x4D17, 0x4DDD),
    "Bounds": (0x4DE2, 0x4E3F),
}
TREE = {"Tree": (0x4408, 0x47B7)}


def insert(data, bank, module, ranges):
    code, lab = assemble(Path(__file__).with_name(module))
    base = (bank - 1) * PAGE
    assert set(ranges) == {k[:-3] for k in lab if k.endswith("End")}
    for tag, (lo, limit) in ranges.items():
        end = lab[tag + "End"]
        assert lab[tag] == lo < end <= limit
        data[base + lo : base + end] = code[lo:end]


ACTOR = {
    "Actor": (0x42C2, 0x4383),
    "Clear": (0x43BB, 0x443A),
    "ActorLine": (0x4664, 0x480E),
    "Last": (0x4824, 0x4891),
}
DEADLINE, EXTRA = 104, 52


def schedule(rom, deadline, extra):
    data = bytearray(rom)
    base = 237 * PAGE
    assert data[base + 0x7773] == 78 and data[base + 0x7781] == 60
    assert 0 <= extra <= deadline < 144
    data[base + 0x7773] = deadline
    data[base + 0x7781] = extra
    return checksum(data)


def parts(rom, foot=False, tree=False, actor=False, portals=False, direct=False):
    if not __debug__:
        raise RuntimeError("Enable assertions for native link checks")
    assert len(rom) == PAGE * 512 and sha256(rom).hexdigest() == PIN
    data = bytearray(rom)
    if foot:
        insert(data, 250, "foot105.asm", FOOT)
    if tree:
        insert(data, 251, "tree105.asm", TREE)
    if actor:
        insert(data, 250, "actor105.asm", ACTOR)
    if portals or direct:
        return window105.patch(data, blocks=direct, sight=portals)
    return checksum(data)


def link(rom, variant="both"):
    assert variant in VARIANTS
    if variant in ("combined", "direct", "both"):
        rom = parts(
            rom,
            foot=True,
            tree=True,
            actor=True,
            portals=True,
            direct=variant == "direct",
        )
        return schedule(rom, DEADLINE, EXTRA) if variant == "both" else rom
    return parts(rom, **{variant: True})


if __name__ == "__main__":
    source = BEFORE.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    for trial in VARIANTS:
        data = link(source, trial)
        assert len(data) == len(source)
        (OUT / f"{trial}.gbc").write_bytes(data)
        print(trial, sha256(data).hexdigest())
