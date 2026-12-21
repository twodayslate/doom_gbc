"""Record six independent input trials from the actual LCD and APU at hardware cadence."""
from pathlib import Path
import subprocess,sys,tempfile,json,hashlib,shutil
import numpy as np
sys.path.insert(0,'tests')
from test_episode_consistency import Mission,Wad,Camera
from benchmark_fps import REFRESH_HZ
lab=Path('build/optimization-lab/round4')
out=lab/sys.argv[1]
rom=Path(sys.argv[2]).read_bytes()
m=Mission(rom,Wad(lab/'geometry-fixture.wad'),1)
cases=[('Basic room 69',3232,-3856,129,['right'],180),
       ('Basic room 0',1596,-2533,61,['left'],180),
       ('Stairs up',480,-3232,128,['up'],96),
       ('Stairs down',84,-3264,128,['down'],144),
       ('Opening a door',1500,-2496,0,['b','up'],96),
       ('Computer room',2131,-2518,220,['right'],180)]
record=dict(sha256=hashlib.sha256(rom).hexdigest(),refresh_hz=REFRESH_HZ,trials=[])
with tempfile.TemporaryDirectory() as tmp:
    t=Path(tmp)
    frames=0
    chapters=[';FFMETADATA1']
    with (t/'video').open('wb') as v,(t/'sound').open('wb') as a:
        for label,x,y,yaw,buttons,duration in cases:
            camera=Camera(rom,m,1,sound=True,readiness_refreshes=900)
            try:
                gb=camera.view(x-m.ox,m.oy-y,yaw,1,geometry=True)
                gb.tick(90,True)
                first=frames
                prior=gb.screen.ndarray[:112].tobytes()
                changes=0
                samples=[]
                for key in buttons:gb.button_press(key)
                for i in range(duration):
                    gb.tick(1,True,True)
                    assert gb.memory[0xc1a4]==1 and gb.memory[0xc2fe]==1
                    cur=gb.screen.ndarray[:112].tobytes()
                    changes+=cur!=prior
                    prior=cur
                    v.write(gb.screen.ndarray.tobytes())
                    samples.append(gb.sound.ndarray.copy())
                    frames+=1
                for key in buttons:gb.button_release(key)
                # PyBoy supplies whole samples per emulated tick. Set the
                # matching input rate to retain the native video clock.
                sample=np.concatenate(samples)
                a.write(sample.tobytes())
                chapters.extend(['[CHAPTER]','TIMEBASE=1/1000','START='+str(round(first*1000/REFRESH_HZ)),
                                 'END='+str(round(frames*1000/REFRESH_HZ)),'title='+label])
                r=dict(scene=label,frame=first,refreshes=duration,buttons=buttons,
                       changed=changes,visible_fps=changes*REFRESH_HZ/duration,audio_samples=len(sample))
                record['trials'].append(r)
                print(label,round(r['visible_fps'],2),len(sample))
            finally:
                camera.gb.stop(save=False)
    (t/'chapters').write_text('\n'.join(chapters)+'\n')
    sample_rate=round((t/'sound').stat().st_size*REFRESH_HZ/(frames*2))
    subprocess.run([shutil.which("ffmpeg"),'-v','error','-y','-f','rawvideo','-pix_fmt','rgba','-s','160x144','-framerate','4194304/70224','-i',t/'video',
                    '-f','s8','-ar',str(sample_rate),'-ac','2','-i',t/'sound','-i',t/'chapters','-map_metadata','2','-map_chapters','2',
                    '-vf','scale=800:720:flags=neighbor','-pix_fmt','yuv420p','-c:v','libx264','-preset','fast','-crf','14',
                    '-af','highpass=f=25,volume=3','-ar','48000','-c:a','aac','-b:a','160k','-movflags','+faststart',out/'native-inputs.mp4'],check=True)
    (out/'capture.json').write_text(json.dumps(record,indent=2)+'\n')
