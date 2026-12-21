"""Compare exact-camera portal ties and legal one-unit neighbors with PC Doom.

Two inward one-unit controls overlap the original opaque wall and are retained
as excluded diagnostics. Actual original player collision decides eligibility.
"""
import argparse
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests')]
import test_opaque_boundaries as audit

LEGAL=((-1136,-1520,128),(-1135,-1519,128),(-1137,-1520,128),
       (-1135,-1520,128),(-1136,-1519,128))
BLOCKED=((-1137,-1521,128),(-1136,-1521,128))

def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    p.add_argument('--wad',type=Path,required=True)
    p.add_argument('--fixture',type=Path,default=ROOT/'tests/fixtures/pc-zero-portals.npz')
    p.add_argument('--capture-pc',type=Path)
    p.add_argument('--report',type=Path,required=True)
    p.add_argument('--evidence',type=Path)
    a=p.parse_args()
    audit.POSES=LEGAL
    audit.CONTROLS=BLOCKED
    audit.FIXTURE=a.fixture
    if a.capture_pc:
        audit.capture(a.wad,a.capture_pc,a.fixture,
                      (a.evidence/'reference') if a.evidence else None)
    audit.check(a.rom,a.wad,a.report,a.evidence)

if __name__=='__main__':
    run()
