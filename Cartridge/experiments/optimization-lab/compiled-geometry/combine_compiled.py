"""Combined diagnostic compiled planes + exact primitive multiplication.
Optional compact nodes reduce only ROM record size; scratch ABI is preserved.
"""
from pathlib import Path
import difflib,hashlib,json,struct,sys
ROOT=Path(__file__).resolve().parents[3];LAB=ROOT/'experiments/optimization-lab/compiled-geometry';sys.path.insert(0,str(ROOT/'experiments/optimization-lab'));from native_variant import build
compact='--compact' in sys.argv;name='compiled-fast-compact'if compact else'compiled-fast';OUT=ROOT/('build/optimization-lab/'+name);OUT.mkdir(exist_ok=True)
s=(LAB/'source-compiled.c').read_text();t=s.replace('shore_multiply16(', 'source_multiply16(');at=t.index('/* This path owns');t=t[:at]+(LAB/'source_multiply16.inc').read_text()+'\n'+t[at:]
math=(ROOT/'plugins/phobos/engine/include/shore_math.inc').read_text();i=math.index('static int32_t shore_multiply(');j=math.index('static int32_t shore_multiply16(');math=math[:i]+math[j:];t=t.replace('#include "shore_math.inc"',math)
if compact:
 t=t.replace('typedef struct {\n    uint16_t x,y;','typedef struct { int16_t x,y,dx,dy;uint16_t children[2]; } SourceHotNode;\ntypedef struct {\n    uint16_t x,y;',1).replace('#define NODE ((SourceBspNode *)0xa400u)','#define NODE ((SourceHotNode *)0xa400u)')
 t=t.replace('SOURCE_BSP_LEAVES_OFFSET','4716u').replace('SOURCE_BSP_SEGS_OFFSET','5664u').replace('S->child*28u,NODE,28u','S->child*12u,NODE,12u')
source=LAB/('source-'+name+'.c');source.write_text(t);prod=(ROOT/'experiments/optimization-lab/source-v49.c').read_text();(LAB/('source-'+name+'.patch')).write_text(''.join(difflib.unified_diff(prod.splitlines(True),t.splitlines(True),fromfile='v49/source_bsp.c',tofile=name+'/source_bsp.c')))
rom=build(source,OUT);raw=bytearray(rom.read_bytes());planes=(ROOT/'build/optimization-lab/source-compiled/planes.bin').read_bytes();at=497*16384;assert raw[at:at+16384]==b'\xff'*16384;raw[at:at+len(planes)]=planes
patches=[dict(bank=497,bytes=len(planes),sha256=hashlib.sha256(planes).hexdigest())]
if compact:
 baseline=(ROOT/'build/source-bsp/hangar-v49.bin').read_bytes();data=(ROOT/'build/optimization-lab/compact-nodes/hot-bsp.bin').read_bytes();at=462*16384;assert raw[at:at+len(baseline)]==baseline;raw[at:at+len(baseline)]=data+b'\xff'*(len(baseline)-len(data));patches.append(dict(bank=462,old_bytes=len(baseline),new_bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big');rom.write_bytes(raw);j=json.loads((OUT/'identity.json').read_text());j.update(sha256=hashlib.sha256(raw).hexdigest(),data_patches=patches);(OUT/'identity.json').write_text(json.dumps(j,indent=2)+'\n');print(json.dumps(j))
