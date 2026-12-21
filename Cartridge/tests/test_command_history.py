"""Check full native IRQ command history and one-tic thinker chronology.

The alternating computer-room route previously consumed113 overwritten opposite
turn commands in900 LCD refreshes. This probe compares every consumed command
with the independently observed real IRQ store, including long render stalls.
"""
import argparse
import hashlib
import json
from pathlib import Path

from benchmark_engine import SCENES, queue_state
from command_history import CommandHistory
from test_episode_consistency import Camera, Mission, Wad
from test_ledge_visibility import clear_actors, finish_pages


def check(rom, wad, output, scenes, refreshes, quality=1):
    raw = rom.read_bytes()
    report = {'method': __doc__, 'rom': str(rom.resolve()),
              'rom_sha256': hashlib.sha256(raw).hexdigest(), 'records': []}
    report['quality'] = quality
    output.parent.mkdir(parents=True, exist_ok=True)
    for scene in scenes:
        number, x, y, yaw = SCENES[scene]
        mission = Mission(raw, Wad(wad), number)
        camera = Camera(raw, mission, number, sound=True, readiness_refreshes=900)
        history = None
        held = None
        phases = {'world': 0, 'ai': 0, 'weapon': 0}
        phase_seen = {key:{} for key in phases}
        phase_replays = []
        hooks = []
        try:
            gb = camera.view(x-mission.ox, mission.oy-y, yaw, quality, hidden=range(mission.objects))
            clear_actors(gb)
            finish_pages(gb)
            history = CommandHistory(gb, rom)
            for name, key in (('_combat_world_tick', 'world'), ('_advance_monsters', 'ai'), ('_weapon_tick', 'weapon')):
                value = history.symbols[name]
                def count(_, key=key):
                    seq=(history.word(0xcd12)-1)&65535
                    if history.consumed and history.consumed[-1]['sequence']==seq:
                        stamp=(gb._cycles(),int(gb.register_file.SP))
                        if seq in phase_seen[key]:
                            prior=phase_seen[key][seq]
                            phase_replays.append({'phase':key,'sequence':seq,'cycle_delta':stamp[0]-prior[0], 'same_sp':stamp[1]==prior[1]})
                        else:
                            phases[key] += 1
                            phase_seen[key][seq]=stamp
                # Prefer the actual weapon entry. A breakpoint in the
                # shared RST trampoline can replay at the LCD boundary.
                if name == '_weapon_tick' and value >> 16 == 255:
                    # PyBoy direct breakpoint bank255 is not retained after
                    # MBC5 upper-bank PCM traffic. Observe its fixed-ROM call.
                    def entered(_, callback=count, target=value):
                        bank=int(gb.memory[0xff90])+(256 if gb.memory[0xcd0f] else 0)
                        if bank == target>>16 and gb.register_file.HL == target&65535:
                            callback(None)
                    gb.hook_register(0, 0x20, entered, None)
                    hooks.append((0, 0x20))
                else:
                    gb.hook_register(value>>16, value&65535, count, None)
                    hooks.append((value>>16, value&65535))
            high = 0
            before = queue_state(gb)
            for refresh in range(refreshes):
                wanted = 'right' if refresh//60 % 2 == 0 else 'left'
                if wanted != held:
                    if held:
                        gb.button_release(held)
                    gb.button_press(wanted)
                    held = wanted
                gb.tick(1, False)
                high = max(high, queue_state(gb)['pending'])
                assert gb.memory[0xc1a4] == 1, ('mode', scene, refresh, gb.memory[0xc1a4])
                assert not gb.memory[0xcd18], ('overflow', scene, refresh)
            assert not history.mismatches, (scene, history.mismatches[:5])
            consumed = history.consumed
            assert consumed, ('no completed commands', scene)
            assert history.presentation_checks, ('no render-policy observation', scene)
            assert all((b['sequence']-a['sequence']) & 65535 == 1 and
                       (b['simulation_tic']-a['simulation_tic']) & 255 == 1
                       for a, b in zip(consumed, consumed[1:])), ('tic chronology', scene)
            # A frame can end while its final command is between phase entries.
            assert len(consumed)-1 <= phases['world'] <= len(consumed), (scene, len(consumed), phases)
            assert phases['world']-1 <= phases['ai'] <= phases['world'], (scene, phases)
            assert len(consumed)-1 <= phases['weapon'] <= len(consumed), (scene, phases)
            row = dict(scene=scene, route='alternateturn60', refreshes=refreshes,
                       readiness=camera.last_readiness, queue_initial=before,
                       queue_final=queue_state(gb), queue_high_water=high,
                       consumed=len(consumed), independently_captured=sum(q['fresh_irq'] for q in consumed),
                       mismatches=history.mismatches, phases=phases,
                       presentation_policy_checks=history.presentation_checks,
                       duplicate_breakpoint_entries=phase_replays,
                       ai_old_debt_byte=int(gb.memory[0xcd3c]),
                       complete_thinker_tics_per_command=True, status='passed')
            report['records'].append(row)
            print(json.dumps(row), flush=True)
            output.write_text(json.dumps(report, indent=2)+'\n')
        finally:
            if held:
                camera.gb.button_release(held)
            for bank, address in hooks:
                camera.gb.hook_deregister(bank, address)
            if history:
                history.close()
            camera.gb.stop(save=False)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom', type=Path, required=True)
    p.add_argument('--wad', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--scenes', nargs='+', choices=SCENES, default=list(SCENES))
    p.add_argument('--refreshes', type=int, default=900)
    p.add_argument('--quality', type=int, choices=(0, 1, 3, 5), default=1)
    a = p.parse_args()
    check(a.rom, a.wad, a.output, a.scenes, a.refreshes, a.quality)
