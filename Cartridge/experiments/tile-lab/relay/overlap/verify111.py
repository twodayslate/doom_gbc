"""Trace early display work and compare subsequent world pages on matching inputs."""

from collections import Counter, defaultdict
from hashlib import sha256

from bench111 import BEFORE, OUT, check_layout
from build111 import native
from columns102 import save
from frame98 import CASES, ROUTES, VIEW_SHARED, camera, collect, measure
from slack106 import HOOKS, pages


def inspect(rom, route):
    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    _, labels = native()
    # Return PCs at the fixed-bank finish_frame entry distinguish callers.
    marks = {
        0x00ED: "column",
        labels["AfterRowUpload"]: "row",
        labels["AfterHitUpload"]: "hit",
        labels["AfterGridUpload"]: "grid_done",
        labels["AfterRowsUpload"]: "rows_done",
    }
    clocks = []
    frames = []
    flags = Counter()
    previous = None
    try:
        gb = c.view(*pose, VIEW_SHARED)
        m = gb.memory
        regs = gb.register_file

        def watch(tag):
            nonlocal previous
            if tag in HOOKS:
                clocks.append((tag, gb._cycles(), m[0xFF44]))
            if tag == "drawing":
                previous = None
            elif tag == "finish" and m[0xC28A]:
                pc = m[regs.SP] + 256 * m[regs.SP + 1]
                if pc in marks:
                    previous = marks[pc]
                    assert m[0xC28A] != m[0xC289] and m[0xC289] in (2, 3)
                    flags[previous] += 1
            elif tag == "ready":
                # Before HUD and actors. Include sector floor and ceiling
                # heights, camera, zone, angle and light in the match key.
                assert not m[0xC28A]
                key = bytes(m[0xC182:0xC186]) + bytes([m[0xC197], m[0xC1AF], m[0xC2D9]])
                sectors = bytes(m[0xC500:0xC7A8])
                key += sectors[::8] + sectors[1::8]
                p = m[0xC289]
                pixels = b"".join(
                    bytes(m[p, b + r * 32 : b + r * 32 + 20])
                    for b in (0xD000, 0xD200)
                    for r in range(14)
                )
                frames.append((key, pixels, previous))

        for tag, pc in dict(
            HOOKS, finish=(0, 0x15EE), drawing=(234, 0x7971), ready=(238, 0x774E)
        ).items():
            gb.hook_register(*pc, watch, tag)
        result = measure(gb, buttons, n)
        assert not result["overflow"]
    finally:
        c.gb.stop(save=False)
    assert result == collect(rom, route, False)[1]
    groups = defaultdict(Counter)
    for _, row in pages(clocks):
        line = row["ready_line"]
        bucket = 144 if line >= 144 else (line // 32) * 32
        groups[bucket].update(row)
    return groups, frames, flags


def main(*, prior_overlap=False):
    before = BEFORE.read_bytes()
    after = (OUT / "both.gbc").read_bytes()
    check_layout(after)
    buckets = []
    checks = []
    for route in CASES:
        baseline = defaultdict(set)
        for build, data in (("before", before), ("after", after)):
            groups, frames, marks = inspect(data, route)
            for lo, g in sorted(groups.items()):
                buckets.append(
                    dict(
                        route=route,
                        build=build,
                        first_line=lo,
                        last_line=min(153, lo + 31) if lo != 128 else 143,
                        pages=g["pages"],
                        late=g["late_pages"],
                        wait_cycles=g["wait_cycles"],
                        wait_per_page=round(g["wait_cycles"] / g["pages"], 1),
                        sha256=sha256(data).hexdigest(),
                    )
                )
            if build == "before":
                for key, plane, _ in frames:
                    baseline[key].add(plane)
                assert bool(marks) == prior_overlap
                continue
            pairs = [
                (plane in baseline[key], site)
                for key, plane, site in frames
                if key in baseline
            ]
            row = dict(
                route=route,
                draws=len(frames),
                shared=len(pairs),
                identical=sum(ok for ok, _ in pairs),
                interrupted=sum(site is not None for ok, site in pairs),
                interrupted_identical=sum(ok for ok, site in pairs if site is not None),
                **{
                    k: marks[k]
                    for k in ("column", "row", "hit", "grid_done", "rows_done")
                },
                sha256=sha256(data).hexdigest(),
            )
            print(row, flush=True)
            checks.append(row)
    save(OUT / "windows.csv", buckets)
    save(OUT / "overlap-checks.csv", checks)
    assert all(r["identical"] == r["shared"] > 0 for r in checks)
    assert all(r["interrupted"] == r["interrupted_identical"] > 0 for r in checks)
    assert all(sum(r[k] for r in checks) > 0 for k in ("column", "row"))


if __name__ == "__main__":
    main()
