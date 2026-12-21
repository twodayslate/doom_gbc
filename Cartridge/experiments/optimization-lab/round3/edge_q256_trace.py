"""Observe actual v52 multiply operands; no patched ROM or FPS prediction.

Records the backend calls that survive the existing first-operand 0/+1/-1
dispatch in the same nine actor-free, sound-enabled native views.
"""
from pathlib import Path
import collections
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT / 'experiments/optimization-lab')]
from test_episode_consistency import Camera, Mission, Wad
from test_ledge_visibility import clear_actors, finish_pages
from measure_variant import CASES

ROM = ROOT / 'build/doom-source-tables-v52.gbc'
OUT = ROOT / 'build/optimization-lab/round3/edge-q256/trace.json'


def main():
    raw = ROM.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == 'a452ce42c4794df8799f059673def8a4a7d672172a2d0cd684fa4056f092a9ea'
    public = {k: int(v, 16) for k, v in re.findall(r'^DEF (\S+) (0x\w+)$', Path(str(ROM)+'.debug/symbols.noi').read_text(), re.M)}
    private = {k: 0x4e03+int(v, 16) for k, v in re.findall(r'^\s*8\s+(\S+)\s+(\w+)\s+R$', (ROOT/'build/optimization-lab/source-v52.sym').read_text(), re.M)}
    pc = private['_shore_multiply16']
    prefix = bytes.fromhex('7aa8e680eaefafcb7a')
    assert raw[16384+pc-16384:16384+pc-16384+len(prefix)] == prefix
    mission = Mission(raw, Wad('/tmp/doom-sprite-splicing/doom1.wad'), 1)
    camera = Camera(raw, mission, 1, sound=True, readiness_refreshes=900)
    rows = []
    for name, x, y, yaw, opened in CASES:
        g = camera.view(x-mission.ox, mission.oy-y, yaw, 1, hidden=range(mission.objects), geometry=True, opened=opened)
        clear_actors(g)
        finish_pages(g)
        state = dict(active=False, done=False, operands=[])

        def entered(_):
            assert not state['active']
            state['active'] = True

        def multiply(_):
            if state['active']:
                signed = lambda value: value-65536 if value >= 32768 else value
                state['operands'].append([signed(g.register_file.D*256+g.register_file.E), signed(g.register_file.B*256+g.register_file.C)])

        def packed(_):
            if state['active']:
                state['active'] = False
                state['done'] = True

        hooks = [(public['_render_source_bsp'] >> 16, public['_render_source_bsp'] & 65535, entered),
                 (1, pc, multiply),
                 (public['_geometry_source_pack'] >> 16, public['_geometry_source_pack'] & 65535, packed)]
        for bank, address, handler in hooks:
            g.hook_register(bank, address, handler, None)
        for _ in range(3000):
            g.memory[0xc1a6] = 1
            g.tick(1, False)
            if state['done']:
                break
        else:
            raise AssertionError(name)
        for bank, address, _ in hooks:
            g.hook_deregister(bank, address)
        assert state['operands'], name
        counts = collections.Counter('zero' if factor == 0 else 'abs256' if abs(factor) == 256 else '1_to_255' if abs(factor) < 256 else 'full16' for _, factor in state['operands'])
        row = dict(name=name, backend_calls=len(state['operands']), factors=dict(counts), operands=state['operands'])
        rows.append(row)
        print(json.dumps({k: v for k, v in row.items() if k != 'operands'}), flush=True)
    camera.gb.stop(save=False)
    OUT.write_text(json.dumps(dict(method=__doc__, rom=str(ROM), sha256=hashlib.sha256(raw).hexdigest(), authenticated_backend_prefix=prefix.hex(), records=rows, limitations=['Nine fixed cameras only; this distribution does not establish total native draw or gameplay FPS improvement.', 'Calls already handled by the existing first-operand 0/+1/-1 specialization are intentionally absent.']), indent=2)+'\n')


if __name__ == '__main__':
    main()
