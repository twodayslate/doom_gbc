"""Confirm cartridge checksums, bank addresses, timings, and core differences."""
import hashlib,json,sys
from pathlib import Path
from statistics import mean
root=Path("build/optimization-lab/round4")
version=sys.argv[1]
dest=root/version
rom=Path(sys.argv[2])
raw=rom.read_bytes()
sha=hashlib.sha256(raw).hexdigest()
def read(p):
    return json.loads((dest/p).read_text())
def assert_valid(data):
    assert len(data)==32768<<data[0x148] and len(data)<=8388608
    assert data[0x147] in (25,26,27,28,29,30) and data[0x149]==3
    assert data[0x14d]==(-sum(data[0x134:0x14d])-25)&255
    assert (sum(data[:0x14e])+sum(data[0x150:]))%65536==int.from_bytes(data[0x14e:0x150],'big')
assert_valid(raw)
compact=len(raw)==4194304
banks=[]
if compact:
    parent=Path('build/doom-rapid-geometry-v57.gbc').read_bytes()
    assert hashlib.sha256(parent).hexdigest()=='ee5582cf66ebc325841950aacafd3acf5690b9a65b3432dfcddd70a1b78c4acb'
    layout=json.loads((root/(sys.argv[3]+'-layout.json')).read_text())
    for n,name in layout.items():
        n=int(n)
        source=257 if n==149 else n+256
        src=parent[source*16384:(source+1)*16384].rstrip(b'\xff')
        dst=raw[n*16384:(n+1)*16384]
        relocated=[]
        if name=='interrupt_timer.s':
            # PCM console code contains one CALL to the sample reader and
            # two JP instructions to the bank-restore/RETI path in ROM0.
            # Resolve and check those absolute operands before comparison.
            adjusted=bytearray(src)
            for off,op in ((0x11db,0xcd),(0x1304,0xc3),(0x141e,0xc3)):
                assert src[off-1]==dst[off-1]==op
                old=int.from_bytes(src[off:off+2],'little')
                new=int.from_bytes(dst[off:off+2],'little')
                assert 0<old<16384 and 0<new<16384
                if op==0xcd:
                    assert parent[old:old+14]==raw[new:new+14]
                else:
                    assert parent[old]==raw[new]==0xcd
                    assert parent[old+3:old+8]==raw[new+3:new+8]==bytes.fromhex('e1d1c1f1d9')
                    assert int.from_bytes(raw[new+1:new+3],'little')==new-16
                adjusted[off:off+2]=dst[off:off+2]
                relocated.append([off,old,new])
            src=bytes(adjusted)
        assert src and dst.startswith(src),(n,name,len(src),dst[:10],src[:10])
        banks.append(dict(bank=n,file=name,length=len(src),relocations=relocated))
    print('Verified fixed bank prefixes',len(banks))
checks={}
for name in ('basic','episode','travel'):
    test=read(name+'.json')
    assert test.get('sha256',test.get('rom_sha256'))==sha
    rows=[r for r in test['records'] if r.get('geometry',True)]
    assert all(r['remained_in_play'] and not r['queue_final']['overflow'] for r in rows)
    if name=='basic':assert len(rows)==4 and all(r['refreshes']==900 for r in rows)
    if name=='episode':assert len(rows)==18 and len(set(r['mission'] for r in rows))==9
    if name=='travel':
        assert len(rows)==7
        door=next(r for r in rows if r['scene']=='door-operate')
        assert door['door_ceiling'][0]==0 and door['door_ceiling'][1]>0 and door['end'][0]>2350
        assert all(r['start']!=r['end'] for r in rows if r['key']!='right')
    fps=[r['changed_lcd_fps'] for r in rows]
    checks[name]=dict(count=len(rows),minimum=min(fps),mean=mean(fps),maximum=max(fps),max_queue=max(r['queue_high_water'] for r in rows),max_hold=max(r['longest_lcd_hold_refreshes'] for r in rows))
    assert min(fps)>=(20 if name=='travel' else 30)
visual=read('frames/report.json')
assert visual['rom_sha256']==sha
metrics={k:sum(len(r[k]) for r in visual['cases']) for k in ('canvas_core_mismatches','canvas_publication_mismatches','depth_failures','structural_failures')}
metrics['core']=sum(r['core'] for r in visual['cases'])
metrics['depth_checked']=sum(r['counts'].get('depth_checked',0) for r in visual['cases'])
assert len(visual['cases'])==7 and metrics['canvas_publication_mismatches']==0
result=dict(path=str(rom),bytes=len(raw),sha256=sha,geometry=checks,strict_reference=metrics,fixed_banks=banks)
(dest/'checks.json').write_text(json.dumps(result,indent=2)+'\n')
print(checks,metrics)
