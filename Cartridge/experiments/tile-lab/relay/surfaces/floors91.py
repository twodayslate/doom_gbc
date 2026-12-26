"""Fit the 32 projected floor datasets against actual atlas seam shapes.

Rebuild only the four floor rows in each 160-byte pose. The deck is shared
by Shared Tiles and Textured Play. Selection, geometry, ceiling codes, VRAM
tiles, obstacle clipping and liquid boundaries use the existing engine.
"""

from functools import lru_cache
import numpy as np
from compile_relay import checksum, PAGE
from deck import project_deck
from encode import variants
from native import pixels
from shared import SLOTS

# Floor ID 1 is a blank slab. 15..28 are the fourteen joint patterns.
CODES = np.array([1, *[i + 32 * f for i in range(15, 29) for f in range(4)]], "u1")
DECK = 118 * PAGE + 0x1200


def _masks(rom):
    atlas = variants(pixels(np.frombuffer(rom, "u1", 3840, 498 * PAGE)))
    pairs = np.frombuffer(rom, "u1", 512, DECK).reshape(2, 128, 2)
    masks = []
    for page, light in zip(pairs, (2, 1), strict=True):
        indices = [
            SLOTS.index((a & 8, t)) + 240 * (int(a) >> 5) for t, a in page[CODES]
        ]
        masks.append(light - atlas[indices])
    assert np.array_equal(*masks) and masks[0].max() == 1 and not masks[0][0].any()
    return masks[0]


