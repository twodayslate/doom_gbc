"""Recover only the test harness's medium skill object selection from the v56 level descriptors.
The local reference has all non-player THINGS flags cleared. Nothing is imported into the game.
"""
import re,struct,sys,hashlib
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tools')]
from test_episode_consistency import Mission,Wad,TYPES
OUT=ROOT/'build/optimization-lab/round4'
ROM=ROOT/'build/doom-exact-arithmetic-v56.gbc'
WAD=OUT/'geometry-fixture.wad'
if __name__=='__main__':
 raw=ROM.read_bytes();data=bytearray((ROOT/'build/source-bsp/pc-reference/actors-hidden.wad').read_bytes())
 assert hashlib.sha256(raw).hexdigest()=='3752d90547b01862bc34d6d8eb3e37966dc6919fea63064c0817eef464448d3c'
 _,n,t=struct.unpack_from('<4sII',data); lumps=list(struct.iter_unpack('<II8s',data[t:t+n*16]))
 rows=(ROOT/'plugins/phobos/engine/include/episode.inc').read_text().split('const Level levels[]={')[1].splitlines()[1:10]
 for i,row in enumerate(rows,1):
  header=list(map(int,row[1:].split(',')[:8]));sig=struct.pack('<BBHHBHHB',*header);assert raw.count(sig)==1
  at=raw.index(sig);bank,ptr=struct.unpack_from('<BH',raw,at+22);obj=((bank+(256 if ptr&32768 else 0))<<14)+(ptr&16383)
  counts=Counter(struct.unpack_from('<HHB',raw,obj+6*j)for j in range(header[2]))
  m=next(k for k,(_,_,a)in enumerate(lumps)if a.rstrip(b'\0')==f'E1M{i}'.encode())
  vo,vl,_=lumps[m+4];v=list(struct.iter_unpack('<hh',data[vo:vo+vl]));ox=(min(x for x,y in v)//16-2)*16;oy=(max(y for x,y in v)//16+3)*16
  p,l,_=lumps[m+1]
  for j in range(p,p+l,10):
   x,y,_,kind,_=struct.unpack_from('<5h',data,j);key=(x-ox,oy-y,TYPES.get(kind))
   if counts[key]:counts[key]-=1;struct.pack_into('<H',data,j+8,2)
  assert not +counts,(i,counts)
 WAD.write_bytes(data);print('fixture sha256',hashlib.sha256(data).hexdigest())
 for i in range(1,10):
  m=Mission(raw,Wad(WAD),i);print(i,m.objects,m.ox,m.oy,m.open.sum(),m.grid.shape)

