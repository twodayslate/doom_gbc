"""Probe the signed displacement limits and grazing contacts of both unit slopes."""

from argparse import ArgumentParser
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import pack

from columns102 import save
import verifyfoot105 as foot


def cases():
    offsets = (
        -32768,
        -32767,
        -16385,
        -16384,
        -16383,
        -200,
        -32,
        -31,
        -1,
        0,
        1,
        31,
        32,
        200,
        16382,
        16383,
        16384,
        32766,
        32767,
    )
    sides = (-33, -32, -31, -1, 0, 1, 31, 32, 33)
    for ny in (-1, 1):
        # Include large cancelling displacements just inside and outside
        # the radius even when the two coordinates are far from the anchor.
        pairs = set(product(offsets, repeat=2))
        for dx, side in product(offsets, sides):
            dy = ny * (side - dx)
            if -32768 <= dy < 32768:
                pairs.add((dx, dy))
        for dx, dy in sorted(pairs):
            # The fast path tests anchor minus destination. The reference
            # below uses the original signed displacements at full precision.
            short = all(-16384 <= -d < 16384 for d in (dx, dy))
            kind = f"ny{ny:+d}-{'short' if short else 'fallback'}"
            distance = abs(dx + ny * dy)
            for solid in (0, 1):
                # A broad box forces the narrow collision test. Wrapping
                # the anchors reproduces the engine's 16-bit subtraction.
                line = pack(
                    "<4BHHhh3B",
                    0,
                    191,
                    0,
                    191,
                    (foot.X - dx) & 65535,
                    (foot.Y - dy) & 65535,
                    1,
                    ny,
                    foot.FRONT,
                    foot.BACK,
                    solid,
                )
                expected = foot.OPEN
                if distance < 32:
                    expected = foot.BAD if solid else foot.CROSS
                yield foot.Case(kind, expected, (line,)), dy != 0, distance == 32


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions for the native collision checks")
    parser = ArgumentParser()
    for arg in ("before", "after", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    old = args.before.read_bytes()
    new = args.after.read_bytes()
    queries, nonzero_y, grazing = zip(*cases())
    assert len(queries) == 1842
    # The harness also checks each result against its expected sector and
    # support, and verifies the stack and SRAM bank after every native call.
    before = foot.run(old, queries)
    after = foot.run(new, queries)
    assert all(a[:2] == b[:2] for a, b in zip(before, after, strict=True))
    rows = []
    hashes = dict(
        before_sha256=sha256(old).hexdigest(), after_sha256=sha256(new).hexdigest()
    )
    for kind in sorted({q.kind for q in queries}):
        ix = [i for i, q in enumerate(queries) if q.kind == kind]
        rows.append(
            dict(
                kind=kind,
                matched=len(ix),
                nonzero_y=sum(nonzero_y[i] for i in ix),
                grazing=sum(grazing[i] for i in ix),
                blocked=sum(before[i][:2] == foot.BAD for i in ix),
                crossed=sum(before[i][:2] == foot.CROSS for i in ix),
                before_cycles=sum(before[i][2] for i in ix),
                after_cycles=sum(after[i][2] for i in ix),
                **hashes,
            )
        )
    save(args.output, rows)
    print(
        len(queries), "matches,", sum(nonzero_y), "nonzero Y,", sum(grazing), "grazing"
    )


if __name__ == "__main__":
    main()
