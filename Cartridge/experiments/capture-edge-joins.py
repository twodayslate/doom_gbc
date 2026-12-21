"""Capture before/after native ROM frames without changing output pixels.

Camera and hidden authored Things are test setup; ROM code and map geometry
remain unchanged. Enlargements use nearest-neighbor sampling only.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT / 'tools')]
from test_episode_consistency import Camera, Mission, Wad, position
from test_ledge_visibility import clear_actors, finish_pages

CASES = (
    ('landing', 1, 235, -3248, 128),
    ('landing-turn', 1, 235, -3248, 132),
    ('shallow-step', 5, -760, 1240, 192),
)
AUDIT_CORNERS = (
    ('partial-stone-face', 5, -776, 1352, 192),
    ('doorway-rise', 7, 400, -248, 88),
    ('doorway-rise-reverse', 7, 56, -464, 152),
    ('finite-diagonal-wall', 6, -1136, -1520, 124),
)
MODES = ((1, 'Dithered + color'), (3, 'Dithered'), (0, 'Textured'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(path, wad, output, label):
    raw = path.read_bytes()
    records = []
    for case, number, x, y, yaw in CASES:
        level = Mission(raw, wad, number)
        camera = Camera(raw, level, number)
        try:
            for mode, mode_label in MODES:
                gb = camera.view(x-level.ox, level.oy-y, yaw, mode,
                                 hidden=range(level.objects))
                clear_actors(gb)
                finish_pages(gb)
                assert position(gb) == (x-level.ox, level.oy-y)
                assert gb.memory[0xc197] == yaw
                assert gb.memory[0xc2ff] == mode
                file = output / f'{case}-mode{mode}-{label}.png'
                Image.fromarray(gb.screen.ndarray[:112, :, :3].copy()).save(file)
                records.append(dict(case=case, mission=number,
                    original_camera=[x, y, yaw], mode=mode, label=mode_label,
                    actors_hidden=True, dimensions=[160, 112],
                    file=str(file.resolve()), sha256=digest(file),
                    published_page=hex(0x9c00 if gb.memory[0xff40]&8 else 0x9800)))
        finally:
            camera.gb.stop(save=False)
    return dict(rom=str(path.resolve()), sha256=digest(path), captures=records)


def comparison(output, scale=3):
    width, height = 160*scale, 112*scale
    header, row_label = 32, 24
    for mode, label in MODES:
        sheet = Image.new('RGB', (2*width, header+len(CASES)*(height+row_label)), '#191e24')
        draw = ImageDraw.Draw(sheet)
        draw.text((12, 10), 'Before', fill='white')
        draw.text((width+12, 10), f'After - {label}', fill='white')
        for row, (case, mission, x, y, yaw) in enumerate(CASES):
            top = header+row*(height+row_label)
            draw.text((12, top+5), f'E1M{mission} {case} ({x}, {y}, {yaw})', fill='white')
            for column, version in enumerate(('before', 'after')):
                image = Image.open(output/f'{case}-mode{mode}-{version}.png')
                sheet.paste(image.resize((width, height), Image.Resampling.NEAREST),
                            (column*width, top+row_label))
        sheet.save(output/f'before-after-mode{mode}.png')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', type=Path, required=True)
    parser.add_argument('--after', type=Path, required=True)
    parser.add_argument('--wad', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--audit-corners', action='store_true',
                        help='Also capture thin faces, doorway rises, and a finite diagonal wall.')
    args = parser.parse_args()
    if args.audit_corners:
        CASES += AUDIT_CORNERS
    args.output.mkdir(parents=True, exist_ok=True)
    wad = Wad(args.wad)
    records = {label: capture(path, wad, args.output, label)
               for label, path in (('before', args.before), ('after', args.after))}
    records['wad'] = dict(path=str(args.wad.resolve()), sha256=digest(args.wad))
    records['method'] = 'Unmodified compiled ROMs in PyBoy; fixed camera; hidden authored Things; completed native page publication; original 160x112 frames retained.'
    (args.output/'captures.json').write_text(json.dumps(records, indent=2)+'\n')
    comparison(args.output)
    print(json.dumps({k: {'rom_sha256': records[k]['sha256'], 'captures': len(records[k]['captures'])}
                      for k in ('before', 'after')}))
