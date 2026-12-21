"""Capacity-preserving synthetic source geometry for the unchanged v52 renderer.

Only bank462 source bytes and, optionally, the post-input PCM mixer branch are
patched. Original gameplay/collision data is retained; intended input is an
in-place turn. Fixture sector records are installed once before timing.
"""
from pathlib import Path
import hashlib,json,math,struct
ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'build/doom-source-tables-v52.gbc'
OUT=ROOT/'build/optimization-lab/round3/ladder'
CX,CY=1856,1616
OFF=dict(vertices=16,nodes=1884,leaves=4716,segs=5664,normals=14448)
NORMALS=[(-1,0),(0,1),(0,-1),(1,0)]
CAPACITY=dict(vertices=467,nodes=236,leaves=237,segs=732,normals=143)

def fixtures():
 # xmin,xmax,halfwidth,floor,ceiling,sector. An empty convex room has a
 # harmless BSP split, whose same-sector internal boundary is omitted.
 return {
  'empty': [(-256,64,256,0,128,0),(64,256,256,0,128,0)],
  'doorway':[(-256,256,256,0,128,0),(256,288,64,0,96,1),(288,640,256,0,128,2)],
  'stairs':[(-256,256,256,0,128,0),(256,288,64,0,96,1)]
   +[(288+48*i,336+48*i,256,8*i,128,i+2)for i in range(8)]
   +[(672,896,256,64,128,10)]
 }

def compile_fixture(name,cells):
 vertices=[];ids={};segments=[];leaves=[]
 def vertex(p):
  if p not in ids:ids[p]=len(vertices);vertices.append(p)
  return ids[p]
 def edge(a,b,near,far=255):
  if near==far:return
  ax,ay=a;bx,by=b;dx,dy=bx-ax,by-ay;g=math.gcd(dx,dy)
  assert g and (dy//g,-dx//g)in NORMALS
  nx,ny=dy//g,-dx//g;plane=nx*ax+ny*ay
  segments.append(struct.pack('<HHBBBBB',vertex(a),vertex(b),near,far,1 if far==255 else 4,int(abs(dy)>abs(dx)),NORMALS.index((nx,ny)))+plane.to_bytes(3,'little',signed=True))
 def vertical(x,lo,hi,near,neighbor,up):
  cuts=[lo,hi]
  if neighbor is not None:
   width=cells[neighbor][2];cuts+= [max(lo,CY-width),min(hi,CY+width)]
  cuts=sorted(set(v for v in cuts if lo<=v<=hi))
  spans=list(zip(cuts,cuts[1:]));spans=spans if up else spans[::-1]
  for a,b in spans:
   far=255
   if neighbor is not None and CY-cells[neighbor][2] <=(a+b)/2<=CY+cells[neighbor][2]:far=cells[neighbor][5]
   edge((x,a if up else b),(x,b if up else a),near,far)
 for i,(left,right,width,floor,ceil,sector)in enumerate(cells):
  x0,x1,y0,y1=CX+left,CX+right,CY-width,CY+width;first=len(segments)
  edge((x0,y0),(x1,y0),sector)
  vertical(x1,y0,y1,sector,i+1 if i+1<len(cells)else None,True)
  edge((x1,y1),(x0,y1),sector)
  vertical(x0,y0,y1,sector,i-1 if i else None,False)
  leaves.append((first,len(segments)-first,sector))
 nodes={}
 for i in range(len(cells)-1):
  idx=235-i;right=(0x8000+i+1)if i==len(cells)-2 else idx-1
  nodes[idx]=(CX+cells[i][1],CY,0,1,0x8000+i,right)
 raw=bytearray(BASE.read_bytes());start=462*16384
 original=raw[start:start+15020];blob=bytearray(15020);blob[:16]=original[:16]
 for i,v in enumerate(vertices):struct.pack_into('<HH',blob,OFF['vertices']+4*i,*v)
 for idx,v in nodes.items():struct.pack_into('<hhhhHH',blob,OFF['nodes']+12*idx,*v)
 for i,v in enumerate(leaves):struct.pack_into('<HBB',blob,OFF['leaves']+4*i,*v)
 for i,v in enumerate(segments):blob[OFF['segs']+12*i:OFF['segs']+12*(i+1)]=v
 for i,v in enumerate(NORMALS):struct.pack_into('<hh',blob,OFF['normals']+4*i,*v)
 raw[start:start+15020]=blob
 sectors={sector:[floor//8,ceil//8,ceil//8,0,0,0,0,0]for _,_,_,floor,ceil,sector in cells}
 return raw,dict(name=name,camera=[CX,CY,0],cells=cells,sectors=sectors,active_counts=dict(vertices=len(vertices),nodes=len(nodes),leaves=len(leaves),segs=len(segments)),capacity=CAPACITY,root=235,source_bank=462,offsets=OFF,source_blob_sha256=hashlib.sha256(blob).hexdigest(),original_source_blob_sha256=hashlib.sha256(original).hexdigest(),limitations=['Geometry-only render fixture; original gameplay/collision map is unchanged. Rotate in place; walking is not a fixture collision test.','Existing renderer capacity constants and clearing/workspaces stay unchanged. Unreachable capacity records are zero padded.','Synthetic live sector floor/ceiling records are installed once before timing; no runtime fixture hooks skip renderer work.'])

def pcm_bypass(raw):
 # Preserve timer entry, button sampling,35Hz wall clock and command FIFO.
 # After their saved HL is popped, replace only the mixer selector load with
 # a JP to the existing quiet-channel tail (NR30=0;POP BC;POP AF;RETI).
 start,end=0x37fe,0x396a
 needle=bytes.fromhex('e1fa58ceb7');matches=[i for i in range(start,end-len(needle))if raw[i:i+len(needle)]==needle]
 assert len(matches)==1,matches
 quiet=bytes.fromhex('afe01ac1f1d9');q=[i for i in range(start,end-len(quiet))if raw[i:i+len(quiet)]==quiet];assert len(q)==1,q
 at=matches[0]+1;old=bytes(raw[at:at+3]);raw[at:at+3]=bytes([0xc3,q[0]&255,q[0]>>8])
 return dict(kind='PCM mixing-body bypass; timer interrupt/input/35Hz producer retained',at=at,before=old.hex(),after=bytes(raw[at:at+3]).hex(),quiet_tail=q[0],timer_vector_unchanged=bytes(raw[0x50:0x53]).hex())

def main():
 OUT.mkdir(parents=True,exist_ok=True);base_sha=hashlib.sha256(BASE.read_bytes()).hexdigest();assert base_sha=='a452ce42c4794df8799f059673def8a4a7d672172a2d0cd684fa4056f092a9ea'
 for name,cells in fixtures().items():
  for bypass in [False,True]:
   raw,report=compile_fixture(name,cells)
   if bypass:report['pcm_patch']=pcm_bypass(raw)
   raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big')
   label=name+('-pcm-bypass'if bypass else'');p=OUT/(label+'.gbc');p.write_bytes(raw);debug=Path(str(p)+'.debug');debug.mkdir(exist_ok=True);(debug/'symbols.noi').write_bytes(Path(str(BASE)+'.debug/symbols.noi').read_bytes())
   report.update(rom=str(p),sha256=hashlib.sha256(raw).hexdigest(),baseline_sha256=base_sha,pcm_bypass=bypass)
   (OUT/(label+'.json')).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(fixture=label,sha256=report['sha256'],active_counts=report['active_counts'])))
if __name__=='__main__':main()
