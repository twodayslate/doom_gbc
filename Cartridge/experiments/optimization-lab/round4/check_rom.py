"""Replay the renderer suite on a complete official build with matching debug symbols."""
import argparse,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[3]
here=Path(__file__).resolve().parent
lab=root/'build/optimization-lab/round4'
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("rom",type=Path)
p.add_argument("label",help="New result directory under build/optimization-lab/round4")
p.add_argument("--layout",help="Compact project name used with compact.py")
args=p.parse_args()
if not args.label.replace('-','').replace('_','').isalnum():p.error('Use a simple directory name')
out=lab/args.label
out.mkdir(exist_ok=False)
rom=args.rom.resolve()
assert Path(str(rom)+'.debug/symbols.noi').exists()
def run(name,*cmd):
    with (out/(name+'.log')).open('w') as f:
        subprocess.run([sys.executable,*cmd],cwd=root,stdout=f,check=True)
common=['--rom',rom,'--wad',lab/'geometry-fixture.wad']
if not common[-1].exists():run('fixture',here/'fixture.py')
run('basic','tests/benchmark_engine.py',*common,'--output',out/'basic.json','--scenes','basic-hangar-69','basic-hangar-0','--modes','1','--routes','right','left','--refreshes','900','--readiness-refreshes','900','--queue-protocol','--geometry')
run('routes','tests/benchmark_source_bsp.py',*common,'--output',out/'routes.json')
run('frames','tests/test_source_bsp_render.py',*common,'--source-canvas','--canvas-address','0xa700','--out',out/'frames')
run('travel',here/'travel.py',args.label,rom)
run('episode',here/'episode.py',args.label,rom)
run('door',here/'door.py',args.label,rom)
run('audit',here/'audit.py',args.label)
run('verification',here/'verify.py',args.label,rom,*([args.layout] if args.layout else []))
print((out/'checks.json').read_text()[:1000])
