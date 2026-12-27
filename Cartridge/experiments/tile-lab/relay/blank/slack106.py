"""Time complete gameplay pages from end of object drawing to LCDC flip."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import frame98 as f
from columns102 import save

LINE = 912  # double-speed CPU T-cycles per LCD line
FRAME = 154 * LINE
HOOKS = {
    k: f.HOOKS[k]
    for k in (
        "sim",
        "-sim",
        "view",
        "-view",
        "-objects",
        "-objects2",
        "present",
        "wait",
        "-wait",
        "flip",
        "flip2",
    )
}
HOOKS.update(decision=(238, 0x7772), defer=(238, 0x7790), send=(238, 0x779B))


def pages(events):
    # LY constrains the time of line 0 to a one-line interval. Intersect
    # observations to estimate its phase. LY reads zero early on line 153.
    offsets = [(t - ly * LINE) % FRAME for _, t, ly in events if 0 < ly < 153]
    origin = offsets[0]
    ticks = [(k - origin + FRAME // 2) % FRAME - FRAME // 2 for k in offsets]
    low, high = max(ticks) - LINE, min(ticks)
    assert 0 <= high - low < LINE, (low, high)
    phase = origin + (low + high) // 2
    active = path = None
    for tag, t, ly in events:
        if tag in ("-objects", "-objects2"):
            # A HUD-only pass can update OAM without changing the page.
            assert active is None or path == "hud"
            active = Counter()
            path = "hud" if tag == "-objects2" else "forced"
            ready = t
            stamp = (t - phase) % FRAME
            start_line = stamp // LINE
            active["ready_line"] = start_line
            active["ready_blank"] = int(start_line >= 144)
            active["lead_cycles"] = max(0, 144 * LINE - stamp)
            stage = None
            submitted = False
            wait = None
        if active is None:
            continue
        if tag == "decision":
            path = "immediate"
        elif tag == "defer":
            path = "deferred"
        elif tag == "send":
            assert path in ("forced", "immediate")
        elif tag == "present":
            assert not submitted
            submitted = True
            active["to_present_cycles"] = t - ready
        elif tag == "wait":
            if path == "hud" and not submitted:
                active = None
                continue
            assert submitted and wait is None, (path, tag, t, wait, submitted)
            wait = t
        elif tag == "-wait":
            assert wait is not None
            active["wait_cycles"] += t - wait
            wait = None
        elif tag in ("sim", "view") and not submitted:
            assert stage is None
            stage = tag, t
            active[tag + "_calls"] += 1
        if stage and tag in ("present", "-" + stage[0]):
            active[stage[0] + "_cycles"] += t - stage[1]
            stage = None
        if tag in ("flip", "flip2"):
            assert 144 <= ly <= 153 and submitted and wait is None
            elapsed = t - ready
            # Count deadlines lost on pages ready during visible scanout.
            # Pages first seen during VBlank have no guaranteed upload slot.
            rolled = round((elapsed - (ly - start_line) * LINE) / FRAME)
            assert rolled >= 0
            if start_line < 144 and rolled:
                active["late_pages"] = 1
                active["missed_blanks"] = rolled
                active["late_wait_cycles"] = active["wait_cycles"]
            active["hblank_pages"] = int(tag == "flip2")
            active["pages"] = 1
            active["to_flip_cycles"] = elapsed
            yield path, active
            active = None


def profile(rom, route):
    with patch.object(f, "HOOKS", HOOKS):
        events, result = f.collect(rom, route)
    assert result == f.collect(rom, route, False)[1] and not result["overflow"]
    groups = defaultdict(Counter)
    for path, row in pages(events):
        groups[path].update(row)
        groups["all"].update(row)
    assert groups["all"]["pages"] > 10
    for path, counts in groups.items():
        keys = (
            "pages",
            "ready_blank",
            "hblank_pages",
            "sim_calls",
            "view_calls",
            "lead_cycles",
            "sim_cycles",
            "view_cycles",
            "to_present_cycles",
            "wait_cycles",
            "to_flip_cycles",
            "late_pages",
            "missed_blanks",
            "late_wait_cycles",
        )
        yield dict(
            route=route,
            path=path,
            **{k: counts[k] for k in keys},
            wait_per_page=round(counts["wait_cycles"] / counts["pages"], 1),
            fps=result["world_fps"],
        )


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    ap = ArgumentParser(description=__doc__)
    for arg in ("before", "after", "output"):
        ap.add_argument(arg, type=Path)
    args = ap.parse_args()
    rows = []
    for label, path in (("before", args.before), ("after", args.after)):
        data = path.read_bytes()
        digest = sha256(data).hexdigest()
        for route in f.CASES:
            print(label, route, flush=True)
            rows.extend(
                dict(build=label, **row, sha256=digest) for row in profile(data, route)
            )
    save(args.output, rows)
    print(len(rows), "page timing groups")


if __name__ == "__main__":
    main()
