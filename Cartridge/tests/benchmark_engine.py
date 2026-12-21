"""Bounded native engine measurements with explicit readiness and input history.

World FPS counts LCD background-page publications. Changed LCD images include
OBJ sprites and palette changes and are reported separately. Neither value is
host emulator throughput. FIFO diagnostics require the v39 queue protocol.
"""
import argparse
import hashlib
import json
from pathlib import Path

from benchmark_fps import REFRESH_HZ
from test_episode_consistency import Camera, Mission, Wad, position
from test_ledge_visibility import clear_actors, finish_pages

SCENES = {
    "entrance": (1, 1056, -3616, 64),
    "computer": (1, 2131, -2518, 220),
    "doorway": (7, 400, -248, 88),
    "portal": (5, -776, 1352, 192),
    # Original-WAD rooms with >=27-unit player clearance, verified against
    # their finite blocking lines (renderer-rooms/certified-poses.json).
    "basic-hangar-69": (1, 3232, -3856, 129),
    "basic-hangar-0": (1, 1596, -2533, 61),
    "basic-nuclear-105": (2, 672, -864, 184),
    "depth-nuclear-167": (2, -2264, 504, 164),
    "depth-central-24": (6, -2136, 1208, 160),
    "depth-central-215": (6, 1616, -808, 220),
}


def queue_state(gb):
    def word(address):
        return int.from_bytes(gb.memory[address:address + 2], "little")
    produced, consumed = word(0xcd10), word(0xcd12)
    return {"produced": produced, "consumed": consumed,
            "pending": (produced-consumed) & 65535,
            "simulation_tic": int(gb.memory[0xcd14]),
            "overflow": int(gb.memory[0xcd18])}


def measure(gb, route, refreshes, queue_protocol=False):
    page = int(gb.memory[0xff40]) & 8
    image = gb.screen.ndarray[:112].tobytes()
    held = set()
    publications, images, trace = [], [], []
    start = gb._cycles()
    high_water = 0
    requested_refreshes = refreshes
    initial_queue = queue_state(gb) if queue_protocol else None
    try:
        for refresh in range(1, refreshes + 1):
            if route == "oscillate8":
                wanted = {"right" if ((refresh-1)//8) % 2 == 0 else "left"}
            elif route == "alternateturn":
                wanted = {"right" if ((refresh-1)//60) % 2 == 0 else "left"}
            elif route == "alternatewalk":
                wanted = {"up" if ((refresh-1)//60) % 2 == 0 else "down"}
            else:
                wanted = set(route.split("+")) if route != "idle" else set()
            for key in held-wanted:
                gb.button_release(key)
            for key in wanted-held:
                gb.button_press(key)
            held = wanted
            gb.tick(1, True)
            current = int(gb.memory[0xff40]) & 8
            if current != page:
                publications.append(refresh)
                page = current
            current_image = gb.screen.ndarray[:112].tobytes()
            if current_image != image:
                images.append(refresh)
                image = current_image
            q = queue_state(gb) if queue_protocol else None
            if q:
                high_water = max(high_water, q["pending"])
            if refresh % 60 == 0 or refresh == refreshes:
                trace.append({"refresh": refresh, "cpu_cycles": gb._cycles()-start,
                              "position": position(gb), "yaw": int(gb.memory[0xc197]),
                              "mode": int(gb.memory[0xc1a4]), "health": int(gb.memory[0xc19b]), "queue": q})
            if int(gb.memory[0xc1a4]) != 1:
                refreshes = refresh
                break
    finally:
        for key in held:
            gb.button_release(key)
    cycles = gb._cycles()-start
    def longest(events):
        points = [0, *events, refreshes]
        return max(b-a for a, b in zip(points, points[1:]))
    return {"refreshes": refreshes, "requested_refreshes": requested_refreshes,
            "remained_in_play": int(gb.memory[0xc1a4]) == 1, "elapsed_cpu_cycles": cycles,
            "emulated_seconds": refreshes / REFRESH_HZ,
            "world_publications": len(publications),
            "world_fps": len(publications)*REFRESH_HZ/refreshes,
            "changed_lcd_frames": len(images),
            "changed_lcd_fps": len(images)*REFRESH_HZ/refreshes,
            "longest_world_hold_refreshes": longest(publications),
            "longest_lcd_hold_refreshes": longest(images),
            "queue_initial": initial_queue, "queue_high_water": high_water if queue_protocol else None,
            "queue_final": queue_state(gb) if queue_protocol else None,
            "trace": trace}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom", type=Path, required=True)
    p.add_argument("--wad", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--scenes", nargs="+", choices=SCENES, default=list(SCENES))
    p.add_argument("--modes", nargs="+", type=int, choices=(0, 1, 3, 5), default=[1, 0, 3])
    p.add_argument("--routes", nargs="+", default=["right", "left"])
    p.add_argument("--refreshes", type=int, default=900)
    p.add_argument("--readiness-refreshes", type=int, default=180)
    p.add_argument("--queue-protocol", action="store_true")
    p.add_argument("--hidden", action="store_true")
    p.add_argument("--geometry", action="store_true")
    p.add_argument("--silent", action="store_true")
    a = p.parse_args()
    if min(a.refreshes, a.readiness_refreshes) < 1:
        p.error("refresh counts must be positive")
    raw = a.rom.read_bytes()
    report = {"method": __doc__, "rom": str(a.rom.resolve()),
              "rom_sha256": hashlib.sha256(raw).hexdigest(),
              "sound_emulated": not a.silent, "actors_hidden": a.hidden,
              "queue_protocol": a.queue_protocol, "geometry_only": a.geometry, "records": []}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    for scene in a.scenes:
        number, x, y, yaw = SCENES[scene]
        mission = Mission(raw, Wad(a.wad), number)
        for mode in a.modes:
            for route in a.routes:
                cam = Camera(raw, mission, number, sound=not a.silent,
                             readiness_refreshes=a.readiness_refreshes)
                record = {"scene": scene, "mode": mode, "route": route}
                try:
                    gb = cam.view(x-mission.ox, mission.oy-y, yaw, mode,
                                  hidden=range(mission.objects) if a.hidden else (), geometry=a.geometry)
                    if a.hidden:
                        clear_actors(gb)
                    finish_pages(gb)
                    record.update(measure(gb, route, a.refreshes, a.queue_protocol))
                    record["status"] = "measured" if record["remained_in_play"] else "left_play"
                except AssertionError as error:
                    record.update(status="fixture_failed", error=str(error))
                finally:
                    record["readiness"] = cam.last_readiness
                    cam.gb.stop(save=False)
                report["records"].append(record)
                a.output.write_text(json.dumps(report, indent=2)+"\n")
                print(json.dumps(record), flush=True)


if __name__ == "__main__":
    main()
