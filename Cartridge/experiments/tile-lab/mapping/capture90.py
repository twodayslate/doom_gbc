from pathlib import Path
import hashlib
import os
import numpy as np
from test_episode_consistency import Camera, Mission, Wad, position
from command_history import symbols_for
from frames import shots
from score import pair, surfaces
from play import LiveHangar, VIEW_SHARED

ROM = Path("build/shared-v90/native.gbc")
WAD = Path(os.environ.get("GBC_GEOMETRY_WAD", "build/optimization-lab/round4/geometry-fixture.wad"))
OUT = ROM.parent / "mapping"


def original_cells(data):
    # Later builds specialize hazard tiles. These controls compare against
    # the pinned v90 ROM, independently of the current generated C tables.
    raw = np.frombuffer(data, "u1", 6144, 249 * 16384 + 59)
    assert (
        hashlib.sha256(raw).hexdigest()
        == "e0c3a248a35d17c5440781c5246e3c292e52000811443fe88d30546cd559efd6"
    )
    return raw.reshape(2, -1)


def capture(show=False, data=None):
    if data is None:
        data = ROM.read_bytes()
    level = Mission(data, Wad(WAD), 1)
    rows = [s for s in shots()[0] if s.background]
    cam = Camera(data, level, 1, sound=False, readiness_refreshes=900)
    gb = cam.gb
    live = LiveHangar(ROM, WAD, Path(str(ROM) + ".debug/symbols.noi")) if show else None
    if live:
        live.attach(gb)
    frames = []
    pc = []
    edges = []
    before = []
    cameras = []
    objects = []
    poses = []
    inputs = []

    def trace(_):
        if inputs:
            return
        r = gb.memory
        a = np.array([r[b : b + 448] for b in (0xD000, 0xD200)], "u1").reshape(
            2, 14, 32
        )[:, :, :20]
        inputs.append(a)

    gb.hook_register(
        *divmod(symbols_for(ROM)["_draw_shared_tiles"], 65536), trace, None
    )
    try:
        for s in rows:
            x, y, yaw = s.camera[:3]
            pose = (x - level.ox, level.oy - y, yaw)
            inputs.clear()
            cam.view(*pose, VIEW_SHARED, hidden=range(level.objects), opened=s.opened)
            gb.tick(6, True)
            if live and live.error:
                raise live.error
            r = gb.memory
            eye = int.from_bytes(bytes([r[0xC2D9]]), "little", signed=True) * 8 + 41
            assert (*position(gb), r[0xC197], r[0xC1AF], eye) == (
                *pose,
                s.camera[3],
                s.camera[5],
            )
            assert r[0xC2FF] == VIEW_SHARED
            objects.append(gb.screen.ndarray[:, :, :3].copy())
            r[0xFF40] &= ~2
            gb.tick(1, True)
            frame = gb.screen.ndarray[:112, :, :3].copy()
            frames.append(frame)
            pc.append(pair(s.pc, frame, "pc-4x4")[0])
            edges.append(dict(surfaces(s.labels))["boundary"])
            before.append(inputs[0])
            cameras.append(s.name)
            poses.append([*pose, r[0xC1AF], eye, r[0xC2FB]])
        if show:
            print(live.draws, live.projector.extra, flush=True)
            assert live.projector.extra == len(rows)
    finally:
        cam.gb.stop(save=False)
    return dict(
        lcd=frames,
        pc=pc,
        edges=edges,
        names=cameras,
        src=before,
        full=objects,
        poses=poses,
    )


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for show, name in [(False, "native"), (True, "live")]:
        d = capture(show)
        np.savez(OUT / (name + ".npz"), **d)
        print(name, len(d["lcd"]), flush=True)
