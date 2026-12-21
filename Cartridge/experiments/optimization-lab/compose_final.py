"""Compose individually measured winners; official build and tests follow.
This intentionally does not include losing visibility/table or Q16 prototypes.
"""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];LAB=ROOT/'experiments/optimization-lab';ENGINE=ROOT/'plugins/phobos/engine'
s=(LAB/'compiled-geometry/source-fused-dictionary.c').read_text()
start=s.index('/* Signed 16x8');divide=s.index('#include "shore_divide.inc"');fast=s.index('/* Lab-only specialization');end=s.index('/* This path owns')
math=s[start:divide]+s[fast:end]
math=math.replace('/* Signed 16x8 multiplication for camera dot products and plane coefficients.\n   SDCC register ABI: DE=value, A=factor; DEBC=signed 32-bit product.\n   Magnitudes fit in 24 bits, including -32768 * -128. AFE8..AFE9 is scratch\n   while edges are prepared, before either the rasterizer or sorter uses it. */','/* Source Q256 arithmetic: exact signed16x16 multiply and signed32x8 scale.\n   Their scratch is AF38..AF3C and AFEF; this source path omits the unused\n   legacy signed16x8 helper. */')
math=math.replace('/* Lab-only specialization','/* Exact specialization')
(ENGINE/'include/source_math.inc').write_text(math)
s=s[:start]+'#include "source_math.inc"\n#include "shore_divide.inc"\n\n'+s[end:]
s=s.replace('typedef struct { int16_t x,y,dx,dy;uint16_t children[2]; } SourceHotNode;\n','')
s=s.replace('typedef struct {uint16_t a,b;uint8_t near,far,flags,axis,normal,plane[3];} SourceCompiledSeg;\n','')
s=s.replace('SourceHotNode','SourceBspHotNode').replace('SourceCompiledSeg','SourceBspCompiledSeg')
s=s.replace('4716u','SOURCE_BSP_LEAVES_OFFSET').replace('5664u','SOURCE_BSP_SEGS_OFFSET').replace('14448u','SOURCE_BSP_NORMALS_OFFSET')
s=s.replace('S->child*12u,NODE,12u','S->child*SOURCE_BSP_NODE_BYTES,NODE,SOURCE_BSP_NODE_BYTES')
s=s.replace('S->seg_id*12u,SEG,12u','S->seg_id*SOURCE_BSP_SEG_BYTES,SEG,SOURCE_BSP_SEG_BYTES')
a=s.index('static void solid(');b=s.index('/* Exact plane-distance',a)
generated=(LAB/'generated-fill.c').read_text();ga=generated.index('static void source_fill(');gb=generated.index('/* Exact plane-distance',ga)
s=s[:a]+generated[ga:gb]+s[b:]
a=s.index('/* Exact plane-distance');b=s.index('static uint8_t minimum',a)
floor=(LAB/'floor-rows.c').read_text();fa=floor.index('static void floor_span(');fb=floor.index('static uint8_t minimum',fa)
s=s[:a]+'/* Live floor-height rows preserve the original four-tone distance ramp. */\n#include "source_floor_rows.inc"\n'+floor[fa:fb]+s[b:]
(ENGINE/'src/states/source_bsp.c').write_text(s)
sys.path.insert(0,str(ROOT/'tools'));import source_bsp
source_bsp.write_projection_tables(ENGINE)
print('Composed source/math/floor tables; schema2 writer must generate matching header and bank before building.')
