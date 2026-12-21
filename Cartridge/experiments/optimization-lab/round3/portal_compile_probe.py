"""Retain isolated SDCC compile probes for the portal prototype failure."""
from pathlib import Path
import concurrent.futures,json,re,subprocess
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round3/portal/native/compile-probes';OUT.mkdir(parents=True,exist_ok=True)
source=(OUT.parent/'source.c').read_text()
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
def run(m):
    name=m[2];start=source.index('{',m.start());at=start+1;depth=1
    while depth:
        depth+=(source[at]=='{')-(source[at]=='}');at+=1
    stub='{}'if m[1]=='void'else'{return 0;}'
    path=OUT/(name+'.c');path.write_text(source[:start]+stub+source[at:])
    p=subprocess.run([lcc,'-c','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-I'+str(ROOT/'plugins/phobos/engine/include'),'-o',str(path.with_suffix('.o')),str(path)],cwd=ROOT,capture_output=True,text=True)
    path.with_suffix('.log').write_text(p.stdout+p.stderr)
    return dict(stubbed=name,returncode=p.returncode,output=p.stdout+p.stderr)
matches=list(re.finditer(r'(?:static )?(uint8_t|void) (portal_\w+|render_source_bsp)\([^;{}]*\)(?: BANKED)? \{',source))
with concurrent.futures.ThreadPoolExecutor(max_workers=2)as pool:rows=list(pool.map(run,matches))
(OUT/'report.json').write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(rows,indent=2))
