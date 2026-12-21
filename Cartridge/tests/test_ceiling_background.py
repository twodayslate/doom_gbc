"""Compare final ceiling RGB with the untouched plane before native wall drawing.

WAD visibility, finite wall boundaries, and plane identity are independent of
native rendering. The documented dither renderer uses one view-wide distance
ramp for plain indoor ceilings. Compare its pre-wall background to final pixels
only where the original WAD independently exposes a non-sky, non-red ceiling.
Distinctive red source flats have their own renderer and are explicitly excluded.
Wall-owned native pixels and source finite corners are excluded. No instruction
or render data writes. Original Doom colors are not claimed to match this ramp.
"""
import argparse, hashlib, json, math, re, sys
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tests'),str(ROOT/'tools')]
from test_episode_consistency import Camera, Mission, Wad
from test_ledge_visibility import clear_actors, finish_pages
from test_surface_joins import displayed_ink, original_sector
from test_walls import Reference
from test_wall_straightness import CASES, PROJECTION, wall_samples, segments
from flat_materials import red_flat


def ceiling_mask(ref, wad, mission, x, y, yaw, eye):
    red = {i for i,s in enumerate(ref.sectors) if red_flat(wad,s[3].rstrip(bytes(1)).decode())}
    labels, edges=wall_samples(ref,x,y,yaw,eye)
    eligible=np.zeros((112,160),bool)
    for col in range(160):
        hits=ref.intersections((x,y),yaw,(col-.5)/2)
        for row in range(56):
            for depth,_,floor,ceiling,bf,bc,far,side,_,_ in hits:
                z=eye+(56-row-.5)*depth/PROJECTION
                if z<=floor: break
                if z>=ceiling:
                    sec=ref.sectors[side[-1]]
                    eligible[row,col]=(side[-1] not in red and sec[3].rstrip(bytes(1))!=b'F_SKY1')
                    break
                if far==65535 or (z>bc and bc<ceiling) or (z<bf and bf>floor) or side[4].rstrip(b'\0')!=b'-': break
    # Native strips approximate finite original corners: only centers at least
    # two source pixels inside one same-linedef silhouette are sampled.
    _,keys=edges['ceiling']
    columns=[]
    for span in segments(keys):
        columns.extend(c for c in span[2:-2] if c%8==3)
    cols=np.zeros(160,bool); cols[columns]=True
    return eligible & cols[None,:],edges


