"""Hook-free final LCD/depth/canvas parity and phase-workspace canaries."""
from pathlib import Path
import hashlib,json,sys
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'tests'),str(Path(__file__).parent)]
from test_episode_consistency import Camera,Mission,Wad,position
from test_ledge_visibility import clear_actors,finish_pages
from measure_variant import CASES
VARIANTS=['native-masks','native-pvs','native-cached-masks','native-cached-both','native-adaptive32','native-adaptive64','native-adaptive32-both']

def main():
 base=ROOT/'build/optimization-lab/visibility';records=[];failures=[];wad=Wad('/tmp/doom-sprite-splicing/doom1.wad')
 for variant in VARIANTS:
  rom=ROOT/'build/optimization-lab'/variant/'diagnostic.gbc';raw=rom.read_bytes();m=Mission(raw,wad,1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900)
  for name,x,y,yaw,opened in CASES:
   g=cam.view(x-m.ox,m.oy-y,yaw,1,hidden=range(m.objects),geometry=True,opened=opened);clear_actors(g)
   regions=[(0xa7e0,bytes((i*13+7)&255 for i in range(32))),(0xae1c,bytes((i*19+3)&255 for i in range(64)))]
   for at,data in regions:g.memory[3,at:at+len(data)]=data
   finish_pages(g);expected=np.load(base/'baseline-measure5'/(name+'.npz'))
   actual=dict(pixels=np.asarray(g.screen.ndarray).copy(),canvas=np.array(g.memory[3,0xa800:0xaa30],dtype=np.uint8),depth=np.array(g.memory[0xc1b8:0xc208],dtype=np.uint8))
   equal={key:bool(np.array_equal(value,expected[key]))for key,value in actual.items()}
   canaries=all(bytes(g.memory[3,at:at+len(data)])==data for at,data in regions)
   mask_staged=None
   if variant in ('native-cached-masks','native-cached-both'):
    mask_staged=bytes(g.memory[3,0xaa30:0xae1c])==(base/'subtree-masks.bin').read_bytes()
   assert position(g)==(x-m.ox,m.oy-y)
   row=dict(variant=variant,rom_sha256=hashlib.sha256(raw).hexdigest(),scene=name,equal=equal,canaries_96_bytes=canaries,cached_payload_exact=mask_staged,no_hooks=True)
   if not all(equal.values())or not canaries or mask_staged is False:failures.append(row)
   records.append(row)
  cam.gb.stop(save=False)
 report=dict(kind=__doc__,cases=len(records),failures=failures,records=records,scope='Actor-free controlled source-renderer Hangar diagnostic, sound enabled; does not replace full gameplay/PCM stack stress on a final official build. No production edits.')
 (base/'native-hookfree-proof.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(cases=len(records),failures=failures),indent=2));assert not failures
if __name__=='__main__':main()
