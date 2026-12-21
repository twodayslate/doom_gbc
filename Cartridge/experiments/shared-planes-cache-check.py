"""Bounded live-sector/cache smoke check on an immutable native ROM.

Uses the same authored interactions and PC destination fixture as the episode
interaction tests. It does not patch cartridge code or initialize mover internals.
A failing report retains the first observed corruption and preceding native calls.
"""
import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
from test_cartridge import position
from test_episode_consistency import Camera, Mission, PC_ACTIONS, Wad, approaches
from test_ledge_visibility import clear_actors, finish_pages

CASES = {"door": (1, 6), "floor": (3, 14), "donut": (2, 20)}
PCM_TRAMPOLINE = bytes([0xea, 0x00, 0x20, 0xc3, 0x00, 0x7c, 0x3e, 0xc1, 0xea, 0x00, 0x20, 0xc9])


def run(rom_path, wad_path, case, frames, symbols_path=None, shoot=False):
    raw = rom_path.read_bytes()
    number, line = CASES[case]
    mission = Mission(raw, Wad(wad_path), number)
    camera = Camera(raw, mission, number)
    pose = next(approaches(mission, mission.records[line]))
    gb = camera.view(*pose, 1, hidden=range(mission.objects))
    clear_actors(gb)
    finish_pages(gb)
    moves = PC_ACTIONS[number, line][1]
    calls = collections.deque(maxlen=120)
    ownership = []
    first_crash = []
    minimum_sp = [gb.register_file.SP]
    symbols = {}
    if symbols_path and symbols_path.exists():
        symbols = {name: int(value, 16) for name, value in re.findall(
            r"^DEF (\S+) 0x([\da-fA-F]+)$", symbols_path.read_text(), re.M)}

    def word(address):
        return int.from_bytes(gb.memory[address:address+2], "little")

    def memory_call(name):
        reg = gb.register_file
        minimum_sp[0] = min(minimum_sp[0], reg.SP)
        sp = reg.SP
        if name == "_memset":
            dst, value, count = word(sp+2), word(sp+4), word(sp+6)
            detail = dict(dst=dst, value=value, count=count)
        elif name == "_memcpy":
            detail = dict(dst=((reg.D << 8) | reg.E), src=((reg.B << 8) | reg.C), count=word(sp+2))
        else:
            detail = dict(dst=word(sp+2), count=word(sp+4), source=((reg.D << 8) | reg.E), offset=((reg.B << 8) | reg.C))
        calls.append(dict(function=name, pc=reg.PC, sp=sp,
                          return_pc=word(sp), svbk=gb.memory[0xff70], **detail))

    def projected(_):
        minimum_sp[0] = min(minimum_sp[0], gb.register_file.SP)
        count = gb.memory[3, 0xae7a]
        # Exclude the live floor classification; cache ownership is geometric.
        records = []
        for i in range(count):
            at = 0xa800+14*i
            records.append(list(gb.memory[3, at:at+12]))
        ownership.append(dict(position=list(position(gb)), records=records,
                              cache=gb.memory[0xcec5]))

    for name in ("_memset", "_memcpy", "_copy_rom"):
        if name in symbols:
            address = symbols[name]
            gb.hook_register(address >> 16, address & 65535, memory_call, name)
    if "_draw_native_columns" in symbols:
        address = symbols["_draw_native_columns"]
        gb.hook_register(address >> 16, address & 65535, projected, None)

    def crash(_):
        reg = gb.register_file
        minimum_sp[0] = min(minimum_sp[0], reg.SP)
        if not first_crash:
            first_crash.append(dict(pc=reg.PC, sp=reg.SP,
                return_pc=word(reg.SP), current_bank=gb.memory[0xff90],
                stack=gb.memory[reg.SP:reg.SP+24]))
    if "___HandleCrash" in symbols:
        address = symbols["___HandleCrash"]
        gb.hook_register(address >> 16, address & 65535, crash, None)

    def snapshot(frame):
        minimum_sp[0] = min(minimum_sp[0], gb.register_file.SP)
        return dict(frame=frame, position=list(position(gb)), mode=gb.memory[0xc1a4],
                    hp=gb.memory[0xc19b], pcm_initialized=gb.memory[0xce5d],
                    pcm_trampoline=bytes(gb.memory[0xce80:0xce8c]).hex(), cache=gb.memory[0xcec5],
                    cached_edges=gb.memory[0xcecb], pc=gb.register_file.PC,
                    sp=gb.register_file.SP,
                    heights=[dict(sector=s, plane=plane,
                        height=int.from_bytes([gb.memory[0xc500+8*s+(plane == "D")]],
                                              "little", signed=True), goal=goal//8)
                        for s, plane, goal, _ in moves],
                    depth=bytes(gb.memory[0xc1b8:0xc208]).hex())

    result = dict(rom=str(rom_path.resolve()), sha256=hashlib.sha256(raw).hexdigest(),
                  case=case, mission=number, line=line, pose=list(pose), trace=[])
    initial = snapshot(-1)
    initial_ammo = gb.memory[0xc19d]
    result["initial"] = initial
    failed = None
    gb.button("b", 7)
    if shoot:
        gb.button_press("a")
    try:
        for frame in range(frames):
            gb.tick(1, True)
            sample = snapshot(frame)
            result["trace"].append(sample)
            if sample["pcm_initialized"] and sample["pcm_trampoline"] != PCM_TRAMPOLINE.hex():
                failed = "Initialized PCM bank-switch trampoline was overwritten"
                break
            if first_crash:
                failed = "Native crash handler was entered"
                break
            if sample["mode"] != 1 or sample["position"] != list(pose[:2]):
                failed = "Interaction corrupted or moved the fixed camera"
                break
        heights = {tuple(row["height"] for row in sample["heights"])
                   for sample in [initial]+result["trace"]}
        result["observed_height_states"] = len(heights)
        if failed is None and len(heights) < 2:
            failed = "Authored interaction did not move its live sector"
        states = {tuple(tuple(record) for record in sample["records"])
                  for sample in ownership}
        result["projected_ownership_states"] = len(states)
        result["projected_calls"] = len(ownership)
        result["projected_cache_states"] = dict(collections.Counter(
            str(sample["cache"]) for sample in ownership))
        if failed is None and len(states) > 1:
            failed = "Fixed-pose projected source ownership changed during sector motion"
        result["geometry_depth_states"] = len({sample["depth"]
                                                for sample in [initial]+result["trace"]})
        result["minimum_observed_sp"] = minimum_sp[0]
        result["first_crash"] = first_crash[0] if first_crash else None
        result["pcm_trampoline_checked"] = any(sample["pcm_initialized"] for sample in result["trace"])
        if failed is None and case == "donut" and not result["pcm_trampoline_checked"]:
            failed = "The multi-mover interaction did not initialize extended PCM mixing"
        result["shooting"] = shoot
        result["ammo_before_after"] = [initial_ammo, gb.memory[0xc19d]]
        if failed is None and shoot and gb.memory[0xc19d] >= initial_ammo:
            failed = "Sustained Attack did not consume ammunition"
        result["native_calls_before_end"] = list(calls)
        result["failure"] = failed
        return result
    finally:
        gb.stop(save=False)


def stationary_check(rom_path, wad_path, symbols_path):
    from test_sprite_visibility import place_actors
    raw = rom_path.read_bytes()
    mission = Mission(raw, Wad(wad_path), 1)
    camera = Camera(raw, mission, 1)
    gb = camera.view(1056-mission.ox, mission.oy+3616, 0, 1,
                     hidden=range(mission.objects))
    clear_actors(gb)
    finish_pages(gb)
    symbols = {name: int(value, 16) for name, value in re.findall(
        r"^DEF (\S+) 0x([\da-fA-F]+)$", symbols_path.read_text(), re.M)}
    projected = []
    minimum_sp = [gb.register_file.SP]
    first_crash = []
    failure = None
    phases = []
    def drawing(_):
        reg = gb.register_file
        minimum_sp[0] = min(minimum_sp[0], reg.SP)
        key = tuple(int.from_bytes(gb.memory[a:a+2], "little") for a in (0xcec6, 0xcec8))
        projected.append(dict(position=list(position(gb)), key=list(key),
                              valid=gb.memory[0xcec5], yaw=gb.memory[0xc197]))
    def crash(_):
        if not first_crash:
            first_crash.append(dict(pc=gb.register_file.PC, sp=gb.register_file.SP))
    for name, callback in (("_draw_native_columns", drawing), ("___HandleCrash", crash)):
        address = symbols[name]
        gb.hook_register(address >> 16, address & 65535, callback, None)
    def tick(count):
        for _ in range(count):
            gb.tick(1, True)
            minimum_sp[0] = min(minimum_sp[0], gb.register_file.SP)
            assert not first_crash and gb.memory[0xc1a4] == 1, "Native crash during stationary/turn/move"
            if gb.memory[0xce5d]:
                assert bytes(gb.memory[0xce80:0xce8c]) == PCM_TRAMPOLINE, "PCM trampoline overwritten"
    def sample(phase):
        phases.append(dict(phase=phase, position=list(position(gb)), yaw=gb.memory[0xc197],
                           snapshot_valid=gb.memory[3, 0xb830], cache_valid=gb.memory[0xcec5],
                           visible_actors=gb.memory[0xc23e],
                           snapshot_hash=hashlib.sha256(bytes(gb.memory[3, 0xb600:0xb830])).hexdigest()))
    try:
        initial_pose = position(gb)
        place_actors(gb, [(64, 0, 20, 20)])
        gb.memory[0xc1a6] = 1
        tick(90)
        sample("stationary actor")
        assert position(gb) == initial_pose, "Actor redraw moved the camera"
        assert gb.memory[0xc23e] >= 1, "The staged actor never reached native projection"
        if gb.memory[3, 0xb830]:
            assert gb.memory[0xcec5] == 0, "Snapshot did not invalidate shared pose storage"
        first_snapshot = phases[-1]["snapshot_hash"]
        place_actors(gb, [(64, 16, 20, 20)])
        tick(90)
        sample("actor moved")
        assert position(gb) == initial_pose, "Stationary actor motion moved the camera"
        assert gb.memory[0xc23e] >= 1, "The moved actor disappeared from native projection"
        if phases[-1]["snapshot_valid"] and phases[-2]["snapshot_valid"]:
            assert phases[-1]["snapshot_hash"] == first_snapshot, "Actor motion polluted the pristine background snapshot"
        before_yaw = gb.memory[0xc197]
        gb.button_press("right")
        tick(45)
        gb.button_release("right")
        sample("turn")
        assert gb.memory[0xc197] != before_yaw, "Turn input did not change heading"
        before_position = position(gb)
        gb.button_press("up")
        tick(60)
        gb.button_release("up")
        sample("move")
        assert position(gb) != before_position, "Movement did not change camera position"
        assert projected and all(row["valid"] == 1 and row["key"] == row["position"] for row in projected), "Renderer consumed a stale pose key"
    except AssertionError as exc:
        failure = str(exc)
    finally:
        gb.stop(save=False)
    return dict(rom=str(rom_path.resolve()), sha256=hashlib.sha256(raw).hexdigest(),
                case="stationary", phases=phases, projected=projected,
                stationary_snapshot_observed=any(row["snapshot_valid"] for row in phases),
                minimum_observed_sp=minimum_sp[0], first_crash=first_crash,
                failure=failure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--symbols", type=Path)
    parser.add_argument("--case", choices=tuple(CASES)+("stationary",), default="donut")
    parser.add_argument("--frames", type=int, default=360)
    parser.add_argument("--shoot", action="store_true", help="Hold Attack through the live mover check")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    symbols = args.symbols or Path(str(args.rom)+".debug/symbols.noi")
    report = stationary_check(args.rom, args.wad, symbols) if args.case == "stationary" else run(args.rom, args.wad, args.case, args.frames, symbols, args.shoot)
    args.report.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({key: report[key] for key in ("case", "failure", "observed_height_states",
        "projected_ownership_states", "projected_calls", "geometry_depth_states", "minimum_observed_sp", "pcm_trampoline_checked", "ammo_before_after") if key in report}))
    assert report["failure"] is None, report["failure"]
