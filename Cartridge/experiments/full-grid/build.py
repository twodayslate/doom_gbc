"""Native full-map routing and linking."""

from pathlib import Path
import numpy as np
import cart
from grid import DOORS, OUT, m
from scene import sym
import world_atlas

HERE = Path(__file__).parent


class World:
    base = 0x56C0
    fetch_flags = ""
    view_pointer = "ld a,(#0xd6d6)\n    ld h,a"

    def __init__(self, radius=84):
        self.radius = radius

    def router(self, size):
        guards = [(0xC196, 0), (0xC2FE, 0), (0xC2FF, 5), (0xCDC8, 255)]
        guards.extend(
            (0xC500 + 8 * i, m.native[i][0] & 255)
            for i, v in enumerate(m.sectors)
            if v[-1] in (1, 2)
        )
        checks = "\n".join(
            f"ld a,(#{addr})\ncp #{val}\njp nz,02499$" for addr, val in guards
        )

        def jump(name, inst):
            v = sym[name]
            return f"ld e,#{v >> 16}\nld hl,#{v & 65535}\n{inst} {sym['___sdcc_bcall_ehl']}"

        sections = []
        for bit, i in enumerate(DOORS):
            label = 2410 + bit * 5
            # A moving door behind the entire view cannot affect a ray.
            # Keep at least 48 units for subcell displacement and a margin
            # of 4 yaw units beyond the two outermost hardware columns.
            cells = np.argwhere(m.grid == i)[:, ::-1] * 16
            guard = []
            for sector, (axis, direction) in enumerate(
                ((0, 0), (1, 64), (0, 128), (1, 192))
            ):
                forward = direction < 128
                limit = (
                    int(cells[:, axis].max()) + 64
                    if forward
                    else int(cells[:, axis].min()) - 48
                )
                load_yaw = "ld a,(#0xc197)\n    ld e,a" if sector == 0 else "ld a,e"
                guard.append(f"""{load_yaw}
    sub #{(direction - 26) & 255}
    cp #53
    jr nc,0{2500 + bit * 4 + sector}$
    ld a,(#{0xC182 + 2 * axis})
    sub #{limit & 255}
    ld a,(#{0xC183 + 2 * axis})
    sbc #{limit >> 8}
    jr {"nc" if forward else "c"},0{label + 1}$
0{2500 + bit * 4 + sector}$:""")
            away = "\n".join(guard)
            sections.append(f"""bit {bit},b
    jr z,0{label}$
    ld a,(#{0xC501 + 8 * i})
    sub #{m.native[i][1] & 255}
    jr z,0{label + 1}$
    ld e,a
    ld a,d
    cp #255
    jp nz,02499$
    ld a,e
    cp #8
    jr z,0{label + 2}$
    jp nc,02499$
    bit 6,b
    jr nz,0{label + 3}$
    {away}
    jp 02499$
0{label + 3}$:
    add a
    add a
    add c
    ld d,a
    jr 0{label + 1}$
0{label + 2}$:
    ld d,c
0{label + 1}$:
    ld a,c
    add #4
    ld c,a
0{label}$:""")
        # The first shutter cannot expose the far cluster. The other
        # three may reveal one another after the first portal opens.
        assert len(DOORS) == 4
        other = []
        for k, d in enumerate(DOORS[1:]):
            other.append(f"""ld a,(#{0xC501 + 8 * d})
    cp #{m.native[d][1] & 255}
    jr z,0252{k}$
    inc e
0252{k}$:""")
        text = (HERE / "route.c").read_text()
        for key, value in dict(
            GUARDS=checks,
            VIEW_POINTER=self.view_pointer,
            MULTIPLE="\n".join(other),
            PREPARE=jump("_prepare_view", "call"),
            KERNEL=size,
            READ=0xD600 + self.offset,
            SHUTTERS="\n".join(sections),
            FALLBACK=jump("_render_source_bsp", "jp"),
        ).items():
            text = text.replace(key, str(value))
        return text

    def install(self, put, a):
        if not world_atlas.install(dict(a), put, self.radius):
            raise ValueError("Map exceeds available banks")
        return len(a["index"]), a["records"]

    def assembly(self, name, addr):
        def compile(src):
            obj = cart.link.work / src
            obj.write_text(
                "#define DENSE 1\n#define FACETS 1\n"
                + (self.fetch_flags if src == "fetch.c" else "")
                + ((cart.HERE if src == "draw.c" else HERE) / src).read_text()
            )
            return cart.link.compile_code(obj, addr)

        result = compile(name)
        if name == "fetch.c":
            self.offset = len(result)
            result += compile("read.c")
        return result


def build(name="World", art=None):
    src = dict(np.load(OUT / "densePaint.npz"))
    src.pop("data")
    src.update(dict(np.load(OUT / "world-centers.npz")))
    if art:
        art(src)
    np.savez(OUT / (name + ".npz"), **src)
    cart.build(80, name, World())


if __name__ == "__main__":
    build()
