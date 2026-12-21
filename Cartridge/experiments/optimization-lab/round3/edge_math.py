"""Exact rational height-edge DDA, independently checked by integer division.

No native renderer is claimed by this host arithmetic proof. Fixed-point
camera trigonometry remains the source engine's Q256 sine/cosine input.
"""
from pathlib import Path
import hashlib,itertools,json,random
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round3/edge-math'
OUT.mkdir(parents=True,exist_ok=True)

def direct(plane,denominator,delta):
    """First band whose center (4*b+2) reaches the projected edge."""
    k=768*plane
    n=delta*denominator+10368*plane
    return max(0,min(28,-((-n)//k)))

def initial(plane,denominator,step,delta):
    k=768*plane;n=delta*denominator+10368*plane
    band=max(0,min(28,-((-n)//k)))
    falling=delta*step<0
    residual=n-band*k+(k if falling else 0)
    return [residual,delta*step,band,falling]

def advance(state,k):
    residual,step,band,falling=state
    residual+=step
    if falling:
        while residual<=0 and band>0:residual+=k;band-=1
    else:
        while residual>0 and band<28:residual-=k;band+=1
    state[:]=residual,step,band,falling

def main():
    rng=random.Random(0xed6e)
    # Positive original plane, affine signed32 denominator range, and live
    # signed8 sector/view-floor differences imply delta in[-1999,2081].
    cases=[]
    for p,d,s,delta in itertools.product([1,2,255,65535,104857,2147483647],[-2147483648,-1,0,1,2147483647],[-65536,-1,0,1,65536],[-1999,-95,-1,0,1,41,2081]):
        # Restrict every represented ray to signed32, as the source affine
        # denominator accumulator itself is signed32.
        if -2147483648<=d+19*s<=2147483647:cases.append((p,d,s,delta))
    for _ in range(30000):
        p=rng.randrange(1,2147483648);s=rng.randrange(-1000000,1000001)
        lo=max(-2147483648,-2147483648-19*s)
        hi=min(2147483647,2147483647-19*s)
        d=rng.randrange(lo,hi+1)
        cases.append((p,d,s,rng.randrange(-1999,2082)))
    digest=hashlib.sha256();checks=0;max_residual=0;max_step=0
    for p,d,s,delta in cases:
        state=initial(p,d,s,delta);k=768*p
        for c in range(20):
            assert state[2]==direct(p,d+c*s,delta),(p,d,s,delta,c,state)
            max_residual=max(max_residual,abs(state[0]));max_step=max(max_step,abs(state[1]))
            assert -(1<<47)<=state[0]<(1<<47)
            assert -(1<<47)<=state[1]<(1<<47)
            digest.update(bytes([state[2]]));checks+=1
            if c<19:advance(state,k)
    report=dict(status='PASS',method=__doc__,cases=len(cases),column_checks=checks,band_digest=digest.hexdigest(),max_abs_residual=max_residual,max_abs_step=max_step,mathematics='D(c)=D0+c*Dstep; delta=41−8*(height−view_floor); Y=56+delta*D(c)/(192*P). The first band center at/under the edge is clamp(ceil((Y−2)/4),0,28)=clamp(ceil((delta*D(c)+10368*P)/(768*P)),0,28).',error_bound='Zero arithmetic/accumulation error relative to the exact Q256-camera physical projection at band centers. Raster quantization is one4-pixel band; Q256 camera-angle error versus PC trigonometry is separate.',overflow_bound='For all P<=INT_MAX, |D|<=2^31, |delta|<=2081 and represented affine D(c) in signed32, every residual, product, base, K and28K fits signed48. Largest conservative |residual| is below 2^46.',limitations=['Host proof only; native multiplication, signed comparison, memory, bank, stack and full-renderer acceptance remain separate.','This intentionally replaces round-depth/round-pixel legacy bands with exact physical band-center classification. Byte identity is not a fidelity criterion for changed edge pixels.'])
    (OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
