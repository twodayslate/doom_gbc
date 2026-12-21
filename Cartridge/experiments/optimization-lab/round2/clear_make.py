"""Freeze and remove only the redundant complete source-canvas clear."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'build/optimization-lab/round2/combined-opaque'
OUT=ROOT/'build/optimization-lab/round2/clear'
def make():
    OUT.mkdir(parents=True,exist_ok=True)
    text=(BASE/'source.c').read_text()
    before='    memset(CANVAS,0,560u);'
    assert text.count(before)==1
    candidate=text.replace(before,'    /* Every retired band is written; only all-closed canvases publish. */')
    (OUT/'source.c').write_text(candidate)
    from math_variant import build
    rom=build(OUT/'source.c',OUT/'linked')
    report=dict(baseline_rom=str(BASE/'linked/diagnostic.gbc'),baseline_sha256=hashlib.sha256((BASE/'linked/diagnostic.gbc').read_bytes()).hexdigest(),source_sha256=hashlib.sha256(text.encode()).hexdigest(),candidate_source_sha256=hashlib.sha256(candidate.encode()).hexdigest(),mutation='remove only memset(CANVAS,0,560u)',candidate_rom=str(rom))
    (OUT/'mutation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))
if __name__=='__main__':make()
