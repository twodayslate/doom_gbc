"""Stress real firing, small turns, dynamic palettes and paired flat faces.

The native PCM mixer and deepest gain-helper instruction are observed while
the game redraws the two shallow-step scenes. The default drives real inputs;
--staged-audio separately stages an authentic world-voice cursor to cover the
late renderer even after short gun sounds expire. No renderer flags, stack
bytes, queue records, or native instructions are replaced.
"""
import argparse
import collections
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tools')]
from test_episode_consistency import Camera,Mission,Wad
from test_ledge_visibility import clear_actors,finish_pages
from test_cartridge import position
from test_surface_joins import CASES

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--rom',type=Path,required=True)
p.add_argument('--wad',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--frames',type=int,default=600)
p.add_argument('--staged-audio',action='store_true',help='Stage one authentic attenuated long PCM voice at compositor entries; renderer inputs remain untouched.')
p.add_argument('--include-shore',action='store_true',help='Also cover the Hangar walkway mixed-palette compositor.')
p.add_argument('--lease-face-contract',action='store_true',help='Redirect an actual partial face to an authentic leased background and synchronize a timer IRQ inside its banked remap helper.')
p.add_argument('--case',type=int,action='append',help='Override the default 219/220 scenes with these independent camera catalog indices.')
a=p.parse_args();raw=a.rom.read_bytes()
assert not a.lease_face_contract or a.staged_audio
symbols={k:int(v,16) for k,v in re.findall(r'^DEF (\S+) (0x[0-9A-Fa-f]+)$',
    Path(str(a.rom)+'.debug/symbols.noi').read_text(),re.M)}
needle=bytes.fromhex('7e b7 c8 ea 00 20 e5 23')
deep=raw.find(needle,symbols['_pcm_kernel']&65535,symbols['_fill_win_rect']&65535)
assert deep>=0, 'Inspect the PCM gain-helper ABI before using this probe'
wad=Wad(a.wad);records=[]
audio_input=None
if a.staged_audio:
    from doom_sounds import NAMES,encode
    clip=encode(wad.data['DSBAREXP']);start=raw.find(clip,0x400000)
    assert start>=0 and start//0x4000==(start+len(clip)-1)//0x4000
    audio_input=dict(sound='BAREXP',id=NAMES.index('BAREXP')+1,bank=start//0x4000,
        pointer=0x4000+start%0x4000,blocks=len(clip)//16,gain=4,sha256=hashlib.sha256(clip).hexdigest())
scenes=[(index,*CASES[index][:4]) for index in (a.case if a.case else (219,220))]
if a.include_shore:scenes.append(('Hangar walkway',1,3024,-3278,28))
for index,mission,x,y,yaw in scenes:
    for mode in (1,3):
        level=Mission(raw,wad,mission);camera=Camera(raw,level,mission,sound=True);gb=camera.gb
        state=dict(frame=-1,composing=False,has_pair=False,minimum=65535,minimum_composing=65535,minimum_palette=65535,minimum_math=65535,irq_math=None,irq_pc=None,
            context=None,counts=collections.Counter(),paired_publications=0,dynamic_paired_publications=0,
            pcm_during_composition=0,pcm_extended=0,pcm_with_paired_queue=0,in_palette=False,lease_contracts=[],palette_calls=[])
        def stack(name):
            sp=gb.register_file.SP;state['counts'][name]+=1
            if name=='_pcm_kernel':
                interrupted=gb.memory[sp+2]+256*gb.memory[sp+3]
                state['irq_pc']=interrupted;state['irq_math']=None
                if state['composing'] and symbols['__divulong']<=interrupted<symbols['___sdcc_call_hl']:state['irq_math']='divulong'
                if state['composing'] and symbols['__mullong']<=interrupted<symbols['_set_bkg_tiles']:state['irq_math']='mullong'
            if name=='pcm_deep_helper' and state['irq_math'] is not None:
                state['counts']['pcm_deep_interrupted_'+state['irq_math']]+=1
                state['minimum_math']=min(state['minimum_math'],sp)
            if name=='_plane_palette_code':
                first_entry=not state['in_palette']
                state['in_palette']=True
                if a.lease_face_contract and state['frame']>=0 and first_entry:
                    state['palette_calls'].append(dict(source=gb.memory[sp+6],target=gb.memory[sp+7],active_slot=gb.memory[0xd217],entry_sp=sp))
                    gb.memory[0xff0f]=gb.memory[0xff0f]|4
                    state['counts']['synchronized_timer_interrupts']+=1
            if name=='pcm_deep_helper' and state['in_palette']:
                state['counts']['pcm_deep_inside_palette_helper']+=1
            if sp<state['minimum']:
                state['minimum']=sp
                state['context']=dict(frame=state['frame'],hook=name,composing=state['composing'],
                    paired_queue=state['has_pair'],inside_palette_helper=state['in_palette'],interrupted_pc=state['irq_pc'],interrupted_math=state['irq_math'],sp=sp)
            if state['in_palette']:state['minimum_palette']=min(state['minimum_palette'],sp)
            if state['composing']:state['minimum_composing']=min(state['minimum_composing'],sp)
            if name=='_remap_plane_background' and gb.memory[0xd217]<8:
                state['counts']['leased_background_remaps']+=1
            if gb.memory[0xd217]<8 and state['composing']:
                state['counts']['observed_lease_slot_'+str(gb.memory[0xd217])]+=1
            if name=='pcm_deep_helper' and state['composing'] and state['has_pair']:
                state['counts']['pcm_deep_with_paired_queue']+=1
            if name=='_pcm_kernel':
                state['pcm_extended']+=bool(gb.memory[0xce58])
                state['pcm_during_composition']+=state['composing']
                state['pcm_with_paired_queue']+=state['composing'] and state['has_pair']
        def pair_at(col,row=None):
            values=[]
            for slot in (2*col,2*col+1):
                off=slot//10*32+slot%10;record=gb.memory[0xd036+off]
                if record==255 or record&32 or (row is not None and record&15!=row):return False
                shape=gb.memory[0xd0b6+off]
                values.append((record&15,shape&7,((shape>>3)&7)+1))
            return values[0][0]==values[1][0] and (values[0][2]<=values[1][1] or values[1][2]<=values[0][1])
        def stage_audio():
            if audio_input is None:return
            # A valid native world-voice input, at distance gain4. Sound
            # cursor fields are installed before its active bank byte.
            voice=struct.pack('<BHHBBB',audio_input['bank']&255,audio_input['pointer'],audio_input['blocks'],audio_input['id'],64,gb.memory[0xcd0f])
            gb.memory[0xcd08]=0
            gb.memory[0xcd09:0xcd10]=voice[1:]
            gb.memory[0xce51]=audio_input['gain'];gb.memory[0xce42:0xce44]=[1,240]
            gb.memory[0xcd08]=voice[0];gb.memory[0xce58]=1
            state['counts']['staged_audio_inputs']+=1
        def stage_lease_face():
            if not a.lease_face_contract or state['frame']<0:return
            lease=gb.memory[0xd217]
            if lease>=8:return
            sources=[row*32+col for row in range(14) for col in range(20) if gb.memory[0xd200+row*32+col]&7==lease]
            if not sources:return
            for slot in range(40):
                off=slot//10*32+slot%10;record=gb.memory[0xd036+off]
                if record==255 or record&96:continue
                col=slot//2;row=record&15;cell=row*32+col
                opaque=gb.memory[0xc1b8+4*col]+256*gb.memory[0xc1b9+4*col]
                if gb.memory[0xd336+off]*4>opaque+4 or gb.memory[0xd136+off]&7==lease:continue
                other=slot^1;oo=other//10*32+other%10;rr=gb.memory[0xd036+oo]
                if rr!=255 and not rr&96 and rr&15==row:continue
                source=sources[0];tile=gb.memory[0xd000+source];attr=gb.memory[0xd200+source]
                state['lease_contracts'].append(dict(slot=slot,shape=gb.memory[0xd0b6+off],style=gb.memory[0xd136+off]&127,
                    depth=gb.memory[0xd336+off],cell=cell,source_cell=source,source_tile=tile,source_attr=attr,lease=lease,
                    original_background=[gb.memory[0xd236+off],gb.memory[0xd2b6+off]],
                    original_current=[gb.memory[0xd000+cell],gb.memory[0xd200+cell]]))
                gb.memory[0xd000+cell]=gb.memory[0xd236+off]=tile
                gb.memory[0xd200+cell]=gb.memory[0xd2b6+off]=attr
                state['counts']['staged_lease_faces']+=1
                return
        def palette_returned(_):
            state['in_palette']=False;state['counts']['palette_helper_returns']+=1
        def begin_composition(_):
            state['composing']=True;state['has_pair']=any(pair_at(col) for col in range(20));stage_audio();stack('_prepare_plane_palette')
        def composing(_):
            state['composing']=True;state['has_pair']=any(pair_at(col) for col in range(20));stage_lease_face();stage_audio();stack('_paint_flat_faces')
        def finished(_):state['composing']=False;state['has_pair']=False
        def published(_):
            stack('_publish_flat_face');sp=gb.register_file.SP
            cell=gb.memory[sp+6]+256*gb.memory[sp+7]
            if pair_at(cell&31,cell>>5):
                state['paired_publications']+=1
                state['dynamic_paired_publications']+=gb.memory[0xd217]<8 and gb.memory[sp+8]==gb.memory[0xd217]
        for name in ('_pcm_kernel','_read_flat_background','_remap_flat_pixels','_write_dither_tile',
            '_copy_rom','_memcpy','___sdcc_bcall_ehl','_plane_palette_code','_remap_plane_background'):
            if name in symbols:
                address=symbols[name]
                gb.hook_register(address>>16,address&65535,stack,name)
        for name,callback in (('_prepare_plane_palette',begin_composition),('_paint_flat_faces',composing),('_cache_plane_background',finished),('_publish_flat_face',published)):
            address=symbols[name];gb.hook_register(address>>16,address&65535,callback,None)
        if a.lease_face_contract:
            entry=symbols['_plane_palette_code'];end=symbols['_remap_plane_background']
            offset=(entry>>16)*0x4000+(entry&65535)-0x4000
            code=raw[offset:offset+end-entry]
            exits=[m.start()+2 for m in re.finditer(rb'\x19\x7e\xc9',code)]
            assert len(exits)==2, 'Inspect native palette helper returns before staging IRQ coincidence'
            for exit_offset in exits:gb.hook_register(entry>>16,(entry&65535)+exit_offset,palette_returned,None)
        gb.hook_register(0,deep+7,stack,'pcm_deep_helper')
        gb=camera.view(x-level.ox,level.oy-y,yaw,mode,hidden=range(level.objects));clear_actors(gb);finish_pages(gb)
        initial=list(position(gb));ammo=gb.memory[0xc19d];gb.button_press('a');failure=None
        for frame in range(a.frames):
            state['frame']=frame
            if frame%100==0:gb.button('right',8)
            if frame%100==50:gb.button('left',8)
            gb.tick(1,False,True)
            if list(position(gb))!=initial or gb.memory[0xc1a4]!=1:
                failure=dict(frame=frame,position=list(position(gb)),mode=gb.memory[0xc1a4],hp=gb.memory[0xc19b]);break
        records.append(dict(case=index,mission=mission,camera=[x,y,yaw],mode=mode,frames=frame+1,
            failure=failure,initial_ammo=ammo,final_ammo=gb.memory[0xc19d],final_hp=gb.memory[0xc19b],
            minimum_observed_sp=state['minimum'],minimum_composing_sp=state['minimum_composing'],minimum_palette_helper_sp=state['minimum_palette'],minimum_interrupted_math_sp=state['minimum_math'],
            headroom_above_renderer=state['minimum']-0xcecc,minimum_context=state['context'],
            paired_publications=state['paired_publications'],dynamic_paired_publications=state['dynamic_paired_publications'],
            pcm_extended_interrupts=state['pcm_extended'],pcm_during_composition=state['pcm_during_composition'],
            pcm_with_paired_queue=state['pcm_with_paired_queue'],hook_counts=dict(state['counts']),
            staged_lease_faces=state['lease_contracts'],palette_calls=state['palette_calls']))
        gb.stop(save=False)
report=dict(rom=str(a.rom.resolve()),sha256=hashlib.sha256(raw).hexdigest(),
    script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    unchanged=a.rom.read_bytes()==raw,staged_audio_input=audio_input,
    staged_lease_face_and_synchronized_timer_irq=a.lease_face_contract,
    measurement='Real firing/turning with authentic PCM voice input staged at compositor entries.' if a.staged_audio else 'Real firing/turning, with no injected audio input.',records=records)
a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
assert report['unchanged'] and all(r['failure'] is None and r['minimum_observed_sp']>=0xcecc for r in records)
assert all(r['paired_publications'] for r in records if r['case'] in (219,220))
if a.staged_audio:assert all(r['hook_counts'].get('pcm_deep_with_paired_queue',0)>0 for r in records if r['case'] in (219,220))

if a.lease_face_contract:assert all(r['hook_counts'].get('palette_helper_returns',0)>0 and r['hook_counts'].get('pcm_deep_inside_palette_helper',0)>0 and len(r['staged_lease_faces'])>1 for r in records)
