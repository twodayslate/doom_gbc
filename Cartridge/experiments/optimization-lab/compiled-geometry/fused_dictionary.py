"""Fused schema2 diagnostic: compact12B nodes,12B segs and normal dictionary.
All permanent geometry fits the original bank462. SourceState.seg grows4B;
naked depth load and offset assertion move explicitly fromBE toC2.
No production source, importer or schema1 compiler output is modified.
"""
from pathlib import Path
import difflib,hashlib,json,math,struct,sys
ROOT=Path(__file__).resolve().parents[3];LAB=ROOT/'experiments/optimization-lab/compiled-geometry';OUT=ROOT/'build/optimization-lab/fused-dictionary';OUT.mkdir(exist_ok=True);sys.path.insert(0,str(ROOT/'experiments/optimization-lab'));from native_variant import build
b=(ROOT/'build/source-bsp/hangar-v49.bin').read_bytes();nv,nn,nl,ns,vo,no,lo,so=struct.unpack_from('<8H',b);verts=[struct.unpack_from('<HH',b,vo+4*i)for i in range(nv)];segs=list(struct.iter_unpack('<HHBBBB',b[so:]));normals=[(-1,0),(0,1),(0,-1),(1,0)];records=bytearray();planes=[]
for i,(a,z,*_)in enumerate(segs):
 x,y=verts[a];X,Y=verts[z];dx,dy=X-x,Y-y;g=math.gcd(dx,dy);normal=(dy//g,-dx//g)
 if normal not in normals:normals.append(normal)
 assert len(normals)<=256
 nx,ny=normal;p=nx*x+ny*y;assert -(1<<23)<=p<(1<<23);planes.append(p)
 records+=b[so+8*i:so+8*i+8]+bytes([normals.index(normal)])+(p&0xffffff).to_bytes(3,'little')
leaves_offset=no+nn*12;segs_offset=leaves_offset+nl*4;normals_offset=segs_offset+ns*12
fused=bytearray(struct.pack('<8H',nv,nn,nl,ns,vo,no,leaves_offset,segs_offset));fused+=b[vo:no]
for i in range(nn):n=b[no+28*i:no+28*i+28];fused+=n[:8]+n[24:28]
fused+=b[lo:so]+records+b''.join(struct.pack('<hh',*n)for n in normals);assert len(fused)==15020 and normals_offset==14448
s=(LAB/'source-compiled-fast-compact.c').read_text();s=s.replace('typedef struct { int16_t x,y,dx,dy;uint16_t children[2]; } SourceHotNode;','''typedef struct { int16_t x,y,dx,dy;uint16_t children[2]; } SourceHotNode;
typedef struct {uint16_t a,b;uint8_t near,far,flags,axis,normal,plane[3];} SourceCompiledSeg;
typedef char SourceCompiledSegSize[(sizeof(SourceCompiledSeg)==12u)?1:-1];''')
s=s.replace('    SourceBspSeg seg;','    SourceCompiledSeg seg;').replace('#define SEG ((SourceBspSeg *)0xa420u)','#define SEG ((SourceCompiledSeg *)0xa420u)')
s=s.replace('offsetof(SourceState,depth)==0xbeu','offsetof(SourceState,depth)==0xc2u').replace('ld hl,#0xa4be','ld hl,#0xa4c2')
a=s.index('typedef struct {int16_t nx,ny;int32_t plane;} SourceCompiledPlane;');z=s.index('static uint8_t project_segment',a)
s=s[:a]+'''typedef char SourceCompiledPlaneOffset[(offsetof(SourceState,seg)+offsetof(SourceCompiledSeg,plane)==0x29u)?1:-1];
static int32_t read_compiled_plane(void) NAKED {
    __asm
        ld hl,#0xa429
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld e,(hl)
        ld a,e
        add a,a
        sbc a,a
        ld d,a
        ret
    __endasm;
}
'''+s[z:]
old='''    copy_rom(&lab_planes,S->seg_id*8u,(void*)0xa400u,8u);
    S->nx=DESC->nx;S->ny=DESC->ny;
    S->plane=DESC->plane-source_multiply16(S->nx,(int16_t)G.x)-source_multiply16(S->ny,(int16_t)G.y);'''
new=f'''    if (SEG->normal<4u) {{
        S->nx=SEG->normal==0u ? -1 : SEG->normal==3u ? 1 : 0;
        S->ny=SEG->normal==1u ? 1 : SEG->normal==2u ? -1 : 0;
    }} else {{
        copy_rom(&source,{normals_offset}u+(uint16_t)SEG->normal*4u,NODE,4u);
        S->nx=NODE->x;S->ny=NODE->y;
    }}
    S->plane=read_compiled_plane()-source_multiply16(S->nx,(int16_t)G.x)-source_multiply16(S->ny,(int16_t)G.y);'''
assert old in s;s=s.replace(old,new);old='5664u+S->seg_id*8u,SEG,8u';assert old in s;s=s.replace(old,'5664u+S->seg_id*12u,SEG,12u')
source=LAB/'source-fused-dictionary.c';source.write_text(s);base=(ROOT/'experiments/optimization-lab/source-v49.c').read_text();(LAB/'source-fused-dictionary.patch').write_text(''.join(difflib.unified_diff(base.splitlines(True),s.splitlines(True),fromfile='v49/source_bsp.c',tofile='fused-dictionary/source_bsp.c')))
rom=build(source,OUT);raw=bytearray(rom.read_bytes());at=462*16384;assert raw[at:at+len(b)]==b;assert len(fused)<=16384;raw[at:at+len(fused)]=fused
raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big');rom.write_bytes(raw);(OUT/'geometry-schema2.bin').write_bytes(fused)
j=json.loads((OUT/'identity.json').read_text());j.update(sha256=hashlib.sha256(raw).hexdigest(),data_patches=[dict(bank=462,bytes=len(fused),old_bytes=len(b),sha256=hashlib.sha256(fused).hexdigest(),normal_count=len(normals),normals_offset=normals_offset,plane_min=min(planes),plane_max=max(planes),signed24_proved=True)],scratch=dict(node_workspace_bytes=28,node_disk_bytes=12,seg_bytes=12,depth_offset='C2',plane_load='A429..A42B',normal_scratch='expired NODE A400..A403'))
(OUT/'identity.json').write_text(json.dumps(j,indent=2)+'\n');print(json.dumps(j))
