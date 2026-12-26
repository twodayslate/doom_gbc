"""Collect the local, paired camera fixtures without modifying either ROM or WAD."""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct

import numpy as np
from PIL import Image
from compare_fast_views import STARTS
from test_episode_consistency import Camera, Mission, Wad, position

BUILD = Path("build")
OUT = BUILD / "pixel-audit"
LAB = BUILD / "optimization-lab"
ROMS = {
    "Relief": (BUILD / "split-view/Relief.gbc", 5),
    "Glide": (BUILD / "split-view/Glide.gbc", 5),
    "v89": (BUILD / "graphics-v89/textured-play-v89.gbc", 7),
}
ARCHIVES = {
    "rooms": BUILD / "source-bsp/pc-reference",
    "edges": LAB / "round3/edge-renderer/pc-check",
    "portals": LAB / "round3/portal/pc-check",
    "stairs": LAB / "round2/stairs/pc-check",
}
LANDING = BUILD / "stair-landing-pc-comparison"


@dataclass
class Shot:
    name: str
    group: str
    camera: tuple
    pc: np.ndarray
    labels: np.ndarray | None = None
    opened: tuple = ()

    @property
    def background(self):
        return self.labels is not None


def raw(directory):
    # PC framebuffer is little endian, packed 0x00RRGGBB.
    return (
        np.fromfile(directory / "rgb.raw", "u1")
        .reshape(-1, 200, 320, 4)[:, :168, :, 2::-1]
        .copy()
    )


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def shots():
    """Take the first copy of each pose and door state, preferring the seven room fixtures."""
    rows = []
    seen = set()
    sources = [STARTS, LANDING / "rgb.raw", LANDING / "pc-capture.log"]
    meta = json.loads((ARCHIVES["rooms"] / "report.json").read_text())
    for group, d in ARCHIVES.items():
        report = json.loads((d / "report.json").read_text())
        assert (
            report.get("renderer_sha256", report.get("pc_executable_sha256"))
            == meta["renderer_sha256"]
        )
        assert report["diagnostic_wad_sha256"] == meta["diagnostic_wad_sha256"]
        sources.append(d / "report.json")
        for path, key in (
            ("rgb.raw", "rgb"),
            ("cameras", "camera_track"),
            (
                "surfaces.raw",
                "surface_labels" if "surface_labels_sha256" in report else "labels",
            ),
        ):
            sources.append(d / path)
            assert digest(d / path) == report[key + "_sha256"], (group, path)
        frames = raw(d)
        labels = np.fromfile(d / "surfaces.raw", "u1").reshape(-1, 168, 320)
        cams = (d / "cameras").read_text().splitlines()
        records = report["cases" if group == "rooms" else "records"]
        for i, (line, rec, pc, label) in enumerate(
            zip(cams, records, frames, labels, strict=True)
        ):
            key = tuple(map(int, line.split()))
            camera = tuple(
                next(
                    rec[k]
                    for k in ("actual_camera_report", "pc_camera_report", "pc_camera")
                    if k in rec
                )
            )
            assert camera[:3] == key[:3] and key[3:] in ((0,), (1, 4, 0, 88))
            if key in seen:
                continue
            seen.add(key)
            name = rec.get("case", f"{group}-{i:03}")
            if group == "rooms":
                with Image.open(d / f"{name}-pc.png") as im:
                    assert np.array_equal(pc, im)
            rows.append(Shot(name, group, camera, pc, label, (4,) if key[3] else ()))
    # The other corpus has actors and weapon enabled in both engines.
    cams = [
        tuple(map(int, re.findall(r"-?\d+", line)))
        for line in (LANDING / "pc-capture.log").read_text().splitlines()
        if line.startswith("CAM ")
    ]
    for pc, cam in zip(raw(LANDING), cams, strict=True):
        with Image.open(LANDING / f"pc-{cam[0]}-full.png") as im:
            assert np.array_equal(pc, im)
        rows.append(Shot(f"climb-{cam[0]}", "climb", cam, pc))
    with np.load(STARTS) as f:
        for i, pc in enumerate(f["rgb"], 1):
            rows.append(Shot(f"E1M{i}", "start", (), pc[:168]))
    assert len(rows) == 135 and len({s.name for s in rows}) == 135
    return rows, sources


def capture(rom, mode, wad, shots):
    data = rom.read_bytes()
    result = {}
    for number in range(1, 10):
        m = Mission(data, wad, number)
        bank, offset = m.spawn
        spawn = struct.unpack_from("<HHB", data, bank * 16384 + offset)
        cam = Camera(data, m, number, sound=False, readiness_refreshes=900)
        try:
            for s in shots:
                if (int(s.name[-1]) if s.group == "start" else 1) != number:
                    continue
                if s.camera:
                    x, y, yaw = s.camera[:3]
                    pose = (x - m.ox, m.oy - y, yaw)
                else:
                    pose = spawn
                if s.opened:
                    assert m.native[4][0] == 0 and m.native[4][2] * 8 == 88
                gb = cam.view(
                    *pose,
                    mode,
                    hidden=range(m.objects) if s.background else (),
                    opened=s.opened,
                )
                gb.tick(6, True)
                r = gb.memory
                assert (*position(gb), r[0xC197]) == pose and r[0xC2FF] == mode
                sector = r[0xC1AF]
                eye = int.from_bytes(bytes([r[0xC2D9]]), "little", signed=True) * 8 + 41
                if s.camera:
                    assert sector == s.camera[3] and eye == s.camera[5], s.name
                frame = gb.screen.ndarray[:112, :, :3].copy()
                if s.background:
                    # Hide OBJ for one refresh only. Check the underlying scene
                    # was unchanged everywhere outside the weapon footprint.
                    r[0xFF40] &= ~2
                    gb.tick(1, True)
                    bg = gb.screen.ndarray[:112, :, :3].copy()
                    delta = np.any(frame != bg, axis=2)
                    ys, xs = np.where(delta)
                    assert (
                        len(ys) == 460
                        and ys.min() >= 80
                        and xs.min() >= 64
                        and xs.max() < 96
                    ), (s.name, len(ys))
                    frame = bg
                result[s.name] = (
                    frame,
                    sector,
                    eye,
                    (pose[0] + m.ox, m.oy - pose[1], pose[2]),
                )
        finally:
            cam.gb.stop(save=False)
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows, inputs = shots()
    path = Path(os.environ.get("WAD", LAB / "round4/geometry-fixture.wad"))
    inputs.append(path)
    wad = Wad(path)
    meta = {}
    for name, (rom, mode) in ROMS.items():
        inputs.append(rom)
        data = capture(rom, mode, wad, rows)
        np.savez_compressed(OUT / f"{name}.npz", **{k: v[0] for k, v in data.items()})
        meta[name] = {k: v[1:] for k, v in data.items()}
        print(name, len(data), "paired captures", flush=True)
    (OUT / "poses.json").write_text(json.dumps(meta))
    (OUT / "SHA256SUMS").write_text("".join(f"{digest(p)}  {p}\n" for p in inputs))


if __name__ == "__main__":
    main()
