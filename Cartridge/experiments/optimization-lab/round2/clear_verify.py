"""Poison real source SRAM at every entry; compare all bands, depths and LCD.

Poison hooks and fault injection are correctness diagnostics, never timing
evidence. Normal performance measurements run without these hooks.
"""
from pathlib import Path
import collections,hashlib,json,re,sys
import numpy as np
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'experiments/optimization-lab')]
from measure_variant import CASES
from test_episode_consistency import Camera,Mission,Wad
from test_ledge_visibility import clear_actors,finish_pages
OUT=ROOT/'build/optimization-lab/round2/clear'
BASE=ROOT/'build/optimization-lab/round2/combined-opaque/linked/diagnostic.gbc'
CAND=OUT/'linked/diagnostic.gbc'
PATTERNS={'ff':[255]*560,'a5':[165]*560,'index':[128|((37*i)&127)for i in range(560)]}

def symbols(path):
    return {k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(path)+'.debug/symbols.noi').read_text(),re.M)}
def addhook(g,z,fn,hooks):
    pair=(z>>16,z&65535);g.hook_register(*pair,fn,None);hooks.append(pair)
def cleanup(g,hooks):
    for bank,pc in hooks:g.hook_deregister(bank,pc)
def snapshot(g):
    return dict(pixels=np.asarray(g.screen.ndarray).copy(),canvas=np.array(g.memory[3,0xa800:0xaa30],np.uint8),depth=np.array(g.memory[0xc1b8:0xc208],np.uint8))
def differences(a,b,keys=('pixels','canvas','depth')):
    return {key:int(np.count_nonzero(a[key]!=b[key]))for key in keys}

def poison_matrix():
    wad=Wad('/tmp/doom-sprite-splicing/doom1.wad');reference={};records=[]
    for label,rom,pattern in [('baseline',BASE,None)]+[(p,CAND,v)for p,v in PATTERNS.items()]:
        raw=rom.read_bytes();sy=symbols(rom);m=Mission(raw,wad,1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);g=cam.gb
        state=dict(name=None,mode=None);counts=collections.Counter();hooks=[];errors=[]
        def source(_):
            counts['source_entries']+=1
            if pattern is not None:g.memory[3,0xa800:0xaa30]=pattern;counts['poisoned_entries']+=1
        def pack(_):
            counts['source_packs']+=1
            actual=snapshot(g)
            if not np.all(actual['canvas']<8):errors.append((label,dict(state),'poison survived'))
            expected=np.load(OUT/'baseline-complete'/(state['name']+'.npz'))
            diff=differences(actual,expected,('canvas','depth'))
            if any(diff.values()):errors.append((label,dict(state),diff))
            counts['verified_bands']+=560
        addhook(g,sy['_render_source_bsp'],source,hooks)
        addhook(g,sy['_geometry_source_pack'],pack,hooks)
        for name,x,y,yaw,opened in CASES:
            for mode in (1,0,3):
                state.update(name=name,mode=mode);before=dict(counts)
                g=cam.view(x-m.ox,m.oy-y,yaw,mode,hidden=range(m.objects),geometry=True,opened=opened);clear_actors(g);finish_pages(g)
                assert not errors,errors
                actual=snapshot(g);key=(name,mode)
                if label=='baseline':reference[key]=actual
                diff=differences(actual,reference[key]);assert not any(diff.values()),(label,name,mode,diff)
                row=dict(variant=label,name=name,mode=mode,counts={k:v-before.get(k,0)for k,v in counts.items()},differences=diff)
                records.append(row)
        cleanup(g,hooks);g.stop(save=False)
        print(json.dumps(dict(variant=label,counts=dict(counts))),flush=True)
    report=dict(method=__doc__,baseline_sha256=hashlib.sha256(BASE.read_bytes()).hexdigest(),candidate_sha256=hashlib.sha256(CAND.read_bytes()).hexdigest(),patterns={k:dict(minimum=min(v),maximum=max(v),sha256=hashlib.sha256(bytes(v)).hexdigest())for k,v in PATTERNS.items()},records=records)
    (OUT/'poison.json').write_text(json.dumps(report,indent=2)+'\n')

