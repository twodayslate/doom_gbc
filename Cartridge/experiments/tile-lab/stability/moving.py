"""Supplement the guarded native cache with exact views from two live walks."""

import struct
from collections import defaultdict

import depth
import expand
import numpy as np
import steady
import strips
import window
from measure90 import VIEW_SHARED, camera, measure
from native_maps import OUT
from trial import expanded

STARTS = ((1856, 1616, 192), (1205, 1232, 128))
# 256 bucket pointers, one count per bucket, then 16 bytes per entry.
CAPACITY = (expand.GUARDS - expand.DIRECTORY - 768) // 16


def trace(data, start, extras=None):
    """Record uncached draws at the return from draw_shared_tiles."""
    c = camera(data)
    observed = {}
    errors = []
    hits = []
    try:
        gb = c.view(*start, VIEW_SHARED)
        m = gb.memory

        def see(hit):
            try:
                key, state, _, payload = depth.snapshot(gb, wide=True)
                grid = window.read_origin(gb)
                tag = (key, grid)
                light = m[0xD218]
                assert light == (0, 0, 2, 1)[m[0xC500 + key[5] * 8 + 7] & 3]
                row = (state, payload, light)
                if hit:
                    hits.append(tag)
                    if extras is not None and tag in extras:
                        assert extras[tag] == row
                    else:
                        assert grid == window.origin(*struct.unpack_from("<HH", key))
                else:
                    assert observed.setdefault(tag, row) == row
                    assert extras is None or tag not in extras
            except (ValueError, AssertionError, IndexError) as err:
                errors.append(err)

        gb.hook_register(249, 0x403A, see, False)
        gb.hook_register(249, strips.CHECKED, see, True)
        timing = measure(gb, ["up"], 300)
        if errors:
            raise errors[0]
        assert not timing["overflow"] and timing["frames"] == 300
        return observed, hits
    finally:
        c.gb.stop(save=False)


def encode(rows, extras):
    """Reserve distinct host IDs and restore the native buckets after packing."""
    records = dict(rows)
    with np.load(OUT / "live.npz") as d:
        frames = list(d["maps"])
        lights = dict(zip(rows, d["lights"], strict=True))
    stamps = {}
    for (key, grid), (state, payload, level) in extras.items():
        assert key[7] == state[9]
        token = next(
            key[:7] + bytes([i])
            for i in range(256)
            if key[:7] + bytes([i]) not in records
        )
        stamps[token] = (key, grid)
        records[token] = (state, payload[:-560])
        frames.append(np.frombuffer(payload[-560:], "u1").reshape(2, 14, 20))
        lights[token] = level
    data, stats = expand.build(records, np.array(frames), wet=True)
    buf = bytearray(data)
    steady.install(buf, lights)
    index = defaultdict(list)
    base = window.BASE
    seen = set()
    # Each temporary token has already been assigned the correct geometry,
    # map, light and height pointers. Restore the original ceiling in the
    # bucket hash and store the observed grid in the redundant eighth byte.
    for slot in range(256):
        ptr = struct.unpack_from("<H", buf, base + expand.DIRECTORY + 2 * slot)[0]
        if not ptr:
            continue
        for j in range(buf[base + ptr]):
            pos = base + ptr + 1 + 16 * j
            token = bytes(buf[pos : pos + 8])
            key, grid = stamps.get(token, (token, None))
            x, y = struct.unpack_from("<HH", key)
            wire = key[:7] + bytes([window._checked_guard(x, y, grid)])
            dest = key[0] ^ key[2] ^ key[4] ^ key[7]
            assert (dest, wire) not in seen
            seen.add((dest, wire))
            addr = base + struct.unpack_from("<H", buf, pos + 14)[0]
            assert buf[addr : addr + 170] == records[token][0]
            index[dest].append(wire + buf[pos + 8 : pos + 16])
    assert len(seen) == len(records)
    directory = bytearray(512)
    for slot, entries in index.items():
        struct.pack_into("<H", directory, 2 * slot, expand.DIRECTORY + len(directory))
        directory.append(len(entries))
        directory.extend(b"".join(entries))
    assert len(directory) <= expand.GUARDS - expand.DIRECTORY
    off = base + expand.DIRECTORY
    buf[off : off + len(directory)] = directory
    old, new = window._search()
    off = base + expand.SEARCH
    assert buf[off : off + len(old)] == old
    buf[off : off + len(new)] = new
    buf[334:336] = bytes(2)
    buf[334:336] = (sum(buf) & 65535).to_bytes(2, "big")
    return bytes(buf), stats


def build():
    """Use 21 slots per walk. The second through fourth passes retain actual
    hits and refill the remaining slots from uncached draws at the new speed.
    """
    rows, _ = expanded()
    data = (OUT / "steady.gbc").read_bytes()
    extras = {}
    quota = (CAPACITY - len(rows)) // len(STARTS)
    assert quota == 21
    for _ in range(4):
        selected = {}
        for start in STARTS:
            missing, hits = trace(data, start, extras)
            keep = {k: extras[k] for k in hits if k in extras}
            for key, value in missing.items():
                if len(keep) >= quota:
                    break
                keep[key] = value
            selected.update(keep)
        extras = selected
        assert len(rows) + len(extras) == CAPACITY
        data, stats = encode(rows, extras)
    (OUT / "moving.gbc").write_bytes(data)
    return data, rows, extras, stats


def verify(data, extras):
    """Exercise every learned entry, including those skipped at the new speed.
    At reader entry supply the origin and interpolated eye from the walk.
    Restore the fresh camera at the decoder return before gameplay resumes.
    """
    c = camera(data)
    gb = c.gb
    m = gb.memory
    checked = []
    errors = []
    saved = []

    def before(_):
        saved.append((bytes(m[0xC186:0xC18A]), m[0xC2D9]))
        m[0xC186:0xC18A] = struct.pack("<hh", *grid)
        m[0xC2D9] = key[6]

    def after(_):
        try:
            k, state, _, payload = depth.snapshot(gb, wide=True)
            assert k == key and window.read_origin(gb) == grid
            assert (state, payload, m[0xD218]) == extras[key, grid]
            checked.append((key, grid))
        except (AssertionError, IndexError, KeyError) as err:
            errors.append(err)
        finally:
            old, eye = saved.pop()
            m[0xC186:0xC18A] = old
            m[0xC2D9] = eye

    try:
        gb.hook_register(*depth.ENTRY, before, None)
        gb.hook_register(249, strips.CHECKED, after, None)
        for key, grid in extras:
            c.view(*struct.unpack_from("<HHB", key), VIEW_SHARED)
            if errors:
                raise errors[0]
            assert not saved and (key, grid) in checked, (key, grid)
    finally:
        gb.stop(save=False)
    print("verified", len(checked), "decoder returns for", len(extras), "moving views")
    for start in STARTS:
        trace(data, start, extras)
    return len(checked)


if __name__ == "__main__":
    import checks

    data, rows, extras, stats = build()
    verify(data, extras)
    print("walks", window.verify_motion(data, rows, extras))
    checks.verify(data, rows, np.load(OUT / "live.npz")["maps"])
