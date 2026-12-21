"""Compare the wall/portal repair with verified, retained v29 native frames.

The optional longer startup wait is explicitly diagnostic. It changes only
the capture harness, never the ROM, geometry, camera, or rendered pixels.
"""
import argparse
import importlib.util
import inspect
import json
from pathlib import Path
import shutil
import sys
import textwrap

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT / 'tools')]
spec = importlib.util.spec_from_file_location('edge_capture', ROOT / 'experiments/capture-edge-joins.py')
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before-dir', type=Path, required=True)
    parser.add_argument('--after', type=Path, required=True)
    parser.add_argument('--wad', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--startup-refreshes', type=int, default=180)
    args = parser.parse_args()
    assert args.startup_refreshes >= 180
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    retained = json.loads((args.before_dir / 'captures.json').read_text())
    before = retained['after']
    assert capture.digest(Path(before['rom'])) == before['sha256']
    assert capture.digest(args.wad) == retained['wad']['sha256']
    before = dict(before, captures=[dict(item) for item in before['captures']])
    for item in before['captures']:
        source = Path(item['file'])
        assert capture.digest(source) == item['sha256']
        destination = output / f"{item['case']}-mode{item['mode']}-before.png"
        shutil.copyfile(source, destination)
        assert capture.digest(destination) == item['sha256']
        item['retained_source'] = str(source)
        item['file'] = str(destination)
    if args.startup_refreshes != 180:
        namespace = {}
        source = textwrap.dedent(inspect.getsource(capture.Camera.view))
        assert source.count('range(180)') == 1
        exec(source.replace('range(180)', f'range({args.startup_refreshes})'),
             capture.Camera.view.__globals__, namespace)
        capture.Camera.view = namespace['view']
    capture.CASES += capture.AUDIT_CORNERS
    after = capture.capture(args.after, capture.Wad(args.wad), output, 'after')
    report = dict(before=before, after=after, wad=retained['wad'],
        method='Verified retained v29 native frames versus unmodified compiled candidate in PyBoy; matched original camera and hidden authored Things; completed native page publication; untouched 160x112 pixels.',
        startup_refreshes=args.startup_refreshes,
        longer_startup_is_diagnostic=args.startup_refreshes != 180,
        baseline_manifest=str((args.before_dir / 'captures.json').resolve()))
    (output / 'captures.json').write_text(json.dumps(report, indent=2) + '\n')
    capture.comparison(output)
    print(json.dumps(dict(before=before['sha256'], after=after['sha256'],
                         frames=len(after['captures']), output=str(output))))


if __name__ == '__main__':
    main()
