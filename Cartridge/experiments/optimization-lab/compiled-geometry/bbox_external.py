"""Actual native full-frustum diagnostic, helper in baseline FF bank255 tail.
Extra BANKED call overhead is explicitly part of this experiment. A future
same-bank integration can avoid that overhead but cannot be claimed here.
"""
from pathlib import Path
import difflib,hashlib,importlib.util,json,re,sys
ROOT=Path(__file__).resolve().parents[3];LAB=ROOT/'experiments/optimization-lab/compiled-geometry';OUT=ROOT/'build/optimization-lab/bbox-frustum-external';OUT.mkdir(exist_ok=True)
p=ROOT/'experiments/optimization-lab/transform_tables/full_helpers.py';oldargs=sys.argv;sys.argv=[str(p),'no-top-level-variants'];spec=importlib.util.spec_from_file_location('helper_linker',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);sys.argv=oldargs
s=(LAB/'source-bbox-frustum.c').read_text();a=s.index('static uint8_t source_bbox_visible(');b=s.index('\nuint8_t render_source_bsp',a);fn=s[a:b].strip();main=s[:a]+'uint8_t lab_bbox_visible(uint8_t side) BANKED;\n'+s[b:];main=main.replace('source_bbox_visible(S->side^1u)','lab_bbox_visible(S->side^1u)')
math=(ROOT/'plugins/phobos/engine/include/shore_math.inc').read_text();math=math[math.index('static int32_t shore_multiply16('):math.index('/* Multiply staged signed32')]
helper='#pragma bank 255\n#include "doom.h"\n#include "source_bsp.h"\n'+math+'\n#define NODE ((SourceBspNode*)0xa400u)\n'+fn.replace('static uint8_t source_bbox_visible(uint8_t side)','uint8_t lab_bbox_visible(uint8_t side) BANKED').replace('S->cs','(*(int16_t*)0xa4aeu)').replace('S->sn','(*(int16_t*)0xa4b0u)')
helperdata,hsy=m.compile_link(helper,OUT,'helper',0x6500);extras={'_lab_bbox_visible':(255<<16)|hsy['_lab_bbox_visible'],'b_lab_bbox_visible':255};data,msy=m.compile_link(main,OUT,'source_bsp',0x4000,extras);assert max(data)<0x5b04
raw=m.raw;assert raw[255*16384+0x2500:256*16384]==b'\xff'*(0x8000-0x6500);r=bytearray(raw)
for at,v in helperdata.items():r[255*16384+at-0x4000]=v
for at,v in data.items():r[247*16384+at-0x4000]=v
old=m.symbols['_render_source_bsp']&65535;new=msy['_render_source_bsp'];triple=bytes((0x1e,247,0x21,old&255,old>>8));replacement=bytes((0x1e,247,0x21,new&255,new>>8));sites=[];at=0
while True:
 at=r.find(triple,at)
 if at<0:break
 if at//16384!=247:sites.append(at);r[at:at+5]=replacement
 at+=5
assert len(sites)==1
r[0x14e:0x150]=b'\0\0';r[0x14e:0x150]=(sum(r)&65535).to_bytes(2,'big');rom=OUT/'diagnostic.gbc';rom.write_bytes(r);dbg=Path(str(rom)+'.debug');dbg.mkdir(exist_ok=True);noi=re.sub(r'^DEF _render_source_bsp 0x\w+$','DEF _render_source_bsp '+hex((247<<16)|new),m.noi,flags=re.M);(dbg/'symbols.noi').write_text(noi)
(LAB/'source-bbox-frustum-external.c').write_text(main);(LAB/'bbox-frustum-helper.c').write_text(helper)
report=dict(scope=__doc__,kind='diagnostic helper injection; not official',baseline_sha256=hashlib.sha256(raw).hexdigest(),sha256=hashlib.sha256(r).hexdigest(),main_code_bytes=len(data),helper_code_bytes=len(helperdata),helper_range=[hex(min(helperdata)),hex(max(helperdata))],helper_bank=255,main_bank=247,rom=str(rom),input_source_sha256=hashlib.sha256(main.encode()).hexdigest(),helper_sha256=hashlib.sha256(helper.encode()).hexdigest())
(OUT/'identity.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
