"""Measure complete native geometry turns, with matched cameras and CPU clocks.

The frame counter observes real LCD publications. Hooks only observe renderer
entry/exit, to distinguish source drawing from the legacy fallback; they do
not alter camera state or skip simulation, sound, or presentation work.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np

from benchmark_geometry import TRIALS
from benchmark_live_turns import measure
from test_episode_consistency import Camera, Mission, Wad, position


def run(path, wad, refreshes=None):
    raw = path.read_bytes()
    symbols = Path(str(path)+".debug/symbols.noi").read_text()
    addresses = {name: int(value, 16) for name, value in
                 re.findall(r"^DEF (_\w+) (0x[0-9a-fA-F]+)$", symbols, re.M)}
    level = Mission(raw, wad, 1)
    camera = Camera(raw, level, 1, sound=True, readiness_refreshes=900)
    records = []
    try:
        for scene, x, y, yaw, button, duration in TRIALS:
            gb = camera.view(x-level.ox, level.oy-y, yaw, 1, geometry=True)
            gb.tick(90, True)
            if scene == "Exit corridor at walking speed":
                gb.button_press(button)
                gb.tick(24, True)
            start_position = position(gb)
            state = dict(start=None, costs=[], source=0, fallback=0)
            hooks = []

            def start(_):
                state["start"] = gb._cycles()

            def end(_):
                if state["start"] is not None:
                    state["costs"].append(gb._cycles()-state["start"])
                    state["start"] = None

            def source(_):
                state["source"] += 1

            def fallback(_):
                state["fallback"] += 1

            for name, callback in (("_draw_performance", start), ("_finish_frame", end),
                                   ("_geometry_source_pack", source), ("_render_columns", fallback)):
                if name in addresses:
                    addr = addresses[name]
                    bank, pc = addr >> 16, addr & 65535
                    gb.hook_register(bank, pc, callback, None)
                    hooks.append((bank, pc))
            count = refreshes or duration
            try:
                pages, changes, fps, gap = measure(gb, button, count)
            finally:
                for bank, pc in hooks:
                    gb.hook_deregister(bank, pc)
            costs = state.pop("costs")
            state.pop("start")
            record = dict(scene=scene, input=button, refreshes=count, pages=pages,
                          changed_frames=changes, visible_fps=fps, longest_hold_refreshes=gap,
                          start=list(start_position), end=list(position(gb)),
                          draws=len(costs), renderer_cycles_median=float(np.median(costs)) if costs else None,
                          renderer_cycles_p95=float(np.percentile(costs, 95)) if costs else None,
                          **state)
            records.append(record)
            print(json.dumps(record), flush=True)
    finally:
        camera.gb.stop(save=False)
    return dict(rom=str(path), sha256=hashlib.sha256(raw).hexdigest(),
                cpu_hz=8388608, trials=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", required=True, type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--wad", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--refreshes", type=int)
    args = parser.parse_args()
    wad = Wad(args.wad)
    result = {label: run(path, wad, args.refreshes) for label, path in
              (("before", args.baseline), ("after", args.rom)) if path}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2)+"\n")