def decode_saved(gb,saved):
    lcd=int(gb.memory[0xff40])
    tiles,attrs=saved
    vram=np.asarray([gb.memory[b,0x8000:0x9800] for b in (0,1)])
    y,x=np.indices((112,160))
    tile=tiles[y//8,x//8].astype(int); attr=attrs[y//8,x//8].astype(int)
    if not lcd&16:tile=np.where(tile<128,tile+256,tile)
    row=np.where(attr&64,7-y%8,y%8); bit=np.where(attr&32,x%8,7-x%8)
    bank=(attr>>3)&1; address=tile*16+2*row
    ink=((vram[bank,address]>>bit)&1)|(((vram[bank,address+1]>>bit)&1)<<1)
    old=gb.memory[0xff68]; raw=[]
    for i in range(64):gb.memory[0xff68]=i;raw.append(gb.memory[0xff69])
    gb.memory[0xff68]=old
    packed=np.asarray(raw[::2],np.uint16)|(np.asarray(raw[1::2],np.uint16)<<8)
    colors=np.stack([(packed>>s)&31 for s in (0,5,10)],axis=-1).reshape(8,4,3)*8
    return colors[attr&7,ink].astype(np.int16)


def check(rom,wadpath,output,evidence,modes=(1,3),strict=False):
    raw=rom.read_bytes();wad=Wad(wadpath);mission=Mission(raw,wad,7);ref=Reference(wad,7)
    symbols_path=Path(str(rom)+'.debug/symbols.noi')
    sym={name:int(value,16) for name,value in re.findall(r'^DEF (\S+) (0x\w+)$',symbols_path.read_text(),re.M)}
    cam=Camera(raw,mission,7,readiness_refreshes=900);gb=cam.gb
    obs={'active':False,'base':{},'published':None,'wall':{},'lastmask':None,'count':0}
    def planes(_):
        if obs['active']:
            page=int(gb.memory[0xff70])&7
            assert page in (2,3),('native render page',page)
            obs['base'][page]=tuple(np.asarray(gb.memory[page,start:start+448]).reshape(14,32).copy() for start in (0xd000,0xd200))
            obs['wall'][page]=np.zeros((112,160),bool)
            obs['count']+=1
    def strip(_):
        if not obs['active']: return
        page=int(gb.memory[0xff70])&7;col=int(gb.memory[0xffa8])
        top=max(int(gb.register_file.C),int(gb.memory[0xff9d]));bottom=min(int(gb.register_file.B),int(gb.memory[0xff9e]))
        if page in obs['wall'] and 0<=col<20 and 0<=top<bottom<=112:obs['wall'][page][top:bottom,col*8:col*8+8]=True
    def stage(_):
        if obs['active']:
            page=int(gb.memory[0xc28a] or gb.memory[0xc289]);obs['staged']=(page,obs['base'].get(page),obs['wall'].get(page))
    def publish(_):
        if obs['active'] and 'staged' in obs:
            page,base,mask=obs['staged']
            if base is not None:
                obs['published']=(page,tuple(v.copy() for v in base));obs['lastmask']=mask.copy()
    hooks=[]
    def add(value,callback):gb.hook_register(value>>16,value&65535,callback,None);hooks.append((value>>16,value&65535))
    add(sym['_draw_native_columns'],planes);add(sym['_draw_strip_clipped'],strip);add(sym['_video_present'],stage)
    begin,end=sym['_video_present'],sym['_video_hud'];assert begin>>16==end>>16
    off=(begin>>16)*0x4000+(begin&65535)-0x4000;code=raw[off:off+end-begin]
    commits=[begin+i+2 for i in range(len(code)-1) if code[i:i+2]==b'\xe0\x40'];assert len(commits)==2
    for v in commits:add(v,publish)
    rows=[]
    try:
        for scene,number,x,y,yaw in CASES:
            sector=original_sector(ref,wad,number,x,y);eye=ref.sectors[sector][0]+41
            eligible,edges=ceiling_mask(ref,wad,number,x,y,yaw,eye)
            for mode in modes:
                obs.update(active=False,base={},wall={},published=None,lastmask=None,count=0)
                gb=cam.view(x-mission.ox,mission.oy-y,yaw,mode,hidden=range(mission.objects));clear_actors(gb)
                obs['active']=True;finish_pages(gb);obs['active']=False
                assert obs['published'] is not None,(scene,yaw,mode,'no published base')
                base=decode_saved(gb,obs['published'][1]);_,final=displayed_ink(gb,with_rgb=True)
                mask=eligible & ~obs['lastmask']
                diff=np.any(base!=final,axis=2)&mask
                patches=[]
                targets=[(43,8,10)] if scene=='doorway-rise' and yaw==88 else [(83,16,18),(91,8,13),(107,0,4)] if scene=='doorway-rise-reverse' else []
                for px,start,stop in targets:
                    patches.append(dict(x=px,rows=[start,stop],baseline_rgb=base[start:stop,px].tolist(),final_rgb=final[start:stop,px].tolist(),matched=bool(np.array_equal(base[start:stop,px],final[start:stop,px])),independent_original_ceiling=eligible[start:stop,px].tolist(),native_wall=obs['lastmask'][start:stop,px].tolist()))
                # An observer must have no visible effect. Run the same pose
                # with all observation hooks removed and compare the full LCD.
                hooked=gb.screen.ndarray.copy()
                for bank,address in hooks:gb.hook_deregister(bank,address)
                gb=cam.view(x-mission.ox,mission.oy-y,yaw,mode,hidden=range(mission.objects));clear_actors(gb);finish_pages(gb)
                exact=bool(np.array_equal(hooked,gb.screen.ndarray));assert exact,(scene,yaw,mode,'observer changed LCD')
                add_again=[(sym['_draw_native_columns'],planes),(sym['_draw_strip_clipped'],strip),(sym['_video_present'],stage)]+[(v,publish) for v in commits]
                hooks=[]
                for v,fn in add_again:add(v,fn)
                failures=[dict(x=int(xx),y=int(yy),baseline=base[yy,xx].tolist(),final=final[yy,xx].tolist()) for yy,xx in np.argwhere(diff)]
                row=dict(scene=scene,camera=[x,y,yaw],mode=mode,readiness=cam.last_readiness,initial_plane_captures=obs['count'],published_buffer=obs['published'][0],source_eligible_pixels=int(mask.sum()),coverage_exclusion='Original sky/red feature ceilings and finite source endpoints; native wall-owned pixels.',ceiling_rgb_mismatches=int(diff.sum()),mismatches=failures,known_prior_patches=patches,observer_final_LCD_exact=exact)
                rows.append(row)
                if evidence:
                    evidence.mkdir(parents=True,exist_ok=True);stem=f'{scene}-yaw{yaw}-mode{mode}'
                    Image.fromarray(base.astype(np.uint8)).save(evidence/(stem+'-pre-wall.png'))
                    Image.fromarray(final.astype(np.uint8)).save(evidence/(stem+'-final.png'))
                    np.savez_compressed(evidence/(stem+'-pixels.npz'),baseline=base,final=final,eligible=eligible,checked=mask,wall=obs['lastmask'],mismatch=diff)
                print(json.dumps({k:row[k] for k in ('scene','camera','mode','source_eligible_pixels','ceiling_rgb_mismatches','observer_final_LCD_exact')}),flush=True)
    finally:
        gb.stop(save=False)
    result=dict(rom=str(rom.resolve()),rom_sha256=hashlib.sha256(raw).hexdigest(),artifact_unchanged=rom.read_bytes()==raw,script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),wad_sha256=hashlib.sha256(wadpath.read_bytes()).hexdigest(),method=__doc__,records=rows,total_eligible_pixels=sum(r['source_eligible_pixels'] for r in rows),total_mismatches=sum(r['ceiling_rgb_mismatches'] for r in rows),all_observer_final_LCD_exact=all(r['observer_final_LCD_exact'] for r in rows))
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,indent=2)+'\n')
    result['known_prior_patch_checks']=sum(len(r['known_prior_patches']) for r in rows)
    result['known_prior_patch_failures']=sum(not p['matched'] for r in rows for p in r['known_prior_patches'])
    result['ceiling_rows_covered']=all(r['source_eligible_pixels'] > 0 for r in rows)
    output.write_text(json.dumps(result,indent=2)+'\n')
    assert result['artifact_unchanged']
    assert len(rows)==len(CASES)*len(modes), 'Incomplete camera/mode coverage'
    assert result['ceiling_rows_covered'], 'Source-visible plain ceiling coverage missing'
    assert result['known_prior_patch_checks']==4*len(modes), 'Prior ceiling spill coverage missing'
    if strict:
        assert result['total_mismatches']==0,result['total_mismatches']
        assert result['known_prior_patch_failures']==0,result['known_prior_patch_failures']
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--rom',type=Path,required=True);p.add_argument('--wad',type=Path,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--evidence',type=Path);p.add_argument('--modes',nargs='+',type=int,default=(1,3));p.add_argument('--strict',action='store_true');a=p.parse_args();check(a.rom,a.wad,a.report,a.evidence,tuple(a.modes),a.strict)
