"""Compute a seamless cylindrical view, then share the same pixels while turning."""

import numpy as np
from studio import render, compile_projection, D
from encode import GROUPS, assign, variants, encode2bpp, picture, closest, train
from contrast import PAINT, light


def build():
    lib = compile_projection()
    areas = GROUPS[:-1]
    strips = np.stack([light(render(name, 3, lib, True)) for name in areas])
    tones, levels = assign(strips.reshape(-1, 112, 160, 3), PAINT, 0.26)
    regions = levels.reshape(len(areas), -1, 64)
    common = train(levels, 240, 10)
    for i, name in enumerate(areas):
        z = regions[i]
        k = tones.reshape(len(areas), -1)[i]
        # Include exact high-detail patterns first, discarding duplicate flips.
        rounded = z.round().astype("u1")
        oriented = variants(rounded).reshape(4, len(z), 64)
        canon = encode2bpp(oriented).copy().view("V16").reshape(4, -1)
        keys = np.sort(canon, axis=0)[0]
        _, unique = np.unique(keys, return_index=True)
        error = ((rounded - z) ** 2).sum(1)
        for tag in ("shared", "local"):
            book = common
            if tag == "local":
                # Greedy matching pursuit. Encode the largest remaining errors
                # as exact 2bpp patterns in a local library, reusing hardware flips.
                book = train(z, 320, 10)
                for _ in range(6):
                    hits = closest(z, book)
                    loss = ((variants(book)[hits] - z) ** 2).sum(1) - error
                    new = unique[np.argsort(-loss[unique])[:32]]
                    book = np.vstack([book, rounded[new]])
            best = closest(z, book)
            pic = picture((PAINT[k[:, None], variants(book)[best]] * 8).astype("u1"))
            index = best % len(book)
            attrs = (best // len(book)) * 32 + k + 8 * (index >> 8)
            maps = (
                np.stack([index & 255, attrs])
                .astype("u1")
                .reshape(2, 4, 14, 20)
                .transpose(0, 2, 1, 3)
                .reshape(2, 14, 80)
            )
            np.savez(
                D / f"{name}-{tag}.npz",
                maps=maps,
                tiles=encode2bpp(book),
                palette=(PAINT @ [1, 32, 1024]).astype("<u2"),
            )
            np.savez_compressed(D / f"{name}-{tag}-strip.npz", strip=np.hstack(pic))
            print(
                name,
                tag,
                len(unique),
                len(book),
                np.abs(pic.astype("f") - strips[i]).mean(),
                flush=True,
            )


if __name__ == "__main__":
    build()
