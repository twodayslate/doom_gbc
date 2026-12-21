"""Drive the six weapon changes. Read the packed pose data and live CGB OAM."""

from pathlib import Path
import sys, struct, re, itertools, io, json
from pyboy import PyBoy
from command_history import symbols_for


def heights_from_rom(data):
    header = (
        Path("plugins/phobos/engine/include/episode.inc")
        .read_text()
        .split("const Rom guns[]=", 1)[1]
        .split(";", 1)[0]
    )
    offsets = list(map(int, re.findall(r"weapon_art\+(\d+)", header)))
    heights = []
    for index in range(6):
        base = 256 * 16384 + offsets[index * 8]
        n = data[base]
        assert n > 0 and data[base + 2 + 33 * n] == n
        strips = list(
            struct.iter_unpack("<bbBB", data[base + 3 + 33 * n : base + 3 + 37 * n])
        )
        heights.append(16 - min(y for _, y, _, _ in strips))
    return heights


def longest_blank(rows):
    return max([len(list(g)) for key, g in itertools.groupby(rows) if not key] or [0])


def run(rom, baseline=False, output=None):
    data = rom.read_bytes()
    heights = heights_from_rom(data)
    print("Ready heights", heights, flush=True)
    gb = PyBoy(io.BytesIO(data), window="null", cgb=True, sound_emulated=True)
    gb.set_emulation_speed(0)
    mem = gb.memory
    trace = []

    def observe(_):
        trace.append((mem[0xC198], mem[0xCD60], mem[0xCD67], mem[0xCD68]))

    def present():
        # Gun strips are drawn first, in one of two 40-tile regions in bank 0.
        y, x, tile, attr = mem[0xFE00:0xFE04]
        return (
            0 < y < 128
            and 0 < x < 168
            and (tile < 40 or 48 <= tile < 88)
            and not attr & 8
        )

    res = []
    try:
        gb.tick(180, False)
        s = symbols_for(rom)["_game_tick"]
        gb.hook_register(s >> 16, s & 65535, observe, None)
        gb.button("start", 6)
        gb.tick(350, True)
        assert mem[0xC1A4] == 1 and mem[0xCD60] == 0 and mem[0xC198] == 1 and present()
        initial = next((row for row in trace if row[1] == 3), None)
        print("Initial pose", initial, flush=True)
        if not baseline:
            assert initial == (1, 3, 16, heights[1])
        # Give the player every weapon while leaving the input and simulation intact.
        mem[0xC199] = 63
        mem[0xC19D:0xC1A0] = [80, 45, 10]
        for a in (1, 2, 3, 4, 5, 0):
            assert mem[0xC198] == a
            b = (a + 1) % 6
            trace.clear()
            gb.button("select", 6)
            visible = []
            for frame in range(90):
                gb.tick(1, True)
                visible.append(present())
                if output is not None:
                    output.write(gb.screen.ndarray.tobytes())
            transition = [r for r in trace if r[1] in (2, 3)]
            expected = [(a, 2, i) for i in range(1, 16)] + [
                (b, 3, i) for i in range(16, 0, -1)
            ]
            assert [r[:3] for r in transition] == expected, (a, transition)
            assert trace[-1] == (b, 0, 0, 0) and visible[0] and visible[-1]
            hidden = sum(drop >= heights[w] for w, mode, i, drop in transition)
            hold = longest_blank(visible)
            print(
                a,
                "to",
                b,
                "fully lowered ticks",
                hidden,
                "longest absence in LCD refreshes",
                hold,
                flush=True,
            )
            res.append(dict(old=a, new=b, hidden_ticks=hidden, absent_refreshes=hold))
            if not baseline:
                assert all(
                    drop == (heights[w] * i + 8) // 16
                    for w, mode, i, drop in transition
                )
                assert hidden == 1
                assert hold <= 8, (a, hold, visible)
        return res
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]), "--baseline" in sys.argv)))
