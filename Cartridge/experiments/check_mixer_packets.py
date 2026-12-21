"""Inject known PCM cursors and verify the exact samples written to the Game Boy wave channel."""
import argparse
import csv
from io import BytesIO
from pathlib import Path
import re
import struct

from pyboy import PyBoy


SLOTS = (0xcd00, 0xcd08, *range(0xce10, 0xce40, 8))
ENGINE = Path(__file__).resolve().parents[1] / "plugins/phobos/engine"
DIRECTORY = ENGINE / "include/sound_directory.inc"


def clips(rom):
    directory = re.findall(r"\{(\d+), sfx\d+\+(\d+), (\d+)\}", DIRECTORY.read_text())
    assert len(directory) == 49
    first = bytes(5) + struct.pack("<BHH", 1, 0x4000, int(directory[0][2]))
    positions = []
    start = 0
    while (start := rom.find(first, start)) >= 0:
        positions.append(start)
        start += 1
    for start in positions:
        rows = [struct.unpack_from("<BHH", rom, start+5*i) for i in range(len(directory)+1)]
        if all(bank and 0x4000 <= ptr < ptr+16*n <= 0x8000 and n == int(d[2])
               for (bank, ptr, n), d in zip(rows[1:], directory)):
            return [(bank, ptr-0x4000, n) for bank, ptr, n in rows]
    raise ValueError("Could not locate the sampled sound directory in the ROM")


def check(path):
    rom = path.read_bytes()
    sounds = clips(rom)
    gb = PyBoy(BytesIO(rom), window="null", sound_emulated=True)
    gb.set_emulation_speed(0)
    cases = [(count, gain, phase) for count in range(1, 9)
             for gain in range(1, 9) for phase in range(49)]
    completed = 0
    expected = None
    next_cursors = []
    elapsed = {n: [] for n in range(1, 9)}
    start_cycle = 0
    # The uploader turns off channel 3 and writes the 16 wave RAM bytes. Test
    # after the final write, while all bytes are directly readable on a CGB.
    upload = bytes.fromhex("af e01a") + b"".join(bytes((0x2a, 0xe0, r)) for r in range(0x30, 0x40))
    signature = upload + bytes.fromhex("3e80 e01a 3e87 e01e e1 d1 c1 f1 d9")
    assert rom[:0x4000].count(signature) == 1

    def prepare(_):
        nonlocal expected, start_cycle
        if completed == len(cases):
            return
        assert expected is None, f"Timer skipped packet {completed}"
        n, gain, phase = cases[completed]
        rows = []
        next_cursors.clear()
        for addr in SLOTS:
            gb.memory[addr] = 0
        extended = bool(phase % 2)
        for j in range(n):
            slot = (phase + 3*j) % 8
            addr = SLOTS[slot]
            effect = 1 + (phase + 19*j) % 49
            if j == 1 and phase % 3 == 0:
                effect = 45
            bank, base, length = sounds[effect]
            # Include the final sample block and arbitrary clip/page boundaries.
            offset = length-1 if (j+phase) % 9 == 0 else (phase*157 + gain*47 + j*83) % length
            ptr = 0x4000 + base + offset*16
            remaining = length-offset
            volume = 1 + (gain-1 + j*(phase%4)) % 8
            extended |= slot >= 2 or volume != 8
            gb.memory[addr:addr+6] = struct.pack("<BHHB", bank, ptr, remaining, effect)
            gb.memory[0xce50+slot] = volume
            next_cursors.append((addr, 0 if remaining==1 else bank, (ptr+16)&65535, remaining-1))
            at = (256 + bank)*16384 + ptr-0x4000
            rows.append([8+round((v-8)*volume/8) for b in rom[at:at+16] for v in (b>>4,b&15)])
        gb.memory[0xce58] = int(extended)
        if n == 1:
            mixed = rows[0]
        elif n == 2:
            mixed = [(a+b)//2 for a,b in zip(*rows)]
        else:
            mixed = [max(0, min(15, 8 + (sum(vals)-8*n)//2)) for vals in zip(*rows)]
        expected = bytes((a<<4)|b for a,b in zip(mixed[::2], mixed[1::2]))
        start_cycle = gb._cycles()

    def verify(_):
        nonlocal completed, expected
        if expected is None:
            return
        numbers = cases[completed]
        observed = bytes(gb.memory[0xff30:0xff40])
        assert expected == observed, (numbers, expected.hex(), observed.hex())
        for addr, *wanted in next_cursors:
            actual = struct.unpack("<BHH", bytes(gb.memory[addr:addr+5]))
            assert actual == tuple(wanted), (numbers, hex(addr), actual, wanted)
        elapsed[numbers[0]].append(gb._cycles()-start_cycle)
        completed += 1
        expected = None

    try:
        gb.tick(180, False, True)
        gb.button("start", 6)
        gb.tick(160, False, True)
        assert gb.memory[0xc1a4] == 1
        # PyBoy reports exceptions from native hook callbacks as unraisable.
        # Return the first failure to the outer test immediately after a tick.
        failures = []
        def checked(callback):
            def run(context):
                if not failures:
                    try:
                        callback(context)
                    except Exception as exc:
                        failures.append(exc)
            return run
        gb.hook_register(0, 0x50, checked(prepare), None)
        gb.hook_register(0, rom.index(signature) + len(upload), checked(verify), None)
        for _ in range(700):
            gb.tick(1, False, True)
            if failures:
                raise failures[0]
            if completed == len(cases):
                break
        assert completed == len(cases), completed
    finally:
        gb.stop(save=False)
    return elapsed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with args.output.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(("voices", "packets_verified", "mean_timer_entry_to_last_wave_write_cycles"))
        for voices, values in check(args.rom).items():
            out.writerow((voices, len(values), round(sum(values)/len(values), 1)))
