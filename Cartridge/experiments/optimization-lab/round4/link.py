import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'round3'))
import native_variant as link
link.BASE=link.ROOT/'build/doom-exact-arithmetic-v56.gbc'
link.BASE_SHA='3752d90547b01862bc34d6d8eb3e37966dc6919fea63064c0817eef464448d3c'
link.SLOTS['source_bsp']=(1,0x4e03,0x785e)
link.build(Path(sys.argv[1]),Path(sys.argv[2]))
