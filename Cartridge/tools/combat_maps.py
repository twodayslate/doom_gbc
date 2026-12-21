"""Conservative two-bit combat lookups. Both tables share one SM83 reader.

0 requests a live check. 1 is a certified empty footprint or a single
uninterrupted sector. 2 is a guaranteed obstruction. Tables are indexed by
the engine's original block and canonical grid sector numbers, respectively.
"""
import struct

BANK_SIZE = 0x4000
LINE = struct.Struct("<4BHHhhBBB")


def movement_cell(lines, x, y, diagonal=True):
    """Bound every integer center in one 16x16 cell and all radii 20..30."""
    maybe = False
    for l, r, t, b, ax, ay, nx, ny, front, back, flags in lines:
        # Block-local coords include the same 32-unit bias as next_overlap.
        if x+44 < l or x-30 >= r or y+44 < t or y-30 >= b:
            continue
        always = x+19 >= l and x-5 < r and y+19 >= t and y-5 < b
        if nx and ny:
            if not diagonal:
                maybe = True
                continue
            # Exact extrema of the dot product over the inclusive cell.
            base = (x-ax)*nx + (y-ay)*ny
            lo = base + 15*(min(0, nx)+min(0, ny))
            hi = base + 15*(max(0, nx)+max(0, ny))
            reach = nx+abs(ny)
            if lo >= 30*reach or hi <= -30*reach:
                continue
            always &= lo > -20*reach and hi < 20*reach
        if always and (back == 255 or flags & 3):
            return 2
        maybe = True
    return 0 if maybe else 1


def clearance_rows(blocks, width, diagonal=True):
    rows = []
    for index, block in enumerate(blocks):
        lines = []
        for record in block:
            l,r,t,b,x,y,nx,ny,front,back,flags = LINE.unpack(record)
            assert nx >= 0
            x += 32-128*(index % width)
            y += 32-128*(index // width)
            lines.append((l,r,t,b,x,y,nx,ny,front,back,flags))
        rows.append(pack_row(movement_cell(lines, 32+(i%8)*16, 32+(i//8)*16,
                                           diagonal) for i in range(64)))
    return rows


def visibility_rows(grid, count):
    """An actual sampled ray has a monotone 8-neighbor path in one quadrant.

    Sweep bit sets of possible origins. This overestimates reachability.
    Even closed doors count as traversable. A disjoint pair can be rejected
    only if no path exists for any pair of positions in their aliased IDs.
    """
    h,w = grid.shape
    reach = [0]*count
    rect = [False]*count
    for i in range(count):
        ys,xs = (grid == i).nonzero()
        if len(xs):
            rect[i] = (xs.max()-xs.min()+1)*(ys.max()-ys.min()+1) == len(xs)
    for dy in (1, -1):
        for dx in (1, -1):
            prev = [0]*(w+1)
            for row in grid[::dy, ::dx].tolist():
                cur = [0]*(w+1)
                for x, sector in enumerate(row, 1):
                    if sector == 255:
                        continue
                    mask = (1 << sector) | prev[x-1] | prev[x] | cur[x-1]
                    cur[x] = mask
                    reach[sector] |= mask
                prev = cur
    def decision(i, j):
        if i == j and rect[i]:
            return 1
        if not reach[i] or not reach[j]:
            return 0
        assert bool(reach[i] & (1<<j)) == bool(reach[j] & (1<<i))
        return 0 if reach[i] & (1<<j) else 2
    return [pack_row(decision(i,j) for j in range(count)) for i in range(count)]


def pack_row(values):
    row = bytearray()
    for i,v in enumerate(values):
        if not i%4:
            row.append(0)
        row[-1] |= v << (2*(i%4))
    return bytes(row)


def row_pool(rows):
    # Adjacent masks can share a suffix and prefix. Their directory entries
    # point directly to the result, so the runtime still does one byte read.
    remaining = dict.fromkeys(rows)
    size = len(rows[0])
    starts = [{} for _ in range(size)]
    for row in remaining:
        for i in range(1, size):
            starts[i][row[:i]] = row
    data = bytearray()
    offsets = {}
    while remaining:
        for i in range(size-1, 0, -1):
            row = starts[i].get(bytes(data[-i:]))
            if row in remaining:
                break
        else:
            i = 0
            row = next(iter(remaining))
        del remaining[row]
        offsets[row] = len(data)-i
        data.extend(row[i:])
    return data, offsets


def append_rows(page, rows):
    """Append unique rows, then a descending directory ending at 7FFE."""
    pool, offsets = row_pool(rows)
    addresses = [BANK_SIZE+len(page)+offsets[row] for row in rows]
    page.extend(pool)
    start = BANK_SIZE-2*len(rows)
    if len(page) > start:
        raise ValueError(f"Combat table exceeds its bank by {len(page)-start} bytes")
    page.extend(bytes(start-len(page)))
    page.extend(struct.pack(f"<{len(rows)}H", *reversed(addresses)))
    assert len(page) == BANK_SIZE
    for i,row in enumerate(rows):
        offset = struct.unpack_from("<H",page,BANK_SIZE-2-2*i)[0]-BANK_SIZE
        assert page[offset:offset+len(row)] == row
    return len(pool)+2*len(rows)

