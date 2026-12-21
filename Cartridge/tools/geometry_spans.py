"""Bake the geometry view's projection with the same full-width lens as gameplay."""


def floor_bands(vertical_focal):
    """Final ink at each four-pixel band, keyed by the actual floor height.

    The same plane projection as geometry_pixels gives perpendicular distance.
    Reuse resident inks: black, dark dither, solid midtone, light dither.
    Each 28-band record is padded to 32 bytes for native indexing.
    """
    inks = []
    for relative_floor in range(-32, 32):
        eye_height = 41 - 8 * relative_floor
        for band in range(32):
            below_horizon = 4 * band + 2 - 56
            distance = (vertical_focal * eye_height / below_horizon
                        if below_horizon > 0 and eye_height > 0 else float("inf"))
            inks.append(7 if distance >= 512 else 1 if distance >= 256
                        else 0 if distance >= 128 else 2)
    return inks


def floor_edges(vertical_focal):
    """Opaque wall-foot tile offsets; zero retains the mixed four-pixel tile."""
    bands = floor_bands(vertical_focal)[32*32:33*32]
    families = {7: 72, 1: 24, 0: 96, 2: 48}
    return [0 if bands[(y & ~7)//4] != bands[(y & ~7)//4+1] and not y & 4
            else families[bands[y//4]] + (y & 7) for y in range(112)]


def geometry_tables(depths, bins, vertical_focal, cosines):
    def array(name, data):
        rows = [",".join(map(str, data[i:i+16])) for i in range(0, len(data), 16)]
        return "static const uint8_t "+name+"[]={\n"+",\n".join(rows)+"\n};\n"

    # Keep the same 64 relative elevations and 128 depth bins as the full
    # renderer. Store the clipped LCD scanline so a portal needs one indexed load.
    bands = [max(0,min(112,round(56-(8*h-41)*vertical_focal/d)))
             for h in range(-32,32) for d in depths]
    z = [min(255,(r*c+128)//256) for c in cosines for r in range(256)]
    # The near end of each height row clips to one LCD edge. Store the
    # constant prefix once and keep the remaining depth samples verbatim.
    records, tails = [], []
    for start in range(0, len(bands), 128):
        row = bands[start:start + 128]
        split = next((i for i, value in enumerate(row) if value != row[0]), 128)
        records.append((split, row[0], len(tails)))
        tails.extend(row[split:])
    offsets = ",\n".join("{%d,%d,geometry_pixels+%d}" % rec for rec in records)
    return (array("geometry_pixels", tails)
            + "typedef struct {uint8_t prefix, edge; const uint8_t *tail;} BandRow;\n"
            + "static const BandRow band_rows[]={\n" + offsets + "\n};\n"
            + array("geometry_z", z) + array("geometry_bin", bins)
            + array("geometry_floor_bands", floor_bands(vertical_focal))
            + array("geometry_floor_edges", floor_edges(vertical_focal)))
