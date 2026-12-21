"""Independent original-WAD metadata/certificate checks for lab artifacts."""
from pathlib import Path
import json,struct,unittest
from visibility import Experiment
ROOT=Path(__file__).resolve().parents[2]
class VisibilityContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'))
 def test_exact_descendants_and_rebased_directory(self):
  self.assertEqual(self.e.prove_masks()['independent_original_nodes'],236)
  for base in (15296,15020):
   payload,meta=self.e.mask_payload(base);self.assertEqual(len(payload),1004)
   image=bytes(base)+payload
   for node,want in enumerate(self.e.sector_bits):
    pos=struct.unpack_from('<H',image,base+node*2)[0];head=image[pos];first=head&15;count=(head>>4)+1
    self.assertLessEqual(pos+12,16384)
    self.assertEqual(int.from_bytes(image[pos+1:pos+1+count],'little')<<(8*first),want)
 def test_all_region_exclusion_certificates_against_original(self):
  out=ROOT/'build/optimization-lab/visibility';raw=(out/'region-pvs.bin').read_bytes();rows=[int.from_bytes(raw[i:i+92],'little')for i in range(0,len(raw),92)];certs=[{int(k):v for k,v in row.items()}for row in json.loads((out/'region-pvs-certificates.json').read_text())]
  proof=self.e.verify_pvs(rows,certs)
  self.assertEqual(proof['verified_exclusions'],95317)
  self.assertEqual(proof['independent_fraction_segment_intersections'],171648)
 def test_camera_regions_are_original_partition_cells(self):
  # Every convex region vertex satisfies each original ancestor halfplane.
  # This is independent of any camera sample or compiled renderer geometry.
  from visibility import dot_plane
  stack=[(len(self.e.nodes)-1,[])]
  while stack:
   child,path=stack.pop()
   if child&32768:
    for p in self.e.polygons[child&32767]:
     for node,side in path:self.assertGreaterEqual(dot_plane(node,p)*(1 if side else -1),0)
   else:
    for side in range(2):stack.append((self.e.nodes[child][-2+side],path+[(self.e.nodes[child],side)]))
if __name__=='__main__':unittest.main()
