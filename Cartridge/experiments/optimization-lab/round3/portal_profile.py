"""Native v54 stage/call profile; hooks observe native instructions only."""
from pathlib import Path
from collections import Counter
import argparse,hashlib,json,re,sys
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'experiments/optimization-lab')]
from measure_variant import CASES
from test_episode_consistency import Camera,Mission,Wad
from test_ledge_visibility import clear_actors,finish_pages

def main():
    a=argparse.ArgumentParser();a.add_argument('--rom',type=Path,default=ROOT/'build/doom-portal-experiment-v54.gbc');a.add_argument('--module',type=Path,default=ROOT/'build/optimization-lab/round3/portal/native/linked/source_bsp.sym');a.add_argument('--out',type=Path,default=ROOT/'build/optimization-lab/round3/portal/native/profile');args=a.parse_args()
    rom=args.rom;raw=rom.read_bytes();out=args.out;out.mkdir(exist_ok=True)
    sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(rom)+'.debug/symbols.noi').read_text(),re.M)}
    local={k:int(v,16)for k,v in re.findall(r'^\s*8\s+(\S+)\s+(\w+)\s+(?:GR|R)$',args.module.read_text(),re.M)}
    base=sy['_render_source_bsp']-local['_render_source_bsp'];sy.update({k:base+v for k,v in local.items()})
    m=Mission(raw,Wad('/tmp/doom-sprite-splicing/doom1.wad'),1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);records=[]
    functions=[n for n in ['_portal_normal','_portal_contains','_portal_find','_portal_seed','_portal_push','_portal_route','_project_segment','_portal_project_uncached','_paint_segment','_read_vertex','_copy_rom','_source_seed_owners','_geometry_source_pack','_render_columns']if n in sy]
    for name,x,y,yaw,opened in CASES:
        g=cam.view(x-m.ox,m.oy-y,yaw,1,hidden=range(m.objects),geometry=True,opened=opened);clear_actors(g);finish_pages(g);state={'active':False,'finished':False,'events':[]};hooks=[]
        def start(_):
            if not state['active']and not state['finished']:state.update(active=True,start=g._cycles(),counts=Counter())
        def end(_):
            if state['active']and state['counts']['_geometry_source_pack']:
                state.update(active=False,finished=True,cycles=g._cycles()-state['start'])
        def event(n):
            def f(_):
                if state['active']:
                    state['counts'][n]+=1
                    if n in ['_source_seed_owners','_portal_seed','_portal_push','_geometry_source_pack']and state['counts'][n]==1:state['events'].append([n,g._cycles()-state['start']])
            return f
        for n,cb in [('_draw_performance',start),('_finish_frame',end)]+[(n,event(n))for n in functions]:
            address=sy[n];g.hook_register(address>>16,address&65535,cb,None);hooks.append((address>>16,address&65535))
        for refresh in range(1000):
            g.memory[0xc1a6]=1;g.tick(1,False)
            if state['finished']:break
        for bank,address in hooks:g.hook_deregister(bank,address)
        state.update(name=name,pose=[x,y,yaw],refreshes=refresh+1);records.append(state);print(json.dumps(state),flush=True)
        (out/'report.json').write_text(json.dumps({'method':__doc__,'rom_sha256':hashlib.sha256(raw).hexdigest(),'module_base':hex(base),'records':records},indent=2)+'\n')
    cam.gb.stop(save=False)
if __name__=='__main__':main()
