"""Validate existing round2 observations and bind their exact official artifact."""
from pathlib import Path
import hashlib
import json
import argparse
import numpy as np

ROOT = Path(__file__).resolve().parents[3]


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', type=int, default=51)
    args = parser.parse_args()
    name = 'retained' if args.version == 51 else 'retained-v'+str(args.version)
    OUT = ROOT / 'build/optimization-lab/round2' / name
    build = read(OUT / 'official-build.json')['structuredContent']
    assert build['success'] and build['rom']['valid']
    rom = Path(build['outputPath'])
    sha = hashlib.sha256(rom.read_bytes()).hexdigest()
    assert sha == build['rom']['sha256'] == build['debugArtifacts']['romSha256']
    freeze = read(OUT / 'prebuild.json')
    for item in freeze['files']:
        assert hashlib.sha256((ROOT / item['path']).read_bytes()).hexdigest() == item['sha256'], item['path']
    paths = {item['path'] for item in freeze['files']}
    current = {str(p.relative_to(ROOT)) for directory in ['plugins', 'assets', 'tools', 'tests']
               for p in (ROOT / directory).rglob('*')
               if p.is_file() and '__pycache__' not in p.parts}
    assert current == paths

    base = ROOT / 'build/optimization-lab/round2/retained/measure-complete/v50'
    complete = OUT / ('measure-complete/v51' if args.version == 51 else 'measure')
    measured = complete if (complete / 'report.json').exists() else OUT / 'measure'
    before = {r['name']: r for r in read(base / 'report.json')['records']}
    after = read(measured / 'report.json')
    assert after['sha256'] == sha and len(after['records']) == 9
    fixed = []
    for row in after['records']:
        name = row['name']
        a, b = np.load(base / (name + '.npz')), np.load(measured / (name + '.npz'))
        assert set(a.files) == set(b.files) == {'pixels', 'canvas', 'depth'}
        differences = {key: int(np.count_nonzero(a[key] != b[key])) for key in a.files}
        assert not any(differences.values()), (name, differences)
        assert row['fallback'] == 0
        assert len(row['costs']) == 5 and row['source'] >= 5 and row['pack'] >= 5
        old, new = before[name]['median_cycles'], row['median_cycles']
        fixed.append(dict(scene=name, v50_cycles=old, final_cycles=new,
                          reduction_percent=100 * (old-new)/old, differences=differences))

    baseline = {(r['scene'], r['route']): r for r in read(ROOT / 'build/optimization-lab/basic-v50.json')['records']}
    basic = read(OUT / 'basic.json')
    assert basic['rom_sha256'] == sha and basic['geometry_only'] and basic['sound_emulated']
    actual = []
    for row in basic['records']:
        old = baseline[row['scene'], row['route']]
        assert row['refreshes'] == old['refreshes'] == 900
        assert row['remained_in_play'] and row['readiness']['ready'] and row['queue_final']['overflow'] == 0
        actual.append(dict(scene=row['scene'], route=row['route'],
                           v50_visible_fps=old['changed_lcd_fps'], final_visible_fps=row['changed_lcd_fps'],
                           final_world_publications_per_second=row['world_fps'],
                           queue_high_water=row['queue_high_water'],
                           longest_world_hold_refreshes=row['longest_world_hold_refreshes']))

    oracle = read(OUT / 'oracle/report.json')
    assert oracle['rom_sha256'] == sha
    for row in oracle['cases']:
        assert not any(row[k] for k in ['ink_failures', 'structural_failures', 'depth_failures',
                                       'canvas_publication_mismatches', 'canvas_core_mismatches'])
    missions = read(OUT / 'mission-start/report.json')
    assert missions['sha256'] == sha and len(missions['cases']) == 18
    unaffected = [r for r in missions['cases'] if not r['intended_geometry_change']]
    assert len(unaffected) == 17
    for row in unaffected:
        assert not any(row[k] for k in ['baseline_rgb112_difference', 'baseline_rgb144_difference', 'baseline_depth_difference'])
    compiler, linked = read(OUT / 'compiler.json'), read(OUT / 'linked.json')
    assert compiler['success'] and compiler['rom_sha256'] == sha
    assert linked['pass_'] and linked['rom']['sha256'] == sha
    boundary, owner = read(OUT / 'boundary-comparison.json'), read(OUT / 'boundary-owner-proof.json')
    assert boundary['after_sha256'] == sha and boundary['native_views_each'] == 636
    if 'differences' in boundary:
        assert not boundary['differences']
    else:
        assert not boundary['renderer_outcome_differences']
        assert all(r['old_result'] == r['new_result'] == 'fallback' for r in boundary['canvas_hash_differences'])
        fallback = read(OUT / 'boundary-fallback-lcd-report.json')
        old_frames = {r['line']: r for r in fallback['records'] if r['version'] == 51}
        new_frames = {r['line']: r for r in fallback['records'] if r['version'] == args.version}
        assert len(old_frames) == len(new_frames) == 4
        for line in old_frames:
            assert new_frames[line]['rom_sha256'] == sha
            for key in ['rgb_sha256', 'depth_sha256']:
                assert old_frames[line][key] == new_frames[line][key]
    assert owner['after']['sha256'] == sha and not owner['owner_or_count_differences']
    for side in ['before', 'after']:
        for row in owner[side]['records']:
            assert row['balanced_stack'] and row['inputs_unchanged']
    pcm = read(OUT / 'pcm.json')
    assert pcm['sha256'] == sha and len(pcm['records']) == (7 if args.version >= 52 else 6)
    for row in pcm['records']:
        assert row['source_returns'] == [1]*4 and row['pcm_voices'] == 3 and row['pcm_extended_samples'] > 0
        assert not row['protected_memory_failures']
    min_sp = min(r['pcm_min_SP'] for r in pcm['records'])
    assert min_sp > 0xcecb
    public = read(OUT / 'public-review.json')
    review = public['v'+str(args.version)+'_public_review']
    assert review['source']['romSha256'] == sha and review['physicalCoverage']['status'] == 'complete'
    assert public['v'+str(args.version)+'_public_close']['closed']
    performance = read(OUT / 'performance.json')['after']
    assert performance['sha256'] == sha
    result = dict(rom=build['rom'], source_tree=freeze['sha256'], source_files=len(paths),
                  fixed_camera_draw_costs=fixed, actual_basic_turns=actual,
                  other_actual_trials=performance['trials'], target_visible_fps=30,
                  target_met=all(r['final_visible_fps'] >= 30 for r in actual),
                  oracle=dict(fixtures=len(oracle['cases']), cores=sum(r['core'] for r in oracle['cases']),
                              depths=sum(r['counts']['depth_checked'] for r in oracle['cases']),
                              publication_checks=560*len(oracle['cases']), failures=0,
                              limitations=oracle['limitations']),
                  unaffected_mission_starts=17, boundary=boundary,
                  native_owner_helper_calls=owner['native_calls_total'], pcm_scenes=len(pcm['records']),
                  pcm_minimum_sp=hex(min_sp),
                  pcm_protected_memory_failures=0, public_review=review['interval'],
                  scope='Hangar actor-free geometry diagnostic only; normal gameplay renderer unchanged. '
                        'Emulated GBC cycles and LCD observations; no physical hardware measurement. '
                        'Nine exact captures are not a full-level/all-frame fidelity audit.')
    (OUT / 'final-results.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(sha256=sha, visible_fps=[r['final_visible_fps'] for r in actual], target_met=result['target_met'])))


if __name__ == '__main__':
    main()
