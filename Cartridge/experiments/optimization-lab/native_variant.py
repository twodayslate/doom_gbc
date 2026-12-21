"""Link one isolated release module against authenticated v49 externals.

This makes a diagnostic patched ROM, NOT an official project build. Only the
reserved source module bank is overwritten; external banked calls retain
their actual v49 addresses. Final promoted code still needs an official build.
"""
from pathlib import Path
import argparse, hashlib, json, re, subprocess

ROOT=Path(__file__).resolve().parents[2]
BIN=Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin'
BASE=ROOT/'build/doom-source-bsp-v49.gbc'

def run(cmd, log):
    r=subprocess.run(list(map(str,cmd)),capture_output=True,text=True,cwd=ROOT)
    log.write_text(r.stdout+r.stderr)
    if r.returncode: raise RuntimeError(log.read_text())

def build(source, out):
    out.mkdir(parents=True,exist_ok=True)
    src=out/'source_bsp.c';src.write_text(Path(source).read_text())
    # Diagnostic variants target immutable schema1/v49, even after the
    # production importer advances to a different optimized record layout.
    (out/'source_bsp.h').write_bytes(Path(__file__).with_name('source_bsp-v49.h').read_bytes())
    run([BIN/'lcc','-c','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000',
         '-I'+str(ROOT/'plugins/phobos/engine/include'),'-o',out/'source_bsp.o',src],out/'compile.log')
    syms={k:int(v,16) for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(BASE)+'.debug/symbols.noi').read_text(),re.M)}
    sym=(out/'source_bsp.sym').read_text()
    externs=re.findall(r'^\s+(\S+)\s+\*+ GX',sym,re.M)
    missing=[x for x in externs if x not in syms]
    if missing: raise ValueError(missing)
    args=['-mj','-i '+str(out/'module.ihx'),'-b _CODE_255 = 0x4000']
    args+=['-g '+x+' = '+hex(syms[x]&65535) for x in externs]
    args += [str(out/'source_bsp.o'),'-e']
    lk=out/'module.lk';lk.write_text('\n'.join(args)+'\n')
    run([BIN/'sdldgb','-nf',lk],out/'link.log')
    data={};upper=0
    for line in (out/'module.ihx').read_text().splitlines():
        b=bytes.fromhex(line[1:]);n=b[0];at=int.from_bytes(b[1:3],'big');kind=b[3]
        assert sum(b)%256==0
        if kind==0:
            for j,v in enumerate(b[4:4+n]):data[upper+at+j]=v
        elif kind==4:upper=int.from_bytes(b[4:6],'big')<<16
    assert data and min(data)>=0x4000 and max(data)<0x8000
    raw=bytearray(BASE.read_bytes());bank=syms['_render_source_bsp']>>16
    # v49 source module occupies 4000..5a6d exclusively; check next live symbol.
    others=[v&65535 for k,v in syms.items() if v>>16==bank and k!='_render_source_bsp']
    bound=min((x for x in others if x>=0x5a6e),default=0x8000)
    assert max(data)<bound,(hex(max(data)),hex(bound))
    for at,v in data.items():raw[bank*16384+at-0x4000]=v
    public=int(re.search(r'^\s*8\s+_render_source_bsp\s+(\w+)\s+GR',sym,re.M)[1],16)+0x4000
    old=syms['_render_source_bsp']&65535
    # Keep the original external entry address via a JP when local code moved.
    # All external references are banked entry triples, so instead patch each
    # authenticated bank/address relocation in ROM and update diagnostic NOI.
    triple=bytes((0x1e,bank,0x21,old&255,old>>8));new=bytes((0x1e,bank,0x21,public&255,public>>8));sites=[]
    start=0
    while True:
        at=raw.find(triple,start)
        if at<0:break
        if not bank*16384<=at<(bank+1)*16384:
            sites.append(at);raw[at:at+5]=new
        start=at+5
    assert len(sites)==1,sites
    raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big')
    rom=out/'diagnostic.gbc';rom.write_bytes(raw)
    debug=Path(str(rom)+'.debug');debug.mkdir(exist_ok=True)
    noi=Path(str(BASE)+'.debug/symbols.noi').read_text()
    noi=re.sub(r'^DEF _render_source_bsp 0x\w+$',f'DEF _render_source_bsp {hex((bank<<16)|public)}',noi,flags=re.M)
    (debug/'symbols.noi').write_text(noi)
    report=dict(kind='diagnostic module relink; not official build',baseline_sha256=hashlib.sha256(BASE.read_bytes()).hexdigest(),
                source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),sha256=hashlib.sha256(raw).hexdigest(),
                code_bytes=max(data)-min(data)+1,bank=bank,entry=public,entry_sites=sites,rom=str(rom))
    (out/'identity.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report));return rom

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('out',type=Path);a=p.parse_args();build(a.source.resolve(),a.out.resolve())
