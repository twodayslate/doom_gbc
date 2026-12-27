"""Keep raw six-refresh scores separate from controlled tic-29 actor images.

The raw pass is untouched. On both builds only the second pass expires the
stationary actor shortlist after command 28, so the cartridge itself detects
actors from the same simulation step. Neither pass edits actor positions, OAM,
or the LCD image. The controlled pass is not part of any speed measurement.
"""

from contextlib import contextmanager
import csv
from hashlib import sha256
from unittest.mock import patch

import numpy as np

from compare_columns90 import grid, matched
from frame98 import HOOKS

# One predeclared command on every build, path, and camera, after weapon raise.
TIC = 29


def synchronized(capture, tag, cases, test):
    samples = []

    class SyncedCamera(matched.Camera):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            # Full page flips and the idle video_commit_objects path both
            # publish OAM in VBlank. The latter does not flip a map page.
            for phase in ("-sim", "objects", "flip", "flip2", "-commit"):
                self.gb.hook_register(*HOOKS[phase], self.event, phase)

        def event(self, phase):
            g = self.gb
            m = g.memory
            tic = m[0xCD12] + 256 * m[0xCD13]
            if phase == "-sim":
                if m[0xC1A4] == 1 and tic == TIC - 1:
                    # game.c update_game_view reuses the shortlist while its
                    # age in G.actor_ticks is below two. Expire it exactly once.
                    m[7, 0xD9FA] = (m[0xC283] - 2) & 255
                    self.expirations += 1
            elif phase == "objects":
                self.command = tic
                if tic == TIC:
                    self.state = (
                        m[0xC18A] + 256 * m[0xC18B],
                        m[7, 0xD9FA],
                        m[0xC283],
                        bytes(m[0xC208:0xC23E])[: 9 * m[0xC23E]],
                    )

            elif self.command == TIC and self.published is None:
                self.published = (
                    g.frame_count,
                    phase,
                    m[0xFF44],
                    bytes(m[0xFE00:0xFEA0]),
                )

        def view(self, *args, **kwargs):
            self.command = self.published = self.state = None
            self.expirations = 0
            g = super().view(*args, **kwargs)
            ready = g.frame_count
            for _ in range(60):
                if self.published is not None:
                    break
                g.tick(1, True)
            assert self.published is not None, (tag, test, args, self.command)
            frame, phase, ly, oam = self.published
            game_tick, detected, actor_tick, seen = self.state
            assert (
                self.expirations == 1 and game_tick == TIC and detected == actor_tick
            ), (tag, test, args, self.state, self.expirations)
            assert 144 <= ly <= 153 and g.frame_count == frame + 1, (
                tag,
                test,
                args,
                frame,
                g.frame_count,
                ly,
            )
            # The refresh ending at that VBlank still shows the prior OAM.
            # Capture exactly the following full LCD scan, with no image search.
            g.tick(1, True)
            samples.append(
                (
                    g.screen.ndarray[:144, :, :3].copy(),
                    dict(
                        tic=game_tick,
                        forced_detection_tic=TIC - 1,
                        actor_tick=actor_tick,
                        seen_sha256=sha256(seen).hexdigest(),
                        presenter=phase,
                        ly=ly,
                        refresh=g.frame_count - ready,
                        oam_sha256=sha256(oam).hexdigest(),
                    ),
                )
            )
            return g

    with patch.object(matched, "Camera", SyncedCamera):
        frames, poses, paths = capture(tag, cases, test, actors=True)
    return dict(zip(frames, samples, strict=True)), poses, paths


def write(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


@contextmanager
def synced(folder):
    original = grid.capture
    baseline = {}
    elapsed, aligned = [], []

    def capture(tag, cases, test, *, actors=False):
        raw, poses, paths = original(tag, cases, test, actors=actors)
        if not actors:
            return raw, poses, paths
        samples, p, q = synchronized(original, tag, cases, test)
        assert p == poses and q.keys() == paths.keys()
        frames = {}
        for name, (image, details) in samples.items():
            x, y, yaw = poses[name][:3]
            key = (test, name, x, y, yaw)
            if tag == "grid":
                baseline[key] = (raw[name], image)
            common = dict(
                test=test,
                build="before" if tag == "grid" else tag,
                view=name,
                x=x,
                y=y,
                yaw=yaw,
                scored=int(name in paths),
            )
            for rows, reference, current, extra in zip(
                (elapsed, aligned),
                baseline[key],
                (raw[name], image),
                ({"refresh": 6}, details),
            ):
                rows.append(
                    dict(
                        **common,
                        **extra,
                        changed_pixels=int(np.any(reference != current, axis=2).sum()),
                        rgb_sha256=sha256(current.tobytes()).hexdigest(),
                    )
                )
            frames[name] = image
        if tag == "after":
            # Keep the ordinary elapsed-time captures independently visible.
            grid.sheet(
                "elapsed-" + test,
                {
                    "grid": {n: baseline[(test, n, *poses[n][:3])][0] for n in raw},
                    "after": raw,
                    "aligned": frames,
                },
                grid.labels(cases),
                {
                    "grid": "Before  /  +6 LCD",
                    "after": "After  /  +6 LCD",
                    "aligned": "After  /  tic 29",
                },
            )
        return frames, poses, paths

    with patch.object(grid, "capture", capture):
        yield
    if elapsed:
        write(folder / "elapsed-actors.csv", elapsed)
        write(folder / "synced-actors.csv", aligned)
