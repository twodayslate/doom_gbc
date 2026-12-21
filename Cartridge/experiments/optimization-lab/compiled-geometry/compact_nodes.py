"""Diagnostic 12-byte hot BSP-node experiment; no production data changes.
The source's 28-byte node workspace allocation remains unchanged to preserve
all fixed scratch/depth addresses; only the ROM record and copy size shrink.
"""
from pathlib import Path
import hashlib,json,struct,subprocess,sys
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'experiments/optimization-lab'));from native_variant import build
lab=ROOT/'experiments/optimization-lab/compiled-geometry';out=ROOT/'build/optimization-lab/compact-nodes';out.mkdir(exist_ok=True)
src=(ROOT/'experiments/optimization-lab/source-v49.c').read_text()
t=src.replace('typedef struct {\n    uint16_t x,y;','typedef struct { int16_t x,y,dx,dy;uint16_t children[2]; } SourceHotNode;\ntypedef struct {\n    uint16_t x,y;',1).replace('#define NODE ((SourceBspNode *)0xa400u)','#define NODE ((SourceHotNode *)0xa400u)')
t=t.replace('SOURCE_BSP_LEAVES_OFFSET','4716u').replace('SOURCE_BSP_SEGS_OFFSET','5664u').replace('S->child*28u,NODE,28u','S->child*12u,NODE,12u')
assert t.count('S->child*12u,NODE,12u')==2
source=lab/'source-compact-nodes.c';source.write_text(t)
rom=build(source,out);raw=bytearray(rom.read_bytes());baseline=(ROOT/'build/source-bsp/hangar-v49.bin').read_bytes();nv,nn,nl,ns,vo,no,lo,so=struct.unpack_from('<8H',baseline)
compact=bytearray(struct.pack('<8H',nv,nn,nl,ns,vo,no,4716,5664));compact+=baseline[vo:no]
for i in range(nn):node=baseline[no+28*i:no+28*i+28];compact+=node[:8]+node[24:28]
compact+=baseline[lo:so]+baseline[so:];assert len(compact)==len(baseline)-16*nn==11520
at=462*16384;assert raw[at:at+len(baseline)]==baseline
raw[at:at+len(baseline)]=compact+b'\xff'*(len(baseline)-len(compact));raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big');rom.write_bytes(raw)
(out/'hot-bsp.bin').write_bytes(compact)
identity=json.loads((out/'identity.json').read_text());identity.update(sha256=hashlib.sha256(raw).hexdigest(),data_patches=[dict(bank=462,old_bytes=len(baseline),new_bytes=len(compact),saved_bytes=len(baseline)-len(compact),old_sha256=hashlib.sha256(baseline).hexdigest(),new_sha256=hashlib.sha256(compact).hexdigest())]);(out/'identity.json').write_text(json.dumps(identity,indent=2)+'\n');print(json.dumps(identity))
