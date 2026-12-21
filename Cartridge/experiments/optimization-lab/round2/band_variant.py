"""Diagnostic hoisted-band module variant, based on official418a5727 build; not an official build."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess
ROOT=Path(__file__).resolve().parents[3]
BIN=Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin'
BASE=ROOT/'build/doom-lab-hoisted-bands.gbc'
def run(cmd,log):
 p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,text=True);log.write_text(p.stdout+p.stderr)
 if p.returncode:raise RuntimeError(log.read_text())
def build(src,out):
 out.mkdir(parents=True,exist_ok=True);source=out/'source_bsp.c';source.write_text(Path(src).read_text());(out/'source_bsp.h').write_bytes((ROOT/'plugins/phobos/engine/include/source_bsp.h').read_bytes())
 run([BIN/'lcc','-c','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-I'+str(ROOT/'plugins/phobos/engine/include'),'-o',out/'source_bsp.o',source],out/'compile.log')
 noi=Path(str(BASE)+'.debug/symbols.noi').read_text();sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',noi,re.M)}
 sym=(out/'source_bsp.sym').read_text();externs=re.findall(r'^\s+(\S+)\s+\*+ GX',sym,re.M);assert all(x in sy for x in externs)
 lk=out/'module.lk';lk.write_text('\n'.join(['-mj','-i '+str(out/'module.ihx'),'-b _CODE_255 = 0x4e03']+['-g '+x+' = '+hex(sy[x]&65535)for x in externs]+[str(out/'source_bsp.o'),'-e'])+'\n');run([BIN/'sdldgb','-nf',lk],out/'link.log')
 data={};upper=0
 for line in (out/'module.ihx').read_text().splitlines():
  b=bytes.fromhex(line[1:]);assert sum(b)%256==0;n=b[0];at=int.from_bytes(b[1:3],'big');kind=b[3]
  if kind==0:data.update({upper+at+j:v for j,v in enumerate(b[4:4+n])})
  elif kind==4:upper=int.from_bytes(b[4:6],'big')<<16
 bank=sy['_render_source_bsp']>>16;bound=sy['___func_VM_UI']&65535;assert sy['___func_VM_UI']==0x178a1;assert min(data)==0x4e03 and max(data)<bound,(hex(max(data)),hex(bound))
 raw=bytearray(BASE.read_bytes());assert hashlib.sha256(raw).hexdigest()=='418a5727a2d6dbc5870a02209ba428a7980a3d089afc6d34f66d138edb589202'
 for at,v in data.items():raw[bank*16384+at-0x4000]=v
 entry=0x4e03+int(re.search(r'^\s*8\s+_render_source_bsp\s+(\w+)\s+GR',sym,re.M)[1],16);old=sy['_render_source_bsp']&65535
 signature=bytes([0x1e,bank,0x21,old&255,old>>8]);replacement=bytes([0x1e,bank,0x21,entry&255,entry>>8]);sites=[];start=0
 while True:
  at=raw.find(signature,start)
  if at<0:break
  if not bank*16384<=at<(bank+1)*16384:sites.append(at);raw[at:at+5]=replacement
  start=at+5
 assert len(sites)==1,sites
 raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big');rom=out/'diagnostic.gbc';rom.write_bytes(raw)
 debug=Path(str(rom)+'.debug');debug.mkdir(exist_ok=True);noi=re.sub(r'^DEF _render_source_bsp 0x\w+$',f'DEF _render_source_bsp {hex(bank<<16|entry)}',noi,flags=re.M);(debug/'symbols.noi').write_text(noi)
 r=dict(kind=__doc__,rom=str(rom),sha256=hashlib.sha256(raw).hexdigest(),baseline_sha256=hashlib.sha256(BASE.read_bytes()).hexdigest(),bytes=max(data)-min(data)+1,bank=bank,entry=entry,sites=sites);(out/'identity.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r));return rom
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('out',type=Path);a=p.parse_args();build(a.source.resolve(),a.out.resolve())
