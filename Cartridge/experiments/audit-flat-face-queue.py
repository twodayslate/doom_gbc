"""Measure bounded deferred flat-face usage across the independent PC cameras.

Hooks observe the real presenter before it decides whether to compose, and
verify publication and pending consumption afterward. They do not patch the
ROM or infer visibility from native depth. Pixel correctness is measured
separately by tests/test_surface_joins.py against the independent PC fixture.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tools')]
from test_episode_consistency import Camera, Mission, Wad
from test_ledge_visibility import clear_actors, finish_pages
from test_surface_joins import CASES, MODES, FIXTURE

def check(rom,wad_path,output,fixture_path,mission=None):
    data=rom.read_bytes()
    symbols_path=Path(str(rom)+'.debug/symbols.noi')
    symbols={k:int(v,16) for k,v in re.findall(r'^DEF (\S+) (0x[0-9A-Fa-f]+)$',symbols_path.read_text(),re.M)}
    symbol=symbols['_video_objects']; bank,pc=symbol>>16,symbol&65535
    if '_draw_strip_clipped' in symbols:
        wall_symbol=symbols['_draw_strip_clipped'];wall_bank,wall_pc=wall_symbol>>16,wall_symbol&65535
    else:
        wall_bank=symbols['_draw_native_columns']>>16
        wall_code=data[wall_bank*0x4000:(wall_bank+1)*0x4000]
        entries=list(re.finditer(rb'\xf0\xd5\xb7\x28.\xc5\xd5\xcd..\xd1\xc1\xb8',wall_code,re.S))
        assert len(entries)==1, 'Native clipped-wall entry is not unique'
        wall_pc=0x4000+entries[0].start()+16
        assert wall_code[wall_pc-0x4000:wall_pc-0x4000+2]==b'\xf0\x9d'
    offsets=[n//10*32+n%10 for n in range(40)]
    fixture=np.load(fixture_path)
    metadata=json.loads(fixture_path.with_suffix('.json').read_text())
    fixture_cases={int(n) for n in fixture['cases']}
    assert fixture_cases <= set(range(len(CASES))), 'Unknown camera catalog indices'
    assert metadata['case_catalog_sha256']==hashlib.sha256(json.dumps(CASES).encode()).hexdigest(), 'Camera catalog changed'
    wad=Wad(wad_path); records=[]
    for number in range(1,10):
        if mission is not None and number!=mission: continue
        level=Mission(data,wad,number); camera=Camera(data,level,number); gb=camera.gb
        samples=[]; offers=[]; draws=[]; clips=[]; invalid_proofs=[]; invalid_inflight=[None]; frame_bank=[2]; epoch=[0]
        def reset(_):
            offers.clear(); draws.clear(); clips.clear(); invalid_proofs.clear(); invalid_inflight[0]=None
            frame_bank[0]=gb.memory[0xff70]&7
            epoch[0]+=1
        def wall_offered(_):
            if gb.memory[0xce05]: return
            r=gb.register_file
            top=max(r.C,gb.memory[0xff9d]); bottom=min(r.B,gb.memory[0xff9e])
            if top>=bottom: return
            col=gb.memory[0xffa8]
            for x in range(col,min(20,col+gb.memory[0xd1bc])):
                draws.append(dict(column=x,depth=gb.memory[0xce03],
                    top=top,bottom=bottom,source_pair=[gb.memory[0xd40e],gb.memory[0xd40f]]))
        def offered(_):
            if gb.memory[0xce05]: return
            col=gb.memory[0xffa8]
            for x in range(col,min(20,col+gb.memory[0xd1bc])):
                offers.append(dict(column=x,depth=gb.memory[0xce03],
                    top=gb.memory[0xd5a6],bottom=gb.memory[0xd5a7],
                    source_pair=[gb.memory[0xd40e],gb.memory[0xd40f]],draw_index=len(draws)-1,clip_index=len(clips)))
        def queue_bytes():
            return bytes(gb.memory[base+off] for base in (0xd036,0xd0b6,0xd136,0xd236,0xd2b6,0xd336) for off in offsets)
        def span_clipped(_):
            # Banked arguments are observed before the callee's prologue.
            # This includes ceilings and zero-whole-row walls, not just
            # intervals which reached the material shader afterward.
            sp=gb.register_file.SP
            top,bottom=gb.memory[sp+6],gb.memory[sp+7]
            invalid_inflight[0]=None
            if (top>=bottom and not gb.memory[0xce05] and gb.memory[symbols['_view_mode']]&1
                    and gb.memory[0xd136]&128):
                invalid_inflight[0]=(top,bottom,queue_bytes())
            if top>=bottom or gb.memory[0xce05]: return
            col=gb.memory[0xffa8]
            for x in range(col,min(20,col+gb.memory[0xd1bc])):
                clips.append(dict(column=x,depth=gb.memory[0xce03],top=top,bottom=bottom))
        def span_returned(_):
            proof=invalid_inflight[0]
            if proof is not None:
                top,bottom,before=proof
                after=queue_bytes()
                invalid_proofs.append(dict(top=top,bottom=bottom,unchanged=before==after,
                    changed_bytes=[i for i,(a,b) in enumerate(zip(before,after)) if a!=b]))
                invalid_inflight[0]=None
        def observe(_):
            if samples and samples[-1]['epoch']==epoch[0]:
                samples[-1]['presenter_rechecks']+=1
                samples[-1]['pending_rechecks']+=bool(gb.memory[frame_bank[0],0xd136]&128)
                return
            fields=[[gb.memory[frame_bank[0],base+off] for off in offsets]
                    for base in (0xd036,0xd0b6,0xd136,0xd236,0xd2b6,0xd336)]
            active=[i for i,row in enumerate(fields[0]) if row!=255 and not(row&64)]
            overflow=[i//2 for i in active if fields[0][i]&128]
            inversions=[]
            later_walls=[]
            entries=[]
            for i in active:
                col=i//2; row=fields[0][i]&15; style=fields[2][i]&127
                cell=row*32+col
                current=[gb.memory[frame_bank[0],0xd000+cell],gb.memory[frame_bank[0],0xd200+cell]]
                opaque=gb.memory[0xc1b8+4*col]+256*gb.memory[0xc1b9+4*col]
                fingerprint=(current==[fields[3][i],fields[4][i]] or
                    (current[0]==8+(style>>3) and current[1]&7==style&7 and not current[1]&8))
                entries.append(dict(slot=i,column=col,row=row,shape=fields[1][i],style=style,depth=fields[5][i],
                    conflict=bool(fields[0][i]&32),overflow=bool(fields[0][i]&128),
                    current_background=bool(fields[0][i]&16),
                    current=current,background=[fields[3][i],fields[4][i]],opaque_depth=opaque,
                    eligible=not(fields[0][i]&32) and fields[5][i]*4<=opaque+4 and (fingerprint or bool(fields[0][i]&16))))
            # The paired compositor reads one common background. A matching
            # neighbor therefore makes both disjoint intervals eligible;
            # safety checks must observe that actual aggregate ownership.
            for a,b in zip(entries,entries[1:]):
                if a['column']!=b['column'] or a['row']!=b['row'] or a['conflict'] or b['conflict']:continue
                alo=a['shape']&7;ahi=((a['shape']>>3)&7)+1
                blo=b['shape']&7;bhi=((b['shape']>>3)&7)+1
                if ((ahi<=blo or bhi<=alo) and a['depth']*4<=a['opaque_depth']+4 and
                    b['depth']*4<=b['opaque_depth']+4 and (a['eligible'] or b['eligible'])):
                    a['eligible']=b['eligible']=True
                    a['aggregate_eligible']=b['aggregate_eligible']=True
            for i,near in enumerate(offers):
                for far in offers[:i]:
                    if (near['column']==far['column'] and near['depth']<far['depth']
                        and max(near['top'],far['top'])<min(near['bottom'],far['bottom'])):
                        inversions.append(dict(earlier=far,later=near))
            for far in offers:
                for near in draws[far['draw_index']+1:]:
                    if (near['column']==far['column'] and near['depth']<far['depth']
                        and max(near['top'],far['top'])<min(near['bottom'],far['bottom'])):
                        later_walls.append(dict(queued=far,later=near))
            eligible_overlap=[]
            for pair in later_walls:
                far,near=pair['queued'],pair['later']
                for entry in entries:
                    lo=entry['row']*8+(entry['shape']&7)
                    hi=entry['row']*8+((entry['shape']>>3)&7)+1
                    if (entry['eligible'] and entry['column']==far['column'] and entry['depth']==far['depth']
                        and max(lo,near['top'],far['top'])<min(hi,near['bottom'],far['bottom'])):
                        eligible_overlap.append(dict(entry=entry,later=near))
            eligible_clip_overlap=[]
            for far in offers:
                for near in clips[far['clip_index']:]:
                    if near['column']!=far['column'] or near['depth']>=far['depth']: continue
                    for entry in entries:
                        lo=entry['row']*8+(entry['shape']&7)
                        hi=entry['row']*8+((entry['shape']>>3)&7)+1
                        if (entry['eligible'] and entry['column']==far['column'] and entry['depth']==far['depth']
                            and max(lo,near['top'],far['top'])<min(hi,near['bottom'],far['bottom'])):
                            eligible_clip_overlap.append(dict(entry=entry,later=near))
            disjoint_pairs=[]
            for a,b in zip(entries,entries[1:]):
                if a['column']!=b['column'] or a['row']!=b['row'] or a['conflict'] or b['conflict']: continue
                alo=a['shape']&7; ahi=((a['shape']>>3)&7)+1
                blo=b['shape']&7; bhi=((b['shape']>>3)&7)+1
                if ahi<=blo or bhi<=alo:
                    disjoint_pairs.append(dict(column=a['column'],row=a['row'],slots=[a['slot'],b['slot']],
                        intervals=[[alo,ahi],[blo,bhi]]))
            samples.append(dict(epoch=epoch[0],presenter_rechecks=0,pending_rechecks=0,
                active=len(active),overflow_columns=sorted(set(overflow)),
                pending_before=bool(fields[2][0]&128),compositor_called=False,
                compositor_calls=0,
                published=False,
                conflicting_cells=[dict(column=i//2,row=fields[0][i]&15)
                                   for i in active if fields[0][i]&32],
                offers=offers[:],nearer_later_overlap=inversions,
                later_nearer_wall_overlap=later_walls,
                eligible_later_nearer_wall_overlap=eligible_overlap,
                clipping_calls=len(clips),empty_clip_proofs=invalid_proofs[:],disjoint_same_cell_pairs=disjoint_pairs,
                eligible_later_nearer_clip_overlap=eligible_clip_overlap,entries=entries))
        gb.hook_register(bank,pc,observe,None)
        gb.hook_register(wall_bank,wall_pc,wall_offered,None)
        def composing(_):
            if samples:
                samples[-1]['compositor_called']=True
                samples[-1]['compositor_calls']+=1
        def composed(_):
            if samples:
                samples[-1]['pending_after']=bool(gb.memory[frame_bank[0],0xd136]&128)
        def published(_):
            if samples: samples[-1]['published']=True
        for name,callback in (('_paint_flat_faces',composing),('_cache_plane_background',composed),
                              ('_video_present',published)):
            address=symbols[name]
            gb.hook_register(address>>16,address&65535,callback,None)
        for name,callback in (('_reset_flat_faces',reset),('_queue_flat_faces',offered)):
            address=symbols[name]
            gb.hook_register(address>>16,address&65535,callback,None)
        if '_clip_flat_face_span' in symbols:
            address=symbols['_clip_flat_face_span']
            gb.hook_register(address>>16,address&65535,span_clipped,None)
            clip_bank=address>>16; clip_pc=address&65535
            next_pc=symbols['_queue_flat_faces']&65535
            assert symbols['_queue_flat_faces']>>16==clip_bank and next_pc>clip_pc
            native=data[clip_bank*0x4000+clip_pc-0x4000:clip_bank*0x4000+next_pc-0x4000]
            exits=[m.start() for m in re.finditer(rb'\xe8\x0a\xc9',native)]
            assert len(exits)==1, 'Partial-face clip epilogue changed; inspect native argument/return ABI'
            gb.hook_register(clip_bank,clip_pc+exits[0],span_returned,None)
        try:
            for index,case in enumerate(CASES):
                if index not in fixture_cases: continue
                if case[0]!=number: continue
                _,x,y,yaw,lines,scene=case
                for mode in MODES:
                    samples.clear()
                    camera.view(x-level.ox,level.oy-y,yaw,mode,hidden=range(level.objects))
                    clear_actors(gb); finish_pages(gb)
                    record=dict(index=index,mission=number,camera=[x,y,yaw],mode=mode,
                                lines=list(lines),scene=scene,samples=samples[:])
                    record['maximum_active']=max((s['active'] for s in samples),default=0)
                    record['overflow_columns']=sorted({col for s in samples for col in s['overflow_columns']})
                    record['nearer_later_overlap']=sum(len(s['nearer_later_overlap']) for s in samples)
                    record['later_nearer_wall_overlap']=sum(len(s['later_nearer_wall_overlap']) for s in samples)
                    record['eligible_later_nearer_wall_overlap']=sum(len(s['eligible_later_nearer_wall_overlap']) for s in samples)
                    record['eligible_later_nearer_clip_overlap']=sum(len(s['eligible_later_nearer_clip_overlap']) for s in samples)
                    record['conflicting_cells']=[cell for s in samples for cell in s['conflicting_cells']]
                    record['unconsumed_pending']=sum(s['published'] and s['pending_before'] and not s['compositor_called'] for s in samples)
                    record['empty_clip_calls']=sum(len(s['empty_clip_proofs']) for s in samples)
                    record['mutating_empty_clip_calls']=sum(not p['unchanged'] for s in samples for p in s['empty_clip_proofs'])
                    record['disjoint_same_cell_pairs']=sum(len(s['disjoint_same_cell_pairs']) for s in samples)
                    record['stale_pending_after']=sum(s.get('pending_after',False) for s in samples)
                    records.append(record)
        finally: gb.stop(save=False)
    result=dict(artifact=str(rom.resolve()),sha256=hashlib.sha256(data).hexdigest(),
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        measurement='Actual queued partial-wall spans, capacity fallback, publication activation, and later-wall occlusion; not RGB similarity.',
        fixture=str(fixture_path.resolve()),fixture_sha256=hashlib.sha256(fixture_path.read_bytes()).hexdigest(),
        unchanged=rom.read_bytes()==data,poses=len(records)//len(MODES),views=len(records),
        maximum_active=max((r['maximum_active'] for r in records),default=0),
        overflow_views=sum(bool(r['overflow_columns']) for r in records),
        conflicting_views=sum(bool(r['conflicting_cells']) for r in records),
        unconsumed_pending_views=sum(bool(r['unconsumed_pending']) for r in records),
        stale_pending_after_views=sum(bool(r['stale_pending_after']) for r in records),
        nearer_later_overlap_views=sum(bool(r['nearer_later_overlap']) for r in records),records=records)
    result['empty_clip_calls']=sum(r['empty_clip_calls'] for r in records)
    result['mutating_empty_clip_calls']=sum(r['mutating_empty_clip_calls'] for r in records)
    result['disjoint_same_cell_pair_views']=sum(bool(r['disjoint_same_cell_pairs']) for r in records)
    result['later_nearer_wall_overlap_views']=sum(bool(r['later_nearer_wall_overlap']) for r in records)
    result['eligible_later_nearer_wall_overlap_views']=sum(bool(r['eligible_later_nearer_wall_overlap']) for r in records)
    result['eligible_later_nearer_clip_overlap_views']=sum(bool(r['eligible_later_nearer_clip_overlap']) for r in records)
    output.write_text(json.dumps(result,indent=2)+'\n')
    assert result['unchanged'], 'ROM changed during the audit'
    print({key:result[key] for key in ('poses','views','maximum_active','overflow_views','conflicting_views',
        'nearer_later_overlap_views','later_nearer_wall_overlap_views','unconsumed_pending_views',
        'eligible_later_nearer_wall_overlap_views','eligible_later_nearer_clip_overlap_views','stale_pending_after_views',
        'empty_clip_calls','mutating_empty_clip_calls','disjoint_same_cell_pair_views','sha256')})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    p.add_argument('--wad',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--mission',type=int,choices=range(1,10))
    p.add_argument('--fixture',type=Path,default=FIXTURE)
    a=p.parse_args(); check(a.rom,a.wad,a.output,a.fixture,a.mission)
