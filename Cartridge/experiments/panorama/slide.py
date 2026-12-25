"""GBC sub-tile horizontal pan. Commit scroll with the background page
and split it off at the first HUD scanline. No floating point on device."""

from geometry import HERE
from scene import sym
import compile_views as link

# Normal gameplay owns the timer only. Arm a coincidence interrupt on the
# first hit. WX and WY hold pending and front page phases with window off.
arm = """
        ld a,(#0xc197)
        and #3
        add a
        ldh (#0x4b),a
        ldh a,(#0xff)
        bit 1,a
        jr nz,01888$
        ld a,#112
        ldh (#0x45),a
        ld a,#64
        ldh (#0x41),a
        ldh a,(#0x0f)
        res 1,a
        ldh (#0x0f),a
        ldh a,(#0xff)
        set 1,a
        ldh (#0xff),a
01888$:
"""


def patch(img):
    # The native clock dispatch checks IE. Accept its STAT bit as well
    # as the existing optional geometry VBlank bit.
    assert img[0x37CE:0x37D5] == bytes.fromhex("f5 f0 ff e6 fe fe 04")
    img[0x37D2] = 0xFC
    # The two video_present paths each store LCDC then load G.front_buffer's
    # address. Preserve DE and A at those return points.
    commit = bytes.fromhex("e0 40 f5 f0 4b fe 08 38 01 af e0 4a e0 43 f1 11 db c2 c9")
    # At scanline 112 scroll to zero. At 144 restore the front page phase
    # until a newly completed page replaces it. A map screen uses WY=144.
    split = bytes.fromhex(
        "f5 f0 45 fe 70 20 09 af e0 43 3e 90 e0 45 f1 d9 "
        "f0 4a fe 08 38 01 af e0 43 3e 70 e0 45 f1 d9"
    )
    for addr, blob in [(5, commit), (0x5C, split)]:
        assert img[addr : addr + len(blob)] == b"\xff" * len(blob)
        img[addr : addr + len(blob)] = blob
    assert img[0x48:0x4B] == bytes.fromhex("c3 11 3b")
    img[0x48:0x4B] = bytes.fromhex("c3 5c 00")
    a = sym["_video_present"]
    entry = (a >> 16) * 16384 + a % 16384
    for offset in (288, 422):
        i = entry + offset
        assert img[i : i + 5] == bytes.fromhex("e0 40 11 db c2")
        img[i : i + 5] = bytes.fromhex("cd 05 00 00 00")


def code(name, compact=False):
    src = link.work / ("slide_" + name + ".c")
    s = (HERE / (name + ".c")).read_text()
    if name == "fetch":
        s = s.replace("ld c,#5", "ld c,#6")
    if name == "draw":
        s = s.replace(
            "    ; Approximate cos",
            "    ld a,c\n    cp #20\n    jr z,01011$\n    ; Approximate cos",
        )
        s = s.replace("    cp #20\n    jp nz,01000$", "    cp #21\n    jp nz,01000$").replace(
            "01007$:\n    pop hl", "01007$:\n01011$:\n    pop hl"
        )
        s = s.replace("    jr z,01011$", "    jp z,01011$")
    if compact:
        from angle80 import columns

        s = columns(s)
        src = link.work / "narrow.c"
    src.write_text(s)
    return link.compile_code(src, 0x4000 if name == "fetch" else 0x7C00)


def pan(src):
    return (
        src.replace("add #2\n        rrca", "add #0\n        rrca")
        .replace("        call 0xd600", arm + "        call 0xd600")
        .replace("01899$:", "01899$:\n        xor a\n        ldh (#0x4b),a")
    )
