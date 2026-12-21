"""Assemble independently checked native-kernel and full-ROM comparisons."""
from pathlib import Path
import hashlib,json
R=Path(__file__).resolve().parents[3];O=R/'build/optimization-lab/transform_tables'
base=json.loads((R/'build/optimization-lab/baseline/report.json').read_text());b={r['name']:r for r in base['records']}
variants=[]
for name in ('camera-only-full','axis-quarter-rom-full','axis-octant-paired32-full','basis-quarter-rom-fixture-full'):
 identity=json.loads((O/name/'identity.json').read_text());measured=json.loads((O/(name+'-measured')/'report.json').read_text());actual=(O/name/'diagnostic.gbc').read_bytes();assert hashlib.sha256(actual).hexdigest()==identity['sha256']==measured['sha256']
 comparisons=[]
 for a in measured['records']:
  z=b[a['name']];assert a['pose']==z['pose'] and a['source']==a['pack']==3 and a['fallback']==0
  assert a['canvas_sha256']==z['canvas_sha256'] and a['lcd_sha256']==z['lcd_sha256']
  comparisons.append(dict(scene=a['name'],baseline_cycles=z['median_cycles'],variant_cycles=a['median_cycles'],draw_speed_change_percent=100*(z['median_cycles']/a['median_cycles']-1),canvas_exact=True,lcd_exact=True))
 variants.append(dict(name=name,kind=identity['kind'],sha256=identity['sha256'],metadata=identity['metadata'],pooled_draw_speed_change_percent=100*(sum(r['baseline_cycles']for r in comparisons)/sum(r['variant_cycles']for r in comparisons)-1),per_scene=comparisons,code_bytes=identity['main_code_bytes']+identity['helper_code_bytes'],baseline_source_code_bytes=6766,helper_reserved=identity['helper_reserved']))
report=dict(status='PASS',baseline_sha256=base['sha256'],native_kernels=json.loads((O/'report.json').read_text()),sparse_shared_replay=json.loads((O/'sparse-report.json').read_text()),full_rom_variants=variants,rom_table_costs=json.loads((O/'all-level-table-costs.json').read_text()),acceptance='4 diagnostic ROMs x9 fixed scenes x3 measured full draws. Each final canvas and fullLCD hash exactly equals officialv49. No production edits, official project build, gameplay/stack/PCM stress acceptance, or30FPS claim.',conclusion='Camera subtraction alone loses; eagerly preparing all coordinates loses severely on real sparse draws; four atomic ROM copies erase shared-coordinate lookup gain; paired octant records retain a small gain at71.8KB; quarter vertex bases retain4.3% pooled draw gain but would cost179KB packed24 or239KB32 for all yaws. Lazy sharing helps complex scenes but hurts some basic scenes and needs unallocated2.4KB.')
(O/'summary.json').write_text(json.dumps(report,indent=2))
lines=['Exact Q256 transform table experiment','', 'Official baseline: '+base['sha256'],'','Full draw measurements (sound on, fixed cameras; speed change, not gameplay FPS):','', '| Variant | Pooled speed | Range | ROM table |','|---|---:|---:|---:|']
for v in variants:
 values=[r['draw_speed_change_percent']for r in v['per_scene']];size=v['metadata']['data_bytes'];scope=' (fixture; all phases239104B)'if'fixture'in v['name']else''
 lines.append(f"| {v['name']} | {v['pooled_draw_speed_change_percent']:+.2f}% | {min(values):+.2f}%..{max(values):+.2f}% | {size}B{scope} |")
lines+=['','All36 variant/camera results have exact canvas AND fullLCD equality. These are diagnostic source-module/helper/table patches, not official production builds.','',report['conclusion'],'','Correctness:358656 independent host transforms plus78456 native all-vertex transforms and729 native sparse real-visit transforms. The literal82B multiply machine code is identical to the official ROM. Signed16 difference wrapping is excluded by the map/camera bounds.','', 'Memory: native shared eager2176B/lazy2448B buffers are lab WRAM only and have no production allocation. Diagnostic helpers reserve verified-FF255:6500 tail, scratch SRAM3A600..A627, and tables497..501. Extra banked helper stack has not had a production PCM stress signoff.','', 'All nine maps: a cross-level, cross-axis dictionary has879 coordinate values:171405B quarter-wave24-bit products or232056B paired32-bit octant products, plus27572B vertex indices and2637B directory. Per-vertex bases would2646912B packed24 or3529216B32.']
(O/'README.md').write_text('\n'.join(lines)+'\n');print('\n'.join(lines))
