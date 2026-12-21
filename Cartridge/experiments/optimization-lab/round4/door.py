from pathlib import Path
import sys
sys.path.insert(0,'tests')
from benchmark_engine import Camera,Wad,Mission,position
from PIL import Image, ImageDraw
out=Path('build/optimization-lab/round4')/sys.argv[1]
data=(Path(sys.argv[2]) if len(sys.argv)>2 else out/'diagnostic.gbc').read_bytes()
m=Mission(data,Wad(out.parent/'geometry-fixture.wad'),1)
c=Camera(data,m,1,sound=True,readiness_refreshes=900)
gb=c.view(1500-m.ox,m.oy+2496,0,1,geometry=True)
gb.tick(90,True)
prev=None
page=-1
shot=Image.new('RGB',(160*6,132*5))
draw=ImageDraw.Draw(shot)
j=0
gb.button_press('b')
gb.button_press('up')
for i in range(96):
    gb.tick(1,True)
    n=gb.memory[0xff40]&8
    lcd=gb.screen.ndarray[:112,:,:3].copy()
    if n!=page or prev!=lcd.tobytes():
        print(i,position(gb)[0]-800,gb.memory[0xc521],gb.memory[0xc1af],int(n!=page),int(prev!=lcd.tobytes()),''.join(str(t) for t in gb.memory[3,0xa700+280:0xa700+308]))
        if j<30:
            x,y=j%6*160,j//6*132
            shot.paste(Image.fromarray(lcd),(x,y+20))
            draw.text((x,y),f"t{i}  x{position(gb)[0]-800}  h{gb.memory[0xc521]}",fill='white')
            j+=1
        page=n
        prev=lcd.tobytes()
shot.save(out/'door.png')
c.gb.stop(save=False)
