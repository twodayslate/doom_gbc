"""Add real original-Doom renderer frames to retained GBC comparisons.

The GBC source PNGs are verified against captures.json and never rewritten.
The reference executable must support CAMERA_TRACK/POSE_FILE/AUDIT_FILE.
Only Thing skill flags in a separate IWAD copy are changed to match the
hidden actors in the GBC captures. Map geometry and artwork remain intact.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess

import numpy as np
from PIL import Image, ImageDraw


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hidden_things(original):
    raw = bytearray(original)
    _, count, directory = struct.unpack_from('<4sII', raw)
    lumps = list(struct.iter_unpack('<II8s', raw[directory:directory + 16 * count]))
    allowed = set()
    for mission in range(1, 10):
        marker = next(i for i, item in enumerate(lumps)
                      if item[2].rstrip(b'\0') == f'E1M{mission}'.encode())
        offset, size, name = lumps[marker + 1]
        assert name.rstrip(b'\0') == b'THINGS' and size % 10 == 0
        for at in range(offset, offset + size, 10):
            if struct.unpack_from('<h', raw, at + 6)[0] != 1:
                raw[at + 8:at + 10] = b'\0\0'
                allowed.update((at + 8, at + 9))
    changed = {i for i, (a, b) in enumerate(zip(original, raw)) if a != b}
    assert changed <= allowed and len(original) == len(raw)
    return raw, len(changed)


def capture_reference(cases, wad_path, executable, output):
    output.mkdir(parents=True, exist_ok=True)
    raw, changed = hidden_things(wad_path.read_bytes())
    hidden_wad = output / 'reference-hidden-things.wad'
    hidden_wad.write_bytes(raw)
    records = []
    for mission in dict.fromkeys(case['mission'] for case in cases):
        group = [case for case in cases if case['mission'] == mission]
        work = output / f'e1m{mission}'
        work.mkdir(exist_ok=True)
        track = work / 'cameras.txt'
        track.write_text(''.join(' '.join(map(str, case['original_camera'])) + '\n'
                                 for case in group))
        config = work / 'doom.cfg'
        config.write_text('screenblocks 10\ndetaillevel 0\nusegamma 0\n')
        framebuffer, surfaces = work / 'rgb.raw', work / 'surfaces.raw'
        env = dict(os.environ)
        for name in ('GEOMETRY_TRACK', 'AUDIT_HIDE_WEAPON', 'POSE_X', 'POSE_Y', 'POSE_ANGLE'):
            env.pop(name, None)
        env.update(CAMERA_TRACK=str(track), POSE_FILE=str(framebuffer),
                   AUDIT_FILE=str(surfaces))
        command = [str(executable), '-iwad', str(hidden_wad), '-warp', '1',
                   str(mission), '-skill', '3', '-nosound', '-config', str(config)]
        result = subprocess.run(command, cwd=work, env=env, capture_output=True,
                                text=True, timeout=90)
        (work / 'capture.log').write_text(result.stdout + result.stderr)
        result.check_returncode()
        values = np.fromfile(framebuffer, '<u4')
        assert values.size == len(group) * 320 * 200, (mission, values.size)
        frames = values.reshape(len(group), 200, 320)
        rgb = np.stack([(frames >> 16) & 255, (frames >> 8) & 255,
                        frames & 255], axis=-1).astype('uint8')
        cameras = re.findall(r'CAM (-?\d+) (-?\d+) (\d+) sector (\d+) floor (-?\d+) eye (-?\d+) ceiling (-?\d+)',
                             result.stderr)
        assert len(cameras) == len(group), (mission, cameras)
        for case, pixels, camera in zip(group, rgb, cameras):
            x, y, yaw, sector, floor, eye, ceiling = map(int, camera)
            assert [x, y, yaw] == case['original_camera']
            full = output / f"{case['case']}-original-full.png"
            viewport = output / f"{case['case']}-original-viewport.png"
            Image.fromarray(pixels).save(full)
            Image.fromarray(pixels[:168]).save(viewport)
            assert np.array_equal(np.asarray(Image.open(full)), pixels)
            records.append(dict(case=case['case'], mission=mission,
                original_camera=[x, y, yaw], original_sector=sector,
                floor=floor, eye=eye, ceiling=ceiling, actors_hidden=True,
                weapon_visible=True, full_frame=str(full), viewport=str(viewport),
                full_dimensions=[320, 200], viewport_dimensions=[320, 168],
                full_sha256=sha(full), viewport_sha256=sha(viewport),
                raw_framebuffer=str(framebuffer), raw_framebuffer_sha256=sha(framebuffer),
                command=command, log=str(work / 'capture.log')))
    return dict(renderer=str(executable), renderer_sha256=sha(executable),
        renderer_kind='DoomGeneric port of original Doom software renderer, with camera/output instrumentation',
        original_wad=str(wad_path), original_wad_sha256=sha(wad_path),
        hidden_wad=str(hidden_wad), hidden_wad_sha256=sha(hidden_wad),
        hidden_wad_changed_bytes=changed,
        hidden_wad_changes='Only non-player THINGS skill-flag bytes; original IWAD unchanged',
        horizontal_fov_degrees=90, camera_eye='Original containing sector floor + 41',
        captures=records)


def panel(case, source, reference):
    # Both sources use uniform integer enlargements: no stretched pixels.
    image = Image.new('RGB', (1656, 422), '#191e24')
    draw = ImageDraw.Draw(image)
    xs = (12, 664, 1156)
    titles = ('Original Doom - software renderer', 'GBC before', 'GBC after - ' + source['label'])
    sizes = ('320 x 168 viewport, 2x', '160 x 112 viewport, 3x', '160 x 112 viewport, 3x')
    draw.text((12, 8), f"E1M{case['mission']}  {case['case']}  |  x/y/yaw: {case['original_camera']}  |  Doom eye: {reference['eye']}", fill='white')
    for x, title, size in zip(xs, titles, sizes):
        draw.text((x, 31), title, fill='white')
        draw.text((x, 48), size, fill='#b9c2cb')
    original = Image.open(reference['viewport']).convert('RGB')
    image.paste(original.resize((640, 336), Image.Resampling.NEAREST), (xs[0], 70))
    for x, version in zip(xs[1:], ('before', 'after')):
        native = Image.open(source[version]['file']).convert('RGB')
        image.paste(native.resize((480, 336), Image.Resampling.NEAREST), (x, 70))
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--comparison-dir', type=Path, required=True)
    parser.add_argument('--wad', type=Path, required=True)
    parser.add_argument('--reference-executable', type=Path, required=True)
    args = parser.parse_args()
    output, wad, executable = (p.resolve() for p in
                              (args.comparison_dir, args.wad, args.reference_executable))
    metadata = output / 'captures.json'
    source = json.loads(metadata.read_text())
    assert sha(wad) == source['wad']['sha256'], 'Original IWAD differs from GBC capture provenance'
    indexed = {}
    cases = []
    for version in ('before', 'after'):
        indexed[version] = {}
        for item in source[version]['captures']:
            path = Path(item['file'])
            assert sha(path) == item['sha256']
            assert Image.open(path).size == (160, 112)
            assert item['actors_hidden']
            indexed[version][item['case'], item['mode']] = item
            if version == 'before' and not any(c['case'] == item['case'] for c in cases):
                cases.append(item)
    assert indexed['before'].keys() == indexed['after'].keys()
    for key in indexed['before']:
        a, b = indexed['before'][key], indexed['after'][key]
        assert a['original_camera'] == b['original_camera'] and a['mission'] == b['mission']
    reference = capture_reference(cases, wad, executable, output / 'original-doom')
    ref_cases = {item['case']: item for item in reference['captures']}
    comparisons = []
    for mode, label in ((1, 'Dithered + color'), (3, 'Dithered'), (0, 'Textured')):
        sheet = Image.new('RGB', (1656, 42 + len(cases) * 422), '#191e24')
        draw = ImageDraw.Draw(sheet)
        draw.text((12, 9), 'Matched map coordinates and facing direction. Scene objects hidden in every version; guns remain visible. Integer enlargements preserve source pixels.', fill='#d5dce3')
        for row, case in enumerate(cases):
            key = case['case'], mode
            content = dict(label=label, before=indexed['before'][key], after=indexed['after'][key])
            image = panel(case, content, ref_cases[case['case']])
            sheet.paste(image, (0, 42 + row * 422))
            path = output / f"{case['case']}-mode{mode}-with-original.png"
            image.save(path)
            comparisons.append(dict(case=case['case'], mode=mode, file=str(path), sha256=sha(path)))
        target = output / f'before-after-mode{mode}.png'
        backup = output / f'before-after-mode{mode}-gbc-only.png'
        if not backup.exists():
            assert Image.open(target).width == 960, 'Refusing to replace an unrecognized prior sheet'
            shutil.copyfile(target, backup)
        sheet.save(target)
        comparisons.append(dict(mode=mode, file=str(target), sha256=sha(target),
                                preserved_gbc_only=str(backup), preserved_sha256=sha(backup)))
    for version in ('before', 'after'):
        for item in source[version]['captures']:
            assert sha(Path(item['file'])) == item['sha256'], 'GBC source was altered'
    result = dict(method='Real original software-renderer output; full framebuffer retained. Main sheets use top168 world rows at uniform2x; original GBC PNGs at uniform3x.',
        gbc_capture_manifest=str(metadata), gbc_capture_manifest_sha256=sha(metadata),
        gbc_native_pngs_unchanged=True, original=reference, comparisons=comparisons)
    camera_check = output / 'original-doom/native-camera-check.json'
    if camera_check.exists():
        result['native_camera_check'] = dict(file=str(camera_check), sha256=sha(camera_check))
    (output / 'comparison-with-original.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(original_scenes=len(cases), mode_sheets=3, individual_panels=len(cases)*3,
        gbc_native_pngs_unchanged=True, output=str(output))))


if __name__ == '__main__':
    main()
