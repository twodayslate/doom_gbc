"""Bounded follow-ups inside authenticated official v54 module allocation."""
from pathlib import Path
import argparse,hashlib,importlib.util,json
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).parent
spec=importlib.util.spec_from_file_location('portal_authenticated_linker',HERE/'native_variant.py');link=importlib.util.module_from_spec(spec);spec.loader.exec_module(link)
BASE_SHA='2d4dfff3cf2c66ce10a859f074786237ed94cb1f98fccbc9d10a587fa51fb2c7'
SOURCE_SHA='db6682550ed993f2e0d10e88b4cc923626acaaf0323ca6ae4ee045d2ba83c215'
def main():
    p=argparse.ArgumentParser();p.add_argument('variant',choices=['cull','coalesce','cull-coalesce','cull-share','cull-share-coalesce','cull-share-fifo','cull-share-coalesce-fifo','cull-share-fifo-prune','cull-share-coalesce-fifo-prune','cull-share-window-prune','cull-share-coalesce-fifo-window-prune','cull-share-cache-prune','cull-share-coalesce-fifo-cache-prune']);a=p.parse_args()
    base=ROOT/'build/doom-portal-experiment-v54.gbc';source=(ROOT/'build/optimization-lab/round3/portal/official/source-candidate.c').read_text();assert hashlib.sha256(source.encode()).hexdigest()==SOURCE_SHA
    if 'cull'in a.variant:
        old='    read_vertex(SEG->a,A);\n    read_vertex(SEG->b,B);\n    if (A->z<=0 && B->z<=0) return 0;\n';marker='    if (S->plane<=0) return 0;\n'
        assert source.count(old)==source.count(marker)==1;source=source.replace(old,'').replace(marker,marker+old)
    if 'coalesce'in a.variant:
        marker='static uint8_t portal_push(uint8_t cell,uint8_t first,uint8_t end) {\n'
        assert source.count(marker)==1
        source=source.replace(marker,marker+'''    /* Existing pending intervals own disjoint live columns. A matching
       cell may safely combine bounds; per-column ownership still clips
       holes and stale columns when the task is consumed. */
    for(uint8_t task=0;task<PORTAL_SP;++task){
        if(PORTAL_TASKS[task].cell!=cell)continue;
        if(first<PORTAL_TASKS[task].first)PORTAL_TASKS[task].first=first;
        if(end>PORTAL_TASKS[task].end)PORTAL_TASKS[task].end=end;
        return 1;
    }
''')
    if 'share'in a.variant:
        begin=source.index('    if (SEG->normal<4u)',source.index('static uint8_t project_segment(void) {'))
        end=source.index('    S->plane=',begin)
        source=source[:begin]+'    portal_normal();\n'+source[end:]
    if 'fifo'in a.variant:
        old='''        PORTAL_CURRENT=PORTAL_TASKS[PORTAL_SP].cell;
        PORTAL_FIRST=PORTAL_TASKS[PORTAL_SP].first;
        PORTAL_END=PORTAL_TASKS[PORTAL_SP].end;
'''
        new='''        PORTAL_CURRENT=PORTAL_TASKS[0].cell;
        PORTAL_FIRST=PORTAL_TASKS[0].first;
        PORTAL_END=PORTAL_TASKS[0].end;
        for(uint8_t task=0;task<PORTAL_SP;++task)
            PORTAL_TASKS[task]=PORTAL_TASKS[task+1u];
'''
        assert source.count(old)==1;source=source.replace(old,new)
    if 'prune'in a.variant:
        begin=source.index('static uint8_t source_side(void) {')
        end=source.index('static void read_vertex',begin)
        assert source.count('source_side(')==1
        source=source[:begin]+source[end:]
    if 'window'in a.variant:
        marker='    if (S->start>=S->end || S->end<=4 || S->start>156) return 0;\n'
        assert source.count(marker)==1
        source=source.replace(marker,marker+'''    if(S->end<=4+(int16_t)PORTAL_FIRST*8 ||
       S->start>=4+(int16_t)PORTAL_END*8)return 0;
''')
    if 'cache'in a.variant:
        marker='static uint8_t project_segment(void) {'
        assert source.count(marker)==1
        source=source.replace(marker,'''/* Geometry-only lifetime lease: B000..B47F transient projections,
   B480..B4BF per-draw validity. No persistent B600+ data is touched. */
typedef struct {uint16_t edge;int16_t bounds[2];int32_t planes[3];} PortalProjection;
typedef char PortalProjectionSize[(sizeof(PortalProjection)==18u)?1:-1];
typedef char PortalProjectionOffsets[(offsetof(SourceState,start)==0xbeu &&
 offsetof(SourceState,end)==0xc0u && offsetof(SourceState,plane)==0xc4u &&
 offsetof(SourceState,along)==0xc8u && offsetof(SourceState,across)==0xccu)?1:-1];
#define PORTAL_PROJECTIONS ((PortalProjection *)0xb000u)
#define PORTAL_PROJECTION_VALID ((uint8_t *)0xb480u)
static uint8_t portal_project_uncached(void) {''')
        marker='/* Generic source ray arithmetic. Static assertions bind the SRAM ABI. */'
        source=source.replace(marker,'''static uint8_t project_segment(uint16_t edge) {
    uint8_t slot=(uint8_t)edge&63u;
    PortalProjection *record=PORTAL_PROJECTIONS+slot;
    if(PORTAL_PROJECTION_VALID[slot] && record->edge==edge){
        if(PORTAL_PROJECTION_VALID[slot]==1u)return 0;
        memcpy(&S->start,record->bounds,4u);
        memcpy(&S->plane,record->planes,12u);
        return 1;
    }
    uint8_t result=portal_project_uncached();
    record->edge=edge;
    PORTAL_PROJECTION_VALID[slot]=result+1u;
    if(result){
        memcpy(record->bounds,&S->start,4u);
        memcpy(record->planes,&S->plane,12u);
    }
    return result;
}
'''+marker)
        assert source.count('if(!project_segment())continue;')==1
        source=source.replace('if(!project_segment())continue;','if(!project_segment(edge))continue;')
        guard='    if (G.mission) { SWITCH_RAM(0);return 0; }'
        assert source.count(guard)==1
        source=source.replace(guard,'    if (G.mission || !geometry_only || G.bg_pending) { SWITCH_RAM(0);return 0; }')
        source=source.replace('    memset(S,0,sizeof(SourceState));','    memset(S,0,sizeof(SourceState));\n    memset(PORTAL_PROJECTION_VALID,0,64u);')
    out=ROOT/'build/optimization-lab/round3/portal'/a.variant;out.mkdir(exist_ok=True);path=out/'source.c';path.write_text(source)
    link.BASE=base;link.BASE_SHA=BASE_SHA
    # Exact official source extent is start4E03 + compiled size2EC8 =7CCB.
    # The full allocator build, not a presumed free tail, owns this extent.
    link.SLOTS={'source_bsp':(1,0x4e03,0x7ccb),'source_seed':link.SLOTS['source_seed']}
    rom=link.build(path,out/'linked')
    r={'variant':a.variant,'baseline_sha256':BASE_SHA,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'rom_sha256':hashlib.sha256(rom.read_bytes()).hexdigest(),'original_metadata_bank498_preserved':rom.read_bytes()[498*16384:499*16384]==base.read_bytes()[498*16384:499*16384],'original_source_data_bank462_preserved':rom.read_bytes()[462*16384:463*16384]==base.read_bytes()[462*16384:463*16384]};assert r['original_metadata_bank498_preserved']and r['original_source_data_bank462_preserved'];(out/'candidate.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
if __name__=='__main__':main()
