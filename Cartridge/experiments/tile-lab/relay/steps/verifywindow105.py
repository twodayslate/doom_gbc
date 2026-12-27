"""Check live map cells, resident IDs and optical substitutions per refill."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from columns102 import save
import verifywalk105 as walk


def capture(rom):
    c = walk.camera(rom)
    g, m = c.gb, c.gb.memory
    out = []
    clocks = Counter()

    routes = iter(walk.cases)
    view = c.view
    route = None

    def start(x, y, yaw, *args, **kwargs):
        nonlocal route
        route = next(routes)
        assert (x, y, yaw) == route[1:4]
        return view(x, y, yaw, *args, **kwargs)

    def event(tag):
        now = g._cycles()
        if tag == "entry":
            clocks.clear()
            clocks["start"] = now
        elif tag in ("scatter", "sight"):
            clocks["last"] = now
        elif tag in ("-scatter", "-sight"):
            clocks[tag[1:]] += now - clocks["last"]
        elif tag == "exit":
            # The final batch of LCD ticks can include commands beyond
            # the scripted feed. Never compare that uncontrolled suffix.
            tic = m[0xCD12] + 256 * m[0xCD13]
            if tic > len(route[-1]):
                return
            n = m[6, 0xDFFC]
            tables = bytes(m[7, 0xD900:0xD980]) + bytes(m[0xA000:0xB000]) + bytes([n])
            if n:
                for page in [0xDA00, 0xDB00, 0xDC00]:
                    tables += bytes(m[6, page : page + n])
            out.append(
                dict(
                    route=route[0],
                    tic=tic,
                    x=m[0xC182] + 256 * m[0xC183],
                    y=m[0xC184] + 256 * m[0xC185],
                    windows=n,
                    digest=sha256(tables).hexdigest(),
                    upper_blocks=clocks["upper"],
                    row_cycles=clocks["scatter"],
                    sight_cycles=clocks["sight"],
                    fill_cycles=now - clocks["start"],
                )
            )
        else:
            clocks[tag] += 1

    for label, pc in (
        ("entry", 0x705D),
        ("scatter", 0x6A50),
        ("-scatter", 0x7589),
        ("sight", 0x76B0),
        ("-sight", 0x76B8),
        ("upper", 0x6BEF),
        ("exit", 0x76C0),
    ):
        g.hook_register(1, pc, event, label)

    with patch.object(walk, "camera", lambda data: c), patch.object(c, "view", start):
        walk.play(rom)
    return out


def main():
    ap = ArgumentParser()
    for arg in ("before", "after", "output"):
        ap.add_argument(arg, type=Path)
    args = ap.parse_args()
    before, after = (capture(path.read_bytes()) for path in (args.before, args.after))
    rows = []
    assert len(before) >= 8 and any(r["windows"] for r in before)
    for old, new in zip(before, after, strict=True):
        for field in ["route", "tic", "x", "y", "digest", "windows", "upper_blocks"]:
            assert old[field] == new[field], (field, old, new)
        rows.append(
            dict(
                **old,
                **{"after_" + k: v for k, v in new.items() if k.endswith("_cycles")},
            )
        )
    print(len(rows), "refills", sum(r["windows"] for r in rows), "optical replacements")
    save(args.output, rows)


if __name__ == "__main__":
    main()
