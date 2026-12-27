"""Use the existing flat atlas on a hot entry without crossing ROM banks."""

from hashlib import sha256

from compile_relay import PAGE, checksum

RANGES = (
    (
        "Redirect",
        0x5A54,
        0x5A72,
        "765bf070a234f14f807784e4eba8f42d29bb63ea4039b57cdb4802b62d720a63",
    ),
    (
        "Sizes",
        0x5573,
        0x5642,
        "bed6033722ca341f905c21778d8a303663c3b745b5e1767ad57c02d4812b28e5",
    ),
    (
        "Lookup",
        0x5880,
        0x5900,
        "aaa52601d792c6868287281be8c9af51f8fa0e7a89833484968d1eca2973e125",
    ),
    (
        "Found",
        0x5922,
        0x59B5,
        "241e83954fc305371e6966981463c33d3813283f43153ff1e6f529497867a8dc",
    ),
)


def quarter_sizes(rom):
    page = 239 * PAGE
    data = rom[page + 0x767B : page + 0x778C]
    assert (
        sha256(data).hexdigest()
        == "a4d10efb736bdda3c0198258d315800e93806ad3e92d470296a27d461c8c1104"
    )

    def size(z):
        if z < 128:
            return data[z]
        if z < 640:
            return data[96 + z // 4]
        return data[256 + z // 16 - 40]

    slots = bytes(size(z) for z in range(112, 912, 4))
    assert all(slots[(z - 112) // 4] == size(z) for z in range(112, 912))
    return slots


def patch(rom: bytes) -> bytes:
    if not __debug__:
        raise RuntimeError("Enable assertions to check actor layout")
    from build101 import assemble

    base = 240 * PAGE
    assert len(rom) == 512 * PAGE
    # The code and size map use space released only by the new
    # scan and height routines. Confirm both replacements first.
    for unit, part, limit in (
        ("scan", "Scan", 0x5573),
        ("height", "Height", 0x5880),
        ("height", "Limits", 0x5922),
    ):
        code, labels = assemble(unit)
        lo, end = labels[part], labels[part + "End"]
        assert lo < end <= limit and rom[base + lo : base + end] == code[lo:end], unit
    code, labels = assemble("picture")
    data = bytearray(rom)
    for part, lo, limit, digest in RANGES:
        end = labels[part + "End"]
        assert labels[part] == lo < end <= limit
        assert sha256(rom[base + lo : base + limit]).hexdigest() == digest
        replacement = quarter_sizes(rom) if part == "Sizes" else code[lo:end]
        assert len(replacement) == end - lo
        data[base + lo : base + end] = replacement
    return checksum(data)
