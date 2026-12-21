"""Conservative viewing cones for 128-unit object bins and 16 camera headings."""
import math


def visibility_table():
    rows = []
    for heading in range(16):
        angle = heading * math.tau / 16
        # The yaw bucket spans +/-8 Doom headings. Allow extra room for the
        # fixed point camera transform and the lookup's integer cell boundaries.
        limit = math.radians(45 + 11.25 + 2)
        normals = [(math.cos(angle+s*(math.pi/2-limit)), math.sin(angle+s*(math.pi/2-limit)))
                   for s in (-1,1)]
        for y in range(-8,8):
            for x in range(-8,8):
                corners = [(128*(x+i),128*(y+j)) for i in (0,1) for j in (0,1)]
                distance = max(0, x*128, -(x+1)*128, y*128, -(y+1)*128)
                visible = all(max(px*nx+py*ny for px,py in corners) >= -4 for nx,ny in normals)
                # Each heading occupies one 256-byte page. A single byte
                # bounds every object class before the exact range tests.
                # Bits 0, 1 and 2 select general, short and barrel ranges.
                bits = 1 | (2 if distance <= 224 else 0) | (4 if distance <= 352 else 0)
                rows.append(bits if distance <= 28 or (distance <= 900 and visible) else 0)
    return 'static const uint8_t actor_bins[]={\n' + ',\n'.join(
        ','.join(map(str,rows[i:i+32])) for i in range(0,len(rows),32)) + '\n};\n'
