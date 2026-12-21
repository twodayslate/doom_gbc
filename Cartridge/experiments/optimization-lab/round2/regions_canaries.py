"""Bounded native SRAM canaries around staged program and interval stack.

Uncached trial has no caller-ownership hooks. Cached trial requires the explicit
feasibility invalidation hooks and is labeled separately.
"""
from pathlib import Path
import hashlib,json,re,sys
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'experiments/optimization-lab'),str(Path(__file__).parent)]
from test_episode_consistency import Camera,Mission,Wad
from test_ledge_visibility import clear_actors,finish_pages
from measure_variant import CASES
from regions_cache_test import attach,cleanup

def main():
 records=[]
 for variant in ['regions-native','regions-cached']:
  p=ROOT/'build/optimization-lab/round2'/variant/'diagnostic.gbc';raw=p.read_bytes();sym={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(p)+'.debug/symbols.noi').read_text(),re.M)};m=Mission(raw,Wad('/tmp/doom-sprite-splicing/doom1.wad'),1);c=Camera(raw,m,1,sound=True,readiness_refreshes=900);g=c.gb
  hooks=[]
  if variant=='regions-cached':_,hooks,_=attach(g,raw,sym)
  for name,x,y,yaw,opened in CASES:
   g=c.view(x-m.ox,m.oy-y,yaw,1,hidden=range(m.objects),geometry=True,opened=opened);clear_actors(g)
   guarded=[(0xa700,bytes((i*13+7)&255 for i in range(256))),(0xadec,bytes((i*19+3)&255 for i in range(0xaf20-0xadec)))]
   for at,data in guarded:g.memory[3,at:at+len(data)]=data
   finish_pages(g)
   okay=all(bytes(g.memory[3,at:at+len(data)])==data for at,data in guarded)
   assert okay,(variant,name)
   records.append(dict(variant=variant,scene=name,canary_bytes=sum(len(data)for _,data in guarded),all_unchanged=okay,caller_hooks=variant=='regions-cached',rom_sha256=hashlib.sha256(raw).hexdigest()))
  if hooks:cleanup(g,hooks)
  g.stop(save=False)
 out=ROOT/'build/optimization-lab/round2/regions/canaries.json';out.write_text(json.dumps(dict(method=__doc__,cases=len(records),records=records),indent=2)+'\n');print(json.dumps(dict(cases=len(records),failed=0)))
if __name__=='__main__':main()
