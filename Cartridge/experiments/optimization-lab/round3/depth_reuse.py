"""Observe exact legacy depth inputs; assess a quotient-recurrence experiment.

This script does not patch code, bypass interrupts, or report predicted FPS.
An observed input distribution is not a native implementation benchmark.
"""
from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'experiments/optimization-lab'))
from test_episode_consistency import Camera, Mission, Wad
from test_ledge_visibility import clear_actors, finish_pages
from measure_variant import CASES

ROM = ROOT / 'build/doom-source-tables-v52.gbc'
OUT = ROOT / 'build/optimization-lab/round3/depth-reuse'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    raw = ROM.read_bytes()
    noi = Path(str(ROM) + '.debug/symbols.noi').read_text()
    public = {k: int(v, 16) for k, v in re.findall(r'^DEF (\S+) (0x\w+)$', noi, re.M)}
    sym = (ROOT / 'build/optimization-lab/source-v52.sym').read_text()
    private = {k: 0x4e03 + int(v, 16) for k, v in
               re.findall(r'^\s*8\s+(\S+)\s+(\w+)\s+R$', sym, re.M)}
    # The observation hooks are authenticated to the exact release object.
    linked = ROOT / 'build/optimization-lab/round3/baseline-relink/diagnostic.gbc'
    assert linked.read_bytes() == raw
    wad = Wad('/tmp/doom-sprite-splicing/doom1.wad')
    mission = Mission(raw, wad, 1)
    camera = Camera(raw, mission, 1, sound=True, readiness_refreshes=900)
    records = []
    for name, x, y, yaw, opened in CASES:
        g = camera.view(x-mission.ox, mission.oy-y, yaw, 1,
                        hidden=range(mission.objects), geometry=True, opened=opened)
        clear_actors(g)
        finish_pages(g)
        state = dict(active=False, done=False, segment=0, calls=[], pending=None)

        def source(_):
            state['active'] = True
            state['calls'] = []
            state['segment'] = 0

        def segment(_):
            if state['active']:
                state['segment'] += 1

        def depth(_):
            if not state['active']:
                return
            read = lambda a: int.from_bytes(bytes(g.memory[3, a:a+4]), 'little', signed=True)
            numerator, denominator = read(0xa4d0), read(0xa4d4)
            shift = g.memory[3, 0xa475]
            normalized = denominator >> shift
            valid = numerator >= 0 and denominator > 0 and normalized > 0
            quotient = numerator // normalized if valid else None
            valid &= quotient is not None and quotient < 32768
            row = dict(segment=state['segment'], column=g.memory[3, 0xa474],
                       numerator=numerator, denominator=denominator, shift=shift,
                       normalized_denominator=normalized, quotient=quotient,
                       valid=bool(valid), entry_cycle=g._cycles())
            state['calls'].append(row)
            state['pending'] = row

        def depth_load(_):
            pending = state['pending']
            if pending is not None:
                pending['native_cycles_through_store'] = g._cycles() - pending['entry_cycle']
                state['pending'] = None

        def packed(_):
            if state['active']:
                state['active'] = False
                state['done'] = True

        hooks = [(public['_render_source_bsp'] >> 16, public['_render_source_bsp'] & 65535, source),
                 (1, private['_paint_segment'], segment),
                 (1, private['_source_ray_depth'], depth),
                 (1, private['_source_depth'], depth_load),
                 (public['_geometry_source_pack'] >> 16, public['_geometry_source_pack'] & 65535, packed)]
        for bank, pc, handler in hooks:
            g.hook_register(bank, pc, handler, None)
        for refresh in range(3000):
            g.memory[0xc1a6] = 1
            g.tick(1, False)
            if state['done']:
                break
        else:
            raise AssertionError(name)
        for bank, pc, _ in hooks:
            g.hook_deregister(bank, pc)
        finish_pages(g)
        calls = state['calls']
        assert calls and all(r['valid'] and 'native_cycles_through_store' in r for r in calls)
        adjacent = [(a, b) for a, b in zip(calls, calls[1:]) if a['segment'] == b['segment']]
        steps = []
        for a, b in adjacent:
            assert a['numerator'] == b['numerator'] and a['shift'] == b['shift']
            n, d, q = b['numerator'], b['normalized_denominator'], a['quotient']
            residual = n-q*d
            corrections = 0
            while residual < 0:
                q -= 1
                residual += d
                corrections += 1
            while residual >= d:
                q += 1
                residual -= d
                corrections += 1
            assert q == b['quotient'] and residual == n % d
            steps.append(corrections)
        summary = dict(name=name, calls=len(calls), segments=len(set(r['segment'] for r in calls)),
                       reusable_columns=len(adjacent),
                       same_denominator_columns=sum(a['normalized_denominator'] == b['normalized_denominator'] for a, b in adjacent),
                       same_quotient_columns=sum(a['quotient'] == b['quotient'] for a, b in adjacent),
                       correction_iterations=sum(steps), max_corrections=max(steps, default=0),
                       native_depth_cycles=sum(r['native_cycles_through_store'] for r in calls),
                       calls_detail=calls)
        records.append(summary)
        print(json.dumps({k: v for k, v in summary.items() if k != 'calls_detail'}), flush=True)
    camera.gb.stop(save=False)
    report = dict(method=__doc__, rom=str(ROM), sha256=hashlib.sha256(raw).hexdigest(), records=records,
                  recurrence='Given prior q, set r=N-q*Dnew. While r<0, decrement q/add Dnew. While r>=Dnew, increment q/subtract Dnew. This is exact, but needs a product and potentially many corrections.',
                  limitations=['Only nine fixed cameras, not a level-wide input distribution.',
                               'Native cycle interval includes depth input loads, normalization, divide, return and caller store; IRQ inside is included.',
                               'Host recurrence correctness and observed iteration counts do not establish native cycle savings or FPS.'])
    (OUT / 'report.json').write_text(json.dumps(report, indent=2)+'\n')


if __name__ == '__main__':
    main()
