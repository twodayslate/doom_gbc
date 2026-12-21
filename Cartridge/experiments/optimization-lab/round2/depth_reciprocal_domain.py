"""Exhaustive bounded P sweep for every actual Q256 axis-ray denominator.
Pure independent host arithmetic, not native timing or whole-level coverage.
"""
from pathlib import Path
import hashlib,json,re,struct
import numpy as np
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round2/depth-reciprocal-lookup'
sin=list(map(int,re.findall(r'-?\d+',(ROOT/'plugins/phobos/engine/include/source_trig.inc').read_text().split('[]={')[1].split('}')[0])))
table=(OUT/'axis-reciprocal.bin').read_bytes();denoms=[]
for yaw in range(256):
 for col in range(20):denoms.append(sin[(yaw+64)&255]*80-sin[yaw]*(col*8-76))
foldchecks=0
for nx,ny,offset in[(-1,0,128),(0,1,192),(0,-1,64),(1,0,0)]:
 for yaw in range(256):
  c,s=sin[(yaw+64)&255],sin[yaw]
  for col in range(20):
   d=(nx*c+ny*s)*80+(ny*c-nx*s)*(col*8-76)
   assert d==denoms[((yaw+offset)&255)*20+col]
   foldchecks+=1
unique=sorted(set(d for d in denoms if d>0));assert max(unique)<=65535
p=np.arange(1,13108,dtype=np.int64);p5=p*5;n=p5<<12
count=0;max_under=0;corrections=0;valid=0
for d in unique:
 shift=16-int(d).bit_length();r=((1<<31)-1)//(d<<shift);s=19-shift
 est=(p5*r)>>s
 q=est+((est+1)*d<=n)
 wanted=np.minimum(32768,np.maximum(1,n//d))
 got=np.where((p5>>3)>=d,32768,np.maximum(1,q))
 assert np.array_equal(wanted,got),(d,int(np.flatnonzero(wanted!=got)[0]))
 mask=n//d<32768;valid+=int(np.count_nonzero(mask));max_under=max(max_under,int(np.max((n//d-est)[mask])))
 corrections+=int(np.count_nonzero((n//d-est)[mask]));count+=len(p)
for yaw in range(256):
 for col in range(20):
  d=denoms[yaw*20+col];r,s=struct.unpack_from('<HB',table,(yaw*20+col)*3)
  if d<=0:assert r==s==0
  else:
   shift=16-d.bit_length();assert(r,s)==(((1<<31)-1)//(d<<shift),19-shift)
report=dict(status='PASS',scope=__doc__,axis_orientation_fold_checks=foldchecks,all_coefficients_checked=5120,unique_positive_axis_denominators=len(unique),maximum_denominator=max(unique),positive_P_cases=count,valid_quotient_cases=valid,maximum_uncorrected_underestimate=max_under,exact_one_correction_cases=corrections,table_sha256=hashlib.sha256(table).hexdigest(),proof='R=floor((2^31-1)/Dn) underestimates2^31/Dn by at most1. For valid q<32768, P5<8D, so P5/2^(19-shift)<Dn/65536<1. Quotient floor is therefore exact or one low; testing(q+1)*D<=P5<<12 repairs it. Overflow iff(P5>>3)>=D. Normalization/coefficients are independent of P, and only unshifted unit normals enter this path.')
(OUT/'domain-proof.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
