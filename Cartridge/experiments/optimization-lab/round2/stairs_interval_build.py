"""Compile batched interval owner seeder in authenticated v50 FF tail."""
from pathlib import Path
import hashlib,json,re,sys
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(Path(__file__).parent))
from stairs_variant import run,build,BIN,BASE
O=ROOT/'build/optimization-lab/round2/stairs/interval';O.mkdir(parents=True,exist_ok=True)
helper=ROOT/'experiments/optimization-lab/round2/stairs_interval_helper.c';src=O/'helper.c';src.write_bytes(helper.read_bytes());raw=BASE.read_bytes();noi=Path(str(BASE)+'.debug/symbols.noi').read_text();sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',noi,re.M)}
run([BIN/'lcc','-c','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-I'+str(ROOT/'plugins/phobos/engine/include'),'-o',O/'helper.o',src],O/'helper-compile.log')
sym=(O/'helper.sym').read_text();externs=re.findall(r'^\s+(\S+)\s+\*+ GX',sym,re.M);assert all(x in sy for x in externs)
lk=O/'helper.lk';lk.write_text('\n'.join(['-mj','-i '+str(O/'helper.ihx'),'-b _CODE_255 = 0x6b00']+['-g '+x+' = '+hex(sy[x]&65535)for x in externs]+[str(O/'helper.o'),'-e'])+'\n');run([BIN/'sdldgb','-nf',lk],O/'helper-link.log')
data={};upper=0
for line in (O/'helper.ihx').read_text().splitlines():
 b=bytes.fromhex(line[1:]);assert sum(b)%256==0;n=b[0];at=int.from_bytes(b[1:3],'big');kind=b[3]
 if kind==0:data.update({upper+at+j:v for j,v in enumerate(b[4:4+n])})
 elif kind==4:upper=int.from_bytes(b[4:6],'big')<<16
assert min(data)==0x6b00 and max(data)<0x8000
assert all(raw[255*16384+at-0x4000]==255 for at in data)
entry=0x6b00+int(re.search(r'^\s*8\s+_lab_seed_owners\s+(\w+)\s+GR',sym,re.M)[1],16)
rom=build(ROOT/'experiments/optimization-lab/round2/stairs_interval_main.c',O,{'_lab_seed_owners':255<<16|entry,'b_lab_seed_owners':255});patched=bytearray(rom.read_bytes())
for at,v in data.items():patched[255*16384+at-0x4000]=v
patched[0x14e:0x150]=b'\0\0';patched[0x14e:0x150]=(sum(patched)&65535).to_bytes(2,'big');rom.write_bytes(patched)
noipath=Path(str(rom)+'.debug/symbols.noi');noipath.write_text(noipath.read_text()+f'DEF _lab_seed_owners {hex(255<<16|entry)}\n')
j=json.loads((O/'identity.json').read_text());j.update(sha256=hashlib.sha256(patched).hexdigest(),helper=dict(bank=255,start=hex(min(data)),end=hex(max(data)),bytes=len(data),entry=hex(entry),source_sha256=hashlib.sha256(src.read_bytes()).hexdigest()),scope=__doc__);(O/'identity.json').write_text(json.dumps(j,indent=2)+'\n');print(json.dumps(j,indent=2))
