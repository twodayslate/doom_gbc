"""Guarded 160 + 40 live. Run after widths.py build using the same PYTHONPATH.

Use hybrid.py build, time, check and compare. No new atlas entries can be
allocated since the projected cameras share the same 240 patterns.
"""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import math
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import check_link
import dual
import linker
from precompute import OUT, load, save
from widths import FOLDER
import timing

SOURCE = OUT / "dense160.gbc"
OUTPUT = OUT / "hybrid.gbc"
PAGE = linker.PAGE
START = 0x7D80


def assembly():
    # Pair fits in the 75 bytes after TryEnd if the bearing-table copies
    # use a second bank. Blend fits in 117 bytes before Decode. Hash bit
    # 6 is forced high, giving 64 keys in the top half of each page.
    text = (dual.ROOT / "paired.asm").read_text()
    head, body = text.split(".table\n    ld de,bearing")
    table, tail = body.split("PairEnd:")
    for label in ("minus", "plus", "old"):
        head = head.replace("ld hl,." + label, "ld hl,Tables." + label)
    head = head.replace("ROMX[$4150]", "ROMX[$41b5]")
    tail = tail.replace("ROMX[$7b90]", "ROMX[$7b8b]")
    tail = tail.replace("    add a\n    push hl", "    add a\n    or $80\n    push hl")
    tail = tail.replace(
        "    ld a,d\n    cp $d1\n    jr c,Compare", "    bit 0,d\n    jr z,Compare"
    )
    prefix = """
.table
    ld e,255
    jp bcall
PairEnd:
    ASSERT @ <= $4200
SECTION "Load bearings", ROMX[$7d28],BANK[3]
Tables:
.old
    ld hl,.a
    jr .copy
.minus
    ld hl,.b
    jr .copy
.plus
    ld hl,.c
.copy
    ld de,bearing"""
    table = table.replace(".old", ".a").replace(".minus", ".b").replace(".plus", ".c")
    code = head + prefix + table + "TablesEnd:\n    ASSERT @ <= $7d80\n" + tail
    code += "\n    ASSERT @ <= $7c00\n"
    with TemporaryDirectory() as folder:
        f = Path(folder)
        (f / "hybrid.asm").write_text(code)
        subprocess.run(
            ["rgbasm", "-Werror", "-o", "a.o", "hybrid.asm"], cwd=f, check=True
        )
        subprocess.run(
            ["rgblink", "-o", "a.bin", "-n", "a.sym", "a.o"], cwd=f, check=True
        )
        sym = {
            name: (int(b, 16), int(a, 16))
            for b, a, name in re.findall(
                r"(\w+):(\w+) (\S+)", (f / "a.sym").read_text()
            )
        }
        return (f / "a.bin").read_bytes(), sym