def fallback_matrix():
    wad=Wad('/tmp/doom-sprite-splicing/doom1.wad');records=[];reference={}
    # Actual map rejection and an injected conservative mid-frame abort after
    # several portal bands have been painted exercise both failure boundaries.
    cases=[('other-map',2,(672,-864,184)),('mid-frame-depth-abort',1,(1056,-3616,64))]
    for kind,number,pose,mode in [(*case,mode)for case in cases for mode in (1,0,3)]:
        for label,rom,pattern in [('baseline',BASE,None),('poisoned-candidate',CAND,PATTERNS['index'])]:
            raw=rom.read_bytes();sy=symbols(rom);m=Mission(raw,wad,number);cam=Camera(raw,m,number,sound=True,readiness_refreshes=900);g=cam.gb;hooks=[];counts=collections.Counter();state=dict(depth_calls=0,aborted=False);errors=[]
            def source(_):
                counts['source_entries']+=1;state['depth_calls']=0
                if state['aborted']:errors.append('aborted source was retried before fallback')
                if pattern is not None:g.memory[3,0xa800:0xaa30]=pattern
            def pack(_):
                counts['source_packs']+=1
                if state['aborted']:errors.append('partial aborted source was packed')
            def fallback(_):counts['fallback_columns']+=1;state['aborted']=False
            addhook(g,sy['_render_source_bsp'],source,hooks);addhook(g,sy['_geometry_source_pack'],pack,hooks);addhook(g,sy['_render_columns'],fallback,hooks)
            if kind=='mid-frame-depth-abort':
                # Local linker symbol is anchored to the authentic module;
                # source_depth is a pure native SRAM load at this exact entry.
                sym=(rom.parent/'source_bsp.sym').read_text()
                off=int(re.search(r'^\s*8\s+_source_depth\s+(\w+)\s+R',sym,re.M)[1],16)
                z=(1<<16)|(0x4e03+off)
                rawoff=16384+(z&65535)-0x4000
                assert raw[rawoff:rawoff+4]==bytes.fromhex('21c2a44e')
                def depth(_):
                    state['depth_calls']+=1
                    # Delay until a real colored surface was written. This
                    # condition is identical in cleared and poisoned canvases:
                    # initial zeros and all poison values fail 0<ink<8.
                    painted=any(0<ink<8 for ink in g.memory[3,0xa800:0xaa30])
                    if state['depth_calls']>=9 and painted:
                        if pattern is not None:
                            changed=sum(a!=b for a,b in zip(g.memory[3,0xa800:0xaa30],pattern))
                            if not changed:errors.append('abort fixture did not write any canvas bands first')
                            counts['bands_written_before_aborts']+=changed
                        g.memory[3,0xa4c2:0xa4c4]=[0,0];state['aborted']=True;counts['injected_aborts']+=1
                addhook(g,z,depth,hooks)
            x,y,yaw=pose;g=cam.view(x-m.ox,m.oy-y,yaw,mode,hidden=range(m.objects),geometry=True);clear_actors(g);finish_pages(g)
            actual=snapshot(g)
            assert not errors,errors
            assert counts['source_entries']>0 and counts['fallback_columns']>0 and counts['source_packs']==0,(kind,label,dict(counts))
            if kind=='mid-frame-depth-abort':assert counts['injected_aborts']>0
            if label=='baseline':reference[kind,mode]=actual
            diff=differences(actual,reference[kind,mode],('pixels','depth'));assert not any(diff.values()),(kind,label,mode,diff)
            row=dict(kind=kind,mode=mode,variant=label,counts=dict(counts),differences=diff,canvas_ignored_on_fallback=True);records.append(row);print(json.dumps(row),flush=True)
            cleanup(g,hooks);g.stop(save=False)
    (OUT/'fallback.json').write_text(json.dumps(dict(method=__doc__,records=records),indent=2)+'\n')

if __name__=='__main__':
    poison_matrix();fallback_matrix()
