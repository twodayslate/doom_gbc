"""Project Doom patch extents onto the handheld's two screen axes."""

import numpy as np
from PIL import Image

PATCHES = {20: "BAR1A0", 27: "ELECA0", 33: "PLAYW0"}


# Prebake small native poses. Larger screen areas use the same artwork in
# software, with the viewport clipped before sampling.
def native_width(kind, width):
    if width <= 21:
        return (
            width if kind == 33 or width <= 8 or width == 19 else (width + 1) // 2 * 2
        )
    step = 4 if width <= 32 else 8
    return min(60, (width + step // 2) // step * step)


def scales(kind):
    w, h = {20: (23, 32), 27: (38, 128), 33: (57, 22)}[kind]
    return [
        max(1, min(60, round(w * 80 / max(1, z))))
        for z in [*range(128), *(130 + 4 * i for i in range(128))]
    ]


def projected_art(obj, kind, width, height):
    patch = obj.resize((width, height), Image.Resampling.LANCZOS)
    rgb = np.asarray(patch, dtype=int)
    alpha = rgb[:, :, 3] >= 104
    if kind == 20:
        # Keep the raised hoops, dark base and curved lid in the far sprite.
        y, x = np.indices((height, width))
        light = rgb[:, :, 0] * 0.34 + rgb[:, :, 1] * 0.55 + rgb[:, :, 2] * 0.11
        ink = np.digitize(light, (38, 114)) + 1
        if width <= 6:
            # At three LCD pixels wide a full-height highlight reads as a
            # switch. Break it at both iron hoops and inside the bottom rim.
            ink = np.where(x < width * 0.66, 2, 1)
            alpha[:] = True
            ink[0] = 2
            ink[0, max(0, (width - 1) // 2)] = 3
            for band in (0.42, 0.76):
                row = min(height - 2, max(1, round((height - 1) * band)))
                ink[row] = 1
                ink[row, 0] = 2
            ink[-1] = 1
            if width >= 3:
                alpha[0, 0] = False
                alpha[-1, -1] = False
        else:
            # Preserve the green liquid at the lip and the curved steel
            # highlights on the two hoops from BAR1A0.
            ink[(y < max(1, height // 7)) & (rgb[:, :, 1] > rgb[:, :, 0] + 8)] = 3
        return np.where(alpha, ink, 0).astype("uint8"), 2
    if kind == 27:
        gray = np.asarray(patch.convert("L"))
        ink = np.digitize(gray, (42, 106)) + 1
        return np.where(alpha, ink, 0).astype("uint8"), 0
    # Preserve the IWAD's dark boots, separated limbs and blood. Protect
    # its small areas of exposed flesh from disappearing in box averaging.
    r, g, b = rgb[:, :, :3].transpose(2, 0, 1)
    ink = np.where((r > 89) & (r > g * 1.45), 2, 1)
    ink[(r > 122) & (g > 45) & (g * 3 > r)] = 3
    if width < 32:
        for y in range(1, height):
            for x in range(1, width - 1):
                if (
                    alpha[y, x]
                    and not alpha[y - 1, x]
                    and r[y, x] > 140
                    and g[y, x] > 32
                ):
                    ink[y, x] = 3
    return np.where(alpha, ink, 0).astype("uint8"), 3


def make_projected(wad, out):
    from cartridge_art import metasprite

    for kind, n in PATCHES.items():
        obj = wad.patch(n)
        native = {}
        for width in sorted({native_width(kind, w) for w in scales(kind)}):
            height = max(2, round(width * obj.height * 107 / (obj.width * 80)))
            if ((width + 7) // 8) * ((height + 15) // 16) > 18 or height > 96:
                continue
            ink, ramp = projected_art(obj, kind, width, height)
            native[width] = metasprite(
                Image.fromarray(ink), height, width, indexed_palette=ramp
            )
            out.add(f"obj_exact_{kind}_{width}", native[width])
        ink, ramp = projected_art(obj, kind, obj.width, obj.height)
        pad = np.pad(ink, ((0, 0), (0, (-obj.width) % 4)))
        packed = (
            (pad[:, 0::4] << 6)
            | (pad[:, 1::4] << 4)
            | (pad[:, 2::4] << 2)
            | pad[:, 3::4]
        )
        out.add(f"picture_{kind}", packed.tobytes())
        # Keep the common fixed-size directory addressable for every kind.
        # The perspective path uses the more precise directory below.
        for pose, w in enumerate((6, 12, 20, 40)):
            sample = min(native, key=lambda i: abs(i - w))
            out.add(f"obj_{kind}_0_{pose}", native[sample])


def write_directory(out, destination):
    patches = [(20, 23, 32, 10, 28), (27, 38, 128, 19, 123), (33, 57, 22, 24, 18)]
    keys = [k for k in out.raw if k.startswith(("obj_exact_", "picture_"))]
    banks = sorted({out.blobs[k][0] for k in keys})
    lines = [f"BANKREF_EXTERN(pack{i}) extern const uint8_t pack{i}[];" for i in banks]
    lines.append(
        "static const Rom originals[]={"
        + ",".join(out.ref(f"picture_{k}") for k, *_ in patches)
        + "};"
    )
    records = []
    for k, w, h, cx, cy in patches:
        row = []
        for width in range(61):
            key = f"obj_exact_{k}_{native_width(k, width)}"
            if key not in out.raw:
                row.append("{{0,0},0}")
            else:
                cols, rows = out.raw[key][:2]
                row.append("{" + out.ref(key) + "," + str(16 * cols + rows) + "}")
        records.append("{" + ",".join(row) + "}")
    lines.append(
        "static const NativePose native_poses[3][61]={" + ",\n".join(records) + "};"
    )
    # Common projected poses have a direct depth lookup. Close-ups still use
    # the uncapped camera distance and source patch in the runtime renderer.
    table = []
    for k, w, h, cx, cy in patches:
        row = []
        for z in [*range(128), *(130 + 4 * i for i in range(128))]:
            z = max(9, z)
            width = round(w * 80 / z)
            pose_width = native_width(k, width)
            if width > 60 or f"obj_exact_{k}_{pose_width}" not in out.raw:
                row.append("{0,0,0,0}")
                continue
            row.append(
                "{%d,%d,%d,%d}"
                % (
                    pose_width,
                    round(pose_width * h * 107 / (w * 80)),
                    round((w / 2 - cx) * 80 / z),
                    round((h - cy) * 107 / z),
                )
            )
        table.append("{" + ",".join(row) + "}")
    lines.append("static const Scale distant[3][256]={" + ",\n".join(table) + "};")
    destination.write_text("\n".join(lines) + "\n")
