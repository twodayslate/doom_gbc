"""Remap original world/OBJ colors to a leased gray-deck/slime palette.

Tables cover the checked-in 21 RGB555 profiles and their gray equivalents.
Allocation changes only the hardware slot; it never changes these four colors.
"""
from pathlib import Path
import argparse
import numpy as np
from cartridge_art import world_palette


def gray(colors):
    r, g, b = colors & 31, (colors >> 5) & 31, (colors >> 10) & 31
    level = (2*r + 5*g + b + 4) >> 3
    return level | (level << 5) | (level << 10)


def code(source, target):
    def rgb(values):
        return np.stack([values & 31, (values >> 5) & 31,
                         (values >> 10) & 31], axis=-1).astype(int)
    distances = ((rgb(source)[:, None] - rgb(target)[None])**2 *
                 np.array([3, 4, 2])).sum(axis=-1)
    return sum(int(value) << (2*ink)
               for ink, value in enumerate(distances.argmin(axis=1)))


def constrained_code(source, target, initial, floors):
    """Keep the original map except where it creates a new floor ambiguity."""
    allowed = [i for i, value in enumerate(target)
               if all(value != floor for floor in floors)]
    if not allowed:
        return initial  # The separate certificate then refuses this tile.
    result = initial
    choices = np.asarray(target)[allowed]
    for ink, value in enumerate(source):
        old = (initial >> (2*ink)) & 3
        if value == target[old] or all(target[old] != floor for floor in floors):
            continue
        best = code(np.asarray([value]), choices) & 3
        result = (result & ~(3 << (2*ink))) | (allowed[best] << (2*ink))
    return result


def profile_sources(profile, red=False, monochrome=False):
    # A bright authored feature must remain brighter than its neutral ring
    # after removing hue. Reuse the neutral highlight without losing the
    # other three exact plane inks. Color mode retains the original red.
    feature = profile[5, 2] if monochrome else profile[4, 2]
    lease = np.array([profile[5, 0], profile[5, 2], profile[5, 1], feature]
                     if red else [profile[5, 0], profile[5, 1],
                                  profile[6, 2], profile[5, 2]])
    fixed_sources = list(profile) + [profile[1], lease, lease, lease]
    fixed_initial = [0x54]*8 + [0xff, 0x54, 0xff, 0xe4]
    fixed_initial[6] = 0xe4
    return lease, fixed_sources, fixed_initial


def palette_codes(red=False):
    words = np.frombuffer(bytes(world_palette()), '<u2')
    backgrounds = words[64:].reshape(21, 8, 4)
    objects = words[32:64].reshape(8, 4)
    result = []
    for monochrome in (False, True):
        bg = gray(backgrounds) if monochrome else backgrounds
        obj = gray(objects) if monochrome else objects
        for profile in bg:
            target, _, _ = profile_sources(profile, red, monochrome)
            result.append([constrained_code(source, target, code(source, target),
                                             target[2:4]) for source in profile] +
                          [code(target, dest) for dest in profile] +
                          [code(source, target) for source in obj])
    return np.asarray(result, np.uint8)


def fixed_codes():
    backgrounds = np.frombuffer(bytes(world_palette()), '<u2')[64:].reshape(21, 8, 4)
    result = []
    for monochrome in (False, True):
        bg = gray(backgrounds) if monochrome else backgrounds
        for profile in bg:
            _, sources, initial = profile_sources(profile)
            result.append([constrained_code(source, profile[6], original,
                                             profile[6, 2:4])
                           for source, original in zip(sources, initial)])
    return np.asarray(result, np.uint8)


def contrast_masks(red=False):
    """Retained inks that cannot acquire a new horizontal-plane ambiguity.

    The fixed brown/slime shader uses its existing binary background
    conversion; the leased gray/slime shader uses its nearest-color map.
    Exact RGB555 colors are safe. An approximate color is safe only when
    its mapped RGB555 differs from BOTH horizontal plane colors. This
    permits the existing wall quantization without merging a wall into a
    newly painted floor. It does not certify texture color fidelity.
    """
    def safe(source, target, indices, floors):
        return sum(int(value == target[index] or
                       all(target[index] != floor for floor in floors)) << ink
                   for ink, (value, index) in enumerate(zip(source, indices)))

    backgrounds = np.frombuffer(bytes(world_palette()), '<u2')[64:].reshape(21, 8, 4)
    dynamic = palette_codes(red)
    fixed_maps = fixed_codes()
    result = []
    for monochrome in (False, True):
        bg = gray(backgrounds) if monochrome else backgrounds
        for profile in bg:
            index = len(result)
            target, sources, _ = profile_sources(profile, red, monochrome)
            leased = [safe(source, target,
                           [(int(dynamic[index, p]) >> (2*ink)) & 3 for ink in range(4)],
                           target[2:4]) for p, source in enumerate(profile)]
            fixed = [safe(source, profile[6],
                          [(int(fixed_maps[index, p]) >> (2*ink)) & 3 for ink in range(4)],
                          profile[6, 2:4]) for p, source in enumerate(sources)]
            result.append(leased + fixed)
    return np.asarray(result, np.uint8)


def header():
    rows = palette_codes()
    safe = contrast_masks()
    fixed = fixed_codes()
    red_rows = palette_codes(True)
    red_safe = contrast_masks(True)[:, :8]
    return ('/* Contrast-safe BG and nearest OBJ mappings: 21 color +21 gray profiles. */\n'
            'static const uint8_t plane_palette_codes[42][24]={\n' +
            ''.join('    {' + ','.join(map(str, row)) + '},\n' for row in rows) +
            '};\n'
            '/* Partial fixed-shader maps: world[8], dry, leased binary/dry/identity. */\n'
            'static const uint8_t plane_fixed_codes[42][12]={\n' +
            ''.join('    {' + ','.join(map(str, row)) + '},\n' for row in fixed) +
            '};\n'
            '/* Contrast-safe inks: leased[8], fixed[8], dry, leased binary/dry/identity. */\n'
            'static const uint8_t plane_palette_contrast[42][20]={\n' +
            ''.join('    {' + ','.join(map(str, row)) + '},\n' for row in safe) +
            '};\n'
            '/* Red/gray region lease: neutral inks0,2,1; red or mono highlight ink3. */\n'
            'static const uint8_t plane_red_palette_codes[42][24]={\n' +
            ''.join('    {' + ','.join(map(str, row)) + '},\n' for row in red_rows) +
            '};\nstatic const uint8_t plane_red_palette_contrast[42][8]={\n' +
            ''.join('    {' + ','.join(map(str, row)) + '},\n' for row in red_safe) +
            '};\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path,
        default=Path(__file__).resolve().parents[1] /
        'plugins/phobos/engine/include/plane_palette_codes.inc')
    args = parser.parse_args()
    args.output.write_text(header())
    print(f'{args.output}: {palette_codes().nbytes + fixed_codes().nbytes + contrast_masks().nbytes} bytes')
