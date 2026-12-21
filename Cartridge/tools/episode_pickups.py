"""Pack Episode One's backpack, invisibility, computer map, and light goggles."""
import struct
from cartridge_art import metasprite
from wall_geometry import level_chunks

ITEMS = {8: "BPAKA0", 2024: "PINSA0", 2026: "PMAPA0", 2045: "PVISA0"}

def write_pickups(wad, engine):
    offsets, objects, shapes, art = [], [], [], bytearray()
    pictures = []
    for patch in ITEMS.values():
        image = wad.patch(patch)
        for h in (12, 22, 36, 48):
            sprite = metasprite(image, max(2, min(48, round(h*image.height/24))), 40)
            pictures.append(len(art))
            shapes.append(sprite[0]*16 + sprite[1])
            art.extend(sprite)
    totals = []
    for n in range(1, 10):
        level = level_chunks(wad, 1, n)
        vertices = list(struct.iter_unpack("<hh", level["VERTEXES"]))
        ox = (min(x for x, _ in vertices)//16-2)*16
        oy = (max(y for _, y in vertices)//16+3)*16
        things = list(struct.iter_unpack("<5h", level["THINGS"]))
        count_items = {2014, 2015, 2013, 2022, 2023, 2024, 2026, 2045}
        items = sum(t in count_items and flags&2 != 0 and flags&16 == 0 for _,_,_,t,flags in things)
        secrets = sum(s[5] == 9 for s in struct.iter_unpack("<hh8s8s3h",level["SECTORS"]))
        totals.append((items,secrets))
        offsets.append(len(objects))
        for x,y,_,item,flags in struct.iter_unpack("<5h", level["THINGS"]):
            if item in ITEMS and flags&2 and not flags&16:
                objects.append((x-ox,oy-y,34+list(ITEMS).index(item),0))
    offsets.append(len(objects))
    def array(name, values):
        return "static const uint8_t "+name+"[]={"+",".join(map(str,values))+"};\n"
    body = array("pickup_bytes",art) + array("pickup_shapes",shapes) + array("pickup_starts",offsets)
    body += "static const uint16_t pickup_images[]={"+",".join(map(str,pictures))+"};\n"
    body += "static const Thing extras[]={"+",".join("{%d,%d,%d,%d}"%o for o in objects)+"};\n"
    (engine/"include/episode_totals.inc").write_text(
        "static const uint8_t stat_totals[][2]={" + ",".join("{%d,%d}"%t for t in totals) + "};\n")
    (engine/"include/episode_pickups.inc").write_text(body)
