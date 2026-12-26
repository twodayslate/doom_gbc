"""Check each decoded record and every selected 2bpp pattern before sprite composition."""

import sys
from check import sample, crossovers, shutter, run
from project import OUT
from pack import NAMES, Layout


def check(name):
    seen = set()

    def refine(r, record, ref, result):
        assert bytes(r[0xD700 : 0xD700 + record.size]) == record.tobytes()
        if record.shape[1] == 4:
            return
        first = 124 if r[0xFF40] & 8 else 120
        winners = {}
        for score, lo, hi, dst in record[:, 4:].tolist():
            if score and score > winners.get(lo % 4, (0, 0))[0]:
                winners[lo % 4] = (score, lo + hi * 256)
        for slot, (_, key) in winners.items():
            seen.add(key)
            a = 0x9000 + 16 * (first + slot)
            got = bytes(r[1, a : a + 16])
            want = bytes(ref["library"][key])
            assert got == want, (slot, key, a, got.hex(), want.hex())
            if name != "Library":
                tag = 0x9770 + 2 * (first + slot - 120)
                assert bytes(r[1, tag : tag + 2]) == key.to_bytes(2, "little")
        for x, (score, lo, hi, dst) in enumerate(record[:, 4:].tolist()):
            if not score or winners[lo % 4][1] != lo + hi * 256:
                continue
            for i, value in [(x, first + lo % 4), (x + 20, dst & 15)]:
                col = bytearray(result[i])
                col[dst // 16] = value
                result[i] = bytes(col)

    sample(name, refine, Layout(name).regions)
    print(name, len(seen), "distinct IDs with verified VRAM bytes", flush=True)
    crossovers(name)
    shutter(name)
    run(OUT / (name + ".gbc"))


if __name__ == "__main__":
    for name in sys.argv[1:] or NAMES:
        check(name)
