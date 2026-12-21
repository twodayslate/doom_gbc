"""Stage a native geometry-only project for a 4 MiB MBC5 cartridge.

Only modifies a new generated copy. Lower 8-bit bank numbers of the
retained fixed data are pairwise distinct. The compiler packs ordinary
code, labels, HUD, ray and mission data into the remaining banks.
"""
from pathlib import Path
import json,re,shutil,sys
ROOT=Path(__file__).resolve().parents[3]
dest=ROOT/'build/optimization-lab/round4'/sys.argv[1]
dest.mkdir(parents=True,exist_ok=False)
for folder in ('project','plugins','assets'):
    shutil.copytree(ROOT/folder,dest/folder)
meta=json.loads((ROOT/'project.gbsproj').read_text())
meta.update(name="Rapid Geometry",notes="Nine-map geometry-only build. Start enters the renderer. Select chooses a map.")
(dest/'project.gbsproj').write_text(json.dumps(meta,indent=2)+'\n')
engine=dest/'plugins/phobos/engine'
src=engine/'src'
data=src/'data'
states=src/'states'
def edit(p,old,new,count=None):
    s=p.read_text()
    assert old in s and (count is None or s.count(old)==count),(p,old)
    p.write_text(s.replace(old,new))
fixed={}
def bank(n,key):
    # GB Studio has resident code in bank 1. Move the first sample bank.
    b=149 if n==257 else n%256
    assert 256<n<511 and b not in fixed,(n,key)
    fixed[b]=key
    return b
def relocate(p):
    s=p.read_text()
    def replacement(m):
        return '_CODE_'+str(bank(int(m[1]),p.name))
    s=re.sub(r'_CODE_(\d+)',replacement,s)
    p.write_text(s)
for p in sorted(data.glob('*.c')):
    if p.stem=='access':continue
    m=re.fullmatch('pack([0-9]+)',p.stem)
    if m and not 139<=int(m[1])<=235 or p.name.startswith(('interactions','monster_map','plane_canonical_data')):
        s=p.read_text()
        n=int(re.search(r'#pragma bank (\d+)',s)[1])
        if n>255:edit(p,'#pragma bank '+str(n),'#pragma bank '+str(bank(n,p.name)),1)
    else:
        p.unlink()
(data/'close_poses.s').unlink()
relocate(data/'sfx_packets.s')
edit(engine/'include/sound_directory.inc','{1, sfx0+', '{149, sfx0+',3)
timer=src/'core/gb/interrupt_timer.s'
relocate(timer)
for path in (timer,states/'fixed.c'):
    edit(path,'ld a,#1\n        ld (#0x3000),a','xor a\n        ld (#0x3000),a')
episode=engine/'include/episode.inc'
lines=episode.read_text().splitlines()
omitted={'perf_maps':'[9]', 'perf_corrections':'[9][4]', 'guns':'[16]'}
for i,line in enumerate(lines):
    for var,shape in omitted.items():
        if line.startswith('const Rom '+var+'['):
            lines[i]='const Rom '+var+shape+'='+ ('{{{0,0}}}' if var=='perf_corrections' else '{{0,0}}')+';'
episode.write_text('\n'.join(lines)+'\n')
# Lock the stripped build to Geometry Only even if other quality settings
# are selected in the main game. Never load the omitted actor banks.
game=states/'game.c'
edit(game,'    geometry_only = 0;\n    view_mode = VIEW_DITHERED_COLOR;',
          '    geometry_only = 1;\n    view_mode = VIEW_GEOMETRY;',1)
edit(game,'    load_pickups();','    G.level.objects = 0;',1)
edit(game,'if (!load_checkpoint())\n                    play_sound(SFX_OOF);',
          '/* This edition never reads full-game checkpoints. */\n                play_sound(SFX_OOF);',1)
edit(game,'else if (just & J_B) cycle_view();','',1)
edit(game,'else if (just & J_A) cycle_view();','',1)
edit(states/'interactions.c','    memcpy(THINGS+G.level.objects,decor+first,(uint16_t)count*sizeof(Thing));\n    G.level.objects += count;', '',1)
panels=states/'panels.c'
s=panels.read_text()
panels.write_text(s[:s.index('    const char *label = " A  TEXTURED')]+
                  '    video_text(0, 16, "    GEOMETRY ONLY   ");\n'+s[s.index('}\nvoid game_panel'):])
# Disabled view art is never installed. The geometry pass still initializes
# all live sectors, map triggers, palette data and projection tables.
(dest.parent/(dest.name+'-layout.json')).write_text(json.dumps(fixed,indent=2,sort_keys=True)+'\n')
print(dest,len(fixed))
