"""Compose the retained round2 candidate; all input experiments stay frozen."""
from pathlib import Path
import argparse

ROOT = Path(__file__).resolve().parents[3]
LAB = Path(__file__).parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--omit-canvas-clear', action='store_true')
    args = parser.parse_args()
    source = (ROOT / 'build/optimization-lab/round2/combined-opaque/source.c').read_text()
    old = (ROOT / 'build/optimization-lab/round2/depth-bands/source-v50.c').read_text()
    start = old.index('    /* Locate the original leaf independently')
    end = old.index('    for (;;) {', start)
    assert old[start:end] in source
    source = source.replace(old[start:end],
        '    if (!source_seed_owners()) { release_workspace();return 0; }\n'
        '    S->child=SOURCE_BSP_ROOT;\n')
    source = source.replace('uint8_t render_source_bsp(void) BANKED {',
        'uint8_t source_seed_owners(void) BANKED;\n'
        'uint8_t render_source_bsp(void) BANKED {')
    original = 'typedef char SourceStateFit[(sizeof(SourceState)<=1024u)?1:-1];'
    assertions = (LAB / 'stairs_seed_main.c').read_text()
    a = assertions.index('/* Shared SRAM ABI')
    b = assertions.index('typedef char SourceVertexSize', a)
    source = source.replace(original, original.replace('1024u', '512u') + '\n' + assertions[a:b])
    helper = (LAB / 'stairs_interval_helper.c').read_text().replace('lab_seed_owners', 'source_seed_owners')
    if args.omit_canvas_clear:
        assert source.count('    memset(CANVAS,0,560u);') == 1
        source = source.replace('    memset(CANVAS,0,560u);',
            '    /* Each portal paints its retired interval; opaque closure paints\n'
            '       the remainder. Only twenty closed columns can be published. */')
    name = 'retained-v52' if args.omit_canvas_clear else 'retained'
    out = ROOT / 'build/optimization-lab/round2' / name
    out.mkdir(parents=True, exist_ok=True)
    (out / 'source_bsp.c').write_text(source)
    (out / 'source_seed.c').write_text(helper)
    (ROOT / 'plugins/phobos/engine/src/states/source_bsp.c').write_text(source)
    (ROOT / 'plugins/phobos/engine/src/states/source_seed.c').write_text(helper)
    reciprocal = ROOT / 'plugins/phobos/engine/src/data/source_axis_reciprocals.c'
    if reciprocal.exists():
        reciprocal.unlink()
    print(out)


if __name__ == '__main__':
    main()