def patterns(buf, cells):
    atlas = np.frombuffer(buf, "u1", 3840, dual.ATLAS).reshape(240, 16)
    shapes = dual.variants(dual.pixels(atlas)).reshape(-1, 8, 8).astype("i2")
    blue = ((atlas[:, ::2] & atlas[:, 1::2]) != 0).any(1)

    def get(t, a):
        return shapes[dual.SLOT[a & 8, t] + ((a & 96) >> 5) * 240]

    used = {}
    for (t, a, r, b), freq in Counter(map(bytes, cells.reshape(-1, 4))).most_common():
        key = (((r << 3) | (r >> 5)) ^ t) & 63
        if t == r or (a & 7) != (b & 7) or key in used:
            continue
        left, right = get(t, a), get(r, b)
        ideal = np.column_stack((left[:, :4], right[:, 4:]))
        errors = ((shapes - ideal) ** 2).sum((1, 2))
        if a & 7 == 3:
            errors[np.tile(blue, 4)] = 10000
        i = int(errors.argmin())
        # Reject a blend if one input alone would be just as good.
        if errors[i] >= min(((ideal - x) ** 2).sum() for x in (left, right)):
            continue
        slot, tile = dual.SLOTS[i % 240]
        result = (tile, slot | (a & 7) | ((i // 240) << 5))
        used[key] = ((t, r), (a, b), result)
        for j, pair in enumerate(used[key]):
            at = 254 * PAGE + START + j * 256 + key * 2
            assert buf[at : at + 2] == b"\xff\xff"
            buf[at : at + 2] = bytes(pair)
    print("hybrid joined patterns", len(used), flush=True)
    return used


def build(training=None):
    data = bytearray(SOURCE.read_bytes())
    assert len(data) == 512 * PAGE
    code, sym = assembly()
    reader = linker.assemble(True)[1]
    assert reader["DecodeEnd"] <= sym["Tables"][1]
    assert reader["TryEnd"] <= sym["Pair"][1]
    assert reader["Decode"] >= sym["BlendEnd"][1]

    def patch(bank, a, old, new):
        off = (bank - 1) * PAGE + a
        assert len(old) == len(new) and data[off : off + len(old)] == old, (
            bank,
            hex(a),
        )
        data[off : off + len(new)] = new

    for name, bank, fill in [
        ("Pair", 234, 0),
        ("Exit", 249, 255),
        ("Blend", 255, 255),
        ("Tables", 255, 255),
    ]:
        b, a = sym[name]
        end = sym[name + "End"][1]
        print(name, bank, hex(a), hex(end), flush=True)
        off = (b - 1) * PAGE
        patch(bank, a, bytes([fill]) * (end - a), code[off + a : off + end])
    for bank, addr, target in [
        (232, 0x40C2, 0x5F4D),
        (232, 0x475D, 0x5F4D),
        (253, 0x7BC2, 0x7C14),
    ]:
        patch(bank, addr, target.to_bytes(2, "little"), bytes.fromhex("2b d4"))
    patch(232, 0x467F, bytes.fromhex("fa fe c2"), bytes.fromhex("fa 3f d4"))
    patch(249, 0x424C, bytes.fromhex("c8 fe b0"), bytes.fromhex("c3 53 42"))
    patch(*linker.MISS, bytes.fromhex("1e e8 21"), bytes.fromhex("c3 b5 41"))
    if training:
        cells = np.load(training)
        assert cells.shape == (768, 14, 20, 4)
    else:
        raw, labels = dual.link(validate=linker.verify_base)
        cells = dual.probe(raw, labels)
    patterns(data, cells)
    data[334:336] = bytes(2)
    data[334:336] = (sum(data) & 65535).to_bytes(2, "big")
    print(sha256(data).hexdigest(), flush=True)
    OUTPUT.write_bytes(data)


def live_only():
    # Measure the exact same 123 cameras with all lookups bypassed. The
    # cache includes them all, so a regular replay never tests the fallback.
    import compare_widths

    data = bytearray(OUTPUT.read_bytes())
    addr = (linker.ENTRY[0] - 1) * PAGE + linker.ENTRY[1]
    assert data[addr : addr + 3] == bytes.fromhex("fa ff c2")
    data[addr : addr + 3] = bytes.fromhex("c3 80 41")
    data[334:336] = bytes(2)
    data[334:336] = (sum(data) & 65535).to_bytes(2, "big")
    temp = OUT / "hybrid-force-miss.gbc"
    try:
        temp.write_bytes(data)
        compare_widths.LABELS["hybrid-force-miss"] = "Hybrid 40 live"
        compare_widths.run(["before", "hybrid-force-miss"], "hybrid-live-")
    finally:
        temp.unlink(missing_ok=True)


def missions(data):
    """Verify both bearing tables at the actual live BSP dispatch, on every map."""
    wad = check_link.Wad(check_link.WAD)
    offsets = [
        round(math.atan((4 * i + 2 - 80) / 80) * 256 / math.tau) & 255
        for i in range(40)
    ]
    for n in range(1, 10):
        level = check_link.Mission(data, wad, n)
        actor, _, x, y, _ = check_link.encounter(level)
        tx, ty = level.actors[actor][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
        c = check_link.Camera(data, level, n, sound=True, readiness_refreshes=900)
        g = c.gb
        events = []

        def bearing(_):
            pair = bytes(g.memory[0xD42B:0xD43F])
            events.append(
                "left"
                if pair == bytes(offsets[::2])
                else "right"
                if pair == bytes(offsets[1::2])
                else "invalid"
            )

        try:
            g.hook_register(*linker.HIT, events.append, "hit")
            g.hook_register(*linker.MISS, events.append, "miss")
            g.hook_register(*linker.BSP, bearing, None)
            c.view(x, y, yaw, check_link.VIEW_SHARED)
            result = check_link.measure(g, ["right", "a"], 120)
            assert (
                result["end_mode"] == 1 and not result["overflow"] and result["shots"]
            )
            # A measured window may end between rays. All completed
            # live draws must have executed both passes, in order.
            seq = [item for item in events if item != "hit"]
            assert seq == (["miss", "left", "right"] * events.count("miss"))[: len(seq)]
            assert events.count("right") >= events.count("miss") - 1
            if n > 1:
                assert "hit" not in events and "right" in events
            yield dict(
                mission=n,
                hits=events.count("hit"),
                misses=events.count("miss"),
                left=events.count("left"),
                right=events.count("right"),
                shots=result["shots"],
                overflow=result["overflow"],
            )
        finally:
            g.stop(save=False)


def check():
    rows = load(FOLDER)
    planes = np.load(FOLDER / "maps160.npy")
    data = OUTPUT.read_bytes()
    results = {}
    for func, args in (
        (check_link.check_transitions, (data, rows)),
        (check_link.check_modes, (data,)),
        (check_link.check_entries, (data, rows, planes)),
    ):
        results.update(func(*args))
        print(results, flush=True)
    save("hybrid-check", [results])
    save("hybrid-missions", list(missions(data)))


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(sys.argv[2] if len(sys.argv) > 2 else None)
    elif sys.argv[1] == "live":
        live_only()
    elif sys.argv[1] == "check":
        check()
    elif sys.argv[1] == "time":
        save("hybrid-timing", list(timing.run("hybrid")))
    elif sys.argv[1] == "compare":
        import compare_widths

        compare_widths.run(["dense160", "hybrid"], "hybrid-")
    else:
        raise ValueError("build, check, time, live or compare")
