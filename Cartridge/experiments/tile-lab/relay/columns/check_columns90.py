"""Check the actual cartridges, including all mapped grid cells, on the CPU."""

from hashlib import sha256
import sys
from unittest.mock import patch
import build_columns90 as link
import check_cells90 as probe
import check_grid90 as checks
from compare_columns90 import ROMS, experiment
from compare_grid90 import save
import fast20
import fans90 as fan


def cells(images):
    # All builds must share the complete directory AND sector streams, so
    # compare their entire banks first and trace the immutable corpus once.
    m = fan.level()
    src = images["grid"]
    base = 20 * link.PAGE
    layout = src[25 * link.PAGE : 111 * link.PAGE]
    _, labels = link.grid.assembly()
    _, head, _, directory = fan.pack(m, 3)
    check = checks.verify_all(src)
    assert check["paths"] == 412672
    assert src[base + 0x800 : base + 0x800 + len(head)] == head
    rows = []
    for tag, rom in images.items():
        assert rom[25 * link.PAGE : 111 * link.PAGE] == layout
        assert rom[base + 0x800 : base + 0x800 + len(head)] == head
        assert rom[base : base + 0x100] == src[base : base + 0x100]
        assert rom[base + 0x309 : base + 0x318] == src[base + 0x309 : base + 0x318]
        totals, hits = probe.exercise(rom, labels, probe.cases(m, directory))
        assert hits["map"] == 17312 * 5 and hits["optical"] == 83 * 5
        assert totals["solid"] == 37069 and totals["guard"] + totals["bounds"] == 6
        assert sum(hits.values()) == 86975 and sum(totals.values()) == 124050
        rows.append(
            dict(
                build=tag,
                mapped_cells=hits["map"] // 5,
                openings=hits["optical"] // 5,
                probes=sum(totals.values()),
                eligible_hits=sum(hits.values()),
                solid_rejections=totals["solid"],
                guard_rejections=6,
                **check,
                sha256=sha256(rom).hexdigest(),
            )
        )
        print(rows[-1], flush=True)
    save("cells", rows)


def run(args):
    with experiment():
        images = {k: p.read_bytes() for k, p in ROMS.items()}
        src = images["grid"]
        link.verify_input(src)
        fast = fast20.optimize(src)
        for tag, rom in images.items():
            if tag != "grid":
                assert rom == link.widen(fast, int(tag[1:]))
        for task in args or ("cells", "writer", "missions", "wide"):
            if task == "cells":
                cells(images)
            elif task == "writer":
                row = fast20.verify(src, images["w20"], raster_bank=115)
                row.update(build="w20", sha256=sha256(images["w20"]).hexdigest())
                save("check-writer", [row])
                print(row, flush=True)
            elif task in ("missions", "wide"):
                rows = []
                for tag, path in ROMS.items():
                    if tag == "grid":
                        continue

                    def record(name, data):
                        rows.extend(dict(build=tag, **item) for item in data)

                    with (
                        patch.object(checks, "TARGET", path),
                        patch.object(checks, "save", record),
                    ):
                        checks.run([task])
                save("check-" + task, rows)
            else:
                raise ValueError(task)
        assert all(images[k] == p.read_bytes() for k, p in ROMS.items())


if __name__ == "__main__":
    run(sys.argv[1:])
