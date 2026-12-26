"""Free-look and renderer switching checks for the interactive desktop player."""

import argparse
import io
from pathlib import Path
import sys

from pyboy import PyBoy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/tile-lab"))
from play import LiveHangar, VIEW_SHARED  # noqa: E402


def check(rom, wad):
    live = LiveHangar(rom, wad, Path(str(rom) + ".debug/symbols.noi"))
    for mission in range(1, 9):
        live.draw({0xC196: mission, 0xC2FF: VIEW_SHARED})
    gb = PyBoy(
        io.BytesIO(rom.read_bytes()), window="null", cgb=True, sound_emulated=True
    )
    gb.set_emulation_speed(0)
    r = gb.memory
    bank, a = live.lighting
    initial = bytes(r[bank, a : a + 24])

    def tick(n):
        for _ in range(n):
            assert live.tick(gb)

    def press(key, n):
        gb.button(key, delay=9)
        tick(n)

    try:
        live.attach(gb)
        tick(240)
        assert r[0xC2FF] == VIEW_SHARED
        press("start", 240)
        assert live.draws and r[0xC1A4] == 1
        assert (
            initial != initial[:8] * 3 and bytes(r[bank, a : a + 24]) == initial[:8] * 3
        )
        start = bytes(r[0xC182:0xC186])
        gb.button("right", delay=24)
        gb.button("a", delay=20)
        tick(60)
        assert r[0xC197] != 192 and r[0xC19D] < 50
        gb.button("up", delay=68)
        tick(95)
        assert bytes(r[0xC182:0xC186]) != start and live.projector.extra > 5
        press("start", 245)
        press("a", 60)
        assert r[0xC2FF] == 7
        count = live.draws
        press("start", 250)
        press("left", 60)
        assert r[0xC1A4] == 1 and count == live.draws
        assert bytes(r[bank, a : a + 24]) == initial
        print(
            f"{count} assisted draws, {live.projector.extra} distinct views, native lighting restored"
        )
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    check(**vars(parser.parse_args()))
