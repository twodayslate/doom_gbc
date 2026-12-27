"""World-space finishes for the offline 160-ray primary projector.

Build from material names and UV coordinates. No reference image or
camera-specific data is used to draw the surfaces.
"""

import struct

import numpy as np

import primary119
import studio
from test_episode_consistency import Mission, Wad


def finishes():
    v, u = np.indices((128, 128))
    x, y = u % 64, v % 32

    def shade(base, light):
        return np.clip(np.asarray(base) * light[..., None], 0, 248).astype("u1")

    def metal(base, accent):
        # Pressed metal with a rolled edge, a shadow gap and a reflected
        # highlight. Adjacent panels share a joint at the tile boundary.
        rib = np.minimum(x, 63 - x)
        light = 1.02 + 0.06 * np.cos(x * 0.31) + 0.035 * np.sin(x * 1.9)
        light -= 0.32 * (rib < 2) + 0.08 * (rib < 6)
        light += 0.18 * ((x >= 5) & (x <= 8))
        light *= np.interp(
            y,
            [0, 2, 4, 6, 10, 22, 26, 29, 31],
            [0.60, 0.64, 1.34, 1.19, 1.0, 0.99, 0.96, 0.84, 0.60],
        )
        trim = np.clip((x - 21) / 18, 0, 1)[..., None]
        return shade(np.array(accent) * trim + np.array(base) * (1 - trim), light)

    steel = metal([194, 194, 194], [194, 194, 194])
    warm = metal([179, 138, 97], [156, 156, 154])
    olive = metal([121, 135, 85], [143, 143, 140])
    # Tall embossed ribs, distinct from the small metal frame around doors.
    ribs = shade(
        [139, 139, 139],
        np.interp(u % 16, [0, 2, 6, 11, 15], [0.45, 0.71, 1.12, 0.93, 0.51]),
    )
    rail = shade(
        [90] * 3,
        1.0 + 0.10 * np.cos(u * 0.49) - 0.17 * (u % 16 < 2) - 0.24 * (v % 64 < 3),
    )
    earth = shade([63, 54, 34], 0.95 + 0.09 * np.sin(u * 0.39) - 0.26 * (v % 64 < 6))
    cladding = shade(
        [43, 51, 36],
        1.0
        + 0.12 * np.sin(u * 0.39)
        - 0.21 * (x < 3)
        - 0.37 * (v % 64 < 4)
        + 0.42 * ((v % 64 >= 4) & (v % 64 < 9)),
    )
    # Broad uprights with recessed blue instrument banks. Keep the ribs
    # quieter than the step faces in front of the equipment.
    rack = shade([32, 32, 32], 1.0 - 0.44 * (x < 3) - 0.14 * (y < 3))
    inset = ((x >= 12) & (x < 31)) | ((x >= 44) & (x < 59))
    rack[inset] = [4, 4, 68]
    rack[inset & (v % 8 < 3)] = [0, 0, 93]
    rack[inset & ((x == 12) | (x == 44))] = [9, 9, 27]
    # Low-frequency, periodic mottling avoids razor-thin grid seams on
    # receding surfaces. Two scales of grain track the floor, not the LCD.
    grain = (
        0.13 * np.cos(0.39 * u + 0.21 * v)
        + 0.14 * np.cos(0.58 * v - 0.30 * u)
        + 0.11 * np.sin(0.51 * u - 0.42 * v)
    )
    floor = shade(
        [88, 88, 87], 1.0 + grain * 0.58 + 0.27 * np.cos(0.25 * u) * np.cos(0.24 * v)
    )
    vault = shade([116, 128, 75], 1.0 + grain * 0.23 - 0.22 * (v % 16 < 4))
    path = shade([124, 91, 41], 1.0 + grain * 0.14)
    # Layered peaks in angular coordinates. V is in LCD scanlines.
    a = u * np.pi / 64.0
    ridge = 24 + 11 * np.cos(3 * a) + 6 * np.sin(5 * a) + 1.4 * np.sin(14 * a)
    background = 16 + 7 * np.sin(2 * a) + 2 * np.cos(6 * a)
    sky = np.where(v < background, 193 - 0.35 * v, 124 - 0.56 * v + 8 * np.cos(a * 6))
    mountain = (
        36
        + 6 * np.sin(9 * a)
        + 5 * np.cos(12 * a + v * 0.23)
        + 4 * np.sin(23 * a - v * 0.32)
    )
    sky = np.where(v > ridge, mountain, sky)
    return {
        b"FLOOR4_8": floor,
        b"FLOOR7_1": shade([61, 47, 24], 1.0 + grain * 0.20),
        b"LITE3": shade(
            [198, 198, 198],
            np.interp(v % 8, [0, 1, 2, 4, 6, 7], [0.39, 0.62, 0.92, 1.0, 0.92, 0.55]),
        ),
        b"FLOOR6_2": floor,
        b"FLOOR7_2": vault,
        b"FLOOR5_2": path,
        b"STARTAN3": warm,
        b"STARTAN1": warm,
        b"STARG3": olive,
        b"STARGR1": steel,
        b"DOORSTOP": rail,
        b"SUPPORT2": ribs,
        b"BROWNGRN": cladding,
        b"BROWN144": earth,
        b"COMPTILE": rack,
        b"STEP1": shade([78, 53, 33], 1.0 + 0.33 * (v % 8 <= 1) - 0.30 * (v % 8 == 7)),
        b"STEP6": shade(
            [166, 122, 79], 1.0 + 0.24 * (v % 8 <= 1) - 0.27 * (v % 8 == 7)
        ),
        b"TEKWALL4": shade(
            [96, 74, 48], 0.92 + 0.24 * np.cos(u * 0.81) - 0.16 * (v % 8 < 3)
        ),
        b"FLAT20": shade([91, 89, 84], 1.0 + grain * 0.11),
        b"F_SKY1": shade([1, 1, 1], sky),
    }


