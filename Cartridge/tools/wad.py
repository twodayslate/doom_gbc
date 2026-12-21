"""Read classic Doom IWAD directories, composite textures, and decode column patches."""

import struct
from pathlib import Path
from PIL import Image


def name(value):
    return value.rstrip(b"\0").decode("ascii").upper()


class Wad:
    def __init__(self, path):
        raw = Path(path).read_bytes()
        magic, count, offset = struct.unpack_from("<4sII", raw)
        if magic not in (b"IWAD", b"PWAD"):
            raise ValueError("Expected a Doom WAD")
        self.lumps = [
            (name(n), raw[p : p + s])
            for p, s, n in struct.iter_unpack(
                "<II8s", raw[offset : offset + 16 * count]
            )
        ]
        self.data = dict(self.lumps)
        self.palette = self.data["PLAYPAL"][:768]
        pnames = self.data["PNAMES"]
        self.pnames = [name(p[0]) for p in struct.iter_unpack("8s", pnames[4:])]
        self.textures = {}
        for group in ("TEXTURE1", "TEXTURE2"):
            if group not in self.data:
                continue
            tex = self.data[group]
            for i in range(struct.unpack_from("<I", tex)[0]):
                p = struct.unpack_from("<I", tex, 4 + 4 * i)[0]
                n, w, h, count = struct.unpack_from("<8s4xhh4xh", tex, p)
                patches = [
                    struct.unpack_from("<hhh4x", tex, p + 22 + 10 * j)
                    for j in range(count)
                ]
                self.textures[name(n)] = (w, h, patches)

    def patch(self, key):
        raw = self.data[key]
        w, h, _, _ = struct.unpack_from("<hhhh", raw)
        im = Image.new("RGBA", (w, h))
        for x in range(w):
            p = struct.unpack_from("<I", raw, 8 + 4 * x)[0]
            while raw[p] != 255:
                y, size = raw[p : p + 2]
                for j, c in enumerate(raw[p + 3 : p + 3 + size]):
                    if y + j < h:
                        im.putpixel(
                            (x, y + j), tuple(self.palette[c * 3 : c * 3 + 3]) + (255,)
                        )
                p += size + 4
        return im

    def texture(self, key, alpha=False):
        w, h, patches = self.textures[key]
        im = Image.new("RGBA" if alpha else "RGB", (w, h))
        for x, y, index in patches:
            patch = self.patch(self.pnames[index])
            im.paste(patch, (x, y), patch)
        return im
