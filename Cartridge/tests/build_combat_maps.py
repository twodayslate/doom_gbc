"""Generate or audit only the two combat tables from existing cartridge data."""
from pathlib import Path
from argparse import ArgumentParser
import json
import struct
from test_episode_consistency import Mission, Wad, ROOT
from test_combat_cache import fetch
from combat_maps import clearance_rows, visibility_rows, append_rows


def data_file(name, bank, data, width):
    body = "\n".join(",".join(map(str, data[i:i+width])) + "," for i in range(0,len(data),width))
    return f"#pragma bank {bank}\n#include <stdint.h>\nconst uint8_t {name}[]={{\n{body}\n}};\n"


def main(args):
    rom = args.rom.read_bytes()
    source = ROOT/"plugins/phobos/engine/src/data"
    stats = []
    for n in range(9):
        m = Mission(rom,Wad(args.wad),n+1)
        h,w = m.grid.shape
        count = h*w//64
        lines = []
        for i in range(count):
            pos = fetch(rom,(274+n)*16384+3*i)
            lines.append([rom[j:j+15] for j in range(pos+1,pos+1+15*rom[pos],15)])
        report = {"mission":n+1, "blocks":count, "sectors":len(m.native)}
        for kind,bank,base,width in (("movement",440+n,"senses",32),("visibility",274+n,"monster_map",40)):
            image = rom[bank*16384:(bank+1)*16384]
            if kind == "movement":
                end = struct.unpack_from("<H",image,126)[0]+4*len(m.native)
                rows = clearance_rows(lines,w//8)
            else:
                end = count*3
                rows = visibility_rows(m.grid,len(m.native))
            page = bytearray(image[:end])
            size = append_rows(page,rows)
            decisions = [0,0,0]
            for row in rows:
                for j in range(64 if kind=="movement" else len(m.native)):
                    decisions[(row[j>>2]>>(2*(j&3)))&3]+=1
            report[kind] = dict(bytes=size, headroom=16384-end-size, rows=len(set(rows)),
                                 uncertain=decisions[0], clear=decisions[1], blocked=decisions[2])
            path = source/f"{base}{n}.c"
            string = data_file(path.stem,bank,page,width)
            if args.write:
                old = bytes(map(int,path.read_text().split('={')[1].split('}')[0].strip().rstrip(',').split(',')))
                assert old[:end] == image[:end]
                path.write_text(string)
            else:
                assert path.read_text() == string
                assert page == image, (kind,n)
        stats.append(report)
        print(report, flush=True)
    if args.output:
        args.output.write_text(json.dumps(stats,indent=2)+'\n')


if __name__ == "__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    p.add_argument('--wad',type=Path,required=True)
    p.add_argument('--write',action='store_true')
    p.add_argument('--output',type=Path)
    main(p.parse_args())
