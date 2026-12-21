"""Full diagnostic compiled-plane variants with a separate upper-ROM table.
Records are copied into the expired node workspace; no new persistent RAM.
The data bank is authenticated all-FF before patching. No production changes.
"""
from pathlib import Path
import difflib,hashlib,json,math,struct,sys
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'experiments/optimization-lab'));from native_variant import build
LAB=ROOT/'experiments/optimization-lab/compiled-geometry';mode=sys.argv[1] if len(sys.argv)>1 else 'compiled';OUT=ROOT/('build/optimization-lab/source-'+mode);OUT.mkdir(exist_ok=True)
src=(ROOT/'experiments/optimization-lab/source-v49.c').read_text();base=(LAB/'baseline.c').read_text().strip();body=(LAB/(mode+'.c')).read_text().strip();assert base in src
# The native arithmetic kernel stages this descriptor; this full variant
# reads the identical actual descriptor through production upper copy_rom.
body=body.replace('    S->nx=DESC->nx;S->ny=DESC->ny;','    copy_rom(&lab_planes,S->seg_id*8u,(void*)0xa400u,8u);\n    S->nx=DESC->nx;S->ny=DESC->ny;')
extra='''typedef struct {int16_t nx,ny;int32_t plane;} SourceCompiledPlane;
#define DESC ((SourceCompiledPlane*)0xa400u)
static const Rom lab_planes={241u,(const uint8_t*)0xc000u};
'''
t=src.replace(base,body);at=t.index('static uint8_t project_segment');t=t[:at]+extra+t[at:]
source=LAB/('source-'+mode+'.c');source.write_text(t);(LAB/('source-'+mode+'.patch')).write_text(''.join(difflib.unified_diff(src.splitlines(True),t.splitlines(True),fromfile='v49/source_bsp.c',tofile=mode+'/source_bsp.c')))
rom=build(source,OUT);raw=bytearray(rom.read_bytes());b=(ROOT/'build/source-bsp/hangar-v49.bin').read_bytes();nv,nn,nl,ns,vo,no,lo,so=struct.unpack_from('<8H',b);v=[struct.unpack_from('<HH',b,vo+4*i)for i in range(nv)];records=bytearray()
for a,z,*_ in struct.iter_unpack('<HHBBBB',b[so:]):
 x,y=v[a];X,Y=v[z];dx,dy=X-x,Y-y;g=math.gcd(dx,dy);nx,ny=dy//g,-dx//g;records+=struct.pack('<hhi',nx,ny,nx*x+ny*y)
at=497*16384;assert raw[at:at+16384]==b'\xff'*16384;raw[at:at+len(records)]=records;raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big');rom.write_bytes(raw);(OUT/'planes.bin').write_bytes(records)
identity=json.loads((OUT/'identity.json').read_text());identity.update(sha256=hashlib.sha256(raw).hexdigest(),data_patches=[dict(bank=497,bytes=len(records),sha256=hashlib.sha256(records).hexdigest(),previous_all_FF=True)],transient_RAM=dict(bank=3,start='A400',bytes=8,owner='expired NODE before next traversal copy'))
(OUT/'identity.json').write_text(json.dumps(identity,indent=2)+'\n');print(json.dumps(identity))
