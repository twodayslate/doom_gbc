"""Ablate three changes in the fixed v90 bank without moving its caller.

A prepares the compiled ray's crossing table address once.
B shares the high portal projection between clipping and paint.
C reuses a solid hit tangent and indexes seven-bit projection bins directly.
"""

import csv
import hashlib
from pathlib import Path
import re
import subprocess
from evaluate import rom

D = Path("build/shared-v90/lanes")
SOURCE = Path("plugins/phobos/engine/src/states/source_bsp.c")
data = rom("fixed").read_bytes()
base = 232 * 0x4000


def assemble(src, relocate):
    text = src[src.index("static void cast(void)") : src.index("/* The ROM has 96")]
    chunks = re.findall(r" __asm(.*?) __endasm;", text, re.S)
    text = "_cast:\n" + chunks[0] + "\n_raster:\n" + chunks[1]
    text = re.sub(";[^\n]*", "", text)
    text = re.sub(r"(\d{5})\$", r"L\1", text)
    text = (
        text.replace("add sp,#8", "add sp,8")
        .replace("ldhl sp,#6", "ld hl,sp+6")
        .replace(".rept", "rept")
        .replace(".endm", "endr")
        .replace("#", "")
        .replace("0x", "$")
    )
    text = re.sub(r"\(([^(*)]+)\)", r"[\1]", text)
    text = text.replace("([", "[").replace("])", "]")
    text = (
        text.replace("[$70]", "[$ff70]")
        .replace("[_bands+22*128]", "_bands+22*128")
        .replace("[_bands+17*128]", "_bands+17*128")
    )
    if relocate:
        text = text.replace(
            "L60140:", 'PUSHS\nSECTION "tail", ROMX[$7fc7], BANK[1]\nL60140:'
        ).replace("L60150:", "POPS\nL60150:")
    text = 'SECTION "patch", ROMX[$4000], BANK[1]\n' + text + "\n"
    for key, v in dict(
        _angles=0x5F3B,
        _correction=0x5F4F,
        _door_step=0x694F,
        _distance_units=0x69CF,
        _bands=0x6A4F,
        _fast_hills=0x4C57,
        _floor_inks=0x4AF7,
        _floor_ramp=0x4997,
        _geometry_only=0xC2FE,
        _view_mode=0xC2FF,
        __current_bank=0xFF90,
        _pcm_map_render_bank=0x37ED,
        _pcm_restore_render_bank=0x37F4,
    ).items():
        text = f"DEF {key} EQU ${v:04x}\n" + text
    (D / "grid_patch.asm").write_text(text)
    subprocess.run(
        ["rgbasm", "-o", D / "grid_patch.o", D / "grid_patch.asm"], check=True
    )
    subprocess.run(
        [
            "rgblink",
            "-p",
            "255",
            "-n",
            D / "grid_patch.sym",
            "-o",
            D / "grid_patch.bin",
            D / "grid_patch.o",
        ],
        check=True,
    )
    b = (D / "grid_patch.bin").read_bytes()[0x4000:].rstrip(b"\xff")
    return b


def variant(old, new, tag):
    # Keep paired changes together even when the two users of an edge
    # or tangent are hundreds of assembly lines apart.
    cuts = [
        ("static void cast(void)", "A"),
        ("static void raster(void)", "C"),
        ("60913$:", "B"),
        ("60108$:", "C"),
        ("60300$:", "B"),
        ("60140$:", "C"),
    ]
    parts = []
    for i, (start, flag) in enumerate(cuts):
        src = new if flag in tag else old
        stop = cuts[i + 1][0] if i + 1 < len(cuts) else "/* The ROM has 96"
        parts.append(src[src.index(start) : src.index(stop)])
    return "".join(parts) + "/* The ROM has 96"


def build(src, tag):
    # The helper is reached by absolute calls. Move it into the existing
    # bank tail for all variants. Leave every linked C symbol in place.
    b = assemble(src, True)
    assert b[0x849:0x3FC7] == bytes([255]) * (0x3FC7 - 0x849)
    assert data[base + 0x7FC7 : base + 0x8000] == bytes([255]) * 57
    d = bytearray(data)
    d[base + 0x4000 : base + 0x4849] = b[:0x849]
    d[base + 0x7FC7 : base + 0x4000 + len(b)] = b[0x3FC7:]
    addr = int(
        re.search("01:(....) _cast_end", (D / "grid_patch.sym").read_text())[1], 16
    )
    assert 0x4000 < addr < 0x4100
    for old in ("3e9f91", "cd9f40"):
        i = d.index(bytes.fromhex(old), base + 0x7E8A, base + 0x7FC7)
        d[i + 1] = addr & 255
    d[334:336] = bytes(2)
    d[334:336] = (sum(d) & 65535).to_bytes(2, "big")
    assert len(d) == len(data)
    f = D / f"grid{tag}.gbc"
    f.write_bytes(d)
    return bytes(d)


def main():
    from trial import route

    D.mkdir(parents=True, exist_ok=True)
    assert (
        hashlib.sha256(data).hexdigest()
        == "fe7a6537e995539e2ae31c50ee26dcfa1a24412de9a809b71c8139fa68ddd2f5"
    )
    old = subprocess.check_output(
        ["git", "show", "c481bc6:Cartridge/" + str(SOURCE)], text=True
    )
    assert assemble(old, False) == data[base + 0x4000 : base + 0x4849]
    cases = dict(
        early=["up"],
        walk=["up"],
        stairs=["up"],
        climb=["up"],
        turn=["right"],
        zigzag=["right"],
        fight=["right", "a"],
    )
    with (D / "grid_trial.csv").open("w", newline="") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(["variant", *cases, "sha256"])
        for tag in ["fixed", "A", "B", "C", "AB", "ABC"]:
            payload = (
                data
                if tag == "fixed"
                else build(variant(old, SOURCE.read_text(), tag), tag)
            )
            results = [
                route(payload, name, keys, False)[0]["world_fps"]
                for name, keys in cases.items()
            ]
            print(tag, results, flush=True)
            w.writerow([tag, *results, hashlib.sha256(payload).hexdigest()])


if __name__ == "__main__":
    main()
