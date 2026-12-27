"""Link the v114 display scheduler against the pinned v113 release."""

from functools import lru_cache
from pathlib import Path
from hashlib import sha256

from bench113 import OUT as PREVIOUS
from compile_relay import PAGE, checksum
from rgb102 import assemble

BEFORE = PREVIOUS / "both.gbc"
OUT = PREVIOUS.parent / "scanout"
PIN = "c1d8b370707b86e24fffedadeeec1911e52b109b937ae61ecdfb1f1a3c024bfe"
VARIANTS = ("wrap", "recovery", "combined", "both")
BASE = 237 * PAGE
BASELINE = (102, 76, 114, 104)
SELECT = ("wrgsc", 112, 88, 110, 104, 100, 115)


@lru_cache(maxsize=1)
def native():
    return assemble(Path(__file__).with_name("scanout114.asm"))


def parts(rom, flags, deadline=102, extra=76, poll=114, view=104, actor=104, idle=132):
    if not __debug__:
        raise RuntimeError("Enable link assertions")
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    assert 0 < extra <= deadline < 144 and 0 < poll < 144 and 0 < view < 144
    assert set(flags) <= set("wrgsc")
    buf = bytearray(rom)
    bank = memoryview(buf)[BASE : BASE + 2 * PAGE]
    src, lab = native()
    assert bank[0x5889:0x58AC] == bytes.fromhex(
        "c3 ac 58 29 29 5d 7c c6 dd f8 0b 73 23 32 2a 5f 56 21 05 00 19 5d 54 1a b7 ca ca 5c cb f8 f8 09 79 22 70"
    )
    assert bank[0x776B:0x7779] == bytes.fromhex(
        "38 09 3d 28 2b f0 44 fe 66 38 10 c3 f7 7f"
    )
    assert bank[0x7786:0x7790] == bytes.fromhex("fa a1 c1 3d fe 02 38 0d 00 00")
    assert lab["Late"] == 0x588C and lab["LateEnd"] == lab["Recovery"]
    assert lab["RecoveryEnd"] <= 0x58AC
    if "w" in flags:
        bank[lab["Late"] : lab["LateEnd"]] = src[lab["Late"] : lab["LateEnd"]]
        bank[0x7776:0x7779] = src[0x7776:0x7779]
    if "r" in flags:
        bank[lab["Recovery"] : lab["RecoveryEnd"]] = src[
            lab["Recovery"] : lab["RecoveryEnd"]
        ]
        bank[0x778C:0x7790] = src[0x778C:0x7790]
    if "g" in flags:
        # Always take the original wait branch on line 147. Even a map
        # with no tile updates can require a palette change and an IRQ.
        gate = 243 * PAGE + 0x76FE
        assert buf[gate : gate + 3] == bytes.fromhex("c3 d9 7f")
        buf[gate : gate + 3] = bytes.fromhex("c3 01 77")
        if "w" in flags:
            assert bank[lab["Late"] + 5] == 148
            bank[lab["Late"] + 5] = 147
    if "s" in flags or "c" in flags:
        from ai109 import native as thinkers

        assert 85 <= actor < 144
        assert lab["Sight"] == thinkers()[1]["ScheduleEnd"] == 0x5A25
        a = memoryview(buf)[246 * PAGE : 248 * PAGE]
        assert lab["DueEnd"] <= 0x5A4A
        a[lab["Sight"] : lab["DueEnd"]] = src[lab["Sight"] : lab["DueEnd"]]
        a[lab["ActorLine"] + 1] = actor
        for flag, pc, target in (
            ("s", 0x5504, "1e ee 21 97 4b"),
            ("s", 0x5649, "1e ee 21 97 4b"),
            ("c", 0x572E, "1e fa 21 37 56"),
        ):
            assert a[pc - 2 : pc + 6] == bytes.fromhex(target + " cd a7 3e")
            if flag in flags:
                a[pc : pc + 3] = src[pc : pc + 3]
    for pc, old, new in (
        (0x7773, 102, deadline),
        (0x7781, 76, extra),
        (0x7FE7, 104, view),
    ):
        assert bank[pc] == old
        bank[pc] = new
    assert buf[0xF1:0xF8] == bytes.fromhex("f0 44 d6 72 fe 1e dc")
    buf[0xF4], buf[0xF6] = poll, 144 - poll
    # Start polling for a pending frame earlier so a command arriving
    # during idle time is less likely to delay the upload.
    assert 0 < idle < 144
    assert buf[0x1609:0x1610] == bytes.fromhex("f0 44 d6 84 fe 0f d0")
    buf[0x160C], buf[0x160E] = idle, 147 - idle
    return checksum(buf)


def link(rom, variant="both"):
    if variant == "both":
        return parts(rom, *SELECT)
    return parts(rom, dict(wrap="w", recovery="r", combined="wrg")[variant])


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name in VARIANTS:
        rom = link(BEFORE.read_bytes(), name)
        (OUT / (name + ".gbc")).write_bytes(rom)
        print(name, sha256(rom).hexdigest())
