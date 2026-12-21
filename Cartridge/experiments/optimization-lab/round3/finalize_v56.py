"""Bind official v56 decisions to exact source, native tests and actual FPS."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'build/optimization-lab/round3/retained-v56'
def read(name):return json.loads((OUT/name).read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
rom=ROOT/'build/doom-exact-arithmetic-v56.gbc';rom_sha=sha(rom);assert rom_sha=='3752d90547b01862bc34d6d8eb3e37966dc6919fea63064c0817eef464448d3c'
pre=read('prebuild.json');assert all(sha(ROOT/f['path'])==f['sha256']for f in pre['files']);assert sha(ROOT/'plugins/phobos/engine/src/states/source_bsp.c')==pre['source_sha256']
fixed=read('fixed9/comparison.json');assert fixed['candidate_rom_sha256']==rom_sha;assert len(fixed['records'])==9
assert all(a['equal']for r in fixed['records']for a in r['arrays'].values())
basic=read('basic.json');assert basic['rom_sha256']==rom_sha and basic['sound_emulated'] and basic['geometry_only'];assert len(basic['records'])==4;assert all(r['remained_in_play']and not r['queue_final']['overflow']for r in basic['records'])
oracle=read('oracle/report.json');assert oracle['rom_sha256']==rom_sha and len(oracle['cases'])==7
assert all(not v for r in oracle['cases']for k,v in r.items()if isinstance(v,list)and('failure'in k or'mismatch'in k))
bound=read('boundary-comparison.json');assert bound['after_sha256']==rom_sha and bound['native_views_each']==636
assert not any(bound[k]for k in ['errors','semantic_or_oracle_differences','source_canvas_differences','fallback_unpublished_scratch_differences']);assert bound['counts']==dict(source=632,fallback=4)
mission=read('mission-start-comparison.json');assert mission['after_sha256']==rom_sha and mission['cases']==18 and mission['unaffected_cases']==17
assert not any(mission[k]for k in ['unaffected_baseline_v45_differences','v52_differences','not_ready'])
pcm=read('pcm-summary.json');assert pcm['sha256']==rom_sha and pcm['status']=='PASS' and pcm['protected_memory_failures']==0
source=read('source-data.json');assert source['pass_']and source['rom']['sha256']==rom_sha
routes=read('routes.json')['after'];assert routes['sha256']==rom_sha and all(not r['fallback']for r in routes['trials'])
review=read('public-review.json');rv=review['review']['structuredContent'];assert rv['source']['romSha256']==rom_sha and rv['physicalCoverage']['status']=='complete';assert review['close']['structuredContent']['closed']
artifacts=['official-build.json','prebuild.json','fixed9/report.json','fixed9/comparison.json','basic.json','routes.json','oracle/report.json','boundary.json','boundary-comparison.json','mission-start-comparison.json','pcm.json','pcm-summary.json','source-data.json','public-review.json']
artifacts=[f for f in artifacts if(OUT/f).exists()]
result=dict(rom=dict(path=str(rom.relative_to(ROOT)),sha256=rom_sha),retained=True,source_tree_sha256=pre['tree_sha256'],source_files=pre['count'],source_sha256=pre['source_sha256'],
 fixed_camera_draw_costs=fixed['records'],actual_basic_turns=[{k:r[k]for k in ['scene','route','changed_lcd_fps','world_fps','longest_world_hold_refreshes','queue_high_water','queue_final']}for r in basic['records']],
 actual_route_trials=routes['trials'],target_visible_fps=dict(basic=30,stairs_and_doors=20),target_met=False,
 oracle=dict(cases=7,cores=sum(r['counts']['core']for r in oracle['cases']),depth_checks=sum(r['counts']['depth_checked']for r in oracle['cases']),publication_band_checks=7*560,failures=0,limitations=oracle['limitations']),
 boundary=dict(views=636,source=632,unchanged_fallbacks=4,new_differences=0,scope=bound['scope']),unaffected_mission_starts=mission,pcm=pcm,source_data_preserved=True,
 public_review=dict(interval=rv['interval'],coverage=rv['coverage'],physical_coverage=rv['physicalCoverage'],outcome='needs-review',owned_emulator_closed=True),
 artifacts=[dict(path=str((OUT/f).relative_to(ROOT)),sha256=sha(OUT/f))for f in artifacts],
 scope=['Hangar actor-free geometry diagnostic only; eight-pixel columns while turning.','Normal textured gameplay, actors and other missions retain the previous renderer; all nine maps remain present.','Fixed-draw cycles exclude finish/publication. Actual visible FPS uses input-driven native LCD changes with sound.','No full-level readability or 1:1 RGB equivalence claim. The performance targets remain unmet.','Paused browser and unresolved recording acknowledgement preserved; no device flash.'])
(OUT/'final-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(rom_sha256=rom_sha,retained=True,tests='PASS',target_met=False,source_tree_matches=True,artifact_receipts=len(artifacts))))
if __name__=='__main__':pass
