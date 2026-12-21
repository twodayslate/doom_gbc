"""Diagnostic patch of the exact existing54-byte source pack entry only."""
from pathlib import Path
import argparse,hashlib,json,re
from native_variant import ROOT,BIN,BASE,run
p=argparse.ArgumentParser();p.add_argument('--base',type=Path,default=BASE);p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
source=Path(__file__).with_name('zero-copy-pack.c')
run([BIN/'lcc','-c','-Wf--std-sdcc11','-o',out/'pack.o',source],out/'compile.log')
lk=out/'pack.lk';lk.write_text('-mj\n-i '+str(out/'pack.ihx')+'\n-b _CODE_255 = 0x7578\n'+str(out/'pack.o')+'\n-e\n')
run([BIN/'sdldgb','-nf',lk],out/'link.log')
raw=bytearray(a.base.read_bytes());data={}
for line in (out/'pack.ihx').read_text().splitlines():
 b=bytes.fromhex(line[1:]);assert sum(b)%256==0
 if b[3]==0:
  at=int.from_bytes(b[1:3],'big')
  for j,v in enumerate(b[4:4+b[0]]):data[at+j]=v
assert min(data)==0x7578 and max(data)<0x75ae
for at,v in data.items():raw[238*16384+at-16384]=v
raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big')
rom=out/'diagnostic.gbc';rom.write_bytes(raw);debug=Path(str(rom)+'.debug');debug.mkdir(exist_ok=True)
(debug/'symbols.noi').write_bytes(Path(str(a.base)+'.debug/symbols.noi').read_bytes())
r=dict(baseline=str(a.base),baseline_sha256=hashlib.sha256(a.base.read_bytes()).hexdigest(),sha256=hashlib.sha256(raw).hexdigest(),patch_bytes=len(data),start=hex(min(data)),end=hex(max(data)),kind=__doc__)
(out/'identity.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
