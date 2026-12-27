"""What survives each stage of grid sampling? Count distinct results per view."""

from statistics import mean

import expand
from build117 import BEFORE, OUT, PAGE, WIDTHS
from check_grid90 import decode, stream
from columns102 import save
from measure90 import VIEW_SHARED, camera, shots


def measure(tag, width, cases, *, path=None, dense=False, read_path=stream):
    if path is None:
        path = BEFORE if width == 20 else OUT / f"{tag}.gbc"
    rom = path.read_bytes()
    c = camera(rom)
    g = c.gb
    m = g.memory
    samples = []
    errors = []

    def record(_):
        try:
            # This is the rasterizer entry after the projector has written the ray.
            # Resolve the fan index from the live patched operand and ROM tables.
            x = m[0xFFA8]
            yaw = m[0xFFAE]
            base = 19 * PAGE + (m[0xD61C] << 8)
            key = rom[base + yaw]
            angle = yaw * 4
            if width > 20:
                frac = (m[0xD6E9 + x] - 0x74) // 2
                assert 0 <= frac <= 3
                key = rom[19 * PAGE + 0x6E00 + 256 * frac + key]
                angle += (frac + 2) % 4 - 2
                if dense:
                    key = (key + yaw) % 256
            assert key < (256 if dense else 128) and key % 2 == 0
            size = m[0xFF9C] + 4
            data = bytes(m[0xD700 : 0xD700 + size])
            assert (
                4 <= size <= (128 if dense else 100)
                and size % 4 == 0
                and data[-1] >= 253
            )
            samples.append((angle % 1024, key // 2, data))
        except Exception as exc:
            errors.append(exc)

    try:
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        g.hook_register(115, 0x418D, record, None)
        for case in cases:
            x, y, yaw = case.camera[:3]
            x, y = x - c.m.ox, c.m.oy - y
            bank, slot, *_ = decode(rom, x, y)
            samples.clear()
            c.view(x, y, yaw, VIEW_SHARED, opened=case.opened)
            if errors:
                raise errors[0]
            assert len(samples) == 2 * width and samples[:width] == samples[width:], (
                tag,
                case.name,
                len(samples),
            )
            angles, bearings, rays = zip(*samples[:width])
            assert len(set(angles)) == width
            paths = {read_path(rom, bank, slot, i) for i in bearings}
            # Removing the texture coordinate retains depths, surface axes and
            # sector transitions, including door stops, before vertical clipping.
            geometry = {(ray[::4], ray[1::4], ray[3::4]) for ray in rays}
            yield dict(
                build=tag,
                view=case.name,
                angles=width,
                bearings=len(set(bearings)),
                paths=len(paths),
                geometry=len(geometry),
                records=len(set(rays)),
            )
    finally:
        g.stop(save=False)
    assert path.read_bytes() == rom


def run():
    cases = [s for s in shots()[0] if s.background]
    assert len(cases) == 123
    rows, summary = [], []
    for tag, width in [
        ("before", 20),
        *((f"w{w}", w) for w in WIDTHS),
        ("split40", 40),
    ]:
        views = list(measure(tag, width, cases))
        rows.extend(views)
        item = dict(build=tag, views=len(views))
        for key in ("angles", "bearings", "paths", "geometry", "records"):
            item[key] = round(mean(row[key] for row in views), 4)
        print(item, flush=True)
        summary.append(item)
    assert [dict(r, build="split40") for r in rows if r["build"] == "w40"] == rows[
        -123:
    ]
    save(OUT / "detail.csv", rows)
    save(OUT / "detail-summary.csv", summary)


if __name__ == "__main__":
    run()