def world():
    wad = Wad(primary119.WAD)
    mission = Mission(primary119.BASE.read_bytes(), wad, 1)
    base = studio.geometry(mission, wad, aligned=True)
    sectors, sides, walls, stock = base
    sectors, sides = sectors.copy(), sides.copy()
    tex = list(stock)
    tex[12] = np.full_like(stock[12], [1, 2, 132])
    lut = {}
    for name, image in finishes().items():
        # Preserve the shader semantics of sky and instruments.
        if name in (b"F_SKY1", b"COMPTILE", b"LITE3"):
            index = studio.mat(name)
            tex[index] = image
        else:
            index = len(tex)
            tex.append(image)
        lut[name] = index
    # The raised blue inset is a different flat from the stone deck.
    lut[b"FLOOR1_1"] = 12
    for i, s in enumerate(mission.sectors):
        for j in (2, 3):
            sectors[i, j] = lut.get(s[j].rstrip(b"\0"), sectors[i, j])
    # Compress the exposure of the entire metal finish in bright sectors.
    # Clamping individual pixels flattens the highlights and erases seams.
    metal = {}
    for name in (b"STARTAN1", b"STARTAN3"):
        for light in np.unique(sectors[:, 4]):
            if light > 192:
                gain = 1.0 / (1.0 + (light - 192) / 110)
                metal[name, light] = len(tex)
                tex.append((tex[lut[name]] * gain).astype("u1"))
    records = struct.iter_unpack(
        "<hh8s8s8sH", studio.level_chunks(wad, 1, 1)["SIDEDEFS"]
    )
    for i, s in enumerate(records):
        for j in (1, 2, 3):
            if sides[i, j] < 20:
                name = s[j + 1].rstrip(b"\0")
                light = sectors[sides[i, 0], 4]
                sides[i, j] = metal.get((name, light), lut.get(name, sides[i, j]))
    # Trace material ownership at exactly the same sample coordinates.
    tags = np.zeros_like(tex)
    tags[[9, 19, 20, 21, 22, 23], :, :, 0] = 255
    tags[lut[b"FLOOR4_8"], :, :, 1] = 255
    tags[lut[b"COMPTILE"], :, :, 2] = 255
    tags[lut[b"FLOOR5_2"], :, :, 1:] = 255
    return sectors, sides, walls, np.array(tex), tags
