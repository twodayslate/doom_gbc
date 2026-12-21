"""Generate a bounded native portal prototype without changing production.

Original vertices/BSP/seeder remain in bank462; new linedef mesh metadata
occupies bank498 only after proving that exact diagnostic bank is all FF.
"""
from pathlib import Path
from collections import defaultdict
import hashlib,importlib.util,json,math,re,struct,sys
from portal_compile import ROOT,OUT,Experiment
_spec=importlib.util.spec_from_file_location('portal_round3_native_variant',Path(__file__).parent/'native_variant.py');_linker=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_linker)
build,BASE,BASE_SHA=_linker.build,_linker.BASE,_linker.BASE_SHA

def metadata(e,cells,edges):
    ids={p:i for i,p in reversed(list(enumerate(e.vertices)))};ox=e.analysis['origin']['x'];oy=e.analysis['origin']['y'];normals=[(-1,0),(0,1),(0,-1),(1,0)];normids={n:i for i,n in enumerate(normals)}
    directory=bytearray();segments=bytearray();neighbors=bytearray();sectorcells=defaultdict(list)
    for cid,(cell,row)in enumerate(zip(cells,edges)):
        directory.extend(struct.pack('<HBB',len(neighbors),len(row),cell['sector']));sectorcells[cell['sector']].append(cid)
        for edge in row:
            a,b=tuple(edge['b']),tuple(edge['a']);aid,bid=ids[a],ids[b];near=cell['sector'];neighbor=edge['neighbor'];far=255 if neighbor==65535 else cells[neighbor]['sector'];sid=edge['linedef'];flags=128;axis=0
            if sid!=65535:
                line=e.lines[sid];side=line[5+edge['side']];other=line[6-edge['side']];assert near==e.sides[side][-1]
                expected=255 if other==65535 else e.sides[other][-1];assert far==expected
                flags=int(far==255)
                if far!=255 and e.sides[side][4].rstrip(b'\0')not in(b'',b'-'):flags|=2
                if e.sides[side][2].rstrip(b'\0')not in(b'',b'-'):flags|=4
                aa,bb=e.vertices[line[0]],e.vertices[line[1]];axis=int(abs(bb[1]-aa[1])>abs(bb[0]-aa[0]))
            ax,ay=a[0]-ox,oy-a[1];bx,by=b[0]-ox,oy-b[1];dx,dy=bx-ax,by-ay;g=math.gcd(dx,dy);normal=(dy//g,-dx//g)
            if normal not in normids:normids[normal]=len(normals);normals.append(normal)
            plane=normal[0]*ax+normal[1]*ay;assert -(1<<23)<=plane<(1<<23)
            segments.extend(struct.pack('<2H5B',aid,bid,near,far,flags,axis,normids[normal])+plane.to_bytes(3,'little',signed=True));neighbors.append(255 if neighbor==65535 else neighbor)
    assert len(normals)<=256
    seclist=bytearray();secdir=bytearray()
    for sec in range(85):
        row=sectorcells[sec];secdir.extend(bytes((len(seclist),len(row))));seclist.extend(row)
    blob=directory+segments+neighbors
    offsets=dict(PORTAL_CELL_COUNT=len(cells),PORTAL_EDGE_COUNT=len(neighbors),PORTAL_SEGS_OFFSET=len(directory),PORTAL_NEIGHBORS_OFFSET=len(directory)+len(segments),PORTAL_NORMALS_OFFSET=len(blob))
    blob+=b''.join(struct.pack('<2h',*n)for n in normals);offsets['PORTAL_SECTOR_DIRECTORY']=len(blob);blob+=secdir;offsets['PORTAL_SECTOR_CELLS']=len(blob);blob+=seclist
    # Reuse the exact authored Q256 table, but put its immutable bytes in the
    # already reserved high bank. The first full-link attempt exhausted the
    # low-code-bank allocator by 120 bytes with this table inline.
    trig=(ROOT/'plugins/phobos/engine/include/source_trig.inc').read_text()
    values=list(map(int,re.findall(r'-?\d+',trig.split('={',1)[1])))
    assert len(values)==256
    offsets['PORTAL_TRIG_OFFSET']=len(blob)
    trig_blob=struct.pack('<256h',*values)
    blob+=trig_blob
    assert len(blob)<=16384
    report=dict(bytes=len(blob),mesh_bytes=len(blob)-len(trig_blob),trig_bytes=len(trig_blob),trig_sha256=hashlib.sha256(trig_blob).hexdigest(),cells=len(cells),edges=len(neighbors),normals=len(normals),sector_cell_candidates=dict(min=min(map(len,sectorcells.values())),max=max(map(len,sectorcells.values())),mean=sum(map(len,sectorcells.values()))/85),offsets=offsets,sha256=hashlib.sha256(blob).hexdigest(),bank=498,original_source_bank462_preserved=True)
    return bytes(blob),offsets,report

def candidate(offsets):
    source=(ROOT/'build/optimization-lab/round2/retained-v52/source_bsp.c').read_text()
    source=source.replace('#include "source_trig.inc"','')
    constants='\n'.join('#define '+k+' '+str(v)+'u'for k,v in offsets.items())+'\n'
    helper=(Path(__file__).parent/'portal_runtime.inc').read_text()
    # Declarations precede projection/paint, definitions follow the existing
    # compiled-plane reader that the containment test reuses.
    source=source.replace('static uint8_t project_segment(void) {',constants+helper+'\nstatic uint8_t project_segment(void) {')
    source=source.replace('copy_rom(&source,SOURCE_BSP_NORMALS_OFFSET+', 'copy_rom(&portal_rom,PORTAL_NORMALS_OFFSET+')
    source=source.replace('S->cs=source_sin[(uint8_t)(G.yaw+64u)];S->sn=source_sin[G.yaw];',
        'copy_rom(&portal_rom,PORTAL_TRIG_OFFSET+(uint16_t)(uint8_t)(G.yaw+64u)*2u,&S->cs,2u);\n    copy_rom(&portal_rom,PORTAL_TRIG_OFFSET+(uint16_t)G.yaw*2u,&S->sn,2u);')
    source=source.replace('    if (!project_segment()) return 1;','')
    source=source.replace('    S->end=S->end>=157 ? 20 : (S->end+3)/8;','    S->end=S->end>=157 ? 20 : (S->end+3)/8;\n    if(S->start<PORTAL_FIRST)S->start=PORTAL_FIRST;\n    if(S->end>PORTAL_END)S->end=PORTAL_END;')
    source=source.replace('if (S->top[S->col]>=S->bottom[S->col] || S->owner[S->col]!=SEG->near) continue;','if (S->top[S->col]>=S->bottom[S->col] || S->owner[S->col]!=SEG->near || PORTAL_CELL_OF[S->col]!=PORTAL_CURRENT) continue;')
    begin=source.index('    S->child=SOURCE_BSP_ROOT;',source.index('uint8_t render_source_bsp(void)'))
    source=source[:begin]+'''    if(!portal_seed()){release_workspace();return 0;}
    PORTAL_SP=0;
    for(uint8_t first=0;first<20u;){
        uint8_t end=first+1u,cell=PORTAL_CELL_OF[first];
        while(end<20u && PORTAL_CELL_OF[end]==cell)++end;
        if(!portal_push(cell,first,end)){release_workspace();return 0;}
        first=end;
    }
    uint16_t visits=0;
    while(PORTAL_SP){
        if(++visits>PORTAL_CELL_COUNT*20u){release_workspace();return 0;}
        --PORTAL_SP;
        PORTAL_CURRENT=PORTAL_TASKS[PORTAL_SP].cell;
        PORTAL_FIRST=PORTAL_TASKS[PORTAL_SP].first;
        PORTAL_END=PORTAL_TASKS[PORTAL_SP].end;
        PortalCell rec;
        copy_rom(&portal_rom,(uint16_t)PORTAL_CURRENT*4u,&rec,4u);
        uint16_t edge=rec.first,end=edge+rec.count;
        for(;edge<end;++edge){
            copy_rom(&portal_rom,PORTAL_SEGS_OFFSET+edge*12u,SEG,12u);
            if(!project_segment())continue;
            if(SEG->flags&128u)portal_columns();
            else if(!paint_segment()){release_workspace();return 0;}
            if(S->closed==20u){release_workspace();return 1;}
            uint8_t neighbor;
            copy_rom(&portal_rom,PORTAL_NEIGHBORS_OFFSET+edge,&neighbor,1u);
            if(!portal_route(neighbor)){release_workspace();return 0;}
        }
        for(uint8_t col=PORTAL_FIRST;col<PORTAL_END;++col)
            if(PORTAL_CELL_OF[col]==PORTAL_CURRENT && S->top[col]<S->bottom[col]){release_workspace();return 0;}
    }
    release_workspace();return 0;
}
'''
    return source
def main():
    e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'));mesh=OUT/'linedef-mesh';cells=json.loads((mesh/'cells.json').read_text());edges=json.loads((mesh/'edges.json').read_text());blob,offsets,report=metadata(e,cells,edges)
    out=OUT/'native';out.mkdir(parents=True,exist_ok=True);(out/'mesh.bin').write_bytes(blob);(out/'metadata.json').write_text(json.dumps(report,indent=2)+'\n');source=out/'source.c';source.write_text(candidate(offsets));print(json.dumps(report),flush=True)
    rom=build(source,out/'linked')
    raw=bytearray(rom.read_bytes());base=BASE.read_bytes();assert hashlib.sha256(base).hexdigest()==BASE_SHA
    a,b=498*16384,499*16384;assert raw[a:b]==base[a:b]==bytes([255])*16384
    raw[a:b]=blob+bytes([255])*(16384-len(blob));raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big');rom.write_bytes(raw)
    identity=json.loads((out/'linked/identity.json').read_text());identity.update(sha256=hashlib.sha256(raw).hexdigest(),portal_metadata=report);(out/'linked/identity.json').write_text(json.dumps(identity,indent=2)+'\n');print(json.dumps(identity))
if __name__=='__main__':main()