def _distance():
    # Pixel centers in the bottom 32 rows. Invert the same pinhole projection
    # as tools/deck.py and find the nearest 64-unit joint on each world axis.
    angle = np.arange(64)[:, None, None, None] * np.pi / 64
    phase = np.arange(32)[None, :, None, None]
    cs, sn = np.cos(angle), np.sin(angle)
    u, v = (phase % 8) * 8, (phase // 8) * 16
    x = np.arange(160) - 79.5
    y = np.arange(32)[:, None] + 24.5
    k = 41 * 4 / 3

    def seam(position, forward, right):
        n = k * (80 * forward + x * right)
        g = np.rint((position + n / y) / 64) * 64 - position
        return np.abs(n - g * y) / np.maximum(1e-9, np.hypot(k * right, g))

    d = np.minimum(seam(u, cs, -sn), seam(v, sn, cs))
    # Round to 1/256 pixel and cap at two pixels before all cost comparisons.
    return (
        np.rint(np.minimum(2, d) * 256)
        .astype("i2")
        .reshape(64, 32, 4, 8, 20, 8)
        .transpose(0, 1, 2, 4, 3, 5)
        .reshape(-1, 64)
    )


def _stray(a, b):
    # A joint may move one pixel in either direction across a tile edge.
    neighbor = b.copy()
    neighbor[:, 1:] |= b[:, :-1]
    neighbor[:, :-1] |= b[:, 1:]
    return a.astype("i4") @ (~neighbor).astype("i4").T


def _fit(distance, masks, radius, penalty):
    # Every product and sum is an exactly representable integer in float32.
    target = np.clip(radius - distance, 0, 256)
    base = ((256 - 2 * target).astype("f") @ masks.astype("f").T).astype("i4")
    # Fix tie-breaking even on machines with different partition algorithms.
    ranked = base * 64 + np.arange(len(CODES), dtype="i4")
    choices = np.argpartition(ranked, 6, axis=1)[:, :7]
    choices.sort(axis=1)
    choices = np.column_stack((choices, np.zeros(len(choices), "i4")))
    local = np.take_along_axis(base, choices, 1)
    best = base.argmin(1)
    links = []
    for axis, step in ((1, 20), (2, 1)):
        p = masks.reshape(-1, 8, 8)
        first = np.take(p, 0, axis).astype(bool)
        last = np.take(p, 7, axis).astype(bool)
        links.append((step, (_stray(last, first) + _stray(first, last).T) * penalty))
    # Alternating checkerboard updates let each cell see its four neighbors.
    # Never compare opposite sides of a frame or different camera phases.
    ids = np.arange(len(best))
    for _ in range(2):
        for parity in (0, 1):
            a = ids[(ids % 20 + ids // 20) % 2 == parity]
            scores = local[a].copy()
            for step, loss in links:
                span = 20 if step == 1 else 4
                for direction in (-1, 1):
                    inside = a // step % span != (0 if direction < 0 else span - 1)
                    i = a[inside]
                    matrix = loss if direction > 0 else loss.T
                    scores[inside] += matrix[
                        choices[i], best[i + direction * step, None]
                    ]
            best[a] = choices[a, scores.argmin(1)]
    return CODES[best].reshape(32, 64, 80)


@lru_cache(maxsize=2)
def _cached(masks, radius, penalty):
    return _fit(
        _distance(), np.frombuffer(masks, "u1").reshape(-1, 64), radius, penalty
    )


def apply(rom: bytes, *, radius=343, penalty=230) -> bytes:
    """Rewrite intact deck blocks, preserving the lookup header and ceiling."""
    if not __debug__:
        raise RuntimeError("Enable assertions when linking")
    selected = _cached(_masks(rom).tobytes(), radius, penalty)
    out = bytearray(rom)
    _, blocks = project_deck()
    for block, codes in zip(blocks, selected, strict=True):
        pos = rom.index(block)
        assert pos % PAGE == 0 and rom.count(block) == 1
        words = np.frombuffer(out, "u1", 10240, pos + 128).reshape(64, 160)
        assert np.isin(words[:, 80:], CODES).all()
        words[:, 80:] = codes
    return checksum(out)


def audit(before, after):
    """Count unpaired contacts across all internal seams in all 2,048 decks."""
    from native import projected

    _, blocks = project_deck()
    starts = [before.index(block) + 128 for block in blocks]
    target = _distance() < 0.73 * 256
    shared = _masks(before)
    assert np.array_equal(shared, _masks(after))
    # Textured Play uses the same source code bytes but leaves four rivets.
    full = variants(projected()[1, 227:256].reshape(29, 64))
    keys = CODES.astype("i4")
    textured = 1 - full[(keys & 31) + (keys >> 5) * 29]
    for title, patterns in (("shared", shared), ("textured", textured)):
        lookup = np.full((128, 64), -1, "i1")
        lookup[CODES] = patterns
        for label, rom in (("before", before), ("after", after)):
            codes = np.stack(
                [np.frombuffer(rom, "u1", 10240, p).reshape(64, 160) for p in starts]
            )
            if label == "before":
                ceilings = codes[:, :, :80].copy()
            else:
                assert np.array_equal(ceilings, codes[:, :, :80])
            pixels = lookup[codes[:, :, 80:]].reshape(-1, 64)
            assert pixels.min() >= 0
            image = (
                pixels.reshape(2048, 4, 20, 8, 8)
                .transpose(0, 1, 3, 2, 4)
                .reshape(2048, 32, 160)
                .astype(bool)
            )
            orphaned = contacts = 0
            for view in (image, image.transpose(0, 2, 1)):
                left, right = view[:, :, 7:-1:8], view[:, :, 8::8]
                for a, b in ((left, right), (right, left)):
                    bridge = b.copy()
                    bridge[:, 1:] |= b[:, :-1]
                    bridge[:, :-1] |= b[:, 1:]
                    contacts += int(a.sum())
                    orphaned += int((a & ~bridge).sum())
            yield dict(
                mode=title,
                trial=label,
                contacts=contacts,
                unmatched=orphaned,
                unmatched_pct=round(100 * orphaned / contacts, 4),
                seam_match_pct=round(100 * float((pixels == target).mean()), 4),
                seam_ink_pct=round(100 * float(pixels.mean()), 4),
            )


if __name__ == "__main__":
    from pathlib import Path

    before = Path("build/shared-v90/columns/w20.gbc").read_bytes()
    for row in audit(before, apply(before)):
        print(row)
