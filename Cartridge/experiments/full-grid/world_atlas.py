"""Pack each 360-degree view and its changing door arcs in one MBC5 bank."""

import numpy as np
from grid import OUT, DOORS, DIRECTORY, pos_grid, m
import fine_grid


def word(v):
    return int(v).to_bytes(2, "little")


def tile_index(u):
    assert u.max() < 4096
    return (
        u.astype("u1").tobytes()
        + ((u[::2] >> 8) | ((u[1::2] >> 4) & 240)).astype("u1").tobytes()
    )


def arc(a, b):
    ix = np.flatnonzero(a != b)
    if not len(ix):
        return 0, b""
    gaps = np.diff(np.r_[ix, ix[0] + 64])
    start = int(ix[(gaps.argmax() + 1) % len(ix)])
    ids = (start + np.arange(65 - gaps.max())) % 64
    return start, b[ids].astype("<u2").tobytes()


def blocks(a, radius):
    w = np.load(OUT / "world-rays.npz")
    points, groups = pos_grid(int(w["trim"]))
    assert np.array_equal(w["points"], points)
    masks = w["mask"]
    changes = w["changes"]
    # The router counts the three mutually visible shutters as one
    # cluster. Verify the remaining door really is optically isolated.
    assert not np.any((changes[:, 1] == 1) & (changes[:, 2] != 1))
    assert not np.any((changes[:, 1] != 1) & (changes[:, 2] & 1))
    overrides = {
        (int(i), int(f), int(h)): j + len(points)
        for j, (i, f, _, h) in enumerate(changes)
    }
    ix = a["index"]
    distance = {}
    for k, d in enumerate(DOORS):
        xy = np.argwhere(m.grid == d)[:, ::-1] * 16 + 8
        distance[1 << k] = np.min(
            np.linalg.norm(points[:, None, :2] - xy[None, :, :], axis=2), axis=1
        )
    for first, n, locations in groups:
        ids = list(range(first, first + (4 if n == 8 else 1)))
        mask = int(np.bitwise_or.reduce(masks[ids]))
        doors = [1 << k for k in range(4) if mask & (1 << k)]
        assert len(doors) <= 2
        near = (
            len(doors) == 1
            and max(distance[mask][ids]) <= radius
            and all((i, mask, 1) in overrides for i in ids)
        )
        variants = [(f, 8) for f in doors]
        if near:
            variants.extend((mask, h) for h in range(1, 8))
        flag = mask + 128 * (n == 8) + 64 * near + 16 * (len(doors) == 2)
        payload = bytearray()
        patches = []
        for i in ids:
            payload += tile_index(ix[i])
            for f, h in variants:
                j = overrides.get((i, f, h), i)
                start, encoded = arc(ix[i], ix[j])
                if encoded:
                    patches.append((len(payload) + 2, encoded))
                payload += bytes([start, len(encoded) // 2, 0, 0])
        refs = {}
        reloc = []
        for offset, encoded in patches:
            if encoded not in refs:
                refs[encoded] = len(payload)
                payload += encoded
            reloc.append((offset, refs[encoded]))
        yield payload, reloc, locations, flag


def install(a, put, radius, *, prefix=None, descriptor=None):
    put(305, 0x4000, a["records"].tobytes())
    pools = {}
    # The original layout required 512-byte slots in large empty tails.
    # Use also smaller tails, with a 128-byte guard and page alignment.
    for bank in range(257, 512):
        if bank == 305:
            continue
        raw = fine_grid.raw[bank * 16384 : (bank + 1) * 16384]
        used = len(raw.rstrip(b"\xff"))
        lo = 0x4000 + ((used + 383) & ~255) if used else 0x4000
        if bank in fine_grid.DATA_BANKS:
            lo = 0x4000
        elif lo < 0x8000:
            assert all(
                (a & 65535) < lo for a in fine_grid.sym.values() if a >> 16 == bank
            )
        if lo < 0x8000:
            pools[bank] = lo
    if prefix:
        prefix(put, pools)
    available = sum(0x8000 - i for i in pools.values())
    directory = bytearray(37 * 23 * 2)
    tiles = {}
    for r, c in DIRECTORY.tolist():
        b = min((b for b in pools if pools[b] <= 0x7F00), key=pools.get)
        offset = pools[b]
        pools[b] += 256
        j = (r * 37 + c) * 2
        directory[j : j + 2] = bytes([b - 256, offset >> 8])
        tiles[r, c] = (b, offset, bytearray(256))
    put(255, 0x5C00, directory)
    plans = sorted(blocks(a, radius), key=lambda p: -len(p[0]))
    used = sum(len(p[0]) for p in plans) + len(tiles) * 256
    print(
        "radius",
        radius,
        "used",
        used,
        "free",
        available - used,
        "near groups",
        sum(bool(p[3] & 64) for p in plans),
        flush=True,
    )
    if used > available:
        return False
    for payload, reloc, locations, flag in plans:
        best = max(
            (b for b in pools if pools[b] + len(payload) <= 0x8000),
            key=pools.get,
            default=None,
        )
        if best is None:
            return False
        addr = pools[best]
        pools[best] += len(payload)
        for site, dest in reloc:
            payload[site : site + 2] = word(addr + dest)
        put(best, addr, payload)
        desc = bytes([best - 256]) + word(addr) + bytes([flag])
        if descriptor:
            desc = descriptor(desc, locations)
        for y, x in locations:
            tile = tiles[y // 8, x // 8][2]
            offset = (y % 8 * 8 + x % 8) * 4
            tile[offset : offset + 4] = desc
    for b, addr, data in tiles.values():
        put(b, addr, data)
    return True


if __name__ == "__main__":
    a = dict(np.load(OUT / "world-centers.npz"))
    for radius in [84, 64, 56, 48, 40, 0]:
        print(install(a, lambda *args: None, radius))
