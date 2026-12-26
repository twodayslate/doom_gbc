"""Tie exact depth snapshots and compressed neighboring maps to one guard."""

from functools import lru_cache
import struct
import delta
import depth
from depth import PAGE, ROM, VIEW_SHARED, OUT, camera

DIRECTORY = 498 * PAGE + 0x1000


@lru_cache(maxsize=1)
def records():
    stock = ROM.read_bytes()
    c = camera(stock)
    rows = {}

    def before(_):
        key, state, _, payload = depth.snapshot(c.gb)
        # No duplicate 20x14x2 background map. Retain the step stacks.
        item = (state, payload[:-560])
        existing = rows.setdefault(key, item)
        assert existing == item

    try:
        c.gb.hook_register(249, 0x4000, before, None)
        for (x, y, yaw, zone, eye), state in delta.poses(stock):
            c.view(x, y, yaw, VIEW_SHARED, opened=(4,) if state[9] else ())
            key = struct.pack("<HHBBBB", x, y, yaw, zone, eye, state[9])
            assert rows[key][0] == state
    finally:
        c.gb.stop(save=False)
    return rows


def apply(buf):
    assert buf[249 * PAGE : 249 * PAGE + 3] == struct.pack("<BH", 0xC3, delta.ENTRY)
    old = buf[DIRECTORY : DIRECTORY + 8192]
    pointers = {
        bytes(row[:8]): bytes(row[8:11])
        for i in range(0, 8192, 16)
        if (row := old[i : i + 16])[8]
    }
    rows = records()
    assert len(rows) == 324 and pointers.keys() == rows.keys()
    depth.patch(buf, paired=True)
    current = dict(depth.GAPS)
    states = {}
    buckets = {}
    for key, (state, payload) in sorted(
        rows.items(), key=lambda pair: -len(pair[1][1])
    ):
        _, bank = min(
            (PAGE - start - len(payload), k)
            for k, start in current.items()
            if start + len(payload) <= PAGE
        )
        addr = PAGE + current[bank]
        depth.insert(buf, bank, addr, payload)
        current[bank] += len(payload)
        states.setdefault(state, 0x7000 + len(states) * 170)
        slot = key[0] ^ key[2] ^ key[4] ^ key[7]
        buckets.setdefault(slot, []).append(
            key
            + struct.pack("<BH", bank - 256, addr)
            + pointers[key]
            + struct.pack("<H", states[state])
        )
    index = bytearray(512)
    for slot, bucket in buckets.items():
        struct.pack_into("<H", index, 2 * slot, 0x5000 + len(index))
        index.append(len(bucket))
        index.extend(b"".join(bucket))
    assert len(index) <= 8192 and len(states) == 2
    buf[DIRECTORY : DIRECTORY + 8192] = index.ljust(8192, b"\xff")
    for state, addr in states.items():
        i = 497 * PAGE + addr
        buf[i : i + 170] = state
    entries = sum(current[i] - depth.GAPS[i] for i in current)
    print(
        "paired",
        len(rows),
        "views,",
        entries,
        "payload,",
        len(index),
        "index,",
        len(states) * 170,
        "guard bytes",
    )
    return list(rows)


if __name__ == "__main__":
    b = bytearray((OUT / "C.gbc").read_bytes())
    apply(b)
    b[334:336] = bytes(2)
    b[334:336] = (sum(b) & 65535).to_bytes(2, "big")
    (OUT / "paired.gbc").write_bytes(b)
