"""Collect native benchmark outputs and exact reference for a readable contact sheet."""
from PIL import Image, ImageDraw
import sys,json
from pathlib import Path
roots=[Path('build/optimization-lab/round4')/v/'frames' for v in sys.argv[1:]]
cases=json.loads((roots[0]/'report.json').read_text())['cases']
sheet=Image.new('RGB',((len(roots)+1)*320,len(cases)*251),(17,22,26))
draw=ImageDraw.Draw(sheet)
for j,row in enumerate(cases):
    name=row['case']
    for k,root in enumerate([roots[0]]+roots):
        kind='reference' if not k else 'native'
        label='Linedef reference' if not k else root.parent.name
        draw.text((k*320+7,j*251+6),name+'  /  '+label,fill=(243,241,231))
        sheet.paste(Image.open(root/f'{name}-{kind}.png').resize((320,224),Image.Resampling.NEAREST),(k*320,j*251+26))
for root in roots:
    for r in json.loads((root/'report.json').read_text())['cases']:
        print(root.parent.name,r['case'],*(len(r[key]) for key in ('canvas_publication_mismatches','canvas_core_mismatches','structural_failures','depth_failures')))
sheet.save(roots[-1].parent/'audit.png')
